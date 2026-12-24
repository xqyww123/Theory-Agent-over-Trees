"""`compile.py` (COMPILATION.md §2, §5) on fake node classes and a real
working directory, without Isabelle, Isabelle's check faked: which trees
are written and why not, the files' and the ROOT's text, `theories/`
after a compile, the report.
Run: python -m pytest test/test_compile.py
"""

import os
from pathlib import Path

import pytest
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode

import stand_ins
import test_model as tm
import test_session_theory as ts
from baselines import DOCS, fenced_blocks
from test_model import locked, run

import isabelle_theory_agent.model as M
from isabelle_theory_agent import compile as C, edit, invariants
from isabelle_theory_agent.exceptions import TAT_StartupError
from isabelle_theory_agent.model import Session
from isabelle_theory_agent.store import Forest_Store

table = ts.table                     # the fake state slot table and the fake wire, per test

SESSION_OF = {"Main": "HOL"}         # the fake Isabelle: the session of a theory outside the forest


class Fake_Theory(ts.Fake_Theory):
    """Records `import_sessions` as the real header's run does: the
    session each import belongs to."""
    def _beginning_opr_answer(self, answer):
        self.import_sessions = [item.split(".")[0] if "." in item
                                else SESSION_OF.get(item, self.session().name)
                                for item in self.imports]
        return super()._beginning_opr_answer(answer)


class Willing_Theory(Fake_Theory):
    """A class that widens `can_emit`: it writes whatever its statuses."""
    def can_emit(self): return True


class Lemma(tm.T):
    """A leaf whose failure carries the message of the document's example."""
    def _opr_answer(self, answer):
        status = super()._opr_answer(answer)
        if isinstance(status, M.CannotEvaluate):
            return M.CannotEvaluate((IsaTerm.from_isabelle(
                'Type unification failed: Clash of types "nat" and "bool"'),))
        return status


class Silent_Section(tm.Block):
    """A class's own refusal: it runs, and does not emit."""
    def can_emit(self): return False


KINDS = {"session": Session, "theory": Fake_Theory, "willing": Willing_Theory,
         "lemma": Lemma, "section": Silent_Section, "block": tm.Block}

theory, session = ts.theory, ts.session


def lemma(name, fail=False):
    return {"kind": "lemma", "name": name, "fail": fail}


def forest(directory, *sessions, kinds=KINDS):
    """A forest on `directory` as its working directory."""
    directory.mkdir(exist_ok=True)
    log = stand_ins.log()
    f = M.Forest(M.Conversation(directory, log, stand_ins.ending()),
                 Forest_Store(":memory:", log), kinds)
    insert(f, f, 0, list(sessions))
    return f


def insert(f, parent, index, raws):
    return run(locked(f, edit.insert(parent, index, raws)))


def listing(directory):
    """Every entry under `directory`, relative to it, sorted, with its kind
    as `lstat` reads it; a link is not entered."""
    entries = []
    for root, folders, files in os.walk(directory):
        for name in folders + files:
            path = Path(root, name)
            entries.append((str(path.relative_to(directory)),
                            "link" if path.is_symlink() else "folder" if path.is_dir() else "file"))
    return sorted(entries)


def compiled(monkeypatch, f, refusal=None):
    """`compile` on `f`, Isabelle's check faked to answer `refusal`: the
    trees' decisions, and the calls of the ML side."""
    calls = stand_ins.callbacks(monkeypatch, {"TAT.check_output": lambda directory: refusal})
    return run(C.compile(f)), calls


