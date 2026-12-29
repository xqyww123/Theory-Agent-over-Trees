"""`Concept` (node_classes/CONCEPT.md): with no Isabelle, the schema and the
descriptions, `gen` and the field check, the store, the place, the
emitted text, what `recall` prints and the notice of a declaration;
through the std harness, declarations with their notices, the file read
back, and the evaluation's refusals (§6).
Run: python -m pytest test/test_concept.py
"""

import copy
import io

import jsoncomment
import pytest

from baselines import DOCS, fenced_blocks, fenced_lines, no_dummy_type_refusal
from harness import text_of
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode
from isabelle_theory_agent import compile as C, model as M
from isabelle_theory_agent.store import Forest_Store
from ml_process import read_back
from test_theorem import lemma
from isabelle_theory_agent.exceptions import InvalidName
from isabelle_theory_agent.std import common, concept, statement
from isabelle_theory_agent.std.concept import Component_Spec, Concept, Structure_Spec
import stand_ins
import test_session_theory as ts
from std_forest import (KINDS, assert_a_missing_row_is_refused_at_start, field_check, forest, insert, inv, refused,
                        reloaded, remove_row)
from test_descriptions import descriptions
from test_model import run
from test_session_theory import tree_output

table = ts.table                    # the fake state slot table and the fake wire, per test
CO = DOCS / "node_classes" / "CONCEPT.md"

# §2's example, the concept of §5's emitted text
ORDERED_GROUP = {
    "kind": "concept", "english": "A group with an order that its multiplication respects", "name": "ordered_group",
    "type_parameters": [{"name": "'a"}], "parent": "'a group", "defining_type": True,
    "components": [{"name": "ord", "concept": "'a order", "where": [{"component": "carrier", "term": "carrier⇘𝒮⇙"}]},
                   {"name": "norm", "type": "'a ⇒ real"}],
    "assumes": [{"name": "mono", "statement": {
        "english": "Multiplying on the right keeps the order",
        "for_any": [{"name": "x"}, {"name": "y"}, {"name": "z"}],
        "premises": [{"term": "x ⊑⇘ord⇙ y"}], "conclusion": "x * z ⊑⇘ord⇙ y * z"}}]}


def with_(**changes):
    raw = copy.deepcopy(ORDERED_GROUP)
    raw.update(changes)
    return raw


# --- the schema and the descriptions (§2, §3) ---------------------------------

def test_the_schema_and_the_descriptions_are_the_documents():
    [example, schema, component_spec] = fenced_blocks(CO, "2.")
    assert jsoncomment.JsonComment().loads("\n".join(example)) == ORDERED_GROUP
    expected = jsoncomment.JsonComment().loads("\n".join(schema).replace(
        '{ ...TYPE_PARAMETER_DEFS, ...CONSTANT_DEFS, ...COMPONENT_SPEC_DEFS, ...STATEMENT_DEFS, ...ATTRIBUTES_DEFS,'
        ' ...MIXFIX_DEFS }', "{}"))
    expected["$defs"] = {**common.TYPE_PARAMETER_DEFS, **common.CONSTANT_DEFS, **concept.COMPONENT_SPEC_DEFS,
                         **statement.STATEMENT_DEFS, **statement.ATTRIBUTES_DEFS, **common.MIXFIX_DEFS}
    assert Concept.construct_schema == expected
    assert jsoncomment.JsonComment().loads("\n".join(component_spec)) == concept.COMPONENT_SPEC_DEFS
    shared = [d for defs in (common.TYPE_PARAMETER_DEFS, common.CONSTANT_DEFS, statement.STATEMENT_DEFS,
                             statement.ATTRIBUTES_DEFS, common.MIXFIX_DEFS, statement.ABBREVIATION_SCHEMA)
              for d in descriptions(defs)]
    own = descriptions(Concept.construct_schema)
    for d in shared:
        own.remove(d)
    assert sorted(own) == sorted("\n".join(block) for block in fenced_blocks(CO, "3."))
    assert concept.CHILDREN_HEADER == "concept context"


# --- `gen` and the field check (§4) --------------------------------------------

def test_gen_reads_the_construct_normalised_and_refuses_only_the_name():
    f, x = forest(ORDERED_GROUP)
    (c,) = x.sub_nodes
    assert isinstance(c, Concept) and f.id_of(c) == "concept_ordered_group" and c.parent_concept.unicode == "'a group"
    ord_, norm = c.components
    assert ord_ == Structure_Spec(IsaTerm.from_agent("ord"), IsaTerm.from_agent("'a order"),
                                  (Component_Spec(IsaTerm.from_agent("carrier"), IsaTerm.from_agent("carrier⇘𝒮⇙")),))
    assert isinstance(norm, common.Variable_With_Syntax) and norm.type.unicode == "'a ⇒ real"
    opaque = copy.deepcopy(ORDERED_GROUP["components"][0])
    opaque["where"][0]["transparent"] = False                                    # an instance's field: dropped (§2)
    g, y = forest(with_(components=[opaque]))
    assert y.sub_nodes[0].components == (ord_,)
    assert c.parenthesised_conclusions is None and c.rule_attributes is None
    e = refused(f, x, [with_(name="ordered-group")], InvalidName)
    assert e.grammar == "concept name" and str(e) == "At `constructs[0]`: " + fenced_blocks(CO, "4.")[1][0]
    inv(f)


def test_the_field_check_refuses_as_section_4_says():
    f, x = forest()
    [[for_any], drafts] = fenced_blocks(CO, "4.")
    _, nothing, one, two, no_parent, blank, path = drafts
    statement_ = ORDERED_GROUP["assumes"][0]["statement"]
    e = field_check(f, x, [with_(assumes=[{"name": "mono", "statement": {
        **statement_, "for_any": [{"name": "norm"}, *statement_["for_any"]]}}])])
    assert str(e) == for_any.replace("`n`", "`norm`") and e.field == "assumes[0].statement.for_any[0].name"
    bare = {k: v for k, v in ORDERED_GROUP.items() if k not in ("parent", "components", "assumes", "type_parameters")}
    assert str(field_check(f, x, [bare])) == nothing
    assert str(field_check(f, x, [with_(defining_type=False, components=[{"name": "inv", "type": "'a ⇒ 'a"}])])) == one
    assert str(field_check(f, x, [with_(defining_type=False, components=[
        {"name": "inv", "type": "'a ⇒ 'a"}, {"name": "norm", "type": "'a ⇒ real"}])])) == two
    raw = with_(defining_type=False, components=[{"name": "ord", "concept": "'a order"}])
    del raw["parent"]
    assert str(field_check(f, x, [raw])) == no_parent
    assert str(field_check(f, x, [with_(components=[{"name": "norm", "type": " "}])])) == blank
    e = field_check(f, x, [with_(components=[{"name": "ord", "concept": "'a order", "where": [
        {"component": "add.", "term": "t"}]}])])
    assert str(e) == path.replace("components[1]", "components[0]")
    assert field_check(f, x, [with_(components=[{"name": "ord", "concept": "'a order", "where": [
        {"component": "carrier", "term": "carrier ⟦structure: group G⟧"}]}])]) is None   # Isabelle's to read
    e = field_check(f, x, [with_(type_parameters=[{"name": "'a"}, {"name": "'b"}])])
    assert e.field == "type_parameters[1]"
    # the concept's own abbreviations: checked as a statement's, under `abbrevs`
    e = field_check(f, x, [with_(abbrevs=[{"name": "C", "term": "carrier⇘𝒮⇙"}])])
    assert str(e) == "The field `abbrevs[0].name` must be a schematic variable, such as `?X`."
    e = field_check(f, x, [with_(abbrevs=[*ABBREVS, {"name": "?C", "term": "carrier"}])])
    assert e.field == "abbrevs[2].name"
    assert field_check(f, x, [with_(abbrevs=ABBREVS)]) is None
    assert field_check(f, x, [ORDERED_GROUP]) is None
    assert field_check(f, x, [with_(defining_type=False, components=[ORDERED_GROUP["components"][0]])]) is None
    assert x.sub_nodes == []


