"""Writing the forest (COMPILATION.md §2, §5): what `edit.py` is to changing
the forest, this is to writing it — one `.thy` per tree that may be
written, with what its per-tree objects write beside it, and a ROOT with
one entry per `Session`, into `theories/` under the working directory.

Two steps.  `render` is a function of the stored forest alone and touches
no disk: it decides each tree, and renders every written tree's text and
the ROOT's.  `compile` then writes them beside `theories/`, has Isabelle
check what it wrote, and puts it in the place of `theories/`.  Under no
lock of the forest's: the caller holds the working directory's lock on a
`Forest` of its own with no server, and every disk change is made while
it does.
"""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from Isabelle_RPC_Host.unicode import ascii_of_unicode

from . import isabelle_driver
from .exceptions import TAT_InternalError, TAT_StartupError
from .model import (
    INDENT, THEORIES, CannotEvaluate, EvaluationStatus, Forest, Node, NotEvaluated, Ready, Session,
    StdBlock, Theory, Tree_Output, _indented, _option_value, message_text, string_token)
from .prose import _cartouche


# ---------------------------------------------------------------------------
# The report

@dataclass(frozen=True)
class Does_Not_Emit:
    node: Node                    # chosen as COMPILATION.md §2 says


@dataclass(frozen=True)
class Import_Not_Written:
    tree: Theory                  # the first forest tree it imports, placed before it, that is not written


@dataclass(frozen=True)
class Order_Constraint:
    tree: Theory                  # the forest tree it imports that is placed after it, or itself


Reason = Does_Not_Emit | Import_Not_Written | Order_Constraint


# ---------------------------------------------------------------------------
# The first step: the stored forest alone

@dataclass(frozen=True)
class Rendering:
    """What `render` answers: each tree's decision in tree order, None for
    a written tree; every written tree's text and its output by its file
    path; and the ROOT's text — both texts in Isabelle's `\\<name>` form."""
    trees: tuple[tuple[Theory, Reason | None], ...]
    files: dict[Path, str]
    outputs: dict[Path, Tree_Output]
    root: str


def render(forest: Forest) -> Rendering:
    """Compile's first step (COMPILATION.md §5): decide each tree by §2's
    rule, render every written tree's text and the ROOT's in memory, and
    convert each once.  It reads only what is stored, so the store-mirror
    helper holds a loaded forest to the same answer."""
    trees = forest.trees()
    table = forest._name_table()
    written = _decide(forest, trees, table)
    decided = tuple((tree, None if written[tree] else _reason(forest, tree, written, table))
                    for tree in trees)
    outputs: dict[Path, Tree_Output] = {}
    for tree in trees:
        if written[tree]:
            outputs[tree.file_path()] = out = Tree_Output(tree)
            tree.emit(0, out)
    files = {path: ascii_of_unicode(out.getvalue()) for path, out in outputs.items()}
    return Rendering(decided, files, outputs, ascii_of_unicode(_root(forest, written)))


def _decide(forest: Forest, trees: list[Theory], table: dict[str, Theory]) -> dict[Theory, bool]:
    """Which trees are written: every node agrees to emit, and every forest
    tree it imports is written — a memoised recursion over the resolved
    imports, since an import may stand after its importer.  A tree reached
    again while its own decision is being made lies on an import cycle and
    is not written."""
    decided: dict[Theory, bool] = {}
    deciding: set[Theory] = set()

    def written(tree: Theory) -> bool:
        if tree in decided:
            return decided[tree]
        if tree in deciding:
            return False
        deciding.add(tree)
        answer = (all(node.can_emit() for node in tree._tree_order())
                  and all([written(i) for i in forest._resolved_imports(tree, table)]))
        deciding.discard(tree)
        decided[tree] = answer
        return answer

    return {tree: written(tree) for tree in trees}


def _reason(forest: Forest, tree: Theory, written: dict[Theory, bool],
            table: dict[str, Theory]) -> Reason:
    """Why a tree is not written: the first of COMPILATION.md §2's four
    that holds."""
    misplaced = [target for _, target in forest._misplaced_imports(tree, table)]
    for imported in forest._resolved_imports(tree, table):            # 1
        if imported not in misplaced and not written[imported]:
            return Import_Not_Written(imported)
    refusing = _refusing(tree, [])
    for node, status in refusing:                                      # 2
        if not isinstance(status, NotEvaluated):
            return Does_Not_Emit(node)
    if misplaced:                                                      # 3
        return Order_Constraint(next((t for t in misplaced if not written[t]), misplaced[0]))
    for node, status in refusing:                                      # 4
        return Does_Not_Emit(node)
    raise TAT_InternalError(f"{tree.qualified_name()} is not written, for no reason")


def _placed(node: Node) -> EvaluationStatus | None:
    """The stored status of the operation a refusing node is placed at
    (COMPILATION.md §2): its first that is not a `Ready`, or its last when
    all are; None for a node that has none."""
    stored = node.last_evaluation_statuses()
    return next((s for s in stored if not isinstance(s, Ready)), stored[-1] if stored else None)


def _refusing(node: Node, out: list[tuple[Node, EvaluationStatus | None]]
              ) -> list[tuple[Node, EvaluationStatus | None]]:
    """The nodes of a subtree whose `can_emit` is false, each with the
    stored status of the operation it is placed at, in the order the walk
    runs operations: a nesting node whose beginning did not pass is met at
    its beginning, before its children, and otherwise at its ending, after
    them."""
    stored = node.last_evaluation_statuses()
    placed = _placed(node)
    refuses = not node.can_emit()
    if not isinstance(node, StdBlock):
        if refuses:
            out.append((node, placed))
        return out
    at_its_beginning = not isinstance(stored[0], Ready)
    if refuses and at_its_beginning:
        out.append((node, placed))
    for child in node.sub_nodes:
        _refusing(child, out)
    if refuses and not at_its_beginning:
        out.append((node, placed))
    return out