def sorting(directory):
    """The forest of COMPILATION.md §2's report: `Sorting`, `Merge` and
    `Late` are the written trees."""
    f = forest(directory, session(
        "Sorting",
        theory("Sorting"),
        theory("Merge", "Sorting", "HOL-Library.Multiset"),
        theory("Sum") | {"children": [lemma("sum_comm", fail=True)]},
        theory("Perm"),
        theory("Uses", "Sum"),
        theory("Odd") | {"children": [{"kind": "section", "name": "Old"}]},
        theory("Early", "Late"),
        theory("Late"),
        description="Sorting, verified.",
        options=[{"name": "quick_and_dirty", "value": "true"}, {"name": "document", "value": "false"}]))
    run(f.evaluate_to(None, True))
    perm = f.sub_nodes[0].sub_nodes[3]
    insert(f, perm, 0, [lemma("perm_length")])              # an edit left unevaluated
    return f


# --- the document's example ---------------------------------------------------

def test_the_report_and_the_root_of_compilation_md_section_2(tmp_path, monkeypatch):
    directory = tmp_path / "work"
    f = sorting(directory)
    (directory / "Old").mkdir()
    (directory / "Old" / "Stale.thy").write_text("theory Stale imports Main begin end\n")
    root_example, report_example = fenced_blocks(DOCS / "COMPILATION.md", "2.")

    trees, calls = compiled(monkeypatch, f)
    theories = directory / "theories"
    assert C.report_lines(trees) == report_example
    assert (theories / "ROOT").read_text() == ascii_of_unicode("\n".join(root_example) + "\n")
    assert "\\<open>Sorting, verified.\\<close>" in (theories / "ROOT").read_text()
    assert calls == [("TAT.check_output", str(directory / "theories.new"))]

    by_name = {tree.name: reason for tree, reason in trees}
    assert [tree.name for tree, _ in trees] == [
        "Sorting", "Merge", "Sum", "Perm", "Uses", "Odd", "Early", "Late"]      # tree order
    assert by_name["Sorting"] is by_name["Merge"] is by_name["Late"] is None
    named = {t.name: t for t in f.trees()}
    assert by_name["Sum"] == C.Does_Not_Emit(named["Sum"].sub_nodes[0])
    assert by_name["Perm"] == C.Does_Not_Emit(named["Perm"].sub_nodes[0])
    assert by_name["Uses"] == C.Import_Not_Written(named["Sum"])
    assert by_name["Odd"] == C.Does_Not_Emit(named["Odd"].sub_nodes[0])
    assert by_name["Early"] == C.Order_Constraint(named["Late"])
    # `theories/`: the written trees' files and the ROOT; a tree imported by an
    # unwritten one is written all the same; nothing outside it touched
    assert listing(theories) == [
        ("ROOT", "file"), ("Sorting", "folder"), ("Sorting/Late.thy", "file"), ("Sorting/Merge.thy", "file"),
        ("Sorting/Sorting.thy", "file")]
    assert (theories / "Sorting" / "Merge.thy").read_text() == (
        'theory "Merge"\n  imports "Sorting" "HOL-Library.Multiset"\nbegin\nend\n')
    assert (directory / "Old" / "Stale.thy").read_text() == "theory Stale imports Main begin end\n"
    # a second compile writes the same
    before = {path: (theories / path).read_bytes() for path, kind in listing(theories) if kind == "file"}
    again, _ = compiled(monkeypatch, f)
    assert C.report_lines(again) == report_example
    assert {path: (theories / path).read_bytes() for path, kind in listing(theories) if kind == "file"} == before


def test_a_files_text_is_converted_once_and_ends_every_line(tmp_path, monkeypatch):
    f = forest(tmp_path / "work", session("S", theory("A") | {"children": [
        lemma("x"), {"kind": "block", "name": "B", "children": [lemma("y")]}]}))
    run(f.evaluate_to(None, False))
    rendering = C.render(f)
    (text,) = rendering.files.values()
    assert list(rendering.files) == [C.Path("S/A.thy")]
    assert text == ('theory "A"\n  imports "Main"\nbegin\n'
                    'text \\<open>x\\<close>\n'
                    '\n'
                    'section \\<open>B\\<close>\n'
                    'text \\<open>y\\<close>\n'
                    'text \\<open>end of B\\<close>\n'
                    'end\n')
    assert "‹" not in text and ascii_of_unicode(text) == text           # idempotent
    compiled(monkeypatch, f)
    assert (tmp_path / "work" / "theories" / "S" / "A.thy").read_text() == text


