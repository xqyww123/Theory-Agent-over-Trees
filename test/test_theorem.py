"""`Theorem` (node_classes/THEOREM.md): with no Isabelle, the schema and the
descriptions, `gen` and the field check, the statement as the node
holds, stores and prints it, the mark's eleven ways, the jobs' sentences
and `_check()`, §8's examples, the emitted text, the goal slot's place
among the node's slots, the carry on an amend; through the std harness,
the evaluation (§6) and a theorem constructed, checked, invalidated and
constructed again (§7).
Run: python -m pytest test/test_theorem.py
"""

import dataclasses
import io
import re

import jsoncomment
import pytest

import stand_ins
import test_model as tm
import test_session_theory as ts
from baselines import DOCS, fenced_blocks, fenced_lines, no_dummy_type_refusal
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode, is_identifier
from invariants import assert_invariants, assert_store_mirrors
from harness import text_of, until
from isabelle_theory_agent import compile as C, edit, isabelle_driver, jobs, model as M, plugin
from isabelle_theory_agent.configuration import Configuration
from isabelle_theory_agent.exceptions import InvalidName, RawASTError, TAT_InternalError
from isabelle_theory_agent.jobs import NOT_STARTED, PASSED, RUNNING, Failed, Succeeded
from isabelle_theory_agent.std import common, statement, theorem
from isabelle_theory_agent.std.common import Proof_Check, Proof_Job, Proof_Obligation
from isabelle_theory_agent.std.theorem import Statement, Theorem
from isabelle_theory_agent.store import Forest_Store
from test_descriptions import descriptions
from std_forest import (
    A_HASH, CLEAN, HASH, KINDS, assert_goal_hashes_stored, field_check, forest, insert, inv, refused, remove_row)
from test_launcher import compiled, files, leave, tat_new
from test_model import locked, run, slot
from test_session_theory import Forest_Under_Test, session, theory, tree_output

table = ts.table                    # the fake state slot table and the fake wire, per test
TH = DOCS / "node_classes" / "THEOREM.md"
COMMON = DOCS / "node_classes" / "COMMON.md"


def lemma(name, conclusion="length (rev xs) = length xs", english="The length of a reversed list",
          for_any=({"name": "xs", "type": "'a list"},), premises=({"name": "ne", "term": "xs ≠ []"},),
          kind="lemma"):
    return {"kind": kind, "name": name, "statement": {
        "english": english, "for_any": list(for_any), "premises": list(premises), "conclusion": conclusion}}


# §2's second example, the statement of §5's second block
COMM = {"kind": "lemma", "name": "comm", "statement": {
    "english": "Multiplication in a commutative group commutes",
    "for_any": [{"name": "G"}, {"name": "x"}, {"name": "y"}],
    "premises": [{"structure": "G", "concept": "'a comm_group", "use_syntax": True},
                 {"name": "hx", "term": "x ∈ carrier"}, {"term": "y ∈ carrier"}],
    "conclusion": "x * y = y * x"}}


# --- the schema and the descriptions (§2, §3) ------------------------------

def test_the_schema_and_the_descriptions_are_the_documents(monkeypatch):
    [schema] = fenced_blocks(TH, "2.")[2:3]
    expected = jsoncomment.JsonComment().loads(
        "\n".join(schema).replace("{ ...STATEMENT_DEFS, ...ATTRIBUTES_DEFS }", "{}"))
    expected["$defs"] = {**statement.STATEMENT_DEFS, **statement.ATTRIBUTES_DEFS}
    assert Theorem.construct_schema == expected
    assert list(theorem.KINDS) == ["lemma", "theorem", "corollary", "proposition"]
    monkeypatch.setattr(plugin, "imports", [*plugin.imports, (__name__, "Other.Thy")])   # another package's: not the plugin's
    loaded = plugin.load(["isabelle_theory_agent.std"])
    assert loaded.imports == ("TAT_Std.TAT_Std",) and loaded.kinds["lemma"] is Theorem
    long, marks = fenced_blocks(TH, "3.")
    assert sorted(descriptions(Theorem.construct_schema)) == sorted(long + 2 * [long[-1]] + marks)  # the last thrice (§3)


# --- `gen` (§4) --------------------------------------------------------------

def test_gen_keeps_the_statement_normalised_as_isaterms():
    """§2: every piece of Isabelle text — the names too — and `english`
    normalised once."""
    f, x = forest(lemma("rev_length", conclusion="length  (rev xs)\n= length xs", english="The length\nof a list",
                        for_any=({"name": " xs ", "type": "'a\n list"},), premises=({"name": "ne\t", "term": "xs ≠ []"},)))
    (p,) = x.sub_nodes
    assert isinstance(p, Theorem) and (p.kind, p.name) == ("lemma", "rev_length")
    assert p.statement.english == "The length of a list"
    assert p.statement.conclusion.unicode == "length (rev xs) = length xs"
    assert p.statement.conclusion.ascii == "length (rev xs) = length xs"
    [v] = p.statement.for_any
    assert (v.name.unicode, v.type.unicode) == ("xs", "'a list")
    [ne] = p.statement.premises
    assert (ne.name.unicode, ne.term.unicode, ne.term.ascii) == ("ne", "xs ≠ []", "xs \\<noteq> []")
    assert isinstance(p, Proof_Obligation) and p.goal_state is not p.state
    assert p.goal_state in p._states_inside() and p._slots_written_by(M.Operation_Name.THE_OPERATION) == (p.goal_state,)
    assert f.id_of(p) == "lemma_rev_length" and p.statement.structure() == (
        [("xs", "'a list")], [("ne", "xs \\<noteq> []", False)], "length (rev xs) = length xs", [])
    assert p.goal_structure() == p.statement.structure()                 # COMMON §3; §4, §6
    assert p.message() == (("lemma", "rev_length", *p.goal_structure()), (False, None, None, None, None), [])
    inv(f)
    # an untyped variable, no premises
    (q,) = insert(f, x, 1, [lemma("q", for_any=({"name": "n"},), premises=())])
    assert q.statement.for_any[0].type is None and q.statement.premises == ()


def test_gen_refuses_as_section_4_says():
    """§4's `gen` refuses only the fact name outside its grammar
    (RENDER_BASELINES §2's line), before any field is judged; a construct
    the field check refuses is accepted; a missing field is the
    framework's."""
    f, x = forest()
    [invalid] = [line for line in fenced_lines(DOCS / "RENDER_BASELINES.md", "2.")
                 if line.startswith("`rev-length` is not a valid fact name")]
    e = refused(f, x, [lemma("rev-length")], InvalidName)
    assert (e.name, e.grammar) == ("rev-length", "fact name") and str(e) == "At `constructs[0]`: " + invalid
    for name in ("1st", "rev_", "rev length", "x'y-"):
        assert refused(f, x, [lemma(name)], InvalidName).grammar == "fact name"     # the class's sentence, not the framework's
    assert refused(f, x, [lemma("rev-length", for_any=({"name": "1x"},))], InvalidName).grammar == "fact name"
    (bad,) = insert(f, x, 0, [lemma("p", for_any=({"name": "1x"}, {"name": "1x"}))])   # the field check's to refuse
    run(locked(f, edit.delete(bad)))
    refused(f, x, [{"kind": "lemma", "name": "p", "statement": {"english": "e"}}], RawASTError)
    assert x.sub_nodes == []
    inv(f)


def test_the_field_check_refuses_as_section_4_says():
    """§4's field check, by the shared statement check: the identifiers and
    the repeated names (TH §4's fenced lines), each told alone, no path
    before it; a premise's name may end with an underscore; under two
    faults the `for_any` first."""
    f, x = forest()
    identifier, binds, _ = fenced_lines(TH, "4.")
    [invalid] = [line for line in fenced_lines(DOCS / "RENDER_BASELINES.md", "2.")
                 if line.startswith("`rev-length` is not a valid fact name")]
    for name in ("1x", "x_", "x y"):                       # one sentence, the grammar text the fact name's
        e = field_check(f, x, [lemma("p", for_any=({"name": name},))])
        assert str(e) == identifier and e.field == "statement.for_any[0].name", name
    assert identifier.endswith(": it " + invalid.split(": a fact name ")[1])
    e = field_check(f, x, [lemma("p", premises=({"name": "ne", "term": "a"}, {"name": "ne", "term": "b"}))])
    assert str(e) == binds and e.field == "statement.premises[1].name"
    e = field_check(f, x, [lemma("p", for_any=({"name": "xs"}, {"name": "xs"}))])
    assert (e.field, e.reason) == ("statement.for_any[1].name", "repeats `xs`")
    assert field_check(f, x, [lemma("p", premises=({"name": "x y", "term": "a"},))]).field == "statement.premises[0].name"
    assert field_check(f, x, [lemma("h", premises=({"name": "h_", "term": "a"},))]) is None     # a premise may end so
    assert field_check(f, x, [lemma("p")]) is None
    e = field_check(f, x, [lemma("p", for_any=({"name": "1x"},),
                                 premises=({"name": "ne", "term": "a"}, {"name": "ne", "term": "b"}))])
    assert e.field == "statement.for_any[0].name"
    assert x.sub_nodes == []
    inv(f)


def test_a_premise_of_the_second_form_is_read_stored_named_and_sent_as_section_2_says():
    """§2: the two forms told by `term`; `name` optional in both; the
    predicate the constructor written last; the names a lemma gives (D39 of
    the concept plan): the base, then the first free index; the image read
    back; the goal structure as §4 and §6 say."""
    f, x = forest(COMM)
    (c,) = x.sub_nodes
    s = c.statement
    g, hx, y = s.premises
    assert isinstance(g, statement.Structure_Premise) and (g.name, g.structure.unicode, g.concept.unicode) == (
        None, "G", "'a comm_group")
    assert g.predicate() == "comm_group" and g.proposition().unicode == "comm_group (G :: 'a comm_group)"
    assert isinstance(y, statement.Premise) and y.name is None and hx.name.unicode == "hx"
    assert [n.unicode if n is not None else None for n in s.premise_names()] == ["comm_group_G", "hx", None]
    assert Statement.of_image(s.image()) == s and s.image()["premises"][2] == {"term": "y ∈ carrier"}
    assert c.goal_structure()[1] == [("comm_group_G", "comm_group (G :: 'a comm_group)", True),
                                     ("hx", "x \\<in> carrier", False), (None, "y \\<in> carrier", False)]

    def names(*premises):
        st = statement.statement_of({"english": "e", "premises": list(premises), "conclusion": "True"})
        return [n.unicode if n is not None else None for n in st.premise_names()]
    group_g = {"structure": "G", "concept": "'a group"}
    assert names({"name": "group_G", "term": "P"}, group_g) == ["group_G", "group_G1"]       # the next free index
    assert names(group_g, group_g, {"name": "group_G1", "term": "P"}) == ["group_G", "group_G2", "group_G1"]
    assert names({"structure": "quotient N", "concept": "'a group"}) == ["group"]           # no identifier: the base
    assert names({"structure": "H", "concept": "('a, 'b) Hom.group_hom"}) == ["group_hom_H"]  # the last part
    assert names({"name": "g", **group_g}) == ["g"]
    assert names({"structure": "Γ", "concept": "'a group"}) == ["group_Γ"]                # the unicode spelling
    # with a base, an ordinary premise without a name is given one too, from the same free indices
    ps = statement.premises_of([{"term": "P"}, {"name": "cond", "term": "Q"}, group_g, {"term": "R"}])
    assert [n.unicode for n in statement.premise_names(ps, "cond")] == ["cond1", "cond", "group_G", "cond2"]


