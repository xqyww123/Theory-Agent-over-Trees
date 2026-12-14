"""`concept_rules` (CONCEPT_RULES.md), with no Isabelle: what the tool is
registered with against the document's description and schema (§2), and
the layout (§3, §4) — the sections, the headers in their number, the
warning, the seen set, a proposition's fault in its section.  The body
and the callback are not built (§5).
Run: python -m pytest test/test_concept_rules.py
"""

import json

import jsoncomment
import pytest

from baselines import DOCS, fenced_blocks, stated
from Isabelle_RPC_Host.unicode import IsaTerm
from isabelle_theory_agent import mcp
from isabelle_theory_agent.exceptions import InvalidField
from isabelle_theory_agent.plugin import check_call, validate_call_schema
from isabelle_theory_agent.std import concept_rules
from isabelle_theory_agent.std.concept_rules import (
    Group, No_Constant, Read, Rule, Rules, Unreadable, layout, propositions_of)

CR = DOCS / "CONCEPT_RULES.md"
ONE, TWO, WITH_PREMISE, OTHER_LINES = fenced_blocks(CR, "3.")
UNREADABLE, NO_CONSTANT, BESIDE = fenced_blocks(CR, "4.")
[SHOWN_EARLIER, AND_MORE, NO_RULE] = OTHER_LINES


def rule(name: str, statement: str) -> Rule:
    """A rule as the callback gives it: Isabelle's text, in its spelling."""
    return Rule(IsaTerm.from_isabelle(name), IsaTerm.from_isabelle(statement))


CENTER = rule("center_comm", r"group G \<Longrightarrow> comm_group (center G)")
QUOT = rule("quot_comm", r"comm_group G \<Longrightarrow> normal N G \<Longrightarrow> comm_group (quot G N)")
UNNAMED = rule("", r"group K \<Longrightarrow> abelian K \<Longrightarrow> comm_group K")
TO_GROUP = rule("comm_group_group", r"comm_group G \<Longrightarrow> group G")
CARRIER = rule("subgroup_carrier", r"subgroup H G \<Longrightarrow> carrier H \<subseteq> carrier G")
COMM_GRP = No_Constant(IsaTerm.from_isabelle("comm_grp"))


def line(rule: Rule) -> str:
    """A rule's line in full (§3), the key under which it is seen less the
    indent."""
    return "  " + (f"{rule.name.unicode}: " if rule.name else "") + rule.statement.unicode


def group(*rules: Rule, more: int = 0) -> Group:
    """The rules given, `more` further ones applying beyond them."""
    return Group(tuple(rules), len(rules) + more)


def read(backward: Group = group(), forward: Group = group(), has_premise: bool = False) -> Read:
    return Read(has_premise, Rules(backward, forward))


def seen_of(*rules: Rule) -> set[str]:
    """The seen set of an agent this tool printed `rules` to, in full."""
    return {line(r).strip() for r in rules}


def laid_out(propositions, answers, seen=None) -> list[str]:
    """The answer's lines for the propositions as the call gives them, for
    an agent whose seen set is `seen`, a fresh one by default."""
    seen = set() if seen is None else seen
    return layout(propositions_of(propositions), answers, seen.__contains__, seen.add).split("\n")


def numbered(n: int) -> list[Rule]:
    return [rule(f"r{i}", rf"p{i} G \<Longrightarrow> comm_group G") for i in range(n)]


# --- what the tool is registered with (§2) -----------------------------------

def test_the_description_and_the_schema_are_the_document_s():
    """§2: the document shows the schema as it is advertised, `location`
    added last by the framework; without it, it is what the tool
    registers, and `location` is `move`'s with a required `evaluate` under
    the tool's own description."""
    schema, _ = fenced_blocks(CR, "2.")
    advertised = jsoncomment.JsonComment().loads("\n".join(schema))
    assert stated(CR, "Tool description") == [concept_rules.DESCRIPTION]
    assert concept_rules.NAME == "concept_rules" and concept_rules.AT_MOST == 40
    assert list(advertised["properties"])[-1] == "location" == advertised["required"][-1]
    location = advertised["properties"].pop("location")
    advertised["required"].remove("location")
    assert advertised == concept_rules.SCHEMA
    assert location.pop("description") == concept_rules.LOCATION_DESCRIPTION
    assert location["properties"].popitem() == ("evaluate", {
        "type": "boolean", "description": "Whether to evaluate up to the location if it is not evaluated yet"})
    assert location.pop("required") == ["position", "node_id", "evaluate"]
    move = mcp._schema("move")["properties"]["location"]
    assert location == {key: value for key, value in move.items() if key not in ("description", "required")}


