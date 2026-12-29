"""`ConceptInstance` and `ConceptFamily` (node_classes/CONCEPT_INSTANCE.md):
with no Isabelle, the schemas and the descriptions (§2, §3, §9), the names
and `gen`'s refusals, the field check and the amend (§4), the store (§1),
the place, the message, the notices and the records (§6), the obligations,
the mark and the jobs' sentences (§7), what the nodes print (§8, §9) and
the emitted text (§5, §9); through the std harness, instances of every
kind admitted with their notices, the file read back, two proofs replayed,
the refusals of §6, and the two commands: their records, their proofs
constructed, checked and read back, a failure's sentences.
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
from isabelle_theory_agent.jobs import NOT_STARTED, PASSED, RUNNING, Failed, Succeeded
from isabelle_theory_agent.std import common, concept, concept_instance, statement
from isabelle_theory_agent.std.concept_instance import AXIOMS, ConceptFamily, ConceptInstance, Equality
from isabelle_theory_agent.store import Forest_Store
from ml_process import read_back
from std_forest import (
    HASH, KINDS, assert_a_missing_row_is_refused_at_start, assert_goal_hashes_stored, field_check, forest, insert, inv,
    refused, reloaded)
from test_concept import CCOMM_GROUP, CGROUP, CMONOID, CORDER, ORDERED_GROUP, constant, declared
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


CARRIERS = Equality("carrier", 0, 1, None, "{0..} = UNIV")      # §7's three: two entries, ...
MEMBER = Equality("carrier", "int.monoid", 0, None, "{0..} = UNIV")     # ... an entry and the earlier member, ...
ONE_ENTRY = Equality("carrier", 0, 0, ("ops.add.carrier", "ops.mul.carrier"), "{0..} = UNIV")   # ... one entry
PROOF = {"text": "by auto", "thread_cpu": 1, "wall": 2}


def evaluated_as(node, *equalities, axioms=True, full_name="int.group"):
    """The node with what an evaluation records (§6): its equalities, and a
    hash for each and for the axioms where they have a subgoal."""
    node.full_name, node.equalities = full_name, equalities
    node.goal_hashes = tuple(f"{i:016x}" for i in range(len(equalities) + axioms))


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
    does not; `full_name`, `equalities` and `failed_obligation` go with the
    outcome, and the failure block is written before the node is evaluated
    again, none for an equality no longer recorded."""
    raw = instance(conditions=[{"term": "0 < p"}], parameters=[{"name": "p"}], where=[("one", "p")])
    refute = Failed("gave up", "refute")
    instance_, equality = ("`int.group` may not satisfy the concept:",
                           "The assignment `one = p` may disagree with `int.monoid` on the component `carrier`."
                           " Cannot prove `{0..} = UNIV`:")
    for same, failed, header in (
            (raw | {"english": "Other words"}, AXIOMS, instance_), (raw | {"name": "int.group"}, MEMBER.key, equality),
            (raw | {"conditions": [{"name": "cond", "term": "0 < p"}]}, None, instance_),
            (raw | {"where": [{"component": "one", "term": "p", "transparent": True}]}, MEMBER.key, equality),
            (raw | {"english": "Other words"}, "one: p = 0", None)):            # an equality dropped before the amend
        f, x = forest(raw)
        (p,) = x.sub_nodes
        evaluated_as(p, MEMBER)
        with_proof(p, M.READY_CLEAN, refute)
        p.failed_obligation = failed
        (q,) = run(locked(f, edit.amend(p, [same])))
        assert q.goal_structure() == p.goal_structure() and q.job().outcome == refute, same
        assert q.full_name == "int.group" == f.store.get(q.identity, "full_name")
        assert (q.equalities, q.failed_obligation) == ((MEMBER,), failed) and q.goal_hashes is None
        assert q.job().failure_header(q.job().outcome) == header
        inv(f)
    for other in (raw | {"name": "nat"}, raw | {"concept": "int Group.group"}, raw | {"parameters": [{"name": "p", "type": "int"}]},
                  raw | {"conditions": [{"name": "pos", "term": "0 < p"}]}, raw | {"where": "inherit from family"},
                  raw | {"where": [{"component": "one", "term": "p", "transparent": False}]}):
        f, x = forest(raw)
        (p,) = x.sub_nodes
        evaluated_as(p, MEMBER)
        p.failed_obligation = MEMBER.key
        with_proof(p, M.READY_CLEAN, refute)
        (q,) = run(locked(f, edit.amend(p, [other])))
        assert q.job().outcome is NOT_STARTED, other
        assert (q.full_name, q.equalities, q.failed_obligation) == (None, None, None), other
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
        "english", "name", "concept", "parameters", "conditions", "where", "full_name", "equalities", "failed_obligation"))
    assert_a_missing_row_is_refused_at_start(tmp_path / "TAT.sqlite", after[2].identity, ("english", "name"))
    assert_goal_hashes_stored(tmp_path / "hashes.sqlite", full, [HASH])