def test_a_premise_that_sets_no_use_syntax_is_unmarked_and_a_stored_one_without_it_is_marked():
    """§2: `use_syntax` false: the goal structure says unmarked, the file
    writes no `(structure)` (§5) and `recall` no `⟦structure⟧` (§8); the
    image keeps the field, and a stored premise without it, from before
    the field, reads as marked."""
    g0, *rest = COMM["statement"]["premises"]
    f, x = forest({**COMM, "statement": {**COMM["statement"], "premises": [{**g0, "use_syntax": False}, *rest]}})
    (c,) = x.sub_nodes
    x.keywords = frozenset()
    s = c.statement
    assert s.premises[0].use_syntax is False and s.image()["premises"][0]["use_syntax"] is False
    assert c.goal_structure()[1][0] == ("comm_group_G", "comm_group (G :: 'a comm_group)", False)
    out = tree_output(c)
    c.emit(0, out)
    assert '  assumes comm_group_G: "comm_group (G :: \'a comm_group)" and hx:' in out.getvalue().splitlines()[3]
    assert s.lines(s.premise_names())[1] == 'if comm_group_G: "comm_group (G :: \'a comm_group)"'
    old = {**s.image(), "premises": [{k: v for k, v in s.image()["premises"][0].items() if k != "use_syntax"},
                                     *s.image()["premises"][1:]]}
    assert Statement.of_image(old).premises[0].use_syntax is True


def test_abbreviations_are_read_checked_written_sent_and_recalled():
    """§2: `abbrevs` stored, the image keeping it only where there is one;
    §4: a name that is no schematic variable and a repeat refused, a term
    writing the structure mark passed; §5: the clause between `fixes` and `assumes`, the
    name bare; §6: the goal structure's last part; §8: one `abbrevs` line."""
    q = lemma("q", conclusion="card ?Q = 1", for_any=({"name": "G"}, {"name": "N"}),
              premises=({"term": "group ?Q"},))
    q["statement"]["abbrevs"] = [{"name": "?Q", "term": "quotient G N"}, {"name": "?x.2", "term": "x"}]
    f, x = forest(q)
    (c,) = x.sub_nodes
    x.keywords = frozenset()
    s = c.statement
    assert [(a.name.unicode, a.term.unicode) for a in s.abbrevs] == [("?Q", "quotient G N"), ("?x.2", "x")]
    assert Statement.of_image(s.image()) == s and "abbrevs" not in Statement.of_image(COMM["statement"]).image()
    assert c.goal_structure()[3] == [("?Q", "quotient G N"), ("?x.2", "x")]
    out = tree_output(c)
    c.emit(0, out)
    assert out.getvalue().splitlines()[2:5] == [
        "  fixes G and N", '  abbrevs ?Q = "quotient G N" and ?x.2 = x', '  assumes "group ?Q"']
    assert s.lines() == ["card ?Q = 1", 'if "group ?Q"', "for G and N", 'abbrevs ?Q = "quotient G N" and ?x.2 = x']
    for abbrevs, field, sentence in (
            ([{"name": "Q", "term": "t"}], "abbrevs[0].name", fenced_lines(TH, "4.")[2]),
            ([{"name": "?x.y", "term": "t"}], "abbrevs[0].name", fenced_lines(TH, "4.")[2]),
            ([{"name": "?x.٣", "term": "t"}], "abbrevs[0].name", fenced_lines(TH, "4.")[2]),
            ([{"name": "?Q", "term": "t"}, {"name": "?Q", "term": "u"}], "abbrevs[1].name", "repeats `?Q`.")):
        bad = lemma("b")
        bad["statement"]["abbrevs"] = abbrevs
        e = field_check(f, x, [bad])
        assert e.field == "statement." + field and sentence in str(e), str(e)
    marked = lemma("m")
    marked["statement"]["abbrevs"] = [{"name": "?Q", "term": "group G ⟦structure⟧"}]
    assert field_check(f, x, [marked]) is None


def test_the_line_recall_prints_for_a_marked_premise_reads_as_that_premise():
    """§2: a premise's `term` that is the line `recall` prints for a premise
    of the second form setting `use_syntax`, in either spelling of the
    mark, is that premise, a written name kept, so the statement and its
    goal are the second form's; any other text writing the mark stays the
    agent's, which the field check passes."""
    def with_first(premise):
        return {**COMM, "statement": {**COMM["statement"], "premises": [premise, *COMM["statement"]["premises"][1:]]}}
    _, x0 = forest(COMM)
    (c0,) = x0.sub_nodes
    _, x = forest(with_first({"term": "comm_group (G :: 'a comm_group) ⟦structure⟧"}))
    (c,) = x.sub_nodes
    assert c.statement == c0.statement and c.goal_structure() == c0.goal_structure()
    _, x = forest(with_first({"name": "cg", "term": "comm_group ( G::'a comm_group ) \\<lbrakk>structure\\<rbrakk>"}))
    (c,) = x.sub_nodes
    assert c.statement.premises[0] == statement.Structure_Premise(
        IsaTerm.from_agent("cg"), IsaTerm.from_agent("G"), IsaTerm.from_agent("'a comm_group"), True)
    f, x = forest()
    for premise in ("group (G :: 'a monoid) ⟦structure⟧", "x ∈ carrier ∧ group G ⟦structure⟧",
                    "comm_group (G :: 'a comm_group) (H :: 'a comm_group) ⟦structure⟧",
                    "monoid (⦇carrier = UNIV :: int set, mult = (*)⦈ :: int monoid) ⟦structure⟧"):
        p = lemma("p", premises=({"term": premise},))
        assert field_check(f, x, [p]) is None
        _, y = forest(p)
        assert isinstance(y.sub_nodes[0].statement.premises[0], statement.Premise), premise
    assert field_check(f, x, [lemma("p", conclusion="group G ⟦structure⟧ ⟶ True")]) is None


def test_the_identifier_grammar():
    """§4, COMMON §5: a letter or one of Isabelle's own letter symbols, then
    letters, digits, underscores, primes, and `\\<^sub>` before one of
    those, on the `ascii` form."""
    for good in ("xs", "x'", "x_1", "x_", "\\<epsilon>", "x\\<^sub>1", "x\\<^sub>i'", "\\<alpha>\\<beta>",
                 "x\\<^sub>_", "x\\<^sub>_a", "\\<AA>", "\\<bb>x"):
        assert is_identifier(good), good
    for bad in ("", "1x", "x-y", "x y", "_x", "x\\<^sub>", "'x", "x.y", "\\<noteq>",
                "h\\<nat>", "x\\<lambda>", "a\\<bbbA>", "f\\<real>"):     # letters are Isabelle's own list, not the symbol files'
        assert not is_identifier(bad), bad
    assert is_identifier(IsaTerm.from_agent("ε").ascii) and is_identifier(IsaTerm.from_agent("x⇩1").ascii)


def test_an_amend_with_the_same_structure_carries_the_proof():
    """§4: equal `for_any`, `premises` and `conclusion` — names included;
    `english`, `kind` and `name` aside — carry the replaced job's outcome;
    a changed structure does not; the stored check is never carried
    (CONSTRUCT_INTERACTION §3.1)."""
    f, x = forest(lemma("p"))
    (p,) = x.sub_nodes
    with_proof(p, M.READY_CLEAN, PROVED, PASSED)
    (p2,) = run(locked(f, edit.amend(p, [lemma("p", english="Another wording")])))
    assert p2.job().outcome == PROVED and p2.check_outcome() is None and p2.statement.english == "Another wording"
    (p3,) = run(locked(f, edit.amend(p2, [lemma("q", kind="theorem")])))
    assert p3.job().outcome == PROVED and (p3.kind, p3.name) == ("theorem", "q")
    (p4,) = run(locked(f, edit.amend(p3, [lemma("q", kind="theorem", conclusion="rev (rev xs) = xs")])))
    assert p4.job().outcome is NOT_STARTED
    p4.job().outcome = PROVED
    (p5,) = run(locked(f, edit.amend(p4, [lemma("q", kind="theorem", conclusion="rev (rev xs) = xs",
                                                premises=({"name": "nonempty", "term": "xs ≠ []"},))])))
    assert p5.job().outcome is NOT_STARTED                  # a premise renamed, its term unchanged
    p5.job().outcome = PROVED
    (p6,) = run(locked(f, edit.amend(p5, [lemma("q", kind="theorem", conclusion="rev (rev xs) = xs",
                                                premises=({"name": "nonempty", "term": "xs ≠ []"},),
                                                for_any=({"name": "xs", "type": "nat list"},))])))
    assert p6.job().outcome is NOT_STARTED                  # a variable's type changed
    inv(f)


# --- the store (§1) ------------------------------------------------------------

def test_the_statement_is_stored_the_goal_slot_fresh(tmp_path):
    store = Forest_Store(tmp_path / "TAT.sqlite", ts.stand_ins.log())
    f, x = forest(lemma("p"), store=store)
    (p,) = x.sub_nodes
    with f.store.transaction():
        f._store_node(p)
    before = (p.statement, p.goal_state.name)
    store.close()
    f2 = Forest_Under_Test(store=Forest_Store(tmp_path / "TAT.sqlite", ts.stand_ins.log()), kinds=KINDS)
    (p2,) = f2.sub_nodes[0].sub_nodes[0].sub_nodes
    assert isinstance(p2, Theorem) and p2.statement == before[0]
    assert p2.goal_state.name != before[1] and p2.goal_state in p2._states_inside()
    assert_goal_hashes_stored(tmp_path / "hashes.sqlite", lemma("p"), [HASH])