def test_the_schema_passes_the_framework_s_checks_and_an_empty_list_is_refused():
    """§2, §4: the advertised schema is of the tools' closed grammar, the
    document's call is well-formed, and an empty `propositions` is refused
    by the sentence every tool shares (TOOL_SCHEMAS.md §4)."""
    schema, call = fenced_blocks(CR, "2.")
    advertised = jsoncomment.JsonComment().loads("\n".join(schema))
    arguments = json.loads("\n".join(call))
    validate_call_schema(advertised, concept_rules.NAME)
    validate_call_schema(concept_rules.SCHEMA, concept_rules.NAME)
    check_call(advertised, concept_rules.NAME, arguments)
    with pytest.raises(InvalidField) as e:
        check_call(advertised, concept_rules.NAME, {**arguments, "propositions": []})
    assert str(e.value) == "The argument `propositions` must not be empty."


# --- the sections and the groups (§3) ----------------------------------------

def test_one_proposition_is_answered_without_its_line():
    assert laid_out(["comm_group (center G)"], [read(group(CENTER))]) == ONE


def test_several_propositions_are_sections_and_a_later_one_abridges_an_earlier_one():
    """§3's second example: each section under its proposition, an empty
    line between two; the rule the first section printed in full is named
    in the second, the rule without a name printed again."""
    assert laid_out(["comm_group ?G", "comm_group (center G)"],
                    [read(group(CENTER, QUOT, UNNAMED)), read(group(CENTER, UNNAMED))]) == TWO


def test_a_proposition_s_line_is_the_proposition_as_tat_keeps_an_authored_term():
    """§3: runs of white space one space, so a proposition written over
    several lines opens its section in one."""
    assert propositions_of(["comm_group\n  (center  G)"]) == (IsaTerm.from_agent("comm_group (center G)"),)
    assert laid_out(["comm_group\n  (center  G)", " p\t"], [read(group(CENTER)), read()]) == [
        "proposition: comm_group (center G)", *ONE, "", "proposition: p", NO_RULE]


def test_isabelle_s_text_is_written_in_the_unicode_spelling():
    """§3: a rule's name and statement arrive in Isabelle's spelling and
    are written, and seen, as the agent reads them — a renamed variable of
    a concept's block as `𝒮'`."""
    in_block = rule(r"group.center\<^sub>1", r"group \<S>' \<Longrightarrow> comm_group (center \<S>')")
    seen: set[str] = set()
    assert laid_out(["p"], [read(group(in_block))], seen) == [
        "Backward rule:", "  group.center₁: group 𝒮' ⟹ comm_group (center 𝒮')"]
    assert seen == {"group.center₁: group 𝒮' ⟹ comm_group (center 𝒮')"}
    assert laid_out(["p"], [read(group(in_block))], seen) == ["Backward rule:", "  shown earlier: group.center₁"]
    assert laid_out(["p"], [Read(False, No_Constant(IsaTerm.from_isabelle(r"\<phi>")))]) == [
        "The proposition's head `φ` is not a constant here."]
    assert laid_out(["p"], [Unreadable((IsaTerm.from_isabelle(r"Undefined constant: \<phi>"),))]) == [
        concept_rules.UNREADABLE, "Undefined constant: φ"]


def test_a_header_s_noun_is_in_the_number_of_all_the_rules_that_apply():
    """§3: `rule` for exactly one, `rules` for more, each direction; the
    number is of all the rules, not of the lines under the header."""
    assert laid_out(["p"], [read(group(CENTER), group(CARRIER))])[::2] == ["Backward rule:", "Forward rule:"]
    assert laid_out(["p"], [read(group(CENTER, QUOT), group(CARRIER, UNNAMED))])[::3] == [
        "Backward rules:", "Forward rules:"]
    assert laid_out(["p"], [read(group(CENTER, more=1))]) == ["Backward rules:", line(CENTER), "  and 1 more"]
    assert laid_out(["p"], [read(group(CENTER))], seen_of(CENTER)) == ["Backward rule:", "  shown earlier: center_comm"]


def test_a_group_without_a_rule_is_left_out_and_a_section_without_a_rule_says_so():
    assert laid_out(["p"], [read(forward=group(CARRIER))]) == ["Forward rule:", line(CARRIER)]
    assert laid_out(["p"], [read(group(TO_GROUP))]) == ["Backward rule:", line(TO_GROUP)]
    assert laid_out(["p"], [read()]) == [NO_RULE]


def test_a_rule_s_line_is_its_name_and_statement_or_the_statement_alone():
    assert laid_out(["p"], [read(group(QUOT, UNNAMED))]) == [
        "Backward rules:", "  quot_comm: comm_group G ⟹ normal N G ⟹ comm_group (quot G N)",
        "  group K ⟹ abelian K ⟹ comm_group K"]


