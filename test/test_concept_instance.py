"""`ConceptInstance` and `ConceptFamily` (node_classes/CONCEPT_INSTANCE.md):
with no Isabelle, the schemas and the descriptions (§2, §3, §9), the names
and `gen`'s refusals, the field check and the amend (§4), the store (§1),
the place, the message and the notices (§6), the mark and the jobs'
sentences (§7), what the nodes print (§8, §9) and the emitted text (§5,
§9); through the std harness, instances of every kind admitted with their
notices, the file read back, two proofs replayed, and the refusals of §6.
Run: python -m pytest test/test_concept_instance.py
"""

import copy
import io
import json

import jsoncomment
import pytest

import stand_ins
import test_model as tm
import test_session_theory as ts
from baselines import DOCS, fenced_blocks, no_dummy_type_refusal, table_rows
from harness import text_of
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode
from isabelle_theory_agent import compile as C, edit, model as M, plugin
from isabelle_theory_agent.exceptions import InvalidField, InvalidName
from isabelle_theory_agent.jobs import NOT_STARTED, PASSED, Failed, Succeeded
from isabelle_theory_agent.std import common, concept, concept_instance, statement
from isabelle_theory_agent.std.concept_instance import ConceptFamily, ConceptInstance
from ml_process import read_back
from std_forest import (
    HASH, KINDS, assert_a_missing_row_is_refused_at_start, assert_goal_hashes_stored, field_check, forest, insert, inv,
    refused, reloaded)
from test_concept import CCOMM_GROUP, CGROUP, CMONOID, ORDERED_GROUP, constant, declared
from test_descriptions import descriptions
from test_lifting_context import block as lifting_context
from test_model import locked, run
from test_session_theory import Forest_Under_Test, session, theory, tree_output
from test_theorem import PROVED, assert_the_eleven_ways, with_proof
from test_typedef import definition as typedef, lift

table = ts.table                    # the fake state slot table and the fake wire, per test
CI = DOCS / "node_classes" / "CONCEPT_INSTANCE.md"

NORMAL = json.loads("\n".join(fenced_blocks(CI, "2.")[0]))        # §2's construct
[UNDECLARED] = [b for b in fenced_blocks(CI, "6.") if b[0].startswith("Undeclared")]
[PLACE] = [b for b in fenced_blocks(CI, "6.") if "is not a family" in b[0]]
[A_TYPE] = [b for b in fenced_blocks(CI, "6.") if b[0].startswith("The field")]
UNMARKED, SYMBOLS = [b for b in fenced_blocks(CI, "6.") if b[0].startswith("In the field")]
OWN, SHARED, CLOSED = [b for b in fenced_blocks(CI, "6.") if b[0].startswith(("Defined", "No parameter"))]
FAMILY = {"kind": "concept_family", "english": "The structures on the integers", "name": "int"}


def instance(name="int", concept="int group", where=(), english="The group of the integers", **fields):
    """A construct of `concept_instance`; `where` pairs of a path and a term, or the string."""
    entries = where if isinstance(where, str) else [
        w if isinstance(w, dict) else {"component": w[0], "term": w[1]} for w in where]
    return {"kind": "concept_instance", "english": english, "name": name, "concept": concept, "where": entries, **fields}


def printed(node, mode=M.RECALL, depth=0) -> list[str]:
    out = io.StringIO()
    node.print_fields(0, out, mode, depth)
    return out.getvalue().splitlines()


def emitted(node) -> list[str]:
    out = tree_output(node)
    node.emit(0, out)
    return out.getvalue().splitlines()


# --- the schemas and the descriptions (§2, §3, §9) ---------------------------

def test_the_schemas_and_the_descriptions_are_the_documents():
    [_, schema] = fenced_blocks(CI, "2.")
    expected = jsoncomment.JsonComment().loads("\n".join(schema).replace(
        "{ ...VARIABLE_DEFS, ...PREMISE_DEFS, ...COMPONENT_SPEC_DEFS }", "{}"))
    expected["$defs"] = {**statement.VARIABLE_DEFS, **statement.PREMISE_DEFS, **concept.COMPONENT_SPEC_DEFS}
    assert ConceptInstance.construct_schema == expected
    own = descriptions(ConceptInstance.construct_schema)
    for d in descriptions(expected["$defs"]):
        own.remove(d)
    assert own == ["\n".join(b) for b in fenced_blocks(CI, "3.")]
    family_schema, _ = fenced_blocks(CI, "9.")
    assert ConceptFamily.construct_schema == jsoncomment.JsonComment().loads("\n".join(family_schema))


def test_a_field_left_out_or_null_has_its_default():
    """§2: `where` an empty list, a condition's `use_syntax` false; a value
    written is taken as written."""
    schema = ConceptInstance.construct_schema
    construct = {"kind": "concept_instance", "english": "e", "name": "n", "concept": "int group"}
    condition = {"name": "c", "structure": "G", "concept": "'a group"}
    for written, read in (({}, False), ({"use_syntax": None}, False), ({"use_syntax": True}, True)):
        checked = plugin.check_call(schema, "concept_instance", construct | {"conditions": [condition | written]},
                                    construct=True)
        assert checked["conditions"] == [condition | {"use_syntax": read}]
    for written in ({}, {"where": None}):
        assert plugin.check_call(schema, "concept_instance", construct | written, construct=True)["where"] == []
    for where in ([], [{"component": "one", "term": "0"}], "inherit from family"):
        assert plugin.check_call(schema, "concept_instance", construct | {"where": where}, construct=True)["where"] == where