def test_the_records_are_stored(tmp_path):
    """§1: the three recorded fields after a restart, the failure block with them."""
    path = tmp_path / "TAT.sqlite"
    f, x = forest(instance(where=[("others", "x"), ("ops", "G")]), store=Forest_Store(path, ts.stand_ins.log()))
    (p,) = x.sub_nodes
    evaluated_as(p, MEMBER, ONE_ENTRY)
    p.failed_obligation, p.job().outcome = MEMBER.key, Failed("no")
    with f.store.transaction():
        f._store_node(p)
    f.store.close()
    f2 = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
    f2.store.close()
    (q,) = f2.sub_nodes[0].sub_nodes[0].sub_nodes
    assert (q.full_name, q.equalities, q.failed_obligation) == ("int.group", (MEMBER, ONE_ENTRY), MEMBER.key)
    assert q.job().failure_header(Failed("no")).startswith("The assignment `others = x` may disagree with `int.monoid`")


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


def test_the_notices_and_the_records_are_section_6_s(monkeypatch):
    """The callback gets the four slots and the message; the answer's records
    make the messages; `full_name`, the equalities, in the `unicode`
    spelling, and the hashes are recorded, and stay None where a command
    refuses.  The obligations are the equalities and, where a hash is left
    for them, the axioms."""
    a = ascii_of_unicode
    own = ("group.sub", a("'a group ⇒ 'a set ⇒ 'a group"), a('("sub⇘𝒮⇙")'))
    wires = [["carrier", 0, 1, None, a("{x. n ≤ x} = UNIV")], ["one", "int.monoid", 1, None, "0 = 1 - 1"],
             ["carrier", 2, 2, ["add.carrier", "mul.carrier"], "A = B"]]
    answers = {"normal": [[], [[[a(m) for m in UNMARKED], []], [], ["group.sub", own, None], [HASH]]],
               "int": [[], [[[], ["p", "q"]], wires, ["int.group", None, ["comm_group", "group", "int.group"]],
                            ["1" * 16, "2" * 16, "3" * 16]]],
               "no": [["Isabelle's words"], None]}
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        NORMAL, instance(), instance("no")]})])
    (x,) = s.sub_nodes
    calls = stand_ins.callbacks(monkeypatch, {"TAT.ConceptInstance.evaluate": lambda args: answers[args[4][0][0]]})
    run(x.evaluate_to(None, False))
    p, q, no = x.sub_nodes
    assert [args for _, args in calls] == [
        (n.state.to_msgpack(), n.equalities_state.to_msgpack(), n.axioms_state.to_msgpack(), n.resulting_state().to_msgpack(),
         n.message()) for n in (p, q, no)]
    assert (p.equalities, p.goal_hashes, p.open_obligations()) == ((), (HASH,), [AXIOMS])
    assert q.equalities == (Equality("carrier", 0, 1, None, "{x. n ≤ x} = UNIV"), Equality("one", "int.monoid", 1, None, "0 = 1 - 1"),
                            Equality("carrier", 2, 2, ("add.carrier", "mul.carrier"), "A = B"))
    assert q.open_obligations() == ["carrier: {x. n ≤ x} = UNIV", "one: 0 = 1 - 1", "carrier: A = B"] and q.owes_proof()
    assert (no.equalities, no.goal_hashes, no.open_obligations()) == (None, None, None)
    assert [m.unicode for m in p._status.messages] == [*UNMARKED, "\n".join(OWN)] and p.full_name == "group.sub"
    assert [m.unicode for m in q._status.messages] == [SHARED[0], CLOSED[1]] and q.full_name == "int.group"
    assert isinstance(no._status, M.CannotEvaluate) and no.full_name is None
    assert concept_instance.closed_notice(["p"]) == CLOSED[0]