def _root(forest: Forest, written: dict[Theory, bool]) -> str:
    """The ROOT's text (COMPILATION.md §2): one entry per `Session`, in the
    forest's order, the clauses in the order Isabelle's grammar fixes."""
    entries = []
    for session in forest.sub_nodes:
        if not isinstance(session, Session):
            continue
        lines = [f"session {string_token(session.name)} in {string_token(str(session.folder()))}"
                 f" = {string_token(session.parent_session)} +"]
        if session.description:
            lines.append(f"{INDENT}description {_cartouche(session.description)}")
        if session.options:
            options = ", ".join(f"{string_token(o['name'])} = {string_token(_option_value(o))}"
                                for o in session.options)
            lines.append(f"{INDENT}options [{options}]")
        theories = [t for t in session.sub_nodes if isinstance(t, Theory) and written[t]]
        # the exclusion is made here: an amend of `parent_session` invalidates no tree
        sessions = sorted({s for t in theories for s in t.import_sessions}
                          - {session.name, session.parent_session})
        for clause, names in (("sessions", sessions), ("theories", [t.name for t in theories])):
            if names:
                lines.append(INDENT + clause)
                lines.extend(INDENT * 2 + string_token(n) for n in names)
        entries.append("".join(line + "\n" for line in lines))
    return "\n".join(entries)


# ---------------------------------------------------------------------------
# The second step: the disk

def _create(path: Path, content: str | bytes, mode: int = 0o666) -> None:
    """Create a file afresh, so that nothing still at the path, a link
    included, is written through; a text in UTF-8, as it is."""
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb") as file:
        file.write(content.encode("utf-8") if isinstance(content, str) else content)


def _is_folder(path: Path) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except FileNotFoundError:
        return False


def _remove(path: Path) -> None:
    """Remove what stands at the path, a folder with what it holds."""
    if _is_folder(path):
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


ROOT = Path("ROOT")
NEW = THEORIES.with_suffix(".new")      # the new output, until Isabelle has checked it
OLD = THEORIES.with_suffix(".old")      # the previous output, set aside for the swap


async def compile(forest: Forest) -> tuple[tuple[Theory, Reason | None], ...]:
    """Write the forest into `theories/` under its working directory and
    answer each tree's decision (COMPILATION.md §5), every disk change made
    while the caller holds the working directory's lock.  Refused before
    anything is removed (`TAT_StartupError`): `theories` a link or not a
    directory.  A set-aside output is put back where `theories` is absent,
    and the leftovers of a compile that did not complete are removed; the
    output is written into `theories.new`, each tree's per-tree objects
    writing beside its `.thy`, and checked by Isabelle — a refusal is a
    `TAT_StartupError` whose whole text is Isabelle's message, with
    `theories/` untouched.  On a pass the new output takes the place of
    `theories/`, the previous one set aside and then removed: nothing after
    the rename fails the compile."""
    rendering = render(forest)
    conversation = forest.conversation
    directory = conversation.working_directory
    theories, new, old = directory / THEORIES, directory / NEW, directory / OLD
    if os.path.lexists(theories) and not _is_folder(theories):
        kind = "a symbolic link" if theories.is_symlink() else "not a directory"
        raise TAT_StartupError(
            f"TAT cannot compile into {directory}: {THEORIES}/ is {kind}; it must be a directory or absent")
    if not theories.exists() and old.exists():
        old.rename(theories)
    _remove(new)
    _remove(old)
    new.mkdir()
    _create(new / ROOT, rendering.root)
    for session in forest.sub_nodes:
        if isinstance(session, Session):
            (new / session.folder()).mkdir()
    for path, text in rendering.files.items():
        _create(new / path, text)
        await rendering.outputs[path].emit_auxiliary((new / path).parent)
    refusal = await isabelle_driver.check_output(conversation, new)
    if refusal is not None:
        raise TAT_StartupError(refusal)
    if theories.exists():
        theories.rename(old)
    new.rename(theories)
    shutil.rmtree(old, ignore_errors=True)
    return rendering.trees


def report_lines(trees: Sequence[tuple[Theory, Reason | None]]) -> list[str]:
    """The report as COMPILATION.md §2's lines, each path relative to
    `theories/`: one per tree in tree order, with the messages of the
    operation that refused; the ROOT's."""
    lines: list[str] = []
    for tree, reason in trees:
        forest = tree.forest()
        line = f"{tree.file_path()} "
        messages: tuple[str, ...] = ()
        match reason:
            case None:
                line += "written"
            case Import_Not_Written(imported):
                line += f"not written: it imports {imported.qualified_name()}, which is not written"
            case Order_Constraint(imported) if imported is tree:
                line += "not written: it imports itself"
            case Order_Constraint(imported):
                line += (f"not written: it imports {imported.qualified_name()},"
                         " which is placed after it")
            case Does_Not_Emit(node):
                placed = _placed(node)
                if isinstance(placed, CannotEvaluate):
                    what, messages = "failed", tuple(message_text(m).unicode for m in placed.messages)
                elif isinstance(placed, NotEvaluated):
                    what = "is not evaluated"
                else:
                    what = "does not emit"
                line += f"not written: {forest.id_of(node)} {what}"
        lines.append(line)
        for message in messages:
            lines.extend(_indented(1, message.rstrip("\n")))
    lines.append("ROOT written")
    return lines
