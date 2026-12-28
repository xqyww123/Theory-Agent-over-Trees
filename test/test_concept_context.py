"""`ConceptContext` (node_classes/CONCEPT_CONTEXT.md): with no Isabelle, the
schema and the descriptions (§2, §3), the name `gen` derives and its
refusal (§4), the store (§1), the place (§6), the beginning's call, the
recorded kind and the notice, whose syntax lines the tool `concept_syntax`
marks shown (§6), what it prints (§8), the emitted text
(§5) and the id properties (§9); through the std harness, a concept's
context and an instance's reopened with their notices, an unknown target,
and the file read back (§5, §6); on a raw ML process, the beginning's ML
half on every kind of target, in the declaring theory and in one
importing it (§6).
Run: python -m pytest test/test_concept_context.py
"""

import io
import json

import jsoncomment
import pytest

import stand_ins
import test_session_theory as ts
from baselines import DOCS, fenced_blocks, table_rows
from harness import text_of
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode
from isabelle_theory_agent import compile as C, edit, mcp, model as M, plugin
from isabelle_theory_agent.exceptions import InvalidField
from isabelle_theory_agent.jobs import PASSED
from isabelle_theory_agent.std import common, concept_context, concept_syntax
from isabelle_theory_agent.std.concept import Concept, Concept_Block
from isabelle_theory_agent.std.concept_context import ConceptContext
from std_forest import CLEAN, KINDS, assert_a_missing_row_is_refused_at_start, forest, insert, inv, refused, reloaded
from ml_process import AFTER, ROOT, ml_process, ml_string, read_back
from test_concept import CGROUP, CMONOID, IN_CARRIER, ORDERED_GROUP, axiom, declared
from test_concept_instance import C_NORMAL, instance
from test_descriptions import descriptions
from test_model import locked, run
from test_session_theory import Forest_Under_Test, session, theory, tree_output
from test_theorem import PROVED, lemma, with_proof
from test_typedef import definition as typedef

table = ts.table                    # the fake state slot table and the fake wire, per test
CC = DOCS / "node_classes" / "CONCEPT_CONTEXT.md"

GROUP_SUB = json.loads("\n".join(fenced_blocks(CC, "2.")[0]))     # §2's construct
(CLOSED,) = GROUP_SUB["children"]
[UNNAMED] = fenced_blocks(CC, "4.")[0]                            # §4's sentence, for `+`
[UNKNOWN] = [b for b in fenced_blocks(CC, "6.") if b[0].startswith("The target")][0]     # §6's, for `foo`
NOTICES = [b for b in fenced_blocks(CC, "6.") if b[0].startswith(("instance ", "concept "))]
ROWS = ("name", "target")                                         # §1's stored rows


def block(target="group.sub", **fields):
    """A construct of `concept_context`, no child by default."""
    return {"kind": "concept_context", "target": target, **fields}


def full_ids(line: str) -> str:
    """A sentence of the document with its forest, `session_S.theory_T`, the test's."""
    return line.replace("session_S.theory_T", "session_Arith.theory_X")


# --- the schema and the descriptions (§2, §3) ------------------------------

def test_the_schema_and_the_descriptions_are_the_documents():
    [_, schema] = fenced_blocks(CC, "2.")
    assert jsoncomment.JsonComment().loads("\n".join(schema)) == ConceptContext.construct_schema
    assert sorted(descriptions(ConceptContext.construct_schema)) == sorted(
        "\n".join(b) for b in fenced_blocks(CC, "3."))
    assert ConceptContext.children_header == Concept.children_header == "concept context"
    assert issubclass(ConceptContext, Concept_Block) and issubclass(Concept, Concept_Block)


# --- the name (§4) ---------------------------------------------------------

def test_the_name_is_derived_from_the_target_as_section_4_s_table_says():
    rows = [[cell.strip("`") for cell in row] for row in table_rows(CC, "4.")][1:]     # less the header
    assert len(rows) == 5
    f, x = forest(*(block(target) for target, _ in rows))
    for (target, name), node in zip(rows, x.sub_nodes):
        assert node.name == name
        assert f.id_of(node) == f"concept_context_{name}"
    assert common.id_name(IsaTerm.from_agent("α.sub")) == "alpha_sub"
    inv(f)


