"""`write_experience`: save a formalization experience (WRITE_EXPERIENCE.md)."""

import itertools

from Isabelle_RPC_Host.universal_key import universal_key
from Isabelle_Semantic_Embedding.experience_store import (
    DUPLICATE_THRESHOLD, Embedding_Failed, Empty_Field, Pending_Refusal, Possible_Duplicate, Saved, Updated,
    write_experience)
from Isabelle_Semantic_Embedding.semantics import SemanticRecord

from ..configuration import Configuration
from ..exceptions import InvalidField, TAT_InternalError
from ..model import JSON_Schema
from ..plugin import TAT_tool, Tool_Call

NAME = "write_experience"
DESCRIPTION = ("Save an experience of formalizing in Isabelle so that later work can reuse it. When you hit a"
               " pitfall and find the way around it, save the lesson. Note: what you save must generalize to a"
               " class of formalization problems. Do not save a trick for proof steps or a fact that holds for"
               " this project only.")
SCHEMA: JSON_Schema = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "A short, stable, descriptive identifier for this experience;"
                                                  " reuse the same name to update it."},
        "when_to_use": {"type": "string", "description": (
            "English description of WHEN to use this experience: the kind of notion or statement being"
            " formalized. Wrap Isabelle constants and formulas in backticks. E.g. \"Stating a property of the"
            " cardinality `card A` of a set that may be infinite.\"")},
        "experience": {"type": "string", "description": (
            "What to do and what to avoid, and why. E.g. \"`card A` is 0 for an infinite set `A`; add the"
            " premise `finite A` to a statement about `card A`.\"")},
    },
    "required": ["name", "when_to_use", "experience"],
    "additionalProperties": False,
}
# The guidance while writing is on (§5), registered by the package
GUIDE = ("### Formalization experiences\n\n"
         "When you hit a pitfall and find the way around it, save the lesson with `write_experience`.")
EMBEDDING_FAILED = "**The experience was NOT written.** The embedding service failed; try again later."

# A refusal's mark in the seen set, a string no earlier refusal had (§3)
_refusals = itertools.count(1)


def offered(configuration: Configuration) -> bool:
    return configuration.write_experience


@TAT_tool(name=NAME, description=DESCRIPTION, schema=SCHEMA, when=offered)
async def run(call: Tool_Call) -> str:
    """One write (§3). `agent_state` holds the agent's created experiences and
    its pending refusal with the refusal's mark; the refusal counts only once
    its mark is `seen`, for a given-up call keeps `agent_state` and loses its marks."""
    name, state = call.arguments["name"], call.agent_state
    created: dict[str, universal_key] = state.setdefault("created", {})
    kept: tuple[Pending_Refusal, str] | None = state.get("pending")
    outcome, refusal = await write_experience(
        call.conversation.connection, call.slot.to_msgpack(), "formalization", name,
        call.arguments["when_to_use"], call.arguments["experience"], patterns=None, created=created,
        pending=kept[0] if kept is not None and call.seen(kept[1]) else None)
    match outcome:
        case Saved():
            state["pending"] = None
            return f"Saved experience `{name}`."
        case Updated():
            state["pending"] = None
            return f"Updated experience `{name}`."
        case Possible_Duplicate(overlap):
            assert refusal is not None
            mark = f"refusal {next(_refusals)}"
            call.mark_seen(mark)
            state["pending"] = refusal, mark
            return duplicate_refusal(name, overlap)
        case Empty_Field(field):
            raise InvalidField(field, "must not be empty")
        case Embedding_Failed():
            return EMBEDDING_FAILED
        case _:
            raise TAT_InternalError(f"write_experience answered {outcome!r}")


def duplicate_refusal(name: str, overlap: list[tuple[universal_key, SemanticRecord]]) -> str:
    """AoA's refusal (`_render_dup_rejection`) in TAT's words: an experience,
    TAT's tool, no patterns. The overwriting option names only what can be
    overwritten, which a declared experience cannot."""
    n = len(overlap)
    declared = sum(bool(record.declared) for _, record in overlap)
    lines = [f"**The experience was NOT written.** {n} existing {'experience' if n == 1 else 'experiences'}"
             f" may overlap with yours (semantic relevance > {DUPLICATE_THRESHOLD:g}):", ""]
    for _, record in overlap:
        mark = " (declared in a theory; it cannot be overwritten)" if record.declared else ""
        lines += [f"- experience `{record.name}`{mark}:", *_field("When to use", record.interpretation),
                  *_field("Experience", record.experience), ""]
    lines.append(f"- If you are confident yours is genuinely **new** (not covered above), call `{NAME}` again"
                 f" with the same name (`{name}`) to save it.")
    if declared == 0:
        lines.append(f"- If one of the above **is** the right experience but is not comprehensive enough, call"
                     f" `{NAME}` again using **that experience's exact `name`** to overwrite and improve it.")
    elif declared < n:
        lines.append(f"- If one of the above that can be overwritten **is** the right experience but is not"
                     f" comprehensive enough, call `{NAME}` again using **that experience's exact `name`** to"
                     " overwrite and improve it.")
    lines.append("- Otherwise, don't save this one.")
    return "\n".join(lines)


def _field(label: str, text: str) -> list[str]:
    """A field of an experience in a refusal: a one-line text after its label,
    a longer one under it, one level deeper."""
    lines = text.strip().split("\n")
    if len(lines) == 1:
        return [f"    - {label}: {lines[0]}"]
    return [f"    - {label}:", *(f"        {line}".rstrip() for line in lines)]