# --- the names and `gen` (§4) ------------------------------------------------

def test_the_names_are_section_4_s():
    """The id's part of a concept is the table's; a member's full name and
    the family's alone make one node; the family's id."""
    rows = [[cell.strip("`") for cell in row] for row in table_rows(CI, "4.")]
    parts = rows[[r[0] for r in rows].index("concept") + 1:]
    assert len(parts) == 3
    for text, part in parts:
        assert concept_instance.concept_part(IsaTerm.from_agent(text)) == part
    for text, part in (("int Group.α", "alpha"), ("int group⇩C", "group_sub_C"), ("int group\\<^sub>C", "group_sub_C")):
        assert concept_instance.concept_part(IsaTerm.from_agent(text)) == part
    for written in ("int", "int.group"):
        f, x = forest(FAMILY, instance(written))
        family, node = x.sub_nodes
        assert (node.written_name, node.declared_name, node.name) == (written, "int", "int_group")
        assert (f.id_of(node), f.id_of(family)) == ("instance_int_group", "family_int")
        inv(f)


def test_gen_refuses_the_concept_then_the_name():
    blank, unknown, name = fenced_blocks(CI, "4.")[0]
    f, x = forest()
    e = refused(f, x, [instance("no.name", " ")], InvalidField)
    assert e._cause() == blank and e.field == "concept"
    e = refused(f, x, [instance("no.name", "int group)")], InvalidField)
    assert e._cause() == unknown and e.field == "concept"
    for text in ("+", "'a group 1"):
        assert "is not a known concept." in refused(f, x, [instance(concept=text)], InvalidField)._cause()
    assert refused(f, x, [instance("int.monoid")], InvalidName)._cause() == name
    for bad in ("", ".group", "a-b", "x_", "a.int.group", "int.group.group"):
        refused(f, x, [instance(bad)], InvalidName)
    e = refused(f, x, [FAMILY | {"name": "a-b"}], InvalidName)
    assert e._cause() == name.replace("constant name", "family name").replace("int.monoid", "a-b")
    assert x.sub_nodes == []
    inv(f)


def test_a_condition_without_a_name_gets_one():
    """§4: made as a lemma's premise's, `cond` for an ordinary one; never
    stored, and the node prints it."""
    conditions = [{"structure": "K", "concept": "'a group", "use_syntax": True}, {"term": "0 < p"},
                  {"term": "p < q"}, {"structure": "sub N", "concept": "'a group", "use_syntax": False}]
    f, x = forest(instance(conditions=conditions))
    (p,) = x.sub_nodes
    names = [n.unicode for n in p.condition_names()]
    assert names == ["group_K", "cond", "cond1", "group"]
    assert all(c.name is None for c in p.conditions)
    lines = printed(p)
    assert lines[lines.index("conditions:") + 1:lines.index("conditions:") + 5] == [
        '  group_K: "group (K :: \'a group)" ⟦structure⟧', '  cond: "0 < p"', '  cond1: "p < q"',
        '  group: "group (sub N :: \'a group)"']


def test_the_field_check_s_order_and_fields():
    f, x = forest()

    def field(**fields):
        e = field_check(f, x, [instance(**fields)])
        return e and e.field
    bad_parameter = [{"name": "p"}, {"name": "p"}]
    bad_condition = [{"name": "c-d", "term": "0 < p"}]
    bad_where = [("carrier.", "UNIV"), ("one", " ")]
    assert field(parameters=bad_parameter, conditions=bad_condition, where=bad_where) == "parameters[1].name"
    assert field(conditions=bad_condition, where=bad_where) == "conditions[0].name"
    assert field(where=bad_where) == "where[0].component"
    assert field(where=bad_where[1:]) == "where[0].term"
    # the structure mark is Isabelle's to read; the line `recall` prints is the second form
    assert field(conditions=[{"name": "c", "term": "G ⟦structure⟧"}], where=[("mult", "G ⟦structure⟧")]) is None
    _, y = forest(instance(conditions=[{"name": "c", "term": "group (K :: 'a group) ⟦structure⟧"}]))
    assert y.sub_nodes[0].conditions[0] == statement.Structure_Premise(
        IsaTerm.from_agent("c"), IsaTerm.from_agent("K"), IsaTerm.from_agent("'a group"), True)
    assert field(where=[("others", "x"), ("add.mult", "(+)"), ("one", "0"), ("one", "0")]) is None
    assert field(where="inherit from family") is None and field_check(f, x, [NORMAL]) is None
    inv(f)


