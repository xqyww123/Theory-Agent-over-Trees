"""`concept_rules` (CONCEPT_RULES.md): what the tool is registered with
against the document's description and schema (§2), the layout (§3, §4)
and the body on a fake connection (§5), with no Isabelle; the callback
alone on the base heap (§5); and the tool through the std harness.
Run: python -m pytest test/test_concept_rules.py
"""

import asyncio
import json
from unittest.mock import AsyncMock

import jsoncomment
import pytest

import stand_ins
import test_session_theory as ts
from baselines import DOCS, fenced_blocks, stated
from harness import text_of
from Isabelle_RPC_Host.unicode import IsaTerm
from isabelle_theory_agent import mcp, plugin
from isabelle_theory_agent.exceptions import InvalidField
from isabelle_theory_agent.mcp_server import Claude_Code_Server
from isabelle_theory_agent.model import Isar_State_Slot
from isabelle_theory_agent.plugin import Tool_Call, check_call
from isabelle_theory_agent.std import concept_rules
from isabelle_theory_agent.std.concept_rules import (
    Group, No_Constant, Read, Rule, Rules, Unreadable, layout, propositions_of)
from ml_process import AFTER, ROOT, ml_process, ml_string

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

def test_the_tool_is_advertised_as_the_document_states_it():
    """§2, §4: a conversation that loads the plugin offers the tool under
    the document's description and schema, `location` last; the document's
    call is well-formed, and an empty `propositions` is refused by the
    sentence every tool shares (TOOL_SCHEMAS.md §4)."""
    schema, call = fenced_blocks(CR, "2.")
    advertised = jsoncomment.JsonComment().loads("\n".join(schema))
    arguments = json.loads("\n".join(call))
    loaded = plugin.load(["isabelle_theory_agent.std"])
    forest = ts.Forest_Under_Test(conn=AsyncMock(), kinds=loaded.kinds)
    [tool] = [t for t in asyncio.run(mcp.tools(forest, loaded, Claude_Code_Server)) if t.name == "concept_rules"]
    assert stated(CR, "Tool description") == [tool.description] and concept_rules.AT_MOST == 40
    assert tool.input_schema == advertised and list(tool.input_schema["properties"])[-1] == "location"
    check_call(tool.input_schema, tool.name, arguments)
    with pytest.raises(InvalidField) as e:
        check_call(tool.input_schema, tool.name, {**arguments, "propositions": []})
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


# --- the body (§5) -----------------------------------------------------------

def test_one_round_trip_for_all_propositions():
    conn = AsyncMock()
    conversation = stand_ins.conversation(conn)
    slot = Isar_State_Slot.assign(conversation)
    seen: set[str] = set()
    call = Tool_Call({"propositions": ["group (G :: φ)", "φ G ⟹ group G", "subgroup H G\n  ⟹ group H", "p"]},
                     conversation, slot, seen.__contains__, seen.add, {}, conversation.configuration, 500)
    backward = [[[r"group.view\<^sub>1", r"comm_group G \<Longrightarrow> group G"]], 1]
    forward = [[["", CARRIER.statement.ascii]], 1]
    empty = [[], 0]
    conn.raw_callback.return_value = [
        [[r"Undefined type name: \<phi>", "Failed to parse prop"], None],
        [None, [True, [r"\<phi>", None]]],
        [None, [True, [None, [backward, forward]]]],
        [None, [False, [None, [empty, empty]]]],
    ]
    answer = asyncio.run(concept_rules.run(call))
    conn.raw_callback.assert_awaited_once_with("TAT.Concept_Rules.lookup", (slot.name, [
        r"group (G :: \<phi>)", r"\<phi> G \<Longrightarrow> group G",
        r"subgroup H G \<Longrightarrow> group H", "p"], 40))
    assert answer.splitlines() == [
        "proposition: group (G :: φ)", UNREADABLE[0], "Undefined type name: φ", "Failed to parse prop", "",
        "proposition: φ G ⟹ group G", concept_rules.RULE_GIVEN,
        "The proposition's head `φ` is not a constant here.", "",
        "proposition: subgroup H G ⟹ group H", concept_rules.RULE_GIVEN,
        "Backward rule:", "  group.view₁: comm_group G ⟹ group G",
        "Forward rule:", "  subgroup H G ⟹ carrier H ⊆ carrier G", "",
        "proposition: p", NO_RULE]
    assert seen == {"group.view₁: comm_group G ⟹ group G"}


