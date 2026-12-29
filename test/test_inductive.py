"""`Inductive` (node_classes/INDUCTIVE.md): with no Isabelle, the schema and
the descriptions (§2, §3), `gen` and the field check (§4), the definition
as the node holds, stores and prints it (§1, §8), the node's name (§9),
the message, the status and the recorded fixed parameters and `monos`
(§6), the texts, the mark, the jobs and the carry (§4, §7), the emitted
text (§5); on a raw ML process, the detection of the fixed parameters and
the monotonicity facts (§6); through the std harness, the evaluation
(§6), `recall` (§8), the rendered file (§5), the
products of the definition a proof cites, and the lemmas recorded,
constructed, checked and emitted (§5–§7).
Run: python -m pytest test/test_inductive.py
"""

import io
import json
import re
from dataclasses import replace

import jsoncomment
import pytest

import stand_ins
import test_model as tm
import test_session_theory as ts
from baselines import DOCS, fenced_blocks, fenced_lines, no_dummy_type_refusal
from harness import text_of
from Isabelle_RPC_Host import rpc
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode
from IsaMini.AoA.model import Role_Major, Role_Worker
from IsaMini.AoA.task import TASK_REGISTRY
from isabelle_theory_agent import compile as C, edit, model as M
from isabelle_theory_agent.configuration import Configuration
from isabelle_theory_agent.exceptions import InvalidField, InvalidName, RawASTError, ordinal
from isabelle_theory_agent.jobs import NOT_STARTED, PASSED, RUNNING, Failed, Succeeded
from isabelle_theory_agent.std import common, inductive, statement
from isabelle_theory_agent.std.common import Proof_Check, Proof_Job, Variable_With_Syntax
from isabelle_theory_agent.std.inductive import Inductive, Inductive_Rule, Mono_Lemma, Monos
from isabelle_theory_agent.std.statement import Premise, Statement, Variable
from isabelle_theory_agent.store import Forest_Store
from ml_process import AFTER, ROOT, ml_process, ml_string, read_back
from std_forest import (
    HASH, KINDS, assert_a_missing_row_is_refused_at_start, assert_goal_hashes_stored, field_check, forest, insert, inv,
    refused, reloaded)
from test_descriptions import descriptions
from test_model import locked, run
from test_session_theory import Forest_Under_Test, session, theory, tree_output
from test_theorem import BAD, INVALID, lemma, with_proof

table = ts.table                    # the fake state slot table and the fake wire, per test
DI = DOCS / "node_classes" / "INDUCTIVE.md"
STAR, GEN = (json.loads("\n".join(b)) for b in fenced_blocks(DI, "2.")[:2])          # §2's examples
STAR_T = "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool"


def rule(name, conclusion, english="A rule", premises=(), for_any=(), abbrevs=()):
    """A rule of the construct: a premise a term or, as a dict, as given; a
    `for_any` variable a name or as given; an abbreviation a pair."""
    return {"name": name, "statement": {
        "english": english, "conclusion": conclusion,
        **({"premises": [{"term": p} if isinstance(p, str) else p for p in premises]} if premises else {}),
        **({"for_any": [{"name": v} if isinstance(v, str) else v for v in for_any]} if for_any else {}),
        **({"abbrevs": [{"name": n, "term": t} for n, t in abbrevs]} if abbrevs else {})}}


def definition(*rules, constants=({"name": "star", "type": STAR_T},), english="A definition", kind="inductive"):
    return {"kind": kind, "english": english, "constants": list(constants), "inductive_rules": list(rules)}


# §5's node whose rule has an abbreviation
PATH = definition(rule("single", "path E [x]", english="A single vertex is a path", for_any=("E", "x")),
                  rule("cons", "path E (x # ?p)", english="An edge followed by a path is a path",
                       premises=("(x, hd ?p) ∈ E", "path E ?p"), for_any=("E", "x", "y", "ys"), abbrevs=(("?p", "y # ys"),)),
                  constants=({"name": "path", "type": "('a × 'a) set ⇒ 'a list ⇒ bool"},),
                  english="The non-empty paths along the edges E")

# §8's node drawing the notice of an optimization, `r` last
STAR_LAST = definition(rule("refl", "star x x r", english="Every element reaches itself", for_any=("r", "x")),
                       rule("step", "star x z r", english="A step of r followed by a path is a path",
                            premises=("r x y", "star y z r"), for_any=("r", "x", "y", "z")),
                       constants=({"name": "star", "type": "'a ⇒ 'a ⇒ ('a ⇒ 'a ⇒ bool) ⇒ bool"},),
                       english="The reflexive transitive closure of a relation r")
EVEN_ODD = definition(rule("zero", "even 0"), rule("even_suc", "even (Suc n)", premises=("odd n",), for_any=("n",)),
                      rule("odd_suc", "odd (Suc n)", premises=("even n",), for_any=("n",)),
                      constants=({"name": "even", "type": "nat ⇒ bool"}, {"name": "odd", "type": "nat ⇒ bool"}),
                      english="Even and odd naturals")
GROUP_G = {"structure": "G", "concept": "'a group", "use_syntax": True}       # premises of the second form, marked
ORDER_H = {"structure": "H", "concept": "'b group", "use_syntax": True}

# §8's node whose rules Isabelle refuses
REFUSED_CONCLUSION = definition(
    rule("refl", "star r x x", english="Every element reaches itself", for_any=("r", "x")),
    rule("step", "r x z", english="A step of r followed by a path is a path", premises=("r x y", "star r y z"),
         for_any=("r", "x", "y", "z")), english=STAR["english"])

# §5's lemma, as the evaluation prints it (measured)
MYORF_LEMMA = Mono_Lemma(
    IsaTerm.from_agent("ev_mono_"), IsaTerm.from_agent("⟦P1 ≤ Q1; P2 ≤ Q2⟧ ⟹ myorf P1 P2 ≤ myorf Q1 Q2"),
    tuple(Variable(IsaTerm.from_agent(v), IsaTerm.from_agent("bool")) for v in ("P1", "Q1", "P2", "Q2")),
    IsaTerm.from_agent("myorf"), (0, 1), None)
NO_MONOS = [[], []]                 # the empty set on the wire


def renamed(raw, name):
    """The construct with its predicate `star` named `name`."""
    return json.loads(json.dumps(raw, ensure_ascii=False).replace("star", name))


def fields(node, mode, depth) -> tuple[bool, list[str]]:
    """`print_fields` as the rendering calls it for a node at the top, one
    level in: its answer and its lines."""
    out = io.StringIO()
    answer = node.print_fields(1, out, mode, depth)
    return answer, out.getvalue().splitlines()


def emitted(node) -> list[str]:
    """In `unicode` (§5); the file's `\\<name>` form is the compile's conversion (COMPILATION §2)."""
    out = tree_output(node)
    assert node.emit(1, out) == 1
    assert "\\<" not in out.getvalue()
    return [line[2:] for line in out.getvalue().splitlines()]


def term(text):
    return IsaTerm.from_agent(text)


# --- the schema and the descriptions (§2, §3) ------------------------------

def test_the_schema_and_the_descriptions_are_the_documents():
    [_, _, schema] = fenced_blocks(DI, "2.")
    text = "\n".join(line for line in schema if not line.lstrip().startswith("..."))    # the spreads
    expected = jsoncomment.JsonComment().loads(text)
    expected["$defs"] = {**expected["$defs"], **common.CONSTANT_DEFS, **statement.STATEMENT_DEFS, **common.MIXFIX_DEFS}
    assert Inductive.construct_schema == expected
    assert list(inductive.KINDS) == ["inductive", "coinductive"]
    shared = descriptions(common.CONSTANT_DEFS) + descriptions(statement.STATEMENT_DEFS) + descriptions(common.MIXFIX_DEFS)
    assert sorted(descriptions(Inductive.construct_schema)) == sorted(fenced_lines(DI, "3.") + shared)
    assert STAR["constants"] == [{"name": "star", "type": STAR_T}] and [r["name"] for r in STAR["inductive_rules"]] == [
        "refl", "step"]


# --- `gen` and the field check (§2, §4, §9) ------------------------------------

def test_gen_keeps_the_definition_normalised_as_isaterms_and_names_the_node():
    f, x = forest(definition(rule(" refl ", " star  r\n x x ", english=" Every element\n reaches  itself"),
                             rule("step", "star r x z", premises=({"name": "h", "term": " r x\ny "}, "star r y z"),
                                  for_any=({"name": " x ", "type": " 'a\n"}, {"name": "y", "type": ""})),
                             english=" The reflexive\n transitive closure ",
                             constants=({"name": "star", "type": " ('a ⇒ 'a ⇒ bool) ⇒\n'a ⇒ 'a ⇒ bool "},)))
    (p,) = x.sub_nodes
    assert isinstance(p, Inductive) and p.kind == "inductive" and p.name == "star" and f.id_of(p) == "inductive_star"
    assert p.english == "The reflexive transitive closure"
    assert p.constants == (Variable_With_Syntax(term("star"), term(STAR_T), None),)
    refl, step = p.inductive_rules
    assert refl == Inductive_Rule(term("refl"), Statement("Every element reaches itself", (), (), term("star r x x")))
    assert step == Inductive_Rule(term("step"), Statement(                              # the premise's name dropped (§2)
        "A rule", (Variable(term("x"), term("'a")), Variable(term("y"), None)),
        (Premise(None, term("r x y")), Premise(None, term("star r y z"))), term("star r x z")))
    assert p.fixed_parameters is None and p.monos is None and p.message()[4] is None   # nothing recorded (§1, §6)
    assert p.subscript_syntaxes is None
    (q, c) = insert(f, x, 1, [EVEN_ODD, EVEN_ODD | {"kind": "coinductive", "constants": [{"name": "ev", "type": "nat ⇒ bool"},
                                                                     {"name": "od", "type": "nat ⇒ bool"}]}])
    assert q.name == "even_and_odd" and f.id_of(q) == "inductive_even_and_odd"
    assert c.kind == "coinductive" and f.id_of(c) == "coinductive_ev_and_od"
    inv(f)


def test_gen_refuses_only_a_constant_name_outside_the_grammar():
    """§4: `gen` refuses only a constant's name outside the id grammar,
    by `constants_of`; what the field check judges is accepted; a missing
    field, a recorded field authored, an empty list, by the framework."""
    f, x = forest()
    for name in ("my-star", "star_", "1st", ""):
        e = refused(f, x, [definition(rule("refl", "star r x x"), constants=({"name": name, "type": STAR_T},))], InvalidName)
        assert (e.name, e.grammar) == (name, "constant name")
    (p,) = insert(f, x, 0, [definition(rule("1 bad", "star r x x", for_any=({"name": "x_"}, {"name": "x_"})),
                                       rule("1 bad", "star r x x"), constants=({"name": "star", "type": STAR_T}, {"name": "star", "type": STAR_T}))])
    assert [r.name.unicode for r in p.inductive_rules] == ["1 bad", "1 bad"]
    run(locked(f, edit.delete(p)))
    for raw in ({k: v for k, v in STAR.items() if k != "english"}, STAR | {"fixed_parameters": ["r"]},
                STAR | {"constants": []}, STAR | {"inductive_rules": []},
                STAR | {"inductive_rules": [{"name": "refl", "statement": {"conclusion": "star r x x"}}]},   # no `english`
                STAR | {"inductive_rules": [{"name": "refl", "english": "Reflexive", "conclusion": "star r x x"}]},
                STAR | {"inductive_rules": [rule("refl", "star r x x", premises=({"structure": "G"},))]}):
        refused(f, x, [raw], RawASTError)
    assert x.sub_nodes == []
    inv(f)


def test_the_field_check_refuses_as_section_4_says():
    """§4's sentences, THEOREM §4's for a `for_any` variable, each under its
    field, in §4's order."""
    f, x = forest()
    twice, blank, not_identifier, repeated = fenced_blocks(DI, "4.")[0]
    [for_any_sentence, _] = fenced_blocks(DOCS / "node_classes" / "THEOREM.md", "4.")[0]
    cases = [
        (EVEN_ODD | {"constants": [{"name": "even", "type": "nat ⇒ bool"}, {"name": "even", "type": "nat ⇒ bool"}]},
         twice, "constants[1].name"),
        (EVEN_ODD | {"constants": [{"name": "even", "type": ""}, {"name": "odd", "type": "nat ⇒ bool"}]}, blank,
         "constants[0].type"),
        (definition(rule("refl", "star r x x"), rule("1st", "star r x x")), not_identifier, "inductive_rules[1].name"),
        (definition(rule("refl", "star r x x"), rule("refl", "star r x z")), repeated, "inductive_rules[1].name"),
        (definition(rule("refl", "star r x x", for_any=("x_",))),
         for_any_sentence.replace("statement.", "inductive_rules[0].statement."),
         "inductive_rules[0].statement.for_any[0].name"),
        (definition(rule("refl", "star r x x", for_any=("x", "x"))),
         "The field `inductive_rules[0].statement.for_any[1].name` repeats `x`.",
         "inductive_rules[0].statement.for_any[1].name"),
        # the order: the constants before the rule names, the rule names before any statement
        (definition(rule("refl", "star r x x"), rule("1st", "star r x x"), constants=({"name": "star", "type": STAR_T}, {"name": "star", "type": STAR_T})),
         twice.replace("even", "star"), "constants[1].name"),
        (definition(rule("refl", "star r x x", for_any=("x_",)), rule("1st", "star r x x")),
         not_identifier, "inductive_rules[1].name"),
        (definition(rule("refl", "star r x x", premises=(GROUP_G,)), rule("step", "star r x z", for_any=("x_",))),
         for_any_sentence.replace("statement.", "inductive_rules[1].statement."),
         "inductive_rules[1].statement.for_any[0].name")]
    for raw, sentence, field in cases:
        e = field_check(f, x, [raw])
        assert e is not None and str(e) == sentence and e.field == field, (raw, e)
    assert field_check(f, x, [definition(rule("refl_", "star r x x"))]) is None       # a fact's name may end with `_`
    assert field_check(f, x, [STAR]) is None and field_check(f, x, [EVEN_ODD]) is None and field_check(f, x, [GEN]) is None
    assert x.sub_nodes == []
    inv(f)


def test_a_premise_written_as_recall_prints_it_is_read_as_its_second_form():
    """§4 (THEOREM §2): a rule's premise written as `recall` prints a
    premise of the second form setting `use_syntax` is read as that
    premise, marked in `goal_structure()`."""
    f, x = forest(definition(rule("refl", "star r x x"),
                             rule("step", "star r x z", premises=("r x y", "group (G :: 'a group) ⟦structure⟧"))))
    (p,) = x.sub_nodes
    (_, premise) = p.inductive_rules[1].statement.premises
    assert isinstance(premise, statement.Structure_Premise) and premise.use_syntax
    assert p.goal_structure()[1][1][1][1] == ("group (G :: 'a group)", True)
    inv(f)


def test_each_rule_has_its_own_structure_premises():
    """§4: the field check takes rules whose premises of the form
    `{structure, concept}` differ, in number, in order, in place."""
    f, x = forest()
    for premises in ([[GROUP_G], []], [["P", GROUP_G], [GROUP_G]], [[GROUP_G, ORDER_H], [ORDER_H, GROUP_G], ["P"]],
                     [[GROUP_G], [{"structure": "H", "concept": "'a group", "use_syntax": True}]]):
        assert field_check(f, x, [definition(*(rule(f"r{i}", "star r x x", premises=p)
                                               for i, p in enumerate(premises)))]) is None, premises
    inv(f)


# --- the store (§1) ------------------------------------------------------------

def test_the_definition_is_stored_and_read_back_as_it_was(tmp_path):
    """Every field, a premise of the form `{structure, concept}` too, the
    recorded ones `None`, empty or set — `monos` with an equation and a
    lemma —, each loading as itself; a missing row refused at start."""
    path = tmp_path / "TAT.sqlite"
    f, x = forest(STAR, renamed(STAR_LAST, "walk"), EVEN_ODD, GEN, store=Forest_Store(path, ts.stand_ins.log()))
    star, last, even_odd, gen = x.sub_nodes
    star.fixed_parameters, last.fixed_parameters = (term("r"),), ()
    star.monos, last.monos = Monos((term("myor_def"),), (MYORF_LEMMA,)), Monos((), ())
    star.failed_obligation = MYORF_LEMMA.goal()
    star.subscript_syntaxes, even_odd.subscript_syntaxes = (None,), (term("even⇘𝒮⇙"), None)
    with f.store.transaction():
        for n in x.sub_nodes:
            f._store_node(n)
    rows = f.store.fields(star.identity)
    assert "name" not in rows and rows["english"] == STAR["english"] and rows["constants"] == STAR["constants"]
    assert rows["inductive_rules"] == [
        {"name": "refl", "statement": STAR["inductive_rules"][0]["statement"] | {"premises": []}}, STAR["inductive_rules"][1]]
    assert f.store.fields(gen.identity)["inductive_rules"] == GEN["inductive_rules"]
    assert rows["fixed_parameters"] == ["r"] and f.store.fields(last.identity)["fixed_parameters"] == []
    assert f.store.fields(even_odd.identity)["fixed_parameters"] is None
    assert rows["monos"] == {"equations": ["myor_def"], "lemmas": [MYORF_LEMMA.image()]}
    assert rows["failed_obligation"] == MYORF_LEMMA.goal() and f.store.fields(last.identity)["monos"] == {
        "equations": [], "lemmas": []}
    assert f.store.fields(even_odd.identity)["monos"] is None
    assert rows["subscript_syntaxes"] == [None] and f.store.fields(last.identity)["subscript_syntaxes"] is None
    assert f.store.fields(even_odd.identity)["subscript_syntaxes"] == ["even⇘𝒮⇙", None]
    f.store.close()

    def held(n):
        return (n.name, n.kind, n.english, n.constants, n.inductive_rules, n.fixed_parameters, n.monos,
                n.failed_obligation, n.subscript_syntaxes)
    before = [held(n) for n in x.sub_nodes]
    f2 = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
    loaded = f2.sub_nodes[0].sub_nodes[0].sub_nodes
    f2.store.close()
    assert [held(n) for n in loaded] == before and loaded[1].fixed_parameters == () and loaded[2].fixed_parameters is None
    assert loaded[0].monos == Monos((term("myor_def"),), (MYORF_LEMMA,)) and loaded[2].monos is None
    assert_a_missing_row_is_refused_at_start(path, star.identity, ("english", "constants", "inductive_rules",
                                                                   "fixed_parameters", "monos", "failed_obligation",
                                                                   "subscript_syntaxes"))
    assert_goal_hashes_stored(tmp_path / "hashes.sqlite", STAR, [HASH, "fedcba9876543210"])