def test_a_repeated_target_is_numbered_against_the_siblings_and_the_batch():
    f, x = forest(block("group"), block("group"), block("group.sub"))
    assert [n.name for n in x.sub_nodes] == ["group", "group_2", "group_sub"]
    (third,) = insert(f, x, 3, [block("group")])
    assert third.name == "group_3"
    run(locked(f, edit.delete(x.sub_nodes[1])))
    (again,) = insert(f, x, 0, [block("group")])
    assert again.name == "group_2"                                  # the smallest free
    # an amend keeping the target keeps the name; another target derives it again; a second construct in the
    # batch is numbered against the first
    (kept,) = run(locked(f, edit.amend(third, [block("group ")])))
    assert kept.name == "group_3"
    (other,) = run(locked(f, edit.amend(kept, [block("zg")])))
    assert other.name == "zg"
    first, second = run(locked(f, edit.amend(other, [block("group.sub"), block("group.sub")])))
    assert (first.name, second.name) == ("group_sub_2", "group_sub_3")
    inv(f)
    # a sibling of another kind with the same name takes nothing
    g, y = forest({"kind": "section", "name": "group", "title": "Groups"}, block("group"))
    assert y.sub_nodes[1].name == "group"
    inv(g)


def test_a_target_from_which_no_name_results_is_refused_with_the_unknown_target_sentence():
    f, x = forest()
    for target in ("+", " ", ""):
        e = refused(f, x, [block(target)], InvalidField)
        assert e._cause() == UNNAMED.replace("`+`", f"`{target.strip()}`")
    assert UNKNOWN == concept_context.unknown_target(IsaTerm.from_agent("foo"))


# --- the store (§1) --------------------------------------------------------

def test_the_fields_are_stored_and_a_missing_row_is_refused_at_start(tmp_path):
    [before], [after] = reloaded(tmp_path / "TAT.sqlite", block("α.sub"))
    assert (after.name, after.target) == (before.name, before.target) == ("alpha_sub", IsaTerm.from_agent("α.sub"))
    assert after.target_is_instance is None
    assert_a_missing_row_is_refused_at_start(tmp_path / "TAT.sqlite", after.identity, ROWS)


# --- the place (§6) --------------------------------------------------------

def test_the_place_is_section_6_s():
    f, x = forest({"kind": "section", "name": "s", "title": "S", "children": [block(children=[typedef()])]},
                  ORDERED_GROUP)
    s, c = x.sub_nodes
    (p,) = s.sub_nodes
    (t,) = p.sub_nodes
    assert p._refusal() is None
    assert p.cannot_stand_under(x, 2) is None and p.cannot_stand_under(s, 1) is None
    under_typedef, under_concept, under_instance = (full_ids(line) for line in fenced_blocks(CC, "6.")[0])
    assert t._refusal() == under_typedef.replace("concept_context_group_sub", "section_s.concept_context_group_sub")
    (q,) = insert(f, c, 0, [block("group")])
    assert q._refusal() == under_concept.replace("concept_group", "concept_ordered_group")
    (inner,) = insert(f, p, 0, [ORDERED_GROUP | {"name": "inner"}])
    assert inner._refusal().endswith(common.MOVE_IT_OUT)
    (lemma, nested) = insert(f, p, 0, [CLOSED | {"name": "c2"}, block("group")])
    assert lemma._refusal() is None and nested._refusal().endswith(common.MOVE_IT_OUT)
    # a `ConceptInstance`, under a `Section` inside the block: refused once the target is recorded an instance
    (inside,) = insert(f, p, 0, [{"kind": "section", "name": "i", "title": "I", "children": [instance()]}])
    (ci,) = inside.sub_nodes
    for recorded, refusal in ((None, None), (False, None),
                              (True, under_instance.replace("concept_context_group_sub", "section_s.concept_context_group_sub"))):
        p.target_is_instance = recorded
        assert ci._refusal() == refusal


# --- the beginning and the notice (§6) --------------------------------------

def wire_notice(notice: list[str]) -> tuple[str, list[str], list[str]]:
    """§6's notice as `TAT.ConceptContext.open` answers it, in Isabelle's
    spelling: the header, the structures, the syntax lines."""
    parts = "\n".join(notice).split("\n\n")
    head, *structures = parts[1].split("\n")
    assert head.startswith("activating the following structure")
    syntax = parts[2].split("\n") if len(parts) > 2 else []
    return (ascii_of_unicode(parts[0]), [ascii_of_unicode(s.strip()) for s in structures],
            [ascii_of_unicode(line) for line in syntax])