# --- the mark and the jobs (§7) ----------------------------------------------------

def test_the_mark_reads_one_of_eleven_ways_and_the_owing_line_stands_while_unverified():
    [owing], *_ = fenced_blocks(CI, "7.")
    f, x = forest(NORMAL)
    (p,) = x.sub_nodes
    [block] = [b for b in fenced_blocks(DOCS / "node_classes" / "LIFT_DEFINITION.md", "7.")
               if "(valid definition)" in "\n".join(b)]
    evaluated_as(p)
    assert_the_eleven_ways(p, [line.replace(" definition", " instance") for line in block], owing, "instance")
    evaluated_as(p, axioms=False)                                   # nothing owed
    with_proof(p, M.READY_CLEAN, NOT_STARTED)
    assert p.mark(M.BRIEFING, 0) == "valid instance" and p.owing_line() is None and p.is_finished()


def test_the_jobs_sentences_are_section_7_s():
    """The failure block's header names what assigned the two values of an
    equality, refuted or not, and the instance of the axioms or where no
    obligation is named; the notification the node.  Nothing is printed once
    an evaluation has gone through that owes no proof of what failed."""
    _, disagreements, (failed, refuted), (not_found, may_not) = fenced_blocks(CI, "7.")
    two = instance("m2", "int ordered_set", [("carrier", "{0..}"), ("ord", "int.order")])
    f, x = forest(instance("int.group"), two, instance("int", "int ring", [("add", "int_add.group")]),
                  instance("m3", "int rng", [("ops", "G1")]))
    p, *nodes = x.sub_nodes
    for node, equality, sentence in zip(nodes, (CARRIERS, MEMBER, ONE_ENTRY), disagreements, strict=True):
        evaluated_as(node, equality, axioms=False, full_name="m")
        node.failed_obligation = equality.key
        for failure in (Failed("no"), Failed("no", "refute"), Failed("no", "surrender")):
            assert node.job().failure_header(failure) == sentence
        evaluated_as(node, full_name="m")                           # the equality gone, the axioms left
        assert node.job().failure_header(Failed("no")) is None
    evaluated_as(p, CARRIERS)
    with_proof(p, M.READY_CLEAN, Failed("no"))
    job = p.job()
    for kind in (None, "surrender", "resource_exhausted"):
        failure = Failed("no", kind) if kind else Failed("no")
        for p.failed_obligation in (None, AXIOMS):
            assert job.failure_header(failure) == failed
        assert job.finished_notification(failure) == not_found.replace("theory_X.instance_int_group", f.id_of(p)) + "\n  no"
    assert job.failure_header(Failed("no", "refute")) == refuted
    assert job.finished_notification(Failed("no", "refute")) == (
        may_not.replace("theory_X.instance_int_group", f.id_of(p)) + "\n  no")
    assert job.finished_notification(PROVED) == f"`{f.id_of(p)}` is proven."
    evaluated_as(p, CARRIERS, axioms=False)                         # the axioms owed no more, an equality still
    assert job.failure_header(Failed("no")) is None
    p.failed_obligation = None                                      # a failure on none: while anything is owed
    assert job.failure_header(Failed("no")) == failed
    evaluated_as(p, axioms=False)
    assert job.failure_header(Failed("no")) is None