def test_an_amend_carries_the_outcome_and_the_name_with_the_goal():
    """§4: `english`, a condition's omitted name spelled out, `transparent`
    after its default and the member's full name carry; every other field
    does not; `full_name` goes with the outcome."""
    raw = instance(conditions=[{"term": "0 < p"}], parameters=[{"name": "p"}], where=[("one", "p")])
    refute = Failed("gave up", "refute")
    for same in (raw | {"english": "Other words"}, raw | {"name": "int.group"},
                 raw | {"conditions": [{"name": "cond", "term": "0 < p"}]},
                 raw | {"where": [{"component": "one", "term": "p", "transparent": True}]}):
        f, x = forest(raw)
        (p,) = x.sub_nodes
        p.full_name = "int.group"
        with_proof(p, M.READY_CLEAN, refute)
        (q,) = run(locked(f, edit.amend(p, [same])))
        assert q.goal_structure() == p.goal_structure() and q.job().outcome == refute, same
        assert q.full_name == "int.group" == f.store.get(q.identity, "full_name")
        assert q.job().failure_header(q.job().outcome) == "`int.group` may not satisfy the concept:"
        inv(f)
    for other in (raw | {"name": "nat"}, raw | {"concept": "int Group.group"}, raw | {"parameters": [{"name": "p", "type": "int"}]},
                  raw | {"conditions": [{"name": "pos", "term": "0 < p"}]}, raw | {"where": "inherit from family"},
                  raw | {"where": [{"component": "one", "term": "p", "transparent": False}]}):
        f, x = forest(raw)
        (p,) = x.sub_nodes
        p.full_name = "int.group"
        with_proof(p, M.READY_CLEAN, refute)
        (q,) = run(locked(f, edit.amend(p, [other])))
        assert q.job().outcome is NOT_STARTED and q.full_name is None, other
        inv(f)


# --- the store (§1, §9) --------------------------------------------------------

def test_the_fields_are_stored_and_a_missing_row_is_refused_at_start(tmp_path):
    full = instance("int.group", parameters=[{"name": "p", "type": "int"}, {"name": "q"}],
                    conditions=[{"term": "p < q"}, {"name": "g", "structure": "K", "concept": "'a group", "use_syntax": False}],
                    where=[{"component": "carrier", "term": "UNIV", "transparent": False}, ("others", "x")])
    before, after = reloaded(tmp_path / "TAT.sqlite", full, instance("zg", where="inherit from family"), FAMILY)
    keys = ("english", "written_name", "declared_name", "name", "concept", "parameters", "conditions", "where", "full_name")
    for b, a in list(zip(before, after))[:2]:
        assert [getattr(a, k) for k in keys] == [getattr(b, k) for k in keys]
        assert a.goal_structure() == b.goal_structure()
    assert before[0].where[0].transparent is False and before[0].where[1].transparent is None and after[1].where is None
    assert (after[2].english, after[2].name) == (FAMILY["english"], "int")
    assert_a_missing_row_is_refused_at_start(tmp_path / "TAT.sqlite", after[0].identity, (
        "english", "name", "concept", "parameters", "conditions", "where", "full_name"))
    assert_a_missing_row_is_refused_at_start(tmp_path / "TAT.sqlite", after[2].identity, ("english", "name"))
    assert_goal_hashes_stored(tmp_path / "hashes.sqlite", full, [HASH])


# --- the place (§6, §9) ----------------------------------------------------------

def test_the_places_are_section_6_s_and_section_9_s():
    f, x = forest({"kind": "section", "name": "s", "title": "S"}, ORDERED_GROUP, typedef(), lifting_context())
    s, c, t, l = x.sub_nodes
    for parent, instance_stands, family_stands in ((x, True, True), (s, True, True), (c, True, False),
                                                   (t, True, False), (l, False, False)):
        (family, node) = insert(f, parent, 0, [FAMILY, instance()])
        for n, stands in ((node, instance_stands), (family, family_stands)):
            refusal = n._refusal()
            assert refusal is None if stands else refusal.endswith(common.MOVE_IT_OUT), (parent, n)


# --- the message and the notices (§6) --------------------------------------------

def test_the_message_is_section_6_s():
    f, x = forest(NORMAL, instance("int.group", "int Group.group", "inherit from family"))
    p, q = x.sub_nodes
    goal = ("normal", "'a group", [("N", "'a set")],
            [("subgroup", "group (sub N :: 'a group)", False),
             ("conj", "\\<And>g n. g \\<in> carrier \\<Longrightarrow> n \\<in> N \\<Longrightarrow> g * n * inv g \\<in> N", False)],
            [("others", "sub N", True)])
    assert p.goal_structure() == goal
    assert p.message() == (goal, None, [("conditions[0].concept", "'a group")])
    assert q.message() == (("int", "int Group.group", [], [], None), "int.group", [])


