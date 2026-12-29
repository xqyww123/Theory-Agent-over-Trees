"""What the classes of `Isabelle_Std` share (node_classes/COMMON.md):
the placement check's answers over every class the package registers,
against §1's table (PLUGIN_SYSTEM §2); the `text` line (§2); `Proof_Obligation`'s
abstraction, and its reading of the class's own words, callback, message
and records, through a stand-in, and `TAT_Proof_Obligation.decide` on a
raw ML process (§3); the shared `$defs` against the section's schema
text, the type parameters' checks and writer, the function-name pair's
check and writers, a type's head, and the mixfix writers (§4);
`Lifting_Closing`'s two hooks and its place among a class's bases (§6).
The rest of what `Proof_Obligation` does on a node is pinned through
`Theorem`, test_theorem.py, and what `Lifting_Closing` does through
`QuotientType`, test_quotient_type.py; the names' checks (§5) through
`Theorem` and `Datatype`.
Run: python -m pytest test/test_common.py
"""

import io
import re
from pathlib import Path

import jsoncomment
import pytest

import stand_ins
import test_model as tm
import test_session_theory as ts
from baselines import DOCS, composed_refusal, fenced_blocks, fenced_lines, no_dummy_type_refusal, table_rows
from isabelle_theory_agent import edit, jobs, model as M, plugin
from isabelle_theory_agent.exceptions import GRAMMARS, InvalidField, InvalidName
from isabelle_theory_agent.std import (
    common, concept, concept_context, concept_instance, datatype, define, inductive, lift_definition, lifting_context, quotient_type,
    record, section, text, theorem, typedef)
from isabelle_theory_agent.std.common import (
    Binder, Infix, Lifting_Block, Lifting_Closing, Proof_Obligation, Template, Type_Definition, Type_Parameter,
    Variable_With_Syntax, english_cartouche, lifting_closing_text,
    text_line)
from isabelle_theory_agent.std.inductive import Monos
from Isabelle_RPC_Host.unicode import IsaTerm
from ml_process import BUILD_READER, ROOT, ml_process, ml_string
from test_concept import ORDERED_GROUP
from test_datatype import LIST, definition
from test_define import SUM_UPTO
from test_inductive import STAR
from test_lift_definition import DL_REV
from test_lifting_context import FSET_SIZE
from test_model import locked, run, run_operation
from test_quotient_type import FSET
from test_record import POINT
from std_forest import HASH, forest
from test_session_theory import Forest_Under_Test, session, theory, tree_output
from test_theorem import lemma
from test_typedef import DLIST

table = ts.table                    # the fake state slot table and the fake wire, per test
COMMON = DOCS / "node_classes" / "COMMON.md"

# One construct per kind the package registers, valid under a theory; held
# to the registered kinds, so a new class adds its example here.
EXAMPLES = {**{kind: lemma("p", kind=kind) for kind in theorem.KINDS},
            **{kind: definition(LIST, kind=kind) for kind in datatype.KINDS},
            **{kind: POINT for kind in record.KINDS},
            **{kind: SUM_UPTO for kind in define.KINDS},
            **{kind: DLIST for kind in typedef.KINDS},
            **{kind: DL_REV for kind in lift_definition.KINDS},
            **{kind: FSET_SIZE for kind in lifting_context.KINDS},
            **{kind: {**STAR, "kind": kind} for kind in inductive.KINDS},
            **{kind: FSET for kind in quotient_type.KINDS},
            **{kind: {"kind": kind, "name": "H", "title": "A heading"} for kind in section.KINDS},
            **{kind: {"kind": kind, "name": "p", "text": "A passage."} for kind in text.KINDS},
            **{kind: ORDERED_GROUP for kind in concept.KINDS},
            **{kind: {"kind": kind, "target": "group"} for kind in concept_context.KINDS},
            **{kind: {"kind": kind, "english": "The group of the integers", "name": "int", "concept": "int group",
                      "where": []} for kind in concept_instance.KINDS},
            **{kind: {"kind": kind, "english": "The structures on the integers", "name": "int"}
               for kind in concept_instance.FAMILY_KINDS}}


def marked(text: str | IsaTerm) -> str:
    """A marker writer: which pieces a writer routes through `write`."""
    return f"<{text if isinstance(text, str) else text.unicode}>"


def section_1_table():
    """§1's table, read from the document: a class's name → the names of the
    classes its row's second cell lists, a base's name (`StdBlock`) standing
    for that class and every class deriving from it."""
    declared = {}
    for classes, under in table_rows(COMMON, "1."):
        names = tuple(n.strip("` ") for n in under.split(","))
        declared |= {name.strip("` "): names for name in classes.split(",")}
    return declared


def test_the_placement_check_answers_section_1_s_table():
    """§1: every class the package registers is in the table; for the theory
    and every chain of one or two registered nesting classes the table
    admits, each class's example is built under the chain's last node and
    `_refusal()` asked: None exactly where the table admits the class under
    every node of the chain, otherwise the head naming the outermost node
    whose cell is no, by its full id, then that cell's remedy — `Move it
    out.`, §1's fence, for a type definition under a lifting block; a
    heading under a chain holding a heading is the level rule's
    (test_section_text.py).  A `Typedef` block whose `lifting` is false
    refuses every class, at any depth: a type definition with `Move it
    out.`, every other with §6's sentence.  The headers: the four type
    definitions are `Type_Definition`, the three lifting blocks
    `Lifting_Block`."""
    loaded = plugin.load(["isabelle_theory_agent.std"])
    registered = {kind: cls for kind, cls in loaded.kinds.items() if cls not in M.FRAMEWORK_NODE_CLASSES}
    assert set(registered) == set(EXAMPLES)
    declared = section_1_table()
    by_name = {cls.__name__: cls for cls in registered.values()}
    assert set(by_name) <= set(declared)
    classes = {**by_name, "StdBlock": M.StdBlock, "Concept_Block": concept.Concept_Block}   # the classes a cell may name
    heading = classes.get("Section")
    [move_it_out] = fenced_lines(COMMON, "1.")
    [lifting_refusal] = fenced_blocks(COMMON, "6.")[0]
    assert move_it_out == common.MOVE_IT_OUT and lifting_refusal == common.LIFTING_REFUSAL
    assert {c for c in by_name.values() if issubclass(c, Type_Definition)} == {datatype.Datatype, typedef.Typedef, record.Record, quotient_type.QuotientType}
    assert {c for c in by_name.values() if issubclass(c, Lifting_Block)} == {typedef.Typedef, quotient_type.QuotientType, lifting_context.LiftingContext}

    def admits(container_cls, cls):
        return any(issubclass(container_cls, classes[name]) for name in declared[cls.__name__] if name in classes)

    def remedy(container_cls, cls):
        if issubclass(container_cls, Lifting_Block) and issubclass(cls, Type_Definition):
            return move_it_out
        if issubclass(cls, concept.Concept_Block) or issubclass(container_cls, concept.Concept_Block):   # CONCEPT.md §6
            return move_it_out
        if issubclass(cls, (concept_instance.ConceptInstance, concept_instance.ConceptFamily)):   # CONCEPT_INSTANCE.md §6, §9
            return move_it_out
        raise AssertionError(f"no remedy known for a {cls.__name__} under a {container_cls.__name__}")

    def expected(chain, kind):
        for container in chain:                                           # outermost first
            if not admits(type(container), registered[kind]):
                return composed_refusal(kind, f.full_id(container), remedy(type(container), registered[kind]))
        return None

    nesting = {cls: kind for kind, cls in reversed(registered.items()) if issubclass(cls, M.NonLeaf_Node)}   # one kind per class
    childless = {kind: {k: v for k, v in construct.items() if k != "children"} for kind, construct in EXAMPLES.items()}
    f = Forest_Under_Test(kinds={**ts.KINDS, **registered})
    (s,) = run(locked(f, edit.insert(f, 0, [session("Arith", theory("X"))])))
    (x,) = s.sub_nodes
    pairs = [(k1, k2) for k1 in nesting.values() for k2 in nesting.values() if admits(registered[k1], registered[k2])]
    for kinds in [(), *((k,) for k in nesting.values()), *pairs]:
        nodes, last = [], x
        for kind in kinds:
            (last,) = run(locked(f, edit.insert(last, 0, [childless[kind]])))
            nodes.append(last)
        for kind, construct in childless.items():
            if heading and issubclass(registered[kind], heading) and any(isinstance(n, heading) for n in nodes):
                continue                                                  # the level rule's (test_section_text.py)
            (node,) = run(locked(f, edit.insert(last, 0, [construct])))
            assert node._refusal() == expected(nodes, kind), (kinds, kind)
            run(locked(f, edit.delete(node)))
        if nodes:
            run(locked(f, edit.delete(nodes[0])))
    # a `Typedef` block whose `lifting` is recorded false, and a lifting context inside it
    (fm,) = run(locked(f, edit.insert(x, 0, [childless["typedef"]])))
    fm.lifting = False
    assert fm.refuses_children() is True

    def every_class_refused_under(parent):
        for kind, construct in childless.items():
            (node,) = run(locked(f, edit.insert(parent, 0, [construct])))
            told = move_it_out if issubclass(registered[kind], Type_Definition) else lifting_refusal
            assert node._refusal() == composed_refusal(kind, f.full_id(fm), told), (parent, kind)
            run(locked(f, edit.delete(node)))
    every_class_refused_under(fm)
    (ctx,) = run(locked(f, edit.insert(fm, 0, [childless["lifting_context"]])))        # at depth 2, through a lifting context
    assert ctx._refusal() == composed_refusal("lifting_context", f.full_id(fm), lifting_refusal)
    every_class_refused_under(ctx)
    assert x.sub_nodes == [fm] and fm.sub_nodes == [ctx]


