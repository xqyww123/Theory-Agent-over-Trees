"""`ConceptContext`, the node class of the plugin `Isabelle_Std` for
`context <target> begin … end` (node_classes/CONCEPT_CONTEXT.md): a block
that reopens the context of an existing concept or concept instance, so
that declarations can be added to it; its ending is `end`.  It declares
nothing itself.  No proof obligation, no jobs, no `english`."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm

from ..exceptions import InvalidField
from ..model import (
    INDENT, Forest, Operation_Call, Operation_Name, Ready, Status_Message, Theory, emit_lines, print_name,
    status_of_errors)
from ..plugin import TAT_node
from . import concept_syntax
from .common import id_name, normalised
from .concept import Concept_Block
from .concept_instance import ConceptInstance

KINDS = ("concept_context",)


class ConceptContext_RawAST(TypedDict):
    kind: Literal["concept_context"]
    target: str


def unknown_target(target: IsaTerm) -> str:
    """§6's sentence for a target that names neither a concept nor a
    concept instance; the ML half writes it at the beginning."""
    return f"The target `{target.unicode}` is neither a concept nor a concept instance."


def instance_in_instance(target: IsaTerm) -> str:
    """§6's remedy for a `ConceptInstance` in an instance's context."""
    return f"`{target.unicode}` is a concept instance. Move it to theory level or into the context of a concept."


class Unknown_Target(InvalidField):
    """`gen`'s refusal of a target from which no name can be derived (§4)."""

    def __init__(self, target: IsaTerm):
        super().__init__("target", "")
        self.target_text = target

    def _cause(self) -> str:
        return unknown_target(self.target_text)


def free_name(base: str, taken: set[str]) -> str:
    """§4: `base`, or where its component is taken the first `<base>_<n>`,
    n ≥ 2, whose component is free."""
    name, n = base, 2
    while f"{KINDS[0]}_{name}" in taken:
        name, n = f"{base}_{n}", n + 1
    return name


def notice(header: str, structures: Sequence[str], syntax: Sequence[str]) -> tuple[Status_Message, ...]:
    """§6's notice from what `TAT.ConceptContext.open` answers, in Isabelle's
    spelling: the header; the structures under their line; the syntax lines
    when there are any — each a `Status_Message` whose `header` is None.
    The header is keyed by its text under the class's name, the syntax under
    the tool `concept_syntax`'s, which marks the same listing, so that each
    is shown once (§8)."""
    def keyed(text: str, name: str) -> Status_Message:
        return Status_Message(IsaTerm.from_agent(text), None, Forest.item_key(name, text))
    shown = [IsaTerm.from_isabelle(s).unicode for s in structures]
    head = ("activating the following structure:" if len(shown) == 1 else
            "activating the following structures in order:")
    messages = [keyed(IsaTerm.from_isabelle(header).unicode, "ConceptContext"),
                Status_Message(IsaTerm.from_agent("\n".join([head, *(INDENT + s for s in shown)])), None)]
    if syntax:
        messages.append(keyed(concept_syntax.unicode_text(syntax), concept_syntax.NAME))
    return tuple(messages)


@TAT_node
class ConceptContext(Concept_Block):
    construct_schema = {
        "type": "object",
        "description": "Opens the context of an existing concept or concept instance so you can add declarations to it."
                       " In Isabelle code: `context group.sub begin ... end`",
        "properties": {
            "kind": {"const": "concept_context"},
            "target": {"type": "string",
                       "description": "the name of the concept or concept instance. Example: group or group.sub"},
            "children": {"type": "array", "items": {"$ref": "#/$defs/Construct"},
                         "description": "declarations in the context"},
        },
        "required": ["kind", "target"],
        "additionalProperties": False,
    }
    argument_schema = ConceptContext_RawAST
    output_omissible = input_omissible = True
    drop_priority = 2                       # with `Theory`'s, after `Section`'s and `Session`'s (§9)

    target: IsaTerm                         # normalised (§2)
    name: str                               # derived from `target` by `gen` (§4)
    target_is_instance: bool | None         # recorded by every beginning that goes through (§6); None until one has

    def __init__(self, parent, state, target: IsaTerm, name: str):
        super().__init__(parent, state)
        self.target = target
        self.name = name
        self.target_is_instance = None

    @classmethod
    async def gen(cls, config, raw: ConceptContext_RawAST):
        """§4: `target` normalised; the name an amend's replaced node had for
        the same target, else derived from the target against the
        siblings' components; a target with no letter refused."""
        target = IsaTerm.from_agent(normalised(raw["target"]))
        old = config.replaces()
        if isinstance(old, ConceptContext) and old.target == target:
            return cls(config.parent, config.state, target, old.name)
        base = id_name(target)
        if base is None:
            raise Unknown_Target(target)
        taken = {s.id_component() for s in config.siblings()}
        return cls(config.parent, config.state, target, free_name(base, taken))

    # --- the store (§1): `name` and `target`, the latter in the `unicode` spelling; every row read with `get`, so
    #     that a missing one is refused at start

    def to_store(self, rows):
        rows.put("name", self.name)
        rows.put("target", self.target.unicode)

    @classmethod
    def from_store(cls, config, rows):
        return cls(config.parent, config.state, IsaTerm.from_agent(rows.get("target")), rows.get("name"))

    # --- evaluation (§6)

    def cannot_hold(self, descendant, depth) -> str | None:
        """§6: `Concept_Block`'s refusals, then a `ConceptInstance` in an
        instance's context; admitted while no beginning has recorded the
        target's kind."""
        remedy = super().cannot_hold(descendant, depth)
        if remedy is None and self.target_is_instance and isinstance(descendant, ConceptInstance):
            return instance_in_instance(self.target)
        return remedy

    def _beginning_opr_call(self):
        """`TAT.ConceptContext.open` with the beginning's two slots and
        `target` in `ascii`."""
        input_slot, resulting_slot = self.operation_slots(Operation_Name.BEGINNING)
        return Operation_Call("TAT.ConceptContext.open",
                              (input_slot.to_msgpack(), resulting_slot.to_msgpack(), self.target.ascii))

    def _beginning_opr_answer(self, answer):
        """The messages make the beginning an obstacle; none, and whether the
        target is an instance is recorded and the status is `Ready` with the
        notice."""
        messages, opened = answer
        if messages:
            return status_of_errors(messages)
        self.target_is_instance, (header, structures, syntax) = opened
        return Ready(notice(header, structures, syntax))

    # --- what it prints (§8)

    shows_every_field = True                # §8: `target` at a quickview's focus too

    def print_fields(self, indent, out, mode, depth):
        """Where the node is detailed (§8): `target`, keyed."""
        emit_lines(indent, out, "target: " + print_name(self.target))
        return True

    # --- emission (§5)

    def emit_beginning(self, indent, out):
        """§5: `context`, the target — bare when dotted, else through the
        theory's `print_name` —, `begin`; one empty line when the block has
        children."""
        target = self.target.unicode if "." in self.target.ascii else self.enclosing(Theory).print_name(self.target)
        emit_lines(indent, out, f"context {target} begin")
        if self.sub_nodes:
            out.write("\n")
        return indent
