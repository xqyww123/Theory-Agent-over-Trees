"""`concept_syntax` (CONCEPT_SYNTAX.md): the call, the wire, and the list at a location."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest

import stand_ins
import test_session_theory as ts
from baselines import DOCS, fenced_blocks, no_dummy_type_refusal, stated
from harness import text_of
from isabelle_theory_agent import mcp, plugin
from isabelle_theory_agent.mcp_server import Claude_Code_Server
from Isabelle_RPC_Host.unicode import IsaTerm
from isabelle_theory_agent.exceptions import InvalidField, MissingField, UnexpectedField
from isabelle_theory_agent.model import Isar_State_Slot
from isabelle_theory_agent.plugin import Tool_Call, check_call, validate_call_schema
from isabelle_theory_agent.std import concept_syntax as syntax
from isabelle_theory_agent.std.statement import STATEMENT_DEFS, Statement, Structure_RawAST
from ml_process import AFTER, ROOT, ml_process, ml_string
from test_concept import CMONOID

DOC = DOCS / "CONCEPT_SYNTAX.md"


def test_call_and_premise_schema():
    schema, example = (json.loads("\n".join(block)) for block in fenced_blocks(DOC, "2."))
    assert syntax.NAME == "concept_syntax"
    assert stated(DOC, "Tool description") == [syntax.DESCRIPTION]
    loaded = plugin.load(["isabelle_theory_agent.std"])
    forest = ts.Forest_Under_Test(conn=AsyncMock(), kinds=loaded.kinds)
    tools = asyncio.run(mcp.tools(forest, loaded, Claude_Code_Server))
    tool, = [t for t in tools if t.name == syntax.NAME]
    assert tool.input_schema == schema and tool.description == syntax.DESCRIPTION
    assert not tool.read_only
    check_call(schema, syntax.NAME, example)
    key, location = schema["properties"].popitem()
    assert key == "location" and location["description"] == syntax.LOCATION_DESCRIPTION
    assert schema["required"].pop() == "location"
    assert schema == syntax.SCHEMA
    validate_call_schema(syntax.SCHEMA, syntax.NAME)
    assert schema["required"] == ["show_short_names"]
    premise = STATEMENT_DEFS["Premise"]["anyOf"][1]
    entry = schema["properties"]["additional_structures"]["items"]
    assert entry["properties"] == {k: v for k, v in premise["properties"].items() if k not in ("name", "use_syntax")}
    assert entry["required"] == [k for k in premise["required"] if k != "use_syntax"] == ["structure", "concept"]
    check_call(schema, syntax.NAME, {"show_short_names": False, "only": []})
    with pytest.raises(MissingField):
        check_call(schema, syntax.NAME, {})
    with pytest.raises(UnexpectedField):
        check_call(schema, syntax.NAME, {"show_short_names": False, "additional_structures": [
            {"name": "fact", "structure": "G", "concept": "'a group"}]})


def test_one_round_trip_for_all_premises():
    conn = AsyncMock()
    conversation = stand_ins.conversation(conn)
    slot = Isar_State_Slot.assign(conversation)
    entries: list[Structure_RawAST] = [
        {"structure": " G  ", "concept": " 'a   group "},
        {"structure": "ring.add\n  Γ", "concept": "'b comm_group"}]
    statement = Statement.of_image(
        {"english": "", "premises": [{**e, "use_syntax": True} for e in entries], "conclusion": "True"})
    props = [p.proposition().ascii for p in statement.premises]
    assert props == ["group (G :: 'a group)", r"comm_group (ring.add \<Gamma> :: 'b comm_group)"]
    conn.raw_callback.return_value = [None, [r"\<open>\<one>\<close>", r"  'a  \<leadsto>  monoid.one G",
                                        r"  'b  \<leadsto>  monoid.one (ring.add \<Gamma>)"], []]
    seen: set[str] = set()
    call = Tool_Call({"show_short_names": False, "additional_structures": entries},
                     conversation, slot, seen.__contains__, seen.add, {}, conversation.configuration, 500)
    answer = asyncio.run(syntax.run(call))
    conn.raw_callback.assert_awaited_once_with("TAT.Concept_Syntax.list", (slot.name, props, False, []))
    assert answer == "‹𝟭›\n  'a  ↝  monoid.one G\n  'b  ↝  monoid.one (ring.add Γ)"
    assert seen == {answer}


@pytest.mark.parametrize("names, entries", [(False, {}), (True, {"additional_structures": []})])
def test_empty_list(names, entries):
    conn = AsyncMock()
    slot = Isar_State_Slot.assign(stand_ins.conversation(conn))
    conn.raw_callback.return_value = [None, [], []]
    marked: list[str] = []
    answer = asyncio.run(syntax.concept_syntax(slot, names, **entries, mark_seen=marked.append))
    conn.raw_callback.assert_awaited_once_with("TAT.Concept_Syntax.list", (slot.name, [], names, []))
    _, symbols, both, _ = fenced_blocks(DOC, "3.")
    assert [answer] == (both if names else symbols) and not marked


def test_only_lists_what_its_entries_select():
    conn = AsyncMock()
    slot = Isar_State_Slot.assign(stand_ins.conversation(conn))
    only = ["𝟭", "  a\n *  b ", "+", "x ⊗ y", "+"]
    star = [r"infixl \<open>*\<close> 70", r"  'a \<Rightarrow> 'a \<Rightarrow> 'a  \<leadsto>  monoid.mult G"]
    conn.raw_callback.return_value = [None, star, [2, 3, 4]]
    marked: list[str] = []
    answer = asyncio.run(syntax.concept_syntax(slot, False, only=only, mark_seen=marked.append))
    conn.raw_callback.assert_awaited_once_with(
        "TAT.Concept_Syntax.list", (slot.name, [], False, [r"\<one>", "a * b", "+", r"x \<otimes> y", "+"]))
    unmatched = fenced_blocks(DOC, "3.")[3]
    assert answer.splitlines() == ["infixl ‹*› 70", "  'a ⇒ 'a ⇒ 'a  ↝  monoid.mult G", *unmatched,
                                   "`x ⊗ y` is not a concept-parameterized symbol or short name at this location."]
    conn.raw_callback.return_value = [None, [], [0]]
    assert [asyncio.run(syntax.concept_syntax(slot, True, only=["+"], mark_seen=marked.append))] == unmatched
    assert not marked


def test_first_unreadable_entry_refuses_the_call():
    conn = AsyncMock()
    slot = Isar_State_Slot.assign(stand_ins.conversation(conn))
    entries: list[Structure_RawAST] = [
        {"structure": "G", "concept": "'a group"}, {"structure": "H", "concept": "'b grp"}]
    conn.raw_callback.return_value = [1, ['Undefined type name: "grp"'], []]
    marked: list[str] = []
    with pytest.raises(syntax.Entry_Not_Read) as exc:
        asyncio.run(syntax.concept_syntax(slot, False, entries, mark_seen=marked.append))
    assert isinstance(exc.value, InvalidField) and exc.value.field == "additional_structures[1]"
    assert [str(exc.value).splitlines()] == fenced_blocks(DOC, "4.")
    conn.raw_callback.return_value = [0, [r"at \<Gamma>", "", "Failed to parse prop"], []]
    with pytest.raises(syntax.Entry_Not_Read) as exc:
        asyncio.run(syntax.concept_syntax(slot, True, entries, mark_seen=marked.append))
    assert str(exc.value) == "The argument `additional_structures[0]` cannot be read here:\nat Γ\n\nFailed to parse prop"
    assert not marked


@pytest.mark.isabelle(deadline=300)
async def test_tool_in_and_after_a_concept(std_conversation):
    async with std_conversation.client() as session:
        result = await session.call_tool("edit", {
            "action": "append", "target_id": "Sessions", "evaluate": True,
            "constructs": [ts.session("TAT_Suite", ts.theory("Syntax_Test", children=[CMONOID]))]})
        assert not result.is_error and "Error:" not in text_of(result), text_of(result)
        forest = std_conversation.forest
        concept = forest.sub_nodes[0].sub_nodes[0].sub_nodes[0]

        async def query(position, **arguments):
            return await session.call_tool(syntax.NAME, {
                "location": {"position": position, "node_id": forest.id_of(concept), "evaluate": False},
                "show_short_names": False, **arguments})

        inside = await query("into")
        assert not inside.is_error and text_of(inside) == "infixl ‹⊙› 70    'a ⇒ 'a ⇒ 'a  ↝  cmonoid.mult 𝒮"
        only = await query("into", only=["x ⊙ y", "+"])
        assert not only.is_error and text_of(only).splitlines() == [text_of(inside), *fenced_blocks(DOC, "3.")[3]]
        outside = await query("after")
        assert not outside.is_error and [text_of(outside)] == fenced_blocks(DOC, "3.")[1]
        bad = await query("after", additional_structures=[
            {"structure": "M", "concept": "'a cmonoid"}, {"structure": "G", "concept": "'b grp"}])
        assert bad.is_error and text_of(bad).splitlines() == fenced_blocks(DOC, "4.")[0]


SYNTAX_ML = [ROOT / "ML" / f for f in ("TAT_Framework.ML", "TAT_Common_Nodes.ML")] + [
    ROOT / "Isabelle_Std" / "ML" / f
    for f in ("TAT_Proof_Obligation.ML", "TAT_Mixfix.ML", "TAT_Subscript_Syntax.ML", "TAT_Theorem.ML",
              "TAT_Concept_Syntax.ML")]

CASES = AFTER + r"""
  val thy0 = Context.the_theory (Context.the_generic_context ());
  val st = state_after thy0 (cat_lines [
    "concept 'a monoid = carrier :: \"'a set\" + mult :: \"'a \<Rightarrow> 'a \<Rightarrow> 'a\" (infixl \<open>*\<close> 70)",
    "  + one :: 'a (\<open>\<one>\<close>)",
    "concept 'a group = \"'a monoid\" + inv :: \"'a \<Rightarrow> 'a\"",
    "concept 'a comm_group = \"'a group\"",
    "concept 'a ring = \"'a monoid\" + add: \"'a comm_group\" where carrier = carrier",
    "type_synonym 'a grp2 = \"'a group\"",
    "concept 'a clat = csup :: \"('a \<Rightarrow> 'a) \<Rightarrow> 'a\" (binder \<open>\<Uplus>\<close> 10)",
    "  + pair :: \"'a \<Rightarrow> 'a \<Rightarrow> 'a\" (\<open>\<langle>_, _\<rangle>\<close>)",
    "  + neg :: \"'a \<Rightarrow> 'a\" (\<open>\<ominus> _\<close> [81] 80)",
    "  + sub :: \"'a \<Rightarrow> 'a \<Rightarrow> 'a\" (infixl \<open>\<ominus>\<close> 65)"]);
  val block = state_after (Toplevel.theory_of st) "context group begin";
  val g = "group (G :: 'a group)";
  val h = "group (H :: 'b group)";
  fun emit label lines = writeln ("CASE " ^ label ^ ": " ^ space_implode " | " lines);
  fun answer state (props, names, only) =
    (case Print_Mode.with_modes [Print_Mode.PIDE] (TAT_Concept_Syntax.list state) (props, names, only) of
      TAT_Concept_Syntax.Listed (lines, unmatched) => lines @ map (prefix "unmatched " o string_of_int) unmatched
    | TAT_Concept_Syntax.Unreadable (i, lines) => string_of_int i :: lines);
  fun check state label props names = emit label (answer state (props, names, []));
  fun select state label props only = emit label (answer state (props, false, only));
  val _ = check block "block" [] false;
  val _ = check st "free" [g] false;
  val _ = check st "distinct" [g, h] false;
  val _ = check st "same" [g, "group (H :: 'a group)"] false;
  val _ = check st "duplicate" [g, g] false;
  val _ = check block "before block" [h] false;
  val _ = check block "shadow" [g] false;
  val _ = check block "predicate" ["monoid (M :: 'b monoid)"] false;
  val _ = check st "compound" ["comm_group (ring.add R :: 'a comm_group)"] false;
  val _ = check st "component" ["ring (R :: 'a ring)", "comm_group (add :: 'a comm_group)"] true;
  val _ = check st "names" [g] true;
  val _ = check st "unknown" ["grp (G :: 'a grp)"] false;
  val _ = check st "later" [g, "grp (H :: 'b grp)", "list (L :: 'a list)"] true;
  val _ = check st "not concept" ["list (G :: 'a list)"] false;
  val _ = check st "synonym" ["grp2 (G :: 'a grp2)"] false;
  val _ = check st "bad term" ["group (G + :: 'a group)"] false;
  val _ = check st "bad type" ["'a + (G :: 'a +)"] false;
  val _ = check st "clash" [g, "group (G :: 'b group)"] false;
  val fg = "group (F G :: nat group)";
  val gn = "group (G :: nat group)";
  val _ = check st "shared" [fg, gn] false;
  val _ = check st "sort" [g, "group (H :: ('a::ord) group)"] false;
  val _ = check st "first error" [fg, gn, "list (L :: 'a list)", "grp (H :: 'b grp)"] false;
  val _ = check st "theory" [] false;
  val _ = select st "only star" [g] ["*", "a * b", "_ * _", "(*)", "\<open>*\<close>",
    "infixl \<open>*\<close> 70", "x *\<^bsub>G\<^esub> y"];
  val _ = select st "only names" [g] ["carrier\<^bsub>G\<^esub>", "monoid.mult", "\<one>", "carrier"];
  val _ = select st "only unmatched" [g] ["+", "carriers", "*", "+", ""];
  val _ = select st "only theory" [] ["*"];
  val _ = select block "only block" [] ["inv x"];
  val _ = select st "only clat" ["clat (C :: 'a clat)"]
    ["\<Uplus>x. f x", "\<langle>a, b\<rangle>", "\<ominus>", "\<rangle>"];

  val fixes = [("G", SOME "'a group"), ("H", SOME "'b group"), ("f", SOME "'a \<Rightarrow> 'b"),
               ("x", SOME "'a"), ("y", SOME "'a")];
  fun lemma label statement =
    (case TAT_Framework.apply_transition (TAT_Theorem.statement_transition "" statement) st of
      TAT_Framework.Refused lines => error (cat_lines lines)
    | TAT_Framework.Accepted proof =>
        let
          val {context, goal, ...} = Proof.goal (Toplevel.proof_of proof);
          val ctxt = Config.put Concept_Notation.folding false context;
        in emit label [TAT_Theorem.term_text ctxt (Logic.unprotect (Thm.concl_of goal))] end);
  val _ = lemma "lemma" ("lemma", "map_mult", fixes,
    [(SOME "group_G", g, true), (SOME "group_H", h, true)], "f (x * y) = f x * f y", []);
  val _ = lemma "shared lemma" ("lemma", "shared_mult", [("F", NONE), ("G", NONE), ("x", SOME "nat")],
    [(SOME "group_FG", fg, true), (SOME "group_G", gn, true)], "x * x = x", []);
  val _ = writeln "CASES DONE";