def test_the_notices_are_section_6_s(monkeypatch):
    """The answer's records make the messages; `full_name` is recorded, and
    stays None where the command refuses."""
    a = ascii_of_unicode
    own = ("group.sub", a("'a group ⇒ 'a set ⇒ 'a group"), a('("sub⇘𝒮⇙")'))
    answers = {"normal": [[], [HASH, [[[a(m) for m in UNMARKED], []], ["group.sub", own, None]]]],
               "int": [[], [HASH, [[[], ["p", "q"]], ["int.group", None, ["comm_group", "group", "int.group"]]]]],
               "no": [["Isabelle's words"], None]}
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        NORMAL, instance(), instance("no")]})])
    (x,) = s.sub_nodes
    stand_ins.callbacks(monkeypatch, {"TAT.ConceptInstance.evaluate": lambda args: answers[args[3][0][0]]})
    run(x.evaluate_to(None, False))
    p, q, no = x.sub_nodes
    assert [m.unicode for m in p._status.messages] == [*UNMARKED, "\n".join(OWN)] and p.full_name == "group.sub"
    assert [m.unicode for m in q._status.messages] == [SHARED[0], CLOSED[1]] and q.full_name == "int.group"
    assert isinstance(no._status, M.CannotEvaluate) and no.full_name is None
    assert concept_instance.closed_notice(["p"]) == CLOSED[0]


# --- the mark and the jobs (§7) ----------------------------------------------------

def test_the_mark_reads_one_of_eleven_ways_and_the_owing_line_stands_while_unverified():
    [owing], sentences, _ = fenced_blocks(CI, "7.")
    f, x = forest(NORMAL)
    (p,) = x.sub_nodes
    [block] = [b for b in fenced_blocks(DOCS / "node_classes" / "LIFT_DEFINITION.md", "7.")
               if "(valid definition)" in "\n".join(b)]
    assert_the_eleven_ways(p, [line.replace(" definition", " instance") for line in block], owing, "instance")


def test_the_jobs_sentences_are_section_7_s():
    """The failure block's header names the instance, the notification the node."""
    _, (failed, refuted), (not_found, may_not) = fenced_blocks(CI, "7.")
    f, x = forest(instance("int.group"))
    (p,) = x.sub_nodes
    p.full_name = "int.group"
    with_proof(p, M.READY_CLEAN, Failed("no"))
    job = p.job()
    for kind in (None, "surrender", "resource_exhausted"):
        failure = Failed("no", kind) if kind else Failed("no")
        assert job.failure_header(failure) == failed
        assert job.finished_notification(failure) == not_found.replace("theory_X.instance_int_group", f.id_of(p)) + "\n  no"
    assert job.failure_header(Failed("no", "refute")) == refuted
    assert job.finished_notification(Failed("no", "refute")) == (
        may_not.replace("theory_X.instance_int_group", f.id_of(p)) + "\n  no")
    assert job.finished_notification(PROVED) == f"`{f.id_of(p)}` is proven."


# --- what the nodes print (§8, §9) ---------------------------------------------------

def test_the_node_prints_as_section_8_has_it():
    recalled, forms = fenced_blocks(CI, "8.")
    f, x = forest(NORMAL, instance("int.group", where="inherit from family"), instance("zg"),
                  instance("m", where=[{"component": "one", "term": "0", "transparent": False}, ("mult", "(+)")]), FAMILY)
    p, inherits, empty, opaque, family = x.sub_nodes
    p._status = M.Ready((IsaTerm.from_agent(concept_instance.instance_notice(
        ("group.normal", "'a group ⇒ 'a set ⇒ 'a group", '("normal⇘𝒮⇙")'), None)),))
    me = stand_ins.agent(f.conversation)
    assert f.render(p, M.RECALL, me).splitlines() == recalled
    for mode, depth in ((M.RECALL, 0), (M.RECALL, 1), (M.Relative_Focus(frozenset({p}), 0), 0)):
        assert printed(p, mode, depth) == [line[2:] for line in recalled[1:recalled.index("  Notice:")]]
    assert ConceptInstance.shows_every_field and ConceptFamily.shows_every_field
    inherited, none = forms
    assert printed(inherits) == ["The group of the integers", "name: int.group", 'concept: "int group"', inherited]
    assert printed(empty)[-1] == none
    assert printed(opaque)[-3:] == ["where:", '  one = 0 (opaque)', '  mult = "(+)" (transparent)']
    assert printed(family) == [FAMILY["english"]]


# --- emission (§5, §9) ------------------------------------------------------------------

def test_a_condition_resent_as_it_is_printed_keeps_the_goal():
    """§8 prints each condition after the name it has, a generated one
    included, so conditions copied from it into ordinary ones, the marked
    line as it stands, make the same goal and the outcome stands (§1)."""
    conditions = [{"structure": "K", "concept": "'a group", "use_syntax": False}, {"term": "0 < p"},
                  {"structure": "H", "concept": "'a group", "use_syntax": True}]
    _, x = forest(instance(conditions=conditions))
    (p,) = x.sub_nodes
    lines = printed(p)
    lines = lines[lines.index("conditions:") + 1:][:3]
    named = [line.strip().split(": ", 1) for line in lines]
    assert [name for name, _ in named] == ["group_K", "cond", "group_H"]
    _, y = forest(instance(conditions=[
        {"name": name, "term": text.replace('"', "")} for name, text in named]))
    assert y.sub_nodes[0].goal_structure() == p.goal_structure()