def test_the_text_line_is_section_2_s():
    """§2: the class's lead; the `english` through `latex_of`
    (COMPILATION.md §3); a period when the authored text ends without `.`,
    `!` or `?`, after the translation; in the `unicode` spelling."""
    assert text_line("The length of a reversed list") == "text ‹The length of a reversed list.›"
    assert [text_line(e) for e in ("Bang!", "Why?", "Done.")] == ["text ‹Bang!›", "text ‹Why?›", "text ‹Done.›"]
    assert text_line("Bang", ("Lemma", ["q"])) == "text ‹Lemma ‹q›. Bang.›"                      # the names in cartouches
    assert text_line("Parity", ("Definition", ["even", "odd"])) == "text ‹Definition ‹even› and ‹odd›. Parity.›"
    assert text_line("‹Quoted› \\<open>here\\<close> and ›") == "text ‹‹Quoted› ‹here› and {\\isasymclose}.›"   # a stray mark a symbol
    assert text_line("Sums of n²") == "text ‹Sums of ‹n²›.›"                                     # back in `unicode`
    assert english_cartouche("sums of x⇩") == "‹sums of x.›"                                      # the period after the translation
    assert english_cartouche("Bang") == "‹Bang.›"                                                  # an axiom's comment


def test_every_registered_class_stores_its_english_as_written():
    """§2: `gen` stores an `english` as the agent wrote it, but for its
    whitespace — no antiquotation replaced, no glyph converted —, and the
    depth-0 `recall` shows it so; the file gets its translation
    (COMPILATION.md §3).  A heading, a passage, a lifting context and a
    concept context carry none."""
    loaded = plugin.load(["isabelle_theory_agent.std"])
    registered = {kind: cls for kind, cls in loaded.kinds.items() if cls not in M.FRAMEWORK_NODE_CLASSES}
    f = Forest_Under_Test(kinds={**ts.KINDS, **registered})
    (s,) = run(locked(f, edit.insert(f, 0, [session("Arith", theory("X"))])))
    (x,) = s.sub_nodes
    authored, shown = "n² and @{const x}\n and ▪ item", "n² and @{const x} and ▪ item"
    for kind, construct in EXAMPLES.items():
        construct = {k: v for k, v in construct.items() if k != "children"}
        if "statement" in construct:                                      # the theorem kinds
            construct["statement"] = construct["statement"] | {"english": authored}
        elif "english" in construct:
            construct["english"] = authored
        else:
            assert kind in (*section.KINDS, *text.KINDS, *lifting_context.KINDS, *concept_context.KINDS), kind
            continue
        (node,) = run(locked(f, edit.insert(x, 0, [construct])))
        out = io.StringIO()
        node.print_fields(0, out, M.RECALL, 0)
        assert shown in out.getvalue().splitlines(), (kind, out.getvalue())
        run(locked(f, edit.delete(node)))


@pytest.mark.parametrize("shape", ["leaf", "block"])
def test_proof_obligation_enforces_its_abstract_methods(shape):
    """§3: `Proof_Obligation` derives from `Node`, so a class that leaves
    `goal_structure()` or `message()` out fails at its first instantiation,
    on a leaf and on a block whose goal opens on its beginning alike;
    `Theorem` and the block stand-in have both."""
    bases, complete, body = {
        "leaf": ((Proof_Obligation, M.Leaf), theorem.Theorem, {"emit": lambda self, indent, out: indent}),
        "block": ((common.Beginning_Proof_Obligation, tm.Block), Block_Stand_In, {})}[shape]
    without_goal_structure = type("Without_Goal_Structure", bases, {**body, "message": lambda self: ()})
    without_message = type("Without_Message", bases, {**body, "goal_structure": lambda self: ()})
    for cls, missing in ((without_goal_structure, "goal_structure"), (without_message, "message")):
        with pytest.raises(TypeError, match=missing):
            cls(None, None)
    assert issubclass(complete, Proof_Obligation) and complete.__abstractmethods__ == frozenset()


class Stand_In(theorem.Theorem):
    """A second `Proof_Obligation` class, with its own words, callback,
    message and records (§3); the rest `Theorem`'s."""
    evaluation_callback = "TAT.Stand_In.evaluate"
    valid_word, invalid_word = "valid definition", "invalid definition"
    recorded = None                     # what `record_from_evaluation` was given, once called

    def message(self):
        return ("stand_in", self.name)

    def record_from_evaluation(self, what):
        self.recorded = what
        return (IsaTerm.from_agent(f"recorded {what[0]} and {what[1]}"),)


def test_proof_obligation_reads_the_class_s_own_words_callback_message_and_records(monkeypatch):
    """§3: the operation calls the class's own `evaluation_callback` with the
    three slots and its `message()`, and reads its answer, the messages and
    the goal's hash with what the two steps yielded: the messages make the
    node an obstacle, the class's `record_from_evaluation` not called and
    no hash recorded; none records the hash, the one entry of
    `goal_hashes`, and is `Ready` carrying what `record_from_evaluation`
    answers, given the pair; the default, `QuotientType`'s, records nothing
    and answers `()`.  The mark's first slot is the class's `valid_word` or
    `invalid_word`."""
    kinds = {**ts.KINDS, "lemma": Stand_In}
    f = Forest_Under_Test(kinds=kinds)
    (s,) = run(locked(f, edit.insert(f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        lemma("p"), lemma("q")]})])))
    (x,) = s.sub_nodes
    p, q = x.sub_nodes
    calls = stand_ins.callbacks(monkeypatch, {"TAT.Stand_In.evaluate": lambda args:
                                              [["no"], None] if args[3] == q.message()
                                              else [[], [HASH, ["opened", "admitted"]]]})
    run(x.evaluate_to(None, False))
    assert [name for name, _ in calls] == ["TAT.Stand_In.evaluate"] * 2
    assert [args[:3] for _, args in calls] == [
        (n.state.to_msgpack(), n.goal_state.to_msgpack(), n.resulting_state().to_msgpack()) for n in (p, q)]
    assert [args[3] for _, args in calls] == [p.message(), q.message()] == [("stand_in", "p"), ("stand_in", "q")]
    (status,) = p.evaluation_statuses()
    assert isinstance(status, M.Ready) and [m.unicode for m in status.messages] == ["recorded opened and admitted"]
    assert p.recorded == ["opened", "admitted"] and p.goal_hashes == (HASH,)
    assert p.mark(M.BRIEFING, 0) == "valid definition, proof not started"
    (status,) = q.evaluation_statuses()
    assert isinstance(status, M.CannotEvaluate) and [m.unicode for m in status.messages] == ["no"]
    assert q.recorded is None and q.goal_hashes is None
    assert q.mark(M.BRIEFING, 0) == "invalid definition"
    assert "record_from_evaluation" not in vars(quotient_type.QuotientType)
    assert Proof_Obligation.record_from_evaluation(p, [None, None]) == ()


# --- Beginning_Proof_Obligation (§3): the goal on a block's beginning, through a stand-in over test_model's fake block

class Block_Stand_In(common.Beginning_Proof_Obligation, tm.Block):
    """A `Proof_Obligation` whose goal opens on the beginning of test_model's
    fake block, the shape of `QuotientType` (§3): its own words, callback
    and message; the fake's ending."""
    construct_schema = {**tm.BLOCK_SCHEMA, "properties": {**tm.BLOCK_SCHEMA["properties"], "kind": {"const": "block_stand_in"}}}
    evaluation_callback = "TAT.Block_Stand_In.evaluate"
    valid_word, invalid_word = "valid definition", "invalid definition"

    def __init__(self, parent, state, name):
        super().__init__(parent, state)
        self.name = name

    def goal_structure(self):
        return ("R",)

    def message(self):
        return ("block_stand_in", self.name)

    # the fake block's store hooks, under the base's (§3)
    _fields_to_store = tm.Block.to_store
    _fields_from_store = classmethod(tm.Block.from_store.__func__)


BLOCK_KINDS = {**tm.KINDS, "block_stand_in": Block_Stand_In}


def block_forest(children=1):
    """Theory > [Q > [C1, …]] over the fake block, Q the stand-in."""
    f = tm.OneTreeForest(tm.CONN, kinds=BLOCK_KINDS)
    thy = tm.add(f, tm.Block(f, tm.slot(), "Theory"))
    q = tm.add(thy, Block_Stand_In(thy, tm.slot(), "Q"), "block_stand_in")
    cs = [tm.add(q, tm.T(q, tm.slot(), f"C{i + 1}")) for i in range(children)]
    return f, thy, q, cs


def goal_call(monkeypatch):
    """The fake wire's answer to the stand-in's callback: the goal opened and
    admitted, nothing recorded; every call kept."""
    def evaluate(args):
        _, goal, result, _ = args
        tm.TABLE.values[goal] = "goal"
        tm.TABLE.values[result] = "admitted"
        return [[], [HASH, [None, None]]]
    return stand_ins.callbacks(monkeypatch, {"TAT.Block_Stand_In.evaluate": evaluate})