# --- the store (§1) --------------------------------------------------------------

ABBREVS = [{"name": "?C", "term": "carrier⇘𝒮⇙"}, {"name": "?N", "term": "norm"}]


def test_a_stored_concept_is_read_back(tmp_path):
    [before], [after] = reloaded(tmp_path / "TAT.sqlite", with_(abbrevs=ABBREVS))
    fields = ("english", "name", "type_parameters", "parent_concept", "defining_type", "components", "abbrevs",
              "assumes", "parenthesised_conclusions", "rule_attributes")
    assert [getattr(after, k) for k in fields] == [getattr(before, k) for k in fields]
    assert [a.name.unicode for a in after.abbrevs] == ["?C", "?N"]
    assert after.parenthesised_conclusions is None and after.rule_attributes is None


def test_a_store_from_before_abbrevs_reads_none(tmp_path):
    """§1: a store written before `abbrevs` existed has no row for it."""
    [node], _ = reloaded(tmp_path / "TAT.sqlite", with_(abbrevs=ABBREVS))
    remove_row(tmp_path / "TAT.sqlite", node.identity, "abbrevs")
    f = ts.Forest_Under_Test(store=Forest_Store(tmp_path / "TAT.sqlite", stand_ins.log()), kinds=KINDS)
    f.store.close()
    assert f.sub_nodes[0].sub_nodes[0].sub_nodes[0].abbrevs == ()


def test_a_missing_row_is_refused_at_start(tmp_path):
    [node], _ = reloaded(tmp_path / "TAT.sqlite", ORDERED_GROUP)
    assert_a_missing_row_is_refused_at_start(tmp_path / "TAT.sqlite", node.identity, (
        "english", "name", "type_parameters", "parent", "defining_type", "components", "assumes",
        "parenthesised_conclusions", "rule_attributes"))


def test_the_declaration_wire_tells_a_constant_from_a_structure():
    """§6: a constant and a structure that differ only in their key are told
    apart; a blank `parent` is no parent (§2)."""
    f, x = forest(with_(components=[{"name": "ord", "type": "'a order"}], assumes=[]),
                  with_(name="g2", components=[{"name": "ord", "concept": "'a order"}], assumes=[]))
    c, d = x.sub_nodes
    assert c.declaration_wire()[4] == [("ord", False, "'a order", None, [])]
    assert d.declaration_wire()[4] == [("ord", True, "'a order", None, [])]
    assert c.declaration_wire()[:4] == (False, [("'a", None)], "ordered_group", ("'a group", None))
    nothing = fenced_blocks(CO, "4.")[1][1]
    bare = {k: v for k, v in ORDERED_GROUP.items() if k not in ("parent", "components", "assumes", "type_parameters")}
    (e,) = forest({**bare, "parent": " "})[1].sub_nodes
    assert e.parent_concept is None and str(field_check(*forest(), [{**bare, "parent": " "}])) == nothing


def test_a_bare_parent_is_left_to_the_evaluation_and_sent_with_its_applied_form():
    """§2, §4, §6: a bare `parent`, dotted or not, leaves the used-parameter
    check to the evaluation, and is sent with its applied form and the
    sentence for a type parameter no component uses; one with its
    arguments is sent alone."""
    _, x = forest(with_(parent="group", assumes=[]),
                  with_(name="g2", parent="l.group", components=[{"name": "n", "type": "nat"}], assumes=[]),
                  with_(name="g3", assumes=[]))
    c, d, e = x.sub_nodes
    d.check_fields()                                                            # `'a` unused, judged at evaluation
    assert c.declaration_wire()[3] == ("group", ("'a group", None))
    assert d.declaration_wire()[3] == (
        "l.group", ("'a l.group", "The field `type_parameters[0]` declares `'a`, but it is not used."))
    assert e.declaration_wire()[3] == ("'a group", None)

def test_the_messages_on_what_no_structure_reads_come_before_the_notice(monkeypatch):
    """§6: the messages on what no structure reads that `TAT.Concept.open`
    answers are the beginning's first, in the `unicode` spelling, then the
    declaration's notice."""
    f = ts.Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [ts.session("Arith", ts.theory("X", kind="fake_theory") | {"children": [
        declared("t", "A carrier", components=[{"name": "carrier", "type": "'a set"}])]})])
    (x,) = s.sub_nodes
    (p,) = x.sub_nodes
    notice = (True, "'a t", None, ("t", "'a t => bool"), [])
    stand_ins.callbacks(monkeypatch, {"TAT.Concept.open": lambda args: ([], ([], []), notice, False, ["`\\<otimes>` 1"]),
                                      "TAT.Concept.close": lambda args: []})
    run(x.evaluate_to(None, False))
    assert [m.unicode for m in p.evaluation_status_beginning.messages] == ["`⊗` 1", concept.notice_lines(notice)]


def test_an_evaluation_that_applies_a_bare_parent_corrects_it(monkeypatch, tmp_path):
    """§6: a beginning that went through with a bare `parent` applied
    corrects it to that form, stored and loaded back, every key of the node
    gone from every agent's seen set; one that took it as written, or was
    refused, leaves it and the keys."""
    path = tmp_path / "TAT.sqlite"
    f = ts.Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
    (s,) = insert(f, f, 0, [ts.session("Arith", ts.theory("X", kind="fake_theory") | {"children": [
        declared("ap", "Applied", parent="group"), declared("kp", "Kept", parent="label"),
        declared("bad", "Refused", parent="group")]})])
    (x,) = s.sub_nodes
    p, q, r = x.sub_nodes
    me, other = stand_ins.agent(f.conversation), stand_ins.agent(f.conversation, "helper", False)
    for agent in (me, other):
        agent.seen.update({(n.identity, key) for n in (p, q, r) for key in ("fields", "quickview")})
    notice = (True, "'a t", None, ("t", "'a t => bool"), [])
    answers = {"ap": ([], ([], []), notice, True, []), "kp": ([], ([], []), notice, False, []),
               "bad": (["Isabelle's refusal"], None, None, False, [])}
    stand_ins.callbacks(monkeypatch, {"TAT.Concept.open": lambda args: answers[args[2][2]],
                                      "TAT.Concept.close": lambda args: []})
    run(x.evaluate_to(None, False))
    assert [n.parent_concept for n in (p, q, r)] == [IsaTerm.from_agent(t) for t in ("'a group", "label", "group")]
    for agent in (me, other):
        assert not any(k[0] == p.identity for k in agent.seen)
        assert all((n.identity, key) in agent.seen for n in (q, r) for key in ("fields", "quickview"))
    f.store.close()
    f2 = ts.Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
    assert [n.parent_concept for n in f2.sub_nodes[0].sub_nodes[0].sub_nodes] == [n.parent_concept for n in (p, q, r)]
    f2.store.close()