"""


@pytest.mark.isabelle(deadline=300)
async def test_syntax_at_theory_and_block_locations(std_harness, tmp_path):
    cases = tmp_path / "concept_syntax_cases.ML"
    cases.write_text(CASES)
    files = ", ".join(ml_string(str(f)) for f in [*SYNTAX_ML, cases])
    r = await ml_process(std_harness, f"val _ = in_theory thy0 [{files}];", logic="TAT_Std", base="TAT_Std.TAT_Std")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and "CASES DONE" in lines, (r.stdout[-3000:], r.stderr[-3000:])
    rows = [IsaTerm.from_isabelle(line.removeprefix("CASE ")).unicode for line in lines if line.startswith("CASE ")]
    assert rows == TABLE, "\n".join(rows)


STAR = ("infixl ‹*› 70 |   'a ⇒ 'a ⇒ 'a     ↝  monoid.mult {s} |   ?'a ⇒ ?'a ⇒ ?'a  ↝  times"
        " | infixl ‹*⇩∅› 70    ?'a ⇒ ?'a ⇒ ?'a  ↝  times")
ONE = STAR + " | ‹𝟭›    'a  ↝  monoid.one {s}"
BEFORE_BLOCK = ("infixl ‹*› 70 |   'b ⇒ 'b ⇒ 'b     ↝  monoid.mult {s} |   'a ⇒ 'a ⇒ 'a     ↝  monoid.mult 𝒮"
                " |   ?'a ⇒ ?'a ⇒ ?'a  ↝  times | infixl ‹*⇩∅› 70    ?'a ⇒ ?'a ⇒ ?'a  ↝  times"
                " | ‹𝟭› |   'b  ↝  monoid.one {s} |   'a  ↝  monoid.one 𝒮")
NAMES = (" | carrier    'a set  ↝  monoid.carrier {s} | inv |   'a ⇒ 'a                  ↝  group.inv {group}"
         " |   (?'a ⇒ ?'b) ⇒ ?'b ⇒ ?'a  ↝  Hilbert_Choice.inv | mult    'a ⇒ 'a ⇒ 'a  ↝  monoid.mult {s}"
         " | one    'a  ↝  monoid.one {s}")
TABLE = [
    "block: " + ONE.format(s="𝒮"),
    "free: " + ONE.format(s="G"),
    "distinct: " + " | ".join(fenced_blocks(DOC, "3.")[0]),
    "same: " + ONE.format(s="G"),
    "duplicate: " + ONE.format(s="G"),
    "before block: " + BEFORE_BLOCK.format(s="H"),
    "shadow: " + ONE.format(s="G"),
    "predicate: " + BEFORE_BLOCK.format(s="M"),
    "compound: " + ONE.format(s="(ring.add R)"),
    "component: " + ONE.format(s="R") + " | add    'a group  ↝  ring.add R" + NAMES.format(s="R", group="(ring.add R)"),
    "names: " + ONE.format(s="G") + NAMES.format(s="G", group="G"),
    'unknown: 0 | Undefined type name: "grp"',
    'later: 1 | Undefined type name: "grp"',
    'not concept: 0 | The term "list (G::\'a list)" marked as an implicit structure must be a concept fact',
    'synonym: 0 | The term "grp2 (G::\'a grp2)" marked as an implicit structure must be a concept fact',
    'bad term: 0 | Inner syntax error | at ":: \'a group )" | Failed to parse prop',
    'bad type: 0 | Inner syntax error | at "\'a + ( G :: \'a + )" | Failed to parse prop',
    "clash: 1 | Type unification failed |  | Failed to meet type constraint: |  | Term:  G :: 'a group | Type:  'b group | ",
    "shared: infixl ‹*› 70 |   nat ⇒ nat ⇒ nat  ↝  monoid.mult (F G) |   ?'a ⇒ ?'a ⇒ ?'a  ↝  times"
    " | infixl ‹*⇩∅› 70    ?'a ⇒ ?'a ⇒ ?'a  ↝  times | ‹𝟭›    nat  ↝  monoid.one (F G)",
    "sort: " + ONE.format(s="G"),
    'first error: 2 | The term "list (L::\'a list)" marked as an implicit structure must be a concept fact',
    "theory: ",
    "only star: " + STAR.format(s="G"),
    "only names: ‹𝟭›    'a  ↝  monoid.one G | carrier    'a set  ↝  monoid.carrier G"
    " | mult    'a ⇒ 'a ⇒ 'a  ↝  monoid.mult G",
    "only unmatched: " + STAR.format(s="G") + " | unmatched 0 | unmatched 1 | unmatched 3 | unmatched 4",
    "only theory: unmatched 0",
    "only block: inv |   'a ⇒ 'a                  ↝  group.inv 𝒮"
    " |   (?'a ⇒ ?'b) ⇒ ?'b ⇒ ?'a  ↝  Hilbert_Choice.inv",
    "only clat: binder ‹⨄› 10    ('a ⇒ 'a) ⇒ 'a  ↝  clat.csup C"
    " | ‹⟨_, _⟩› |   'a ⇒ 'a ⇒ 'a                                 ↝  clat.pair C"
    " |   (?'a ⇒ ?'b) ⇒ (?'a ⇒ ?'c) ⇒ ?'a ⇒ ?'b × ?'c  ↝  convol"
    " | ‹⟨⇩∅_, _⟩›    (?'a ⇒ ?'b) ⇒ (?'a ⇒ ?'c) ⇒ ?'a ⇒ ?'b × ?'c  ↝  convol"
    " | infixl ‹⊖› 65    'a ⇒ 'a ⇒ 'a  ↝  clat.sub C | ‹⊖ _› [81] 80    'a ⇒ 'a  ↝  clat.neg C | unmatched 3",
    "lemma: f (monoid.mult G x y) = monoid.mult H (f x) (f y)",
    "shared lemma: monoid.mult (F G) x x = x",
]


def test_a_concept_holding_an_underscore_is_refused_before_the_round_trip():
    """§4: an entry whose `concept` holds `_` refuses the call with
    COMMON.md §4's sentence at its path, told as an argument, before any
    round trip — the slot is never touched."""
    with pytest.raises(InvalidField) as e:
        asyncio.run(syntax.concept_syntax(None, False, [{"structure": "G", "concept": "'a group"},  # type: ignore[arg-type]
                                                        {"structure": "H", "concept": "_ group"}], mark_seen=print))
    e.value._mark_of_tool()
    assert str(e.value) == no_dummy_type_refusal("additional_structures[1].concept").replace("The field", "The argument", 1)