def test_a_node_stored_with_a_bad_field_loads_and_the_field_check_refuses_it(tmp_path):
    """`from_store` reads the rules back as stored, judging nothing, and the
    field check refuses each loaded node with §4's sentence."""
    _, _, not_identifier, repeated = fenced_blocks(DI, "4.")[0]
    inserted, loaded = reloaded(tmp_path / "TAT.sqlite",
                                definition(rule("1st", "star r x x", for_any=("x_",))),
                                renamed(definition(rule("refl", "star r x x"), rule("refl", "star r x z")), "other"),
                                renamed(definition(rule("refl", "star r x x"),
                                                   constants=({"name": "star", "type": "_ ⇒ 'a ⇒ 'a ⇒ bool"},)), "third"))
    assert [n.inductive_rules for n in loaded] == [n.inductive_rules for n in inserted]
    for node, sentence, field in ((loaded[0], not_identifier.replace("[1]", "[0]"), "inductive_rules[0].name"),
                                  (loaded[1], repeated, "inductive_rules[1].name"),
                                  (loaded[2], no_dummy_type_refusal("constants[0].type"), "constants[0].type")):
        with pytest.raises(InvalidField) as e:
            node.check_fields()
        assert str(e.value) == sentence and e.value.field == field


# --- the message, the status and the parameters (§6); the mark (§7) -----

def notices():
    """§6's notice in its three forms."""
    return [block for block in fenced_blocks(DI, "6.") if block[0].startswith("An optimization")]


def test_the_operation_sends_the_definition_and_records_the_parameters(monkeypatch):
    """§6: the callback with the input slot, the resulting slot and the
    message, in the order pinned, the same whether parameters are recorded
    or not; a clean answer records the parameters run — `[]` as `[]` —,
    `monos` and the subscript syntaxes, the status carrying the notice its
    variables call for, after the messages on what no structure reads,
    which alone make a `Ready` too; Isabelle's messages an obstacle, the
    records untouched; the next clean answer replaces the parameters
    recorded; the mark's words; an amend's node, its goal structure kept,
    sends the `monos` it carried."""
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        renamed(STAR_LAST, "walk"), EVEN_ODD, definition(
            rule("refl", "two x x r s", for_any=("x", "r", "s")),
            rule("step", "two x z r s", premises=("two y z r s",), for_any=("x", "y", "z", "r", "s")),
            constants=({"name": "two", "type": "'a ⇒ 'a ⇒ 'r ⇒ 's ⇒ bool"},)), STAR]})])
    (x,) = s.sub_nodes
    last, even_odd, two, star = x.sub_nodes
    answers = {"walk": [[], ["r"]], "two": [[], ["r", "s"]], "even": [[], ["n"]], "star": [["r"], []]}
    structures = {"later": ["`\\<otimes>` is not read"]}
    refused = {"star"}
    [refused_by_isabelle] = [b for b in fenced_blocks(DI, "8.") if "    Ill-formed introduction rule \"step\"" in b]
    refusal = "\n".join(line.strip() for line in refused_by_isabelle[refused_by_isabelle.index("  Error:") + 1:])   # `⟦…⟧` in it

    def evaluate(args):
        constants = args[2][2]
        if constants[0][0] in refused:
            return [[ascii_of_unicode(refusal)], None]                        # Isabelle's spelling
        parameters, variables = answers[constants[0][0]]
        return [[], [parameters, variables, NO_MONOS, [None for _ in constants], structures.get(constants[0][0], []), []]]
    calls = stand_ins.callbacks(monkeypatch, {"TAT.Inductive.evaluate": evaluate})
    star.fixed_parameters, star.monos = (term("x"),), Monos((), ())            # an earlier run's record
    sent = star.message()
    run(x.evaluate_to(None, False))
    assert [name for name, _ in calls] == ["TAT.Inductive.evaluate"] * 4
    assert [args[:2] for _, args in calls] == [(n.state.to_msgpack(), n.resulting_state().to_msgpack())
                                               for n in (last, even_odd, two, star)]
    assert calls[3][1][2] == star.message() == sent == (
        "inductive", ["refl", "step"],
        [("star", "('a \\<Rightarrow> 'a \\<Rightarrow> bool) \\<Rightarrow> 'a \\<Rightarrow> 'a \\<Rightarrow> bool", None)],
        [("star r x x", [], [("r", None), ("x", None)], []),
         ("star r x z", [("r x y", False), ("star r y z", False)], [("r", None), ("x", None), ("y", None), ("z", None)], [])],
        ([], []), [])
    assert star.message()[2:4] == star.goal_structure()
    assert isinstance(star._status, M.CannotEvaluate) and [m.unicode for m in star._status.messages] == [refusal]
    assert star.fixed_parameters == (term("x"),) and star.monos == Monos((), ())
    assert star.mark(M.BRIEFING, 0) == "invalid definition"
    one, two_names, two_constants = notices()
    assert last.fixed_parameters == () and last.monos == Monos((), ())
    assert isinstance(last._status, M.Ready) and [m.unicode for m in last._status.messages] == [
        one[0].replace("`star`", "`walk`")]
    assert [m.unicode for m in two._status.messages] == [two_names[0].replace("`star`", "`two`")]
    assert [m.unicode for m in even_odd._status.messages] == [two_constants[0].replace("`r`", "`n`")]
    assert last.subscript_syntaxes == (None,) and even_odd.subscript_syntaxes == (None, None) and star.subscript_syntaxes is None
    assert last.mark(M.BRIEFING, 0) == "valid definition" and last.is_finished() and last._unfinished() is None
    (t,) = insert(f, x, 4, [renamed(STAR, "later")])
    assert t.mark(M.BRIEFING, 0) == "not evaluated, proof not started" and t.message()[4] is None
    # the next clean answer replaces the record; an amend's node holds none, sends the `monos` carried, records
    answers["later"] = [["r"], []]
    refused.clear()
    calls.clear()
    run(tm._invalidate(star))
    run(x.evaluate_to(None, False))
    assert [args[2] for _, args in calls if args[2][2][0][0] == "star"] == [sent]
    assert star.fixed_parameters == (term("r"),) and star._status == M.READY_CLEAN
    assert isinstance(t._status, M.Ready) and [m.unicode for m in t._status.messages] == ["`⊗` is not read"]
    assert f.store.fields(star.identity)["fixed_parameters"] == ["r"]
    (star2,) = run(locked(f, edit.amend(star, [STAR])))
    assert star2.fixed_parameters is None and star2.message() == sent
    answers["star"] = [[], []]
    run(x.evaluate_to(None, False))
    assert star2.fixed_parameters == () and f.store.fields(star2.identity)["fixed_parameters"] == []


def test_a_rule_s_structure_premises_are_sent_as_its_own():
    """§4, §6: each premise of a rule in the message is its proposition and
    whether it is marked — of the second form, setting `use_syntax`; the
    `concept` of each premise of the second form, by its path, last."""
    order_h = ORDER_H | {"use_syntax": False}
    f, x = forest(GEN, definition(rule("a", "p G H", premises=(GROUP_G, ORDER_H)), rule("b", "p G H", premises=("P", order_h)),
                                  constants=({"name": "p", "type": "'a group ⇒ 'b group ⇒ bool"},)))
    gen, p = x.sub_nodes
    base, mult = gen.goal_structure()[1]
    group_g, group_h = ("group (G :: 'a group)", True), ("group (H :: 'b group)", True)
    assert base == ("gen G A x", [group_g, ("x \\<in> A", False)], [("G", None), ("A", None), ("x", None)], [])
    assert mult[1] == [group_g, ("gen G A x", False), ("gen G A y", False)]
    assert [premises for _, premises, _, _ in p.message()[3]] == [[group_g, group_h], [("P", False), (group_h[0], False)]]
    assert p.message()[5] == [("inductive_rules[0].statement.premises[0].concept", "'a group"),       # marked or not
                              ("inductive_rules[0].statement.premises[1].concept", "'b group"),
                              ("inductive_rules[1].statement.premises[1].concept", "'b group")]


def test_a_rule_s_abbreviations_are_sent_with_it():
    """§4, §6: a rule's abbreviations in the message, each its schematic
    variable and its term, after its `for_any`; none for a rule without."""
    f, x = forest(PATH)
    (path,) = x.sub_nodes
    single, cons = path.message()[3]
    assert single[3] == [] and cons[3] == [("?p", "y # ys")]
    assert cons[:2] == ("path E (x # ?p)", [("(x, hd ?p) \\<in> E", False), ("path E ?p", False)])


def test_the_notice_s_three_forms():
    one, two_names, two_constants = notices()
    r, s = term("r"), term("s")
    assert [inductive.notice([r], [term("star")])] == one
    assert [inductive.notice([r, s], [term("star")])] == two_names
    assert [inductive.notice([r], [term("even"), term("odd")])] == two_constants


def test_the_two_spellings_are_kept_apart(monkeypatch):
    """The message in Isabelle ASCII; the answer read from it; the stored
    rows, the records — `monos`'s lemma text and the subscript syntax too
    —, the notice, after the messages on what no structure reads, and the
    recall line in Unicode."""
    greek = definition(rule("refl", "star ρ x x", for_any=({"name": "ρ", "type": "'α ⇒ 'α ⇒ bool"}, "x")),
                       constants=({"name": "star", "type": "('α ⇒ 'α ⇒ bool) ⇒ 'α ⇒ 'α ⇒ bool"},))
    f = Forest_Under_Test(kinds=KINDS)
    (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [greek]})])
    (x,) = s.sub_nodes
    (p,) = x.sub_nodes
    assert p.message() == ("inductive", ["refl"], [("star", "('\\<alpha> \\<Rightarrow> '\\<alpha> \\<Rightarrow> bool)"
                                                            " \\<Rightarrow> '\\<alpha> \\<Rightarrow> '\\<alpha> \\<Rightarrow> bool", None)],
                           [("star \\<rho> x x", [], [("\\<rho>", "'\\<alpha> \\<Rightarrow> '\\<alpha> \\<Rightarrow> bool"),
                                                    ("x", None)], [])], None, [])
    stand_ins.callbacks(monkeypatch, {"TAT.Inductive.evaluate": lambda args: [
        [], [["\\<rho>"], ["\\<sigma>"], [["myor_def"], [MYORF_LEMMA.wire()]], ["star\\<^bsub>\\<S>\\<^esub>"],
             ["`\\<otimes>` is not read"], [HASH]]]})
    run(x.evaluate_to(None, False))
    assert p.fixed_parameters is not None and p.fixed_parameters[0].unicode == "ρ"
    assert [m.unicode for m in p._status.messages] == ["`⊗` is not read", inductive.notice([term("σ")], [term("star")])]
    assert "`σ`" in p._status.messages[1].unicode
    assert p.subscript_syntaxes == (term("star⇘𝒮⇙"),) and p.subscript_syntaxes[0].unicode == "star⇘𝒮⇙"
    assert f.store.fields(p.identity)["subscript_syntaxes"] == ["star⇘𝒮⇙"]
    assert f.store.fields(p.identity)["fixed_parameters"] == ["ρ"]
    assert MYORF_LEMMA.wire()[1] == "\\<lbrakk>P1 \\<le> Q1; P2 \\<le> Q2\\<rbrakk> \\<Longrightarrow> myorf P1 P2 \\<le> myorf Q1 Q2"
    assert p.monos == Monos((term("myor_def"),), (MYORF_LEMMA,)) and p.message()[4] == (["myor_def"], [MYORF_LEMMA.wire()])
    assert p.goal_hashes == (HASH,)                                  # the lemmas' goals', in record order
    assert f.store.fields(p.identity)["monos"]["lemmas"][0]["statement"] == "⟦P1 ≤ Q1; P2 ≤ Q2⟧ ⟹ myorf P1 P2 ≤ myorf Q1 Q2"
    assert f.store.fields(p.identity)["inductive_rules"][0]["statement"]["for_any"][0] == {"name": "ρ", "type": "'α ⇒ 'α ⇒ bool"}
    assert f.render(p, M.RECALL, stand_ins.agent(f.conversation)).splitlines()[1:4] == [
        "    star :: \"('α ⇒ 'α ⇒ bool) ⇒ 'α ⇒ 'α ⇒ bool\" (subscript syntax \"star⇘𝒮⇙\")",
        "    refl: star ρ x x", "      for ρ :: \"'α ⇒ 'α ⇒ bool\" and x"]


# --- what it prints (§8) -----------------------------------------------------

def test_print_fields_writes_the_definition_and_english_by_depth():
    layout, structures = fenced_blocks(DI, "8.")[:2]
    notice, failed = (next(b for b in fenced_blocks(DI, "8.") if line in b) for line in ("  Notice:", "  Error:"))
    f, x = forest(STAR)
    (star,) = x.sub_nodes
    star.fixed_parameters = (term("r"),)                                        # shown nowhere
    me = stand_ins.agent(f.conversation)
    star._status = M.READY_CLEAN
    assert f.render(star, M.RECALL, me).splitlines() == layout
    focus = M.Relative_Focus(frozenset({star}), 0)
    assert fields(star, M.RECALL, 0) == fields(star, M.RECALL, 1) == (False, layout[1:])
    assert fields(star, focus, 0) == (False, [layout[1], layout[-1]])
    assert not star.shows_every_field
    for keywords in (None, frozenset(), frozenset({"star", "refl", "r"})):       # the stored text, whatever the theory
        x.keywords = keywords
        assert fields(star, M.RECALL, 0) == (False, layout[1:])
    # a premise of the form `{structure, concept}` with its mark
    f, x = forest(GEN)
    (gen,) = x.sub_nodes
    gen.fixed_parameters, gen._status = (term("G"), term("A")), M.READY_CLEAN
    assert f.render(gen, M.RECALL, stand_ins.agent(f.conversation)).splitlines() == structures
    f, x = forest(STAR_LAST)
    (last,) = x.sub_nodes
    last.fixed_parameters = ()
    assert fields(last, M.RECALL, 1) == (False, notice[1:notice.index("  Notice:")])
    last._status = M.Ready((term(notice[-1].strip()),))
    rendered = f.render(x, M.RECALL, stand_ins.agent(f.conversation)).splitlines()     # the node at depth 1
    start = rendered.index("    " + notice[0])
    assert [line[4:] for line in rendered[start:start + len(notice)]] == notice
    f, x = forest(REFUSED_CONCLUSION)
    (bad,) = x.sub_nodes
    me = stand_ins.agent(f.conversation)
    message = failed[failed.index("  Error:") + 1:]                              # one message, three lines
    bad._status = M.CannotEvaluate((term("\n".join(line.strip() for line in message)),))
    assert f.render(bad, M.RECALL, me).splitlines() == failed
    # a rule's variables, a fixed parameter among them, a type quoted unless one token
    (r,) = insert(f, x, 1, [definition(rule("refl", "star r x x",
                                            for_any=({"name": "r", "type": "T"}, {"name": "x", "type": "'a list"})),
                                       constants=({"name": "s2", "type": "T ⇒ 'a list ⇒ 'a list ⇒ bool"},))])
    r.fixed_parameters = (term("r"),)
    assert fields(r, M.RECALL, 1) == (False, ["    s2 :: \"T ⇒ 'a list ⇒ 'a list ⇒ bool\"", "    refl: star r x x",
                                               "      for r :: T and x :: \"'a list\"", "      A rule", "  A definition"])


DVD = definition(rule("refl", "x ≼ x", english="Every element divides itself", premises=("x ∈ carrier",), for_any=("x",)),
                 rule("step", "x ≼ y * z", english="A divisor of y divides a multiple of y",
                      premises=("x ≼ y", "z ∈ carrier"), for_any=("x", "y", "z")),
                 constants=({"name": "dvd", "type": "'a ⇒ 'a ⇒ bool",
                             "syntax": {"form": "infix", "symbol": "≼", "priority": 50}},), english="Divisibility in a monoid")


def test_the_subscript_syntax_is_shown_as_common_section_4_says():
    """COMMON §4, §8: under `recall` in the constants' line; in a quickview
    last in the mark, once for an agent until its context is replaced, for
    the node's writer too, focus or not, again when it changed; at a focus
    whose fields the agent has not seen in the constants' line alone; never
    in the briefing, nor while the definition does not stand."""
    recalled, first, later, lost = fenced_blocks(DI, "8.")[2:6]
    recall_lines, marks = ([line for line in b] for b in fenced_blocks(DOCS / "node_classes" / "COMMON.md", "4.")
                           if any("subscript syntax" in line for line in b))
    f, x = forest(CONCEPT_BLOCK | {"children": [DVD, EVEN_ODD, GENERATED]}, STAR)
    (block, star) = x.sub_nodes
    dvd, even_odd, gen = block.sub_nodes
    for node, syntaxes in ((dvd, ("≼⇘𝒮⇙",)), (even_odd, ("even⇘𝒮⇙", "odd⇘𝒮⇙")), (gen, ("gen⇘𝒮⇙",)), (star, (None,))):
        evaluated(node, Monos((), ()))
        node.subscript_syntaxes = tuple(term(s) if s is not None else None for s in syntaxes)
    me = stand_ins.agent(f.conversation)

    def quickview(node):
        return f.render(node, M.Relative_Focus(frozenset({node}), 0), me).splitlines()

    def out_of_focus(*nodes):
        """The nodes' lines in a quickview of their theory whose focus is
        the theory, the nodes' siblings out of focus."""
        lines = f.render(block, M.Relative_Focus(frozenset({block}), 0), me).splitlines()
        return [line.strip() for line in lines if any(f.id_of(n) + " " in line for n in nodes)]

    def wrote(*nodes):
        me.seen.clear()                                              # the context replaced, then the nodes written
        me.seen.update((n.identity, "fields") for n in nodes)

    def constants_line(node):
        return f.render(node, M.RECALL, me).splitlines()[1].strip()
    assert f.render(dvd, M.RECALL, me).splitlines() == recalled and quickview(dvd) == later    # `recall` showed it
    even_odd.constants = tuple(replace(c, type=term("'a ⇒ bool")) for c in even_odd.constants)
    assert [constants_line(n) for n in (gen, dvd, even_odd)] == recall_lines
    wrote(dvd, star)
    assert quickview(dvd) == first and quickview(dvd) == later
    assert quickview(star) == ["- inductive_star (valid definition)"]
    wrote()
    assert out_of_focus(dvd) == first and out_of_focus(dvd) == later
    me.seen.clear()
    assert quickview(dvd) == lost and quickview(dvd) == later                                  # the context replaced
    wrote(dvd, even_odd)
    assert f.render(dvd, M.BRIEFING, me).splitlines() == later
    assert [line.split("(", 1)[1][:-1] for line in out_of_focus(dvd, even_odd)] == marks
    dvd.subscript_syntaxes = (term("⊑⇘𝒮⇙"),)                          # another one after a later evaluation
    assert quickview(dvd) == [first[0].replace("≼", "⊑")] and quickview(dvd) == later
    wrote(dvd)
    dvd._status = INVALID
    assert quickview(dvd)[0] == later[0].replace("valid", "invalid")
    assert constants_line(dvd) == "dvd :: \"'a ⇒ 'a ⇒ bool\" (infix \"≼\" 50)"


# --- emission (§5) ------------------------------------------------------------