# --- the place (§6) --------------------------------------------------------------

def test_the_place_is_section_6_s():
    f, x = forest(ORDERED_GROUP)
    (c,) = x.sub_nodes
    assert c.cannot_stand_under(x, 1) is None
    assert c.cannot_stand_under(c, 1) == common.MOVE_IT_OUT
    [line] = [line for line in fenced_lines(CO, "6.") if line.startswith("A `typedef` cannot stand under")]
    assert line.endswith(common.MOVE_IT_OUT)


# --- emission (§5) -----------------------------------------------------------------

def test_the_emitted_text_is_section_5_s():
    [lines] = fenced_blocks(CO, "5.")
    f, x = forest(ORDERED_GROUP)
    (c,) = x.sub_nodes
    x.keywords = frozenset()
    c.parenthesised_conclusions, c.rule_attributes = (False,), (None,)
    out = tree_output(c)
    c.emit_beginning(0, out)
    c.emit_ending(0, out)
    assert out.getvalue().splitlines() == lines
    assert not c.no_type_reuse()                                        # a constant among the components
    g, y = forest(with_(name="comm_group", parent="'a group", components=[ORDERED_GROUP["components"][0]], assumes=[]))
    (d,) = y.sub_nodes
    y.keywords = frozenset()
    d.parenthesised_conclusions, d.rule_attributes = (), ()
    out = tree_output(d)
    d.emit_beginning(0, out)
    assert out.getvalue().splitlines()[1] == "concept (no_type_reuse) 'a comm_group = \"'a group\""
    c.rule_attributes = ('rule_format, simplifier_relation "eq"',)
    out = tree_output(c)
    c.emit_beginning(0, out)
    assert '  + assumes mono [rule_format, simplifier_relation "eq"]: ' in out.getvalue()
    # an axiom's abbreviations: sent after its marks, written as the clause's `where` after its `for`
    mono = copy.deepcopy(ORDERED_GROUP["assumes"][0])
    mono["statement"]["abbrevs"] = [{"name": "?u", "term": "x * z"}]
    h, z = forest(with_(assumes=[mono]))
    (e,) = z.sub_nodes
    z.keywords = frozenset()
    e.parenthesised_conclusions, e.rule_attributes = (False,), (None,)
    assert e.declaration_wire()[6][0][5] == [("?u", "x * z")] and c.declaration_wire()[6][0][5] == []
    # the concept's own abbreviations: sent after the components, written as one `abbrevs` before every axiom,
    # recalled on one line between `components:` and `assumes:`
    g, w = forest(with_(abbrevs=ABBREVS))
    (b,) = w.sub_nodes
    w.keywords = frozenset()
    b.parenthesised_conclusions, b.rule_attributes = (False,), (None,)
    assert b.declaration_wire()[5] == [("?C", ascii_of_unicode("carrier⇘𝒮⇙")), ("?N", "norm")]
    assert c.declaration_wire()[5] == []
    out = tree_output(b)
    b.emit_beginning(0, out)
    emitted = out.getvalue().splitlines()
    assert emitted == [*lines[:4], '  + abbrevs ?C = "carrier⇘𝒮⇙" and ?N = norm', *lines[4:7]]
    out = io.StringIO()
    b.print_fields(0, out, M.RECALL, 0)
    recalled = out.getvalue().splitlines()
    assert recalled[recalled.index("assumes:") - 1] == 'abbrevs: ?C = "carrier⇘𝒮⇙" and ?N = norm'
    out = tree_output(e)
    e.emit_beginning(0, out)
    (line,) = [line for line in out.getvalue().splitlines() if line.startswith("  + assumes mono")]
    assert line.endswith(' for x y z where ?u = "x * z"'), line
    # its premises' `concept` fields, sent last: one naming the concept declared left out
    mono = copy.deepcopy(ORDERED_GROUP["assumes"][0])
    mono["statement"]["premises"][:0] = [
        {"structure": "𝒮", "concept": "'a ordered_group", "use_syntax": True},
        {"structure": "H", "concept": "'b group", "use_syntax": False}]
    h, z = forest(with_(assumes=[mono]))
    (e,) = z.sub_nodes
    assert e.declaration_wire()[6][0][6] == [("assumes[0].statement.premises[1].concept", "'b group")]
    # and its premises written without the mark, sent after them (§6 step 7): a marked one and one on `𝒮` left out
    assert e.declaration_wire()[6][0][7] == [("H", "'b group")] and c.declaration_wire()[6][0][7] == []


def test_the_for_clause_and_the_proposition_are_section_5_s():
    V, term = statement.Variable, IsaTerm.from_agent
    write = forest()[1].print_name                                     # the theory's writer, as emission passes it
    untyped = [V(term(n), None) for n in "xyz"]
    assert concept.for_text(untyped, write) == "for x y z"
    assert concept.for_text([V(term("x"), None), V(term("y"), term("'a")), V(term("z"), None)], write) == \
        "for x and y :: \"'a\" and z"
    assert concept.for_text([V(term("y"), term("'a"))], write) == "for y :: \"'a\""
    assert concept.for_text([], write) == ""
    s = statement.statement_of({"english": "e", "for_any": [{"name": "x"}, {"name": "G", "type": "'a group"}],
                                "premises": [{"structure": "G", "concept": "'a group", "use_syntax": True},
                                             {"structure": "\\<S>", "concept": "'a ordered_group", "use_syntax": True},
                                             {"structure": "\\<S>", "concept": "'a order", "use_syntax": True},
                                             {"term": "x ∈ carrier"}],
                                "conclusion": "P x"})
    assert concept.proposition_text(s, "ordered_group", False) == \
        "⟦group (G :: 'a group) ⟦structure⟧; order \\<S>; x ∈ carrier⟧ ⟹ P x"
    assert concept.proposition_text(s, "ordered_group", True).endswith("⟹ (P x)")
    unmarked = statement.statement_of({"english": "e", "for_any": [{"name": "G", "type": "'a group"}],
                                       "premises": [{"structure": "G", "concept": "'a group", "use_syntax": False}],
                                       "conclusion": "P G"})
    assert concept.proposition_text(unmarked, "ordered_group", False) == "⟦group (G :: 'a group)⟧ ⟹ P G"


def test_an_axiom_is_recalled_as_an_inductive_rule_is():
    """§8: the name and the statement's first line, the rest and `english`
    one level deeper; every premise as written, its name with it, a premise
    on `𝒮` too, which the file leaves out."""
    a = concept.Axiom.of_image({"name": "hom_closed", "statement": {
        "english": "A homomorphism maps into the carrier",
        "for_any": [{"name": "H", "type": "'b group"}, {"name": "x"}],
        "premises": [{"structure": "H", "concept": "'b group", "use_syntax": True}, {"name": "hom", "term": "f ∈ hom H 𝒮"},
                     {"structure": "\\<S>", "concept": "'a ordered_group", "use_syntax": True}],
        "conclusion": "f x ∈ carrier"}})
    assert a.statement.recalled(a.name) == [
        "hom_closed: f x ∈ carrier",
        "  if \"group (H :: 'b group)\" ⟦structure⟧",
        "     hom: \"f ∈ hom H 𝒮\"",
        "     \"ordered_group (\\<S> :: 'a ordered_group)\" ⟦structure⟧",
        "  for H :: \"'b group\" and x",
        "  A homomorphism maps into the carrier"]