def test_the_construction_and_the_check_take_the_goals_from_the_two_slots(monkeypatch):
    """§7: `_run` and the check call the class's callbacks with the slots of
    the two goals, the first None without equalities, and the check with the
    stored proof of each obligation in order, None for one the product
    lacks; the failed goal's obligation is recorded, none for an error on
    no goal; the product holds each proof under its obligation's key, two
    equations of one text on two components apart."""
    f, x = forest(instance())
    (p,) = x.sub_nodes
    zero = Equality("p", 0, 1, None, "0 = 0 + 0")
    evaluated_as(p, zero, Equality("q", 2, 3, None, "0 = 0 + 0"))
    keys = ["p: 0 = 0 + 0", "q: 0 = 0 + 0", AXIOMS]
    slots = (p.equalities_state.to_msgpack(), p.axioms_state.to_msgpack())
    job, calls, report = p.job(), [], {}

    async def forked(name, args):
        calls.append((name, args))
        return report["value"]
    job.forked = forked
    for i, key in enumerate(keys):
        report["value"] = ([], ["failed", [i, "refute", "no"]])
        assert run(job._run()) == Failed("no", "refute") and p.failed_obligation == key
    assert calls == [("TAT.ConceptInstance.construct", (slots, (True, True)))] * 3
    report["value"] = (["Interrupt"], None)
    assert run(job._run()) == Failed("Interrupt") and p.failed_obligation is None
    report["value"] = ([], ["proofs", [["by simp", 1, 2], ["by auto", 1, 2], ["-", 0, 0]]])
    outcome = run(job._run())
    assert outcome == Succeeded({k: {"text": t, "thread_cpu": c, "wall": w}
                                 for k, (t, c, w) in zip(keys, report["value"][1][1])})
    assert p.check_outcome() is PASSED
    checks = stand_ins.callbacks(monkeypatch, {"TAT.ConceptInstance.check": lambda args: None})
    job.outcome = Succeeded({keys[1]: PROOF, AXIOMS: PROOF})
    check = common.Proof_Check(p, None)
    run(check._start())
    evaluated_as(p)
    run(common.Proof_Check(p, None)._start())
    wire = common.proof_wire(PROOF)
    assert [args[0] for _, args in checks] == [(slots, [None, wire, wire]), ((None, slots[1]), [wire])]


def test_an_evaluation_with_other_obligations_clears_the_check(tmp_path, monkeypatch):
    """COMMON.md §3, §7: a node proved and checked, the store reopened.  The
    same obligations keep the check; an equality gone, another in its place,
    or the axioms' goal another, and the check runs on what is owed now,
    each obligation with the proof under its own key; where nothing is owed
    any more, no check runs."""
    first, second = ["carrier", 0, 1, None, "A = B"], ["one", 2, 3, None, "0 = 0 + 0"]
    h = ["1" * 16, "2" * 16, "3" * 16]
    wire = common.proof_wire(PROOF)

    def answer(equalities, hashes):
        return [[], [[[], []], equalities, ["int.group", ["int.group", "int group", None], None], hashes]]
    for k, (new, sent) in enumerate((
            (answer([first, second], h), None), (answer([second], h[1:]), [wire, wire]),
            (answer([["carrier", 0, 1, None, "A = C"], second], ["4" * 16, *h[1:]]), [None, wire, wire]),
            (answer([first, second], [*h[:2], "5" * 16]), [wire, wire, wire]), (answer([], []), []))):
        path = tmp_path / f"{k}.sqlite"
        f = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
        (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [instance()]})])
        (p,) = s.sub_nodes[0].sub_nodes
        now = {"answer": answer([first, second], h)}
        calls = stand_ins.callbacks(monkeypatch, {"TAT.ConceptInstance.evaluate": lambda args: now["answer"],
                                                  "TAT.ConceptInstance.check": lambda args: None})
        run(s.sub_nodes[0].evaluate_to(None, False))
        p.job().outcome, p._check_outcome = Succeeded({o: PROOF for o in p.open_obligations()}), PASSED
        with f.store.transaction():
            f._store_node(p)
        f.store.close()
        f2 = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
        x2 = f2.sub_nodes[0].sub_nodes[0]
        (q,) = x2.sub_nodes
        calls.clear()
        now["answer"] = new
        run(x2.evaluate_to(stand_ins.agent(f2.conversation), False, "quick"))
        checks = [args[0][1] for name, args in calls if name == "TAT.ConceptInstance.check"]
        assert checks == ([sent] if sent else []), k
        q.drop_evaluation_job("ending")
        assert q.check_outcome() is (PASSED if sent is None else None), k
        if sent == []:
            assert q.mark(M.BRIEFING, 0) == "valid instance" and q.is_finished()
        f2.store.close()