# --- the callback, with Isabelle (§5) ------------------------------------------

RULES_ML = [str(ROOT / "ML" / f) for f in ("TAT_Framework.ML", "TAT_Common_Nodes.ML")] + [
    str(ROOT / "Isabelle_Std" / "ML" / f)
    for f in ("TAT_Proof_Obligation.ML", "TAT_Mixfix.ML", "TAT_Subscript_Syntax.ML", "TAT_Theorem.ML",
              "TAT_Concept_Rules.ML")]

# Concepts and rules declared with the package's own attributes, then each
# proposition looked up, one line a case: its label and the answer.  `st` is
# the theory's state after the declarations; `in_block` a later place in
# cgrp's block, after a rule declared there; `in_mixed` a place in mixed's
# block.  `mixed`, whose assumption
# `bc` conjoins two concept facts so that their items are numbered, is
# declared as a library outside a forest would be, out of TAT_Std's
# strict mode.
CASES = AFTER + r"""
  val thy0 = Context.the_theory (Context.the_generic_context ());
  val st = state_after thy0 (cat_lines [
    "declare [[quick_and_dirty]]",
    "concept 'a mon = carrier :: \"'a set\" + mult :: \"'a \<Rightarrow> 'a \<Rightarrow> 'a\" + one :: 'a",
    "concept 'a cmon = \"'a mon\"",
    "concept 'a grp = \"'a mon\" + inv :: \"'a \<Rightarrow> 'a\"",
    "concept 'a cgrp = \"'a grp\" + assumes cm: \"cmon (grp.mon \<S>)\"",
    "concept 'a agrp = \"'a grp\" + assumes agrp_triv: \"True\"",
    "declare [[concept_strict_mode = false]]",
    "concept 'a mixed = a :: \"'a grp\" + b :: \"'a grp\" + c :: \"'a grp\"",
    "  + assumes ta: \"cgrp a\" and bc: \"cgrp b \<and> cgrp c\"",
    "declare [[concept_strict_mode]]",
    "consts center :: \"'a grp \<Rightarrow> 'a grp\"",
    "  subgroup :: \"'a grp \<Rightarrow> 'a grp \<Rightarrow> bool\"",
    "  fin :: \"'a grp \<Rightarrow> bool\"",
    "lemma center_comm [concept_intro]: \"grp G \<Longrightarrow> cgrp (center G)\" sorry",
    "lemma cgrp_agrp [concept_intro]: \"cgrp S \<Longrightarrow> agrp S\" sorry",
    "lemma sub_grp [concept_extraction]: \"subgroup H G \<Longrightarrow> grp H\" sorry",
    "lemma fin_grp [concept_extraction]: \"fin G \<Longrightarrow> grp G\" sorry"]);
  val in_block = state_after (Toplevel.theory_of st) (cat_lines [
    "context cgrp begin",
    "lemma center_in [concept_intro]: \"cgrp (center \<S>)\" sorry"]);
  val in_mixed = state_after (Toplevel.theory_of st) "context mixed begin";
  fun group_text (rules, n) =
    "[" ^ commas (map (fn ("", s) => s | (name, s) => name ^ ": " ^ s) rules) ^ "] of " ^ string_of_int n;
  fun answer_text (TAT_Concept_Rules.Unreadable lines) = "Unreadable " ^ space_implode " | " lines
    | answer_text (TAT_Concept_Rules.Read (premise, reading)) =
        (if premise then "premise; " else "") ^
        (case reading of
          TAT_Concept_Rules.No_Constant head => "No_Constant " ^ head
        | TAT_Concept_Rules.Rules (b, f) => "backward " ^ group_text b ^ "; forward " ^ group_text f);
  fun case_ st label texts at_most =
    TAT_Concept_Rules.lookup st (texts, at_most)
    |> List.app (fn a => writeln ("CASE " ^ label ^ ": " ^ answer_text a));
  val _ = case_ st "a backward rule" ["cgrp (center G)"] 40;
  val _ = case_ st "through an entailment" ["agrp (center G)"] 40;
  val _ = case_ st "a relation fact" ["subgroup H G"] 40;
  val _ = case_ st "a concept fact" ["cgrp H"] 40;
  val _ = case_ st "no forward rule by its conclusion" ["grp H"] 40;
  val _ = case_ st "a variable" ["cgrp ?G"] 40;
  val _ = case_ st "a dummy" ["cgrp _"] 40;
  val _ = case_ st "a name" ["cgrp G"] 40;
  val _ = case_ st "premises" ["subgroup H G \<Longrightarrow> fin K \<Longrightarrow> cgrp (center K)"] 40;
  val _ = case_ st "bound, two variables, with premises" ["\<And>G H. subgroup H G \<Longrightarrow> cgrp _"] 40;
  val _ = case_ st "bound, without premises" ["\<And>G. cgrp (center G)"] 40;
  val _ = case_ st "a first premise that is a rule" ["(\<And>x. fin x) \<Longrightarrow> cgrp (center G)"] 40;
  val _ = case_ st "a first premise that is no judgment" ["PROP ?Q \<Longrightarrow> cgrp (center G)"] 40;
  val _ = case_ st "unreadable" ["cgrp (G :: grrp)"] 40;
  val _ = case_ st "misspelt" ["cgrpp (center G)"] 40;
  val _ = case_ st "a variable head" ["?P G"] 40;
  val _ = case_ st "a dummy head" ["_ (center G)"] 40;
  val _ = case_ st "a first premise with a variable head" ["?P G \<Longrightarrow> cgrp G"] 40;
  val _ = case_ st "both heads no constant" ["?P G \<Longrightarrow> cgrpp G"] 40;
  val _ = case_ st "two in a call" ["cgrpp G", "cgrp (center G)"] 40;
  val _ = case_ st "at most one" ["agrp (center G)"] 1;
  val _ = case_ st "a view rule as a backward rule" ["cmon (grp.mon H)"] 40;
  val _ = case_ st "items with an index" ["mixed K"] 40;
  val _ = case_ in_block "in the block, its own fact" ["cgrp \<S>"] 40;
  val _ = case_ in_block "in the block, an earlier rule" ["cgrp (center \<S>)"] 40;
  val _ = case_ in_mixed "in mixed's block, a notation without a subscript" ["cgrp b"] 40;
  val _ = writeln "CASES DONE";
"""


