"""`concept_rules`, the tool of the plugin `Isabelle_Std` that lists the
reasoning rules about concepts applying to a proposition
(CONCEPT_RULES.md): what the tool is registered with (§2), the callback's
answer as the layout takes it (§5), and the layout (§3).  The plugin does
not import this module yet: the body that registers the tool waits for
the framework's tool registration and for the callback (§5)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from Isabelle_RPC_Host.unicode import IsaTerm

from ..model import INDENT, JSON_Schema
from .common import normalised

NAME = "concept_rules"
DESCRIPTION = "List the reasoning rules about concepts that apply to a proposition."
# the description of the property `location`, which the framework adds to the schema (§2)
LOCATION_DESCRIPTION = "The position at which the rules are looked up."
SCHEMA: JSON_Schema = {
    "type": "object",
    "properties": {
        "propositions": {"type": "array", "minItems": 1,
                         "items": {"type": "string",
                                   "description": "An Isabelle proposition. Use `_` or `?variable` for patterns."}},
    },
    "required": ["propositions"],
    "additionalProperties": False,
}
AT_MOST = 40                # the rules of a group the callback is asked for (§3)

RULE_GIVEN = "You should provide a proposition but provided a rule."
NO_RULE = "No reasoning rule applies."
UNREADABLE = "The proposition cannot be read here:"


@dataclass(frozen=True)
class Rule:
    name: IsaTerm           # as Isabelle writes the fact's name at the location; empty for a rule without one
    statement: IsaTerm      # printed at the location, on one line


@dataclass(frozen=True)
class Group:
    """The rules of one direction that apply: the first `AT_MOST` of them
    in the order the package uses them, and the number of all."""
    rules: tuple[Rule, ...]
    count: int


@dataclass(frozen=True)
class Rules:
    backward: Group         # of the conclusion, as a goal
    forward: Group          # of the first premise, as a fact; of the proposition itself when it has no premise


@dataclass(frozen=True)
class No_Constant:
    head: IsaTerm           # the head that is no constant, printed


@dataclass(frozen=True)
class Read:
    has_premise: bool
    reading: Rules | No_Constant


@dataclass(frozen=True)
class Unreadable:
    message: tuple[IsaTerm, ...]        # Isabelle's message, its lines


Answer = Read | Unreadable


def propositions_of(texts: Sequence[str]) -> tuple[IsaTerm, ...]:
    """The call's propositions as TAT keeps an authored term (§3): the
    body sends their `ascii`, the layout writes their `unicode`."""
    return tuple(IsaTerm.from_agent(normalised(text)) for text in texts)


def layout(propositions: Sequence[IsaTerm], answers: Sequence[Answer],
           seen: Callable[[str], bool], mark_seen: Callable[[str], None]) -> str:
    """The tool's answer (§3): one section a proposition, in the call's
    order, each opened by its proposition when there are several.  `seen`
    and `mark_seen` read and write the calling agent's record of the rules
    this tool printed in full, a mark in effect at once, so a later section
    abridges what an earlier one printed."""
    sections = [_section(answer, seen, mark_seen) for answer in answers]
    if len(sections) == 1:
        return "\n".join(sections[0])
    return "\n\n".join("\n".join([f"proposition: {proposition.unicode}", *section])
                       for proposition, section in zip(propositions, sections, strict=True))


def _section(answer: Answer, seen: Callable[[str], bool], mark_seen: Callable[[str], None]) -> list[str]:
    """A proposition's lines: its fault; or, under the warning when it has
    a premise, its groups, a group without a rule left out."""
    if isinstance(answer, Unreadable):
        return [UNREADABLE, *(line.unicode for line in answer.message)]
    warning = [RULE_GIVEN] if answer.has_premise else []
    reading = answer.reading
    if isinstance(reading, No_Constant):
        return [*warning, f"The proposition's head `{reading.head.unicode}` is not a constant here."]
    groups = [*_group("Backward", reading.backward, seen, mark_seen),
              *_group("Forward", reading.forward, seen, mark_seen)]
    return [*warning, *(groups or [NO_RULE])]


def _group(direction: str, group: Group, seen: Callable[[str], bool], mark_seen: Callable[[str], None]) -> list[str]:
    """A group's lines: the header, its noun in the number of all the
    rules; the rules not yet shown and those without a name, in full; the
    names of the rules shown; the count of the rules beyond `group.rules`.
    A rule's key in the seen set is its line, so a rule whose name or
    statement changed is not shown."""
    if not group.count:
        return []
    full, shown = [], []
    for rule in group.rules:
        if not rule.name:
            full.append(rule.statement.unicode)
            continue
        line = f"{rule.name.unicode}: {rule.statement.unicode}"
        if seen(line):
            shown.append(rule.name.unicode)
        else:
            full.append(line)
            mark_seen(line)
    more = group.count - len(group.rules)
    return [f"{direction} {'rule' if group.count == 1 else 'rules'}:",
            *(INDENT + line for line in full),
            *([f"{INDENT}shown earlier: {', '.join(shown)}"] if shown else []),
            *([f"{INDENT}and {more} more"] if more else [])]