def test_the_store_mirror_catches_what_a_compile_could_not_read(tmp_path):
    """COMPILATION.md §3: on a loaded forest every instant status is
    `not_evaluated`, and a field that was not stored is gone; a class whose
    emission reads either answers differently there, and the package's
    helper says so at once — in `can_emit`, in a file's text, in the ROOT,
    in the report."""
    class Refuses_By_An_Instant_Status(Lemma):
        def can_emit(self): return all(isinstance(s, M.Ready) for s in self.evaluation_statuses())
    class Emits_An_Instant_Status(Lemma):
        def emit(self, indent, out):
            out.write(f"text \\<open>{self.name}, finished: {self.is_finished()}\\<close>\n")
            return indent
    class Stores_No_Import_Sessions(Fake_Theory):
        def to_store(self, rows):
            rows.put("name", self.name)
            rows.put("imports", self.imports)
            rows.put("keywords", [])
    class Stores_No_Keywords(Fake_Theory):
        def to_store(self, rows):
            rows.put("name", self.name)
            rows.put("imports", self.imports)
            rows.put("import_sessions", self.import_sessions)
    class Stores_Another_Name(Lemma):
        def to_store(self, rows):
            super().to_store(rows)
            rows.put("name", self.name + "_stored")
    kinds = KINDS | {"refusing": Refuses_By_An_Instant_Status, "emitting": Emits_An_Instant_Status,
                     "forgetful": Stores_No_Import_Sessions, "unkeyed": Stores_No_Keywords,
                     "renamed": Stores_Another_Name}

    sound = sorting(tmp_path / "sound")
    invariants.assert_store_mirrors(sound)

    def mirrored(case, tree, message, ignore_error=False):
        f = forest(tmp_path / case, session("S", tree), kinds=kinds)
        run(f.evaluate_to(None, ignore_error))
        with pytest.raises(AssertionError, match=message):
            invariants.assert_store_mirrors(f)
        return f

    f = mirrored("refusing", theory("A") | {"children": [{"kind": "refusing", "name": "x"}]},
                 "can_emit is True, and False once loaded")
    assert all(n.can_emit() for n in f.trees()[0]._tree_order())       # in memory, it writes
    mirrored("emitting", theory("A") | {"children": [{"kind": "emitting", "name": "x"}]},
             "S/A.thy: the loaded forest writes another text")
    mirrored("forgetful", theory("A", "HOL-Library.Multiset", kind="forgetful"),
             "ROOT: the loaded forest writes another text")
    mirrored("unkeyed", theory("A", kind="unkeyed"), "can_emit is True, and False once loaded")
    mirrored("renamed", theory("A") | {"children": [{"kind": "renamed", "name": "x", "fail": True}]},
             "the report: ", ignore_error=True)


# --- which trees, and why not --------------------------------------------------

def test_an_import_cycle_writes_no_member(tmp_path, monkeypatch):
    """A tree reached again while its own decision is being made lies on
    an import cycle and is not written, whatever its nodes answer; the
    chain of reasons ends at the member that breaks the order
    constraint."""
    f = forest(tmp_path / "work", session(
        "S", theory("A", "B", kind="willing"), theory("B", "A", kind="willing"),
        theory("C", "B", kind="willing"), theory("Self", "Self", kind="willing"),
        theory("Free", kind="willing")))
    a, b, c, itself, free = f.trees()
    trees, _ = compiled(monkeypatch, f)
    assert dict(trees) == {a: C.Order_Constraint(b), b: C.Import_Not_Written(a),
                           c: C.Import_Not_Written(b), itself: C.Order_Constraint(itself),
                           free: None}
    assert C.report_lines(trees) == [
        "S/A.thy not written: it imports S.B, which is placed after it",
        "S/B.thy not written: it imports S.A, which is not written",
        "S/C.thy not written: it imports S.B, which is not written",
        "S/Self.thy not written: it imports itself",
        "S/Free.thy written",
        "ROOT written"]