def test_the_emitted_text_is_section_5_s_and_section_9_s():
    [text] = fenced_blocks(CI, "5.")
    *_, family_text = fenced_blocks(CI, "9.")
    marked = instance("m", "'a group", parameters=[{"name": "K", "type": "'a group"}, {"name": "n"}],
                      conditions=[{"structure": "K", "concept": "'a group", "use_syntax": True}],
                      where=[{"component": "monoid.one", "term": "0", "transparent": False}, ("others", "K")])
    f, x = forest(NORMAL, instance("int.group", where="inherit from family"), marked, FAMILY)
    x.keywords = frozenset()                                 # recorded by a header run, which emission presupposes
    p, inherits, marked, family = x.sub_nodes
    assert emitted(p) == [*text[:-1], "  sorry"]
    for node in (p, inherits, marked):
        with_proof(node, M.READY_CLEAN, PROVED, PASSED)
    assert emitted(p) == text
    assert emitted(inherits)[1:] == ['concept_instance int: "int group"', "  by stored_proof"]
    assert emitted(marked)[1:] == [
        "concept_instance m: \"'a group\"", '  where monoid.one = "0"', "    others = K (transparent)",
        "  if group_K: \"group (K :: 'a group)\" (structure)", "  for K :: \"'a group\" and n", "  by stored_proof"]
    assert emitted(family) == family_text
    x.keywords = frozenset({"int"})
    assert emitted(inherits)[1] == 'concept_instance "int": "int group"' and emitted(family)[1] == 'concept_family "int"'


# --- the family's evaluation (§9) -----------------------------------------------------

def test_the_family_s_evaluation_is_one_transition(monkeypatch):
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        FAMILY, FAMILY | {"name": "no"}]})])
    (x,) = s.sub_nodes
    calls = stand_ins.callbacks(monkeypatch, {
        "TAT.ConceptFamily.evaluate": lambda args: ["Isabelle's words"] if args[2] == "no" else []})
    run(x.evaluate_to(None, False))
    family, no = x.sub_nodes
    assert calls == [("TAT.ConceptFamily.evaluate", (n.state.to_msgpack(), n.resulting_state().to_msgpack(), n.name))
                     for n in (family, no)]
    assert family._status == M.READY_CLEAN and [m.unicode for m in no._status.messages] == ["Isabelle's words"]


# --- the evaluation, in the plugin's run of the harness (§5, §6, §9) ---------------------

# On test_concept.py's chain: a family of the integers whose last member defines no constant; one whose first member
# leaves its parameter to the second and whose third inherits by an empty `where`; global instances with a parameter
# used in a condition, beside a condition without variables, with one used in `where` alone, the concept without its
# type arguments, and with a marked structure and a condition with a type variable alone; a nested one on a normal
# set; one on a subtype, in its block, from operations lifted there
FAMILY_Z = FAMILY | {"name": "z"}
Z_MONOID = instance("z", "int cmonoid", [("carrier", "UNIV"), ("mult", "(+)"), ("one", "0::int")],
                    "The monoid of the integers")
Z_GROUP = instance("z.cgroup", "int cgroup", [{"component": "inv", "term": "uminus", "transparent": False}],
                   "The group of the integers")
Z_COMM = instance("z", "int ccomm_group", "inherit from family", "The integers commute")
FAMILY_W = FAMILY | {"name": "w"}
W_MONOID, W_GROUP = (
    instance("w", concept, where, "Shifted by k", parameters=[{"name": "k", "type": "int"}])
    for concept, where in (("int cmonoid", [("carrier", "UNIV"), ("mult", "(+)"), ("one", "0::int")]),
                           ("int cgroup", [("inv", "λx. k - x")])))
W_COMM = instance("w", "int ccomm_group", [], "It commutes", parameters=[{"name": "k", "type": "int"}])
MOD = instance("int_mod", "int cmonoid", [("carrier", "{0..<p}"), ("mult", "λx y. (x + y) mod p"), ("one", "0::int")],
                "The integers modulo p", parameters=[{"name": "p", "type": "int"}],
                conditions=[{"term": "(0::int) < 1"}, {"name": "pos", "term": "0 < p"}])
TRIVIAL = instance("trivial", "cmonoid", [("carrier", "{a}"), ("mult", "λx y. a"), ("one", "a::nat")],
                   "The monoid of one element", parameters=[{"name": "a", "type": "nat"}], conditions=[{"term": "(0::nat) < 1"}, {"term": "(1::nat) < 2"}])
C_NORMAL = instance("normal", "'a cgroup", [("carrier", "N"), ("others", "𝒮")],
                    "The subgroup N of a group, given that N is closed", parameters=[{"name": "N", "type": "'a set"}],
                    conditions=[{"name": "closed", "term": "⋀g n. g ∈ N ⟹ n ∈ N ⟹ g ⊙ n ∈ N"},
                                {"name": "sub", "term": "N ⊆ carrier"}])