# --- the marks (§2, §5, §6, §8) -----------------------------------------------

MARKED = lemma("eqm_add") | {"attributes": {"simp": True, "concept_rule": {"safe": False}, "cong_rule": "λx  y. x = y"}}


def test_the_marks_are_read_stored_and_sent(tmp_path):
    """§2, §6: `attributes` read, the relation normalised, none set when
    left out; stored with the two recorded attributes; `message()` carries
    the marks and the records in `ascii`."""
    store = Forest_Store(tmp_path / "TAT.sqlite", ts.stand_ins.log())
    f, x = forest(MARKED, store=store)
    (p,) = x.sub_nodes
    assert p.attributes == statement.Attributes(True, False, IsaTerm.from_agent("λx y. x = y"))
    assert p.message()[1] == (True, False, "\\<lambda>x y. x = y", None, None)
    p.concept_rule_attribute = IsaTerm.from_isabelle("concept_intro")
    p.cong_rule_attribute = IsaTerm.from_isabelle('cong "\\<lambda>x y. x = y"')
    assert p.message()[1][3:] == ("concept_intro", 'cong "\\<lambda>x y. x = y"')
    with f.store.transaction():
        f._store_node(p)
    store.close()
    f2 = Forest_Under_Test(store=Forest_Store(tmp_path / "TAT.sqlite", ts.stand_ins.log()), kinds=KINDS)
    (p2,) = f2.sub_nodes[0].sub_nodes[0].sub_nodes
    assert p2.attributes == p.attributes and p2.message() == p.message()
    g, y = forest(lemma("p") | {"attributes": {"simp": False}})
    (q,) = y.sub_nodes
    assert q.attributes == statement.Attributes() and q.attributes.image() is None
    assert q.message()[1] == (False, None, None, None, None)
    # a formal comment in the relation goes translated, since the file carries what is recorded from it
    h, z = forest(lemma("c") | {"attributes": {"cong_rule": "eqm p ― ‹@{thm x}›"}})
    (r,) = z.sub_nodes
    assert r.message()[1][2] == "eqm p \\<comment> \\<open>\\<open>x\\<close>\\<close>"
    assert r.attributes.text() == '[cong_rule "eqm p ― ‹@{thm x}›"]'                  # recall: as written


def test_the_evaluation_records_the_attributes_and_answers_the_notice_and_the_hint():
    """§6: `record_from_evaluation` records what `open_goal` yielded and
    answers its messages on what a concept provides and no structure reads,
    then its notice, then `after_admission`'s hint, each where there is one,
    in the `unicode` spelling."""
    f, x = forest(MARKED)
    (p,) = x.sub_nodes
    notices = p.record_from_evaluation([["concept_intro!", 'cong "\\<lambda>x y. x = y"', "A \\<Longrightarrow> B",
                                         ["`\\<otimes>` 1", "`\\<otimes>` 2"]], "hint"])
    assert [m.unicode for m in notices] == ["`⊗` 1", "`⊗` 2", "A ⟹ B", "hint"]
    assert (p.concept_rule_attribute.unicode, p.cong_rule_attribute.unicode) == ("concept_intro!", 'cong "λx y. x = y"')
    assert p.record_from_evaluation([[None, None, None, []], None]) == ()
    assert (p.concept_rule_attribute, p.cong_rule_attribute) == (None, None)


def test_the_attributes_follow_the_name_in_the_command():
    """§5: `simp` where the mark is set, then the two recorded attributes,
    in brackets after the name; none, no brackets."""
    write = M.print_name
    s = Statement("e", (), (), IsaTerm.from_agent("P"))
    assert theorem.long_form("lemma", "p", (), (), s.conclusion, "sorry", write).splitlines()[0] == "lemma p:"
    assert theorem.long_form("lemma", "p", (), (), s.conclusion, "sorry", write,
                             ["simp", 'rule_format, cong "λx y. x = y"']).splitlines()[0] == \
        'lemma p [simp, rule_format, cong "λx y. x = y"]:'
    f, x = forest(MARKED)
    (p,) = x.sub_nodes
    p.record_from_evaluation([["concept_intro", None, None, []], None])
    out = tree_output(p)
    p.emit(0, out)
    assert "lemma eqm_add [simp, concept_intro]:" in out.getvalue().splitlines()


def test_the_line_shows_the_marks_where_the_statement_is_printed():
    """§8: the marks on the line under `Recall` at depths 0 and 1, and at a
    focus once, with the statement; not deeper, nor in the briefing; none
    without a mark."""
    f, x = forest(MARKED)
    (p,) = x.sub_nodes
    me = stand_ins.agent(f.conversation)

    def line(node, mode, agent=me):
        [found] = [s.strip().removeprefix("- ") for s in f.render(node, mode, agent).splitlines()
                   if "lemma_eqm_add" in s]
        return found
    marks = 'lemma_eqm_add [simp, unsafe concept_rule, cong_rule "λx y. x = y"] ('
    assert [line(n, M.RECALL).startswith(marks) for n in (p, x, x.parent)] == [True, True, False]   # depths 0 to 2
    assert line(x.parent, M.RECALL).startswith("lemma_eqm_add (")
    assert line(f, M.BRIEFING).startswith("lemma_eqm_add (")
    other = stand_ins.agent(f.conversation, "a9f3c2d1e4b5", False)                # without the node's fields
    at_focus = M.Relative_Focus(frozenset({p}), 0)
    assert line(p, at_focus, other).startswith(marks)
    assert line(p, at_focus, other).startswith("lemma_eqm_add (")              # once: the fields were shown
    assert statement.Attributes(concept_rule=True).text() == "[safe concept_rule]"
    assert statement.Attributes(cong_rule=IsaTerm.from_agent('a "b"')).text() == '[cong_rule "a \\"b\\""]'
    g, y = forest(lemma("p"))
    (q,) = y.sub_nodes
    assert g.render(q, M.RECALL, stand_ins.agent(g.conversation)).startswith("- lemma_p (")


# --- what it prints (§7, §8) --------------------------------------------------

def test_print_fields_writes_the_statement_and_english_at_depths_0_and_1_and_at_a_focus():
    """§8's table and its first three blocks: the statement and `english`
    under `Recall` at depths 0 and 1 and at a focus, every field there,
    every premise after the name the lemma writes it with; the line of a
    premise without the mark read back in either form keeps the goal."""
    f, x = forest(lemma("rev_length"))
    (p,) = x.sub_nodes
    [rev, comm, unmarked] = fenced_blocks(TH, "8.")[:3]
    at_focus = M.Relative_Focus(frozenset({p}), 0)

    def fields(node, mode, depth):
        out = io.StringIO()
        assert node.print_fields(0, out, mode, depth) is False                  # no line carries a key
        return out.getvalue().splitlines()
    assert [fields(p, M.RECALL, d) for d in range(2)] == [rev, rev]
    assert fields(p, at_focus, 0) == rev and p.shows_every_field
    # a premise of the second form with its mark, a premise without a name aligned under the first
    g, y = forest(COMM)
    (c,) = y.sub_nodes
    assert fields(c, M.RECALL, 0) == comm
    plain = {**COMM, "statement": {**COMM["statement"], "conclusion": "x *⇘G⇙ y = y *⇘G⇙ x", "premises": [
        {"structure": "G", "concept": "'a comm_group", "use_syntax": False},
        {"name": "hx", "term": "x ∈ carrier⇘G⇙"}, {"term": "y ∈ carrier⇘G⇙"}]}}
    g, y = forest(plain)
    (c,) = y.sub_nodes
    assert fields(c, M.RECALL, 0) == unmarked
    for first in ({"name": "comm_group_G", "term": "comm_group (G :: 'a comm_group)"},
                  {"name": "comm_group_G", "structure": "G", "concept": "'a comm_group", "use_syntax": False}):
        _, z = forest({**plain, "statement": {**plain["statement"], "premises": [
            first, *plain["statement"]["premises"][1:]]}})
        assert z.sub_nodes[0].goal_structure() == c.goal_structure(), first
    # no `if` without premises, no `for` without variables; a term quoted unless one token
    two = Statement("e", (statement.Variable(IsaTerm.from_agent("x"), None),
                          statement.Variable(IsaTerm.from_agent("y"), IsaTerm.from_agent("nat"))),
                    (statement.Premise(IsaTerm.from_agent("h"), IsaTerm.from_agent("⋀z. P z ⟹ Q z")),
                     statement.Premise(None, IsaTerm.from_agent("P"))),
                    IsaTerm.from_agent("A ⟹ B"))
    assert two.lines() == ["A ⟹ B", 'if h: "⋀z. P z ⟹ Q z"', "   P", "for x and y :: nat"]
    assert Statement("e", (), (), IsaTerm.from_agent("True")).lines() == ["True"]


INVALID = M.CannotEvaluate((IsaTerm.from_agent("no"),))
PROVED = Succeeded({"text": "by simp", "thread_cpu": 3, "wall": 5})
BAD = Failed("")                                         # a failed check: its message is empty (COMMON §3)


def with_proof(node, status, outcome, check=None):
    """The node in one of §7's states: the status of its `job_operation`'s
    operation — a leaf's `_status`, a block's `evaluation_status_beginning`
    —, its proof's outcome, its check — None, `RUNNING` (a running
    `Proof_Check` on the node), `PASSED` or `FAILED`; where the node records
    no goal hashes, `HASH` for each open obligation, as an evaluation
    records them (COMMON §3)."""
    operation = type(node).job_operation
    setattr(node, "_status" if operation is M.Operation_Name.THE_OPERATION else f"evaluation_status_{operation.value}",
            status)
    node.job().outcome = outcome
    node._evaluation_job = Proof_Check(node, None) if check is RUNNING else None
    node._check_outcome = check if check in (PASSED, BAD) else None
    if node.goal_hashes is None and node.open_obligations():
        node.goal_hashes = (HASH,) * len(node.open_obligations())