def test_the_reasons_in_their_order(tmp_path):
    """COMPILATION.md §2's four reasons, first that holds: an unwritten
    import placed before; a stored failure, or a class's refusal; the
    order constraint; a node not evaluated."""
    f = forest(tmp_path / "work", session(
        "S",
        theory("Bad") | {"children": [lemma("broken", fail=True)]},
        theory("Both", "Bad", "After") | {"children": [lemma("late")]},
        theory("Quiet") | {"children": [{"kind": "section", "name": "Old"}]},
        theory("Failing_Importer", "Quiet") | {"children": [lemma("broken1", fail=True)]},
        theory("Failed", "After") | {"children": [lemma("broken2", fail=True), lemma("unreached")]},
        theory("Refusing", "After") | {"children": [{"kind": "section", "name": "Older"}]},
        theory("Ordered", "After"),
        theory("After")))
    bad, both, quiet, failing_importer, failed, refusing, ordered, after = f.trees()
    run(f.evaluate_to(None, True))
    # `Failed` and `Refusing` ran before a move put `After` behind them:
    # what they stored keeps its line
    run(locked(f, edit.move(after, f.sub_nodes[0], 0)))
    run(f.evaluate_to(None, True))
    run(locked(f, edit.move(after, f.sub_nodes[0], 7)))
    reasons = dict(C.render(f).trees)
    assert reasons[bad] == C.Does_Not_Emit(bad.sub_nodes[0])
    assert reasons[both] == C.Import_Not_Written(bad)                   # 1, before its own state
    assert reasons[failing_importer] == C.Import_Not_Written(quiet)     # 1, before its stored failure
    assert reasons[failed] == C.Does_Not_Emit(failed.sub_nodes[0])      # 2, before the order constraint
    assert reasons[refusing] == C.Does_Not_Emit(refusing.sub_nodes[0])  # 2 is a class's refusal too
    assert reasons[ordered] is None            # evaluated before the move: written, the import after it too
    assert reasons[after] is None
    # an order violation on a tree never evaluated: 3, before 4
    (fresh,) = insert(f, f.sub_nodes[0], 3, [theory("Fresh", "After") | {"children": [lemma("z")]}])
    assert dict(C.render(f).trees)[fresh] == C.Order_Constraint(after)
    # the same tree placed last: 4, at the first node not evaluated — its
    # `Theory` node, met at its beginning, before its children
    run(locked(f, edit.move(fresh, f.sub_nodes[0], 8)))
    assert dict(C.render(f).trees)[fresh] == C.Does_Not_Emit(fresh)


def test_which_tree_a_reason_names(tmp_path):
    """COMPILATION.md §2: rule 1 names the first unwritten import placed
    before the tree, in the order of its `imports`; rule 3 the first
    misplaced import that is not written, else the first."""
    f = forest(tmp_path / "work", session(
        "S",
        theory("P") | {"children": [lemma("p", fail=True)]},
        theory("Q") | {"children": [lemma("q", fail=True)]},
        theory("Importer", "Q", "P"),
        theory("Early", "W1", "U"),
        theory("Earlier", "W2", "W1"),
        theory("W1"), theory("W2"),
        theory("U") | {"children": [lemma("u", fail=True)]}))
    p, q, importer, early, earlier, w1, w2, u = f.trees()
    run(f.evaluate_to(None, True))
    trees = C.render(f).trees
    reasons = dict(trees)
    assert reasons[w1] is reasons[w2] is None
    assert reasons[importer] == C.Import_Not_Written(q)         # the first of its `imports`, not of the trees
    assert reasons[early] == C.Order_Constraint(u)              # the first that is not written
    assert reasons[earlier] == C.Order_Constraint(w2)           # all written: the first of its `imports`
    assert C.report_lines(trees)[4:9] == [
        "S/Importer.thy not written: it imports S.Q, which is not written",
        "S/Early.thy not written: it imports S.U, which is placed after it",
        "S/Earlier.thy not written: it imports S.W2, which is placed after it",
        "S/W1.thy written", "S/W2.thy written"]