def test_beginning_proof_obligation_opens_the_goal_on_the_beginning_s_two_slots(monkeypatch):
    """§3: the callback is called with the beginning's input slot,
    `goal_state`, the beginning's resulting slot — the first child's state,
    the slot after all children with no child — and `message()`;
    `_slots_written_by` names `goal_state` for the beginning alone; the
    mark's first slot reads `job_operation_status()`: the valid word on
    `(Ready, NOT_EVALUATED)` and on `(Ready, CannotEvaluate)`, the invalid
    word on `(CannotEvaluate, Ready)`, `not evaluated` before any run.
    `goal_state` lies on the conversation of the node's own `state`."""
    calls = goal_call(monkeypatch)
    f, thy, q, (c1,) = block_forest()
    assert q.goal_state.conversation is q.state.conversation
    assert q.mark(M.BRIEFING, 0) == "not evaluated, proof not started"
    run(q.evaluate_to(None, False))
    [(name, args)] = calls
    assert name == "TAT.Block_Stand_In.evaluate"
    assert args == (q.state.to_msgpack(), q.goal_state.to_msgpack(), c1.state.to_msgpack(), ("block_stand_in", "Q"))
    assert tm.st(q) == (tm.READY, tm.READY)
    assert q._slots_written_by(M.Operation_Name.BEGINNING) == (q.goal_state,)
    assert q._slots_written_by(M.Operation_Name.ENDING) == ()
    assert q.mark(M.BRIEFING, 0) == "valid definition, proof not started"
    q.evaluation_status_ending = M.NOT_EVALUATED
    assert q.mark(M.BRIEFING, 0) == "valid definition, proof not started"
    q.evaluation_status_ending = M.CannotEvaluate()
    assert q.mark(M.BRIEFING, 0) == "valid definition, proof not started"    # the jobs depend on the beginning alone
    q.evaluation_status_beginning, q.evaluation_status_ending = M.CannotEvaluate(), tm.READY
    assert q.mark(M.BRIEFING, 0) == "invalid definition"
    calls.clear()
    f, thy, q, _ = block_forest(children=0)
    run(q.evaluate_to(None, False))
    [(_, args)] = calls
    assert args[2] == q._state_before_ending.to_msgpack()


def test_the_goal_state_of_a_block_is_held_across_a_child_edit_and_released_with_its_beginning(monkeypatch):
    """§3 "The slot": `goal_state` is released with the beginning's resulting
    slot — an insert before the block —, not with the ending's: a child
    insert leaves it held, `job_operation_status()` `ready`."""
    goal_call(monkeypatch)
    f, thy, q, (c1,) = block_forest()
    run(q.evaluate_to(None, False))
    assert tm.TABLE.values[q.goal_state.name] == "goal"
    run(locked(f, edit.insert(q, 1, [{"kind": "t", "name": "C2"}])))
    assert tm.TABLE.values[q.goal_state.name] == "goal" and tm.st(q) == (tm.READY, M.NOT_EVALUATED)
    assert isinstance(q.job_operation_status(), M.Ready)
    run(locked(f, edit.insert(thy, 0, [{"kind": "t", "name": "T0"}])))
    assert q.goal_state.name not in tm.TABLE.values and q.goal_state.name in tm.TABLE.deleted
    assert tm.st(q) == (M.NOT_EVALUATED, M.NOT_EVALUATED)


def test_the_loader_refuses_a_bare_proof_obligation_on_a_block_and_beginning_proof_obligation_on_a_leaf(monkeypatch):
    """§3: the loader refuses `Proof_Obligation` bare on a block, a leaf's
    one operation being none of a block's, and `Beginning_Proof_Obligation` on a
    leaf (PLUGIN_SYSTEM §5)."""
    monkeypatch.setattr(plugin, "registry", {})

    class Bare(Proof_Obligation, tm.Block):
        construct_schema = {**tm.BLOCK_SCHEMA, "properties": {**tm.BLOCK_SCHEMA["properties"], "kind": {"const": "bare"}}}
        evaluation_callback = "TAT.Bare.evaluate"
        def goal_structure(self): return ()
        def message(self): return ()

    with pytest.raises(plugin.CannotLoadPlugin, match="`job_operation` is Operation_Name.THE_OPERATION, not an operation of the class"):
        plugin.TAT_node(Bare)

    class Opening_Lemma(common.Beginning_Proof_Obligation, theorem.Theorem):
        pass

    with pytest.raises(plugin.CannotLoadPlugin, match="`job_operation` is Operation_Name.BEGINNING, not an operation of the class"):
        plugin.TAT_node(Opening_Lemma)


def test_a_proof_obligation_takes_its_goal_s_hooks_from_the_class_that_sets_its_job_operation():
    """§3: the class that sets a registered `Proof_Obligation` class's
    `job_operation` is `Proof_Obligation` or `Beginning_Proof_Obligation`,
    and each operation hook that class defines reaches the registered
    class from it — `Theorem` and `Typedef`, the registered ones, and the
    block stand-in; a subclass overriding a hook fails the rule."""
    operation_hooks = [f"{operation}_{half}" for operation in ("_opr", "_beginning_opr", "_ending_opr")
                       for half in ("call", "answer")]

    def takes_its_hooks_from_the_class_that_sets_its_job_operation(cls):
        setter = plugin._defined_by(cls, "job_operation")
        return setter in (Proof_Obligation, common.Beginning_Proof_Obligation) and all(
            plugin._defined_by(cls, hook) is setter
            for hook in operation_hooks if hook in vars(setter))
    loaded = plugin.load(["isabelle_theory_agent.std"])
    obligations = {cls for cls in loaded.kinds.values() if issubclass(cls, Proof_Obligation)}
    assert obligations == {theorem.Theorem, typedef.Typedef, lift_definition.LiftDefinition, quotient_type.QuotientType}
    assert all(takes_its_hooks_from_the_class_that_sets_its_job_operation(cls) for cls in obligations)
    assert takes_its_hooks_from_the_class_that_sets_its_job_operation(Block_Stand_In)

    class Overriding(Block_Stand_In):
        def _beginning_opr_answer(self, answer): return M.READY_CLEAN   # type: ignore[override]

    assert not takes_its_hooks_from_the_class_that_sets_its_job_operation(Overriding)


# --- the proofs a tree's file carries (§3): the keys `Proof_Keys` gives, and the store it writes

def test_each_proof_takes_its_key_as_the_file_reaches_it(monkeypatch):
    """§3, without Isabelle: a proof under a hash no other proof took is
    `by stored_proof`, its key the hash, and so is the same proof text
    under a taken hash; another proof under a taken hash, and a node that
    records no hash, take `ID<N>`, N counted from 1 in the file's order; a
    `Define` with two obligations writes two keys, one whose completeness
    goal was split `apply pat_completeness` then its key; an `Inductive`
    one key per lemma.  Each key is recorded once with its proof, the
    records sent to the tree's store in one call in the file's order; a
    second emission of the same tree gives the same keys."""
    from test_define import COMMON_FACTOR, PROVED_BOTH, SEQUENTIAL, evaluated as define_evaluated
    from test_inductive import CHOOSE, EV, MYORF_LEMMA, PROOF, evaluated as inductive_evaluated
    from test_theorem import PROVED, with_proof
    f, x = forest(lemma("a"), lemma("b"), lemma("c"), lemma("d"), SUM_UPTO, COMMON_FACTOR, EV)
    x.keywords = frozenset()
    a, b, c, d, sum_upto, common_factor, ev = x.sub_nodes
    other = jobs.Succeeded({"text": "by auto", "thread_cpu": 7, "wall": 9})
    define_evaluated(sum_upto, SEQUENTIAL)                              # both obligations open
    define_evaluated(common_factor, "function", "pat_completeness", "lexicographic_order")     # split, open
    inductive_evaluated(ev, Monos((), (MYORF_LEMMA, CHOOSE)))
    for node, hashes, outcome in (
            (a, ("1" * 16,), PROVED), (b, ("1" * 16,), PROVED), (c, ("1" * 16,), other), (d, None, PROVED),
            (sum_upto, ("2" * 16, "3" * 16), PROVED_BOTH), (common_factor, ("4" * 16,), PROVED_BOTH),
            (ev, ("5" * 16, "6" * 16), jobs.Succeeded({MYORF_LEMMA.goal(): PROOF, CHOOSE.goal(): PROOF}))):
        with_proof(node, M.READY_CLEAN, outcome, jobs.PASSED)
        node.goal_hashes = hashes

    def emitted():
        out = tree_output(x)
        for node in x.sub_nodes:
            node.emit(0, out)
        return [line.strip() for line in out.getvalue().splitlines() if "stored_proof" in line], out
    proofs, out = emitted()
    assert proofs == ["by stored_proof", "by stored_proof", "by (stored_proof ID1)", "by (stored_proof ID2)",
                      "by stored_proof", "by stored_proof", "by stored_proof", "by stored_proof", "by stored_proof"]
    text = out.getvalue()
    assert "apply pat_completeness\n  by stored_proof\ntermination" in text       # the split goal's key after the split
    simp, auto = ("by simp", 3, 5), ("by auto", 7, 9)
    termination, completeness = (common.proof_wire(PROVED_BOTH.product[k]) for k in (define.TERMINATION,
                                                                                     define.PATTERN_COMPLETENESS))
    lemma_proof = common.proof_wire(PROOF)
    records = [("1" * 16, simp), ("ID1", auto), ("ID2", simp), ("2" * 16, completeness), ("3" * 16, termination),
               ("4" * 16, completeness), ("5" * 16, lemma_proof), ("6" * 16, lemma_proof)]
    calls = stand_ins.callbacks(monkeypatch, {"TAT.Proof_Obligation.append_proof": lambda args: None})
    run(out.emit_auxiliary(Path("/the/folder")))
    assert calls == [("TAT.Proof_Obligation.append_proof", ("/the/folder", "X", records))]
    again, out = emitted()
    assert again == proofs and out.data(common.Proof_Keys).records == records


# --- Lifting_Closing (§6): the ending's call and its emission together, its place among a class's bases