def assert_the_eleven_ways(node, block, owing_line, noun="definition"):
    """§7 of a class that defines, state by state — COMMON §3's table with
    its three words: `valid definition` alone once the proof stands,
    `unverified definition` with the proof's word before, `invalid
    definition`, the three `not evaluated` ways; the eleven, and no other,
    are the document's `block`; `owing_line()` answers `owing_line` exactly
    while the line reads `unverified definition`.  `noun` is the class's
    word for `definition`."""
    assert node.mark(M.BRIEFING, 0) == "not evaluated, proof not started" and node.owing_line() is None
    proof = [(NOT_STARTED, None, "proof not started"), (RUNNING, None, "proving"), (Failed("no"), None, "failed to prove"),
             (PROVED, None, "unchecked proof"), (PROVED, RUNNING, "proof checking"), (PROVED, PASSED, None),
             (PROVED, BAD, "bad proof")]
    marks = set()
    for outcome, check, word in proof:
        with_proof(node, M.READY_CLEAN, outcome, check)
        expected = f"valid {noun}" if word is None else f"unverified {noun}, {word}"
        assert node.mark(M.BRIEFING, 0) == expected, (outcome, check)
        assert node.owing_line() == (None if word is None else owing_line), (outcome, check)
        marks.add(f"({expected})")
        with_proof(node, INVALID, outcome, check)
        assert node.mark(M.BRIEFING, 0) == f"invalid {noun}" and node.owing_line() is None, (outcome, check)
        marks.add(f"(invalid {noun})")
        if outcome is not RUNNING and check is None:    # no run and no check live under `not evaluated`
            with_proof(node, M.NOT_EVALUATED, outcome, check)
            expected = "not evaluated" if outcome is PROVED else f"not evaluated, {word}"
            assert node.mark(M.BRIEFING, 0) == expected and node.owing_line() is None, (outcome, check)
            marks.add(f"({expected})")
    assert len(marks) == 11 and marks == set(re.findall(r"\([^)]*\)", "\n".join(block)))


def test_the_mark_reads_one_of_eleven_ways():
    """§7's mark, state by state: the statement slot from the status, the
    proof slot from the outcome and the check — COMMON §3's table —, left out
    under `invalid statement`, a stored proof left out under `not
    evaluated`; the eleven, and no other, are the document's block."""
    [block] = fenced_blocks(TH, "7.")
    f, x = forest(lemma("p"))
    (p,) = x.sub_nodes
    assert p.mark(M.BRIEFING, 0) == "not evaluated, proof not started"
    proof = [(NOT_STARTED, None, "proof not started"), (RUNNING, None, "proving"), (Failed("no"), None, "failed to prove"),
             (PROVED, None, "unchecked proof"), (PROVED, RUNNING, "proof checking"), (PROVED, PASSED, "proven"),
             (PROVED, BAD, "bad proof")]
    marks = set()
    for outcome, check, word in proof:
        with_proof(p, M.READY_CLEAN, outcome, check)
        assert p.mark(M.BRIEFING, 0) == f"valid statement, {word}", (outcome, check)
        marks.add(f"(valid statement, {word})")
        with_proof(p, INVALID, outcome, check)
        assert p.mark(M.BRIEFING, 0) == "invalid statement", (outcome, check)
        marks.add("(invalid statement)")
        if outcome is not RUNNING and check is None:    # no run and no check live under `not evaluated`
            with_proof(p, M.NOT_EVALUATED, outcome, check)
            expected = "not evaluated" if outcome is PROVED else f"not evaluated, {word}"
            assert p.mark(M.BRIEFING, 0) == expected, (outcome, check)
            marks.add(f"({expected})")
    assert len(marks) == 11 and marks == set(re.findall(r"\([^)]*\)", "\n".join(block)))


def test_the_jobs_sentences_are_common_section_3_s():
    """`Proof_Job`'s and `Proof_Check`'s words: the titles, the two
    notifications, the failure headers, the check's failure block — the
    header alone, its colon a period — and the notification's forms for
    one, three and four nodes, with and without automatic construction,
    COMMON §3's lines verbatim."""
    [sentences, automatic] = fenced_blocks(COMMON, "3.")
    f, x = forest(lemma("p"))
    (p,) = x.sub_nodes
    job = p.job()
    assert (Proof_Job.title(), Proof_Job.title(plural=True)) == ("proof construction", "proof constructions")
    assert (Proof_Check.title(), Proof_Check.title(plural=True)) == ("proof check", "proof checks")
    assert job.finished_notification(PROVED) == f"`{f.id_of(p)}` is proven."
    assert job.finished_notification(Failed("no proof")) == f"No proof of `{f.id_of(p)}` was found:\n  no proof"
    assert job.failure_header(Failed("no proof")) == "No proof was found:"
    assert job.failure_header(Failed("no proof", "surrender")) == "No proof was found:"
    # the agent's refutation: THEOREM §7's refutation sentence in both
    assert job.finished_notification(Failed("no proof", "refute")) == f"`{f.id_of(p)}` may not hold:\n  no proof"
    assert job.failure_header(Failed("no proof", "refute")) == f"`{f.id_of(p)}` may not hold:"
    assert jobs.with_message(Proof_Check.failure_header(BAD), "") == sentences[0]
    one, three = ["theory_X.lemma_P"], ["theory_X.lemma_P", "theory_X.lemma_Q", "theory_X.lemma_R"]
    four = three + ["theory_Y.lemma_S"]
    assert Proof_Check.failure_notification(one, False) == sentences[1]
    assert Proof_Check.failure_notification(three, False) == sentences[2]
    assert Proof_Check.failure_notification(four, False) == "\n".join(sentences[3:8])
    one, three = ["theory_X.lemma_C"], ["theory_X.lemma_C", "theory_X.lemma_G", "theory_X.lemma_K"]
    four = three + ["theory_X.lemma_M"]
    assert Proof_Check.failure_notification(one, True) == automatic[0]
    assert Proof_Check.failure_notification(three, True) == automatic[1]
    assert Proof_Check.failure_notification(four, True) == "\n".join(automatic[2:7])
    passed = Proof_Check.passed(p)
    assert passed.outcome is PASSED and passed.starter is None and passed.node is p


def test_the_construction_reads_the_report_and_keeps_a_give_ups_kind():
    """COMMON §3: `Proof_Job._run` calls `TAT.Proof_Obligation.construct`
    with the goal slot and the empty setup; an error, the goal's or the
    report's own, is the failure's message, of no kind, nothing attached;
    the agent's give-up the failure of its reason's kind, so that the
    header reads the refutation sentence; the proof itself the product, a
    `PASSED` check attached."""
    f, x = forest(lemma("p"))
    (p,) = x.sub_nodes
    job = p.job()
    calls, report = [], {}

    async def forked(name, args):
        calls.append((name, args))
        return report["value"]
    job.forked = forked
    report["value"] = (["e1", "e2"], None)
    assert run(job._run()) == Failed("e1\ne2") and p.check_outcome() is None
    goals = [(p.goal_state.to_msgpack(), (None, None, [], False))]   # no task, no hint, no whitelist, the automatic Intro kept
    assert calls == [("TAT.Proof_Obligation.construct", (goals, (True, True)))]
    report["value"] = ([], ["failed", [0, None, "e"]])
    assert run(job._run()) == Failed("e") and p.check_outcome() is None
    f.conversation = dataclasses.replace(                            # the configuration's switches, (read, write)
        f.conversation, configuration=Configuration(write_experience=False))
    calls.clear()
    run(job._run())
    assert calls == [("TAT.Proof_Obligation.construct", (goals, (True, False)))]
    f.conversation = dataclasses.replace(f.conversation, configuration=Configuration())
    calls.clear()
    report["value"] = ([], ["failed", [0, "refute", "w"]])            # the lists msgpack delivers
    outcome = run(job._run())
    assert outcome == Failed("w", "refute") and p.check_outcome() is None
    assert job.failure_header(outcome) == f"`{f.id_of(p)}` may not hold:"
    report["value"] = ([], ["proofs", [["by simp", 1, 2]]])
    assert run(job._run()) == Succeeded({"text": "by simp", "thread_cpu": 1, "wall": 2})
    assert p.check_outcome() is PASSED


@pytest.mark.parametrize("product", [("bogus",), ["failed", [0, "refute"]], ["failed", ["refute", 0, "w"]],
                                     ["failed", [0, 3, "w"]], ["proofs"], None])
def test_a_construction_loop_s_report_of_no_known_shape_is_a_bug(product):
    with pytest.raises(TAT_InternalError, match="not a construction loop's report"):
        common.constructions_from_wire([], product)


def test_check_answers_common_section_3_s_table():
    """`_check()`: true with no proof — `NOT_STARTED` or `FAILED`; on a
    proof, true only when its check `FAILED`; `can_start()` false off
    `ready` whatever `_check()` says, and false while `RUNNING`."""
    f, x = forest(lemma("p"))
    (p,) = x.sub_nodes
    job = p.job()
    for status in (M.NOT_EVALUATED, INVALID):
        for outcome, check in ((NOT_STARTED, None), (Failed("no"), None), (PROVED, BAD), (PROVED, PASSED)):
            with_proof(p, status, outcome, check)
            assert not job.can_start()
    for outcome, check, answer in ((NOT_STARTED, None, True), (Failed("no"), None, True), (PROVED, PASSED, False),
                                   (PROVED, None, False), (PROVED, RUNNING, False), (PROVED, BAD, True)):
        with_proof(p, M.READY_CLEAN, outcome, check)
        assert job._check() is answer, (outcome, check)
        assert job.can_start() is answer
    with_proof(p, M.READY_CLEAN, RUNNING)
    assert job._check() and not job.can_start()


def restarted(path, monkeypatch, hashes, stored_hashes=True):
    """A `Theorem` evaluated with its goal's hash the first of `hashes`,
    proved and checked, the store reopened — the stored `goal_hashes`
    deleted unless `stored_hashes` —: the reloaded node, the callbacks'
    calls, the store's forest; the next evaluation answers the second
    hash."""
    f = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [lemma("p")]})])
    x = s.sub_nodes[0]
    (p,) = x.sub_nodes
    answer = {"hash": hashes[0]}
    calls = stand_ins.callbacks(monkeypatch, {
        "TAT.Theorem.evaluate": lambda args: [[], [answer["hash"], [[None, None, None, []], None]]],
        "TAT.Proof_Obligation.check": lambda args: None})
    run(x.evaluate_to(None, False))
    p.job().outcome, p._check_outcome = PROVED, PASSED
    with f.store.transaction():
        f._store_node(p)
    f.store.close()
    if not stored_hashes:
        remove_row(path, p.identity, "goal_hashes")
    f2 = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
    (q,) = f2.sub_nodes[0].sub_nodes[0].sub_nodes
    assert q.check_outcome() is PASSED and q.goal_hashes == ((hashes[0],) if stored_hashes else None)
    calls.clear()
    answer["hash"] = hashes[1]
    return q, calls, f2