def test_the_emitted_text_is_section_5_s():
    [block, _, structures, abbreviated] = fenced_blocks(DI, "5.")
    f, x = forest(STAR)
    (star,) = x.sub_nodes
    x.keywords = frozenset()
    star.fixed_parameters, star.monos = (term("r"),), Monos((), ())
    assert emitted(star) == block
    star.fixed_parameters = ()
    assert emitted(star)[1] == block[1].replace(" for r where", " where")
    # a marked premise of the second form, the mark after it; an unmarked one, none
    (gen,) = insert(f, x, 1, [GEN])
    gen.fixed_parameters, gen.monos = (term("G"), term("A")), Monos((), ())
    assert emitted(gen) == structures
    run(locked(f, edit.delete(gen)))
    # a rule's abbreviations after its `for`
    (path,) = insert(f, x, 1, [PATH])
    path.fixed_parameters, path.monos = (term("E"),), Monos((), ())
    assert emitted(path) == abbreviated
    run(locked(f, edit.delete(path)))
    ring = {"structure": "ring.add R", "concept": "'a group", "use_syntax": True}
    (both,) = insert(f, x, 1, [definition(rule("a", "p R H", premises=("P", ring, ORDER_H | {"use_syntax": False})), rule("b", "p R H"),
                                          constants=({"name": "p", "type": "'a ring ⇒ 'b group ⇒ bool"},))])
    both.fixed_parameters, both.monos = (), Monos((), ())
    assert emitted(both)[2::2] == [
        """  a: "p R H" if P "group (ring.add R :: 'a group)" (structure) "group (H :: 'b group)\"""", '| b: "p R H"']
    run(locked(f, edit.delete(both)))
    # prose through `english_cartouche`; coinductive; several predicates; no `for` when none is recorded
    (c, eo) = insert(f, x, 1, [definition(rule("step", "alw P xs", english="Sums of n²", premises=("P (xs 0)",)),
                                          constants=({"name": "alw", "type": "('a ⇒ bool) ⇒ (nat ⇒ 'a) ⇒ bool"},), english="Always", kind="coinductive"),
                               EVEN_ODD])
    c.fixed_parameters, eo.fixed_parameters = (term("P"),), ()
    c.monos = eo.monos = Monos((), ())
    assert emitted(c) == ["text ‹Coinductive ‹alw›. Always.›", "coinductive alw :: \"('a ⇒ bool) ⇒ (nat ⇒ 'a) ⇒ bool\" for P where",
                          '  step: "alw P xs" if "P (xs 0)"', "    ―‹Sums of ‹n²›.›"]
    assert emitted(eo)[:4] == ["text ‹Inductive ‹even› and ‹odd›. Even and odd naturals.›",
                               'inductive even :: "nat ⇒ bool" and odd :: "nat ⇒ bool" where', '  zero: "even 0"',
                               "    ―‹A rule.›"]
    # keywords quoted: a constant's name, a fixed parameter's, a rule's name, a `for_any` variable's name
    (k,) = insert(f, x, 3, [definition(rule("refl", "k r x x", for_any=("r", {"name": "x", "type": "'a"})),
                                       constants=({"name": "k", "type": "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool"},))])
    k.fixed_parameters, k.monos = (term("r"),), Monos((), ())
    x.keywords = frozenset({"k", "refl", "x", "r"})
    assert emitted(k)[1:3] == ['inductive "k" :: "(\'a ⇒ \'a ⇒ bool) ⇒ \'a ⇒ \'a ⇒ bool" for "r" where', '  "refl": "k r x x" for "x" :: "\'a"']
    x.keywords = frozenset()
    # a nullary rule: its conclusion and its premise bare (an identifier)
    (n,) = insert(f, x, 4, [definition(rule("b", "Q", premises=("P",)), constants=({"name": "Q", "type": "bool"},))])
    n.fixed_parameters, n.monos = (), Monos((), ())
    assert emitted(n)[1:3] == ["inductive Q :: bool where", "  b: Q if P"]
    # the first type a rule's `for_any` gives a parameter; no rule's `for` keeps it
    (t,) = insert(f, x, 5, [definition(rule("a", "tc r x x", for_any=("r", "x")),
                                       rule("b", "tc r x x", for_any=({"name": "r", "type": "T1"},)),
                                       rule("c", "tc r x x", for_any=({"name": "r", "type": "T2"},)),
                                       constants=({"name": "tc", "type": "T1 ⇒ 'a ⇒ 'a ⇒ bool"},))])
    t.fixed_parameters, t.monos = (term("r"),), Monos((), ())
    assert emitted(t)[1:] == ['inductive tc :: "T1 ⇒ \'a ⇒ \'a ⇒ bool" for r :: T1 where', '  a: "tc r x x" for x', "    ―‹A rule.›",
                              '| b: "tc r x x"', "    ―‹A rule.›", '| c: "tc r x x"', "    ―‹A rule.›"]
    inv(f)


# --- the obligations, the jobs and the texts (§7) -------------------------------

EV = definition(rule("zero", "ev 0", english="Zero is even"),
                rule("suc", "ev (Suc n)", english="The successor of an even number is even",
                     premises=("myorf (ev n) (ev n)",), for_any=("n",)),
                constants=({"name": "ev", "type": "nat ⇒ bool"},), english="The even numbers")
GENERATED = definition(rule("base", "gen A x", premises=("x ∈ A",), for_any=("A", "x")),
                       constants=({"name": "gen", "type": "'a set ⇒ 'a ⇒ bool"},))
EV5 = EV | {"inductive_rules": [EV["inductive_rules"][0], rule(
    "suc", "ev (Suc n)", english="The successor of an even number is even",
    premises=("myorf (ev n) (ev n)", "myor (ev n) False"), for_any=("n",))]}           # §5's
CONCEPT_BLOCK = {"kind": "concept", "english": "A monoid", "name": "monoid", "type_parameters": [{"name": "'a"}],
                 "defining_type": True, "components": [{"name": "mult", "type": "'a ⇒ 'a ⇒ 'a"}]}
FIRST = replace(MYORF_LEMMA, positions=(0,))
CHOOSE = Mono_Lemma(term("ev_mono_2_"), term("P ≤ Q ⟹ choose c1 P c3 ≤ choose c1 Q c3"),
                    (Variable(term("c1"), term("bool")), Variable(term("P"), term("bool")),
                     Variable(term("Q"), term("bool")), Variable(term("c3"), term("bool"))),
                    term("choose"), (1,), term("bool ⇒ bool ⇒ bool ⇒ bool"))
PROOF = {"text": "by (auto simp: le_fun_def)", "thread_cpu": 1, "wall": 2}
PROVED_EV = Succeeded({MYORF_LEMMA.goal(): PROOF})


def evaluated(node, monos=Monos((), (MYORF_LEMMA,)), status=M.READY_CLEAN):
    """The node as an evaluation left it: its records and its status."""
    node.fixed_parameters, node.monos, node._status = (), monos, status


def test_the_texts_are_section_7_s():
    """§7's blocks: the failed assertion and the refutation sentence — one
    position, two, the head with its type —, the owing line, and the
    task's text through the registered task for the major agent, nothing
    for a worker or the system prompt, the head and the type read from
    their `ascii`; the ordinals."""
    [assertions, refutations, owing, task] = fenced_blocks(DI, "7.")
    f, x = forest(EV)
    (p,) = x.sub_nodes
    shown = "theory_X.inductive_ev"
    for lemma, assertion, refutation in ((FIRST, assertions[0], refutations[0]), (MYORF_LEMMA, assertions[1], None),
                                         (CHOOSE, assertions[2], refutations[1])):
        evaluated(p, Monos((), (lemma,)))
        p.failed_obligation = lemma.goal()
        assert p.failed_assertion(shown) == assertion
        assert refutation is None or p.refutation_sentence(shown) == refutation
    p.failed_obligation = None
    assert p.failed_assertion(shown) is None and p.refutation_sentence(shown) is None
    evaluated(p)
    assert [p.owing_line()] == owing
    major = TASK_REGISTRY["TAT.monotonicity"](("myorf", [0], None))
    assert major.task_initial(Role_Major(), True) == major.task_initial(Role_Major(), False) == "\n".join(task) + "\n\n"
    worker = Role_Worker(target=None)   # type: ignore[arg-type]
    assert major.task_initial(worker, True) == major.task_system(Role_Major()) == major.task_system(worker) == ""
    typed = TASK_REGISTRY["TAT.monotonicity"](("choose", [1], ascii_of_unicode("bool ⇒ bool ⇒ bool ⇒ bool")))
    assert typed.task_initial(Role_Major(), True).splitlines()[0] == (
        "Your proof goal is to show `choose :: bool ⇒ bool ⇒ bool ⇒ bool` is monotone in its"
        " second argument.")
    assert [ordinal(n) for n in (1, 2, 3, 10, 11, 12, 13, 21, 22, 23, 111)] == [
        "first", "second", "third", "tenth", "11th", "12th", "13th", "21st", "22nd", "23rd", "111th"]


def test_the_mark_reads_one_of_eleven_ways():
    """§7: `Define`'s eleven, state by state, while a lemma is owed; owing
    none, `valid definition` once evaluated, whatever the job holds."""
    block = fenced_blocks(DOCS / "node_classes" / "DEFINE.md", "7.")[-1]
    f, x = forest(EV)
    (p,) = x.sub_nodes
    assert p.mark(M.BRIEFING, 0) == "not evaluated, proof not started"
    evaluated(p)
    marks = set()
    for outcome, check, word in [(NOT_STARTED, None, "proof not started"), (RUNNING, None, "proving"),
                                 (Failed("no"), None, "failed to prove"), (PROVED_EV, None, "unchecked proof"),
                                 (PROVED_EV, RUNNING, "proof checking"), (PROVED_EV, PASSED, None),
                                 (PROVED_EV, BAD, "bad proof")]:
        with_proof(p, M.READY_CLEAN, outcome, check)
        expected = "valid definition" if word is None else f"unverified definition, {word}"
        assert p.mark(M.BRIEFING, 0) == expected and (p.owing_line() is None) == (word is None), (outcome, check)
        marks.add(f"({expected})")
        with_proof(p, INVALID, outcome, check)
        assert p.mark(M.BRIEFING, 0) == "invalid definition" and p.owing_line() is None
        marks.add("(invalid definition)")
        if outcome is not RUNNING and check is None:
            with_proof(p, M.NOT_EVALUATED, outcome, check)
            expected = "not evaluated" if outcome is PROVED_EV else f"not evaluated, {word}"
            assert p.mark(M.BRIEFING, 0) == expected and p.owing_line() is None
            marks.add(f"({expected})")
    assert len(marks) == 11 and marks == set(re.findall(r"\([^)]*\)", "\n".join(block)))
    evaluated(p, Monos((term("myor_def"),), ()))
    for outcome, check in ((NOT_STARTED, None), (Failed("no"), None), (PROVED_EV, BAD)):
        with_proof(p, M.READY_CLEAN, outcome, check)
        assert p.mark(M.BRIEFING, 0) == "valid definition" and p.owing_line() is None, (outcome, check)


def test_a_node_owing_no_lemma_is_finished_and_its_construction_skipped():
    """COMMON §3's `_check()` table under a lemma; owing none — no record,
    or a record without a lemma —, `_check()` false and the node finished
    once evaluated."""
    f, x = forest(EV)
    (p,) = x.sub_nodes
    job = p.job()
    assert type(job) is Proof_Job and not p.owes_proof() and not job._check()
    evaluated(p)
    for outcome, check, expected in ((NOT_STARTED, None, True), (Failed("no"), None, True), (PROVED_EV, PASSED, False),
                                     (PROVED_EV, None, False), (PROVED_EV, RUNNING, False), (PROVED_EV, BAD, True)):
        with_proof(p, M.READY_CLEAN, outcome, check)
        assert job._check() is expected and job.can_start() is expected, (outcome, check)
    for monos in (Monos((), ()), Monos((term("myor_def"),), ())):
        evaluated(p, monos)
        with_proof(p, M.READY_CLEAN, NOT_STARTED)
        assert not job._check() and not job.can_start() and p.is_finished() and p._unfinished() is None


def test_the_construction_is_one_call_and_records_the_lemma_it_failed_on():
    """§7: `_run` calls `TAT.Inductive.construct` once with the input slot
    and the record; a failure on the second lemma, a give-up or an error,
    records its goal, the header naming it; an interrupt, which names no
    goal, records none, the header `No proof was found:`; success, one proof
    per lemma by its goal, `failed_obligation` cleared and a `PASSED` check
    attached."""
    f, x = forest(EV)
    (p,) = x.sub_nodes
    monos = Monos((term("myor_def"),), (MYORF_LEMMA, CHOOSE))
    evaluated(p, monos)
    job = p.job()
    gave_up, proved = ([], ["failed", [1, "surrender", "No idea."]]), ([], ["proofs", [["by auto", 1, 2], ["by simp", 3, 4]]])
    calls, reports = [], [gave_up, (["Interrupt"], None), gave_up, ([], ["failed", [1, None, "No prover."]]), gave_up, proved]

    async def forked(name, args):
        calls.append((name, args))
        return reports[len(calls) - 1]
    job.forked = forked
    assert run(job._run()) == Failed("No idea.", "surrender")
    assert calls == [("TAT.Inductive.construct", ((p.state.to_msgpack(), monos.wire()), (True, True)))]
    assert monos.wire() == (["myor_def"], [MYORF_LEMMA.wire(), CHOOSE.wire()])
    assert p.failed_obligation == CHOOSE.goal() and p.check_outcome() is None
    assert job.failure_header(Failed("No idea.")) == (
        "Failed to prove that `choose :: bool ⇒ bool ⇒ bool ⇒ bool` is monotone in its second argument, as"
        " `inductive_ev` requires:")
    assert run(job._run()) == Failed("Interrupt")
    assert p.failed_obligation is None and job.failure_header(Failed("Interrupt")) == "No proof was found:"
    assert run(job._run()) == Failed("No idea.", "surrender") and p.failed_obligation == CHOOSE.goal()
    assert run(job._run()) == Failed("No prover.") and p.failed_obligation == CHOOSE.goal()
    assert run(job._run()) == Failed("No idea.", "surrender")
    assert run(job._run()) == Succeeded({MYORF_LEMMA.goal(): {"text": "by auto", "thread_cpu": 1, "wall": 2},
                                         CHOOSE.goal(): {"text": "by simp", "thread_cpu": 3, "wall": 4}})
    assert p.failed_obligation is None and p.check_outcome() is PASSED
    assert len(calls) == 6
    f.conversation = replace(f.conversation, configuration=Configuration(write_experience=False))
    reports.append(proved)
    run(job._run())
    assert calls[-1][1][1] == (True, False)                          # the switches, (read, write)


def test_a_failure_block_stands_only_while_the_lemma_it_names_is_recorded():
    """§7: the failure block is printed while the record holds the lemma it
    names — or, for a failure naming none, while a lemma is owed —; once an
    evaluation decided the record again without it, the header is None and
    nothing is printed; a node with no record keeps `Proof_Job`'s header."""
    f, x = forest(EV)
    (p,) = x.sub_nodes
    me = stand_ins.agent(f.conversation)
    me.seen.add((p.identity, "fields"))                                              # the agent wrote the node
    failure = Failed("The proof agent ran out of its budget.")
    focus = M.Relative_Focus(frozenset({p}), 0)
    assert p.job().failure_header(failure) == "No proof was found:"                   # no record yet
    evaluated(p, Monos((), (MYORF_LEMMA, CHOOSE)))
    p.failed_obligation = CHOOSE.goal()
    with_proof(p, M.READY_CLEAN, failure)
    assert f.render(p, focus, me).splitlines()[2].startswith("  Failed to prove that `choose :: ")
    evaluated(p, Monos((), (MYORF_LEMMA,)))                       # decided again, `ev_mono_2_` gone
    with_proof(p, M.READY_CLEAN, failure)
    assert p.job().failure_header(failure) is None and p.failed_assertion("x") is None
    assert f.render(p, focus, me).splitlines() == [
        "- inductive_ev (unverified definition, failed to prove)",
        "  The definition is unverified until the monotonicity is proven."]
    p.failed_obligation = None                                     # a failure naming no lemma
    assert p.job().failure_header(failure) == "No proof was found:"
    evaluated(p, Monos((term("myor_def"),), ()))
    with_proof(p, M.READY_CLEAN, failure)
    assert p.job().failure_header(failure) is None
    assert f.render(p, focus, me).splitlines() == ["- inductive_ev (valid definition)"]


def test_a_record_decided_again_keeps_a_lemma_by_its_goal_not_its_name(monkeypatch):
    """§7: a record decided again renumbers its lemmas; the failure block
    and the stored proofs follow a lemma by its goal — the failed lemma
    renamed `ev_mono_2_` still heads the block with its texts, a lemma
    that took its old name neither heads it nor gets its proof."""
    myimpf = replace(FIRST, head=term("myimpf"), statement=term("P ≤ Q ⟹ myimpf P c2 ≤ myimpf Q c2"),
                     variables=tuple(Variable(term(v), term("bool")) for v in ("P", "Q", "c2")))
    myor = replace(myimpf, head=term("myor"), statement=term("P ≤ Q ⟹ myor P c2 ≤ myor Q c2"))
    f, x = forest(EV)
    (p,) = x.sub_nodes
    evaluated(p, Monos((term("myor_def"),), (myimpf,)))
    p.failed_obligation = myimpf.goal()
    with_proof(p, M.READY_CLEAN, Failed("A counterexample.", "refute"))
    header = "`myimpf` may not be monotone in its first argument, which `inductive_ev` requires:"
    assert p.job().failure_header(p.job().outcome) == header
    renamed = replace(myimpf, name=term("ev_mono_2_"))
    evaluated(p, Monos((), (myor, renamed)))                  # `myor_def` gone: `myor` now takes `ev_mono_`
    assert p.job().failure_header(p.job().outcome) == header
    evaluated(p, Monos((), (myor,)))                          # the failed lemma gone, its name another's
    assert p.job().failure_header(p.job().outcome) is None
    calls = stand_ins.callbacks(monkeypatch, {"TAT.Inductive.check": lambda args: None})
    p.job().outcome = Succeeded({myimpf.goal(): PROOF})      # proved under the name `ev_mono_`
    evaluated(p, Monos((), (myor, renamed)))
    run(Proof_Check(p, None)._start())
    [(_, ((_, _, proofs), _))] = calls
    assert proofs == [None, ("by (auto simp: le_fun_def)", 1, 2)]
    # row K: one statement at two type instances, two goals
    at_nat = replace(myimpf, variables=tuple(Variable(v.name, term("nat ⇒ bool")) for v in myimpf.variables))
    assert at_nat.statement == myimpf.statement and at_nat.goal() != myimpf.goal()
    evaluated(p, Monos((), (at_nat, renamed)))
    assert p._failed_lemma() == renamed
    assert p.job().failure_header(Failed("A counterexample.", "refute")) == header