def test_the_report_gives_a_status_message_by_its_text(tmp_path):
    """COMPILATION.md §2: a `Status_Message` among the refusing operation's
    messages is reported by its text, as a bare message is; its header
    and key are the rendering's (PRINT.md §3)."""
    f = forest(tmp_path / "work", session("S", theory("U") | {"children": [lemma("u", fail=True)]}))
    (u,) = f.trees()
    run(f.evaluate_to(None, True))
    u.sub_nodes[0]._last_evaluation_statuses[0] = M.CannotEvaluate((
        M.Status_Message(IsaTerm.from_agent("why\n  deeper"), "Hint:", (0, "Probe: why")),
        IsaTerm.from_agent("bare")))
    assert C.report_lines(C.render(f).trees)[:4] == [
        "S/U.thy not written: lemma_u failed", "  why", "    deeper", "  bare"]


def test_a_nesting_node_is_met_at_its_beginning_when_that_did_not_pass(tmp_path):
    """The scan runs in the walk's order of operations: a nesting node
    whose beginning failed is named before its children, which never ran;
    one that passed is met at its ending, after them."""
    f = forest(tmp_path / "work", session(
        "S",
        theory("Opening") | {"children": [
            {"kind": "block", "name": "B", "fail": True, "children": [lemma("inside")]}]},
        theory("Closing") | {"children": [
            {"kind": "block", "name": "E", "children": [lemma("inner", fail=True)]}]}))
    opening, closing = f.trees()
    run(f.evaluate_to(None, True))
    reasons = dict(C.render(f).trees)
    assert reasons[opening] == C.Does_Not_Emit(opening.sub_nodes[0])    # the block, not `inside`
    assert reasons[closing] == C.Does_Not_Emit(closing.sub_nodes[0].sub_nodes[0])
    assert C.report_lines(C.render(f).trees)[0] == \
        "S/Opening.thy not written: block_B failed"


# --- the ROOT -------------------------------------------------------------------

def test_the_roots_clauses_and_quoting(tmp_path, monkeypatch):
    f = forest(
        tmp_path / "work",
        session("HOL-Extras", theory("A", "Main", "HOL-Library.Multiset", "HOL-Algebra.Group",
                                     "HOL-Library.FSet"),
                theory("Own", "A"),
                theory("Failing", "ZF.ZF") | {"children": [lemma("broken", fail=True)]},
                theory("Unrun", "FOL.FOL"),
                description='A ‹quoted› word \\<open>and\\<close> a second line\nhere ›',     # a stray mark: `"`
                options=[{"name": "document", "value": '"pdf"'},
                         {"name": "document_tags", "value": 'a"b\\c'}]),
        session("Bare"),
        session("Uses", theory("B", "HOL-Extras.A"), parent_session="HOL-Library"))
    extras, bare, uses = f.sub_nodes
    a, own, failing, unrun = extras.sub_nodes
    run(own.evaluate_to(None, False))
    run(failing.evaluate_to(None, True))
    run(uses.evaluate_to(None, False))
    # as they arrive: neither sorted nor each once, the parent and the session itself among them
    assert a.import_sessions == ["HOL", "HOL-Library", "HOL-Algebra", "HOL-Library"]
    assert (own.import_sessions, failing.import_sessions, unrun.import_sessions) == \
        (["HOL-Extras"], ["ZF"], [])
    compiled(monkeypatch, f)
    assert (tmp_path / "work" / "theories" / "ROOT").read_text() == ascii_of_unicode(
        'session "HOL-Extras" in "HOL-Extras" = "HOL" +\n'
        '  description ‹A ‹quoted› word \\<open>and\\<close> a second line\nhere "›\n'
        '  options ["document" = "pdf", "document_tags" = "a\\"b\\\\c"]\n'
        '  sessions\n'                       # of the written trees: sorted, each once, less the
        '    "HOL-Algebra"\n'                # parent and the session itself
        '    "HOL-Library"\n'
        '  theories\n'
        '    "A"\n'
        '    "Own"\n'
        '\n'
        'session "Bare" in "Bare" = "HOL" +\n'     # no description, no options, no tree: the entry stays
        '\n'
        'session "Uses" in "Uses" = "HOL-Library" +\n'
        '  sessions\n'
        '    "HOL-Extras"\n'
        '  theories\n'
        '    "B"\n')
    assert (tmp_path / "work" / "theories" / "Bare").is_dir()    # and so does its folder, which compile makes