def test_another_hash_after_a_restart_clears_the_check(tmp_path, monkeypatch):
    """COMMON §3: a proved `Theorem` with a `PASSED` check, the store
    reopened: the same hash keeps it, nothing but the evaluation called;
    another hash clears it and the check runs with the stored proof in
    the same walk; under `checks="no"` no check runs, the mark reads
    `unchecked proof` and the file `sorry`.  A row stored with no
    `goal_hashes`: the first evaluation clears it and starts the check."""
    for k, (hashes, checks, stored_hashes, checked) in enumerate((
            ((HASH, HASH), "quick", True, False), ((HASH, "1" * 16), "quick", True, True),
            ((HASH, "1" * 16), "no", True, False), ((HASH, HASH), "quick", False, True))):
        q, calls, f2 = restarted(tmp_path / f"{k}.sqlite", monkeypatch, hashes, stored_hashes)
        run(q.enclosing(M.Theory).evaluate_to(stand_ins.agent(f2.conversation), False, checks))
        assert q.goal_hashes == (hashes[1],), k
        if checked:
            assert [name for name, _ in calls] == ["TAT.Theorem.evaluate", "TAT.Proof_Obligation.check"], k
            [(_, (goals, _))] = calls[1:]
            assert goals == [(q.goal_state.to_msgpack(), ("by simp", 3, 5))], k
            q.drop_evaluation_job("ending")
        else:
            assert [name for name, _ in calls] == ["TAT.Theorem.evaluate"], k
        if checks == "no":
            assert q.check_outcome() is None and q.mark(M.BRIEFING, 0) == "valid statement, unchecked proof"
            assert q.proof_text(tree_output(q), None) == "sorry"
        elif not checked:
            assert q.check_outcome() is PASSED, k
        f2.store.close()


def test_what_it_prints_with_a_job_is_section_8_s_five_examples():
    """§8's examples: for an agent whose context holds the node's fields,
    the line with a question waiting, for the owner; a focus after a
    failed proof construction, the failure block below, and after the
    agent refuted the statement, the refutation sentence over the agent's
    own words; a node under `recall` whose stored proof failed its check,
    the header alone with a period; the failed construction's focus for an
    agent whose context lacks the fields, the statement over the block —
    the document's blocks verbatim."""
    [_, _, _, asking, failed, refuted, bad, unread] = fenced_blocks(TH, "8.")
    f, x = forest(lemma("rev_length"))
    (p,) = x.sub_nodes
    me = stand_ins.agent(f.conversation)
    me.seen.add((p.identity, M.FIELDS))
    job = p.job()
    with_proof(p, M.READY_CLEAN, RUNNING)
    job.owner = me
    job._questions.append(jobs._Pending(object(), None))                    # a question waiting for its owner
    assert f.render(p, M.Relative_Focus(frozenset([p]), 0), me).splitlines() == asking
    job._questions.clear()
    with_proof(p, M.READY_CLEAN, Failed(
        "Sledgehammer timed out on every prover; the goal needs an induction the search did not attempt."))
    assert f.render(p, M.Relative_Focus(frozenset([p]), 0), me).splitlines() == failed
    with_proof(p, M.READY_CLEAN, Failed(refuted[-1].strip(), "refute"))
    assert f.render(p, M.Relative_Focus(frozenset([p]), 0), me).splitlines() == refuted
    with_proof(p, M.READY_CLEAN, PROVED, BAD)
    assert f.render(p, M.RECALL, me).splitlines() == bad
    me.seen.clear()
    with_proof(p, M.READY_CLEAN, Failed(failed[-1].strip()))
    assert f.render(p, M.Relative_Focus(frozenset([p]), 0), me).splitlines() == unread


# --- emission (§5) -----------------------------------------------------------

def test_the_emitted_text_is_section_5_s_with_sorry_until_the_proof_is_checked():
    [lines, comm] = fenced_blocks(TH, "5.")
    f, x = forest(lemma("rev_length"))
    (p,) = x.sub_nodes
    x.keywords = frozenset()                                 # recorded by a header run, which emission presupposes

    def emitted(node) -> list[str]:
        """In the `unicode` spelling (§5); the file's `\\<name>` form is the compile's conversion (COMPILATION §2)."""
        out = tree_output(node)
        assert node.emit(1, out) == 1
        assert "\\<" not in out.getvalue()
        return out.getvalue().splitlines()

    def expected(*unicode_lines: str) -> list[str]:
        return list(unicode_lines)
    assert emitted(p) == expected(*("  " + line for line in lines[:-1]), "    sorry")
    with_proof(p, M.READY_CLEAN, PROVED, PASSED)                                         # proven: the document's block whole
    assert emitted(p) == expected(*("  " + line for line in lines))
    for outcome, check in ((PROVED, BAD), (PROVED, None), (PROVED, RUNNING), (Failed("no"), None)):
        with_proof(p, M.READY_CLEAN, outcome, check)                                     # not proven: `sorry`
        assert emitted(p)[-1] == "    sorry", (outcome, check)
    with_proof(p, M.NOT_EVALUATED, NOT_STARTED)
    x.keywords = frozenset({"rev_length", "xs", "ne"})       # keywords of the theory: quoted (§5)
    assert emitted(p)[1:5] == expected('  lemma "rev_length":', '    fixes "xs" :: "\'a list"',
                                       '    assumes "ne": "xs ≠ []"', '    shows "length (rev xs) = length xs"')
    (q,) = insert(f, x, 1, [lemma("q", english="Ends with a question? ‹Quoted› \\<open>here\\<close> ›",
                                  for_any=({"name": "n"},), premises=())])
    assert emitted(q) == expected('  text ‹Lemma ‹q›. Ends with a question? ‹Quoted› ‹here› {\\isasymclose}.›', "  lemma q:",
                                  "    fixes n", '    shows "length (rev xs) = length xs"', "    sorry")
    (r,) = insert(f, x, 2, [lemma("r", english="Bang!", kind="corollary", for_any=(), premises=())])
    assert emitted(r)[:2] == expected("  text ‹Corollary ‹r›. Bang!›", "  corollary r:")
    # every piece of Isabelle text through the theory's `print_name` (§5): a string token
    # (COMPILATION.md §3) unless an identifier that is no keyword
    (t,) = insert(f, x, 3, [lemma("t", conclusion='v = "q"', for_any=({"name": "v", "type": 'foo "bar"'},),
                                  premises=({"name": "h", "term": 'v \\<noteq> "r"'},))])
    assert emitted(t)[2:5] == expected('    fixes v :: "foo \\"bar\\""', '    assumes h: "v ≠ \\"r\\""',   # `\\<noteq>` in `unicode`
                                       '    shows "v = \\"q\\""')
    (u,) = insert(f, x, 4, [lemma("u", conclusion="True", for_any=({"name": "v", "type": "'a"},),
                                  premises=({"name": "h", "term": "P"},))])
    assert emitted(u)[2:5] == expected('    fixes v :: "\'a"', "    assumes h: P", "    shows True")
    # the `english` through `latex_of`, a formal comment's body translated (COMPILATION.md §3); `recall` as written
    (w,) = insert(f, x, 5, [lemma("w", conclusion="True ― ‹x₁›", english="Sums of n²", for_any=(), premises=())])
    assert emitted(w)[0].endswith("Sums of ‹n²›.›") and emitted(w)[2] == '    shows "True ― ‹‹x₁››"'
    out = io.StringIO()
    w.print_fields(0, out, M.RECALL, 0)
    assert out.getvalue().splitlines() == ["True ― ‹x₁›", "Sums of n²"]
    # §5's second block: a premise of the second form, its name made (§2), and one without a name
    (c,) = insert(f, x, 6, [COMM])
    x.keywords = frozenset()
    assert emitted(c)[1:] == expected(*("  " + line for line in comm[:-1]), "    sorry")


def test_a_compile_writes_section_5_s_text_and_the_proven_proof_s_record(monkeypatch):
    """A compile (COMPILATION.md §5): a theory of a proven, an unchecked and
    an unproven theorem is written into `theories/` with `by stored_proof`,
    `sorry`, `sorry`, and the proven one's proof appended to the tree's
    store under its goal's hash, in the one round trip of the tree's
    `Proof_Keys`."""
    [lines, _] = fenced_blocks(TH, "5.")
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        lemma("rev_length"), lemma("unchecked"), lemma("unproven")]}, theory("Y", kind="fake_theory"))])
    x, y = s.sub_nodes
    p, q, r = x.sub_nodes
    calls = stand_ins.callbacks(monkeypatch, {**CLEAN, "TAT.check_output": lambda args: None,
                                              "TAT.Proof_Obligation.append_proof": lambda args: None})
    run(x.evaluate_to(None, False))                                          # `Y` stays unevaluated: not written
    with_proof(p, M.READY_CLEAN, PROVED, PASSED)
    with_proof(q, M.READY_CLEAN, PROVED, None)
    calls.clear()
    trees = run(C.compile(f))
    directory = f.conversation.working_directory
    assert trees == ((x, None), (y, C.Does_Not_Emit(y)))
    text = (directory / "theories" / "Arith" / "X.thy").read_text()
    assert text == C.render(f).files[C.Path("Arith/X.thy")]
    assert "\n".join(ascii_of_unicode(line) for line in lines) in text         # the document's block, proven
    assert [line for line in text.splitlines() if line in ("  by stored_proof", "  sorry")] == [
        "  by stored_proof", "  sorry", "  sorry"]
    assert calls == [("TAT.Proof_Obligation.append_proof",
                      (str(directory / "theories.new" / "Arith"), "X", [(HASH, ("by simp", 3, 5))])),
                     ("TAT.check_output", str(directory / "theories.new"))]


def test_the_store_mirror_catches_a_proof_text_read_off_an_instant_status(monkeypatch):
    """COMPILATION.md §3: `proof_text` reads the job's image, the stored
    check and `goal_hashes`, which a loaded forest holds too; one that
    reads an instant status writes `by stored_proof` in memory and `sorry`
    once loaded, which the package's helper says at once."""
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [lemma("p")]})])
    (x,) = s.sub_nodes
    (p,) = x.sub_nodes
    stand_ins.callbacks(monkeypatch, CLEAN)
    run(x.evaluate_to(None, False))
    with_proof(p, M.READY_CLEAN, PROVED, PASSED)
    p._store_alone()                                                         # as a settlement stores it
    assert_store_mirrors(f, shape=ts.shape)                           # `proof_text` as shipped: mirrored
    monkeypatch.setattr(Theorem, "proof_text", lambda self, out, obligation: "by stored_proof" if all(
        isinstance(st, M.Ready) for st in self.evaluation_statuses()) else "sorry")
    with pytest.raises(AssertionError, match="Arith/X.thy: the loaded forest writes another text"):
        assert_store_mirrors(f, shape=ts.shape)