def test_lifting_closing_defines_the_ending_s_call_and_its_emission_and_comes_after_the_class_that_sets_job_operation():
    """§6; PLUGIN_SYSTEM §5: `Lifting_Closing` defines `_ending_opr_call` and
    `emit_ending` together, and a class on it writes neither —
    `QuotientType`, which lists it after `Beginning_Proof_Obligation`;
    listed before it, `StdBlock`'s abstract `_beginning_opr_call` and
    its own abstract `proof_text` come first and the class cannot be
    instantiated."""
    assert {"_ending_opr_call", "emit_ending"} <= set(vars(Lifting_Closing)) and "_beginning_opr_call" not in vars(Lifting_Closing)
    assert not {"_ending_opr_call", "emit_ending"} & set(vars(quotient_type.QuotientType))
    assert quotient_type.QuotientType.__mro__.index(common.Beginning_Proof_Obligation) < quotient_type.QuotientType.__mro__.index(Lifting_Closing)
    assert quotient_type.QuotientType.__abstractmethods__ == frozenset()
    body = {k: v for k, v in vars(quotient_type.QuotientType).items() if k not in ("__dict__", "__weakref__")}
    right = type("Right", (common.Beginning_Proof_Obligation, Lifting_Closing), body)
    wrong = type("Wrong", (Lifting_Closing, common.Beginning_Proof_Obligation), body)
    assert right.__abstractmethods__ == frozenset() and wrong.__abstractmethods__ == frozenset({"_beginning_opr_call", "proof_text"})
    with pytest.raises(TypeError, match="_beginning_opr_call"):
        wrong()


def test_lifting_closing_text_writes_section_6_s_two_lines_and_the_ending_writes_through_it(monkeypatch):
    """§6: the two commands, `lifting_update` then `lifting_forget`, each
    on its own line, the bundle's name bare; `Lifting_Closing.emit_ending`
    writes one empty line and that text at the block's indent, through
    the one writer — `LiftingContext`'s ending shares it (LIFTING_CONTEXT.md
    §5) — so a stand-in for the writer changes what the ending writes."""
    assert lifting_closing_text("fset") == "lifting_update fset.lifting\nlifting_forget fset.lifting"
    assert lifting_closing_text("term") == "lifting_update term.lifting\nlifting_forget term.lifting"
    kinds = {**ts.KINDS, "quotient_type": quotient_type.QuotientType,
             **{kind: lift_definition.LiftDefinition for kind in lift_definition.KINDS}}
    f = Forest_Under_Test(kinds=kinds)
    (s,) = run(locked(f, edit.insert(f, 0, [session("Arith", theory("X") | {"children": [FSET]})])))
    (p,) = s.sub_nodes[0].sub_nodes
    out = tree_output(p)
    assert p.emit_ending(1, out) == 1 and out.getvalue() == "\n  lifting_update fset.lifting\n  lifting_forget fset.lifting\n"
    monkeypatch.setattr(common, "lifting_closing_text", lambda name: f"closing {name}")
    out = tree_output(p)
    p.emit_ending(0, out)
    assert out.getvalue() == "\nclosing fset\n"


# --- the shared `$defs` (§4): the schema text, the type parameters' check and writer, the mixfix writers

def test_the_shared_defs_are_section_4_s_schema_text():
    """§4: the four definitions, descriptions included, are the section's
    jsonc blocks, pinned here alone; `Datatype`'s `$defs` are the first
    three."""
    blocks = [jsoncomment.JsonComment().loads("\n".join(b)) for b in fenced_blocks(COMMON, "4.") if b[0] == "{"]
    assert blocks == [common.TYPE_PARAMETER_DEFS, common.MIXFIX_DEFS, common.TYPE_MIXFIX_DEFS, common.CONSTANT_DEFS]


def test_constants_of_refuses_a_name_outside_the_id_grammar_and_judges_nothing_else():
    """§4: `constants_of` reads each constant by `Variable_With_Syntax.of_image`,
    its name in the id grammar without hyphens first (`InvalidName`,
    `constant name`); a repeat is the field check's."""
    for name in ("my-f", "f_", "1f", ""):
        with pytest.raises(InvalidName) as e:
            common.constants_of([{"name": "g"}, {"name": name}])
        assert (e.value.name, e.value.grammar) == (name, "constant name")
    assert common.constants_of([{"name": "f", "type": " nat\n⇒ nat "}, {"name": "f"}]) == (
        Variable_With_Syntax(IsaTerm.from_agent("f"), IsaTerm.from_agent("nat ⇒ nat"), None),
        Variable_With_Syntax(IsaTerm.from_agent("f"), None, None))


def test_the_type_parameters_check_renders_section_4_s_two_sentences():
    """§4: `type_parameters_of` reads the construct's parameters, a bad name
    included, normalised, an empty `sort` no sort, and judges nothing;
    `check_type_parameters` under `.name` refuses a name that is not a
    prime and an Isabelle identifier on its `ascii`, and a name bound
    twice, each the section's sentence."""
    [variable, binds] = [b for b in fenced_blocks(COMMON, "4.") if b[0].startswith("The field")][0]
    of = common.type_parameters_of
    with pytest.raises(InvalidField) as e:
        common.check_type_parameters(of([{"name": "a"}]), ".name")
    assert str(e.value) == variable and e.value.field == "type_parameters[0].name"
    with pytest.raises(InvalidField) as e:
        common.check_type_parameters(of([{"name": "'a"}, {"name": "'a", "sort": "linorder"}]), ".name")
    assert str(e.value) == binds and e.value.field == "type_parameters[1].name"
    for bad in ("", "'", "'1", "''a", "'a b", "a'", "'a-b"):
        parameters = of([{"name": "'b"}, {"name": bad}])
        assert parameters[1].name == IsaTerm.from_agent(" ".join(bad.split())), bad      # read, not judged
        with pytest.raises(InvalidField) as e:
            common.check_type_parameters(parameters, ".name")
        assert e.value.field == "type_parameters[1].name" and e.value.reason.startswith("must be a type variable"), bad
    parameters = of([{"name": " 'a "}, {"name": "'b", "sort": ""}, {"name": "'c", "sort": " {zero,\n linorder} "}, {"name": "'x⇩1"}])
    assert parameters == (Type_Parameter(IsaTerm.from_agent("'a"), None), Type_Parameter(IsaTerm.from_agent("'b"), None),
                          Type_Parameter(IsaTerm.from_agent("'c"), IsaTerm.from_agent("{zero, linorder}")),
                          Type_Parameter(IsaTerm.from_agent("'x⇩1"), None))
    common.check_type_parameters(parameters, ".name")
    assert [p.image() for p in parameters] == [{"name": "'a"}, {"name": "'b"}, {"name": "'c", "sort": "{zero, linorder}"},
                                               {"name": "'x⇩1"}]
    assert of([p.image() for p in parameters]) == parameters                     # a stored image read back


def test_the_unused_type_parameter_check_renders_section_4_s_sentence():
    """§4: a declared parameter whose name occurs as a type-variable token
    in none of the texts — `'a`, not within `'ab`, `'a1`, `'a'`, `'a⇩1` or
    `x'a` — is refused on its path with the section's sentence, the first
    such parameter; a letter symbol is a letter."""
    [sentence] = [line for line in fenced_lines(COMMON, "4.") if line.startswith("The field `type_parameters[1]` declares")]
    of = common.type_parameters_of

    def texts(*ts):
        return [IsaTerm.from_agent(t) for t in ts]
    with pytest.raises(InvalidField) as e:
        common.check_type_parameters_used(of([{"name": "'a"}, {"name": "'b"}]), texts("'a list", "nat"))
    assert str(e.value) == sentence and e.value.field == "type_parameters[1]"
    with pytest.raises(InvalidField) as e:
        common.check_type_parameters_used(of([{"name": "'a"}, {"name": "'b"}]), texts("nat"))
    assert e.value.field == "type_parameters[0]"
    for text in ("'ab", "'a1", "'a'", "'a⇩1", "x'a", "'A", "",
                 "nat ― ‹'a›", "nat ― ‹of ‹'a››", "\\<^cancel>‹'a› nat"):       # inside a cartouche: no part of the type
        with pytest.raises(InvalidField) as e:
            common.check_type_parameters_used(of([{"name": "'a"}]), texts(text))
        assert e.value.field == "type_parameters[0]", text
    with pytest.raises(InvalidField) as e:
        common.check_type_parameters_used(of([{"name": "'a"}, {"name": "'b"}]), texts("'a ― ‹of 'b›"))
    assert e.value.field == "type_parameters[1]"
    for text in ("'a ― ‹a comment› list", "‹x› ⇒ 'a", "‹‹x›› 'a"):         # outside a cartouche, before or after one
        common.check_type_parameters_used(of([{"name": "'a"}]), texts(text))
    for text in ("'a", "'a list", "nat ⇒ 'a", "'a⇒'b", "('a, 'b) t", "'b ⇒ 'a⇩1 ⇒ 'a", "{x :: 'a. x = x}"):
        common.check_type_parameters_used(of([{"name": "'a"}]), texts(text))
    common.check_type_parameters_used(of([{"name": "'α", "sort": "linorder"}, {"name": "'x⇩1"}]), texts("'α ⇒ 'x⇩1"))
    with pytest.raises(InvalidField):
        common.check_type_parameters_used(of([{"name": "'α"}]), texts("'αb"))
    common.check_type_parameters_used(of([]), texts())
    common.check_type_parameters_used(of([]), texts("'a"))          # an undeclared variable is Isabelle's to refuse