# --- what the nodes print (§8, §9) ---------------------------------------------------

def test_the_node_prints_as_section_8_has_it():
    recalled, forms = fenced_blocks(CI, "8.")
    f, x = forest(NORMAL, instance("int.group", where="inherit from family"), instance("zg"),
                  instance("m", where=[{"component": "one", "term": "0", "transparent": False}, ("mult", "(+)")]), FAMILY)
    p, inherits, empty, opaque, family = x.sub_nodes
    evaluated_as(p, full_name="group.normal")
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
    text, *of_equalities = fenced_blocks(CI, "5.")
    *_, family_text = fenced_blocks(CI, "9.")
    marked = instance("m", "'a group", parameters=[{"name": "K", "type": "'a group"}, {"name": "n"}],
                      conditions=[{"structure": "K", "concept": "'a group", "use_syntax": True}],
                      where=[{"component": "monoid.one", "term": "0", "transparent": False}, ("others", "K")])
    f, x = forest(NORMAL, instance("int.group", where="inherit from family"), marked, FAMILY)
    x.keywords = frozenset()                                 # recorded by a header run, which emission presupposes
    p, inherits, marked, family = x.sub_nodes
    for node in (p, inherits, marked):
        evaluated_as(node)
    assert emitted(p) == [*text[:-1], "  sorry"]
    for node in (p, inherits, marked):
        with_proof(node, M.READY_CLEAN, Succeeded({AXIOMS: PROOF}), PASSED)
    assert emitted(p) == text
    assert emitted(inherits)[1:] == ['concept_instance int: "int group"', "  by stored_proof"]
    assert emitted(marked)[1:] == [
        "concept_instance m: \"'a group\"", '  where monoid.one = "0"', "    others = K (transparent)",
        "  if group_K: \"group (K :: 'a group)\" (structure)", "  for K :: \"'a group\" and n", "  by stored_proof"]
    assert emitted(family) == family_text
    # nothing demanded by the concept; then the two commands (§5's second and third)
    evaluated_as(inherits, axioms=False)
    assert emitted(inherits)[1:] == ['concept_instance int: "int group"', "  ."]
    (several, one) = insert(f, x, 0, [ABOVE, NATS])
    keys = (Equality("carrier", 0, 3, None, "{x. n ≤ x} = {n..}"), Equality("one", 2, 4, None, "n = n + 0"))
    for node, equalities, axioms, block in ((several, keys, True, of_equalities[0]), (one, (CARRIERS,), False, of_equalities[1])):
        evaluated_as(node, *equalities, axioms=axioms)
        assert emitted(node) == [line.replace("by stored_proof", "sorry") for line in block]
        with_proof(node, M.READY_CLEAN, Succeeded({o: PROOF for o in node.open_obligations()}), PASSED)
        node.goal_hashes = node.goal_hashes[:len(equalities) + axioms]
        assert emitted(node) == block
    x.keywords = frozenset({"int"})
    assert emitted(inherits)[1] == 'concept_instance "int": "int group"' and emitted(family)[1] == 'concept_family "int"'