def test_the_rules_beyond_those_given_are_counted_in_a_last_line():
    """§3: the callback gives the first 40 and the count of all; exactly
    40 has no last line."""
    forty = numbered(40)
    full = ["Backward rules:", *(line(r) for r in forty)]
    assert laid_out(["p"], [read(group(*forty))]) == full
    assert laid_out(["p"], [read(group(*forty, more=12))]) == [*full, AND_MORE]


# --- the warning (§3) --------------------------------------------------------

def test_a_proposition_with_a_premise_is_answered_under_the_warning():
    """§3's third example; with no rule; above a head that is no constant
    (§4); in a section of several, under the proposition's line; and none
    for a proposition without a premise."""
    warning = WITH_PREMISE[0]
    assert warning == concept_rules.RULE_GIVEN
    assert laid_out(["subgroup H G ⟹ group H"],
                    [read(group(TO_GROUP), group(CARRIER), has_premise=True)]) == WITH_PREMISE
    assert laid_out(["p ⟹ q"], [read(has_premise=True)]) == [warning, NO_RULE]
    assert laid_out(["comm_grp G ⟹ q"], [Read(True, COMM_GRP)]) == [warning, *NO_CONSTANT]
    assert laid_out(["p ⟹ q", "comm_group (center G)"], [read(has_premise=True), read(group(CENTER))]) == [
        "proposition: p ⟹ q", warning, NO_RULE, "", "proposition: comm_group (center G)", *ONE]
    assert warning not in laid_out(["p"], [read(group(CENTER), group(CARRIER))])


# --- the seen set (§3) -------------------------------------------------------

def test_a_named_rule_printed_in_full_is_named_in_a_later_call():
    seen: set[str] = set()
    assert laid_out(["comm_group ?G"], [read(group(CENTER, QUOT))], seen) == [
        "Backward rules:", line(CENTER), line(QUOT)]
    assert seen == seen_of(CENTER, QUOT)
    assert laid_out(["comm_group ?G"], [read(group(CENTER, QUOT))], seen) == ["Backward rules:", SHOWN_EARLIER]


def test_a_rule_without_a_name_is_printed_in_full_every_time_and_never_recorded():
    seen: set[str] = set()
    for _ in range(2):
        assert laid_out(["p"], [read(group(UNNAMED))], seen) == ["Backward rule:", line(UNNAMED)]
    assert seen == set()


def test_a_group_s_lines_come_in_full_then_the_names_shown_then_the_count():
    """§3: the three kinds of line in their order, whatever the rules'
    order; the rules in full, and the names shown, each keep the order the
    package uses them in."""
    assert laid_out(["p"], [read(group(QUOT, UNNAMED, CENTER, TO_GROUP, more=12))], seen_of(CENTER, QUOT)) == [
        "Backward rules:", line(UNNAMED), line(TO_GROUP), "  shown earlier: quot_comm, center_comm", AND_MORE]


def test_a_rule_whose_statement_or_name_changed_is_not_shown():
    changed = rule("center_comm", r"monoid G \<Longrightarrow> comm_group (center G)")
    renamed = rule("center_commutes", CENTER.statement.ascii)
    assert laid_out(["p"], [read(group(changed, renamed))], seen_of(CENTER)) == [
        "Backward rules:", line(changed), line(renamed)]


def test_a_rule_shown_as_a_backward_rule_is_named_as_a_forward_rule_too():
    """§3: what a rule prints as depends on the rule and the location
    alone, so one rule listed in both groups is printed once."""
    assert laid_out(["p"], [read(group(CENTER), group(CENTER))]) == [
        *ONE, "Forward rule:", "  shown earlier: center_comm"]


# --- a proposition's fault (§4) ----------------------------------------------

def test_a_proposition_s_fault_is_its_section():
    """§4: Isabelle's message under TAT's line, every line of it; a head
    that is no constant; and a fault beside an answered proposition."""
    assert UNREADABLE[0] == concept_rules.UNREADABLE
    assert laid_out(["comm_group (G :: grp)"],
                    [Unreadable(tuple(IsaTerm.from_isabelle(m) for m in UNREADABLE[1:]))]) == UNREADABLE
    assert laid_out(["p"], [Unreadable((IsaTerm.from_isabelle("Inner syntax error"),
                                        IsaTerm.from_isabelle("Failed to parse prop")))]) == [
        UNREADABLE[0], "Inner syntax error", "Failed to parse prop"]
    assert laid_out(["comm_grp G"], [Read(False, COMM_GRP)]) == NO_CONSTANT
    assert laid_out(["comm_grp G", "comm_group (center G)"], [Read(False, COMM_GRP), read(group(CENTER))]) == BESIDE