def test_the_dummy_type_check_renders_section_4_s_sentence():
    """§4: a type one of whose runs of identifier symbols starts with `_` is
    refused on its path with the section's sentence, outside cartouches;
    an underscore inside a name is not; none passes."""
    with pytest.raises(InvalidField) as e:
        common.check_no_dummy_type(IsaTerm.from_agent("nat ⇒ _"), "constants[0].type")
    assert str(e.value) == no_dummy_type_refusal("constants[0].type") and e.value.field == "constants[0].type"
    for text in ("_", "'a ⇒ _", "_ list", "_list", "(_, 'b) fun", "_ :: type", "(_ :: linorder) ⇒ nat",
                 "'a=>_=>bool", "nat ⇒ (_)", "('a :: _) ⇒ nat", "__"):
        with pytest.raises(InvalidField):
            common.check_no_dummy_type(IsaTerm.from_agent(text), "x")
    for text in ("nat", "my_type", "'a_b ⇒ foo_", "x_1 list", "α_β", "a.b_c", "'a ⇒ 'b ― ‹an _ here›", "dummy", ""):
        common.check_no_dummy_type(IsaTerm.from_agent(text), "x")
    common.check_no_dummy_type(None, "x")


def test_check_constants_refuses_a_repeat_then_a_blank_or_dummy_type():
    """§4: `check_constants` refuses a repeated name first, then, constant
    by constant, a blank type or one holding `_`, under `constants[i].type`."""
    def constants(*items):
        return [Variable_With_Syntax(IsaTerm.from_agent(n), IsaTerm.from_agent(t) if t is not None else None, None)
                for n, t in items]
    with pytest.raises(InvalidField) as e:
        common.check_constants(constants(("f", "nat ⇒ _"), ("f", "nat")))
    assert e.value.field == "constants[1].name"
    with pytest.raises(InvalidField) as e:
        common.check_constants(constants(("f", "nat"), ("g", "_ ⇒ nat"), ("h", None)))
    assert e.value.field == "constants[1].type" and "must not contain `_`" in str(e.value)
    with pytest.raises(InvalidField) as e:
        common.check_constants(constants(("f", None), ("g", "_ ⇒ nat")))
    assert e.value.field == "constants[0].type" and "must not be blank" in str(e.value)


def test_type_variables_of_renders_section_4_s_two_sentences_under_its_own_path():
    """§4: the same check over type variables written bare, under
    `type_parameters[i]`; `type_variables_of` reads them as
    `Type_Parameter`s without a sort, the names normalised, a bad name
    included, and reads the stored names back."""
    [variable, binds] = [b for b in fenced_blocks(COMMON, "4.") if b[0].startswith("The field")][0]
    of = common.type_variables_of
    with pytest.raises(InvalidField) as e:
        common.check_type_parameters(of(["a"]), "")
    assert str(e.value) == variable.replace("type_parameters[0].name", "type_parameters[0]") and e.value.field == "type_parameters[0]"
    with pytest.raises(InvalidField) as e:
        common.check_type_parameters(of(["'a", "'a"]), "")
    assert str(e.value) == binds.replace("type_parameters[1].name", "type_parameters[1]") and e.value.field == "type_parameters[1]"
    for bad in ("", "'", "'1", "''a", "'a b", "a'", "'a-b"):
        parameters = of(["'b", bad])
        assert parameters[1].name == IsaTerm.from_agent(" ".join(bad.split())), bad      # read, not judged
        with pytest.raises(InvalidField) as e:
            common.check_type_parameters(parameters, "")
        assert e.value.field == "type_parameters[1]" and e.value.reason.startswith("must be a type variable"), bad
    parameters = of([" 'a ", "'b", "'x⇩1"])
    assert parameters == (Type_Parameter(IsaTerm.from_agent("'a"), None), Type_Parameter(IsaTerm.from_agent("'b"), None),
                          Type_Parameter(IsaTerm.from_agent("'x⇩1"), None))
    common.check_type_parameters(parameters, "")
    assert of([p.name.unicode for p in parameters]) == parameters and of([]) == ()


def test_the_function_name_pair_s_check_renders_section_4_s_two_sentences_and_its_writers_fill_the_defaults():
    """§4: `function_names_of` reads each given name normalised, a blank one
    the empty term, None for one left out; `check_function_names` refuses a
    given name that is not an identifier Isabelle reads in a term and the
    later of two given names that are the same, a name equal to its default
    or beginning like one a given name like any other; `function_names`
    fills a name left out with its prefix before the type's name;
    `morphisms_clause` writes the two through `print_name` against the
    keywords, None when neither was given."""
    [identifier, twice] = [b for b in fenced_blocks(COMMON, "4.") if b[0].startswith("The field `rep_function_name`")][0]
    of, check = common.function_names_of, common.check_function_names
    with pytest.raises(InvalidField) as e:
        check(*of("rep_", "abs_fset"))
    assert str(e.value) == identifier and e.value.field == "rep_function_name"
    with pytest.raises(InvalidField) as e:
        check(*of("list_of_fset", "abs_"))
    assert str(e.value) == identifier.replace("rep_function_name", "abs_function_name") and e.value.field == "abs_function_name"
    with pytest.raises(InvalidField) as e:
        check(*of("list_of_fset", " list_of_fset "))
    assert str(e.value) == twice and e.value.field == "abs_function_name"
    for bad in ("1x", "x y", "", "rep-", "h\\<nat>", "x_"):
        with pytest.raises(InvalidField) as e:
            check(*of(bad, None))
        assert e.value.field == "rep_function_name", bad
    assert of(None, None) == (None, None) and of(" ", None) == (IsaTerm.from_agent(""), None)
    rep, abs_ = of(" list_of_fset", "Abs_fset")
    assert (rep, abs_) == (IsaTerm.from_agent("list_of_fset"), IsaTerm.from_agent("Abs_fset"))
    check(rep, abs_)
    assert of("rep_fset", "abs_fset") == (IsaTerm.from_agent("rep_fset"), IsaTerm.from_agent("abs_fset"))
    check(*of("rep_fset", "abs_fset"))
    check(None, None)
    prefixes = ("rep_", "abs_")
    assert common.function_names(None, None, "fset", prefixes) == (IsaTerm.from_agent("rep_fset"), IsaTerm.from_agent("abs_fset"))
    assert common.function_names(rep, None, "fset", prefixes) == (rep, IsaTerm.from_agent("abs_fset"))
    assert common.function_names(None, abs_, "fset", ("Rep_", "Abs_")) == (IsaTerm.from_agent("Rep_fset"), abs_)
    assert common.morphisms_clause(None, None, "fset", prefixes, M.print_name) is None
    assert common.morphisms_clause(rep, None, "fset", prefixes, M.print_name) == "morphisms list_of_fset abs_fset"
    assert common.morphisms_clause(None, abs_, "fset", prefixes, marked) == "morphisms <rep_fset> <Abs_fset>"
    assert common.morphisms_clause(IsaTerm.from_agent("ρ"), abs_, "fset", prefixes, M.print_name) == "morphisms ρ Abs_fset"


def test_type_head_text_writes_section_4_s_examples():
    """§4: the parameters by `type_parameters_text`, the name through
    `write`, the syntax by `mixfix_text` when given."""
    of, head = common.type_variables_of, common.type_head_text
    assert head(of(["'a"]), "fset", None, M.print_name) == "'a fset"
    assert head(of(["'a", "'b"]), "t", common.mixfix_of({"form": "infixr", "symbol": "+", "priority": 10}), M.print_name) == "('a, 'b) t (infixr \"+\" 10)"
    assert head((), "int", None, M.print_name) == "int"
    assert head((), "term", None, marked) == "<term>"
    assert head(common.type_parameters_of([{"name": "'a", "sort": "zero"}]), "z", None, marked) == "('a :: <zero>) <z>"
    assert head(of(["'a"]), "fract", common.mixfix_of({"form": "mixfix", "template": "_ ratio", "argument_priorities": [21], "priority": 21}), M.print_name) == "'a fract (\"_ ratio\" [21] 21)"


def test_type_parameters_text_writes_section_4_s_examples():
    """§4: nothing for none, one without a sort bare, otherwise parenthesised
    and comma-separated with a sort after `::` through `write`, in
    `unicode`; a type variable never through it."""
    of, text = common.type_parameters_of, common.type_parameters_text
    assert text(of([]), M.print_name) == ""
    assert text(of([{"name": "'a"}]), M.print_name) == "'a"
    assert text(of([{"name": "'a", "sort": "linorder"}]), M.print_name) == "('a :: linorder)"
    assert text(of([{"name": "'a", "sort": "linorder"}, {"name": "'b"}]), M.print_name) == "('a :: linorder, 'b)"
    assert text(of([{"name": "'a", "sort": "{zero, linorder}"}]), M.print_name) == "('a :: \"{zero, linorder}\")"
    assert text(of([{"name": "'a"}, {"name": "'b"}]), M.print_name) == "('a, 'b)"
    greek = of([{"name": "'α", "sort": "linorder"}, {"name": "'b"}])
    assert text(greek, M.print_name) == "('α :: linorder, 'b)"
    assert text(greek, marked) == "('α :: <linorder>, 'b)"                 # the variables bare