# --- the evaluation, in the plugin's run of the harness (§6, §8) -----------------

def over_the_wire(*theorems):
    """session_TAT_Suite > theory_TAT_Std_A > the theorems, as the `edit` tool takes them."""
    return ts.session("TAT_Suite", ts.theory("TAT_Std_A") | {"children": list(theorems)})


async def test_a_statement_is_admitted_and_a_bad_one_is_an_obstacle(std_conversation):
    """§6 through `TAT.Theorem.evaluate`: a theory of theorems built through
    `edit` and evaluated, each statement admitted — the `goal_state` slot
    holding the open goal and the resulting slot the admitted fact; a
    statement Isabelle refuses makes its node an obstacle with Isabelle's
    message, `goal_state` empty; the theory's keywords recorded, a name
    among them quoted at emission; the rows of §8 under `recall`; the
    plugin's declared import in the theory's header.
    Last, the callback alone: a failure empties a `goal_state` an earlier
    run had written."""
    forest = std_conversation.forest
    assert set(theorem.KINDS) <= set(forest.kinds)
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [over_the_wire(
                lemma("rev_length"),
                lemma("shows_it", for_any=({"name": "shows", "type": "'a list"},), premises=(),
                      conclusion="length (rev shows) = length shows", english="A reserved name"),
                lemma("clash", for_any=({"name": "xs", "type": "'a list"},), premises=(),
                      conclusion="xs = (0::nat)", english="Refused"))]})
        text = text_of(result)
        assert not result.is_error and text.count("Error:") == 1, text
        (s,) = forest.sub_nodes
        (x,) = s.sub_nodes
        p, q, r = x.sub_nodes
        assert x.import_sessions == ["HOL", "TAT_Std"]                 # the declared import ran
        for node in (p, q):
            assert isinstance(node._status, M.Ready) and node._status.messages == ()
            assert await node.goal_state.is_initialized() and await node.resulting_state().is_initialized()
        assert x.keywords is not None and {"shows", "lemma", "and"} <= x.keywords and "rev_length" not in x.keywords
        out = tree_output(q)
        q.emit(0, out)
        assert '  fixes "shows" :: "\'a list"' in out.getvalue().splitlines()   # a keyword as a name (§5)
        assert isinstance(r._status, M.CannotEvaluate) and not await r.goal_state.is_initialized()
        assert r._status.messages[0].unicode.startswith("Type unification failed"), r._status.messages
        recalled = await session.call_tool("recall", {"node_id": "theory_TAT_Std_A"})
        lines = text_of(recalled).splitlines()
        assert not recalled.is_error and lines[:19] == [
            "- theory_TAT_Std_A (incomplete)",
            "  imports: Main",
            "  declarations:",
            "    - lemma_rev_length (valid statement, proof not started)",
            "      length (rev xs) = length xs",
            '      if ne: "xs ≠ []"',
            "      for xs :: \"'a list\"",
            "      The length of a reversed list",
            "      " + Proof_Job.short_construct_line(),
            "    - lemma_shows_it (valid statement, proof not started)",
            "      length (rev shows) = length shows",
            "      for shows :: \"'a list\"",                                # against no keyword (§8)
            "      A reserved name",
            "      " + Proof_Job.short_construct_line(),
            "    - lemma_clash (invalid statement)",
            "      xs = (0::nat)",
            "      for xs :: \"'a list\"",
            "      Refused",
            "      Error:"], lines
        assert lines[19].startswith("        Type unification failed"), lines
    messages, what = await isabelle_driver.call(
        forest.conversation, "TAT.Theorem.evaluate",
        (p.state.to_msgpack(), p.goal_state.to_msgpack(), p.resulting_state().to_msgpack(),
         (("lemma", "again", [["xs", "'a list"]], [], "xs = (0::nat)", []), (False, None, None, None, None), [])))
    assert messages and what is None                                         # `[[msgs], nil]` (COMMON.md §3)
    assert not await p.goal_state.is_initialized() and await p.resulting_state().is_initialized()
    messages, what = await isabelle_driver.call(                             # `[[], [hash, [a, b]]]`: no attribute, no
        forest.conversation, "TAT.Theorem.evaluate",                         # notice, no hint
        (p.state.to_msgpack(), p.goal_state.to_msgpack(), p.resulting_state().to_msgpack(), p.message()))
    assert (messages, what) == ([], [p.goal_hashes[0], [[None, None, None, []], None]])
    assert A_HASH == p.goal_hashes[0] and await p.goal_state.is_initialized()
    messages, what = await isabelle_driver.call(                             # the second operation refused: `rev_length` is
        forest.conversation, "TAT.Theorem.evaluate",                         # a fact of the input state already, which only
        (p.resulting_state().to_msgpack(), p.goal_state.to_msgpack(),        # the admission records (COMMON §3: a failure
         p.resulting_state().to_msgpack(), p.message()))                     # anywhere empties `goal_state`)
    assert what is None and messages[0].startswith("Duplicate fact declaration"), messages
    assert not await p.goal_state.is_initialized() and await p.resulting_state().is_initialized()


async def test_an_undeclared_or_unused_variable_is_refused(std_conversation):
    """§2, §6: a variable the premises or the conclusion use that `for_any`
    does not declare — Isabelle fixed it by itself — makes the statement
    an obstacle, `goal_state` empty, with §6's sentence naming the
    variables in alphabetical order; so does a variable `for_any` declares
    and neither uses, one only under the statement's own `⋀` included, with
    COMMON §4's unused-variable sentence after the undeclared one; a
    variable a premise alone uses is used; a premise whose `concept` is not
    a concept, refused before the statement runs, with §6's sentence."""
    one_unused, two_unused = (line for line in fenced_lines(COMMON, "4.") if line.startswith("The field `statement.for_any`"))
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [over_the_wire(
                lemma("one", for_any=(), premises=(), conclusion="rev (rev ys) = ys", english="One"),
                lemma("two", for_any=({"name": "y", "type": "'a list"},),
                      premises=({"name": "ne", "term": "zs ≠ []"},),
                      conclusion="rev (rev ys) = ys", english="Two, one of them in a premise, and one unused"),
                lemma("unused", for_any=({"name": "y", "type": "nat"}, {"name": "xs", "type": "'a list"},
                                         {"name": "z", "type": "nat"}),
                      premises=(), conclusion="rev (rev xs) = xs", english="Two declared variables unused"),
                lemma("bound", for_any=({"name": "x", "type": "nat"},), premises=(),
                      conclusion="⋀x::nat. x = x", english="A declared variable only under the statement's own binder"),
                lemma("premise", for_any=({"name": "xs", "type": "'a list"},),
                      premises=({"name": "ne", "term": "xs ≠ []"},), conclusion="True",
                      english="A variable a premise alone uses"),
                lemma("not_a_concept", for_any=({"name": "L"},),
                      premises=({"structure": "L", "concept": "'a list", "use_syntax": False},), conclusion="True",
                      english="A premise whose concept is a type but no concept"))]})
        assert not result.is_error and "evaluation stopped at lemma_one" in text_of(result), text_of(result)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_A", "ignore_error": True})
        assert not result.is_error, text_of(result)
        (s,) = forest.sub_nodes
        (x,) = s.sub_nodes
        one, two, unused, bound, premise, not_a_concept = x.sub_nodes
        assert isinstance(one._status, M.CannotEvaluate) and not await one.goal_state.is_initialized()
        assert [m.unicode for m in one._status.messages] == ["Undeclared variable `ys`: declare it in `for_any`."]
        assert isinstance(two._status, M.CannotEvaluate)
        assert [m.unicode for m in two._status.messages] == [
            "Undeclared variables `ys` and `zs`: declare them in `for_any`.", one_unused]
        assert isinstance(unused._status, M.CannotEvaluate) and not await unused.goal_state.is_initialized()
        assert [m.unicode for m in unused._status.messages] == [two_unused]
        assert isinstance(bound._status, M.CannotEvaluate)
        assert [m.unicode for m in bound._status.messages] == [
            "The field `statement.for_any` declares `x`, but it is not used."]
        assert isinstance(premise._status, M.Ready) and premise._status.messages == ()
        assert isinstance(not_a_concept._status, M.CannotEvaluate) and not await not_a_concept.goal_state.is_initialized()
        assert [m.unicode for m in not_a_concept._status.messages] == [
            line for line in fenced_lines(TH, "6.") if line.startswith("The field `statement.premises[0].concept`")]