ON_GROUP = instance("copied", "'a cmonoid", [("others", "cgroup.cmonoid K")], "The monoid of a group",
                    parameters=[{"name": "K", "type": "'a cgroup"}],
                    conditions=[{"structure": "K", "concept": "'a cgroup", "use_syntax": True},
                                {"name": "unit", "term": "one ∈ carrier"},
                                {"name": "fin", "term": "finite (UNIV :: 'a set)"}])

# A concept that borrows `*`, and instances that write it beside a structure K that no condition marks: on the
# integers K can read it; on another type it cannot, the concept written with its type arguments or without; and
# with K marked in the term for `mul`, for that term alone
MAGMA = declared("magma", "A set with a multiplication", components=[
    constant("carrier", "'a set"),
    {**constant("mul", "'a ⇒ 'a ⇒ 'a"), "syntax": {"form": "infixl", "symbol": "*", "priority": 70}}])
BESIDE_INT, BESIDE, BESIDE_BARE, MARKED_IN_TERM = (
    instance(name, concept, [("carrier", "{x. x * a = a * x}"), ("mul", mul)], "Beside another magma",
             parameters=[{"name": "K"}, {"name": "a", "type": "int"}],
             conditions=[{"structure": "K", "concept": of, "use_syntax": False}, {"name": "idem", "term": "a * a = a"}])
    for name, concept, of, mul in (
        ("beside_int", "int magma", "int magma", "λx y. y * x"), ("beside", "int magma", "'b magma", "λx y. y * x"),
        ("beside_bare", "magma", "'b magma", "λx y. y * x"),
        ("marked", "int magma", "int magma", "λx y. if magma K ⟦structure⟧ then y * x else x")))


EVENS = typedef("evens", "{n :: int. even n}", "The even integers", type_parameters=(), children=[
    lift("ev_add", "evens ⇒ evens ⇒ evens", "(+)", "Addition"), lift("ev_zero", "evens", "0::int", "Zero"),
    lift("ev_neg", "evens ⇒ evens", "uminus", "Negation"),
    instance("ev", "evens cgroup", [("carrier", "UNIV"), ("mult", "ev_add"), ("one", "ev_zero"), ("inv", "ev_neg")],
             "The group of the even integers")])


def on(structure, concept, sentence):
    """The document's sentence on what is not read as `G`'s, for another
    structure and its concept."""
    return sentence.replace("`G`", f"`{structure}`").replace('"G"', f'"{structure}"').replace(
        "'a group", concept).replace("`group G`", f"`{concept.split()[-1]} {structure}`")


BESIDE_K = on("K", "int magma", UNMARKED[0].replace(
    "field `conditions[1]`", "fields `conditions[1]`, `where[0]` and `where[1]`"))       # what `beside_int` is told


def in_context(*children):
    return {"kind": "concept_context", "target": "cgroup", "children": list(children)}


async def evaluated(conversation, name, children):
    """The nodes of a new theory `name` of `TAT_Suite` holding `children`,
    each evaluated, those after a refused one too."""
    async with conversation.client() as client:
        for tool, arguments in (
                ("edit", {"action": "append", "target_id": "Sessions", "evaluate": False,
                          "constructs": [ts.session("TAT_Suite", ts.theory(name) | {"children": list(children)})]}),
                ("evaluate_to", {"node_id": f"theory_{name}", "ignore_error": True, "checks": "no"})):
            result = await client.call_tool(tool, arguments)
            assert not result.is_error, text_of(result)
    ((t,),) = (s.sub_nodes for s in conversation.forest.sub_nodes)
    return t.sub_nodes