def test_the_notice_is_section_6_s():
    """§6: three messages whose `header` is None, the header keyed by its
    text under the class's name and the syntax under the tool
    `concept_syntax`'s, the structures unkeyed; no syntax message for an
    empty list."""
    for notice in NOTICES[:2]:
        messages = concept_context.notice(*wire_notice(notice))
        assert "\n\n".join(m.text.unicode for m in messages).split("\n") == notice
        assert all(m.header is None for m in messages)
        header, structures, syntax = messages
        assert header.key == M.Forest.item_key("ConceptContext", header.text.unicode)
        assert syntax.key == M.Forest.item_key(concept_syntax.NAME, syntax.text.unicode) and structures.key is None
    header, structures, syntax = wire_notice(NOTICES[0])
    assert concept_context.notice(header, structures, []) == concept_context.notice(header, structures, syntax)[:2]


def fake_wire(monkeypatch, answer):
    """The callbacks of a theory of contexts: `answer` answers
    `TAT.ConceptContext.open` from the target sent; a child's and the
    ending's answer clean."""
    return stand_ins.callbacks(monkeypatch, {
        **CLEAN, "TAT.ConceptContext.open": lambda args: answer(args[2]), "TAT.Concept.close": lambda args: []})


def test_the_beginning_sends_the_target_in_ascii_and_records_the_kind(monkeypatch):
    """§6: `TAT.ConceptContext.open` with the beginning's two slots and the
    target in `ascii`; an answer with messages an obstacle, the kind
    unrecorded; else the kind recorded and the notice the status's
    messages; a `ConceptInstance` in an instance's context refused with
    §6's sentence, its callback never sent."""
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        GROUP_SUB, block("group"), block("foo", children=[CLOSED]), block("α.sub", children=[instance()])]})])
    (x,) = s.sub_nodes
    p, g, foo, greek = x.sub_nodes
    notices = {"group.sub": [True, wire_notice(NOTICES[0])], "group": [False, wire_notice(NOTICES[1])],
               "\\<alpha>.sub": [True, wire_notice(NOTICES[0])]}
    calls = fake_wire(monkeypatch, lambda target: [[], notices[target]] if target in notices else
                      [[ascii_of_unicode(concept_context.unknown_target(IsaTerm.from_agent(target)))], None])
    run(x.evaluate_to(None, False))
    mine = [args for name, args in calls if name == "TAT.ConceptContext.open"]
    assert mine == [(p.state.to_msgpack(), p.sub_nodes[0].state.to_msgpack(), "group.sub"),
                    (g.state.to_msgpack(), g._state_before_ending.to_msgpack(), "group"),
                    (foo.state.to_msgpack(), foo.sub_nodes[0].state.to_msgpack(), "foo"),
                    (greek.state.to_msgpack(), greek.sub_nodes[0].state.to_msgpack(), "\\<alpha>.sub")]
    assert (p.target_is_instance, g.target_is_instance, foo.target_is_instance) == (True, False, None)
    assert p.evaluation_status_beginning.messages == concept_context.notice(*wire_notice(NOTICES[0]))
    (ci,) = greek.sub_nodes
    under_instance = fenced_blocks(CC, "6.")[0][2]
    assert isinstance(ci._status, M.CannotEvaluate) and [m.unicode for m in ci._status.messages] == [
        under_instance.replace("session_S.theory_T.concept_context_group_sub", f.full_id(greek))
                      .replace("`group.sub`", "`α.sub`")]
    assert "TAT.ConceptInstance.evaluate" not in {name for name, _ in calls}
    assert isinstance(foo.evaluation_status_beginning, M.CannotEvaluate)
    assert [m.unicode for m in foo.evaluation_status_beginning.messages] == [UNKNOWN]
    assert all(c._status is M.NOT_EVALUATED for c in foo.sub_nodes) and foo.evaluation_status_ending == M.READY_CLEAN
    assert (p.mark(M.BRIEFING, 0), g.mark(M.BRIEFING, 0), foo.mark(M.BRIEFING, 0)) == (
        "incomplete", "complete", "failed")