def test_a_record_decided_again_after_a_restart_clears_the_check(tmp_path, monkeypatch):
    """§6, COMMON §3: a node proved and checked under one lemma, the store
    reopened, an evaluation leaving lemmas other than the stored ones —
    their goals, the keys, or their goals' hashes —: the stored check is
    cleared and the check runs, with the stored proof where the product
    has one.  A second lemma; the same record with another hash; a lemma
    whose goal text differs under the same hash, sent with no proof.  The
    same record and hashes keep `PASSED`, and so does a record differing
    only in its equations; nothing but the evaluation is called then."""
    other = replace(MYORF_LEMMA, variables=tuple(Variable(v.name, term("nat ⇒ bool")) for v in MYORF_LEMMA.variables))
    for k, (monos, hashes, sent) in enumerate((
            (Monos((), (MYORF_LEMMA, CHOOSE)), [HASH, "1" * 16], [True, False]),     # a second lemma
            (Monos((), (MYORF_LEMMA,)), ["2" * 16], [True]),                          # another hash
            (Monos((), (other,)), [HASH], [False]),                                   # another goal, the same hash
            (Monos((), (MYORF_LEMMA,)), [HASH], None),                                # the same
            (Monos((term("myor_def"),), (MYORF_LEMMA,)), [HASH], None))):             # only the equations differ
        path = tmp_path / f"{k}.sqlite"
        f = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
        (s,) = insert(f, f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [EV]})])
        x = s.sub_nodes[0]
        (p,) = x.sub_nodes
        answer = {"monos": Monos((), (MYORF_LEMMA,)), "hashes": [HASH]}
        calls = stand_ins.callbacks(monkeypatch, {
            "TAT.Inductive.evaluate": lambda args: ([], ([], [], answer["monos"].wire(), [None], [], answer["hashes"])),
            "TAT.Inductive.check": lambda args: None})
        run(x.evaluate_to(None, False))
        p.job().outcome, p._check_outcome = PROVED_EV, PASSED
        with f.store.transaction():
            f._store_node(p)
        f.store.close()
        f2 = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=KINDS)
        x2 = f2.sub_nodes[0].sub_nodes[0]
        (q,) = x2.sub_nodes
        assert q.check_outcome() is PASSED
        calls.clear()
        answer["monos"], answer["hashes"] = monos, hashes
        run(x2.evaluate_to(stand_ins.agent(f2.conversation), False, "quick"))
        assert q.goal_hashes == tuple(hashes), k
        if sent is not None:
            assert [name for name, _ in calls] == ["TAT.Inductive.evaluate", "TAT.Inductive.check"], k
            [(_, ((_, record, proofs), _))] = calls[1:]
            assert record == q.monos.wire() and [proof is not None for proof in proofs] == sent, k
            q.drop_evaluation_job("ending")
        else:
            assert [name for name, _ in calls] == ["TAT.Inductive.evaluate"], k
            assert q.check_outcome() is PASSED and q.mark(M.BRIEFING, 0) == "valid definition", k
        f2.store.close()


def test_the_check_replays_every_lemma_s_stored_proof_in_one_call(monkeypatch):
    """§7: one call of `TAT.Inductive.check` with the input slot, the record
    and each lemma's proof in record order, None for one the product
    lacks."""
    f, x = forest(EV)
    (p,) = x.sub_nodes
    monos = Monos((), (MYORF_LEMMA, CHOOSE))
    evaluated(p, monos)
    calls = stand_ins.callbacks(monkeypatch, {"TAT.Inductive.check": lambda args: None})
    p.job().outcome = Succeeded({CHOOSE.goal(): PROOF})
    check = Proof_Check(p, None)
    run(check._start())
    [(name, ((slot, record, proofs), id))] = calls
    assert (name, slot, record, id) == ("TAT.Inductive.check", p.state.to_msgpack(), monos.wire(), check.id)
    assert proofs == [None, ("by (auto simp: le_fun_def)", 1, 2)]


def test_an_amend_with_the_same_goal_structure_carries_the_record_and_the_proofs():
    """§4: a renamed rule, a changed `kind` or `english` keeps
    `goal_structure()` and carries the outcome, `monos` and
    `failed_obligation` — on the carried node, not yet evaluated, the
    failure block names the same lemma —; a changed premise, `for_any`,
    abbreviation, conclusion or constant carries none; `fixed_parameters`
    is never carried."""
    f, x = forest(EV)
    (p,) = x.sub_nodes
    evaluated(p, Monos((), (MYORF_LEMMA, CHOOSE)))
    p.failed_obligation = CHOOSE.goal()
    with_proof(p, M.READY_CLEAN, Failed("gave up", "refute"))
    for kept in (EV | {"english": "Even naturals"}, EV | {"kind": "coinductive"},
                 EV | {"inductive_rules": [rule("z", "ev 0", english="Zero"), EV["inductive_rules"][1]]}):
        (p2,) = run(locked(f, edit.amend(x.sub_nodes[0], [kept])))
        assert p2.goal_structure() == p.goal_structure() and p2.job().outcome == Failed("gave up", "refute")
        assert (p2.monos, p2.failed_obligation, p2.fixed_parameters) == (p.monos, CHOOSE.goal(), None)
        assert p2.message()[4] == p.monos.wire() and p2.job().failure_header(p2.job().outcome) == (
            "`choose :: bool ⇒ bool ⇒ bool ⇒ bool` may not be monotone in its second argument, which"
            " `coinductive_ev` requires:" if kept["kind"] == "coinductive" else
            "`choose :: bool ⇒ bool ⇒ bool ⇒ bool` may not be monotone in its second argument, which"
            " `inductive_ev` requires:")
        assert f.store.get(p2.identity, "failed_obligation") == CHOOSE.goal()
    inv(f)
    suc = {"english": "The successor of an even number is even", "conclusion": "ev (Suc n)",     # EV's
           "premises": ("myorf (ev n) (ev n)",), "for_any": ("n",)}
    for changed in (EV | {"inductive_rules": [EV["inductive_rules"][0], rule("suc", **suc | {"premises": ("ev n",)})]},
                    EV | {"inductive_rules": [EV["inductive_rules"][0],
                                              rule("suc", **suc | {"for_any": ({"name": "n", "type": "nat"},)})]},
                    EV | {"inductive_rules": [EV["inductive_rules"][0], rule("suc", **suc, abbrevs=(("?m", "n"),))]},
                    EV | {"inductive_rules": [rule("zero", "ev (0::nat)"), EV["inductive_rules"][1]]},
                    EV | {"constants": [{"name": "ev", "type": "int ⇒ bool"}]},
                    EV | {"constants": [{"name": "ev", "type": "nat ⇒ bool", "syntax": {"form": "infixl", "symbol": "⊕", "priority": 65}}]}):
        f, x = forest(EV)
        (p,) = x.sub_nodes
        evaluated(p, Monos((), (MYORF_LEMMA, CHOOSE)))
        p.failed_obligation, p.job().outcome = CHOOSE.goal(), PROVED_EV
        (p3,) = run(locked(f, edit.amend(p, [changed])))
        assert p3.job().outcome is NOT_STARTED and (p3.monos, p3.failed_obligation) == (None, None), changed
        inv(f)


def test_the_jobs_blocks_and_the_owing_line_print_as_section_8_shows():
    """§8: a focus's owing line and the line telling the agent to call
    `construct`; under `recall` the failure block and the refutation block
    naming the failed lemma; the lemmas never printed."""
    [*_, quickview, failed, refuted] = fenced_blocks(DI, "8.")
    f, x = forest(EV)
    (p,) = x.sub_nodes
    me = stand_ins.agent(f.conversation)
    me.seen.add((p.identity, "fields"))                                              # the agent wrote the node
    evaluated(p, Monos((), (MYORF_LEMMA,)))
    assert f.render(p, M.Relative_Focus(frozenset({p}), 0), me).splitlines() == quickview
    p.failed_obligation = MYORF_LEMMA.goal()
    with_proof(p, M.READY_CLEAN, Failed(failed[-1].strip()))
    assert f.render(p, M.RECALL, me).splitlines() == failed
    f, x = forest(EV | {"inductive_rules": [EV["inductive_rules"][0],
                                            rule("suc", "ev (Suc n)", english="The successor of an even number is even",
                                                 premises=("myimpf (ev n) False",), for_any=("n",))]})
    (q,) = x.sub_nodes
    evaluated(q, Monos((), (replace(FIRST, head=term("myimpf")),)))
    q.failed_obligation = q.monos.lemmas[0].goal()
    with_proof(q, M.READY_CLEAN, Failed(refuted[-1].strip(), "refute"))
    assert f.render(q, M.RECALL, stand_ins.agent(f.conversation)).splitlines() == refuted
    assert "ev_mono_" not in f.render(q, M.RECALL, stand_ins.agent(f.conversation))


def test_the_emitted_lemmas_and_monos_line_are_section_5_s():
    """§5's second block: the lemma in `Theorem`'s long form, `sorry` until
    the proof stands, `by stored_proof` for every lemma then; the `monos`
    line, the equations first, inside a `Concept_Block`, a concept's block or a
    `ConceptContext`, each lemma in its local form; under the empty set no
    `monos` line."""
    [_, block, _, _] = fenced_blocks(DI, "5.")
    f, x = forest(EV5)
    (p,) = x.sub_nodes
    x.keywords = frozenset()
    evaluated(p, Monos((term("myor_def"),), (MYORF_LEMMA,)))
    p.goal_hashes = (HASH,)                                          # recorded by the evaluation
    assert emitted(p) == block
    with_proof(p, M.READY_CLEAN, PROVED_EV, PASSED)
    assert emitted(p) == [*block[:4], "  by stored_proof", *block[5:]]
    evaluated(p, Monos((), (MYORF_LEMMA, CHOOSE)))
    p.goal_hashes = (HASH, "1" * 16)
    with_proof(p, M.READY_CLEAN, Succeeded({**PROVED_EV.product, CHOOSE.goal(): PROOF}), PASSED)
    lines = emitted(p)
    assert lines[5:9] == ["lemma ev_mono_2_:", "  fixes c1 :: bool and P :: bool and Q :: bool and c3 :: bool",
                          '  shows "P ≤ Q ⟹ choose c1 P c3 ≤ choose c1 Q c3"', "  by stored_proof"]
    assert lines[-1] == "monos ev_mono_ ev_mono_2_"
    for concept_block in insert(f, x, 1, [CONCEPT_BLOCK | {"children": [EV5]},
                                          {"kind": "concept_context", "target": "monoid", "children": [EV5]}]):
        (q,) = concept_block.sub_nodes
        evaluated(q, Monos((term("myor_def"),), (MYORF_LEMMA, CHOOSE)))
        assert emitted(q)[-1] == "monos myor_def ev_mono_[of_concept] ev_mono_2_[of_concept]"
    evaluated(p, Monos((), ()))
    assert emitted(p)[1].startswith("inductive ev") and not any(line.startswith("monos") for line in emitted(p))


# --- the detection (§6), on a raw ML process ---------------------------------

DETECT_ML = [str(ROOT / "ML" / f) for f in ("TAT_Framework.ML", "TAT_Common_Nodes.ML")] + [
    str(ROOT / "Isabelle_Std" / "ML" / f)
    for f in ("TAT_Proof_Obligation.ML", "TAT_Mixfix.ML", "TAT_Subscript_Syntax.ML", "TAT_Theorem.ML",
              "TAT_Inductive.ML")]

# What every case file below begins with: `AFTER`, the context's theory,
# `vars`, a rule's variables untyped; `marked_rules`, rules whose premises
# among the given ones are marked, without abbreviations; `abbreviated`,
# rules given each its abbreviations.
CASES_PRELUDE = AFTER + r"""
  val thy0 = Context.the_theory (Context.the_generic_context ());
  fun vars names = map (fn x => (x, NONE : string option)) names;
  fun premises marked = map (fn p => (p : string, member (op =) marked p));
  fun marked_rules marked =
    map (fn (name, concl, prems, for_any) => (name, concl, premises marked prems, for_any, [] : (string * string) list));
  fun abbreviated abbrevss rules = map2 (fn (n, c, p, f, _) => fn a => (n, c, p, f, a)) rules abbrevss;
"""


async def cases_output(harness, tmp_path, cases: str, done: str) -> list[str]:
    """The lines `cases` writes after `CASES_PRELUDE`: on a raw process of
    `TAT_Std`, the structure's files evaluated from source and then the
    cases inside the context of a theory on the heap's top theory; asserted
    to reach the line `done`."""
    file = tmp_path / "cases.ML"
    file.write_text(CASES_PRELUDE + cases)
    files = ", ".join(ml_string(f) for f in [*DETECT_ML, str(file)])
    r = await ml_process(harness, f"val _ = in_theory thy0 [{files}];", logic="TAT_Std", base="TAT_Std.TAT_Std")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and done in lines, (r.stdout[-3000:], r.stderr[-3000:])
    return lines


DETECT_CASES = r"""
  fun lthy text = Toplevel.context_of (state_after thy0 text);
  val top = lthy "";
  val in_L = lthy "locale L = fixes r :: \"'a \<Rightarrow> 'a \<Rightarrow> bool\"\ncontext L begin";
  fun detected label ctxt constants rules =
    let val definition = ("inductive", map (fn (n, T) => (n, SOME T, NONE)) constants, rules, NONE, [])
        val args = TAT_Inductive.args ctxt definition []
        val (run, notice) = TAT_Inductive.detect (TAT_Inductive.read ctxt args) (map #2 (TAT_Inductive.parsed ctxt args))
    in writeln (label ^ ": [" ^ commas run ^ "] [" ^ commas notice ^ "]") end;
  fun case_ label ctxt constants rules = detected label ctxt constants (marked_rules [] rules);
  val starT = "('a \<Rightarrow> 'a \<Rightarrow> bool) \<Rightarrow> 'a \<Rightarrow> 'a \<Rightarrow> bool";
  val star = [("refl", "star r x x", [], []), ("step", "star r x z", ["r x y", "star r y z"], [])];
  val _ = case_ "a" top [("star", starT)] star;
  val _ = case_ "b" in_L [("star", starT)] star;
  val _ = case_ "c" top [("p", "nat \<Rightarrow> bool"), ("q", "int \<Rightarrow> bool")] [("p0", "p n", [], []), ("q0", "q n", [], [])];
  val _ = case_ "d" top [("star", starT), ("Q", "nat \<Rightarrow> bool")] star;
  val _ = case_ "e" top [("p", "nat \<Rightarrow> nat \<Rightarrow> bool")] [("a", "p 0 n", [], []), ("b", "p 0 (Suc n)", ["p 0 n"], [])];
  val _ = case_ "f" top [("p", "'a \<Rightarrow> 'a \<Rightarrow> bool")] [("a", "p x x", [], []), ("b", "p x x", ["p x x"], [])];
  val _ = case_ "g" top [("p", "nat \<Rightarrow> 'a \<Rightarrow> bool")] [("a", "p 0 c", [], []), ("b", "p (Suc 0) c", [], [])];
  val _ = case_ "h" top [("star", "'a \<Rightarrow> 'a \<Rightarrow> ('a \<Rightarrow> 'a \<Rightarrow> bool) \<Rightarrow> bool")]
    [("refl", "star x x r", [], []), ("step", "star x z r", ["r x y", "star y z r"], [])];
  val _ = case_ "i" top [("acc", "('a \<Rightarrow> 'a \<Rightarrow> bool) \<Rightarrow> 'a \<Rightarrow> bool")]
    [("intro", "acc r x", ["\<forall>y. r y x \<longrightarrow> acc r y"], [])];
  val _ = case_ "j" top [("p", "nat \<Rightarrow> nat \<Rightarrow> bool")] [("a", "p x 0", [], []), ("b", "p x (Suc n)", ["\<forall>y. p y n"], [])];
  val _ = case_ "l" top [("p", "nat \<Rightarrow> 'a \<Rightarrow> 'a \<Rightarrow> bool")]
    [("a", "p 0 r r", [], []), ("b", "p (Suc n) r r", ["p n r r"], [])];
  val _ = case_ "m" top [("A", "nat \<Rightarrow> bool")] [("a", "A r", [], []), ("b", "\<And>r. A r", ["A r"], [])];
  val _ = case_ "o" top [("A", "nat \<Rightarrow> bool")] [("a", "\<And>r. A r", [], [])];
  val _ = case_ "p" in_L [("A", "('a \<Rightarrow> 'a \<Rightarrow> bool) \<Rightarrow> bool")] [("a", "\<And>r. A r", [], [])];
  val _ = case_ "q" top [("le", "nat \<Rightarrow> nat \<Rightarrow> bool")] [("a", "le 0 _", [], [])];
  val _ = case_ "r" top [("p", "nat \<Rightarrow> bool")] [("a", "p size", [], [("size", SOME "nat")])];
  val two_F = lthy ("consts f1 :: \"nat \<Rightarrow> bool\" f2 :: \"int \<Rightarrow> bool\"\n" ^
    "notation f1 (\"F _\" [100] 100) and f2 (\"F _\" [100] 100)");
  val _ = case_ "s" two_F [("p", "bool \<Rightarrow> bool")] [("a", "p (F x)", [], [("x", SOME "nat")])];
  val _ = detected "t" top [("star", starT)]
    (abbreviated [[], [("?q", "star r y z")]] (marked_rules [] [hd star, ("step", "star r x z", ["r x y \<and> ?q"], [])]));
  val _ = case_ "u" top [("p", "nat \<Rightarrow> bool")] [("a", "p _", [], [])];
  val _ = writeln "DETECT DONE";
"""


DETECTED = ["a: [r] []", "b: [] []", "c: [] []", "d: [] []", "e: [] []", "f: [x] []", "g: [] []", "h: [] [r]",
            "i: [r] []", "j: [] []", "l: [] [r]", "m: [] []", "o: [] []", "p: [] []",
            "q: [] []", "r: [size] []", "s: [] []", "t: [r] []", "u: [] []"]


@pytest.mark.isabelle(deadline=300)
async def test_the_detection_answers_the_table(std_harness, tmp_path):
    """§6's detection, `TAT_Inductive.detect`, on rows each measured by
    probe: (a) `star`'s `r` leads; (b) a context fixing `r` makes it no
    rule's variable; (c) the same name at two types; (d) a predicate with
    no occurrence; (e) a constant argument; (f) a variable twice; (g) a
    predicate no premise mentions draws no notice; (h) `r` last, the
    notice; (i) an occurrence under a quantifier; (j) a varying first
    argument; (l) a variable common at two later positions, named once; (m)
    a `⋀` inside a conclusion kept apart from the rule's variable of the
    same name; (o) a conclusion's own `⋀` no rule variable; (p) the same where
    the context fixes `r`; (q) a dummy pattern in a conclusion and (r) a
    `for_any` variable named like a constant, each read as the command
    reads it; (s) ambiguous notation that a `for_any` type resolves; (t)
    an occurrence inside an abbreviation; (u) a dummy pattern, the one
    occurrence's first argument, no rule's variable."""
    lines = await cases_output(std_harness, tmp_path, DETECT_CASES, "DETECT DONE")
    assert [line for line in lines if line[:1] in "abcdefghijklmnopqrstu" and line[1:3] == ": "] == DETECTED, lines


# --- the variable checks (§6; COMMON.md §4), on a raw ML process