def test_mixfix_text_and_mixfix_wire_write_section_4_s_examples():
    """§4: either annotation as Isabelle writes it, in `unicode`, the symbol
    or template a string token, a template's priorities each when given;
    on the wire the same text in `ascii`, None for none; the image the
    construct's shape, read back to the same annotation."""
    of = common.mixfix_of
    cases = [
        ({"form": "infixr", "symbol": "#", "priority": 65}, Infix, '(infixr "#" 65)', '(infixr "#" 65)'),
        ({"form": "infix", "symbol": "+", "priority": 0}, Infix, '(infix "+" 0)', '(infix "+" 0)'),
        ({"form": "infixl", "symbol": "\"", "priority": 1}, Infix, '(infixl "\\"" 1)', '(infixl "\\"" 1)'),
        ({"form": "binder", "symbol": "∀", "priority": 10}, Binder, '(binder "∀" 10)', '(binder "\\<forall>" 10)'),
        ({"form": "mixfix", "template": "⟨_, _⟩"}, Template, '("⟨_, _⟩")', '("\\<langle>_, _\\<rangle>")'),
        ({"form": "mixfix", "template": "_ ! _", "argument_priorities": [100, 101], "priority": 100}, Template,
         '("_ ! _" [100, 101] 100)', '("_ ! _" [100, 101] 100)'),
        ({"form": "mixfix", "template": "_⇩⊥", "argument_priorities": [21]}, Template, '("_⇩⊥" [21])',
         '("_\\<^sub>\\<bottom>" [21])'),
        ({"form": "mixfix", "template": "_!", "priority": 999}, Template, '("_!" 999)', '("_!" 999)'),
        ({"form": "mixfix", "template": "_", "argument_priorities": []}, Template, '("_" [])', '("_" [])'),
        ({"form": "mixfix", "template": "_", "argument_priorities": [0], "priority": 0}, Template, '("_" [0] 0)', '("_" [0] 0)'),
    ]
    for raw, arm, unicode, ascii in cases:
        syntax = of(raw)
        assert isinstance(syntax, arm) and syntax.image() == raw and of(syntax.image()) == syntax, raw
        assert (common.mixfix_text(syntax), common.mixfix_wire(syntax)) == (unicode, ascii), raw
    assert common.mixfix_wire(None) is None
    # the symbol or template normalised for newlines and tabs alone: runs of spaces are layout
    assert of({"form": "mixfix", "template": "⟨_,\n\t_⟩  "}) == Template(IsaTerm.from_agent("⟨_,  _⟩  "))
    assert of({"form": "infix", "symbol": "a\r\nb", "priority": 1}) == Infix("infix", IsaTerm.from_agent("a b"), 1)


# --- the parity of what a compile writes with what a build reads (§3; COMPILATION.md §2, §3), end to end

def proved(text):
    """A product as the construction reports it: the method and its times."""
    return {"text": text, "thread_cpu": 2000, "wall": 2000}


@pytest.mark.isabelle(deadline=900)
async def test_a_compiled_proof_replays_from_the_store_written_beside_its_file(std_harness, request, tmp_path):
    """§3: a forest holding one proof of each obligation kind at top level,
    a `Define` whose completeness goal is split, and a `Theorem` inside
    each block class, its products fabricated as closing methods and
    checked; after evaluation every open obligation has its goal's hash.
    `isabelle TAT_compile` writes it with the stores beside the files
    (`TAT_new -P`, as test_theorem's compile does), each file with exact
    counts of the bare `by stored_proof`, of `by (stored_proof ID…)` and of
    `sorry`, so that no proven obligation is written as `sorry`, and `.`
    for a goal with no subgoal; each file read back as a build reads it, its master directory its folder: every
    proof whose hash no other proof took is the bare `by stored_proof` and
    replays, so does `by (stored_proof ID1)`; the stores removed, every
    file fails.
    The forest leaves out no std class with proof obligations or blocks."""
    from harness import text_of
    from test_concept import CMONOID
    from test_concept_instance import C_ABOVE, MOD
    from test_define import COMMON_FACTOR
    from test_inductive import EV5, MYOR, MYORF
    from test_launcher import compiled, tat_new
    from test_quotient_type import FSET_WITH_LEMMA
    from test_typedef import DLIST_WITH_LEMMA
    simple = dict(premises=(), for_any=())
    theories = {
        "TAT_Parity_A": [lemma("parity_rev"), lemma("parity_rev_auto"), lemma("parity_rev_again"), SUM_UPTO,
                         COMMON_FACTOR, {"kind": "section", "name": "s", "title": "S",
                                         "children": [lemma("in_section", conclusion="True", **simple)]},
                         MYOR, MYORF, EV5],
        "TAT_Parity_T": [DLIST_WITH_LEMMA],
        "TAT_Parity_Q": [FSET_WITH_LEMMA, FSET_SIZE],
        "TAT_Parity_C": [CMONOID | {"children": [lemma("in_concept", conclusion="one = one", **simple)]},
                         {"kind": "concept_context", "target": "cmonoid",
                          "children": [lemma("in_context", conclusion="one = one", **simple)]},
                         MOD, C_ABOVE]}
    products = {
        "parity_rev": proved("simp"), "parity_rev_auto": proved("auto"), "parity_rev_again": proved("simp"),
        "sum_upto": {define.TERMINATION: proved('(relation "measure (\\<lambda>(i, N). N + 1 - i)", auto)')},
        "common_factor": {define.PATTERN_COMPLETENESS: proved("(auto intro!: Suc_lessI)")},
        "in_section": proved("simp"),
        "ev": proved("(cases P1; cases Q1; cases P2; cases Q2; simp add: le_bool_def)"),     # the one lemma, below
        "dlist": proved('(rule exI[of _ "[]"], simp)'), "dl_rev": proved("simp"),
        "dl_length_rev": proved("(transfer, simp)"),
        "fset": proved("(auto intro!: equivpI reflpI sympI transpI)"), "fmember_fempty": proved("(transfer, simp)"),
        "fcard_fempty": proved("(transfer, simp)"),
        "in_concept": proved("(rule refl)"), "in_context": proved("(rule refl)"),
        "int_mod_cmonoid": {concept_instance.AXIOMS: proved("(simp add: pos)")},
        "above_cmonoid": {"carrier: {x. n ≤ x} = {n..}": proved("(rule refl | auto)"), "one: n = n + 0": proved("simp"),
                          concept_instance.AXIOMS: proved("(insert nonneg, auto)")}}
    wd = tmp_path / "wd"
    wd.mkdir()
    assert tat_new("-P", std_harness.plugin, str(wd)).returncode == 0
    handle = await std_harness.converse(wd, request.node.nodeid)
    try:
        async with handle.client() as session:
            result = await session.call_tool("edit", {
                "action": "append", "target_id": "Sessions", "evaluate": True,
                "constructs": [ts.session("TAT_Parity", *(ts.theory(name) | {"children": children}
                                                          for name, children in theories.items()))]})
            assert not result.is_error and "Error:" not in text_of(result), text_of(result)
            nodes = [n for t in handle.forest.trees() for n in t._tree_order()]
            owing = [n for n in nodes if isinstance(n, common.With_Proof_Obligations)]
            for node in owing:                                  # every open obligation hashed
                assert node.goal_hashes is not None and len(node.goal_hashes) == len(node.open_obligations()), node.name
            std = {c for c in handle.forest.kinds.values() if c not in M.FRAMEWORK_NODE_CLASSES}
            assert {c for c in std if issubclass(c, common.With_Proof_Obligations)} <= {type(n) for n in owing}
            assert {c for c in std if issubclass(c, M.StdBlock)} <= {
                type(n) for n in nodes if isinstance(n, M.StdBlock) and any(isinstance(c, theorem.Theorem)
                                                                             for c in n.sub_nodes)}
            used = set()
            for node in owing:
                product = products.get(node.name)
                if isinstance(node, inductive.Inductive):
                    (goal,) = node.open_obligations()
                    product = {goal: product}
                if product is not None:
                    node.job().outcome = jobs.Succeeded(product)
                    used.add(node.name)
            assert used == set(products), set(products) - used
            for tree in handle.forest.trees():
                result = await session.call_tool("evaluate_to", {"node_id": f"theory_{tree.name}", "checks": "blocking"})
                assert not result.is_error, text_of(result)
            for node in owing:
                if isinstance(node.job().outcome, jobs.Succeeded):
                    assert node.check_outcome() is jobs.PASSED, (node.name, node.check_outcome())
    finally:
        await std_harness.await_ending()
    r = await compiled(std_harness, str(wd))
    assert r.returncode == 0 and r.stderr == "", r
    folder = wd / "theories" / "TAT_Parity"
    files = {name: (folder / f"{name}.thy").read_text() for name in theories}
    proofs = [line.strip() for text in files.values() for line in text.splitlines() if "stored_proof" in line]
    assert proofs.count("by (stored_proof ID1)") == 1 and "ID2" not in "".join(proofs), proofs
    counts = {name: (text.count("by stored_proof"), text.count("by (stored_proof ID"), text.count("sorry"))
              for name, text in files.items()}
    assert counts == {"TAT_Parity_A": (6, 1, 0), "TAT_Parity_T": (3, 0, 0), "TAT_Parity_Q": (3, 0, 2),
                      "TAT_Parity_C": (6, 0, 0)}, files
    assert files["TAT_Parity_C"].count(
        "  subgoal by stored_proof\n  subgoal by stored_proof\n  done\nsatisfies_concept_axioms\n  by stored_proof\n") == 1, files
    assert files["TAT_Parity_T"].count(" is length .\n") == files["TAT_Parity_Q"].count(' is "[]" .\n') == 1, files
    assert "apply pat_completeness\n  by stored_proof\n" in files["TAT_Parity_A"], files["TAT_Parity_A"]
    assert all((folder / f"{name}.proof-store").is_file() for name in theories)

    async def read(names):
        """Each file read as a build of its session reads it: its theory
        begun from its header on its imports, its folder the master
        directory."""
        ml = f"""
          fun as_built name =
            let
              val folder = Path.explode {ml_string(str(folder))};
              val text = File.read (Path.ext "thy" (Path.append folder (Path.basic name)));
              val header = Thy_Header.read Position.start text;
              val thy : Resources.thy =
                {{name = {{node = "", master_dir = folder, theory = "TAT_Parity." ^ name}}, pos = Position.none,
                  imports = [], options = [], keywords = #keywords header, condition_bad = (false, ""),
                  errors = [], initiators = []}};
              val theory = Resources.begin_theory thy (map (Build.get_theory o fst) (#imports header));
            in read_as_built_in folder theory text end;
        """ + "".join(f"val _ = writeln ({ml_string(name)} ^ \": \" ^ verdict (fn () => as_built {ml_string(name)}));\n"
                      for name in names)
        r = await ml_process(std_harness, ml, logic="TAT_Std", base="TAT_Std.TAT_Std",
                             options=("quick_and_dirty",))
        assert r.returncode == 0, (r.stdout, r.stderr)
        return dict(line.split(": ", 1) for line in r.stdout.splitlines() if line.split(": ", 1)[0] in names)
    assert await read(theories) == {name: "ok" for name in theories}
    for name in theories:
        (folder / f"{name}.proof-store").unlink()
    refused = await read(theories)
    assert all(verdict.startswith("refused: ") for verdict in refused.values()) and set(refused) == set(theories), refused


