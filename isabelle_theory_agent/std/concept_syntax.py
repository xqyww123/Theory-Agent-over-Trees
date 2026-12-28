"""`concept_syntax`: concept-parameterized syntax at a location (CONCEPT_SYNTAX.md)."""

from collections.abc import Callable, Sequence

from Isabelle_RPC_Host.unicode import IsaTerm

from .. import isabelle_driver
from ..exceptions import InvalidField
from ..model import Isar_State_Slot, JSON_Schema
from ..plugin import TAT_tool, Tool_Call
from .common import check_no_dummy_type, normalised
from .statement import STRUCTURE_FIELDS, Structure_Premise, Structure_RawAST

NAME = "concept_syntax"
DESCRIPTION = ("List the concept-parameterized syntax resolution of the subscript-free symbols"
               " under the given implicit structures")
LOCATION_DESCRIPTION = "The position at which the symbols are resolved. It gives the implicit structures activated there."
ONLY_DESCRIPTION = ("if provided, list only the syntax of the provided symbols (like `*`) and short names"
                    " (like `carrier`), regardless of `show_short_names`; otherwise, list all")
SCHEMA: JSON_Schema = {
    "type": "object",
    "properties": {
        "show_short_names": {
            "type": "boolean", "description": "Whether to also list the subscript-free short names, e.g. `carrier`"},
        "only": {"type": "array", "description": ONLY_DESCRIPTION, "items": {"type": "string"}},
        "additional_structures": {
            "type": "array",
            "description": "additional implicit structures, with priority over later ones and those activated at the location",
            "items": {"type": "object", "properties": STRUCTURE_FIELDS,
                      "required": list(STRUCTURE_FIELDS), "additionalProperties": False}},
    },
    "required": ["show_short_names"],
    "additionalProperties": False,
}


class Entry_Not_Read(InvalidField):
    """The first additional structure Isabelle could not read (§4)."""

    def __init__(self, index: int, message: str):
        super().__init__(f"additional_structures[{index}]", message)

    def _cause(self) -> str:
        return f"The argument `{self.field}` cannot be read here:\n{self.reason}"


def unicode_text(lines: Sequence[str]) -> str:
    """Isabelle's lines, joined, in unicode; shared with ConceptContext's notice."""
    return "\n".join(IsaTerm.from_isabelle(line).unicode for line in lines)


def layout(lines: Sequence[str], show_short_names: bool, unmatched: Sequence[str] = ()) -> str:
    """The answer (§3): the lines, then a line for each entry of `only`
    that selects nothing; the empty-list sentence where both are empty."""
    if lines or unmatched:
        return "\n".join([*([unicode_text(lines)] if lines else []),
                          *(f"`{entry}` is not a concept-parameterized symbol or short name at this location."
                            for entry in dict.fromkeys(unmatched))])
    if show_short_names:
        return "No concept-parameterized symbol or short name at this location."
    return "No concept-parameterized symbol at this location."


async def concept_syntax(slot: Isar_State_Slot, show_short_names: bool,
                         additional_structures: Sequence[Structure_RawAST] = (), only: Sequence[str] = (),
                         *, mark_seen: Callable[[str], None]) -> str:
    """Read all additional structures and list the syntax in one round trip
    (§5), each `concept` first holding no `_` (§4); the list of the place,
    without `only`, is marked as seen (§3)."""
    structures = [Structure_Premise.of_image(entry) for entry in additional_structures]
    for i, structure in enumerate(structures):
        check_no_dummy_type(structure.concept, f"additional_structures[{i}].concept")
    props = [structure.proposition().ascii for structure in structures]
    entries = [IsaTerm.from_agent(normalised(entry)) for entry in only]
    index, lines, unmatched = await isabelle_driver.call(
        slot.conversation, "TAT.Concept_Syntax.list",
        (slot.to_msgpack(), props, show_short_names, [entry.ascii for entry in entries]))
    if index is not None:
        raise Entry_Not_Read(index, unicode_text(lines))
    answer = layout(lines, show_short_names, [entries[i].unicode for i in unmatched])
    if lines and not entries:
        mark_seen(answer)
    return answer


@TAT_tool(name=NAME, description=DESCRIPTION, schema=SCHEMA, location=LOCATION_DESCRIPTION)
async def run(call: Tool_Call) -> str:
    return await concept_syntax(call.slot, **call.arguments, mark_seen=call.mark_seen)