def test_the_tool_s_listing_leaves_the_notice_s_syntax_lines_out(monkeypatch):
    """§6: the tool `concept_syntax`, asked without `only` in the context,
    answers the notice's syntax lines and marks them shown under the same
    key; the quickview of the context then leaves them out for that agent
    and shows them to another."""
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [GROUP_SUB]})])
    (x,) = s.sub_nodes
    (p,) = x.sub_nodes
    header, structures, syntax = wire_notice(NOTICES[0])
    fake_wire(monkeypatch, lambda _: [[], [True, [header, structures, syntax]]])
    stand_ins.callbacks(monkeypatch, {"TAT.Concept_Syntax.list": lambda args: [None, syntax, []]})
    run(x.evaluate_to(None, False))
    [tool] = [t for _, t, _ in plugin.tools if t.name == concept_syntax.NAME]
    built = mcp._plugin_tool(f, tool, concept_syntax.SCHEMA, M.Isar_State_Slot.assign(f.conversation), 500)
    me, other = stand_ins.agent(f.conversation), stand_ins.agent(f.conversation, "other", False)
    *_, listed = concept_context.notice(header, structures, syntax)
    location = {"position": "into", "node_id": f.id_of(p), "evaluate": False}
    assert run(built.run(me, {"show_short_names": False, "location": location})) == listed.text.unicode

    def above_children(agent) -> list[str]:
        lines = f.render(p, M.Relative_Focus(frozenset({p}), 0), agent).splitlines()
        return lines[:lines.index("  concept context:")]
    shown = [M.INDENT + line for line in listed.text.unicode.splitlines()]
    everything = above_children(other)
    assert everything[-len(shown) - 1:] == ["", *shown]
    assert above_children(me) == everything[:-len(shown) - 1]


# --- what it prints (§8) -----------------------------------------------------

def test_the_node_prints_as_section_8_has_it():
    """§8: `target` where the node is detailed; under `recall` the
    notice's three messages; then a second context of the same target at a
    quickview's focus shows its structures alone, and under `recall` all
    three."""
    [recalled] = fenced_blocks(CC, "8.")
    f, x = forest(GROUP_SUB, block("group.sub"))
    p, again = x.sub_nodes
    for mode, depth in ((M.RECALL, 0), (M.RECALL, 1), (M.Relative_Focus(frozenset({p}), 0), 0)):
        out = io.StringIO()
        assert p.print_fields(0, out, mode, depth) is True and out.getvalue() == "target: group.sub\n"
    assert p.shows_every_field and p.caption(M.RECALL, 0) is None
    for node in (p, again):
        node.evaluation_status_beginning = M.Ready(concept_context.notice(*wire_notice(NOTICES[0])))
        node.evaluation_status_ending = M.READY_CLEAN
    (closed,) = p.sub_nodes
    with_proof(closed, M.READY_CLEAN, PROVED, PASSED)
    me = stand_ins.agent(f.conversation)
    assert f.render(p, M.RECALL, me).splitlines() == recalled
    first = recalled.index("")
    structures = recalled[first + 1:recalled.index("", first + 1)]

    def above_children(mode) -> list[str]:
        lines = f.render(again, mode, me).splitlines()
        return lines[:lines.index("  concept context:")]
    assert above_children(M.Relative_Focus(frozenset({again}), 0)) == [
        "- concept_context_group_sub_2 (complete)", "  target: group.sub", *structures]
    assert above_children(M.RECALL)[2:] == recalled[2:recalled.index("  concept context:")]


# --- emission (§5) -----------------------------------------------------------

def test_the_emitted_text_is_section_5_s():
    [text] = fenced_blocks(CC, "5.")
    f, x = forest(GROUP_SUB, block("group"), block("begin"))
    p, g, kw = x.sub_nodes
    x.keywords = frozenset({"begin"})
    (closed,) = p.sub_nodes
    with_proof(closed, M.READY_CLEAN, PROVED, PASSED)

    def emitted(node) -> list[str]:
        out = tree_output(node)
        node.emit(0, out)
        return out.getvalue().splitlines()
    assert emitted(p) == text
    assert emitted(g) == ["context group begin", "", "end"]
    assert emitted(kw)[0] == 'context "begin" begin'


# --- the id properties (§9) ---------------------------------------------------