async def test_a_refused_statement_names_the_symbols_no_structure_reads(std_conversation):
    """§6: after a concept with a symbol, a refused statement that has no
    premise setting `use_syntax` gets one of §6's two forms after Isabelle's
    messages: the one naming the structure where it writes the structure's
    concept fact, the other where only a `for_any` type names the concept;
    with the premise setting it the statement goes through; one naming no
    concept's type gets none.  The first form is the notice of a statement
    that goes through, follows the undeclared-variable message on a name
    read as a free variable, and tells a structure bound in the statement
    to write the subscript; two keys are joined in number, and a concept's
    type that the structure does not determine is `...`."""
    [named, named_two] = [line for line in fenced_lines(TH, "6.")
                          if line.startswith("In the field `statement`, `*`") and "If you mean `G`'s, give" in line]
    [subscript, subscript_two] = [line for line in fenced_lines(TH, "6.")
                                  if line.startswith("In the field `components[1].where[0].term`, `*`")]
    [template] = [line for line in fenced_lines(TH, "6.") if "not read as a structure's" in line]
    tmon = {"kind": "concept", "english": "A carrier with a multiplication", "name": "tmon",
            "type_parameters": [{"name": "'a"}], "defining_type": True,
            "components": [{"name": "carrier", "type": "'a set"},
                           {"name": "mult", "type": "'a ⇒ 'a ⇒ 'a",
                            "syntax": {"form": "infixl", "symbol": "*", "priority": 70}}]}

    def on_g(name, use_syntax):
        return lemma(name, for_any=({"name": "G"}, {"name": "x", "type": "'a"}), english="Squares stay",
                     premises=({"structure": "G", "concept": "'a tmon", "use_syntax": use_syntax},
                               {"term": "x ∈ carrier⇘G⇙"}), conclusion="x * x ∈ carrier⇘G⇙")
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [over_the_wire(
                tmon, on_g("unmarked", False), on_g("marked", True),
                lemma("typed", for_any=({"name": "G", "type": "'a tmon"}, {"name": "x", "type": "'a"}),
                      premises=({"term": "x ∈ carrier⇘G⇙"},), conclusion="x * x ∈ carrier⇘G⇙",
                      english="Squares stay, the concept named in a type"),
                lemma("plain", for_any=({"name": "x", "type": "'a"},), premises=(), conclusion="x * x = x",
                      english="No concept"),
                lemma("ready", for_any=({"name": "G"}, {"name": "x", "type": "int"}), english="Squares on int",
                      premises=({"structure": "G", "concept": "int tmon", "use_syntax": False},),
                      conclusion="x * x = x * x"),
                lemma("names", for_any=({"name": "G"}, {"name": "x", "type": "'a"}), english="In the carrier",
                      premises=({"structure": "G", "concept": "'a tmon", "use_syntax": False},),
                      conclusion="x ∈ carrier"),
                lemma("bound", for_any=({"name": "x", "type": "'a"},), premises=(), english="Bound",
                      conclusion="∀G::'a tmon. tmon G ⟶ x * x = x"),
                lemma("two", for_any=({"name": "G"}, {"name": "x", "type": "'a"}), english="Two keys",
                      premises=({"structure": "G", "concept": "'a tmon", "use_syntax": False},),
                      conclusion="x * x ∈ carrier"),
                lemma("bound_two", for_any=({"name": "x", "type": "'a"},), premises=(), english="Two keys, bound",
                      conclusion="∀G::'a tmon. tmon G ⟶ x * x ∈ carrier"),
                lemma("untyped", for_any=({"name": "G"}, {"name": "x", "type": "int"}), english="An untyped structure",
                      premises=({"term": "tmon G"},), conclusion="x * x = x * x"))]})
        assert not result.is_error, text_of(result)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_A", "ignore_error": True})
        assert not result.is_error, text_of(result)
    (s,) = forest.sub_nodes
    (x,) = s.sub_nodes
    _, unmarked, marked_, typed, plain, ready, names, bound, two, bound_two, untyped = x.sub_nodes
    named, named_two = (line.replace("group", "tmon") for line in (named, named_two))
    subscript, subscript_two = (line.replace("components[1].where[0].term", "statement").replace("group", "tmon")
                                for line in (subscript, subscript_two))
    for refused, sentence in ((unmarked, named), (typed, template), (bound, subscript), (two, named_two),
                              (bound_two, subscript_two)):
        assert isinstance(refused._status, M.CannotEvaluate)
        messages = [m.unicode for m in refused._status.messages]
        assert len(messages) > 1 and messages[-1] == sentence, messages
    assert isinstance(marked_._status, M.Ready), marked_._status
    assert isinstance(plain._status, M.CannotEvaluate)
    assert not any("structure's" in m.unicode for m in plain._status.messages), plain._status.messages
    assert isinstance(ready._status, M.Ready), ready._status
    assert [m.unicode for m in ready._status.messages] == [named.replace("'a tmon", "int tmon")]
    assert isinstance(names._status, M.CannotEvaluate)
    assert [m.unicode for m in names._status.messages] == [
        "Undeclared variable `carrier`: declare it in `for_any`.", named.replace("`*`", "`carrier`")]
    assert isinstance(untyped._status, M.Ready), untyped._status
    assert [m.unicode for m in untyped._status.messages] == [named.replace('"\'a tmon"', "...")]


def marked(name, conclusion, attributes, for_any=(), premises=(), english="A marked fact"):
    return lemma(name, conclusion, english, tuple({"name": v, "type": t} for v, t in for_any),
                 tuple({"term": p} for p in premises)) | {"attributes": attributes}


@pytest.mark.isabelle(deadline=900)
async def test_the_marks_are_written_as_isabelle_attributes(std_conversation):
    """§6 through `TAT.Theorem.evaluate`: `simp`; `cong_rule` on a fact
    `equivp t`, `simplifier_relation`, and on a congruence rule, `cong`,
    each with `rule_format` ahead where the statement has `⟶` and not for
    a statement that only its storing normalises; a relation that is not
    the statement's, Isabelle's refusal; `concept_rule` decided, `!` for
    `safe`; the covering check's refusal of one rule and its notice of two;
    a conclusion that is no concept fact, with `simp` and without, and one
    the definitions give, refused with §6's sentences; the hint on an
    unmarked rule; §5's brackets and §8's line.  Last, the callback under a
    record: a record Isabelle takes is run as recorded, one it refuses is
    decided again."""
    from test_concept import CGROUP, CMONOID
    from test_define import definition, eq
    refusals, notice, [hint] = fenced_blocks(TH, "6.")[-3:]
    refused_no_rule, refused_one_rule, refused_no_kind, refused_no_kind_simp = refusals
    R = ("R", "'a ⇒ 'a ⇒ bool")
    G = ("G", "'a cgroup")
    XS = (R, ("xs", "'a list"), ("ys", "'a list"))
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_A") | {"children": [
                CMONOID, CGROUP,
                definition("cen", (eq("cen G = G", G="'a cgroup"),), "The group itself", type="'a cgroup ⇒ 'a cgroup"),
                definition("tw", (eq("tw G = G", G="'a cgroup"),), "The group again", type="'a cgroup ⇒ 'a cgroup"),
                marked("rr", "rev (rev xs) = xs", {"simp": True}, (("xs", "'a list"),)),
                marked("la_equiv", "equivp (list_all2 R)", {"cong_rule": "list_all2 R"}, (R,), ("equivp R",)),
                marked("la_equiv_imp", "equivp R ⟶ equivp (list_all2 R)", {"cong_rule": "list_all2 R"}, (R,)),
                marked("la_rev", "list_all2 R (rev xs) (rev ys)", {"cong_rule": "list_all2 R"}, XS,
                       ("list_all2 R xs ys",)),
                marked("la_rev_imp", "list_all2 R xs ys ⟶ list_all2 R (rev xs) (rev ys)",
                       {"cong_rule": "list_all2 R"}, XS),
                marked("la_rev_beta", "(λzs. list_all2 R (rev xs) (rev zs)) ys", {"cong_rule": "list_all2 R"}, XS,
                       ("list_all2 R xs ys",)),
                marked("la_other", "equivp (list_all2 R)", {"cong_rule": "list_all2 (=)"}, (R,), ("equivp R",)),
                marked("unmarked", "cgroup (cen G)", {}, (G,), ("cgroup G",)),
                marked("cen_group", "cgroup (cen G)", {"concept_rule": {"safe": True}}, (G,), ("cgroup G",)),
                marked("tw_group", "cgroup (tw G)", {"concept_rule": {"safe": False}}, (G,), ("cgroup G",)),
                marked("cen_again", "cgroup (cen G)", {"concept_rule": {"safe": False}}, (G,), ("cgroup G",)),
                marked("tw_cen", "cgroup (tw (cen G))", {"concept_rule": {"safe": False}}, (G,), ("cgroup G",)),
                marked("no_kind", "cen G = G", {"concept_rule": {"safe": False}}, (G,), ("cgroup G",)),
                marked("no_kind_simp", "cen G = G", {"simp": True, "concept_rule": {"safe": False}}, (G,),
                       ("cgroup G",)),
                marked("no_rule", "cmonoid G", {"concept_rule": {"safe": False}}, (G,), ("cgroup G",))]})]})
        assert not result.is_error and "evaluation stopped at lemma_la_other" in text_of(result), text_of(result)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_A", "ignore_error": True})
        assert not result.is_error, text_of(result)
    ((x,),) = (s.sub_nodes for s in forest.sub_nodes)
    nodes = {n.name: n for n in x.sub_nodes if isinstance(n, Theorem)}

    def recorded(name):
        n = nodes[name]
        return tuple(a.unicode if a is not None else None for a in (n.concept_rule_attribute, n.cong_rule_attribute))

    def messages(name):
        return [m.unicode for m in getattr(nodes[name]._status, "messages", ())]
    for name in ("rr", "la_equiv", "la_equiv_imp", "la_rev", "la_rev_imp", "la_rev_beta", "unmarked", "cen_group",
                 "tw_group", "tw_cen"):
        assert isinstance(nodes[name]._status, M.Ready), (name, nodes[name]._status)
    for name in ("la_other", "cen_again", "no_kind", "no_kind_simp", "no_rule"):
        assert isinstance(nodes[name]._status, M.CannotEvaluate), (name, nodes[name]._status)
    assert recorded("rr") == (None, None) and messages("rr") == []
    assert recorded("la_equiv") == (None, 'simplifier_relation "list_all2 R"')
    assert recorded("la_equiv_imp") == (None, 'rule_format, simplifier_relation "list_all2 R"')
    assert recorded("la_rev") == (None, 'cong "list_all2 R"')
    assert recorded("la_rev_imp") == (None, 'rule_format, cong "list_all2 R"')
    assert recorded("la_rev_beta") == (None, 'cong "list_all2 R"')                  # stored β-normal: no rule_format
    [head, fact] = messages("la_other")[0].splitlines()                       # the fact on the next line (D20)
    assert head == 'This fact is about the relation "list_all2 R", not about the relation "list_all2 (=)":'
    assert fact.strip() == "equivp R ⟹ equivp (list_all2 R)", fact
    assert recorded("cen_group") == ("concept_intro!", None) and messages("cen_group") == []
    assert recorded("tw_group") == ("concept_intro", None) and messages("tw_group") == []
    assert messages("cen_again") == [refused_one_rule.replace("center_comm: grp G ⟹ cgrp (center G)",
                                                              "cen_group: cgroup G ⟹ cgroup (cen G)")]
    assert recorded("tw_cen") == ("concept_intro", None)
    assert messages("tw_cen") == ["\n".join([notice[0], "  tw_group: cgroup G ⟹ cgroup (tw G)",
                                             "  cen_group: cgroup G ⟹ cgroup (cen G)", notice[-1]])]
    assert messages("no_kind") == [refused_no_kind] and messages("no_kind_simp") == [refused_no_kind_simp]
    assert messages("no_rule") == [refused_no_rule]
    assert messages("unmarked") == [hint]
    out = tree_output(nodes["la_equiv_imp"])
    nodes["la_equiv_imp"].emit(0, out)
    assert 'lemma la_equiv_imp [rule_format, simplifier_relation "list_all2 R"]:' in out.getvalue().splitlines()
    out = tree_output(nodes["cen_group"])
    nodes["cen_group"].emit(0, out)
    assert "lemma cen_group [concept_intro!]:" in out.getvalue().splitlines()
    p = nodes["cen_group"]

    async def under(record):
        """The callback on `cen_group` with `record` as its recorded attribute."""
        statement_part, marks, concepts = p.message()
        return await isabelle_driver.call(
            forest.conversation, "TAT.Theorem.evaluate",
            (p.state.to_msgpack(), p.goal_state.to_msgpack(), p.resulting_state().to_msgpack(),
             (statement_part, (*marks[:3], record, None), concepts)))
    assert await under("concept_intro!") == [[], [A_HASH, [["concept_intro!", None, None, []], None]]]
    assert await under("concept_intro") == [[], [A_HASH, [["concept_intro", None, None, []], None]]]  # run as recorded
    assert await under("concept_extraction") == [[], [A_HASH, [["concept_intro!", None, None, []], None]]]  # refused:
                                                                                                         # decided again
    async with std_conversation.client() as session:
        recalled = text_of(await session.call_tool("recall", {"node_id": "lemma_la_rev"}))
    assert recalled.startswith('- lemma_la_rev [cong_rule "list_all2 R"] ('), recalled