# --- an axiom's marks (§1, §5, §6, §8) ----------------------------------------------------

MARKED = with_(assumes=[
    {**ORDERED_GROUP["assumes"][0], "attributes": {"simp": True, "concept_rule": {"safe": False}, "cong_rule": "eqm p"}},
    {"name": "eq_equiv", "statement": {"english": "eq is an equivalence", "conclusion": "equivp eq"},
     "attributes": {"cong_rule": "eq"}},
    {"name": "plain", "statement": {"english": "Nothing marked", "conclusion": "norm one = 0"}, "attributes": {}}])


def test_an_axiom_s_marks_are_stored_sent_written_and_recalled(tmp_path):
    """§1: the marks read and stored, no key without a mark; §6: `simp` and
    the relation sent, `concept_rule` left out; §5: `simp`, then the text
    `rule_attributes` records; §8: the marks after the name, as a lemma's
    are shown, `concept_rule` among them."""
    [before], [after] = reloaded(tmp_path / "TAT.sqlite", MARKED)
    assert [a.attributes for a in after.assumes] == [a.attributes for a in before.assumes]
    mono, _, plain = before.assumes
    assert mono.attributes == statement.Attributes(True, False, IsaTerm.from_agent("eqm p"))
    assert "attributes" not in plain.image() and plain.attributes == statement.Attributes()
    assert [a[4] for a in before.declaration_wire()[6]] == [(True, "eqm p"), (False, "eq"), (False, None)]
    f, x = forest(MARKED)
    (c,) = x.sub_nodes
    x.keywords = frozenset()
    c.parenthesised_conclusions = (False,) * 3
    c.rule_attributes = ('cong "eqm p"', 'simplifier_relation "eq"', None)
    out = tree_output(c)
    c.emit_beginning(0, out)
    heads = [line.split(": ")[0] for line in out.getvalue().splitlines() if line.startswith("  + assumes ")]
    assert heads == ['  + assumes mono [simp, cong "eqm p"]', '  + assumes eq_equiv [simplifier_relation "eq"]',
                     "  + assumes plain"]
    out = io.StringIO()
    c.print_fields(0, out, M.RECALL, 0)
    recalled = out.getvalue().splitlines()
    assert '  mono [simp, unsafe concept_rule, cong_rule "eqm p"]: x * z ⊑⇘ord⇙ y * z' in recalled
    assert '  eq_equiv [cong_rule "eq"]: equivp eq' in recalled and "  plain: norm one = 0" in recalled


# --- what it prints (§8) -------------------------------------------------------------

def test_the_declaration_is_printed_whole_as_section_8_has_it():
    ordered, reusing = fenced_blocks(CO, "8.")
    comm = with_(name="comm_group", english="A group whose multiplication commutes", defining_type=False,
                 components=[], assumes=[{"name": "comm", "statement": {
                     "english": "Multiplication commutes", "for_any": [{"name": "x"}, {"name": "y"}],
                     "premises": [{"term": "x ∈ carrier"}, {"term": "y ∈ carrier"}], "conclusion": "x * y = y * x"}}])
    for raw, lines in ((ORDERED_GROUP, ordered[1:ordered.index("  concept context:")]), (comm, reusing[1:])):
        f, x = forest(raw)
        (c,) = x.sub_nodes
        for mode, depth in ((M.RECALL, 0), (M.RECALL, 1), (M.Relative_Focus(frozenset({c}), 0), 0)):
            out = io.StringIO()
            assert c.print_fields(1, out, mode, depth) is True and out.getvalue().splitlines() == lines
        assert c.shows_every_field                                              # a focus: the declaration whole


def test_a_focus_the_agent_has_not_read_shows_the_declaration_once_and_reads_it():
    ordered, _ = fenced_blocks(CO, "8.")
    f, x = forest(ORDERED_GROUP)
    (c,) = x.sub_nodes
    me = stand_ins.agent(f.conversation)
    focus = M.Relative_Focus(frozenset({c}), 0)
    first = f.render(c, focus, me).splitlines()
    assert first[1:ordered.index("  concept context:")] == ordered[1:ordered.index("  concept context:")]
    assert (c.identity, M.FIELDS) in me.seen
    assert f.render(c, focus, me).splitlines() == [first[0], "  " + first[-1].strip()]      # no fields again


# --- the notice of a declaration (§6) ----------------------------------------------------

def test_the_notice_is_section_6_s():
    own, reused = [b for b in fenced_blocks(CO, "6.") if b[0].startswith(("Defined type", "Reused type"))]
    a = ascii_of_unicode
    constants = [("ordered_group.group", a("'a ordered_group ⇒ 'a group"), None),
                 ("ordered_group.monoid", a("'a ordered_group ⇒ 'a monoid"), None),
                 ("ordered_group.ord", a("'a ordered_group ⇒ 'a order"), a('("ord⇘𝒮⇙")')),
                 ("ordered_group.norm", a("'a ordered_group ⇒ 'a ⇒ real"), a('("norm⇘𝒮⇙")'))]
    assert concept.notice_lines((True, a("'a ordered_group"), None,
                                 ("ordered_group", a("'a ordered_group ⇒ bool")), constants)).splitlines() == own
    assert concept.notice_lines((False, a("'a comm_group"), a("'a group"),
                                 ("comm_group", a("'a group ⇒ bool")), [])).splitlines() == reused
    one = concept.notice_lines((True, "'a t", None, ("t", "'a t => bool"), constants[:1])).splitlines()
    assert one[1] == "Defined constant:"


# --- the guide (§10) -----------------------------------------------------------------------

def test_the_guide_is_section_10_s_and_shares_the_examples():
    [guide] = fenced_blocks(CO, "10.")
    assert concept.GUIDE == "\n".join(guide)
    assert Concept.construct_schema["description"].split("\n")[1:3] == list(concept.EXAMPLES[:2])
    assert concept.EXAMPLES[0] in concept.GUIDE and concept.EXAMPLES[1] in concept.GUIDE


# --- the evaluation, in the plugin's run of the harness (§5, §6) ---------------------------

def declared(name, english, *, parent=None, defining_type=True, components=(), assumes=(), children=None):
    """A construct of `concept` with the one type parameter `'a`."""
    raw = {"kind": "concept", "english": english, "name": name, "type_parameters": [{"name": "'a"}],
           "defining_type": defining_type}
    for key, value in (("parent", parent), ("components", list(components)), ("assumes", list(assumes)),
                       ("children", children)):
        if value:
            raw[key] = value
    return raw


def axiom(name, conclusion, english, for_any=(), premises=()):
    return {"name": name, "statement": {"english": english, "for_any": [{"name": v} for v in for_any],
                                        "premises": [{"term": p} for p in premises], "conclusion": conclusion}}