RUN_CASES = r"""
  val top = state_after thy0 "";
  fun ran label st constants rules =
    let val definition = ("inductive", map (fn (n, T) => (n, SOME T, NONE)) constants, rules, NONE, [])
    in writeln (label ^ ": " ^
      ((case TAT_Inductive.run definition st of
         TAT_Framework.Accepted (_, (run, notice, _, _, _, _)) => "Accepted [" ^ commas run ^ "] [" ^ commas notice ^ "]"
       | TAT_Framework.Refused messages => "Refused " ^ space_implode " | " messages)
       handle ERROR m => "ERROR " ^ m))
    end;
  fun case_ label st constants rules = ran label st constants (marked_rules [] rules);
  fun case_abbrevs label st constants rules abbrevss = ran label st constants (abbreviated abbrevss (marked_rules [] rules));
  val p = [("p", "nat \<Rightarrow> bool")];
  val ord = [("x", SOME "'a::order")];
  val length_w = ("b", "p (length (w :: 'a list))", [] : string list, vars ["w"]);
  val _ = case_ "A" top p [("a", "p 0", [], ord), length_w];
  val _ = case_ "B" top p [("a", "p (size [x])", [], ord)];
  val _ = case_ "C" top p [("a", "p (size [x])", [], ord), length_w];
  val _ = case_ "D" top p [("a", "p (if _ then x else 1)", [], [("x", SOME "nat")])];
  val _ = case_ "E" top p [("a", "p (if _ then x else 1)", [], [("x", SOME "nat"), ("y", NONE)])];
  val _ = case_ "F" top p [("a", "p w", [], [("w", SOME "nat")]), ("b", "p 0", [], [("w", SOME "nat")])];
  val _ = case_ "G" top p [("a", "p 0", ["x > (0::nat)"], vars ["x"])];
  val _ = case_ "H" top p [("a", "\<And>r. p r", [], vars ["r"])];
  val _ = case_ "I" top p [("a", "\<And>r. p r", ["p r"], vars ["r"])];
  val _ = case_ "J" top p [("a", "p u", [], vars ["x", "u", "y"]), ("b", "p 0", [], []), ("c", "p 1", [], vars ["z"])];
  val _ = case_ "M" top p [("a", "p size", [], [("size", SOME "nat")])];
  val _ = case_ "N" top p [("a", "p u", [], vars ["b", "u", "a"]), ("b", "p 0", [], vars ["d"]),
                           ("c", "p 1", [], vars ["c"])];
  val _ = case_ "O" top p [("a", "p 0", [], []), ("b", "p (Suc n)", ["is_evn n"], vars ["n"])];
  val _ = case_ "P" top p [("a", "p 0", [], []), ("b", "p x", ["y < x"], [])];
  val _ = case_ "Q" top p [("a", "p m", [], vars ["n"]), ("b", "p n", ["k < n"], vars ["n"])];
  val _ = case_ "R" top p [("a", "p (if _ then x else 1)", [], [])];
  val _ = case_ "S" top p [("a", "\<And>r. p r", [], [])];
  val _ = case_ "T" (state_after thy0 "context fixes k :: nat begin") p [("a", "p k", [], [])];
  val _ = case_abbrevs "U" top p [("a", "p ?n", [], vars ["n"])] [[("?n", "Suc n")]];
  val _ = case_abbrevs "V" top p [("a", "p ?n", [], [])] [[("?n", "Suc m")]];
  val _ = case_abbrevs "W" top p [("a", "p 0", [], vars ["n"])] [[("?n", "Suc n")]];
  val starT = "('a \<Rightarrow> 'a \<Rightarrow> bool) \<Rightarrow> 'a \<Rightarrow> 'a \<Rightarrow> bool";
  val same_star = [("refl", "star r x x", [], vars ["r", "x"]),
                   ("step", "star r x z", ["r x y", "star (same r) y z"], vars ["r", "x", "y", "z"])];
  val _ = case_ "X" (state_after thy0 ("abbreviation (input) same :: \"" ^ starT ^ "\" where \"same r \<equiv> r\""))
    [("star", starT)] same_star;
  val _ = case_ "Y" (state_after thy0 ("definition same :: \"" ^ starT ^ "\" where \"same r = r\""))
    [("star", starT)] same_star;
  val _ = case_ "Z" top p [("a", "p _", [], [])];
  val _ = writeln "RUN DONE";
"""


@pytest.mark.isabelle(deadline=300)
async def test_the_variable_checks_answer_the_table(std_harness, tmp_path):
    """§6's variable checks, through `TAT_Inductive.run`.  Unused, COMMON
    §4: (A) a rule's `x :: 'a::order` beside a rule on `'a list`, refused
    by the check, not by a sort clash; (B, C) the same `x` used, alone and
    beside that rule, accepted; (D) a dummy pattern beside a used variable,
    and (E) with an unused one; (F) a rule's unused `w` while another rule
    uses a `w`; (G) a variable a premise alone uses; (H) a variable only
    under the conclusion's own `⋀`, and (I) the same used by a premise; (J)
    COMMON §4's sentence of two rules; (M) a variable named like a
    constant; (N) three groups, each in its list's
    order.  Undeclared: (O) §6's sentence of one variable and (P) of two,
    alphabetical; (Q) two rules, one line each, before the unused
    variable's; (R) beside a dummy pattern, which is none; (S) a variable
    the conclusion's own `⋀` binds is none, (T) nor one the context
    fixes.  Abbreviations: (U) a variable only an abbreviation uses is used,
    and (V) undeclared there, refused; (W) one only an unused abbreviation
    uses is not.  The parameters follow the reading: `star`'s `r` in a
    premise `star (same r) y z`, (X) a parameter where `same` is an input
    abbreviation, (Y) none where it is a definition; (Z) a dummy pattern as
    the one occurrence's argument is none."""
    [two_rules] = [line for line in fenced_lines(DOCS / "node_classes" / "COMMON.md", "4.")
                   if line.startswith("The field `inductive_rules")]
    [[one_undeclared, two_undeclared]] = [b for b in fenced_blocks(DI, "6.") if b[0].startswith("Undeclared")]
    lines = await cases_output(std_harness, tmp_path, RUN_CASES, "RUN DONE")

    def unused(rule, name):
        return f"The field `inductive_rules[{rule}].statement.for_any` declares `{name}`, but it is not used."

    def undeclared(rule, name):
        return one_undeclared.replace("is_evn", name).replace("[1]", f"[{rule}]")
    assert [line for line in lines if line[:1] in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" and line[1:3] == ": "] == [
        "A: Refused " + unused(0, "x"), "B: Accepted [] []", "C: Accepted [] []", "D: Accepted [] []",
        "E: Refused " + unused(0, "y"), "F: Refused " + unused(1, "w"), "G: Accepted [] []", "H: Refused " + unused(0, "r"),
        "I: Accepted [] []", "J: Refused " + two_rules,
        "M: Accepted [size] []",
        "N: Refused The field `inductive_rules[0].statement.for_any` declares `b` `a`, the field "
        "`inductive_rules[1].statement.for_any` declares `d`, and the field `inductive_rules[2].statement.for_any` "
        "declares `c`, but they are not used.",
        "O: Refused " + one_undeclared, "P: Refused " + two_undeclared,
        "Q: Refused " + " | ".join((undeclared(0, "m"), undeclared(1, "k"), unused(0, "n"))),
        "R: Refused " + undeclared(0, "x"), "S: Accepted [] []", "T: Accepted [] []", "U: Accepted [] []",
        "V: Refused " + undeclared(0, "m"), "W: Refused " + unused(0, "n"), "X: Accepted [r] []",
        "Y: Accepted [] []", "Z: Accepted [] []"], lines


# --- the monotonicity facts (§6), on a raw ML process

MONOS_CASES = r"""
  val st1 = state_after thy0 (cat_lines [
    "definition myor :: \"bool \<Rightarrow> bool \<Rightarrow> bool\" where \"myor a b = (a \<or> b)\"",
    "definition myimp :: \"bool \<Rightarrow> bool \<Rightarrow> bool\" where \"myimp a b = (a \<longrightarrow> b)\"",
    "fun myorf :: \"bool \<Rightarrow> bool \<Rightarrow> bool\" where \"myorf a b = (a \<or> b)\"",
    "definition myor2 :: \"bool \<Rightarrow> bool \<Rightarrow> bool\" where \"myor2 = (\<lambda>a b. a \<or> b)\"",
    "fun myall :: \"('a \<Rightarrow> bool) \<Rightarrow> 'a list \<Rightarrow> bool\" where \"myall P [] = True\" | \"myall P (x # xs) = (P x \<and> myall P xs)\"",
    "fun pick :: \"nat \<Rightarrow> 'a \<Rightarrow> 'a \<Rightarrow> 'a\" where \"pick 0 a b = a\" | \"pick (Suc k) a b = b\"",
    "fun wrq :: \"('a \<Rightarrow> bool) \<Rightarrow> 'a \<Rightarrow> bool\" where \"wrq p x = p x\"",
    "fun le_or :: \"'a::linorder \<Rightarrow> 'a \<Rightarrow> bool \<Rightarrow> bool\" where \"le_or x y b = (x \<le> y \<and> b)\"",
    "fun h :: \"bool \<Rightarrow> 'b \<Rightarrow> bool\" where \"h b x = b\"",
    "definition wrap :: \"bool \<Rightarrow> bool\" where \"wrap a = myorf a False\""]);
  val st_abbrev = state_after (Toplevel.theory_of st1)
    "abbreviation orf' :: \"bool \<Rightarrow> bool \<Rightarrow> bool\" where \"orf' a b \<equiv> myorf b a\"";
  val st_fun = state_after thy0
    "fun myor :: \"bool \<Rightarrow> bool \<Rightarrow> bool\" where \"myor a b = (a \<or> b)\"";
  fun definition kind constants rules monos =
    (kind, map (fn (n, T) => (n, SOME T, NONE)) constants,
     marked_rules [] (map (fn (n, c, p, vs) => (n, c, p, map (rpair NONE) vs)) rules), monos, []);
  val E = [("ev", "nat \<Rightarrow> bool")];
  fun one' vs p = (E, [("zero", "ev 0", [], []), ("suc", "ev (Suc n)", [p], "n" :: vs)]);
  fun one p = one' [] p;
  fun two p1 p2 = (E, [("zero", "ev 0", [], []), ("s1", "ev (Suc n)", [p1], ["n"]), ("s2", "ev (Suc (Suc n))", [p2], ["n"])]);
  fun bare kind (cs, rules) st =
    let val ctxt = Toplevel.context_of st
        val d = definition kind cs rules NONE
        val args0 = TAT_Inductive.args ctxt d []
        val (found, _) = TAT_Inductive.detect (TAT_Inductive.read ctxt args0) (map #2 (TAT_Inductive.parsed ctxt args0))
    in TAT_Framework.apply_transition (TAT_Inductive.definition_transition (kind = "coinductive")
         (TAT_Inductive.args ctxt d found) []) st end;
  fun lemma_line ({name, statement, variables, head, positions, typ} : TAT_Inductive.lemma) =
    "  " ^ name ^ ": fixes " ^ space_implode " and " (map (fn (x, T) => x ^ " :: " ^ T) variables) ^
    " shows " ^ statement ^ " | " ^ head ^ " at " ^ commas (map string_of_int positions) ^
    (case typ of SOME T => " :: " ^ T | NONE => "");
  fun show label kind (a as (cs, rules)) monos st =
    (case TAT_Inductive.run (definition kind cs rules monos) st of
      TAT_Framework.Accepted (_, (_, _, (eqs, lemmas), _, _, _)) =>
        writeln (cat_lines ((label ^ ": Accepted [" ^ commas eqs ^ "]") :: map lemma_line lemmas))
    | TAT_Framework.Refused messages =>
        writeln (label ^ ": Refused, " ^
          (case bare kind a st of
            TAT_Framework.Refused own => if own = messages then "the command's own messages" else "OTHER: " ^ hd messages
          | TAT_Framework.Accepted _ => "the command accepted: " ^ hd messages)));
  fun case_ label a = show label "inductive" a NONE st1;
  val _ = case_ "A" (one "myor (ev n) False");
  val _ = show "A'" "coinductive" (one "myor (ev n) False") NONE st1;
  val _ = case_ "C" (one "myimp (ev n) False");
  val _ = case_ "H" (one "ev n = False");
  val _ = case_ "E" (one "wrap (ev n)");
  val _ = case_ "I" (one "myor2 (ev n) False");
  val _ = case_ "K" (two "myall (\<lambda>m. ev m) [n]" "myall (\<lambda>b. b \<and> ev n) [True]");
  val _ = case_ "L" (one "myorf (ev n) (ev n)");
  val _ = case_ "O" ([("evr", "(bool \<Rightarrow> bool) \<Rightarrow> nat \<Rightarrow> bool")],
    [("zero", "evr r 0", [], ["r"]), ("suc", "evr r (Suc n)", ["r (evr r n)"], ["r", "n"])]);
  val _ = case_ "S1" (one "n \<in> {m. ev m}");
  val _ = case_ "T" (one "sup (ev n) False");
  val _ = case_ "X1" ([("pa", "nat \<Rightarrow> nat \<Rightarrow> bool"), ("pb", "nat \<Rightarrow> nat \<Rightarrow> bool")],
    [("a0", "pa 0 0", [], []), ("b0", "pb 0 0", [], []),
     ("main", "pa (length xs) (length ys)",
       ["\<forall>i<length xs. case_sum (pa \<circ> (f::nat\<Rightarrow>nat)) (pb \<circ> (g::nat\<Rightarrow>nat)) (xs ! i) (ys ! i)"],
       ["xs", "ys", "f", "g"])]);
  val _ = case_ "X6" (one' ["xs"] "case xs of [] \<Rightarrow> True | y # ys \<Rightarrow> ev y");
  val _ = case_ "X7" (one "pick n (ev n) False");
  val _ = case_ "X13" (one "sup ev (\<lambda>_. False) n");
  val _ = case_ "Y2" (one "case n of 0 \<Rightarrow> True | Suc m \<Rightarrow> ev m");
  val _ = case_ "J2a" ([("evp", "'a list \<Rightarrow> bool")],
    [("nil", "evp []", [], []), ("cons", "evp (x # xs)", ["myall (wrq evp) [xs]"], ["x", "xs"])]);
  val _ = case_ "C1" ([("sorted_p", "'a::linorder list \<Rightarrow> bool")],
    [("nil", "sorted_p []", [], []), ("one", "sorted_p [x]", [], ["x"]),
     ("cons", "sorted_p (x # y # ys)", ["le_or x y (sorted_p (y # ys))"], ["x", "y", "ys"])]);
  val _ = case_ "C2" ([("evp", "'a::order list \<Rightarrow> bool")],
    [("nil", "evp []", [], []),
     ("cons", "evp (x # xs)", ["case xs of [] \<Rightarrow> True | y # ys \<Rightarrow> evp ys"], ["x", "xs"])]);
  val _ = case_ "LA" (one' ["xs"] "list_all (h (ev n)) (xs :: nat list)");
  val _ = show "M" "inductive" (one "myorf False (ev n)") NONE st_abbrev;
  val _ = show "M'" "inductive" (one "myorf (ev n) (ev n)") NONE st_abbrev;
  val _ = show "L'" "coinductive" (one "myorf (ev n) (ev n)") NONE st1;
  val _ = show "U" "inductive" (one "myor (ev n) False") (SOME (["myor_def"], [])) st_fun;
  val _ = show "V" "inductive" (one "ev n \<and> True") (SOME (["myor_def"], [])) st_fun;
  fun lemma_about c = {name = "ev_mono_", statement = "P \<le> Q \<Longrightarrow> " ^ c ^ " P c2 \<le> " ^ c ^ " Q c2",
                       variables = [("P", "bool"), ("Q", "bool"), ("c2", "bool")], head = c, positions = [0], typ = NONE};
  val _ = show "W" "inductive" (one "myorf (ev n) (ev n)") (SOME ([], [lemma_about "myorg"])) st1;
  val _ = show "X" "inductive" (one "myor (ev n) False") (SOME ([], [lemma_about "myor"])) st1;
  val _ = show "Y" "inductive" (one "myor (ev n) False") (SOME ([], [])) st1;
  val TAT_Framework.Accepted (_, (_, _, (_, K_lemmas), _, _, _)) =
    TAT_Inductive.run (let val (cs, rules) = two "myall (\<lambda>m. ev m) [n]" "myall (\<lambda>b. b \<and> ev n) [True]"
                       in definition "inductive" cs rules NONE end) st1;
  val TAT_Framework.Accepted (K_goals, _) = TAT_Inductive.open_lemmas K_lemmas st1;
  fun admitted (ctxt, _) = can (Proof_Context.get_fact ctxt) (Facts.named "ev_mono_");
  val _ = writeln ("opened: " ^ commas (map (Value.print_bool o admitted) K_goals));
  val _ = writeln "MONOS DONE";
"""