def test_the_empty_forest_compiles_to_a_root_with_no_entry(tmp_path, monkeypatch):
    f = forest(tmp_path / "work")
    trees, _ = compiled(monkeypatch, f)
    assert listing(tmp_path / "work" / "theories") == [("ROOT", "file")]
    assert (tmp_path / "work" / "theories" / "ROOT").read_text() == "" and C.report_lines(trees) == ["ROOT written"]


# --- `theories/` ------------------------------------------------------------------

def previous(directory):
    """`theories/` as a previous compile left it, a file of its own in it."""
    (directory / "theories" / "S").mkdir(parents=True)
    (directory / "theories" / "S" / "Gone.thy").write_text("the previous compile's")


def test_the_check_reads_the_new_output_and_a_pass_puts_it_in_place(tmp_path, monkeypatch):
    """COMPILATION.md §2, §5: Isabelle's check is asked of `theories.new`,
    which holds the new output while `theories/` still holds the previous
    one; on a pass the new output takes `theories/`'s place whole, both
    siblings gone, and nothing outside them touched."""
    directory = tmp_path / "work"
    f = forest(directory, session("S", theory("A")))
    run(f.evaluate_to(None, False))
    previous(directory)
    (directory / "S").mkdir()
    (directory / "S" / "A.proof-store").write_text("AoA's, beside the master_dir")
    (directory / "stray.thy").write_text("not TAT's")
    seen = []

    def check(new):
        seen.append((listing(Path(new)), listing(directory / "theories")))
    stand_ins.callbacks(monkeypatch, {"TAT.check_output": check})
    trees = run(C.compile(f))
    assert seen == [([("ROOT", "file"), ("S", "folder"), ("S/A.thy", "file")],
                     [("S", "folder"), ("S/Gone.thy", "file")])]
    assert C.report_lines(trees) == ["S/A.thy written", "ROOT written"]
    assert listing(directory / "theories") == [("ROOT", "file"), ("S", "folder"), ("S/A.thy", "file")]
    assert not (directory / "theories.new").exists() and not (directory / "theories.old").exists()
    assert (directory / "S" / "A.proof-store").read_text() == "AoA's, beside the master_dir"
    assert (directory / "stray.thy").read_text() == "not TAT's"


def test_a_refusal_leaves_theories_as_it_was_and_its_output_until_the_next_compile(tmp_path, monkeypatch):
    """COMPILATION.md §2, §5: Isabelle refusing the new output, the compile
    raises `TAT_StartupError` with Isabelle's message as its whole text,
    `theories/` untouched; the refused output stays in `theories.new`
    until the next compile's start removes it."""
    directory = tmp_path / "work"
    f = forest(directory, session("S", theory("A")))
    run(f.evaluate_to(None, False))
    previous(directory)
    refusal = 'Duplicate session "S"'
    with pytest.raises(TAT_StartupError) as e:
        compiled(monkeypatch, f, refusal)
    assert str(e.value) == refusal
    assert listing(directory / "theories") == [("S", "folder"), ("S/Gone.thy", "file")]
    assert (directory / "theories.new" / "S" / "A.thy").exists()
    compiled(monkeypatch, f)
    assert listing(directory / "theories") == [("ROOT", "file"), ("S", "folder"), ("S/A.thy", "file")]
    assert not (directory / "theories.new").exists()