# The instances of §5's second and third example
ABOVE = instance("above", "int monoid", [("carrier", "{x. n ≤ x}"), ("mult", "(+)"), ("one", "n"), ("carrier", "{n..}"),
                                         ("one", "n + 0")], "The integers from n on, under addition",
                 parameters=[{"name": "n", "type": "int"}], conditions=[{"name": "nonneg", "term": "0 ≤ n"}])
NATS = instance("nats", "int ordered_set", [("carrier", "{0..}"), ("ord", "int.order")],
                "The naturals among the integers, ordered")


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


def proofs(node, *texts):
    return Succeeded({o: {"text": t, "thread_cpu": 2000, "wall": 2000}
                      for o, t in zip(node.open_obligations(), texts, strict=True)})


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
    modulo.job().outcome = proofs(modulo, "(simp add: pos)")
    ev.job().outcome = proofs(ev, "(transfer, simp)")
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


# --- the two commands (§6, §7), in the plugin's run of the harness ------------------------

# Concepts whose components can be assigned twice: `rng` makes the two carriers of its `ops` the same; `two_zeros` has
# two components of different types; ABOVE on `cmonoid`; a family whose second and third member assign another value
# than the first, the third with no constant of its own
ORDERED_SET = declared("ordered_set", "A set with a reflexive relation", components=[
    constant("carrier", "'a set"), {"name": "ord", "concept": "'a corder", "where": [{"component": "carrier", "term": "carrier"}]}])
TWO = declared("two", "Two monoids", components=[{"name": "add", "concept": "'a cmonoid"}, {"name": "mul", "concept": "'a cmonoid"}])
RNG = declared("rng", "Two monoids on one carrier", components=[
    constant("carrier", "'a set"),
    {"name": "ops", "concept": "'a two", "where": [{"component": "add.carrier", "term": "carrier"},
                                                   {"component": "mul.carrier", "term": "carrier"}]}])
BIG = declared("big", "One inside another", components=[{"name": "inner", "concept": "'a rng"}])
TWO_ZEROS = declared("two_zeros", "Two zeros", components=[constant("p", "'a"), constant("q", "nat")])
C_ABOVE = ABOVE | {"concept": "int cmonoid"}
FAMILY_V = FAMILY | {"name": "v"}
V_ORDER = instance("v", "int corder", [("carrier", "UNIV"), ("le", "(≤)")], "The integers in their order")
V_MONOID = instance("v", "int cmonoid", [("carrier", "UNIV"), ("mult", "(+)"), ("one", "0::int")], "The monoid of the integers")
V_GROUP = instance("v", "int cgroup", [("inv", "uminus"), ("one", "1 - 1")], "The group, its one written otherwise")
V_COMM = instance("v", "int ccomm_group", [("cmonoid", "v.cmonoid"), ("one", "2 - 2")], "It commutes, its one written otherwise")
C_NATS = NATS | {"where": [{"component": "carrier", "term": "{0..}"}, {"component": "ord", "term": "v.corder"}]}
OF_ONE, INSIDE = (
    instance(name, concept, [(path, "G")], "One structure for both", parameters=[{"name": "G", "type": "'a two"}],
             conditions=[{"structure": "G", "concept": "'a two", "use_syntax": False}])
    for name, concept, path in (("of_one", "'a rng", "ops"), ("inside", "'a big", "inner.ops")))
ZEROS = instance("zeros", "int two_zeros", [("p", "0"), ("p", "0 + 0"), ("q", "0"), ("q", "0 + 0")], "Zeros of two types")
AFTER_OTHERS = instance("after_others", "int cmonoid", [("others", "v.cmonoid"), ("one", "0"), ("one", "1 - 1")],
                        "The rest from the integers")
