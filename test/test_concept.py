"""`Concept` (node_classes/CONCEPT.md): with no Isabelle, the schema and the
descriptions, `gen` and the field check, the store, the place, the
emitted text, what `recall` prints and the notice of a declaration.
Run: python -m pytest test/test_concept.py
"""

import copy
import io

import jsoncomment

from baselines import DOCS, fenced_blocks, fenced_lines
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode
from isabelle_theory_agent import model as M
from isabelle_theory_agent.exceptions import InvalidName
from isabelle_theory_agent.std import common, concept, statement
from isabelle_theory_agent.std.concept import Concept, Structure_Spec, Where
import stand_ins
import test_session_theory as ts
from std_forest import assert_a_missing_row_is_refused_at_start, field_check, forest, inv, refused, reloaded
from test_descriptions import descriptions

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
    [example, schema, structure_spec] = fenced_blocks(CO, "2.")
    assert jsoncomment.JsonComment().loads("\n".join(example)) == ORDERED_GROUP
    expected = jsoncomment.JsonComment().loads("\n".join(schema).replace(
        '{ ...TYPE_PARAMETER_DEFS, ...CONSTANT_DEFS, ...STRUCTURE_SPEC_DEFS, ...STATEMENT_DEFS, ...MIXFIX_DEFS }', "{}"))
    expected["$defs"] = {**common.TYPE_PARAMETER_DEFS, **common.CONSTANT_DEFS, **concept.STRUCTURE_SPEC_DEFS,
                         **statement.STATEMENT_DEFS, **common.MIXFIX_DEFS}
    assert Concept.construct_schema == expected
    assert jsoncomment.JsonComment().loads("\n".join(structure_spec)) == concept.STRUCTURE_SPEC_DEFS
    shared = [d for defs in (common.TYPE_PARAMETER_DEFS, common.CONSTANT_DEFS, statement.STATEMENT_DEFS,
                             common.MIXFIX_DEFS) for d in descriptions(defs)]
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
                                  (Where(IsaTerm.from_agent("carrier"), IsaTerm.from_agent("carrier⇘𝒮⇙")),))
    assert isinstance(norm, common.Variable_With_Syntax) and norm.type.unicode == "'a ⇒ real"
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
    e = field_check(f, x, [with_(components=[{"name": "ord", "concept": "'a order", "where": [
        {"component": "carrier", "term": "carrier ⟦structure: group G⟧"}]}])])
    assert e.field == "components[0].where[0].term" and str(e).endswith("write the subscript, e.g. `x *⇘G⇙ y`.")
    e = field_check(f, x, [with_(type_parameters=[{"name": "'a"}, {"name": "'b"}])])
    assert e.field == "type_parameters[1]"
    assert field_check(f, x, [ORDERED_GROUP]) is None
    assert field_check(f, x, [with_(defining_type=False, components=[ORDERED_GROUP["components"][0]])]) is None
    assert x.sub_nodes == []


# --- the store (§1) --------------------------------------------------------------

def test_a_stored_concept_is_read_back(tmp_path):
    [before], [after] = reloaded(tmp_path / "TAT.sqlite", ORDERED_GROUP)
    fields = ("english", "name", "type_parameters", "parent_concept", "defining_type", "components", "assumes",
              "parenthesised_conclusions", "rule_attributes")
    assert [getattr(after, k) for k in fields] == [getattr(before, k) for k in fields]
    assert after.parenthesised_conclusions is None and after.rule_attributes is None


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
    assert c.declaration_wire()[:4] == (False, [("'a", None)], "ordered_group", "'a group")
    nothing = fenced_blocks(CO, "4.")[1][1]
    bare = {k: v for k, v in ORDERED_GROUP.items() if k not in ("parent", "components", "assumes", "type_parameters")}
    (e,) = forest({**bare, "parent": " "})[1].sub_nodes
    assert e.parent_concept is None and str(field_check(*forest(), [{**bare, "parent": " "}])) == nothing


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
    out = io.StringIO()
    c.emit_beginning(0, out)
    c.emit_ending(0, out)
    assert out.getvalue().splitlines() == lines
    assert not c.no_type_reuse()                                        # a constant among the components
    g, y = forest(with_(name="comm_group", parent="'a group", components=[ORDERED_GROUP["components"][0]], assumes=[]))
    (d,) = y.sub_nodes
    y.keywords = frozenset()
    d.parenthesised_conclusions, d.rule_attributes = (), ()
    out = io.StringIO()
    d.emit_beginning(0, out)
    assert out.getvalue().splitlines()[1] == "concept (no_type_reuse) 'a comm_group = \"'a group\""
    c.rule_attributes = ('rule_format, simplifier_relation "eq"',)
    out = io.StringIO()
    c.emit_beginning(0, out)
    assert '  + assumes mono [rule_format, simplifier_relation "eq"]: ' in out.getvalue()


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
                                "premises": [{"structure": "G", "concept": "'a group"},
                                             {"structure": "\\<S>", "concept": "'a ordered_group"},
                                             {"structure": "\\<S>", "concept": "'a order"},
                                             {"term": "x ∈ carrier"}],
                                "conclusion": "P x"})
    assert concept.proposition_text(s, "ordered_group", False, False) == \
        "⟦group (G :: 'a group) ⟦structure⟧; order \\<S>; x ∈ carrier⟧ ⟹ P x"
    assert concept.proposition_text(s, "ordered_group", True, True).startswith("⋀x (G::'a group). ⟦")
    assert concept.proposition_text(s, "ordered_group", True, True).endswith("⟹ (P x)")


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
            assert c.shows_every_field(mode, depth)
        for depth in (2, 3):
            out = io.StringIO()
            assert c.print_fields(1, out, M.RECALL, depth) is False and out.getvalue() == ""
            assert not c.shows_every_field(M.RECALL, depth)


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