@pytest.mark.isabelle(deadline=300)
async def test_the_callback_answers_the_table(std_harness, tmp_path):
    """§5's callback alone, on a raw process of the base heap: each case's
    proposition read at the theory's level or in a concept's block, and the
    answer the layout takes (§1: the rules of a goal and of a fact, a
    pattern, a proposition with premises, `⋀` in front, a notation read at
    its place; §5, step 3: a premise that is a rule; §4: the faults; §3: the
    names and the statements as printed)."""
    cases = tmp_path / "concept_rules_cases.ML"
    cases.write_text(CASES)
    files = ", ".join(ml_string(f) for f in [*RULES_ML, str(cases)])
    r = await ml_process(std_harness, f"val _ = in_theory thy0 [{files}];", logic="TAT_Std", base="TAT_Std.TAT_Std")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and "CASES DONE" in lines, (r.stdout[-3000:], r.stderr[-3000:])
    rows = [IsaTerm.from_isabelle(line.removeprefix("CASE ")).unicode for line in lines if line.startswith("CASE ")]
    assert rows == TABLE, "\n".join(rows)


TABLE = """
a backward rule: backward [center_comm: grp G ⟹ cgrp (center G)] of 1; forward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮, cgrp_agrp: cgrp S ⟹ agrp S] of 2
through an entailment: backward [center_comm: grp G ⟹ cgrp (center G), cgrp_agrp: cgrp S ⟹ agrp S] of 2; forward [agrp 𝒮 ⟹ mon 𝒮] of 1
a relation fact: backward [] of 0; forward [sub_grp: subgroup H G ⟹ grp H] of 1
a concept fact: backward [] of 0; forward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮, cgrp_agrp: cgrp S ⟹ agrp S] of 2
no forward rule by its conclusion: backward [] of 0; forward [grp.mon: grp 𝒮 ⟹ mon 𝒮] of 1
a variable: backward [center_comm: grp G ⟹ cgrp (center G), mixed.ta: mixed 𝒮 ⟹ cgrp a⇘𝒮⇙, mixed.item_rules(1): mixed 𝒮 ⟹ cgrp b⇘𝒮⇙, mixed.item_rules(2): mixed 𝒮 ⟹ cgrp c⇘𝒮⇙] of 4; forward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮, cgrp_agrp: cgrp S ⟹ agrp S] of 2
a dummy: backward [center_comm: grp G ⟹ cgrp (center G), mixed.ta: mixed 𝒮 ⟹ cgrp a⇘𝒮⇙, mixed.item_rules(1): mixed 𝒮 ⟹ cgrp b⇘𝒮⇙, mixed.item_rules(2): mixed 𝒮 ⟹ cgrp c⇘𝒮⇙] of 4; forward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮, cgrp_agrp: cgrp S ⟹ agrp S] of 2
a name: backward [] of 0; forward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮, cgrp_agrp: cgrp S ⟹ agrp S] of 2
premises: premise; backward [center_comm: grp G ⟹ cgrp (center G)] of 1; forward [sub_grp: subgroup H G ⟹ grp H] of 1
bound, two variables, with premises: premise; backward [center_comm: grp G ⟹ cgrp (center G), mixed.ta: mixed 𝒮 ⟹ cgrp a⇘𝒮⇙, mixed.item_rules(1): mixed 𝒮 ⟹ cgrp b⇘𝒮⇙, mixed.item_rules(2): mixed 𝒮 ⟹ cgrp c⇘𝒮⇙] of 4; forward [sub_grp: subgroup H G ⟹ grp H] of 1
bound, without premises: backward [center_comm: grp G ⟹ cgrp (center G)] of 1; forward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮, cgrp_agrp: cgrp S ⟹ agrp S] of 2
a first premise that is a rule: premise; backward [center_comm: grp G ⟹ cgrp (center G)] of 1; forward [] of 0
a first premise that is no judgment: premise; backward [center_comm: grp G ⟹ cgrp (center G)] of 1; forward [] of 0
unreadable: Unreadable Undefined type name: "grrp"
misspelt: No_Constant cgrpp
a variable head: No_Constant ?P
a dummy head: No_Constant _
a first premise with a variable head: premise; No_Constant ?P
both heads no constant: premise; No_Constant cgrpp
two in a call: No_Constant cgrpp
two in a call: backward [center_comm: grp G ⟹ cgrp (center G)] of 1; forward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮, cgrp_agrp: cgrp S ⟹ agrp S] of 2
at most one: backward [center_comm: grp G ⟹ cgrp (center G)] of 2; forward [agrp 𝒮 ⟹ mon 𝒮] of 1
a view rule as a backward rule: backward [cgrp.cm: cgrp 𝒮 ⟹ cmon 𝒮] of 1; forward [] of 0
items with an index: backward [] of 0; forward [mixed.ta: mixed 𝒮 ⟹ cgrp a⇘𝒮⇙, mixed.item_rules(1): mixed 𝒮 ⟹ cgrp b⇘𝒮⇙, mixed.item_rules(2): mixed 𝒮 ⟹ cgrp c⇘𝒮⇙, mixed 𝒮 ⟹ cmon (grp.mon a⇘𝒮⇙), mixed 𝒮 ⟹ cmon (grp.mon b⇘𝒮⇙), mixed 𝒮 ⟹ cmon (grp.mon c⇘𝒮⇙)] of 6
in the block, its own fact: backward [] of 0; forward [cm: cgrp 𝒮' ⟹ cmon 𝒮', cgrp_agrp: cgrp S ⟹ agrp S] of 2
in the block, an earlier rule: backward [center_comm: grp G ⟹ cgrp (center G), center_in: cgrp 𝒮' ⟹ cgrp (center 𝒮')] of 2; forward [cm: cgrp 𝒮' ⟹ cmon 𝒮', cgrp_agrp: cgrp S ⟹ agrp S] of 2
in mixed's block, a notation without a subscript: backward [item_rules(1): mixed 𝒮' ⟹ cgrp b⇘𝒮'⇙] of 1; forward [cgrp.cm: cgrp 𝒮' ⟹ cmon 𝒮', cgrp_agrp: cgrp S ⟹ agrp S] of 2
""".strip().splitlines()