def test_section_9_s_id_properties():
    assert (ConceptContext.output_omissible, ConceptContext.input_omissible, ConceptContext.drop_priority) == (
        True, True, 2)
    f, x = forest(GROUP_SUB)
    (p,) = x.sub_nodes
    (closed,) = p.sub_nodes
    assert f.id_of(p) == "concept_context_group_sub" and f.id_of(closed) == "lemma_closed"
    for form in ("lemma_closed", "concept_context_group_sub.lemma_closed", "theory_X.lemma_closed",
                 "session_Arith.theory_X.concept_context_group_sub.lemma_closed"):
        assert f.resolve(form) is closed
    assert f.resolve("concept_context_group_sub") is p
    # a theory-level `lemma_closed` beside it: the block's component tells the inner one apart, and the other
    # prints its full id
    (outer,) = insert(f, x, 1, [CLOSED])
    assert f.id_of(closed) == "concept_context_group_sub.lemma_closed"
    assert f.id_of(outer) == "session_Arith.theory_X.lemma_closed" and f.resolve(f.id_of(outer)) is outer
    run(locked(f, edit.delete(outer)))
    # a bare `lemma_closed` in another theory: either component alone tells the inner one apart; the theory's
    # goes, the outer on the tie, and the target's stays
    (s,) = f.sub_nodes
    insert(f, s, 1, [theory("Y") | {"children": [CLOSED]}])
    assert f.id_of(closed) == "concept_context_group_sub.lemma_closed"
    inv(f)


# --- the evaluation, in the plugin's run of the harness (§5, §6) ---------------

# A concept target: test_concept.py's monoid and group; the group's context reopened with a lemma inside, and a
# second time; an unknown target with a child, in a theory of its own
REOPENED = block("cgroup", children=[lemma(
    "mult_closed", "x ⊙ y ∈ carrier", "Multiplying stays in the carrier",
    for_any=({"name": "x"}, {"name": "y"}), premises=tuple({"term": p} for p in IN_CARRIER))])
AGAIN = block("cgroup", children=[lemma(
    "mult3_closed", "x ⊙ y ⊙ z ∈ carrier", "Multiplying three stays in the carrier",
    for_any=({"name": "x"}, {"name": "y"}, {"name": "z"}),
    premises=tuple({"term": p} for p in (*IN_CARRIER, "z ∈ carrier")))])
# A concept with term abbreviations of its own, and its context reopened with a lemma that uses them
CSQUARES = declared("csquares", "A monoid whose squares are the one", parent="'a cmonoid",
                    assumes=[axiom("square", "?sq x = one", "Every square is the one", ("x",), ("x ∈ ?C",))])
CSQUARES["abbrevs"] = [{"name": "?sq", "term": "λx::'a. x ⊙ x"}, {"name": "?C", "term": "carrier"}]
IN_CSQUARES = block("csquares", children=[lemma(
    "square_closed", "?sq x ∈ ?C", "A square stays in the carrier", for_any=({"name": "x"},),
    premises=({"term": "x ∈ ?C"},))])
UNKNOWN_TARGET = block("foo", children=[lemma("t", "True", "Trivially true", for_any=(), premises=())])
# An instance target: test_concept_instance.py's nested instance on a normal set, declared in a third context of the
# group, and its own context reopened with a lemma inside
NORMAL_DECLARED = block("cgroup", children=[C_NORMAL])
IN_NORMAL = block("cgroup.normal", children=[lemma(
    "normal_mult_closed", "x ⊙ y ∈ carrier", "Multiplying stays in the normal subgroup",
    for_any=({"name": "x"}, {"name": "y"}), premises=tuple({"term": p} for p in IN_CARRIER))])