@pytest.mark.isabelle(deadline=300)
async def test_a_theorem_is_constructed_checked_invalidated_and_constructed_again(std_conversation, tmp_path):
    """§7 through the two callbacks, on a goal Sledgehammer's automation
    closes without the agent: `construct` starts the proof construction,
    which settles `SUCCEEDED` with the proof and its times and attaches a
    `PASSED` check, after which `construct` starts nothing; invalidated,
    `goal_state` empty, and evaluated with checks, the node gets a proof
    check that replays the product and passes, run again when the replay
    breaks down; a product that no longer
    proves the goal fails its check with an empty message, the
    notification sending the agent to `construct`, which proves the node
    again; under automatic construction the failed check starts it
    itself, the notification saying so."""
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [over_the_wire(
                lemma("rev_rev", for_any=({"name": "xs", "type": "'a list"},), premises=(),
                      conclusion="rev (rev xs) = xs", english="Reversing twice is the identity"))]})
        assert not result.is_error, text_of(result)
        (s,) = forest.sub_nodes
        (x,) = s.sub_nodes
        (p,) = x.sub_nodes
        result = await session.call_tool("construct", {"node_ids": ["lemma_rev_rev"]})
        assert not result.is_error and "Started the proof construction on `lemma_rev_rev`" in text_of(result)
        job = p.job()
        await until(lambda: job.outcome is not RUNNING, "the proof construction's outcome", 240.0)
        assert isinstance(job.outcome, Succeeded), job.outcome
        product = job.outcome.product
        assert set(product) == {"text", "thread_cpu", "wall"} and product["text"]
        assert all(isinstance(product[k], int) and product[k] >= 0 for k in ("thread_cpu", "wall"))
        assert p.check_outcome() is PASSED and p.mark(M.BRIEFING, 0) == "valid statement, proven"
        result = await session.call_tool("check_construct", {})
        assert "`lemma_rev_rev` is proven." in text_of(result), text_of(result)
        proven = job.outcome
        result = await session.call_tool("construct", {"node_ids": ["lemma_rev_rev"]})
        assert text_of(result).startswith("No construction job was started."), text_of(result)
        assert job.outcome is proven and p.check_outcome() is PASSED   # proven: `_check()` says no
        # invalidated: the check is cleared, the goal gone; an evaluation with checks replays the product
        await tm._invalidate(p)
        assert p.check_outcome() is None and p.mark(M.BRIEFING, 0) == "not evaluated"
        assert not await p.goal_state.is_initialized()
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_A", "checks": "blocking"})
        assert not result.is_error, text_of(result)
        assert p.check_outcome() is PASSED and p.mark(M.BRIEFING, 0) == "valid statement, proven"
        # a replay that breaks down in its first run: the check is run again and passes
        broke = tmp_path / "broke_down"
        good = job.outcome
        job.outcome = Succeeded({**product, "text":
            f'(tactic \\<open>fn st => if File.exists (Path.explode "{broke}") then simp_tac \\<^context> 1 st '
            f'else (File.write (Path.explode "{broke}") ""; raise Exn.Interrupt_Breakdown)\\<close>)'})
        await tm._invalidate(p)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_A", "checks": "blocking"})
        assert not result.is_error, text_of(result)
        assert broke.exists() and p.check_outcome() is PASSED
        job.outcome = good
        # a product that no longer proves the goal: the check fails with an empty message
        bad = Succeeded({**product, "text": "(rule refl)"})
        job.outcome = bad
        await tm._invalidate(p)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_A", "checks": "blocking"})
        assert p.check_outcome() == Failed("") and p.mark(M.BRIEFING, 0) == "valid statement, bad proof"
        text = text_of(result)
        assert "The proof of `lemma_rev_rev` no longer holds. Call `construct` to prove it again." in text, text
        assert job.can_start()
        result = await session.call_tool("construct", {"node_ids": ["lemma_rev_rev"]})
        assert not result.is_error, text_of(result)
        await until(lambda: job.outcome is not RUNNING, "the proof construction's outcome", 240.0)
        assert isinstance(job.outcome, Succeeded) and p.check_outcome() is PASSED
        assert p.mark(M.BRIEFING, 0) == "valid statement, proven"
        out = tree_output(p)
        p.emit(0, out)
        assert out.getvalue().splitlines()[-1] == "  by stored_proof"
        # under automatic construction, the failed check starts the construction itself
        job.outcome, job.auto_construct = bad, True
        await tm._invalidate(p)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_A", "checks": "blocking"})
        text = text_of(result)
        assert ("The proof of `lemma_rev_rev` no longer holds, so its proof construction was started"
                " automatically; call `check_construct` before you exit.") in text, text
        await until(lambda: job.outcome is not RUNNING, "the proof construction's outcome", 240.0)
        assert isinstance(job.outcome, Succeeded) and p.check_outcome() is PASSED


@pytest.mark.isabelle(deadline=300)
async def test_isabelle_tat_compile_writes_the_theory_and_isabelle_reads_it(std_harness, request, tmp_path):
    """`isabelle TAT_compile` on a directory made with the plugin (`TAT_new
    -P`, which the tool reads the plugin from) that a conversation of the
    plugin's run left, a theory of one theorem admitted: under `theories/`
    the file holds §5's text with `sorry` under the header carrying the
    declared import, the ROOT's `sessions` clause names `TAT_Std`, and the
    tool's Isabelle read the ROOT and the header, the import resolved:
    exit 0; nothing outside `theories/` is touched."""
    wd = tmp_path / "wd"
    wd.mkdir()
    assert tat_new("-P", std_harness.plugin, str(wd)).returncode == 0
    await leave(std_harness, request, wd, "TAT_Std_C",
                ts.theory("TAT_Std_C_A") | {"children": [lemma("rev_length")]}, evaluate=1)
    (wd / "TAT_Std_C").mkdir()
    (wd / "TAT_Std_C" / "Gone.proof-store").write_text("of no tree")
    r = await compiled(std_harness, str(wd))
    assert r.returncode == 0 and r.stderr == "", r
    assert r.stdout.splitlines()[1:] == ["TAT_Std_C/TAT_Std_C_A.thy written", "ROOT written"]
    [lines, _] = fenced_blocks(TH, "5.")
    assert (wd / "theories" / "TAT_Std_C" / "TAT_Std_C_A.thy").read_text() == (
        'theory "TAT_Std_C_A"\n  imports "Main" "TAT_Std.TAT_Std"\nbegin\n'
        + "".join(ascii_of_unicode(line) + "\n" for line in lines[:-1]) + "  sorry\nend\n")
    assert (wd / "TAT_Std_C" / "Gone.proof-store").read_text() == "of no tree"
    assert (wd / "theories" / "ROOT").read_text() == (
        'session "TAT_Std_C" in "TAT_Std_C" = "HOL" +\n'
        '  sessions\n    "TAT_Std"\n  theories\n    "TAT_Std_C_A"\n')


@pytest.mark.isabelle(deadline=600)
async def test_a_construction_after_a_compile_writes_no_proof_store(std_harness, request, tmp_path):
    """§7 on a working directory a conversation of the plugin's run left
    and a compile wrote, the tree's folder under `theories/` now the
    `master_dir` its header is evaluated under: the next conversation
    proves the lemma, on a goal the hammer closes, and `theories/` stays
    byte-identical, with no `.proof-store` anywhere else under the working
    directory: the construction writes no proof store
    (node_classes/COMMON.md §3)."""
    wd = tmp_path / "wd"
    wd.mkdir()
    assert tat_new("-P", std_harness.plugin, str(wd)).returncode == 0
    await leave(std_harness, request, wd, "TAT_Std_P",
                ts.theory("TAT_Std_P_A") | {"children": [lemma("rev_length")]}, evaluate=1)
    r = await compiled(std_harness, str(wd))
    assert r.returncode == 0 and r.stderr == "", r
    before = files(wd / "theories")
    assert (wd / "theories" / "TAT_Std_P").is_dir() and before
    handle = await std_harness.converse(wd, request.node.nodeid)
    try:
        async with handle.client() as session:
            result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_P_A"})
            assert not result.is_error, text_of(result)
            result = await session.call_tool("construct", {"node_ids": ["lemma_rev_length"]})
            assert not result.is_error, text_of(result)
            (s,) = handle.forest.sub_nodes
            (x,) = s.sub_nodes
            (p,) = x.sub_nodes
            job = p.job()
            await until(lambda: job.outcome is not RUNNING, "the proof construction's outcome", 240.0)
            assert isinstance(job.outcome, Succeeded), job.outcome
    finally:
        await std_harness.await_ending()
    assert files(wd / "theories") == before
    assert [p for p in wd.rglob("*.proof-store") if wd / "theories" not in p.parents] == []


def test_the_field_check_refuses_a_type_holding_an_underscore():
    """§4 (COMMON.md §4): a `for_any` type and a premise's `concept`,
    written or recalled, holding `_`; a term holding `_` passes."""
    f, x = forest()
    e = field_check(f, x, [lemma("p", for_any=({"name": "xs", "type": "_ list"},))])
    assert str(e) == no_dummy_type_refusal("statement.for_any[0].type")
    e = field_check(f, x, [lemma("p", premises=({"structure": "G", "concept": "_ group", "use_syntax": True},))])
    assert e.field == "statement.premises[0].concept"
    e = field_check(f, x, [lemma("p", premises=({"term": "group (G :: _ group) ⟦structure⟧"},))])
    assert e.field == "statement.premises[0].concept"
    assert field_check(f, x, [lemma("p", premises=({"term": "group (G :: _ group)"},))]) is None
    assert field_check(f, x, [lemma("p", conclusion="length (xs :: _ list) = length xs")]) is None
    inv(f)
