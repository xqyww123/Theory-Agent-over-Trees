"""`Record`, the node class of the plugin `Isabelle_Std` for `record`
(node_classes/RECORD.md): a record type by its name, its type
parameters, its fields and, when it extends one, its parent record; its
evaluation runs the command and nothing more, and the node is finished
when it is `ready`."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal, NotRequired, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode

from .. import isabelle_driver
from ..exceptions import InvalidField
from ..model import NON_EMPTY, Leaf, Theory, emit_lines, print_name, status_of_errors
from ..plugin import TAT_node
from .common import (
    TYPE_PARAMETER_DEFS, Type_Definition, Type_Parameter, TypeParameter_RawAST, applied_parent, check_identifier,
    check_type_parameters, check_type_parameters_used, is_bare_parent, normalised, require_id_name, text_line,
    type_head_text, type_parameters_of, type_parameters_wire)

KINDS = ("record",)


class Field_RawAST(TypedDict):
    name: str
    type: str


class Record_RawAST(TypedDict):
    kind: Literal["record"]
    english: str
    type_parameters: NotRequired[list[TypeParameter_RawAST]]
    type_name: str
    parent: NotRequired[str]
    fields: Annotated[list[Field_RawAST], NON_EMPTY]


@dataclass(frozen=True)
class Field:
    name: IsaTerm
    type: IsaTerm


@TAT_node
class Record(Leaf, Type_Definition):
    construct_schema = {
        "type": "object",
        "properties": {
            "kind": {"const": "record"},
            "english": {"type": "string", "description": "what is defined, in English"},
            "type_parameters": {"type": "array", "items": {"$ref": "#/$defs/TypeParameter"},
                                "description": "the type's parameters; sorts are usually not specified"},
            "type_name": {"type": "string"},
            "parent": {"type": "string",
                       "description": "the parent record this one extends. The resulting record includes the"
                                      " parent's fields and the ones added here. Example: 'a point; the type"
                                      " arguments are required"},
            "fields": {"type": "array", "minItems": 1,
                       "items": {
                           "type": "object",
                           "properties": {
                               "name": {"type": "string"},
                               "type": {"type": "string", "description": "An Isabelle type expression"}},
                           "required": ["name", "type"],
                           "additionalProperties": False}},
        },
        "required": ["kind", "english", "type_name", "fields"],
        "additionalProperties": False,
        "$defs": {**TYPE_PARAMETER_DEFS},
    }
    argument_schema = Record_RawAST

    english: str
    type_parameters: tuple[Type_Parameter, ...]
    parent_record: IsaTerm | None       # the construct's `parent`; None when there is none
    fields: tuple[Field, ...]

    def __init__(self, parent, state, english: str, type_parameters: tuple[Type_Parameter, ...], type_name: str,
                 parent_record: IsaTerm | None, fields: tuple[Field, ...]):
        super().__init__(parent, state)
        self.english = english
        self.type_parameters = type_parameters
        self.name = type_name
        self.parent_record = parent_record
        self.fields = fields

    @classmethod
    async def gen(cls, config, raw: Record_RawAST):
        """§4: `type_name` against §1's grammar; the rest read."""
        require_id_name(raw["type_name"], "type name")
        parent = normalised(raw.get("parent", ""))                   # an empty `parent` is no parent (§2)
        return cls(config.parent, config.state, normalised(raw["english"]),
                   type_parameters_of(raw.get("type_parameters", [])), raw["type_name"],
                   IsaTerm.from_agent(parent) if parent else None,
                   tuple(Field(IsaTerm.from_agent(normalised(f["name"])), IsaTerm.from_agent(normalised(f["type"])))
                         for f in raw["fields"]))

    def check_fields(self):
        """§4's field check in its order: the type parameters by the shared
        check; each field's name, no two the same; then every type
        parameter used, in a field's type or `parent` — the evaluation's
        to judge while `parent` is bare (§6)."""
        check_type_parameters(self.type_parameters, ".name")
        for i, f in enumerate(self.fields):
            check_identifier(f.name, f"fields[{i}].name", [x.name for x in self.fields[:i]], in_term=True)
        parent = self.parent_record
        if parent is None or not is_bare_parent(parent):
            check_type_parameters_used(self.type_parameters,
                                       [f.type for f in self.fields] + ([parent] if parent is not None else []))

    # --- the store (§1): the authored fields in the `unicode` spelling, the construct's shape, `parent` a
    # None-valued row when there is none; every row read with `rows.get`, so that a missing one is refused at start

    def to_store(self, rows):
        rows.put("english", self.english)
        rows.put("type_parameters", [p.image() for p in self.type_parameters])
        rows.put("type_name", self.name)
        rows.put("parent", self.parent_record.unicode if self.parent_record is not None else None)
        rows.put("fields", [{"name": f.name.unicode, "type": f.type.unicode} for f in self.fields])

    @classmethod
    def from_store(cls, config, rows):
        parent_record = rows.get("parent")
        return cls(config.parent, config.state, rows.get("english"), type_parameters_of(rows.get("type_parameters")),
                   rows.get("type_name"),
                   IsaTerm.from_agent(parent_record) if parent_record is not None else None,
                   tuple(Field(IsaTerm.from_agent(f["name"]), IsaTerm.from_agent(f["type"])) for f in rows.get("fields")))

    # --- evaluation (§6)

    def message(self) -> Any:
        """The definition as `TAT.Record.evaluate` unpacks it (§6): the type
        parameters with their sorts, the type's name, `parent` as the node
        holds it and, when it is bare, its applied form with the sentence
        refusing a type parameter the fields leave unused, if any, and the
        fields with their types — each piece of Isabelle text in its
        `ascii`."""
        parent = self.parent_record
        return (type_parameters_wire(self.type_parameters),
                self.name,
                None if parent is None
                else (parent.ascii, (applied_parent(parent, self.type_parameters).ascii, self._unused_by_fields())
                                    if is_bare_parent(parent) else None),
                [(f.name.ascii, f.type.ascii) for f in self.fields])

    def _unused_by_fields(self) -> str | None:
        """COMMON.md §4's sentence for the first type parameter no field's
        type uses, in `ascii`; None when every one is used."""
        try:
            check_type_parameters_used(self.type_parameters, [f.type for f in self.fields])
        except InvalidField as e:
            return ascii_of_unicode(str(e))
        return None

    async def _eval_opr(self):
        """One transition, the command on the input slot's state into the
        resulting slot (§6): the messages make the node an obstacle; none
        is `Ready`, and a bare `parent` the command took applied is
        corrected to that form, every agent shown the node anew
        (ARCHITECTURE §6.1)."""
        messages, applied = await isabelle_driver.call(
            self.forest().conversation, "TAT.Record.evaluate",
            (self.state.to_msgpack(), self.resulting_state().to_msgpack(), self.message()))
        if not messages and applied:
            self.parent_record = applied_parent(self.parent_record, self.type_parameters)
            self.forest().conversation.forget_node(self.identity)
        return status_of_errors(messages)

    # --- what it prints (§8) and emission (§5)

    def _definition(self, write: Callable[[str | IsaTerm], str]) -> tuple[str, list[str]]:
        """The head — the type's head by `type_head_text`, `=`, `parent` as
        the node holds it and `+` when given — and the fields' texts, every
        piece through `write`: the theory's `print_name` for the file, the
        module-level one for the agent, where every name, an identifier,
        comes out bare."""
        head = type_head_text(self.type_parameters, self.name, None, write) + " ="
        if self.parent_record is not None:
            head += f" {write(self.parent_record)} +"
        return head, [f"{write(f.name)} :: {write(f.type)}" for f in self.fields]

    shows_every_field = True                # §8: at a quickview's focus too

    def print_fields(self, indent, out, mode, depth):
        """§8, under `Recall` at depths 0 and 1 and at a quickview's focus:
        the definition, one line, against no keyword, and `english`."""
        head, fields = self._definition(print_name)
        emit_lines(indent, out, "\n".join([" ".join([head, *fields]), self.english]))
        return False

    def emit(self, indent, out):
        emit_lines(indent, out, text_line(self.english))
        head, fields = self._definition(self.enclosing(Theory).print_name)
        emit_lines(indent, out, "\n".join([f"{self.kind} {head}", *(f"  {f}" for f in fields)]))
        return indent