@pytest.mark.isabelle(deadline=900)
async def test_instances_of_every_kind_are_defined_with_their_notices_and_the_file_is_read_back(
        std_conversation, std_harness, tmp_path):
    """§6 through `TAT.ConceptInstance.evaluate` and
    `TAT.ConceptFamily.evaluate`: each instance `Ready` with §6's notice,
    the constant with its type, and its short form in the concept's context
    alone; the member that defines none; the conditions without variables;
    `full_name` recorded; the file written as §5 has it and read back
    whole by Isabelle; a proof that cites a condition by its name, and one
    by `transfer` in a subtype's block, replayed."""
    nodes = await evaluated(std_conversation, "TAT_Std_CI", [
        CMONOID, CGROUP, CCOMM_GROUP, FAMILY_Z, Z_MONOID, Z_GROUP, Z_COMM, FAMILY_W, W_MONOID, W_GROUP, W_COMM, MOD, TRIVIAL,
        in_context(C_NORMAL), ON_GROUP, EVENS, MAGMA, BESIDE_INT, BESIDE, BESIDE_BARE, MARKED_IN_TERM])
    (family, monoid, group, comm, _, w_monoid, w_group, w_comm, modulo, trivial, context, copied, evens, _, beside_int,
     beside, beside_bare, marked) = nodes[3:]
    (normal,), (*_, ev) = context.sub_nodes, evens.sub_nodes
    assert family._status == M.READY_CLEAN, family._status

    def notices(node):
        assert isinstance(node._status, M.Ready), (node.name, node._status)
        return [m.unicode.splitlines() for m in node._status.messages]

    def defined(name, typ, short=""):
        return ["Defined constant:", f'  {name} :: "{typ}"{short}']
    assert notices(monoid) == [defined("z.cmonoid", "int cmonoid")]
    assert notices(group) == [defined("z.cgroup", "int cgroup")]
    for node, a in ((comm, "z"), (w_comm, "w")):
        assert notices(node) == [[SHARED[0].replace("`int.group`", f"`{a}.cgroup`").replace(
            "`comm_group`", "`ccomm_group`").replace("`group`", "`cgroup`")]]
    assert notices(w_monoid) == [defined("w.cmonoid", "int ⇒ int cmonoid")]
    assert notices(w_group) == [defined("w.cgroup", "int ⇒ int cgroup")]
    assert notices(ev) == [defined("ev", "evens cgroup")]
    assert notices(modulo) == [defined("int_mod", "int ⇒ int cmonoid"), [CLOSED[0].replace("`p`", "`cond`")]]
    assert notices(trivial) == [defined("trivial", "nat ⇒ nat cmonoid"),
                                [CLOSED[1].replace("`p`", "`cond`").replace("`q`", "`cond1`")]]
    assert notices(normal) == [defined("cgroup.normal", "'a cgroup ⇒ 'a set ⇒ 'a cgroup", ' ("normal⇘𝒮⇙")')]
    assert notices(copied) == [defined("copied", "'a cgroup ⇒ 'a cmonoid")]
    assert notices(beside_int) == [[BESIDE_K], defined("beside_int", "int magma ⇒ int ⇒ int magma")]
    assert notices(marked) == [[BESIDE_K.replace("`conditions[1]`, `where[0]` and `where[1]`", "`conditions[1]` and `where[0]`")],
                               defined("marked", "int magma ⇒ int ⇒ int magma")]
    for node in (beside, beside_bare):
        assert notices(node) == [defined(node.declared_name, "'b magma ⇒ int ⇒ int magma")]
    assert [n.full_name for n in (monoid, group, comm, modulo, trivial, normal, copied)] == [
        "z.cmonoid", "z.cgroup", "z.ccomm_group", "int_mod", "trivial", "cgroup.normal", "copied"]
    file = C.render(std_conversation.forest).files[C.Path("TAT_Suite/TAT_Std_CI.thy")]
    assert "\nconcept_family z\n" in file and '\nconcept_instance z: "int cgroup"\n  where inv = uminus\n' in file
    assert '\nconcept_instance z: "int ccomm_group"\n  sorry\n' in file
    assert ' for K :: "\'a cgroup"\n' in file and '"cgroup (K :: \'a cgroup)" (structure)' in file
    await read_back(std_harness, file, tmp_path)
    modulo.job().outcome = Succeeded({"text": "(simp add: pos)", "thread_cpu": 2000, "wall": 2000})
    ev.job().outcome = Succeeded({"text": "(transfer, simp)", "thread_cpu": 2000, "wall": 2000})
    await tm._invalidate(modulo)
    async with std_conversation.client() as client:
        result = await client.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_CI", "checks": "blocking"})
        assert not result.is_error, text_of(result)
    for node in (modulo, ev):
        assert node.check_outcome() is PASSED and node.mark(M.BRIEFING, 0) == "valid instance", node.check_outcome()