@pytest.mark.isabelle(deadline=900)
async def test_a_concept_s_context_is_reopened_with_its_notice_and_the_file_is_read_back(std_conversation,
                                                                                         std_harness, tmp_path):
    """§6 through `TAT.ConceptContext.open` and `TAT.Concept.close`: a
    concept's context reopened twice, each `Ready` at both ends with the
    kind recorded, the notice's three messages, the lemmas inside valid
    statements, `carrier` and `⊙` read as the concept's; a third holding a
    nested instance, and the instance's own context reopened, the kind
    recorded as an instance, the notice with the instance's header and its
    two structures, the lemma inside a valid statement; a concept with term
    abbreviations, reopened with them in the notice's header, the lemma
    inside stated with them; an unknown target an obstacle with §6's
    sentence, its child not evaluated; the file written as §5 has it and
    read back whole by Isabelle."""
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_CC") | {"children": [
                CMONOID, CGROUP, REOPENED, AGAIN, NORMAL_DECLARED, IN_NORMAL, CSQUARES, IN_CSQUARES]},
                ts.theory("TAT_Std_CU") | {"children": [UNKNOWN_TARGET]})]})
        text = text_of(result)
        assert not result.is_error and text.count("Error:") == 1, text
    (s,) = forest.sub_nodes
    (t, u) = s.sub_nodes
    _, _, first, second, declaring, in_normal, _, squares = t.sub_nodes
    assert (first.name, second.name, declaring.name, in_normal.name) == ("cgroup", "cgroup_2", "cgroup_3", "cgroup_normal")
    for node in (first, second, declaring, in_normal, squares):
        assert isinstance(node.evaluation_status_beginning, M.Ready), node.evaluation_status_beginning
        assert node.evaluation_status_ending == M.READY_CLEAN
        assert node.target_is_instance is (node is in_normal)
    for node in (first, second, in_normal, squares):
        assert all(c._status == M.READY_CLEAN for c in node.sub_nodes), [c._status for c in node.sub_nodes]
    (normal,) = declaring.sub_nodes
    assert isinstance(normal._status, M.Ready), normal._status
    header, structures, syntax = (m.text.unicode for m in first.evaluation_status_beginning.messages)
    assert header.split("\n")[:2] == ["concept cgroup", "  fixes 𝒮 :: \"'a cgroup\""], header
    assert header.split("\n")[2].startswith("  assumes \"cgroup_axiom\": "), header
    assert structures == "activating the following structure:\n  𝒮"
    assert syntax == "infixl ‹⊙› 70    'a ⇒ 'a ⇒ 'a  ↝  cmonoid.mult 𝒮", syntax       # one reading: one line
    header, structures, syntax = (m.text.unicode for m in in_normal.evaluation_status_beginning.messages)
    assert header.startswith("instance cgroup.normal :: 'a cgroup\n"), header
    assert structures == "activating the following structures in order:\n  normal⇘𝒮⇙ N\n  𝒮", structures
    assert syntax.startswith("infixl ‹⊙› 70"), syntax
    header = squares.evaluation_status_beginning.messages[0].text.unicode
    assert header.split("\n")[3:] == ['  abbrevs ?C = "carrier"', '    and ?sq = "λx. x ⊙ x"'], header
    (unknown,) = u.sub_nodes
    assert isinstance(unknown.evaluation_status_beginning, M.CannotEvaluate)
    assert [m.unicode for m in unknown.evaluation_status_beginning.messages] == [UNKNOWN]
    assert unknown.target_is_instance is None and unknown.sub_nodes[0]._status is M.NOT_EVALUATED
    file = C.render(forest).files[C.Path("TAT_Suite/TAT_Std_CC.thy")]
    assert "\ncontext cgroup begin\n" in file and "\ncontext cgroup.normal begin\n" in file
    await read_back(std_harness, file, tmp_path)


# --- the beginning's ML half on every kind of target, on a raw ML process (§6) ------------

CONTEXT_ML = [str(ROOT / "ML" / f) for f in ("TAT_Framework.ML", "TAT_Common_Nodes.ML")] + [
    str(ROOT / "Isabelle_Std" / "ML" / f)
    for f in ("TAT_Proof_Obligation.ML", "TAT_Mixfix.ML", "TAT_Subscript_Syntax.ML", "TAT_Theorem.ML",
              "TAT_Concept_Syntax.ML", "TAT_Concept_Context.ML")]

# §6's concepts and instances: a nested instance with a condition, global ones without and with a parameter and
# with a condition; a concept with term abbreviations, a concept that extends it and an instance; a family whose
# last member defines no constant; a locale; then each target opened by
# `open_context` on the state after them, its kind, its header, its structures and its syntax written
TARGETS = ("group", "group.sub", "zg", "shifted", "capped", "monoid_zero", "domain", "nats", "z.comm_group",
           "Probe.group.sub", "foo", "", "loc")