# --- TAT_Proof_Obligation.decide (§3), on a raw ML process of the heap the plugin runs on, the theory `Probe` begun on
#     the heap's top theory — the structure's file names AoA's structures —, the framework's ML from source

DECIDE_ML = [str(ROOT / "ML" / "TAT_Framework.ML"), str(ROOT / "ML" / "TAT_Common_Nodes.ML"),
             str(ROOT / "Isabelle_Std" / "ML" / "TAT_Proof_Obligation.ML")]

DECIDE_CASES = r"""
  datatype answer = datatype TAT_Framework.answer;
  val thy0 = Context.the_theory (Context.the_generic_context ());
  fun state name = Toplevel.make_state (SOME (Context.Theory (Theory.begin_theory (name, Position.none) [thy0])));
  val (st_0, st_T, st_F) = (state "Input", state "T", state "F");
  fun same (st, st') = Context.eq_thy (Toplevel.theory_of st, Toplevel.theory_of st');
  val runs = Unsynchronized.ref ([] : bool list);
  fun command refuse b st =
    (runs := b :: !runs;
     if not (same (st, st_0)) then Refused ["not the input state"]
     else if refuse b then Refused ["refused"] else Accepted (if b then st_T else st_F));
  fun show (Accepted (st, b)) =
        "Accepted " ^ (if same (st, st_T) then "T" else if same (st, st_F) then "F" else "0") ^ " " ^ Value.print_bool b
    | show (Refused msgs) = "Refused " ^ commas msgs;
  fun case_ label probe refuse needed =
    (runs := [];
     writeln (label ^ ": " ^ show (TAT_Proof_Obligation.decide {probe = probe, command = command refuse, needed = needed} st_0)
       ^ " runs=" ^ commas (map Value.print_bool (rev (! runs)))));
  val _ = case_ "1" true (K false) (K (Accepted true));
  val _ = case_ "2" false (K false) (K (Accepted false));
  val _ = case_ "3" true (K true) (K (Refused ["needed asked"]));
  val _ = case_ "4" true (K false) (fn st => Accepted (same (st, st_T)));
  val _ = case_ "5" true (K false) (K (Accepted false));
  val _ = case_ "6" true (K false) (K (Refused ["needed"]));
  val _ = case_ "7" true (K true) (K (Accepted true));
  val _ = case_ "8" true not (K (Accepted false));
  val _ = writeln "DECIDE DONE";
"""


async def test_tat_proof_obligation_decide_keeps_the_probe_where_needed_answers_its_value(std_harness, tmp_path):
    """§3: `decide` with a counting `command`, which accepts the input state
    alone, and a stub `needed`: the command runs with the probe's value on
    the input state and `needed` is asked of the probe's state; where it
    answers that value — a value given beforehand, or the answer of the
    probe's state — the probe's state and the value are the result after
    one run; otherwise the command runs again on the input state with the
    answer, yielding that run's state and the answer; a refused probe is
    the refusal, `needed` not asked; `needed` refused, or the second run
    refused, is the refusal with no run after.  On the heap the plugin
    runs on, the framework's ML and the structure's file evaluated from
    source inside the context of a theory on the heap's top theory, where
    AoA's structures the file names are visible."""
    cases = tmp_path / "decide_cases.ML"
    cases.write_text(DECIDE_CASES)
    files = ", ".join(ml_string(f) for f in [*DECIDE_ML, str(cases)])
    r = await ml_process(std_harness, f"val _ = in_theory thy0 [{files}];",
                         logic="TAT_Std", base="TAT_Std.TAT_Std")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and "DECIDE DONE" in lines, (r.stdout[-3000:], r.stderr[-3000:])
    assert [line for line in lines if line[:1] in "12345678" and line[1:3] == ": "] == [
        "1: Accepted T true runs=true", "2: Accepted F false runs=false", "3: Refused refused runs=true",
        "4: Accepted T true runs=true", "5: Accepted F false runs=true, false", "6: Refused needed runs=true",
        "7: Refused refused runs=true", "8: Refused refused runs=true, false"], lines


# --- the three words of a class that defines (§3), through the stand-in

class Defining_Stand_In(Stand_In):
    """`Stand_In` as a class that defines: its third word."""
    unverified_word = "unverified definition"


class Owing_Nothing_Stand_In(Defining_Stand_In):
    """A class that defines with nothing to prove, as a `Define` with no open
    obligation: `owes_proof()` false."""
    def owes_proof(self):
        return False


def test_proof_mark_reads_the_three_words_of_a_class_that_defines():
    """§3: with `unverified_word`, the line is the valid word alone once the
    proof stands or when the node owes none, the unverified word with the
    proof's word before, `proven` never; without it, `Theorem`'s table;
    `proven`, `unverified` and `proof_mark` read the node alone — its
    words and its `owes_proof()` —, the one computation
    `With_Proof_Obligations.mark` is; `owing_line()` is `Node`'s `None` on
    a class that gives none."""
    from isabelle_theory_agent.jobs import NOT_STARTED, PASSED
    from test_theorem import BAD, PROVED, with_proof
    kinds = {**ts.KINDS, "lemma": Defining_Stand_In, "plain": Stand_In, "free": Owing_Nothing_Stand_In}
    f = Forest_Under_Test(kinds=kinds)
    (s,) = run(locked(f, edit.insert(f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        lemma("p"), lemma("q", kind="plain"), lemma("r", kind="free")]})])))
    (x,) = s.sub_nodes
    p, q, r = x.sub_nodes
    assert p.mark(M.BRIEFING, 0) == "not evaluated, proof not started" and not common.unverified(p)
    for n in (p, q, r):
        with_proof(n, M.READY_CLEAN, NOT_STARTED)
    assert p.mark(M.BRIEFING, 0) == "unverified definition, proof not started" and common.unverified(p)
    assert r.mark(M.BRIEFING, 0) == "valid definition" and not common.unverified(r)        # owes nothing
    assert q.mark(M.BRIEFING, 0) == "valid definition, proof not started"                  # no third word
    assert common.proof_mark(p) == p.mark(M.BRIEFING, 0) and common.proof_mark(q) == q.mark(M.BRIEFING, 0)
    for n in (p, q):
        with_proof(n, M.READY_CLEAN, PROVED, PASSED)
    assert p.mark(M.BRIEFING, 0) == "valid definition" and common.proven(p) and not common.unverified(p)
    assert q.mark(M.BRIEFING, 0) == "valid definition, proven"
    with_proof(p, M.READY_CLEAN, PROVED, BAD)
    assert p.mark(M.BRIEFING, 0) == "unverified definition, bad proof" and not common.proven(p)
    with_proof(p, M.NOT_EVALUATED, PROVED, BAD)
    assert p.mark(M.BRIEFING, 0) == "not evaluated" and not common.unverified(p)
    assert p.owing_line() is None
    assert Proof_Obligation.unverified_word is None and theorem.Theorem.unverified_word is None
    assert typedef.Typedef.unverified_word == "unverified definition"
    assert common.With_Proof_Obligations.owes_proof(p) and Proof_Obligation.owes_proof(p)      # the default: always


# --- `Lifting_Closing`'s two sentences and its hook (§6)