def constant(name, typ):
    return {"name": name, "type": typ}


# A chain as contrib/concept's Command_Test.thy has it, under names HOL does not use
IN_CARRIER = ("x ∈ carrier", "y ∈ carrier")
CMONOID = declared("cmonoid", "A carrier with a closed multiplication and a one",
                   components=[constant("carrier", "'a set"),
                               {**constant("mult", "'a ⇒ 'a ⇒ 'a"),
                                "syntax": {"form": "infixl", "symbol": "⊙", "priority": 70}},
                               constant("one", "'a")],
                   assumes=[axiom("closed", "mult x y ∈ carrier", "Multiplying stays in the carrier", ("x", "y"),
                                  IN_CARRIER)])
CGROUP = declared("cgroup", "A monoid with an inverse", parent="'a cmonoid", components=[constant("inv", "'a ⇒ 'a")],
                  assumes=[axiom("l_inv", "mult (inv x) x = one", "The inverse on the left gives one", ("x",),
                                 IN_CARRIER[:1])])
CORDER = declared("corder", "A carrier with a reflexive relation",
                  components=[constant("carrier", "'a set"), constant("le", "'a ⇒ 'a ⇒ bool")],
                  assumes=[axiom("refl", "le x x", "Every element is related to itself", ("x",), IN_CARRIER[:1])])
CORDERED_GROUP = declared(
    "cordered_group", "A group with an order that its multiplication respects", parent="'a cgroup",
    components=[{"name": "ord", "concept": "'a corder", "where": [{"component": "carrier", "term": "carrier"}]},
                constant("bound", "'a")],
    assumes=[axiom("mono", "corder.le ord (mult x z) (mult y z)", "Multiplying on the right keeps the order",
                   ("x", "y", "z"), ("corder.le ord x y",))])
CCOMM_GROUP = declared(
    "ccomm_group", "A group whose multiplication commutes", parent="'a cgroup", defining_type=False,
    assumes=[axiom("comm", "mult x y = mult y x", "Multiplication commutes", ("x", "y"), IN_CARRIER)],
    children=[lemma("swap", "mult y x = mult x y", "Multiplication commutes the other way",
                    for_any=({"name": "x"}, {"name": "y"}), premises=tuple({"term": p} for p in IN_CARRIER))])
CGROUP2 = declared("cgroup2", "A group with a type of its own", parent="cgroup",                # bare (§2)
                   assumes=[axiom("inv_closed", "?i ∈ carrier", "The inverse stays in the carrier", ("x",),
                                  IN_CARRIER[:1])])
CGROUP2["assumes"][0]["statement"]["abbrevs"] = [{"name": "?i", "term": "inv x"}]     # the clause's `where` (§5)
# A lemma with a premise of the second form (THEOREM.md §2): `G` the implicit structure of its statement
G_CLOSED = lemma("g_closed", "mult x y ∈ carrier", "Multiplying in a group stays in its carrier",
                 for_any=({"name": "G"}, {"name": "x"}, {"name": "y"}),
                 premises=({"structure": "G", "concept": "'a cgroup", "use_syntax": True}, *({"term": p} for p in IN_CARRIER)))
G_CLOSED["statement"]["abbrevs"] = [{"name": "?p", "term": "mult x y"}]                # the `abbrevs` element
G_CLOSED["statement"]["conclusion"] = "?p ∈ carrier"
# One whose structure is not marked: every symbol written with the structure's subscript
G_PLAIN = lemma("g_plain", "x ⊙⇘G⇙ y ∈ carrier⇘G⇙", "Multiplying in a group stays in its carrier",
                for_any=({"name": "G"}, {"name": "x"}, {"name": "y"}),
                premises=({"structure": "G", "concept": "'a cgroup", "use_syntax": False},
                          {"term": "x ∈ carrier⇘G⇙"}, {"term": "y ∈ carrier⇘G⇙"}))


@pytest.mark.isabelle(deadline=900)
async def test_concepts_are_declared_with_their_notices_and_the_file_is_read_back(std_conversation, std_harness,
                                                                                tmp_path):
    """§6 through `TAT.Concept.open` and `.close`: a chain of concepts, each
    `Ready` at both ends, every conclusion bare and no attribute added; the
    notices of a type of its own, of a reused one and of one made by
    `(no_type_reuse)`; a lemma in a reused type's block admitted, and
    after the concepts one with a marked premise of the second form and
    abbreviations and one with an unmarked one; an axiom's abbreviations
    as its clause's `where`; a bare `parent` applied and corrected; the
    file written as §5 has it and read back whole by Isabelle."""
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_C") | {"children": [
                CMONOID, CGROUP, CORDER, CORDERED_GROUP, CCOMM_GROUP, CGROUP2, G_CLOSED, G_PLAIN]})]})
        text = text_of(result)
        assert not result.is_error and "Error:" not in text, text
    ((t,),) = (s.sub_nodes for s in forest.sub_nodes)
    *concepts, g_closed, g_plain = t.sub_nodes
    assert g_closed._status == M.READY_CLEAN, g_closed._status
    assert g_plain._status == M.READY_CLEAN, g_plain._status
    for node in concepts:
        assert isinstance(node, Concept) and isinstance(node.evaluation_status_beginning, M.Ready), node.name
        assert node.evaluation_status_ending == M.READY_CLEAN, (node.name, node.evaluation_status_ending)
        assert node.parenthesised_conclusions == (False,) * len(node.assumes), node.name
        assert node.rule_attributes == (None,) * len(node.assumes), node.name
    cmonoid, _, _, cordered_group, ccomm_group, cgroup2 = concepts

    def notice(node):
        (message,) = node.evaluation_status_beginning.messages
        return message.unicode.splitlines()

    assert notice(cmonoid) == [
        "Defined type `'a cmonoid` and predicate `cmonoid :: 'a cmonoid ⇒ bool`.",
        "Defined constants:",
        "  cmonoid.carrier :: \"'a cmonoid ⇒ 'a set\" (\"carrier⇘𝒮⇙\")",
        "  cmonoid.mult :: \"'a cmonoid ⇒ 'a ⇒ 'a ⇒ 'a\" (infixl \"⊙⇘𝒮⇙\" 70)",
        "  cmonoid.one :: \"'a cmonoid ⇒ 'a\" (\"one⇘𝒮⇙\")"]
    assert notice(cordered_group) == [
        "Defined type `'a cordered_group` and predicate `cordered_group :: 'a cordered_group ⇒ bool`.",
        "Defined constants:",
        "  cordered_group.cgroup :: \"'a cordered_group ⇒ 'a cgroup\"",
        "  cordered_group.cmonoid :: \"'a cordered_group ⇒ 'a cmonoid\"",
        "  cordered_group.ord :: \"'a cordered_group ⇒ 'a corder\" (\"ord⇘𝒮⇙\")",
        "  cordered_group.bound :: \"'a cordered_group ⇒ 'a\" (\"bound⇘𝒮⇙\")"]
    assert notice(ccomm_group) == [
        "Reused type `'a cgroup`, abbreviated as `'a ccomm_group`, and defined predicate"
        " `ccomm_group :: 'a cgroup ⇒ bool`."]
    assert cgroup2.parent_concept.unicode == "'a cgroup"                       # the bare parent corrected (§6)
    assert notice(cgroup2) == [
        "Defined type `'a cgroup2` and predicate `cgroup2 :: 'a cgroup2 ⇒ bool`.",
        "Defined constants:",
        "  cgroup2.cgroup :: \"'a cgroup2 ⇒ 'a cgroup\"",
        "  cgroup2.cmonoid :: \"'a cgroup2 ⇒ 'a cmonoid\""]
    (swap,) = ccomm_group.sub_nodes
    assert swap._status == M.READY_CLEAN, swap._status
    file = C.render(forest).files[C.Path("TAT_Suite/TAT_Std_C.thy")]
    assert "\nconcept 'a ccomm_group = \"'a cgroup\"\n" in file
    assert "\nconcept (no_type_reuse) 'a cgroup2 = \"'a cgroup\"\n" in file
    assert "\"cgroup (G :: 'a cgroup)\" (structure)" in file
    assert '  abbrevs ?p = "mult x y"\n' in file and ' for x where ?i = "inv x"\n' in file
    assert '  assumes cgroup_G: "cgroup (G :: \'a cgroup)" and "x \\<in> carrier\\<^bsub>G\\<^esub>"' in file  # g_plain: no mark
    assert "(infixl " in file                                     # `mult`'s annotation
    await read_back(std_harness, file, tmp_path)