IMPORTED = ("group", "Probe.group", "Probe.group.sub", "z.comm_group")       # opened in a theory importing `Probe`
TARGET_CASES = AFTER + r"""
  val thy0 = Context.the_theory (Context.the_generic_context ());
  val st0 = state_after thy0 (cat_lines [
    "declare [[quick_and_dirty]]",
    "concept 'a monoid = carrier :: \"'a set\" + mult :: \"'a \<Rightarrow> 'a \<Rightarrow> 'a\" (infixl \<open>*\<close> 70) + one :: 'a (\<open>\<one>\<close>)",
    "  + assumes closed: \"x \<in> carrier \<Longrightarrow> y \<in> carrier \<Longrightarrow> x * y \<in> carrier\" and unit: \"\<one> \<in> carrier\"",
    "concept 'a group = \"'a monoid\" + inv :: \"'a \<Rightarrow> 'a\" + assumes inv_closed: \"x \<in> carrier \<Longrightarrow> inv x \<in> carrier\"",
    "concept 'a comm_group = \"'a group\" + assumes comm: \"x \<in> carrier \<Longrightarrow> y \<in> carrier \<Longrightarrow> x * y = y * x\"",
    "concept_instance (in group) sub: group",
    "  where carrier = \"H\" (transparent) mult = \"monoid.mult (group.monoid \<S>)\" (transparent)",
    "    one = \"monoid.one (group.monoid \<S>)\" (transparent) inv = \"group.inv \<S>\" (transparent)",
    "  if closed: \"\<And>x y. x \<in> H \<Longrightarrow> y \<in> H \<Longrightarrow> monoid.mult (group.monoid \<S>) x y \<in> H\"",
    "    and one_in: \"monoid.one (group.monoid \<S>) \<in> H\" and inv_in: \"\<And>x. x \<in> H \<Longrightarrow> group.inv \<S> x \<in> H\"",
    "  for H :: \"'a set\"",
    "  sorry",
    "concept_instance zg: group where carrier = \"UNIV :: int set\" (transparent) mult = \"(+)\" (transparent)",
    "  one = \"0\" (transparent) inv = \"uminus\" (transparent) sorry",
    "concept_instance shifted: monoid where carrier = \"UNIV :: int set\" (transparent) mult = \"(+)\" (transparent)",
    "  one = \"0\" (transparent) for k :: nat sorry",
    "concept_instance capped: monoid where carrier = \"{0..n}\" (transparent) mult = \"max\" (transparent)",
    "  one = \"0\" (transparent) if nonneg: \"0 \<le> n\" for n :: int sorry",
    "concept 'a monoid_zero = \"'a monoid\" + zero :: 'a (\<open>\<zero>\<close>)",
    "  + abbrevs ?N = \"{x \<in> carrier. x \<noteq> \<zero>}\" and ?C = \"carrier\"",
    "  + assumes mult_zero: \"x \<in> ?C \<Longrightarrow> x * \<zero> = \<zero>\"",
    "concept 'a domain = \"'a monoid_zero\"",
    "  + abbrevs ?NN = \"{x \<in> carrier. x \<noteq> \<zero>} \<times> {x \<in> carrier. x \<noteq> \<zero>}\"",
    "  + assumes nonzero: \"x \<in> ?N \<Longrightarrow> y \<in> ?N \<Longrightarrow> x * y \<in> ?N\"",
    "concept_instance nats: monoid_zero where carrier = \"UNIV :: nat set\" (transparent) mult = \"(*)\" (transparent)",
    "  one = \"1\" (transparent) zero = \"0\" (transparent) sorry",
    "concept_family z",
    "concept_instance z: monoid where carrier = \"UNIV :: int set\" (transparent) mult = \"(+)\" (transparent)",
    "  one = \"0\" (transparent) sorry",
    "concept_instance z: group where inv = \"uminus\" (transparent) sorry",
    "concept_instance z: comm_group sorry",
    "locale loc = fixes c :: nat"]);
  fun answer head st target =
    (case TAT_Concept_Context.open_context target st of
      TAT_Framework.Accepted (_, (is_instance, (header, structures, syntax))) =>
        writeln (cat_lines ((head ^ target ^ ": " ^ (if is_instance then "instance" else "concept")) ::
          header :: "--" :: structures @ "--" :: syntax @ ["END"]))
    | TAT_Framework.Refused messages => writeln (cat_lines ((head ^ target ^ ": refused") :: messages @ ["END"])));
  val _ = List.app (answer "TARGET " st0) [""" + ", ".join(ml_string(t) for t in TARGETS) + r"""];
  val st1 = Toplevel.make_state (SOME (Context.Theory
    (Theory.begin_theory ("Probe_Import", Position.none) [Theory.end_theory (Toplevel.theory_of st0)])));
  val _ = List.app (answer "IMPORTED " st1) [""" + ", ".join(ml_string(t) for t in IMPORTED) + r"""];
  val _ = writeln "TARGETS DONE";
"""