# each row measured by probe (ai-artifacts/probes/monos/rev3), the verdicts its; a lemma's line: its fixes, its
# statement, then what the texts name
MONOS_TABLE = [
    r"A: Accepted [myor_def]",
    r"A': Accepted [myor_def]",
    r"C: Refused, the command's own messages",
    r"H: Refused, the command's own messages",
    r"E: Refused, the command's own messages",
    r"I: Accepted []",
    r"  ev_mono_: fixes P :: bool and Q :: bool and c2 :: bool shows P \<le> Q \<Longrightarrow> myor2 P c2 \<le> myor2 Q c2 | myor2 at 0",
    r"K: Accepted []",
    r"  ev_mono_: fixes P :: nat \<Rightarrow> bool and Q :: nat \<Rightarrow> bool and c2 :: nat list shows P \<le> Q \<Longrightarrow> myall P c2 \<le> myall Q c2 | myall at 0 :: (nat \<Rightarrow> bool) \<Rightarrow> nat list \<Rightarrow> bool",
    r"  ev_mono_2_: fixes P :: bool \<Rightarrow> bool and Q :: bool \<Rightarrow> bool and c2 :: bool list shows P \<le> Q \<Longrightarrow> myall P c2 \<le> myall Q c2 | myall at 0 :: (bool \<Rightarrow> bool) \<Rightarrow> bool list \<Rightarrow> bool",
    r"L: Accepted []",
    r"  ev_mono_: fixes P1 :: bool and Q1 :: bool and P2 :: bool and Q2 :: bool shows \<lbrakk>P1 \<le> Q1; P2 \<le> Q2\<rbrakk> \<Longrightarrow> myorf P1 P2 \<le> myorf Q1 Q2 | myorf at 0, 1",
    r"O: Refused, the command's own messages",
    r"S1: Refused, the command's own messages",
    r"T: Accepted [sup_bool_def]",
    r"X1: Accepted []",
    r"  pa_mono_: fixes P1 :: nat \<Rightarrow> nat \<Rightarrow> bool and Q1 :: nat \<Rightarrow> nat \<Rightarrow> bool and P2 :: nat \<Rightarrow> nat \<Rightarrow> bool and Q2 :: nat \<Rightarrow> nat \<Rightarrow> bool and c3 :: nat + nat and c4 :: nat shows \<lbrakk>P1 \<le> Q1; P2 \<le> Q2\<rbrakk> \<Longrightarrow> (case c3 of Inl x \<Rightarrow> P1 x | Inr x \<Rightarrow> P2 x) c4 \<le> (case c3 of Inl x \<Rightarrow> Q1 x | Inr x \<Rightarrow> Q2 x) c4 | case_sum at 0, 1",
    r"  pa_mono_2_: fixes P :: nat \<Rightarrow> nat \<Rightarrow> bool and Q :: nat \<Rightarrow> nat \<Rightarrow> bool and c2 :: nat \<Rightarrow> nat and c3 :: nat and c4 :: nat shows P \<le> Q \<Longrightarrow> (P \<circ> c2) c3 c4 \<le> (Q \<circ> c2) c3 c4 | comp at 0",
    r"X6: Accepted []",
    r"  ev_mono_: fixes c1 :: bool and P :: nat \<Rightarrow> nat list \<Rightarrow> bool and Q :: nat \<Rightarrow> nat list \<Rightarrow> bool and c3 :: nat list shows P \<le> Q \<Longrightarrow> (case c3 of [] \<Rightarrow> c1 | x # xa \<Rightarrow> P x xa) \<le> (case c3 of [] \<Rightarrow> c1 | x # xa \<Rightarrow> Q x xa) | case_list at 1",
    r"X7: Accepted []",
    r"  ev_mono_: fixes c1 :: nat and P :: bool and Q :: bool and c3 :: bool shows P \<le> Q \<Longrightarrow> pick c1 P c3 \<le> pick c1 Q c3 | pick at 1",
    r"X13: Accepted []",
    r"  ev_mono_: fixes P :: nat \<Rightarrow> bool and Q :: nat \<Rightarrow> bool and c2 :: nat \<Rightarrow> bool and c3 :: nat shows P \<le> Q \<Longrightarrow> (P \<squnion> c2) c3 \<le> (Q \<squnion> c2) c3 | sup at 0",
    r"Y2: Accepted []",
    r"  ev_mono_: fixes c1 :: bool and P :: nat \<Rightarrow> bool and Q :: nat \<Rightarrow> bool and c3 :: nat shows P \<le> Q \<Longrightarrow> (case c3 of 0 \<Rightarrow> c1 | Suc x \<Rightarrow> P x) \<le> (case c3 of 0 \<Rightarrow> c1 | Suc x \<Rightarrow> Q x) | case_nat at 1",
    r"J2a: Accepted []",
    r"  evp_mono_: fixes P :: 'a::type list \<Rightarrow> bool and Q :: 'a::type list \<Rightarrow> bool and c2 :: 'a::type list list shows P \<le> Q \<Longrightarrow> myall P c2 \<le> myall Q c2 | myall at 0",
    r"  evp_mono_2_: fixes P :: 'a::type list \<Rightarrow> bool and Q :: 'a::type list \<Rightarrow> bool and c2 :: 'a::type list shows P \<le> Q \<Longrightarrow> wrq P c2 \<le> wrq Q c2 | wrq at 0",
    r"C1: Accepted []",
    r"  sorted_p_mono_: fixes c1 :: 'a::linorder and c2 :: 'a::linorder and P :: bool and Q :: bool shows P \<le> Q \<Longrightarrow> le_or c1 c2 P \<le> le_or c1 c2 Q | le_or at 2",
    r"C2: Accepted []",
    r"  evp_mono_: fixes c1 :: bool and P :: 'a::order \<Rightarrow> 'a::order list \<Rightarrow> bool and Q :: 'a::order \<Rightarrow> 'a::order list \<Rightarrow> bool and c3 :: 'a::order list shows P \<le> Q \<Longrightarrow> (case c3 of [] \<Rightarrow> c1 | x # xa \<Rightarrow> P x xa) \<le> (case c3 of [] \<Rightarrow> c1 | x # xa \<Rightarrow> Q x xa) | case_list at 1",
    r"LA: Accepted []",
    r"  ev_mono_: fixes P :: bool and Q :: bool and c2 :: nat shows P \<le> Q \<Longrightarrow> h P c2 \<le> h Q c2 | h at 0",
    r"M: Accepted []",
    r"  ev_mono_: fixes c1 :: bool and P :: bool and Q :: bool shows P \<le> Q \<Longrightarrow> orf' P c1 \<le> orf' Q c1 | orf' at 0",
    r"M': Accepted []",
    r"  ev_mono_: fixes P1 :: bool and Q1 :: bool and P2 :: bool and Q2 :: bool shows \<lbrakk>P1 \<le> Q1; P2 \<le> Q2\<rbrakk> \<Longrightarrow> orf' P2 P1 \<le> orf' Q2 Q1 | orf' at 0, 1",
    r"L': Accepted []",
    r"  ev_mono_: fixes P1 :: bool and Q1 :: bool and P2 :: bool and Q2 :: bool shows \<lbrakk>P1 \<le> Q1; P2 \<le> Q2\<rbrakk> \<Longrightarrow> myorf P1 P2 \<le> myorf Q1 Q2 | myorf at 0, 1",
    r"U: Accepted []",
    r"  ev_mono_: fixes P :: bool and Q :: bool and c2 :: bool shows P \<le> Q \<Longrightarrow> myor P c2 \<le> myor Q c2 | myor at 0",
    r"V: Accepted []",
    r"W: Accepted []",
    r"  ev_mono_: fixes P1 :: bool and Q1 :: bool and P2 :: bool and Q2 :: bool shows \<lbrakk>P1 \<le> Q1; P2 \<le> Q2\<rbrakk> \<Longrightarrow> myorf P1 P2 \<le> myorf Q1 Q2 | myorf at 0, 1",
    r"X: Accepted []",
    r"  ev_mono_: fixes P :: bool and Q :: bool and c2 :: bool shows P \<le> Q \<Longrightarrow> myor P c2 \<le> myor Q c2 | myor at 0",
    r"Y: Accepted [myor_def]",
    r"opened: false, true",
]


@pytest.mark.isabelle(deadline=600)
async def test_the_monotonicity_facts_answer_the_table(std_harness, tmp_path):
    """§6's steps 3 to 6 through `TAT_Inductive.run`, the input state's
    theory holding the functions the rules apply: (A) `myor` by
    `definition`, its equation; (A') the same under `coinductive`; (C) an
    equation added and the definition still refused, and (H) a head
    dropped at step 4, and (E) a definition hiding `myorf`, refused at step
    6, each with the command's own messages; (I) a
    lambda-form definition the `mono` attribute refuses, a lemma; (K) a
    head at two type instances, two lemmas, the texts with its type; (L)
    `myorf` by `fun`, one lemma over two positions; (O) a `for` parameter
    as head and (S1) a set position, refused; (T) `sup` at `bool`,
    `sup_bool_def` alone of its entries; (X1) mutual predicates, `comp`
    refused its definition and `case_sum` over two positions; (X6, X7,
    Y2) the shapes that ran forever before the fixes; (X13) `sup` at a
    function type, a lemma; (J2a) a polymorphic predicate, a partial
    application; (C1, C2) a sorted type variable read back at its sort;
    (LA) `h` used at `nat` under `list_all`; (M, M') `myorf` where an
    abbreviation writes it with its arguments exchanged, the texts the
    abbreviation's; (L') a `coinductive` definition needing a lemma.  Records that no longer work, decided
    again: (U) an equation the context no longer has, `myor` now by `fun`,
    a lemma about `myor`; (V) the same where the command as written goes
    through, the empty set; (W) a lemma whose constant is gone, refused at
    its opening, never read as a variable; (Y) the empty set refused, the
    equation found.  A record that works never decided again: (X) a lemma
    about `myor` where a decision would take `myor_def`.  Last, the opening function:
    the second lemma's goal opened with the first admitted."""
    lines = await cases_output(std_harness, tmp_path, MONOS_CASES, "MONOS DONE")
    rows = [line for line in lines
            if re.match(r"[A-Z][A-Za-z0-9']*: |  [a-z_0-9]+_mono_[0-9_]*: |opened: ", line)]
    assert rows == MONOS_TABLE, rows


# --- structures, a concept's block and an instance's context (§5, §6; COMMON.md §4), on a raw ML process

CONCEPT_CASES = r"""
  val st0 = state_after thy0 (cat_lines [
    "declare [[quick_and_dirty]]",
    "concept 'a monoid = carrier :: \"'a set\" + mult :: \"'a \<Rightarrow> 'a \<Rightarrow> 'a\" (infixl \"*\" 70)",
    "  + assumes closed: \"x \<in> carrier \<Longrightarrow> y \<in> carrier \<Longrightarrow> x * y \<in> carrier\" for x y",
    "concept 'a group = \"'a monoid\" + inv :: \"'a \<Rightarrow> 'a\"",
    "fun myorf :: \"bool \<Rightarrow> bool \<Rightarrow> bool\" where \"myorf True b = True\" | \"myorf False b = b\""]);
  val in_block = state_after (Toplevel.theory_of st0) (cat_lines [
    "context monoid begin",
    "definition both :: \"bool \<Rightarrow> 'a \<Rightarrow> bool\" where \"both P x = (P \<and> x \<in> carrier)\"",
    "fun inside :: \"bool \<Rightarrow> 'a \<Rightarrow> bool\" where \"inside True x = (x \<in> carrier)\" | \"inside False x = False\""]);
  val in_group = state_after (Toplevel.theory_of in_block) "context group begin";
  val in_instance = state_after (Toplevel.theory_of st0) (cat_lines [
    "concept_instance capped: monoid where carrier = \"{0..n}\" (transparent) mult = \"max\" (transparent)",
    "  if nonneg: \"0 \<le> n\" for n :: int sorry",
    "context capped begin"]);
  fun definition constants structures rules monos =
    ("inductive", map (fn (n, T, mx) => (n, SOME T, mx)) constants, marked_rules structures rules, monos, [])
    : TAT_Inductive.definition;
  fun syntax_line syntaxes = "  syntax " ^ commas (map (the_default "none") syntaxes);
  fun lemma_line ({name, statement, head, positions, ...} : TAT_Inductive.lemma) =
    "  " ^ name ^ ": " ^ statement ^ " | " ^ head ^ " at " ^ commas (map string_of_int positions);
  fun tried label st d =
    ((case TAT_Inductive.run d st of
       TAT_Framework.Accepted (st', (params, notice, (equations, lemmas), syntaxes, _, _)) =>
         (writeln (cat_lines ((label ^ ": Accepted [" ^ commas params ^ "] [" ^ commas notice ^ "] [" ^
            commas equations ^ "]") :: map lemma_line lemmas @ [syntax_line syntaxes]));
          SOME (st', (params, (equations, lemmas))))
     | TAT_Framework.Refused messages => (writeln (label ^ ": Refused " ^ space_implode " | " messages); NONE))
     handle ERROR m => (writeln (label ^ ": ERROR " ^ m); NONE));
  fun case_ label st d = ignore (tried label st d);
  fun same_rule st name s =
    let val ctxt = Toplevel.context_of st
    in writeln ("  " ^ name ^ ": " ^
         Value.print_bool (Thm.prop_of (Proof_Context.get_thm ctxt name) aconv Logic.varify_global (Syntax.read_prop ctxt s)))
    end;

  (*a rule's structures*)
  val group_G = "group (G :: 'a group)" and group_H = "group (H :: 'b group)";
  val genT = "'a group \<Rightarrow> 'a set \<Rightarrow> 'a \<Rightarrow> bool";
  fun gen prems x =
    [("base", "gen G A x", prems @ ["x \<in> A"], vars (["G", "A", "x"])),
     ("mult", "gen G A (" ^ x ^ ")", prems @ ["gen G A x", "gen G A y"], vars ["G", "A", "x", "y"])];
  val gen_rules = gen [group_G] "x * y";
  fun gen_definition monos = definition [("gen", genT, NONE)] [group_G] gen_rules monos;
  val _ =
    (case tried "gen" st0 (gen_definition NONE) of
      SOME (st', (_, monos)) =>
        (same_rule st' "gen.mult" "group G \<Longrightarrow> gen G A x \<Longrightarrow> gen G A y \<Longrightarrow> gen G A (x *\<^bsub>G\<^esub> y)";
         case_ "gen, recorded" st0 (gen_definition (SOME monos)))
    | NONE => ());
  val _ = case_ "a bare name" st0 (definition [("gen", genT, NONE)] [group_G]
    [("base", "gen G A x", [group_G, "x \<in> carrier"], vars ["G", "A", "x"])] NONE);
  val _ = case_ "a bare name, no structure" st0 (definition [("gen", genT, NONE)] []
    [("base", "gen G A x", ["x \<in> carrier"], vars ["G", "A", "x"])] NONE);
  val _ = case_ "G undeclared" st0 (definition [("gen", genT, NONE)] [group_G]
    [("base", "gen G A x", [group_G, "x \<in> A"], vars ["A", "x"])] NONE);
  val _ = case_ "G last" st0 (definition [("gen", "'a set \<Rightarrow> 'a \<Rightarrow> 'a group \<Rightarrow> bool", NONE)] [group_G]
    [("base", "gen A x G", [group_G, "x \<in> A"], vars ["G", "A", "x"]),
     ("mult", "gen A (x * y) G", [group_G, "gen A x G", "gen A y G"], vars ["G", "A", "x", "y"])] NONE);
  val _ =
    (case tried "two structures" st0 (definition
        [("pairs", "'a group \<Rightarrow> 'b group \<Rightarrow> 'a \<Rightarrow> 'b \<Rightarrow> bool", NONE)] [group_G, group_H]
        [("base", "pairs G H x u", [group_G, group_H, "x \<in> carrier", "u \<in> carrier"], vars ["G", "H", "x", "u"]),
         ("mult", "pairs G H (x * y) (u * v)", [group_G, group_H, "pairs G H x u", "pairs G H y v"],
          vars ["G", "H", "x", "y", "u", "v"])] NONE) of
      SOME (st', _) => same_rule st' "pairs.mult" ("group (G :: 'a group) \<Longrightarrow> group (H :: 'b group) \<Longrightarrow> " ^
        "pairs G H x u \<Longrightarrow> pairs G H y v \<Longrightarrow> pairs G H (x *\<^bsub>G\<^esub> y) (u *\<^bsub>H\<^esub> v)")
    | NONE => ());
  val _ =    (*`G` fixed, `H` not: a bare operator is `G`'s all the same, the first of the rule*)
    (case tried "two structures of one type" st0 (definition
        [("rel", "'a group \<Rightarrow> 'a \<Rightarrow> 'a group \<Rightarrow> bool", NONE)] [group_G, "group (H :: 'a group)"]
        [("base", "rel G x H", [group_G, "group (H :: 'a group)"], vars ["G", "H", "x"]),
         ("mult", "rel G (x * y) H", [group_G, "group (H :: 'a group)", "rel G x H", "rel G y H"],
          vars ["G", "H", "x", "y"])] NONE) of
      SOME (st', _) => same_rule st' "rel.mult" ("group (G :: 'a group) \<Longrightarrow> group (H :: 'a group) \<Longrightarrow> " ^
        "rel G x H \<Longrightarrow> rel G y H \<Longrightarrow> rel G (x *\<^bsub>G\<^esub> y) H")
    | NONE => ());
  val _ = case_ "a compound structure" st0 (definition [("gen", genT, NONE)] ["monoid (group.monoid G :: 'a monoid)"]
    (gen ["monoid (group.monoid G :: 'a monoid)"] "x * y") NONE);
  val _ = case_ "a conclusion's own binder" st0 (definition [("gen", genT, NONE)] [group_G]
    [("base", "\<And>x. gen G A (x * x)", [group_G], vars ["G", "A"])] NONE);
  val _ = case_ "unused under a structure" st0 (definition [("gen", genT, NONE)] [group_G]
    [("base", "gen G A x", [group_G], vars ["G", "A", "x", "y"])] NONE);

  val relT = "'a group \<Rightarrow> 'a group \<Rightarrow> 'a \<Rightarrow> bool";
  fun rel_rule (name, structures) =
    (name, "rel G H (x * y)", structures @ ["rel G H x", "rel G H y"], vars ["G", "H", "x", "y"]);
  val group_H' = "group (H :: 'a group)";
  val _ =
    (case tried "each rule its structure" st0 (definition [("rel", relT, NONE)] [group_G, group_H']
        [rel_rule ("a", [group_G]), rel_rule ("b", [group_H'])] NONE) of
      SOME (st', _) => [("rel.a", "G"), ("rel.b", "H")] |> List.app (fn (name, S) =>
        same_rule st' name ("group (" ^ S ^ " :: 'a group) \<Longrightarrow> rel G H x \<Longrightarrow> rel G H y \<Longrightarrow> rel G H (x *\<^bsub>" ^ S ^ "\<^esub> y)"))
    | NONE => ());

  (*the symbols no structure reads (THEOREM.md §6): the sentences after a refused read*)
  fun hinted label st d =
    (case TAT_Inductive.run d st of
      TAT_Framework.Accepted (_, (_, _, _, _, notices, _)) =>
        writeln (cat_lines ((label ^ ": Accepted") :: map (prefix "  notice ") notices))
    | TAT_Framework.Refused (message :: sentences) =>
        writeln (cat_lines ((label ^ ": Refused " ^ hd (split_lines message)) :: map (prefix "  sentence ") sentences))
    | TAT_Framework.Refused [] => writeln (label ^ ": Refused nothing"))
    handle ERROR m => writeln (label ^ ": ERROR " ^ m);
  val _ = hinted "a rule without a structure" st0 (definition [("rel", relT, NONE)] [group_G]
    [rel_rule ("a", [group_G]), rel_rule ("b", [])] NONE);
  val _ = hinted "its premise unmarked" st0 (definition [("rel", relT, NONE)] [] [rel_rule ("a", [group_G])] NONE);
  val _ = hinted "its premise unmarked, accepted" st0 (definition [("pi", "int group \<Rightarrow> int \<Rightarrow> bool", NONE)] []
    [("a", "pi G (x * x)", ["group (G :: int group)"], vars ["G", "x"])] NONE);
  (*a rule read alone as the command reads it: the constant's type in full, so `n * n` is nat's (design D 14 item 113)*)
  val _ = hinted "rules sharing a constant's type" st0 (definition [("up", "'a group \<Rightarrow> nat \<Rightarrow> bool", NONE)] []
    [("one", "up G (Suc 0)", [], vars ["G"]), ("sq", "up G (n * n)", ["group (G :: 'a group)", "up G n"], vars ["G", "n"])] NONE);
  val _ = hinted "its premise unmarked, a bare name" st0 (definition [("gen", genT, NONE)] []
    [("base", "gen G A x", [group_G, "x \<in> carrier"], vars ["G", "A", "x"])] NONE);
  val _ = hinted "no structure in any rule" st0 (definition [("gen", genT, NONE)] [] (gen [] "x * y") NONE);
  val _ = hinted "marked, refused" st0 (definition [("rel", relT, NONE)] [group_G]
    [("a", "rel G H (x * True)", [group_G], vars ["G", "H", "x"])] NONE);
  val _ = hinted "an annotation, refused" st0 (definition [("rel", relT, NONE)] []
    [("a", "rel G H ((x * True) \<lbrakk>structure: group G\<rbrakk>)", [], vars ["G", "H", "x"])] NONE);
  val _ = hinted "a subscript, refused" st0 (definition [("rel", relT, NONE)] []
    [("a", "rel G H (x *\<^bsub>G\<^esub> True)", [], vars ["G", "H", "x"])] NONE);
  val _ = hinted "nat, refused" st0
    (definition [("pn", "nat \<Rightarrow> bool", NONE)] [] [("a", "pn (x * True)", [], vars ["x"])] NONE);
  val _ = hinted "nat, accepted" st0
    (definition [("pn", "nat \<Rightarrow> bool", NONE)] [] [("a", "pn (x * y)", [], vars ["x", "y"])] NONE);
  val _ = hinted "block, refused" in_block (definition [("pm", "'a monoid \<Rightarrow> 'a \<Rightarrow> bool", NONE)] []
    [("a", "pm M (x * y) True", [], vars ["M", "x", "y"])] NONE);
  val st_symbols = state_after (Toplevel.theory_of st0) (cat_lines [
    "concept 'a pointed = \"'a monoid\" + one :: \"'a\" (\"\<one>\")",
    "  + op :: \"'a \<Rightarrow> 'a \<Rightarrow> 'a\" (infixl \"\<otimes>\" 70)"]);
  val pointedT = "'a pointed \<Rightarrow> 'a \<Rightarrow> bool";
  val _ = hinted "two symbols" st_symbols
    (definition [("q", pointedT, NONE)] [] [("a", "q P (x * \<one>)", [], vars ["P", "x"])] NONE);
  val _ = hinted "three symbols" st_symbols
    (definition [("q", pointedT, NONE)] [] [("a", "q P (x * \<one> \<otimes> y)", [], vars ["P", "x", "y"])] NONE);

  fun with_concepts concepts ((kind, cs, rules, monos, _) : TAT_Inductive.definition) =
    (kind, cs, rules, monos, concepts) : TAT_Inductive.definition;
  val concept_field = "inductive_rules[0].statement.premises[0].concept";
  val _ = case_ "gen, its concept checked" st0 (with_concepts [(concept_field, "'a group")] (gen_definition NONE));
  val _ = case_ "not a concept" st0 (with_concepts [(concept_field, "'a list")]
    (definition [("q", "'a list \<Rightarrow> bool", NONE)] [] [("a", "q xs", ["list (xs :: 'a list)"], vars ["xs"])]
      NONE));

  (*a concept's block*)
  fun p_rules step prem =
    [("base", "p x", ["x \<in> carrier"], vars ["x"]), ("step", "p (" ^ step ^ ")", [prem], vars ["x"])];
  val pT = "'a \<Rightarrow> bool";
  val _ =
    (case tried "block, a lemma" in_block (definition [("p", pT, NONE)] [] (p_rules "x * x" "myorf (p x) False") NONE) of
      SOME (st', (_, monos)) =>
        (writeln ("  p.step: " ^ string_of_int (Thm.nprems_of (Proof_Context.get_thm (Toplevel.context_of st') "p.step")));
         case_ "block, a lemma, recorded" in_block
           (definition [("p", pT, NONE)] [] (p_rules "x * x" "myorf (p x) False") (SOME monos)))
    | NONE => ());
  val _ = case_ "block, an equation" in_block (definition [("p", pT, NONE)] [] (p_rules "x * x" "both (p x) x") NONE);
  val _ = case_ "block, a lemma about a function of S" in_block
    (definition [("p", pT, NONE)] [] (p_rules "x * x" "inside (p x) x") NONE);
  val _ = case_ "group's block, a lemma about a function of monoid" in_group
    (definition [("p", pT, NONE)] [] (p_rules "x * x" "inside (p x) x") NONE);
  val _ = case_ "block, an annotation" in_block
    (definition [("le", "'a \<Rightarrow> 'a \<Rightarrow> bool", SOME "(infix \"\<preceq>\" 50)")] []
      [("refl", "x \<preceq> x", ["x \<in> carrier"], vars ["x"])] NONE);
  val _ = case_ "block, an annotation, no S" in_block
    (definition [("le", "nat \<Rightarrow> nat \<Rightarrow> bool", SOME "(infix \"\<preceq>\" 50)")] []
      [("refl", "x \<preceq> x", [], vars ["x"])] NONE);
  val _ = case_ "block, no S" in_block
    (definition [("q", "nat \<Rightarrow> bool", NONE)] [] [("zero", "q 0", [], [])] NONE);
  val _ = case_ "block, two predicates" in_block (definition [("q", pT, NONE), ("e", "nat \<Rightarrow> bool", NONE)] []
    [("q0", "q x", ["x \<in> carrier"], vars ["x"]), ("e0", "e 0", [], []), ("e1", "e (Suc n)", ["e n"], vars ["n"])] NONE);
  val _ = case_ "block, S is not a rule's variable" in_block
    (definition [("le", "'a monoid \<Rightarrow> 'a \<Rightarrow> bool", NONE)] [] [("a", "le \<S> x", ["le \<S> x"], vars ["x"])] NONE);
  val _ = case_ "block, undeclared" in_block
    (definition [("p", pT, NONE)] [] [("base", "p x", ["x \<in> carier"], vars ["x"])] NONE);
  val _ = case_ "block, a structure" in_block (definition [("gen", genT, NONE)] [group_G]
    [("base", "gen G A x", [group_G, "x \<in> A"], vars ["G", "A", "x"]),
     ("mult", "gen G A (x *\<^bsub>G\<^esub> y)", [group_G, "gen G A x", "gen G A y"], vars ["G", "A", "x", "y"])] NONE);

  (*an instance's context*)
  val _ = case_ "instance, a lemma" in_instance
    (definition [("p", "int \<Rightarrow> bool", NONE)] [] (p_rules "x * x" "myorf (p x) False") NONE);
  val _ = writeln "CONCEPT DONE";
"""