NESTED = instance("again", "'a cgroup", [("carrier", "carrier"), ("carrier", "carrier ∪ {}"), ("others", "𝒮")],
                  "The group itself, its carrier written twice")
THE_CONCEPTS = [CMONOID, CGROUP, CCOMM_GROUP, CORDER, ORDERED_SET, TWO, RNG, BIG, TWO_ZEROS]


@pytest.mark.isabelle(deadline=900)
async def test_values_not_shown_equal_are_equalities_to_be_proved_before_the_axioms(std_conversation, std_harness, tmp_path):
    """§6, §7 through `TAT.ConceptInstance.evaluate`: the equalities of two
    entries, of an entry and the earlier member, with a constant of its own
    and without, and of one entry, the concept's rule in its own header or
    in a component's concept, each with what assigned its sides, counting
    `others` and an entry that restates the earlier member; two of one text
    on components of different types; in a concept's context; the hashes of
    the goals owed, the axioms' among them where they have a subgoal; the
    slots written where there is a goal.  The file read back whole by
    Isabelle.  Proofs for each obligation, checked, and one missing."""
    nodes = await evaluated(std_conversation, "TAT_Std_CE", [
        *THE_CONCEPTS, FAMILY_V, V_ORDER, V_MONOID, V_GROUP, V_COMM, C_ABOVE, C_NATS, OF_ONE, INSIDE, ZEROS, AFTER_OTHERS,
        in_context(NESTED)])
    _, order, monoid, group, comm, above, nats, of_one, inside, zeros, after_others, context = nodes[len(THE_CONCEPTS):]
    (nested,) = context.sub_nodes
    carriers = [f"{'inner.' if node is inside else ''}ops.{part}.carrier" for node in (of_one, inside) for part in ("add", "mul")]
    of_G = "carrier⇘two.add G⇙ = carrier⇘two.mul G⇙"
    for node, axioms, equalities in (
            (order, True, []), (monoid, False, []),
            (group, True, [Equality("one", "v.cmonoid", 1, None, "0 = 1 - 1")]),
            (comm, True, [Equality("one", "v.cgroup", 1, None, "0 = 2 - 2")]),
            (above, True, [Equality("carrier", 0, 3, None, "{x. n ≤ x} = {n..}"), Equality("one", 2, 4, None, "n = n + 0")]),
            (nats, False, [Equality("carrier", 0, 1, None, "{0..} = UNIV")]),
            (of_one, False, [Equality("carrier", 0, 0, tuple(carriers[:2]), of_G)]),
            (inside, False, [Equality("inner.carrier", 0, 0, tuple(carriers[2:]), of_G)]),
            (zeros, False, [Equality("p", 0, 1, None, "0 = 0 + 0"), Equality("q", 2, 3, None, "0 = 0 + 0")]),
            (after_others, False, [Equality("one", 1, 2, None, "0 = 1 - 1")]),
            (nested, False, [Equality("carrier", 0, 1, None, "carrier = carrier ∪ {}")])):
        assert isinstance(node._status, M.Ready), (node.name, node._status)
        assert list(node.equalities) == equalities, (node.name, node.equalities)
        assert node.open_obligations() == [e.key for e in equalities] + [AXIOMS] * axioms, (node.name, node.goal_hashes)
        assert await node.axioms_state.is_initialized() and await node.resulting_state().is_initialized()
        assert await node.equalities_state.is_initialized() is bool(equalities), node.name
    assert [m.unicode for m in comm._status.messages] == [SHARED[0].replace("`int.group`", "`v.cgroup`").replace(
        "`comm_group`", "`ccomm_group`").replace("`group`", "`cgroup`")]
    file = C.render(std_conversation.forest).files[C.Path("TAT_Suite/TAT_Std_CE.thy")]
    assert "\n  subgoal sorry\n  subgoal sorry\n  done\nsatisfies_concept_axioms\n  sorry\n" in file, file
    assert "\n  sorry\nsatisfies_concept_axioms\n  .\n" in file, file
    await read_back(std_harness, file, tmp_path)
    above.job().outcome = proofs(above, "auto", "simp", "(insert nonneg, auto)")
    zeros.job().outcome = proofs(zeros, "simp", "simp")
    group.job().outcome = Succeeded({"one: 0 = 1 - 1": {"text": "simp", "thread_cpu": 2000, "wall": 2000}})
    nats.job().outcome = proofs(nats, "auto")                       # false: no proof replays
    await tm._invalidate(group)
    async with std_conversation.client() as client:
        result = await client.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_CE", "checks": "blocking"})
        assert not result.is_error, text_of(result)
    for node in (above, zeros):
        assert node.check_outcome() is PASSED and node.mark(M.BRIEFING, 0) == "valid instance", node.name
    for node in (group, nats):
        assert node.check_outcome() == Failed(""), node.name