@pytest.mark.isabelle(deadline=900)
async def test_what_an_instance_is_refused_for_is_section_6_s(std_conversation):
    """§6's refusals by TAT, each an obstacle with the document's sentences
    and nothing else, several conditions' in one; the ones left to Isabelle
    with Isabelle's text, a part of it pinned; after either, the sentence on
    what is not read as a structure's that no condition marks; where there is
    none, after Isabelle's, the one that names no structure."""
    one = [("carrier", "UNIV"), ("mult", "(+)"), ("one", "0::int")]

    def bad(name, concept="int cmonoid", where=one, **fields):
        return instance(name, concept, where, **fields)
    not_family, in_a_context, not_member, bad_name = (s.replace("int.group", "int.cgroup") for s in PLACE)
    positive = {"name": "pos", "term": "(0::int) < p"}
    on_k = {"structure": "K", "concept": "'a cmonoid", "use_syntax": False}
    swapped = [("carrier", "cmonoid.carrier K"), ("mult", "λx y. y ⊙ x"), ("one", "cmonoid.one K")]
    symbols = SYMBOLS[0].replace("fields `conditions[1]` and `where[0]`", "field `where[1]`").replace("*", "⊙")
    both = on("K", "'a cmonoid", UNMARKED[0].replace("field `conditions[1]`", "fields `conditions[1]` and `where[1]`")
              .replace("*", "⊙"))
    names = on("K", "'a cgroup", UNMARKED[0].replace("`*` is", "`one` and `carrier` are"))
    unresolved = 'Notation "⊙" cannot be resolved'
    cases = [
        (bad("zmod", where="inherit from family"), [not_family]),
        (bad("int.cgroup", "int cgroup"), [not_member]),
        (in_context(bad("sub", "'a cgroup", "inherit from family")), [in_a_context]),
        (in_context(bad("int.cgroup", "'a cgroup", [("others", "𝒮")])), [bad_name]),
        (bad("a", conditions=[{"name": "g", "term": "'a cgroup"},
                              {"structure": "K", "concept": "nat list", "use_syntax": False},
                              {"structure": "L", "concept": "nat list", "use_syntax": True}, {"term": "nat"}]),
         [*(f"The field `conditions[{i}].concept` must be a concept with its type arguments, such as `'a group`:"
            " `nat list` is not one." for i in (1, 2)),
          A_TYPE[0].replace("'a group", "'a cgroup"), A_TYPE[0].replace("[0]", "[3]").replace("'a group", "nat")]),
        (bad("b", conditions=[positive]), [UNDECLARED[0]]),
        (bad("c", conditions=[positive, {"term": "p < q"}]), [UNDECLARED[1]]),
        (bad("d", parameters=[{"name": "p", "type": "int"}]), ["The field `parameters` declares `p`, but it is not used."]),
        (in_context(bad("i", "'a cgroup", [("others", "𝒮")], conditions=[{"term": "q = one"}])),
         [UNDECLARED[0].replace("`p`", "`q`")]),
        (in_context(bad("j", "'a cgroup", [("others", "𝒮")], parameters=[{"name": "p"}])),
         ["The field `parameters` declares `p`, but it is not used."]),
        (BESIDE_INT | {"parameters": [*BESIDE_INT["parameters"], {"name": "p", "type": "int"}]},
         ["The field `parameters` declares `p`, but it is not used.", BESIDE_K]),
        # `copied` of the test above without its mark: the names in its condition are not read as K's
        (ON_GROUP | {"conditions": [ON_GROUP["conditions"][0] | {"use_syntax": False}, *ON_GROUP["conditions"][1:]]},
         [UNDECLARED[1].replace("`p` and `q`", "`carrier` and `one`"), names]),
        # Isabelle's to refuse, a part of its text each
        (bad("e", where=one[:1]), 'These components of "e" are not specified:\n  mult :: '),
        (bad("k", where=[]), 'These components of "k" are not specified:\n  carrier :: '),
        (bad("f", where=[*one[:2], ("one", "0 +")]), "Failed to parse term"),
        (bad("l", where=[*one[:2], ("one", "z")]), 'The assignment of the component "one" uses undefined constant "z"'),
        (bad("g", conditions=[{"name": "c", "term": "0 <"}]), "Failed to parse prop"),
        (bad("h", "nat list"), 'Unknown concept "nat list"'),
        (FAMILY | {"name": "cgroup"}, 'You cannot name a family as "cgroup"'),
        # with what no structure reads: K in a condition without a mark, then in no condition
        (bad("m", "'a cmonoid", swapped, parameters=[{"name": "K"}, {"name": "a", "type": "'a"}],
             conditions=[on_k, {"term": "a ⊙ a = a"}]), (unresolved, both)),
        (bad("n", "'a cmonoid", swapped, parameters=[{"name": "K", "type": "'a cmonoid"}]),
         (unresolved, symbols)),
        (bad("o", "'a cmonoid", swapped[:1], parameters=[{"name": "K"}, {"name": "a", "type": "'a"}],
             conditions=[on_k | {"use_syntax": True}, {"term": "a ⊙ a = a"}]), 'These components of "o" are not specified'),
        (bad("q", where=[*one[:1], ("mult", "λx y. x ⊙ y")]), unresolved),
        (bad("r", "'a cmonoid", [*swapped[:2], ("one", "0 +")], parameters=[{"name": "K"}, {"name": "a", "type": "'a"}],
             conditions=[on_k, {"term": "a ⊙ a = a"}]), "Failed to parse term")]
    _, _, _, *nodes = await evaluated(std_conversation, "TAT_Std_CR", [CMONOID, CGROUP, MAGMA, *(raw for raw, _ in cases)])
    for node, (raw, sentences) in zip(nodes, cases):
        node = node.sub_nodes[0] if "children" in raw else node
        assert isinstance(node._status, M.CannotEvaluate), (node.name, node._status)
        messages = [m.unicode for m in node._status.messages]
        if isinstance(sentences, tuple):
            sentences, last = sentences
            assert messages.pop() == last, (node.name, messages)
        assert (sentences in "\n".join(messages)) if isinstance(sentences, str) else messages == sentences, (
            node.name, messages)
        assert isinstance(sentences, list) or not any("not read as" in m for m in messages), (node.name, messages)
        if isinstance(node, ConceptInstance):
            assert node.full_name is None


def test_the_field_check_refuses_a_type_holding_an_underscore():
    """§4 (COMMON.md §4): `concept` first, a parameter's type and a
    condition's `concept` holding `_`."""
    f, x = forest()
    e = field_check(f, x, [instance(concept="_ group", parameters=[{"name": "n", "type": "_"}])])
    assert str(e) == no_dummy_type_refusal("concept")
    e = field_check(f, x, [instance(parameters=[{"name": "n", "type": "_"}])])
    assert e.field == "parameters[0].type"
    e = field_check(f, x, [instance(conditions=[{"structure": "G", "concept": "_ group", "use_syntax": True}])])
    assert e.field == "conditions[0].concept"
    inv(f)