# each row measured on the concept tree; a lemma's line: its statement, then what the texts name
CONCEPT_TABLE = r"""
gen: Accepted [G, A] [] []
  syntax none
  gen.mult: true
gen, recorded: Accepted [G, A] [] []
  syntax none
a bare name: Accepted [G, A, x] [] []
  syntax none
a bare name, no structure: Refused Undeclared variable `carrier` in `inductive_rules[0]`: if it is a variable, declare it in that rule's `for_any`.
G undeclared: Refused Undeclared variable `G` in `inductive_rules[0]`: if it is a variable, declare it in that rule's `for_any`.
G last: Accepted [A] [G] []
  syntax none
two structures: Accepted [G, H] [] []
  syntax none
  pairs.mult: true
two structures of one type: Accepted [G] [H] []
  syntax none
  rel.mult: true
a compound structure: Accepted [G, A] [] []
  syntax none
a conclusion's own binder: Accepted [G, A] [] []
  syntax none
unused under a structure: Refused The field `inductive_rules[0].statement.for_any` declares `y`, but it is not used.
each rule its structure: Accepted [G, H] [] []
  syntax none
  rel.a: true
  rel.b: true
a rule without a structure: Refused Type unification failed: Variable 'a::type not of sort times
  sentence In the field `inductive_rules[1].statement`, `*` is not read as a structure's: the statement has no premise with `use_syntax` true. If you mean a structure's, give it such a premise, or write the subscript, e.g. `*\<^bsub>...\<^esub>`.
its premise unmarked: Refused Type unification failed: Variable 'a::type not of sort times
  sentence In the field `inductive_rules[0].statement`, `*` is not read as `G`'s. If you mean `G`'s, give `Probe.group G` as the premise `{"structure": "G", "concept": "'a group", "use_syntax": true}`.
its premise unmarked, accepted: Accepted
  notice In the field `inductive_rules[0].statement`, `*` is not read as `G`'s. If you mean `G`'s, give `Probe.group G` as the premise `{"structure": "G", "concept": "int group", "use_syntax": true}`.
rules sharing a constant's type: Accepted
its premise unmarked, a bare name: Refused Undeclared variable `carrier` in `inductive_rules[0]`: if it is a variable, declare it in that rule's `for_any`.
  sentence In the field `inductive_rules[0].statement`, `carrier` is not read as `G`'s. If you mean `G`'s, give `Probe.group G` as the premise `{"structure": "G", "concept": "'a group", "use_syntax": true}`.
no structure in any rule: Refused Type unification failed: Variable 'a::type not of sort times
  sentence In the field `inductive_rules[1].statement`, `*` is not read as a structure's: the statement has no premise with `use_syntax` true. If you mean a structure's, give it such a premise, or write the subscript, e.g. `*\<^bsub>...\<^esub>`.
marked, refused: Refused Type unification failed
an annotation, refused: Refused Type unification failed
a subscript, refused: Refused Type unification failed
nat, refused: Refused Type unification failed: No type arity bool :: times
nat, accepted: Accepted
block, refused: Refused Type unification failed: Clash of types "_ \<Rightarrow> _" and "bool"
two symbols: Refused Notation "\<one>" cannot be resolved: no implicit structure here provides it
  sentence In the field `inductive_rules[0].statement`, `*` and `\<one>` are not read as a structure's: the statement has no premise with `use_syntax` true. If you mean a structure's, give it such a premise, or write the subscript, e.g. `*\<^bsub>...\<^esub>`.
three symbols: Refused Notation "\<one>" cannot be resolved: no implicit structure here provides it
  sentence In the field `inductive_rules[0].statement`, `\<otimes>`, `*` and `\<one>` are not read as a structure's: the statement has no premise with `use_syntax` true. If you mean a structure's, give it such a premise, or write the subscript, e.g. `\<otimes>\<^bsub>...\<^esub>`.
gen, its concept checked: Accepted [G, A] [] []
  syntax none
not a concept: Refused The field `inductive_rules[0].statement.premises[0].concept` must be a concept with its type arguments, such as `'a group`: `'a list` is not one.
block, a lemma: Accepted [] [] []
  p_mono_: P \<le> Q \<Longrightarrow> myorf P c2 \<le> myorf Q c2 | myorf at 0
  syntax p\<^bsub>\<S>\<^esub>
  p.step: 2
block, a lemma, recorded: Accepted [] [] []
  p_mono_: P \<le> Q \<Longrightarrow> myorf P c2 \<le> myorf Q c2 | myorf at 0
  syntax p\<^bsub>\<S>\<^esub>
block, an equation: Accepted [] [] [both_def]
  syntax p\<^bsub>\<S>\<^esub>
block, a lemma about a function of S: Accepted [] [] []
  p_mono_: P \<le> Q \<Longrightarrow> inside P c3 \<le> inside Q c3 | monoid.inside at 1
  syntax p\<^bsub>\<S>\<^esub>
group's block, a lemma about a function of monoid: Accepted [] [] []
  p_mono_: P \<le> Q \<Longrightarrow> inside P c3 \<le> inside Q c3 | monoid.inside at 1
  syntax p\<^bsub>\<S>\<^esub>
block, an annotation: Accepted [x] [] []
  syntax \<preceq>\<^bsub>\<S>\<^esub>
block, an annotation, no S: Accepted [x] [] []
  syntax none
block, no S: Accepted [] [] []
  syntax none
block, two predicates: Accepted [] [] []
  syntax q\<^bsub>\<S>\<^esub>, e\<^bsub>\<S>\<^esub>
block, S is not a rule's variable: Accepted [] [x] []
  syntax le\<^bsub>\<S>\<^esub>
block, undeclared: Refused Undeclared variable `carier` in `inductive_rules[0]`: if it is a variable, declare it in that rule's `for_any`.
block, a structure: Accepted [G, A] [] []
  syntax none
instance, a lemma: Accepted [] [] []
  p_mono_: P \<le> Q \<Longrightarrow> myorf P c2 \<le> myorf Q c2 | myorf at 0
  syntax none
""".strip().splitlines()


@pytest.mark.isabelle(deadline=600)
async def test_structures_and_a_concept_s_block_answer_the_table(std_harness, tmp_path):
    """§6 with structure premises and in a concept's block, through
    `TAT_Inductive.run`, each row the parameters, the notice's variables and
    the equations, then the lemmas and the subscript syntaxes (COMMON §4).
    The premises: §2's `gen`, an operator read as `G`'s, run again as
    recorded; a component's bare name read as the structure's, and without
    a structure refused as undeclared; `G` undeclared; `G` last, the
    notice; two structures of different types, each operator its own; two
    of one type, only the first fixed, a bare operator the first's; a
    compound structure; a conclusion's own `⋀` apart from the rule's
    variables; an unused variable; each rule's operator its own structure's;
    the operator of a rule without one Isabelle's own; a premise's `concept`
    checked, and one that is no concept refused (THEOREM.md §6).  A block,
    opened as a `ConceptContext` reopens a concept's context: a lemma cited
    in its local form,
    run again as recorded; a definition's equation found; a lemma about a
    function that uses `𝒮`, in its own concept's block and in a derived
    one's; a symbol, with `𝒮` and without; a predicate
    without `𝒮`; two predicates, one of them using it, both with the
    syntax; `𝒮` itself as an argument, no rule's variable; a misspelt
    component; a structure premise inside a block.  The context of an
    instance with a condition: a lemma cited in its local form, which bare
    would leave `concept (capped n)` as an open premise.  After a refused
    read, THEOREM.md §6's messages on what no structure reads: the form
    naming the structure for a rule whose premise is not marked, `group`
    written long beside HOL's locale of that name, also as the notice of
    one that goes through and after the undeclared-variable message on a
    name read as a free variable; the other, as §6 shows
    it, for a rule without a structure, a definition with no structure,
    two symbols and three; none for a marked rule, an annotation, a
    subscript, a predicate over `nat` or inside a block."""
    lines = await cases_output(std_harness, tmp_path, CONCEPT_CASES, "CONCEPT DONE")
    labels = {line.split(": ", 1)[0] for line in CONCEPT_TABLE}
    rows = [line for line in lines if line.split(": ", 1)[0] in labels or line.startswith(("  syntax ", "  sentence ", "  notice "))]
    assert rows == CONCEPT_TABLE, rows
    [[sentence]] = [b for b in fenced_blocks(DI, "6.") if b[0].startswith("In the field")]
    [[template]] = [b for b in fenced_blocks(DOCS / "node_classes" / "THEOREM.md", "6.") if "a structure's:" in b[0]]
    assert sentence == template.replace("`statement`,", "`inductive_rules[1].statement`,", 1)
    assert "  sentence " + ascii_of_unicode(sentence) in rows


# --- the evaluation, in the plugin's run of the harness (§5, §6, §8) --------

def equation(text, *variables):
    """An equation of a `Define`'s construct (DEFINE.md §2)."""
    return {"equation": text, **({"for_any": [{"name": v} for v in variables]} if variables else {})}


ACC = definition(rule("intro", "acc r x", english="Sums of n²", premises=("∀y. r y x ⟶ acc r y",),
                      for_any=("r", "x")),
                 constants=({"name": "acc", "type": "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ bool"},), english="The accessible part")
ALW = definition(rule("step", "alw P xs", english="The head satisfies P and so does the tail",
                      premises=("P (xs 0)", "alw P (λn. xs (Suc n))"), for_any=("P", "xs")),
                 constants=({"name": "alw", "type": "(nat ⇒ bool) ⇒ (nat ⇒ nat) ⇒ bool"},), english="Always P",
                 kind="coinductive")
TRANS = lemma("trans", "star r x z", "A path followed by a path is a path",
              ({"name": "r", "type": "'a ⇒ 'a ⇒ bool"}, {"name": "x", "type": "'a"}, {"name": "y", "type": "'a"},
               {"name": "z", "type": "'a"}),
              ({"name": "h1", "term": "star r x y"}, {"name": "h2", "term": "star r y z"}))
ALWAYS = lemma("always", "alw (λn. True) xs", "Always true", ({"name": "xs", "type": "nat ⇒ nat"},), ())
# the products the proof check replays (measured by probe): each cites a rule whose shape only `for` gives
PROOFS = {"trans": "(use h1 h2 in \\<open>induct x y rule: star.induct[where r = r]\\<close>, auto intro: star.step)",
          "always": "(rule alw.coinduct[of \"\\<lambda>x. True\"], auto)"}
LIFTED = definition(rule("a", "star r x x", for_any=("r", "x")),
                    rule("b", "star r x z", premises=("r x y", "star r y z"),
                         for_any=({"name": "r", "type": "nat ⇒ nat ⇒ bool"}, "x", "y", "z")),
                    rule("c", "star r x z", premises=("r z x", "star r x z"),
                         for_any=({"name": "r", "type": "nat ⇒ nat ⇒ bool"}, "x", "z")),
                    constants=({"name": "star", "type": "(nat ⇒ nat ⇒ bool) ⇒ nat ⇒ nat ⇒ bool"},))


@pytest.mark.isabelle(deadline=900)
async def test_the_definitions_are_made_with_their_parameters_and_their_rules_proved(std_conversation, std_harness,
                                                                                     tmp_path):
    """§6 through `TAT.Inductive.evaluate`: §2's `star` (`r` fixed),
    `acc` (`r`, a premise under a quantifier), a coinductive `alw` (`P`),
    mutual `even` and `odd` (none), §8's `walk`, `r` last (none, and the
    notice); `recall` as §8 shows; the file as §5 shows, read back whole;
    then the proofs for real under `checks: "blocking"`, each citing a rule
    whose shape the `for` clause gives — `star.induct`, `alw.coinduct` —,
    `PASSED`.  Last, a stale record of the parameters, `x`, is replaced by
    the parameters found again."""
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_I") | {"children": [
                STAR, ACC, ALW, EVEN_ODD, renamed(STAR_LAST, "walk"), TRANS, ALWAYS]})]})
        text = text_of(result)
        assert not result.is_error and text.count("Error:") == 0, text
        (s,) = forest.sub_nodes
        (i,) = s.sub_nodes
        star, acc, alw, even_odd, walk, trans, always = i.sub_nodes
        for node in (star, acc, alw, even_odd, walk):
            assert isinstance(node._status, M.Ready) and node.mark(M.BRIEFING, 0) == "valid definition", (node.name, node._status)
            assert await node.resulting_state().is_initialized()
        assert [[p.unicode for p in n.fixed_parameters or ()] for n in (star, acc, alw, even_odd, walk)] == [
            ["r"], ["r"], ["P"], [], []]
        assert all(n.fixed_parameters is not None and n.monos == Monos((), ()) for n in (star, acc, alw, even_odd, walk))
        assert [n._status.messages for n in (star, acc, alw, even_odd)] == [()] * 4
        assert [n.subscript_syntaxes for n in (star, even_odd)] == [(None,), (None, None)]
        [one, _, _] = notices()
        assert [m.unicode for m in walk._status.messages] == [one[0].replace("`star`", "`walk`")]
        [layout, *_] = fenced_blocks(DI, "8.")
        recalled = await session.call_tool("recall", {"node_id": "inductive_star"})
        assert not recalled.is_error and text_of(recalled).splitlines() == layout, text_of(recalled)
        rendered = C.render(forest)
        file = rendered.files[C.Path("TAT_Suite/TAT_Std_I.thy")]
        [block, _, _, _] = fenced_blocks(DI, "5.")
        assert "".join(ascii_of_unicode(line) + "\n" for line in block) in file, file
        assert ascii_of_unicode("coinductive alw :: \"(nat ⇒ bool) ⇒ (nat ⇒ nat) ⇒ bool\" for P :: \"nat ⇒ bool\" where") \
            not in file                                       # `P` takes the first type a rule's `for_any` gives: none
        assert ascii_of_unicode('coinductive alw :: "(nat ⇒ bool) ⇒ (nat ⇒ nat) ⇒ bool" for P where\n') in file, file
        assert "\\<comment>\\<open>Sums of \\<open>n\\<^sup>2\\<close>.\\<close>" in file, file
        await read_back(std_harness, file, tmp_path)
        # the proofs for real (COMMON §3)
        for node in (trans, always):
            node.job().outcome = Succeeded({"text": PROOFS[node.name], "thread_cpu": 2000, "wall": 2000})
        await tm._invalidate(trans)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_I", "checks": "blocking"})
        assert not result.is_error, text_of(result)
        for node in (trans, always):
            assert node.check_outcome() is PASSED and node.mark(M.BRIEFING, 0) == "valid statement, proven", node.name
        # a stale record (§6): the parameters are found again at every evaluation
        star.fixed_parameters = (term("x"),)
        await tm._invalidate(star)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_I"})
        assert not result.is_error and isinstance(star._status, M.Ready), text_of(result)
        assert star.fixed_parameters == (term("r"),)


