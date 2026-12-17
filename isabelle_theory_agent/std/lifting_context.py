"""`LiftingContext`, the node class of the plugin `Isabelle_Std` for
`context includes t.lifting begin … end` (node_classes/LIFTING_CONTEXT.md):
a block that opens the Lifting setup of one or more types again, so that
inside it a `lift_definition` on an opened type defines its function and
a theorem about the type is proved by `transfer`; its ending is `end`,
then `Lifting_Closing`'s two commands (COMMON.md §6) for each type the
beginning found closed and opened — the recorded `opened` —, which close
the setups again and store the block's transfer rules into the types'
bundles.  No proof obligation, no jobs, no `english`."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Literal, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm

from .. import isabelle_driver
from ..model import NON_EMPTY, RECALL, emit_lines, print_name, status_of_errors
from ..plugin import TAT_node
from .common import Lifting_Block, check_dotted_name, lifting_closing_text, normalised

KINDS = ("lifting_context",)


class LiftingContext_RawAST(TypedDict):
    kind: Literal["lifting_context"]
    name: str
    types: Annotated[list[str], NON_EMPTY]


def type_names_of(raw: list[str]) -> tuple[IsaTerm, ...]:
    """`types`, the construct's or a stored image's, each entry normalised
    (§4).  Judges nothing."""
    return tuple(IsaTerm.from_agent(normalised(text)) for text in raw)


def check_type_names(names: Sequence[IsaTerm]) -> None:
    """§4's check of `types`: each entry by COMMON.md §4's
    `check_dotted_name` under the noun `type` and the path `types[i]`, no
    two the same."""
    for i, name in enumerate(names):
        check_dotted_name(name, f"types[{i}]", names[:i], "type")


@TAT_node
class LiftingContext(Lifting_Block):
    construct_schema = {
        "type": "object",
        "description": "opens the Lifting setup of one or more subtypes (by `typedef`) or quotient types (such as fset)"
                       " again, so that lift_definition and the `transfer` tactic are available, working through the"
                       " representation of the types (the lists under fset); in Isabelle code, context includes"
                       " fset.lifting begin ... end",
        "properties": {
            "kind": {"const": "lifting_context"},
            "name": {"type": "string", "description": "the name used in the node's id"},
            "types": {"type": "array", "minItems": 1, "items": {"type": "string"},
                      "description": "the types whose Lifting setup the block opens again, each by its name"},
            "children": {"type": "array", "items": {"$ref": "#/$defs/Construct"},
                         "description": "the lift_definitions on the opened types, and any other declarations whose"
                                        " proofs need transfer"},
        },
        "required": ["kind", "name", "types"],
        "additionalProperties": False,
    }
    argument_schema = LiftingContext_RawAST
    output_omissible = input_omissible = True
    drop_priority = 1                       # after `Section`'s, with `Session`'s, before `Theory`'s (§9)

    name: str                               # in the framework's name grammar, judged by `edit` (§4)
    types: tuple[IsaTerm, ...]
    opened: tuple[IsaTerm, ...] | None      # the entries of `types` the last beginning that went through found
                                            # closed and opened (§1, §6); None until one has

    def __init__(self, parent, state, name: str, types: tuple[IsaTerm, ...],
                 opened: tuple[IsaTerm, ...] | None = None):
        super().__init__(parent, state)
        self.name = name
        self.types = types
        self.opened = opened

    @classmethod
    async def gen(cls, config, raw: LiftingContext_RawAST):
        """§4: `types` read by `type_names_of`; `name` is the framework's to
        judge."""
        return cls(config.parent, config.state, raw["name"], type_names_of(raw["types"]))

    def check_fields(self):
        """§4's field check: `types` by `check_type_names`."""
        check_type_names(self.types)

    # --- the store (§1): `name`, `types` and the recorded `opened`, the names in the `unicode` spelling, `opened`
    #     None-valued until recorded; every row read with `get`, so that a missing one is refused at start

    def to_store(self, rows):
        rows.put("name", self.name)
        rows.put("types", [t.unicode for t in self.types])
        rows.put("opened", [t.unicode for t in self.opened] if self.opened is not None else None)

    @classmethod
    def from_store(cls, config, rows):
        opened: list[str] | None = rows.get("opened")
        return cls(config.parent, config.state, rows.get("name"), type_names_of(rows.get("types")),
                   tuple(IsaTerm.from_agent(t) for t in opened) if opened is not None else None)

    # --- evaluation (§6)

    async def _eval_beginning_opr(self):
        """`TAT.LiftingContext.open` with the beginning's two slots and `types`
        in `ascii`: its messages make the beginning an obstacle, `opened`
        untouched; none, and the entries it answers — those it opened — are
        recorded as `opened`, in `types`' order."""
        input_slot, resulting_slot = self.operation_slots("beginning")
        messages, opened = await isabelle_driver.call(
            self.forest().conversation, "TAT.LiftingContext.open",
            (input_slot.to_msgpack(), resulting_slot.to_msgpack(), [t.ascii for t in self.types]))
        if not messages:
            answered = set(opened)
            self.opened = tuple(t for t in self.types if t.ascii in answered)
        return status_of_errors(messages)

    async def _eval_ending_opr(self):
        """`TAT.LiftingContext.close` with the ending's two slots and `opened`
        in `ascii` — `end`, then the two closing commands per entry, as one
        operation —: its messages make the ending an obstacle, none is
        `Ready`."""
        assert self.opened is not None          # the ending runs after a beginning that went through
        input_slot, resulting_slot = self.operation_slots("ending")
        messages = await isabelle_driver.call(
            self.forest().conversation, "TAT.LiftingContext.close",
            (input_slot.to_msgpack(), resulting_slot.to_msgpack(), [t.ascii for t in self.opened]))
        return status_of_errors(messages)

    # --- what it prints (§8) and emission (§5)

    def _beginning_text(self) -> str:
        """§5's command on one line: `context includes`, the bundles
        `t.lifting` of the entries of `types` in their order joined by
        ` and `, `begin`; the bundle's name bare (COMMON.md §6)."""
        return "context includes " + " and ".join(f"{t.unicode}.lifting" for t in self.types) + " begin"

    caption_joiner = " for "

    def caption(self, mode, depth):
        """§8: the types, joined by ` and `, where the node is detailed."""
        return " and ".join(print_name(t) for t in self.types) if self.detailed(mode, depth) else None

    def shows_every_field(self, mode, depth):
        """§8: the line holds every field where the types are on it, at a
        quickview's focus too."""
        return mode is not RECALL or super().shows_every_field(mode, depth)

    def emit_beginning(self, indent, out):
        """§5: the command; one empty line when the block has children — the
        framework writes the empty lines between siblings."""
        emit_lines(indent, out, self._beginning_text())
        if self.sub_nodes:
            out.write("\n")
        return indent

    def emit_ending(self, indent, out):
        """§5: one empty line, `end`, then the two closing commands for each
        entry of `opened`, each line at the block's indent."""
        assert self.opened is not None          # a node written is one whose beginning went through (`can_emit`)
        out.write("\n")
        emit_lines(indent, out, "\n".join(["end", *(lifting_closing_text(t.unicode) for t in self.opened)]))
        return indent