def test_theories_that_is_no_directory_is_refused_before_anything_is_removed(tmp_path, monkeypatch):
    """COMPILATION.md §2, §5: a symbolic link, or a file, at `theories` —
    each with §7's sentence, before anything is removed, the siblings a
    compile that did not complete left among it, and no check asked."""
    _, (a_link, not_a_directory), _ = fenced_blocks(DOCS / "COMPILATION.md", "7.")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    for case, make, sentence in (("link", lambda p: p.symlink_to(elsewhere), a_link),
                                 ("file", lambda p: p.write_text("a file"), not_a_directory)):
        directory = tmp_path / case
        f = forest(directory, session("S", theory("A")))
        run(f.evaluate_to(None, False))
        make(directory / "theories")
        for sibling in ("theories.new", "theories.old"):
            (directory / sibling).mkdir()
        before = listing(directory)
        calls = stand_ins.callbacks(monkeypatch, {"TAT.check_output": lambda new: None})
        with pytest.raises(TAT_StartupError) as e:
            run(C.compile(f))
        assert str(e.value) == sentence.replace("<working directory>", str(directory))
        assert listing(directory) == before and calls == []
    assert listing(elsewhere) == []


def test_the_leftovers_go_and_a_set_aside_output_comes_back(tmp_path, monkeypatch):
    """COMPILATION.md §5: a compile's start removes both siblings an
    earlier compile left; where `theories` is absent and
    `theories.old` is there, left between the two renames, that is put
    back first — and then replaced as any previous output is."""
    directory = tmp_path / "work"
    f = forest(directory, session("S", theory("A")))
    run(f.evaluate_to(None, False))
    previous(directory)
    (directory / "theories.new" / "Partial").mkdir(parents=True)
    (directory / "theories.old" / "Stale").mkdir(parents=True)
    seen = []
    stand_ins.callbacks(monkeypatch, {"TAT.check_output": lambda new: seen.append(
        (listing(Path(new)), listing(directory / "theories")))})
    run(C.compile(f))
    assert seen[0] == ([("ROOT", "file"), ("S", "folder"), ("S/A.thy", "file")],
                       [("S", "folder"), ("S/Gone.thy", "file")])     # no `Partial`; nothing put back, nor `Stale`
    (directory / "theories").rename(directory / "theories.old")    # stopped between the two renames
    run(C.compile(f))
    assert seen[1][1] == [("ROOT", "file"), ("S", "folder"), ("S/A.thy", "file")]     # put back
    assert not (directory / "theories.old").exists()


class Beside:
    """A per-tree object (COMPILATION.md §3): the names its tree's nodes
    gave it, written beside the tree's file — which stands there by then
    — into `<short name>.beside`."""
    def __init__(self, out):
        self.tree, self.names = out.tree, []

    async def emit_auxiliary(self, folder):
        assert (folder / f"{self.tree.name}.thy").is_file()
        C._create(folder / f"{self.tree.name}.beside", " ".join(self.names))


class Failing_Beside(Beside):
    async def emit_auxiliary(self, folder):
        raise OSError("the store could not be written")


class Lemma_Beside(Lemma):
    beside = Beside

    def emit(self, indent, out):
        out.data(self.beside).names.append(self.name)
        return super().emit(indent, out)


class Lemma_Failing_Beside(Lemma_Beside):
    beside = Failing_Beside