@pytest.mark.isabelle(deadline=600)
async def test_refused_definitions_are_obstacles_and_parameters_are_found_again(std_conversation):
    """§6, §8, one theory per obstacle: a conclusion applying no predicate,
    Isabelle's message as §8 shows under `recall`, the record untouched; a
    rule needing `myor`'s equation, now supplied and recorded.  `r`
    found again under a constant `r :: nat` declared before the node
    later, the rule's own `for_any` binding it; and the lifted type:
    `star` untyped, `r` typed by a later rule's `for_any`, fixes `star`
    at that type, so a theorem stating it at a type variable is refused.
    And a rule's unused `x :: 'a::order` beside a rule on `'a list`
    refused by COMMON §4's unused-variable check (§6)."""
    forest = std_conversation.forest
    myor = {"kind": "definition", "english": "Or", "constants": [{"name": "myor", "type": "bool ⇒ bool ⇒ bool"}],
            "equations": [equation("myor a b = (a ∨ b)", "a", "b")], "auto_reduction": False}
    mono = definition(rule("zero", "ev 0"), rule("suc", "ev n", premises=("myor (ev n) False",), for_any=("n",)),
                      constants=({"name": "ev", "type": "nat ⇒ bool"},))
    at_b = lemma("at_b", "lstar r x x", "At a type variable",
                 ({"name": "r", "type": "'b ⇒ 'b ⇒ bool"}, {"name": "x", "type": "'b"}), ())
    sortcase = definition(rule("a", "p 0", for_any=({"name": "x", "type": "'a::order"},)),
                          rule("b", "p (length (w :: 'a list))", for_any=("w",)), constants=({"name": "p", "type": "nat ⇒ bool"},))
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite",
                ts.theory("TAT_Std_J") | {"children": [REFUSED_CONCLUSION]},
                ts.theory("TAT_Std_K") | {"children": [myor, mono]},
                ts.theory("TAT_Std_L") | {"children": [renamed(STAR, "path")]},
                ts.theory("TAT_Std_M") | {"children": [renamed(LIFTED, "lstar"), at_b]},
                ts.theory("TAT_Std_N") | {"children": [sortcase]})]})
        text = text_of(result)
        assert not result.is_error and text.count("Error:") == 3, text
        (s,) = forest.sub_nodes
        j, k, l, m, n = s.sub_nodes
        (unused,) = n.sub_nodes
        assert isinstance(unused._status, M.CannotEvaluate) and unused.fixed_parameters is None
        assert [msg.unicode for msg in unused._status.messages] == [
            "The field `inductive_rules[0].statement.for_any` declares `x`, but it is not used."]
        (bad,) = j.sub_nodes
        _, ev = k.sub_nodes
        (path,) = l.sub_nodes
        lifted, theorem = m.sub_nodes
        [failed] = [b for b in fenced_blocks(DI, "8.") if "  Error:" in b]
        assert isinstance(bad._status, M.CannotEvaluate) and bad.fixed_parameters is None
        assert [msg.unicode for msg in bad._status.messages] == [
            "\n".join(line.strip() for line in failed[failed.index("  Error:") + 1:])]
        recalled = await session.call_tool("recall", {"node_id": "inductive_star"})
        assert text_of(recalled).splitlines() == failed, text_of(recalled)
        assert isinstance(ev._status, M.Ready) and ev.monos == Monos((term("myor_def"),), ())
        assert ev.fixed_parameters == () and ev.mark(M.BRIEFING, 0) == "valid definition" and ev.is_finished()
        assert [p.unicode for p in lifted.fixed_parameters or ()] == ["r"] and isinstance(lifted._status, M.Ready)
        assert isinstance(theorem._status, M.CannotEvaluate), theorem._status
        assert theorem._status.messages[0].unicode.startswith("Type unification failed"), theorem._status.messages
        # a constant `r` declared before `path` later: `r` found again, the definition accepted
        assert [p.unicode for p in path.fixed_parameters or ()] == ["r"]
        result = await session.call_tool("edit", {
            "action": "insert_before", "target_id": "inductive_path", "evaluate": True,
            "constructs": [{"kind": "definition", "english": "A number", "constants": [{"name": "r", "type": "nat"}],
                            "equations": [equation("r = (0::nat)")], "auto_reduction": False}]})
        assert not result.is_error and "Error:" not in text_of(result), text_of(result)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_L"})
        assert not result.is_error and "Error:" not in text_of(result), text_of(result)
        assert isinstance(l.sub_nodes[0]._status, M.Ready) and l.sub_nodes[1] is path
        assert isinstance(path._status, M.Ready) and [p.unicode for p in path.fixed_parameters or ()] == ["r"]


# --- the lemmas, end to end (§5, §6, §7) ---------------------------------------

MYOR = {"kind": "definition", "english": "Or", "constants": [{"name": "myor", "type": "bool ⇒ bool ⇒ bool"}],
        "equations": [equation("myor a b = (a ∨ b)", "a", "b")], "auto_reduction": False}
MYORF = {"kind": "definition", "english": "Or, by fun", "constants": [{"name": "myorf", "type": "bool ⇒ bool ⇒ bool"}],
         "equations": [equation("myorf True b = True", "b"), equation("myorf False b = b", "b")], "auto_reduction": True}     # not `definition`'s shape


# A concept `group` of §5's `gen`, whose block holds a definition owing a lemma.
IN_GROUP = {"kind": "concept", "english": "A set with a multiplication", "name": "group", "type_parameters": [{"name": "'a"}],
            "defining_type": True,
            "components": [{"name": "carrier", "type": "'a set"},
                           {"name": "mult", "type": "'a ⇒ 'a ⇒ 'a", "syntax": {"form": "infixl", "symbol": "*", "priority": 70}}],
            "children": [definition(rule("base", "p x", premises=("x ∈ carrier",), for_any=("x",)),
                                    rule("step", "p (x * x)", premises=("myorf (p x) False",), for_any=("x",)),
                                    constants=({"name": "p", "type": "'a ⇒ bool"},))]}


@pytest.mark.isabelle(deadline=900)
async def test_the_lemmas_are_recorded_constructed_checked_and_emitted(std_conversation, std_harness, tmp_path):
    """§5's node through the harness: `myor`'s equation and one lemma about
    `myorf`, `fun`'s, recorded; the line `unverified definition, proof not
    started`; the file as §5 shows, read back whole.  `construct` proves the
    lemma — Sledgehammer's automation closes it —, the check passes, the
    line `valid definition`, the file `by stored_proof`.  `construct` on a
    node owing nothing starts nothing, and automatic construction neither.
    A later
    evaluation runs the record; an upstream change removing `myor_def` has
    the record decided again, a lemma about `myor` now, and the stored
    proof, which lacks it, fails its check; an amend changing a rule starts
    the record again.  In the same file, a lemma owed inside a concept's
    block, cited by `[of_concept]`, its proof constructed and checked there,
    §5's node with structure premises, and §5's node with an
    abbreviation."""
    from harness import until
    forest = std_conversation.forest
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_P") | {"children": [MYOR, MYORF, EV5, IN_GROUP, GEN, PATH]},
                                      ts.theory("TAT_Std_Q") | {"children": [STAR]})]})
        assert not result.is_error and "Error:" not in text_of(result), text_of(result)
        (s,) = forest.sub_nodes
        p_theory, q_theory = s.sub_nodes
        myor, _, ev, group, gen, path = p_theory.sub_nodes
        (p,) = group.sub_nodes
        (star,) = q_theory.sub_nodes
        assert ev.monos == Monos((term("myor_def"),), (MYORF_LEMMA,)) and ev.fixed_parameters == ()
        assert ev.mark(M.BRIEFING, 0) == "unverified definition, proof not started" and not ev.is_finished()
        assert ev.owing_line() == "The definition is unverified until the monotonicity is proven."
        [_, block, structures, abbreviated] = fenced_blocks(DI, "5.")
        file = C.render(forest).files[C.Path("TAT_Suite/TAT_Std_P.thy")]
        for text in (block, structures, abbreviated):
            assert "".join(ascii_of_unicode(line) + "\n" for line in text) in file, file
        assert [q.unicode for q in gen.fixed_parameters or ()] == ["G", "A"] and gen.is_finished()
        assert [q.unicode for q in path.fixed_parameters or ()] == ["E"] and path.is_finished()
        assert p.monos is not None and [lemma.name.unicode for lemma in p.monos.lemmas] == ["p_mono_"]
        assert emitted(p)[-1] == "monos p_mono_[of_concept]" and "monos p_mono_[of_concept]\n" in file, file
        await read_back(std_harness, file, tmp_path)
        # a node owing nothing: `construct` and automatic construction start nothing
        assert star.monos == Monos((), ()) and star.is_finished()
        result = await session.call_tool("construct", {"node_ids": ["inductive_star"]})
        assert text_of(result).startswith("No construction job was started."), text_of(result)
        star.job().auto_construct = True
        await tm._invalidate(star)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_Q"})
        assert not result.is_error and star.job().outcome is NOT_STARTED and star.is_finished(), text_of(result)
        # the proof construction and its check
        result = await session.call_tool("construct", {"node_ids": ["inductive_ev"]})
        assert not result.is_error and "Started the proof construction on `inductive_ev`" in text_of(result)
        job = ev.job()
        await until(lambda: job.outcome is not RUNNING, "the proof construction's outcome", 600.0)
        assert isinstance(job.outcome, Succeeded) and set(job.outcome.product) == {MYORF_LEMMA.goal()}, job.outcome
        assert ev.check_outcome() is PASSED and ev.mark(M.BRIEFING, 0) == "valid definition" and ev.is_finished()
        assert emitted(ev) == [*block[:4], "  by stored_proof", *block[5:]]
        result = await session.call_tool("construct", {"node_ids": ["concept_group.inductive_p"]})
        assert not result.is_error, text_of(result)
        await until(lambda: p.job().outcome is not RUNNING, "the outcome in the concept's block", 600.0)
        assert p.check_outcome() is PASSED and p.mark(M.BRIEFING, 0).startswith("valid definition"), p.job().outcome
        # invalidated and evaluated with checks: the record run again, the proof replayed
        await tm._invalidate(ev)
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_P", "checks": "blocking"})
        assert not result.is_error, text_of(result)
        assert ev.monos == Monos((term("myor_def"),), (MYORF_LEMMA,)) and ev.check_outcome() is PASSED
        # `myor` by `fun` upstream: `myor_def` gone, the record decided again, the stored proof failing its check
        await locked(forest, edit.amend(myor, [MYOR | {"equations": [equation("myor True b = True", "b"), equation("myor False b = b", "b")]}]))
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_P", "checks": "blocking"})
        assert isinstance(ev._status, M.Ready), ev._status
        assert ev.monos is not None and [(lemma.name.unicode, lemma.head.unicode, lemma.positions)
                                         for lemma in ev.monos.lemmas] == [("ev_mono_", "myorf", (0, 1)),
                                                                          ("ev_mono_2_", "myor", (0,))]
        assert ev.monos.equations == () and ev.monos.lemmas[1].statement.unicode == "P ≤ Q ⟹ myor P c2 ≤ myor Q c2"
        assert ev.check_outcome() == Failed("") and ev.mark(M.BRIEFING, 0) == "unverified definition, bad proof"
        assert "The proof of `inductive_ev` no longer holds." in text_of(result), text_of(result)
        # an amend changing a rule: the record starts again, decided anew
        (ev2,) = await locked(forest, edit.amend(ev, [EV]))
        assert ev2.monos is None and ev2.job().outcome is NOT_STARTED
        result = await session.call_tool("evaluate_to", {"node_id": "theory_TAT_Std_P"})
        assert ev2.monos == Monos((), (MYORF_LEMMA,)), ev2.monos
        assert ev2.mark(M.BRIEFING, 0) == "unverified definition, proof not started"


@pytest.mark.isabelle(deadline=900)
async def test_a_false_second_lemma_fails_under_a_scripted_agent(std_conversation, monkeypatch):
    """§7 through `TAT.Inductive.construct` over two lemmas, the proof agent
    AoA's test driver — test/TAT_Inductive_Helper.thy declares it for a
    theory that imports it, and the case registered under its name here
    drives each call by hand: it sees the call's task, `TAT.monotonicity`
    with the head and the positions, the major's initial message opening
    with §7's text; it proves the lemma about `myorf` and nothing of the one
    about `myimpf`, antitone in its first argument.  The run settles
    `FAILED` on the second lemma, the node recording it, the header §7's
    failed assertion.  (The test driver reports no refutation: AoA settles a
    scripted run by what it left unproved.)  Reading and saving experiences
    off, every AoA call gets both options off (CONFIGURATION.md)."""
    from IsaMini.AoA import test as aoa_test
    from IsaMini.AoA.helper import MyIO
    from IsaMini.AoA.model import Obvious
    calls: list = []

    async def script(root, file):
        session = root.session
        call = {"clause": session.task.clause, "initial": await session.task.initial_prompt(Role_Major(), session, True)}
        calls.append(call)
        if "`myorf`" in call["clause"]:
            session.age += 1
            outcome = await root.fill("2", [Obvious.gen_single({"facts": [{"name": "le_bool_def"}]})])   # after the automatic Intro
            call["fill"] = (len(outcome.committed), str(outcome.failure))
        shown = io.StringIO()
        root.print(0, MyIO(shown))
        call["tree"] = shown.getvalue()
        call["unfinished"] = aoa_test._count_unfinished(root, file)

    class Scripted(aoa_test.ModelTestCase):           # no golden: nothing compared, nothing written
        def correct_yaml_path(self):
            return None

        def write_expected_yaml(self, yaml):
            pass

    aoa_test.TESTS["tat_inductive_monotonicity"] = Scripted("tat_inductive_monotonicity", "", 0, script,
                                                            isolated_db=True)
    myimpf = MYORF | {"english": "Implication, by fun", "constants": [{"name": "myimpf", "type": "bool ⇒ bool ⇒ bool"}],
                      "equations": [equation("myimpf True b = b", "b"), equation("myimpf False b = True", "b")]}
    ev = EV | {"inductive_rules": [EV["inductive_rules"][0],
                                   rule("suc", "ev (Suc n)", premises=("myorf (ev n) (ev n)", "myimpf (ev n) False"),
                                        for_any=("n",))]}
    forest = std_conversation.forest
    flags: list = []                                  # each AoA call's memory flags, the first two of its switches (write, read)
    aoa = rpc.Remote_Procedures["IsaMini.AoA"]

    async def recording(data, connection):
        flags.append(list(data[9][:2]))
        return await aoa(data, connection)
    monkeypatch.setitem(rpc.Remote_Procedures, "IsaMini.AoA", recording)
    monkeypatch.setattr(forest.conversation, "configuration",
                        Configuration(read_experience=False, write_experience=False))
    with aoa_test._isolated_semantic_db_process():
        async with std_conversation.client() as session:
            result = await session.call_tool("edit", {
                "action": "append", "target_id": "Sessions", "evaluate": True,
                "constructs": [ts.session("TAT_Suite", ts.theory("TAT_Std_R", "Main",
                                                                 "Theory_Agent_over_Trees.TAT_Inductive_Helper")
                                          | {"children": [MYORF, myimpf, ev]})]})
            assert not result.is_error and "Error:" not in text_of(result), text_of(result)
            (s,) = forest.sub_nodes
            (x,) = s.sub_nodes
            *_, p = x.sub_nodes
            assert p.monos is not None and [(lemma.head.unicode, lemma.positions) for lemma in p.monos.lemmas] == [
                ("myorf", (0, 1)), ("myimpf", (0,))]
            result = await session.call_tool("construct", {"node_ids": ["inductive_ev"]})
            assert not result.is_error, text_of(result)
            job = p.job()
            from harness import until
            await until(lambda: job.outcome is not RUNNING, "the proof construction's outcome", 600.0)
            assert isinstance(job.outcome, Failed) and job.outcome.kind != "refute", (job.outcome, calls)
            assert flags and all(f == [False, False] for f in flags), flags
            clauses = ["`myorf` is monotone in its first and second arguments", "`myimpf` is monotone in its first argument"]
            assert [call["clause"] for call in calls] == clauses, calls
            assert all(call["initial"].startswith(inductive.task_text(c)) for call, c in zip(calls, clauses)), calls
            assert calls[0]["unfinished"] == 0, calls[0]
            assert p.failed_obligation == p.monos.lemmas[1].goal()
            assert job.failure_header(job.outcome) == (
                "Failed to prove that `myimpf` is monotone in its first argument, as `inductive_ev` requires:")
            assert p.mark(M.BRIEFING, 0) == "unverified definition, failed to prove"


def test_the_field_check_refuses_a_type_holding_an_underscore():
    """§4 (COMMON.md §4): a constant's type — design D 14 item 113's — a
    rule's `for_any` type and a premise's `concept` holding `_`."""
    f, x = forest()
    e = field_check(f, x, [definition(rule("one", "up S (Suc 0)", for_any=("S",)),
                                      constants=({"name": "up", "type": "'a smon ⇒ _ ⇒ bool"},))])
    assert str(e) == no_dummy_type_refusal("constants[0].type")
    e = field_check(f, x, [definition(rule("refl", "star x x r", for_any=("r", {"name": "x", "type": "_"})))])
    assert e.field == "inductive_rules[0].statement.for_any[1].type"
    e = field_check(f, x, [definition(rule("refl", "star x x r", for_any=("r", "x", "G"),
                                           premises=({"structure": "G", "concept": "_ group", "use_syntax": True},)))])
    assert e.field == "inductive_rules[0].statement.premises[0].concept"
    inv(f)
