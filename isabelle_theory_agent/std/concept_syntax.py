"""`concept_syntax`: concept-parameterized syntax at a location (CONCEPT_SYNTAX.md)."""

from collections.abc import Sequence

from Isabelle_RPC_Host.unicode import IsaTerm

from .. import isabelle_driver
from ..exceptions import InvalidField
from ..model import Isar_State_Slot, JSON_Schema
from ..plugin import TAT_tool, Tool_Call
from .statement import STRUCTURE_FIELDS, Structure_Premise, Structure_Premise_RawAST

NAME = "concept_syntax"
DESCRIPTION = ("List the concept-parameterized syntax resolution of the subscript-free symbols"
               " under the implicit structures at a location, optionally with additional ones")
LOCATION_DESCRIPTION = "The position at which the symbols are resolved."
SCHEMA: JSON_Schema = {
    "type": "object",
    "properties": {
        "show_short_names": {
            "type": "boolean", "description": "Whether to also list the subscript-free short names, e.g. `carrier`"},
        "additional_structures": {
            "type": "array", "description": "the additional implicit structures",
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


def layout(lines: Sequence[str], show_short_names: bool) -> str:
    if lines:
        return unicode_text(lines)
    if show_short_names:
        return "No concept-parameterized symbol or short name at this location."
    return "No concept-parameterized symbol at this location."


async def concept_syntax(slot: Isar_State_Slot, show_short_names: bool,
                         additional_structures: Sequence[Structure_Premise_RawAST] = ()) -> str:
    """Read all entries and list the syntax in one round trip (§5)."""
    props = [Structure_Premise.of_image(entry).proposition().ascii for entry in additional_structures]
    index, lines = await isabelle_driver.call(slot.conversation, "TAT.Concept_Syntax.list",
                                              (slot.to_msgpack(), props, show_short_names))
    if index is not None:
        raise Entry_Not_Read(index, unicode_text(lines))
    return layout(lines, show_short_names)


@TAT_tool(name=NAME, description=DESCRIPTION, schema=SCHEMA, location=LOCATION_DESCRIPTION)
async def run(call: Tool_Call) -> str:
    return await concept_syntax(call.slot, **call.arguments)