def target_answers(lines: list[str], head: str = "TARGET ") -> dict[str, tuple[str, list[str]]]:
    """Each target's kind, or `refused`, and the lines after it, in `unicode`;
    `head` tells the declaring theory's (`TARGET `) from the importing one's."""
    answers, current = {}, None
    for line in lines:
        if line.startswith(head):
            target, kind = line[len(head):].rsplit(": ", 1)
            current = answers.setdefault(target, (kind, []))
        elif line == "END":
            current = None
        elif current is not None:
            current[1].append(IsaTerm.from_isabelle(line).unicode)
    return answers


@pytest.mark.isabelle(deadline=600)
async def test_the_beginning_opens_every_kind_of_target_as_section_6_says(std_harness, tmp_path):
    """§6 on `TAT_Concept_Context.open_context`, in the theory `Probe`: a
    concept and a nested instance, each by its name and the instance by its
    qualified name, with §6's notices, the predicate qualified by the
    theory's name; the three global instances with §6's headers; the concept
    with term abbreviations and its instance with theirs, and a concept that
    extends it, which lists its parent's too; a family member that defines
    no constant, by its own name; a name that names nothing, a blank one and
    a locale's refused with §6's sentence; in a theory importing `Probe`,
    the concept by its name and its qualified name, the instance by its
    qualified name and the member, each answered as in `Probe`."""
    file = tmp_path / "targets.ML"
    file.write_text(TARGET_CASES)
    files = ", ".join(ml_string(f) for f in [*CONTEXT_ML, str(file)])
    r = await ml_process(std_harness, f"val _ = in_theory thy0 [{files}];", logic="TAT_Std", base="TAT_Std.TAT_Std")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and "TARGETS DONE" in lines, (r.stdout[-3000:], r.stderr[-3000:])
    answers = target_answers(lines)

    def parts(notice: list[str]) -> list[str]:
        """A notice of §6 as the case writes it: the parts' lines, `--` between them, the theory `Probe`."""
        text = "\n".join(notice).replace("X.", "Probe.")
        header, structures, *syntax = text.split("\n\n")
        return [*header.split("\n"), "--", *(s.strip() for s in structures.split("\n")[1:]), "--",
                *(line for s in syntax for line in s.split("\n"))]
    group_sub, group, shifted, zg, capped, monoid_zero, nats = NOTICES
    assert answers["group.sub"] == answers["Probe.group.sub"] == ("instance", parts(group_sub))
    assert answers["group"] == ("concept", parts(group))
    for target, header in (("shifted", shifted), ("zg", zg), ("capped", capped), ("monoid_zero", monoid_zero),
                           ("nats", nats)):
        kind, written = answers[target]
        assert kind == header[0].split()[0]
        assert written[:written.index("--")] == [h.replace("X.", "Probe.") for h in header]
    # `?NN`'s term holds `?N`'s, and is written out; a term too long for the line goes under its name, indented
    domain = answers["domain"][1]
    assert domain[3:domain.index("--")] == [
        *monoid_zero[3:], "    and ?NN =", '      "{x ∈ carrier. x ≠ 𝟬} ×', '       {x ∈ carrier. x ≠ 𝟬}"']
    assert answers["z.comm_group"][1][:3] == ["instance z.comm_group :: int comm_group", '  comm_group_axiom: "comm_group z.group"', "--"]
    for target in ("foo", "", "loc"):
        assert answers[target] == ("refused", [concept_context.unknown_target(IsaTerm.from_agent(target))])
    imported = target_answers(lines, "IMPORTED ")
    assert imported["group"] == imported["Probe.group"] == answers["group"]
    assert imported["Probe.group.sub"] == answers["group.sub"]
    assert imported["z.comm_group"] == answers["z.comm_group"]