# Axioms with marks (§5, §6): relations of the concept's own registered for the simplifier (ATTRIBUTE_PLAN.md D20)
CSETOID = declared(
    "csetoid", "A carrier with equivalences and an action that respects one",
    components=[constant("eq", "'a ⇒ 'a ⇒ bool"), constant("eqm", "nat ⇒ 'a ⇒ 'a ⇒ bool"), constant("act", "'a ⇒ 'a"),
                constant("pt", "'a")],
    assumes=[{**axiom("eq_equiv", "equivp eq", "eq is an equivalence"), "attributes": {"cong_rule": "eq"}},
             {**axiom("act_cong", "eq (act x) (act y)", "The action respects eq", ("x", "y"), ("eq x y",)),
              "attributes": {"cong_rule": "eq"}},
             {**axiom("act_pt", "act pt = pt", "The action fixes pt"), "attributes": {"simp": True}},
             {**axiom("eqm_equiv", "∀p. equivp (eqm p)", "Every eqm p is an equivalence"),
              "attributes": {"cong_rule": "eqm p"}}])
CBAD = declared("cbad", "A relation marked that its axiom does not state",
                components=[constant("eq", "'a ⇒ 'a ⇒ bool"), constant("eq2", "'a ⇒ 'a ⇒ bool")],
                assumes=[{**axiom("eq_equiv", "equivp eq", "eq is an equivalence"), "attributes": {"cong_rule": "eq2"}}])
BAD_RELATION = ['This fact is about the relation "eq⇘𝒮⇙", not about the relation "eq2⇘𝒮⇙":\nequivp eq⇘𝒮⇙']


@pytest.mark.isabelle(deadline=900)
async def test_an_axiom_s_marks_are_declared_and_the_file_is_read_back(std_conversation, std_harness, tmp_path):
    """§5, §6 through `TAT.Concept.open`: an axiom marked `simp`, three
    marked `cong_rule`, the texts `rule_attributes` records — `rule_format`
    first where the axiom states `∀` —, the file written as §5 has it and
    read back whole by Isabelle; a relation that is not the axiom's refused
    with Isabelle's message, no records."""
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_CM") | {"children": [CSETOID]},
                                      ts.theory("TAT_Std_CR") | {"children": [CBAD]})]})
        text = text_of(result)
        assert not result.is_error and text.count("Error:") == 1, text
    (s,) = forest.sub_nodes
    (marked,), (bad,) = (t.sub_nodes for t in s.sub_nodes)
    assert isinstance(marked.evaluation_status_beginning, M.Ready), marked.evaluation_status_beginning
    assert marked.rule_attributes == ('simplifier_relation "eq"', 'cong "eq"', None,
                                      'rule_format, simplifier_relation "eqm p"')
    assert isinstance(bad.evaluation_status_beginning, M.CannotEvaluate), bad.evaluation_status_beginning
    assert [m.unicode for m in bad.evaluation_status_beginning.messages] == BAD_RELATION
    assert bad.rule_attributes is None
    file = C.render(forest).files[C.Path("TAT_Suite/TAT_Std_CM.thy")]
    for head in ('  + assumes eq_equiv [simplifier_relation "eq"]: ', '  + assumes act_cong [cong "eq"]: ',
                 "  + assumes act_pt [simp]: ", '  + assumes eqm_equiv [rule_format, simplifier_relation "eqm p"]: '):
        assert head in file, file
    await read_back(std_harness, file, tmp_path)


def unmarked_axiom(name, conclusion, concept, variables=({"name": "H"},)):
    """An axiom on `H` whose premise of the second form does not set `use_syntax`."""
    return {"name": name, "statement": {"english": "An axiom on another structure", "for_any": list(variables),
                                        "premises": [{"structure": "H", "concept": concept, "use_syntax": False}],
                                        "conclusion": conclusion}}


@pytest.mark.isabelle(deadline=600)
async def test_an_axiom_tells_what_no_structure_reads(std_conversation):
    """§6, THEOREM.md §6's messages on what no structure reads, for an axiom
    whose premise on another structure does not set `use_syntax`: after
    step 4's undeclared-variable message, a name read as a free variable;
    first in the `Ready`, a symbol read as Isabelle's own; in a component's
    `where` term, the subscript, its structure bound there."""
    [named] = [line for line in fenced_lines(DOCS / "node_classes" / "THEOREM.md", "6.")
               if line.startswith("In the field `statement`, `*` is not read as `G`'s.")]
    [subscript] = [line for line in fenced_lines(DOCS / "node_classes" / "THEOREM.md", "6.")
                   if line.startswith("In the field `components[1].where[0].term`, `*` is")]
    [_, variables, _] = fenced_blocks(CO, "6.")[:3]
    emon = declared("emon", "A carrier with a multiplication",
                    components=[constant("carrier", "'a set"),
                                {**constant("mult", "'a ⇒ 'a ⇒ 'a"),
                                 "syntax": {"form": "infixl", "symbol": "*", "priority": 70}}])
    point = [constant("pt", "'a")]
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_CD") | {"children": [
                emon, declared("cd", "A point outside", components=point,
                               assumes=[unmarked_axiom("inn", "pt ∈ carrier", "'a emon")])]},
                ts.theory("TAT_Std_CE") | {"children": [
                    emon, declared("ce", "A point beside squares", components=point,
                                   assumes=[unmarked_axiom("sq", "x * x = x * x", "int emon",
                                                           ({"name": "H"}, {"name": "x", "type": "int"}))])]},
                ts.theory("TAT_Std_CF") | {"children": [
                    emon, {**CORDER, "name": "forder"},
                    declared("cf", "A point and an order on everything", components=[
                        *point, {"name": "ord", "concept": "'a forder", "where": [{
                            "component": "carrier",
                            "term": "{x. ∀H::int emon. emon H ⟶ (1::int) * 1 = 1}"}]}])]},
                ts.theory("TAT_Std_CG") | {"children": [
                    emon, declared("cg", "A point with an abbreviation", components=point) | {
                        "abbrevs": [{"name": "?q", "term": "∀H::int emon. emon H ⟶ (1::int) * 1 = 1"}]}]})]})
        assert not result.is_error, text_of(result)
    (s,) = forest.sub_nodes
    cd, ce, cf, cg = (t.sub_nodes[-1] for t in s.sub_nodes)
    on_h = (named.replace("`statement`", "`assumes[0].statement`").replace("`G`", "`H`").replace("group G", "emon H")
            .replace('"G"', '"H"'))
    assert isinstance(cd.evaluation_status_beginning, M.CannotEvaluate)
    assert [m.unicode for m in cd.evaluation_status_beginning.messages] == [
        variables[0].replace("`m`", "`carrier`").replace("`pos`", "`inn`"),
        on_h.replace("`*`", "`carrier`").replace("'a group", "'a emon")]
    assert isinstance(ce.evaluation_status_beginning, M.Ready), ce.evaluation_status_beginning
    assert [m.unicode for m in ce.evaluation_status_beginning.messages][0] == on_h.replace("'a group", "int emon")
    assert isinstance(cf.evaluation_status_beginning, M.Ready), cf.evaluation_status_beginning
    assert [m.unicode for m in cf.evaluation_status_beginning.messages][0] == (subscript.replace("G", "H")
                                                                              .replace("group", "emon"))
    assert isinstance(cg.evaluation_status_beginning, M.Ready), cg.evaluation_status_beginning
    assert [m.unicode for m in cg.evaluation_status_beginning.messages][0] == (
        subscript.replace("components[1].where[0].term", "abbrevs[0].term").replace("G", "H").replace("group", "emon"))