@pytest.mark.isabelle(deadline=900)
async def test_each_obligation_is_constructed_by_a_call_of_its_own_and_a_failed_equality_is_told(std_conversation):
    """§7 through `TAT.ConceptInstance.construct`: every obligation of one
    instance proved, by Sledgehammer's automation, the product holding each
    under its key; and, in a theory that declares AoA's test driver, which
    runs without Sledgehammer, a false equality on which its case, proving
    nothing, gives up: the run `FAILED`, `failed_obligation` the equality's,
    the notification the shared one, the header under the node the sentence
    on its two assignments."""
    from IsaMini.AoA import test as aoa_test
    from harness import until

    async def script(root, file):
        return None

    class Scripted(aoa_test.ModelTestCase):           # no golden: nothing compared, nothing written
        def correct_yaml_path(self):
            return None

        def write_expected_yaml(self, yaml):
            pass

    aoa_test.TESTS["tat_define_termination"] = Scripted("tat_define_termination", "", 0, script, isolated_db=True)
    forest = std_conversation.forest
    try:
        with aoa_test._isolated_semantic_db_process():
            async with std_conversation.client() as session:
                result = await session.call_tool("edit", {
                    "action": "append", "target_id": "Sessions", "evaluate": True,
                    "constructs": [ts.session(
                        "TAT_Suite", ts.theory("TAT_Std_CF") | {"children": [CMONOID, C_ABOVE]},
                        ts.theory("TAT_Std_CG", "Main", "Theory_Agent_over_Trees.TAT_Define_Helper") | {"children": [
                            CORDER, ORDERED_SET, FAMILY_V, V_ORDER, C_NATS]})]})
                assert not result.is_error and "Error:" not in text_of(result), text_of(result)
                (s,) = forest.sub_nodes
                above, nats = (x.sub_nodes[-1] for x in s.sub_nodes)
                result = await session.call_tool("construct", {"node_ids": ["instance_above_cmonoid", "instance_nats_ordered_set"]})
                assert not result.is_error, text_of(result)
                for node in (above, nats):
                    await until(lambda: node.job().outcome is not RUNNING, f"the outcome of {node.name}", 600.0)
                assert isinstance(above.job().outcome, Succeeded), above.job().outcome
                assert set(above.job().outcome.product) == set(above.open_obligations()) and len(above.open_obligations()) == 3
                assert above.check_outcome() is PASSED and above.mark(M.BRIEFING, 0) == "valid instance"
                assert isinstance(nats.job().outcome, Failed) and nats.job().outcome.kind == "resource_exhausted"
                assert nats.failed_obligation == "carrier: {0..} = UNIV"
                told = text_of(await session.call_tool("check_construct", {}))
                assert "No proof of `instance_nats_ordered_set` was found:" in told, told
                sentence = fenced_blocks(CI, "7.")[1][0].replace("int.order", "v.corder")
                recalled = text_of(await session.call_tool("recall", {"node_id": "instance_nats_ordered_set"}))
                assert f"\n  {sentence}\n" in recalled, recalled
    finally:
        aoa_test.TESTS.pop("tat_define_termination", None)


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