def test_a_per_tree_object_writes_beside_its_tree_and_its_failure_ends_the_compile(tmp_path, monkeypatch):
    """COMPILATION.md §3, §5: each written tree's per-tree objects, one per
    class, made on first use, are awaited after its file is written, on the
    tree's folder in the new output; one that raises ends the compile with
    its exception, `theories/` untouched and no check asked."""
    kinds = KINDS | {"beside": Lemma_Beside, "failing": Lemma_Failing_Beside}
    directory = tmp_path / "work"
    f = forest(directory, session("S", theory("A") | {"children": [
        {"kind": "beside", "name": "x"}, {"kind": "beside", "name": "y"}]}, theory("B")), kinds=kinds)
    run(f.evaluate_to(None, False))
    compiled(monkeypatch, f)
    assert (directory / "theories" / "S" / "A.beside").read_text() == "x y"
    assert not (directory / "theories" / "S" / "B.beside").exists()        # a tree that made none
    before = listing(directory / "theories")
    g = forest(directory, session("T", theory("C") | {"children": [{"kind": "failing", "name": "z"}]}),
               kinds=kinds)
    run(g.evaluate_to(None, False))
    calls = stand_ins.callbacks(monkeypatch, {"TAT.check_output": lambda new: None})
    with pytest.raises(OSError, match="the store could not be written"):
        run(C.compile(g))
    assert listing(directory / "theories") == before and calls == []


def test_every_file_is_created_afresh(tmp_path):
    """A compile writes through nothing: a path that still holds something
    when a file is created is a refusal."""
    target = tmp_path / "target"
    target.write_text("untouched")
    (tmp_path / "planted").symlink_to(target)
    with pytest.raises(FileExistsError):
        C._create(tmp_path / "planted", "written through")
    assert target.read_text() == "untouched"


def test_making_a_session_folder(tmp_path):
    """The function a theory's beginning calls: it makes the folder when
    absent, and answers the reason when it cannot."""
    directory = tmp_path / "work"
    directory.mkdir()
    assert M.make_session_folder(directory, Path("S")) is None and (directory / "S").is_dir()
    assert M.make_session_folder(directory, Path("S")) is None      # a directory already
    (directory / "File").write_text("")
    (directory / "Link").symlink_to(directory / "S")
    assert M.make_session_folder(directory, Path("File")) == \
        "File/ is not a directory; a session's folder must be a directory or absent"
    assert M.make_session_folder(directory, Path("Link")) == \
        "Link/ is a symbolic link; a session's folder must be a directory or absent"


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anywhere")
def test_a_session_folder_the_system_will_not_make(tmp_path):
    directory = tmp_path / "work"
    directory.mkdir(mode=0o500)
    try:
        assert M.make_session_folder(directory, Path("New")) == \
            "New/ cannot be made: Permission denied"
    finally:
        os.chmod(directory, 0o700)


def test_a_theorys_description_is_a_text_block_before_the_header(tmp_path):
    """SESSION_AND_THEORY §2: a non-empty `description` is emitted as a
    `text ‹…›` block before the `theory` line, with no period added,
    through `document_cartouche` with `lists` (COMPILATION.md §3): a
    paired cartouche mark kept, a stray one a symbol, a list kept with the
    content started on a line of its own; nothing for an empty one."""
    f = forest(tmp_path / "work", session("S", theory("A") | {
        "description": 'A ‹quoted› word \\<open>and\\<close> a second line\nhere›\n▪ one\n▪ two',
        "children": [lemma("x")]}, theory("B")))
    run(f.evaluate_to(None, False))
    files = C.render(f).files
    assert files[C.Path("S/A.thy")] == (
        'text \\<open>\nA \\<open>quoted\\<close> word \\<open>and\\<close> a second line\nhere{\\isasymclose}\n'
        '\\<^item> one\n\\<^item> two\\<close>\n'
        'theory "A"\n  imports "Main"\nbegin\n'
        'text \\<open>x\\<close>\n'
        'end\n')
    assert files[C.Path("S/B.thy")].startswith('theory "B"\n')