@pytest.mark.isabelle(deadline=600)
async def test_the_concept_s_own_abbreviations_hold_in_its_axioms_and_its_block(std_conversation, std_harness,
                                                                                 tmp_path):
    """§2, §5: the concept's own abbreviations hold in every axiom, in the
    block and in the block reopened; an axiom's own abbreviation of the
    same name holds in that axiom instead; the file reads back."""
    cabbrev = declared(
        "cabbrev", "A monoid with an abbreviation", parent="'a cmonoid",
        assumes=[axiom("one_in", "?o ∈ carrier", "One is in the carrier"),
                 axiom("square_in", "?o ∈ carrier", "A square is in the carrier", ("x",), IN_CARRIER[:1])],
        children=[lemma("one_in_again", "?o ∈ carrier", "One is in the carrier, again", for_any=(), premises=())])
    cabbrev["abbrevs"] = [{"name": "?o", "term": "one"}]
    cabbrev["assumes"][1]["statement"]["abbrevs"] = [{"name": "?o", "term": "mult x x"}]
    reopened = {"kind": "concept_context", "target": "cabbrev", "children": [
        lemma("one_in_reopened", "?o ∈ carrier", "One is in the carrier, reopened", for_any=(), premises=())]}
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_CH") | {"children": [
                CMONOID, cabbrev, reopened]})]})
        assert not result.is_error, text_of(result)
    (s,) = forest.sub_nodes
    (t,) = s.sub_nodes
    _, c, r = t.sub_nodes
    assert isinstance(c.evaluation_status_beginning, M.Ready), c.evaluation_status_beginning
    assert isinstance(r.evaluation_status_beginning, M.Ready), r.evaluation_status_beginning
    for lemma_ in (*c.sub_nodes, *r.sub_nodes):
        assert not isinstance(lemma_._status, M.CannotEvaluate), lemma_._status
    file = C.render(forest).files[C.Path("TAT_Suite/TAT_Std_CH.thy")]
    assert "\n  + abbrevs ?o = one\n" in file and ' for x where ?o = "mult x x"\n' in file
    await read_back(std_harness, file, tmp_path)


@pytest.mark.isabelle(deadline=600)
async def test_a_declaration_the_package_refuses_rewords_its_text_on_an_unmarked_structure(std_conversation):
    """§6 step 7: the package's two lines on a structure a refused term
    uses unmarked become THEOREM.md §6's sentence after Isabelle's message, by
    the first rule that applies: a premise on it — the axiom's statement,
    `assumes` for premises in two axioms, the concept `...` where they
    differ —; a `for_any` variable of its name — `assumes`, `...` —;
    otherwise the subscript with no field — a structure bound in an axiom or
    in `abbrevs`; the block has the text off again."""
    sentences = [line for line in fenced_lines(CO, "6.") if "`H`'s" in line]
    [one, several, unknown, subscript, subscript_two] = sentences
    two_keys = one.replace("`*` is not", "`*` and `carrier` are not")
    emon = declared("emon", "A carrier with a multiplication",
                    components=[constant("carrier", "'a set"),
                                {**constant("mult", "'a ⇒ 'a ⇒ 'a"),
                                 "syntax": {"form": "infixl", "symbol": "*", "priority": 70}}])
    point = [constant("pt", "'a")]
    on_b = ({"name": "H"}, {"name": "x", "type": "'b"}, {"name": "y", "type": "'b"})
    commutes = unmarked_axiom("comm", "x * y = y * x", "'b emon", on_b)
    as_term = {"name": "comm", "statement": {"english": "An axiom on another structure", "for_any": list(on_b),
                                             "premises": [{"term": "emon (H::'b emon)"}],
                                             "conclusion": "x * y = y * x"}}
    def bound(name, conclusion):
        return {"name": name, "statement": {"english": "An axiom on a bound structure",
                                            "for_any": [{"name": "x", "type": "'b"}, {"name": "y", "type": "'b"}],
                                            "conclusion": f"∀H::'b emon. emon H ⟶ {conclusion}"}}
    in_block = lemma("comm_in_block", "x * y = y * x", "A lemma on another structure", for_any=on_b,
                     premises=({"structure": "H", "concept": "'b emon", "use_syntax": False},))
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_CJ") | {"children": [
                emon, declared("epoint", "A point", components=point),
                declared("cj", "A point", components=point, assumes=[commutes]),
                declared("ck", "A point twice", components=point, assumes=[commutes, {**commutes, "name": "again"}]),
                declared("cl", "A point, the fact a term", components=point, assumes=[as_term]),
                declared("cn", "A point, two keys", components=point,
                         assumes=[unmarked_axiom("closed", "x * y ∈ carrier", "'b emon", on_b)]),
                declared("co", "A point, two concepts", components=point,
                         assumes=[commutes, unmarked_axiom("other", "True", "'b epoint")]),
                declared("cq", "A point, a bound structure", components=point,
                         assumes=[bound("comm", "x * y = y * x")]),
                declared("cr", "A point, a bound structure, two keys", components=point,
                         assumes=[bound("closed", "x * y ∈ carrier")]),
                declared("cs", "A point, a bound structure in abbrevs", components=point)
                | {"abbrevs": [{"name": "?q", "term": "∀H::'a emon. ∀x::'a. emon H ⟶ x * x = x"}]},
                declared("cm", "A point with a lemma", components=point, children=[in_block])]})]})
        assert not result.is_error, text_of(result)
    (s,) = forest.sub_nodes
    (t,) = s.sub_nodes
    _, _, cj, ck, cl, cn, co, cq, cr, cs, cm = t.sub_nodes
    for node, sentence in ((cj, one), (ck, several), (cn, two_keys), (cl, unknown), (co, unknown),
                           (cq, subscript), (cr, subscript_two), (cs, subscript)):
        assert isinstance(node.evaluation_status_beginning, M.CannotEvaluate), node.evaluation_status_beginning
        messages = [m.unicode for m in node.evaluation_status_beginning.messages]
        assert len(messages) > 1 and messages[-1] == sentence, messages
        assert not any(text in m for m in messages for text in ('The structure "', "please write", "⟦structure⟧")), \
            messages
    assert isinstance(cm.evaluation_status_beginning, M.Ready), cm.evaluation_status_beginning
    (refused,) = cm.sub_nodes
    assert isinstance(refused._status, M.CannotEvaluate), refused._status
    assert not any('The structure "' in m.unicode for m in refused._status.messages), refused._status.messages