def test_lifting_closing_s_sentences_are_section_6_s_and_a_base_whose_setup_is_not_made_refuses_children(monkeypatch):
    """§6: the refusal sentence, the `children` description and the children
    header, the one home of each, verbatim §6's three blocks, the
    description taken by both classes' schemas, the header `Lifting_Block`'s
    (PRINT.md §2); on the base `is_lifting_setup_made()` is true, so
    `refuses_children()` is false, `cannot_hold` admits a lemma and refuses
    a type definition with §1's remedy, and the ending's two hooks do their
    work — `close` called, the two lines written —; a class on it answering
    false refuses children, `cannot_hold` answering the sentence for a
    lemma and §1's remedy first for a type definition, its ending the copy
    and nothing written, `StdBlock`'s defaults."""
    [refusal, description, header] = fenced_blocks(COMMON, "6.")
    assert [common.LIFTING_REFUSAL] == refusal and [common.LIFTING_CHILDREN_DESCRIPTION] == description
    assert header == [common.LIFTING_CHILDREN_HEADER + ":"]
    for schema in (typedef.Typedef.construct_schema, quotient_type.QuotientType.construct_schema):
        assert schema is not None and schema["properties"]["children"]["description"] == common.LIFTING_CHILDREN_DESCRIPTION
    assert Lifting_Block.children_header == common.LIFTING_CHILDREN_HEADER
    for cls in (typedef.Typedef, quotient_type.QuotientType, lifting_context.LiftingContext):
        assert "children_header" not in vars(cls)                                    # one home: no class sets it again

    class Unmade(quotient_type.QuotientType):           # a block on the base whose beginning made no setup
        def is_lifting_setup_made(self):
            return False
    loaded = plugin.load(["isabelle_theory_agent.std"])
    kinds = {**ts.KINDS, **{k: c for k, c in loaded.kinds.items() if c not in M.FRAMEWORK_NODE_CLASSES}, "unmade": Unmade}
    f = Forest_Under_Test(kinds=kinds)
    (s,) = run(locked(f, edit.insert(f, 0, [session("Arith", theory("X", kind="fake_theory") | {"children": [
        FSET, {**FSET, "kind": "unmade", "type_name": "gset", "children": []}, lemma("p"), definition(LIST)]})])))
    (x,) = s.sub_nodes
    made, unmade, p, lst = x.sub_nodes
    assert made.is_lifting_setup_made() is True and made.refuses_children() is False
    assert made.cannot_hold(p, 1) is None and made.cannot_hold(lst, 2) == common.MOVE_IT_OUT
    assert unmade.is_lifting_setup_made() is False and unmade.refuses_children() is True
    assert unmade.cannot_hold(p, 1) == common.LIFTING_REFUSAL and unmade.cannot_hold(lst, 1) == common.MOVE_IT_OUT
    calls = stand_ins.callbacks(monkeypatch, {"TAT.Lifting_Closing.close": lambda args: []})
    for node in (made, unmade):
        assert run_operation(node, M.Operation_Name.ENDING) == M.READY_CLEAN
    assert [args[2] for _, args in calls] == ["fset"]
    assert ("copy", (unmade._state_before_ending.name, unmade.resulting_state().name)) in tm.TABLE.calls
    out = tree_output(made)
    assert made.emit_ending(1, out) == 1 and out.getvalue() == "\n  lifting_update fset.lifting\n  lifting_forget fset.lifting\n"
    out = tree_output(unmade)
    assert unmade.emit_ending(1, out) == 1 and out.getvalue() == ""


# --- the predicate a concept's type names

def test_concept_predicate_is_the_type_constructor_written_last():
    """The name written last, dots and `⇩` included; None where no name
    ends the text."""
    assert common.concept_predicate("'a comm_group") == "comm_group"
    assert common.concept_predicate("'a Group.group") == "Group.group"
    assert common.concept_predicate("'a group⇩C") == "group⇩C"
    assert common.concept_predicate("'a group\\<^sub>C") == "group⇩C"
    assert common.concept_predicate("('a)") is None


# --- `check_dotted_name` and `Variable_With_Syntax` (§4)

def test_check_dotted_name_renders_section_4_s_sentence():
    """§4: one sentence, the noun what the name names, the grammar text the
    framework's; each part an identifier not ending with an underscore; a
    repeat the shared sentence."""
    [[type_sentence]] = [b for b in fenced_blocks(COMMON, "4.") if b[0].startswith("The field `types[0]`")]
    assert type_sentence.endswith(GRAMMARS["fact name"] + ".")
    check, term = common.check_dotted_name, IsaTerm.from_agent
    for text in ("fset", "FSet.fset", "ε", "a.b.c"):
        check(term(text), "f", (), "type")
    for text in ("fset_", "", "1st", "x y", "a..b", ".fset", "fset.", "FSet.fset_", "h\\<nat>", "fset-set", "'a"):
        with pytest.raises(InvalidField) as e:
            check(term(text), "types[0]", (), "type")
        assert str(e.value) == type_sentence, text
    with pytest.raises(InvalidField) as e:
        check(term("fset"), "types[1]", (term("fset"),), "type")
    assert str(e.value) == "The field `types[1]` repeats `fset`."


def test_variable_with_syntax_holds_an_annotation_or_none_and_fixes_text_writes_section_4_s_example():
    """§4: a `Mixfix`, or None for `syntax` left out; the image has no key
    for none; the wire; `fixes_text` with `print_name`; a stored
    `{"form": "NoSyntax"}`, a form the unions no longer have, read as
    none."""
    V = common.Variable_With_Syntax
    f = V.of_image({"name": "f", "type": "'a ⇒ 'a ⇒ 'a", "syntax": {"form": "infixl", "symbol": "⊗", "priority": 70}})
    assert f == V(IsaTerm.from_agent("f"), IsaTerm.from_agent("'a ⇒ 'a ⇒ 'a"), Infix("infixl", IsaTerm.from_agent("⊗"), 70))
    g = V.of_image({"name": "g", "type": "", "syntax": {"form": "NoSyntax"}})       # a store written before the arm went
    assert g == V(IsaTerm.from_agent("g"), None, None)
    h = V.of_image({"name": " h\n"})
    assert h == V(IsaTerm.from_agent("h"), None, None)
    for v in (f, h):
        assert V.of_image(v.image()) == v
    assert g.image() == {"name": "g"} and h.image() == {"name": "h"}
    assert f.wire() == ("f", "'a \\<Rightarrow> 'a \\<Rightarrow> 'a", '(infixl "\\<otimes>" 70)')
    assert h.wire() == ("h", None, None)
    assert common.fixes_text([f, g, h], M.print_name) == 'f :: "\'a ⇒ \'a ⇒ \'a" (infixl "⊗" 70) and g and h'
    assert common.fixes_text([f], IsaTerm.to_unicode) == 'f :: \'a ⇒ \'a ⇒ \'a (infixl "⊗" 70)'
    assert common.fixes_text([h], marked) == "<h>" and common.fixes_text([], str) == ""
    for defs, name in ((common.MIXFIX_DEFS, "Mixfix"), (common.TYPE_MIXFIX_DEFS, "TypeMixfix")):
        assert all(arm["properties"]["form"]["enum"] != ["NoSyntax"] for arm in defs[name]["anyOf"])


# --- TAT_Mixfix (§4), on a raw ML process of the heap the plugin runs on: the structure's file from source

TAT_MIXFIX_ML = ROOT / "Isabelle_Std" / "ML" / "TAT_Mixfix.ML"

READ_TEXT_CASES = BUILD_READER + r"""
  val thy = Context.the_theory (Context.the_generic_context ());
  val ctxt = Proof_Context.init_global thy;
  fun said (i, (typ, text)) =
    writeln ("READ " ^ string_of_int i ^ ": " ^ verdict (fn () => TAT_Mixfix.read ctxt (SOME text)) ^ " | "
      ^ verdict (fn () => read_as_built thy ("theory A\n  imports Main\nbegin\nconsts c :: " ^ quote typ ^ " " ^ text ^ "\nend\n")));
  val _ = List.app said [%s];
  val _ = writeln "READ DONE";
"""
READ_TEXTS = [                       # an annotation in its ascii, as `mixfix_text` writes it, a type it fits, what `read` says
    ('("\\<foo _" [10] 10)', "nat => nat", 'refused: Malformed symbolic character: "\\<foo"'),
    ('(infixl "\\<foo" 65)', "nat => nat => nat", 'refused: Malformed symbolic character: "\\<foo"'),
    ('("\\<^cancel>\\<open>\\<foo\\<close> _" [10] 10)', "nat => nat", 'refused: Malformed symbolic character: "\\<foo"'),
    ('("\\< _")', "nat => nat", 'refused: Malformed symbolic character: "\\<"'),
    ('("\\<^marker>\\<open>m\\<close> _" [10] 10)', "nat => nat", "ok"),   # a marker: a delimiter, its body never evaluated
    ('("\\<odot> _" [10] 10)', "nat => nat", "ok"), ('("a\\"b _")', "nat => nat", "ok"), ('("a\\\\b _")', "nat => nat", "ok")]


async def test_tat_mixfix_refuses_a_malformed_symbol_as_the_build_does(std_harness, tmp_path):
    """§4: `read_text` refuses an annotation with a malformed symbol in any
    token, with Isabelle's own message; a well-formed symbol, a marker with
    its cartouche and an escaped quote or backslash are read.  A build
    reading a `consts` with the annotation, asked on every run, refuses it
    exactly where `read_text` does."""
    cases = tmp_path / "read_cases.ML"
    cases.write_text(READ_TEXT_CASES % ", ".join(f"({i}, ({ml_string(typ)}, {ml_string(t)}))"
                                                 for i, (t, typ, _) in enumerate(READ_TEXTS)))
    files = ", ".join(ml_string(f) for f in [str(TAT_MIXFIX_ML), str(cases)])
    r = await ml_process(std_harness, f"val _ = in_theory thy0 [{files}];",
                         logic="TAT_Std", base="TAT_Std.TAT_Std")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and "READ DONE" in lines, (r.stdout[-3000:], r.stderr[-3000:])
    said = {int(m[1]): (m[2], m[3]) for m in (re.fullmatch(r"READ (\d+): (.*) \| (.*)", line) for line in lines) if m}
    tat = [said[i][0] for i in range(len(READ_TEXTS))]
    assert tat == [expected for _, _, expected in READ_TEXTS], said
    assert [said[i][1] for i in range(len(READ_TEXTS))] == [
        "ok" if v == "ok" else "refused: Malformed command syntax" for v in tat], said


def test_the_proof_job_s_short_construct_line_is_section_3_s():
    """§3's table: `Proof_Job`'s shorter form of the line telling the agent
    to call `construct` (PRINT.md §2)."""
    [row] = [cells for cells in table_rows(DOCS / "node_classes" / "COMMON.md", "3.")
             if cells[0] == "`short_construct_line`"]
    sentence = row[1].split("``")[1]
    assert common.Proof_Job.short_construct_line() == sentence