# --- the tool, with Isabelle ---------------------------------------------------

@pytest.mark.isabelle(deadline=600)
async def test_the_tool_answers_at_a_location(std_conversation):
    """The tool called as an agent calls it, the rules those of lemmas
    marked `concept_rule`: after a lemma, evaluated up to by the call (§2);
    a rule shown before abridged, a fault in its section (§3, §4); and in a
    concept's block, where a rule's `𝒮'` (§3) is the rule's own variable:
    the statement as printed, given back as a lemma, is refused as covered
    by that rule (node_classes/THEOREM.md §6)."""
    from test_concept import CCOMM_GROUP, CGROUP, CMONOID
    from test_define import definition, eq
    from test_theorem import marked
    safe = {"concept_rule": {"safe": True}}
    G = (("G", "'a cgroup"),)
    async with std_conversation.client() as session:
        async def call(tool, **arguments):
            result = await session.call_tool(tool, arguments)
            return result.is_error, text_of(result)

        async def rules(position, node_id, *propositions, evaluate=False):
            return await call("concept_rules", propositions=list(propositions), location={
                "position": position, "node_id": node_id, "evaluate": evaluate})

        failed, text = await call("edit", action="append", target_id="Sessions", evaluate=False, constructs=[
            ts.session("TAT_Suite", ts.theory("TAT_Std_Rules", children=[
                CMONOID, CGROUP,
                definition("cen", (eq("cen G = G", G="'a cgroup"),), "The group itself", type="'a cgroup ⇒ 'a cgroup"),
                marked("cen_group", "cgroup (cen G)", safe, G, ("cgroup G",)),
                {**CCOMM_GROUP, "children": [marked("cen_comm", "ccomm_group (cen 𝒮)", safe)]}]))])
        assert not failed, text
        assert await rules("after", "lemma_cen_group", "cgroup (cen G)") == (True, "The location is not evaluated yet.")
        assert await rules("after", "lemma_cen_group", "cgroup (cen G)", evaluate=True) == (False, "\n".join([
            "Backward rule:", "  cen_group: cgroup G ⟹ cgroup (cen G)",
            "Forward rule:", "  cgroup.cmonoid: cgroup 𝒮 ⟹ cmonoid 𝒮"]))
        assert await rules("after", "lemma_cen_group", "cgroup (cen G)", "cgrp G") == (False, "\n".join([
            "proposition: cgroup (cen G)",
            "Backward rule:", "  shown earlier: cen_group", "Forward rule:", "  shown earlier: cgroup.cmonoid", "",
            "proposition: cgrp G", "The proposition's head `cgrp` is not a constant here."]))
        in_block = "cen_comm: ccomm_group 𝒮' ⟹ ccomm_group (cen 𝒮')"
        assert await rules("into", "concept_ccomm_group", "ccomm_group (cen 𝒮)", evaluate=True) == (False, "\n".join([
            "Backward rule:", f"  {in_block}", "Forward rule:", "  ccomm_group 𝒮' ⟹ cmonoid 𝒮'"]))
        premise, conclusion = in_block.removeprefix("cen_comm: ").split(" ⟹ ")
        failed, text = await call("edit", action="append", target_id="concept_ccomm_group", evaluate=True, constructs=[
            marked("again", conclusion, safe, (("𝒮'", "'a cgroup"),), (premise,))])
        assert not failed and f"The lemma as a concept rule is covered by the rule `{in_block}`." in text, text