@pytest.mark.isabelle(deadline=600)
async def test_the_evaluation_refuses_as_section_6_says(std_conversation):
    """§6's sentences, one theory per refusal: an undeclared variable in one
    axiom, in two, three of them with an unused one after them; a constant
    of a concept's type and a structure of another type, before the
    declaration; `defining_type` false where a structure's `where` leaves
    a component unspecified; a concept fact inside a conjunction, refused
    in strict mode; an axiom's premise whose `concept` is not a concept,
    before the declaration; a bare `parent` whose concept takes fewer type
    arguments than the concept declares, read as written and refused by
    Isabelle, and one whose concept takes none beside a type parameter no
    component uses, before the declaration.
    Each an obstacle with no records, the ending
    `Ready` by the copy; no such theory written."""
    [_, variables, own] = fenced_blocks(CO, "6.")[:3]
    unused = "The field `assumes[1].statement.for_any` declares `z`, but it is not used."
    carrier = [constant("carrier", "'a set")]
    pos = axiom("pos", "m ∈ carrier", "Something is in the carrier")
    refusals = {
        "TAT_Std_CU": ([declared("cu", "One undeclared", components=carrier, assumes=[pos])], [variables[0]]),
        "TAT_Std_CV": ([declared("cv", "One undeclared in two axioms", components=carrier,
                                 assumes=[pos, axiom("comm", "m ∈ carrier ∨ m ∉ carrier", "It is or it is not")])],
                       [variables[1]]),
        "TAT_Std_CW": ([declared("cw", "Three undeclared and one unused", components=carrier,
                                 assumes=[pos, axiom("comm", "x ∈ carrier ∧ y ∈ carrier ∧ m ∈ carrier",
                                                     "All three are in the carrier", ("z",))])],
                       [variables[2], unused]),
        "TAT_Std_CX": ([{**CORDER, "name": "xorder"},
                        declared("cx", "Components of the wrong kind",
                                 components=[constant("o", "'a xorder"), {"name": "s", "concept": "'a set"}])],
                       [own[0].replace("'a order", "'a xorder"), own[1]]),
        "TAT_Std_CS": ([{**CMONOID, "name": "smonoid"},
                        declared("cs", "A monoid, its fact inside a conjunction", parent="'a smonoid",
                                 defining_type=False,
                                 assumes=[axiom("both", "smonoid \\<S> ∧ one ∈ carrier", "It is a monoid with one")])],
                       ["The concept fact \"smonoid 𝒮\" must be an assumption of its own, but in assumption \"both\""
                        " it appears inside a conjunction"]),
        "TAT_Std_CY": ([CMONOID, CGROUP, CORDER,
                        declared("cy", "A group with an order on it", parent="'a cgroup", defining_type=False,
                                 components=[{"name": "add", "concept": "'a corder"}])], [own[2]]),
        "TAT_Std_CP": ([declared("cp", "An axiom's premise on a type that is no concept", components=carrier,
                                 assumes=[{"name": "lst", "statement": {
                                     "english": "A list premise", "for_any": [{"name": "L"}],
                                     "premises": [{"structure": "L", "concept": "'a list", "use_syntax": False}],
                                     "conclusion": "carrier = carrier"}}])], [own[3]]),
        "TAT_Std_CB": ([{**CMONOID, "name": "bmonoid"},
                        {**declared("cb", "A monoid with a map to another type", parent="bmonoid",
                                    components=[constant("f", "'a ⇒ 'b")]),
                         "type_parameters": [{"name": "'a"}, {"name": "'b"}]}],
                       ['Bad number of arguments for type constructor: "TAT_Std_CB.bmonoid"']),
        "TAT_Std_CN": ([{"kind": "concept", "english": "A point", "name": "npoint", "defining_type": True,
                         "components": [constant("pt", "nat")]},
                        declared("cn", "A point with a type parameter it does not use", parent="npoint")],
                       ["The field `type_parameters[0]` declares `'a`, but it is not used."])}
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", *(ts.theory(name) | {"children": children}
                                                     for name, (children, _) in refusals.items()))]})
        text = text_of(result)
        assert not result.is_error and text.count("Error:") == len(refusals), text
    (s,) = forest.sub_nodes
    for t, (_, messages) in zip(s.sub_nodes, refusals.values()):
        node = t.sub_nodes[-1]
        assert isinstance(node.evaluation_status_beginning, M.CannotEvaluate), node.name
        assert [m.unicode for m in node.evaluation_status_beginning.messages] == messages, node.name
        assert node.parenthesised_conclusions is None and node.rule_attributes is None, node.name
        assert node.evaluation_status_ending == M.READY_CLEAN, node.name
        assert not await node.operation_slots(M.Operation_Name.BEGINNING)[1].is_initialized()
    rendered = C.render(forest)
    assert not any(C.Path(f"TAT_Suite/{name}.thy") in rendered.files for name in refusals)


def test_the_field_check_refuses_a_type_holding_an_underscore():
    """§4 (COMMON.md §4): `parent`, before the unused type parameter, a
    component's `type` or `concept`, an axiom's `for_any` type and a
    premise's `concept` holding `_`."""
    f, x = forest()
    e = field_check(f, x, [declared("c", "A concept", parent="_ monoid")])
    assert str(e) == no_dummy_type_refusal("parent")
    e = field_check(f, x, [declared("c", "A concept", components=[constant("carrier", "_ set")])])
    assert e.field == "components[0].type"
    e = field_check(f, x, [declared("c", "A concept", components=[constant("pt", "'a"),
                                                                {"name": "ord", "concept": "_ order"}])])
    assert e.field == "components[1].concept"
    e = field_check(f, x, [declared("c", "A concept", components=[constant("pt", "'a")],
                                    assumes=[axiom("a", "x = x", "An axiom", for_any=("x",)) | {"statement": {
                                        "english": "An axiom", "for_any": [{"name": "x", "type": "_"}],
                                        "conclusion": "x = x"}}])])
    assert e.field == "assumes[0].statement.for_any[0].type"
    e = field_check(f, x, [declared("c", "A concept", components=[constant("pt", "'a")],
                                    assumes=[unmarked_axiom("a", "True", "_ group")])])
    assert e.field == "assumes[0].statement.premises[0].concept"
    inv(f)
