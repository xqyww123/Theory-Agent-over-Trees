"""The `TAT_Error` hierarchy (EXCEPTIONS.md).

Every class carries its facts as fields; `__str__` assembles the agent-facing
sentence from them.  The approved wording lives in docs/RENDER_BASELINES.md,
and `test/test_exceptions.py` asserts it verbatim; every other test that
meets a cause sentence asserts the exception's class and fields, or reads
the line from the documents — the lines the framework writes itself, the
`Cannot` and `Done` openings and a node's line, a test may spell out with
its own ids (EXCEPTIONS.md §3).

Two fields on `TAT_Error` are written by the framework after the raise,
never by the raise site: `opr` with `target` at the tool entry
(EXCEPTIONS.md §4), and `raw_ast_path` by the per-element loops as the
exception unwinds (EXCEPTIONS.md §5).  `RawASTError` carries a third
framework-written field, `of_tool`: written where the error is known to
be of a tool call's own arguments — by `plugin.check_call` as it leaves
the check of a tool's schema (TOOL_SCHEMAS.md §4), and by
`mcp._plugin_tool` as it leaves a plugin tool's function.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import TYPE_CHECKING, Literal, get_args

if TYPE_CHECKING:
    from .mcp_server import Trailer


class TAT_Error(Exception, ABC):
    """An error the agent can act on: raised anywhere, caught only at the
    tool boundary, rendered into the tool result — but the `InvalidField`
    of a node's `check_fields`, which `Node._placed` makes the message of
    the node's first own operation (EXCEPTIONS.md §1)."""

    # The refused forest-changing operation and its target, echoed from the
    # call (EXCEPTIONS.md §4).  Written once by `_set_operation`; both stay
    # None for tools that do not change the forest.
    opr: str | None = None
    target: str | None = None

    # Which element of the submitted `constructs` list, e.g. "constructs[2].children[0]"
    # (EXCEPTIONS.md §5).  Accumulated by `_prefix_raw_ast_path`.
    raw_ast_path: str | None = None

    def __init__(self) -> None:
        # BaseException.__new__ skips ABC's instantiation check, so a group
        # base would instantiate; refuse it here.
        if type(self).__abstractmethods__:
            raise TypeError(
                f"abstract class {type(self).__name__} cannot be raised")
        super().__init__()

    _trailer: Trailer | None = None

    def _set_trailer(self, trailer: Trailer) -> None:
        """A reading tool evaluated before its body refused the call."""
        if self._trailer is not None:
            raise TAT_InternalError("two evaluation trailers")
        self._trailer = trailer

    def _set_operation(self, opr: str, target: str) -> None:
        """Framework-only, at the tool entry.  `opr` is one of the
        forest-changing operation names (TOOL_SCHEMAS.md §4); `target` is the operation's
        target echoed from the call — for `move` including the destination
        phrase, e.g. "theory_Sorting before theory_X.lemma_P"."""
        if self.opr is not None or opr not in _OPERATIONS:
            raise TAT_InternalError(f"operation {opr!r} onto {self.opr!r}")
        self.opr = opr
        self.target = target

    def _prefix_raw_ast_path(self, step: str) -> None:
        """Framework-only, on the unwind path.  `step` is the raising
        element's coordinate in the loop's own list — "constructs[2]" at the top
        level, "children[0]" nested."""
        self.raw_ast_path = (
            step if self.raw_ast_path is None
            else f"{step}.{self.raw_ast_path}")

    @abstractmethod
    def _cause(self) -> str:
        """The cause sentence(s), without opening line or path prefix."""

    def __str__(self) -> str:
        cause = self._cause()
        if self.raw_ast_path is not None:
            cause = f"At `{self.raw_ast_path}`: {cause}"
        if self.opr is None:
            return cause
        return f"Cannot {self.opr} {self.target}\n{cause}"


class TAT_InternalError(Exception):
    """A bug: an invariant TAT itself broke.  Deliberately outside
    `TAT_Error`, so the tool boundary never answers the agent with it
    (EXCEPTIONS.md §1)."""


class TAT_IsabelleError(TAT_InternalError):
    """An ML callback failed (EXCEPTIONS.md §1): it let an exception escape
    — the ML side's `Bug`, or anything it did not foresee, a callback
    answering every failure of its operation as data — or it was
    interrupted, or the wire contract broke, no callback being registered
    under the name.  Raised by
    `isabelle_driver.call`, the one door to the wire; `__cause__` is the
    RPC library's `IsabelleError`."""


class TAT_StartupError(Exception):
    """TAT cannot start in this environment -- the working directory, its
    database.  Its message is what the user is told; never rendered to the
    agent (EXCEPTIONS.md §1)."""


class TAT_DisasterError(Exception):
    """The forest in memory and the forest in the database have parted: a
    store transaction failed after the operation had been committed in
    memory.  Never answered to the agent; the conversation ends
    (EXCEPTIONS.md §1).  `__cause__` is what failed."""


class TAT_MajorError(Exception):
    """The conversation's major is lost, or could not be started
    (MODULE_STRUCTURE §4.7).  The message is the one line the user is told,
    without a traceback."""


class TAT_ClusterError(Exception):
    """The conversation's cluster can no longer run its jobs
    (MODULE_STRUCTURE §4.7).  The message is the one line the user is told,
    without a traceback."""


class TAT_Interrupt(Exception):
    """The user ended the conversation (MODULE_STRUCTURE §4.7): the
    launcher's end of file, SIGTERM or SIGHUP."""


# The forest-changing operations (TOOL_SCHEMAS.md §4).
_OPERATIONS = frozenset(
    {"append", "insert_before", "insert_after", "amend", "move", "delete"})


def series(words: list[str], last: str) -> str:
    """Words joined with commas and `last` before the last: `A`; `A and B`;
    `A, B and C`."""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + f" {last} " + words[-1]


_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")


def ordinal(n: int) -> str:
    """The ordinal of `n`, from 1: `first`, `second`, … `tenth`, then
    `11th`, `12th`, `21st`."""
    if n <= len(_ORDINALS):
        return _ORDINALS[n - 1]
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


_VOWELS = frozenset("aeiou")


def a_kind(kind: str, initial: bool = False) -> str:
    """The kind in backquotes with its indefinite article (RENDER_BASELINES
    §2): `an` before a vowel letter, `a` otherwise; capitalised when
    `initial`, at a sentence's start."""
    article = "an" if kind[:1].lower() in _VOWELS else "a"
    return f"{article.capitalize() if initial else article} `{kind}`"


def compose_refusal(kind: str, ancestor_id: str, remedy: str) -> str:
    """A refusal of a node's place (RENDER_BASELINES §2, §3): the head — the
    kind with its article, the ancestor it cannot stand under by its full
    id — then the remedy."""
    return f"{a_kind(kind, initial=True)} cannot stand under `{ancestor_id}`. {remedy}"


# ---------------------------------------------------------------------------
# ResolutionError — an id failed to designate exactly one node

class ResolutionError(TAT_Error, ABC):
    """Remediation direction: fix the id you gave (EXCEPTIONS.md §2)."""


class LocationOutsideTheory(TAT_Error):
    def _cause(self) -> str:
        return "The location must be inside a theory."


class LocationNotEvaluated(TAT_Error):
    def _cause(self) -> str:
        return "The location is not evaluated yet."


class NodeNotFound(ResolutionError):
    def __init__(self, id: str, near_matches: list[str]):
        super().__init__()
        self.id = id
        self.near_matches = near_matches

    def _cause(self) -> str:
        sentence = f"`{self.id}` is not found."
        if self.near_matches:
            sentence += f" Did you mean {series([f'`{m}`' for m in self.near_matches], 'or')}?"
        return sentence


class AmbiguousId(ResolutionError):
    def __init__(self, id: str, candidates: list[str]):
        super().__init__()
        self.id = id
        # Every node the id matches, each in its shortest unambiguous form
        # (MCP_SPECIFICATION §2.1).
        self.candidates = candidates

    def _cause(self) -> str:
        matches = ", ".join(f"`{c}`" for c in self.candidates)
        return (f"The id `{self.id}` matches more than one node: {matches}."
                " Choose the one you meant.")


# ---------------------------------------------------------------------------
# RawASTError — a submitted RawAST, or a tool call's own arguments, is
# malformed

class RawASTError(TAT_Error, ABC):
    """Remediation direction: fix the construct, or the call, you submitted
    (EXCEPTIONS.md §2)."""

    # The holder is a tool and its fields the call's arguments, not a kind
    # and a construct's (TOOL_SCHEMAS.md §4); the sentences of `MissingField`,
    # `UnexpectedField` and `InvalidField` say so.  Written by
    # `plugin.check_call` and `mcp._plugin_tool` as the exception leaves
    # them, so no raise site knows whose shape it reads.  Inert on
    # `MalformedRawAST`, `UnknownKind`, `IncompatibleFields` and a subclass
    # with a sentence of its own.
    of_tool: bool = False

    def _mark_of_tool(self) -> None:
        """Framework-only, at `plugin.check_call` and `mcp._plugin_tool`."""
        self.of_tool = True


class MalformedRawAST(RawASTError):
    def __init__(self, missing_kind: bool):
        super().__init__()
        # True: the submitted value was an object, but had no `kind`.
        # False: it was not an object at all.
        self.missing_kind = missing_kind

    def _cause(self) -> str:
        if self.missing_kind:
            return "The field `kind` is missing."
        return "Expected a construct object."


class UnknownKind(RawASTError):
    def __init__(self, kind: str, available_kinds: list[str]):
        super().__init__()
        self.kind = kind
        self.available_kinds = available_kinds

    def _cause(self) -> str:
        kinds = ", ".join(f"`{k}`" for k in self.available_kinds)
        return f"Unknown kind `{self.kind}`. Available kinds: {kinds}."


class MissingField(RawASTError):
    def __init__(self, holder: str, field: str, alternatives: Sequence[str] = ()):
        super().__init__()
        self.holder = holder             # the kind, or the tool (of_tool)
        self.field = field
        # Further fields any one of which would do as well: where several of a
        # union's arms, told apart by their fields, declare every field the
        # object carries, the first required field each of the others lacks.
        self.alternatives = list(alternatives)

    def _cause(self) -> str:
        fields = series([f"`{f}`" for f in (self.field, *self.alternatives)], "or")
        if self.of_tool:
            return f"The `{self.holder}` tool needs the argument {fields}."
        return f"{a_kind(self.holder, initial=True)} needs the field {fields}."


class InvalidField(RawASTError):
    """Schema-derived like `MissingField`; also `Session.gen`'s,
    `Theory.gen`'s and the field check's (`check_fields`, PLUGIN_SYSTEM
    §2), and a plugin tool's function's, of an argument (PLUGIN_SYSTEM
    §1).  A plugin's author derives further subclasses freely."""

    def __init__(self, field: str, reason: str):
        super().__init__()
        self.field = field
        # A predicate completing "The field `X` ..." or "The argument `X`
        # ..." — e.g. "must be a string", "is not a well-formed term".  The
        # rendering supplies the trailing period.
        self.reason = reason

    def _cause(self) -> str:
        what = "argument" if self.of_tool else "field"
        return f"The {what} `{self.field}` {self.reason.rstrip('.')}."


class UnexpectedField(RawASTError):
    """A field the class does not declare.  Schema-derived like
    `MissingField`, its dual."""

    def __init__(self, holder: str, field: str, takes: list[str],
                 holder_is_top: bool):
        super().__init__()
        # At the top: the kind, or the tool (of_tool).  Below: the path of
        # the nested object the field sits in, e.g. "facts[1]".
        self.holder = holder
        self.holder_is_top = holder_is_top
        self.field = field
        # Every field the holder declares, in declaration order.
        self.takes = takes

    def _cause(self) -> str:
        if not self.holder_is_top:
            subject = f"`{self.holder}`"
        elif self.of_tool:
            subject = f"The `{self.holder}` tool"
        else:
            subject = a_kind(self.holder, initial=True)
        what = "argument" if self.of_tool else "field"
        takes = ", ".join(f"`{t}`" for t in self.takes) or f"no {what}s"
        return f"{subject} has no {what} `{self.field}`; it takes {takes}."


class IncompatibleFields(RawASTError):
    """Fields of one object that no arm of its union declares together.
    Schema-derived like `MissingField`; never a tool call's, whose schema
    holds no union."""

    def __init__(self, holder: str, fields: Sequence[str]):
        super().__init__()
        self.holder = holder             # the path of the object, e.g. "components[0]"
        self.fields = list(fields)       # two or more, in the object's order

    def _cause(self) -> str:
        return f"`{self.holder}` cannot have fields {series([f'`{f}`' for f in self.fields], 'and')} together."


# ---------------------------------------------------------------------------
# BadEdit — the request is well formed, but the change would break a
# standing rule

class BadEdit(TAT_Error, ABC):
    """Remediation direction: rethink the change — "edit" in the broad sense
    of the glossary (ARCHITECTURE §1)."""


# A coordinate into the submitted call ("constructs[0]", "children[2]"), which no
# id can be: a name never contains a bracket (MCP_SPECIFICATION §2).  Used
# with `match`, a prefix test, so a full path ("constructs[1].children[0]")
# is recognised too.
_COORDINATE = re.compile(r"(?:constructs|children)\[\d+\]")


class DuplicateName(BadEdit):
    """Two siblings would share an id component (MCP_SPECIFICATION §2) — what must be unique, since ids are made of
    them; a name alone need not be."""

    def __init__(self, id_component: str, taken_by: str):
        super().__init__()
        self.id_component = id_component
        # An existing sibling's id, or the coordinate of the colliding
        # element of the same call: the two ask for opposite remedies.
        self.taken_by = taken_by

    def _cause(self) -> str:
        if _COORDINATE.match(self.taken_by):
            return (f"The id component `{self.id_component}` is already used by"
                    f" `{self.taken_by}` of this call.")
        return (f"The id component `{self.id_component}` is already taken by"
                f" `{self.taken_by}`. Amend that node, or give this one another name.")


# The grammars `InvalidName` renders (EXCEPTIONS.md §3), each a predicate of
# the name after its subject: the framework's three, and the id grammar
# without hyphens (node_classes/COMMON.md §5) under the noun of each class
# of `Isabelle_Std` that checks its node's name against it — one text
# (RENDER_BASELINES §2), which the plugin also renders when it refuses a
# field that is no Isabelle identifier.
Id_Name_Grammar = Literal["fact name", "type name", "constant name", "concept name", "family name"]
Grammar = Literal["name", "theory name", "session name", Id_Name_Grammar]
ID_NAME_TEXT = ("starts with a letter and continues with letters, digits, underscores and primes ('), and"
                " does not end with an underscore")
GRAMMARS: dict[Grammar, str] = {
    "name": "starts with a letter and continues with letters, digits, underscores, primes (') and interior"
            " hyphens, and does not end with a hyphen or an underscore",
    "theory name": "starts with a letter and continues with letters, digits and underscores, with no hyphen"
                   " and no dot",
    "session name": "starts with a letter and continues with letters, digits, underscores and interior"
                    " hyphens, and does not end with a hyphen or an underscore",
    **dict.fromkeys(get_args(Id_Name_Grammar), ID_NAME_TEXT),
}


class InvalidName(BadEdit):
    """Raised against one of `GRAMMARS`, which `grammar` names — by the
    framework against its name grammar (MCP_SPECIFICATION §2), by `Theory.gen`
    and `Session.gen` against the theory name's and the session name's, by
    the classes of `Isabelle_Std` against the id grammar without hyphens
    (EXCEPTIONS.md §3).  Each renders its own grammar, so the agent can
    correct the name from the message."""

    def __init__(self, name: str, grammar: Grammar = "name"):
        super().__init__()
        self.name = name
        self.grammar: Grammar = grammar

    def _cause(self) -> str:
        return f"`{self.name}` is not a valid {self.grammar}: a {self.grammar} {GRAMMARS[self.grammar]}."


class DuplicateTheoryShortName(BadEdit):
    """Raised by `Theory.gen` against the base heap, and by the framework's
    namespace check against the forest and the batch (EXCEPTIONS.md §3)."""

    def __init__(self, short_name: str, holder: str):
        super().__init__()
        self.short_name = short_name
        # The qualified name whose short name collides — a theory of the
        # base heap, or another tree's — or the colliding construct's full
        # path in this call.
        self.holder = holder

    def _cause(self) -> str:
        if _COORDINATE.match(self.holder):
            return (f"The theory name `{self.short_name}` is also used by"
                    f" `{self.holder}` of this call.")
        return (f"The theory name `{self.short_name}` conflicts with the"
                f" short name of `{self.holder}`. No two theories can share"
                " a short name.")


class ReservedTheoryName(BadEdit):
    """Raised by `Theory.gen`: no loaded theory bears the name, and either
    the Isabelle session layout declares it global — `FOL`, `ZF`, … on a
    HOL heap — so Isabelle would leave a tree so named unqualified, or
    Isabelle reserves it as a file name or a theory name — `Aux`, `ROOT`,
    `bib`, … (EXCEPTIONS.md §3)."""

    def __init__(self, name: str):
        super().__init__()
        self.name = name

    def _cause(self) -> str:
        return f"`{self.name}` is a reserved theory name; choose another name."


class ReservedSessionName(BadEdit):
    """Raised by `Session.gen`: Isabelle reserves the name as a file or
    session name, or it is `ROOT` in some spelling, where the session's
    folder would be the ROOT file's path (EXCEPTIONS.md §3)."""

    def __init__(self, name: str):
        super().__init__()
        self.name = name

    def _cause(self) -> str:
        return f"`{self.name}` is a reserved session name; choose another name."


class UnexpectedChildren(BadEdit):
    """Raised before any gen runs (EXCEPTIONS.md §3)."""

    def __init__(self, kind: str, is_leaf: bool):
        super().__init__()
        self.kind = kind
        # True: the class is a Leaf and can hold no children.  False: the
        # class could, but the construct is an amend's replacement, which
        # inherits the replaced node's children instead.
        self.is_leaf = is_leaf

    def _cause(self) -> str:
        if self.is_leaf:
            return f"`children` is not allowed: {a_kind(self.kind)} holds no children."
        return ("When amending a non-leaf node, `children` is not allowed:"
                " the amended node inherits its existing children. To change"
                " the children, use `delete` to remove them and `append` or"
                " `insert_before` to add new ones.")


class ChildrenNotInheritable(BadEdit):
    """Raised before any gen runs (EXCEPTIONS.md §3)."""

    def __init__(self, old_id: str, new_kind: str, children_count: int):
        super().__init__()
        self.old_id = old_id
        self.new_kind = new_kind
        self.children_count = children_count

    def _cause(self) -> str:
        one = self.children_count == 1
        return (f"`{self.old_id}` has"
                f" {'1 child' if one else f'{self.children_count} children'},"
                f" which {a_kind(self.new_kind)} cannot hold."
                f" Move or delete {'it' if one else 'them'} first.")


class BadNodeParent(BadEdit):
    """The forest's shape, at the edit (EXCEPTIONS.md §3): raised by the
    framework at an insert, an amend and a move for a node of any class but
    `Session` and `Theory` under the forest root or a `Session`, with the
    forest's remedy (`Forest.cannot_place`); `Session` and `Theory` raise
    the two subclasses below for their own parent, each with its fixed
    remedy.  `parent_id` is the parent's full id."""

    def __init__(self, kind: str, parent_id: str, remedy: str):
        super().__init__()
        self.kind = kind
        self.parent_id = parent_id
        self.remedy = remedy

    def _cause(self) -> str:
        return compose_refusal(self.kind, self.parent_id, self.remedy)


class BadSessionNodeParent(BadNodeParent):
    """`Session`'s parent check: raised by its gen and its `on_moving` for
    every parent but the forest root."""

    def __init__(self, kind: str, parent_id: str):
        super().__init__(kind, parent_id, "Put it under `Sessions`.")


class BadTheoryNodeParent(BadNodeParent):
    """`Theory`'s parent check: raised by its gen and its `on_moving` for
    every parent but a `Session`."""

    def __init__(self, kind: str, parent_id: str):
        super().__init__(kind, parent_id, "Put it in a session.")


class MoveIntoOwnSubtree(BadEdit):
    def __init__(self, id: str, destination: str):
        super().__init__()
        self.id = id
        self.destination = destination

    def _cause(self) -> str:
        return f"`{self.id}` cannot move into its own subtree."


class MoveBesideItself(BadEdit):
    """`move` `before` or `after` the moved node itself (TOOL_SCHEMAS.md §2)."""

    def __init__(self, id: str):
        super().__init__()
        self.id = id

    def _cause(self) -> str:
        return f"`{self.id}` is already in that position; a move must name another node."


class HoldsNoChildren(BadEdit):
    """The target of an `append` or a `move … into` is a leaf
    (TOOL_SCHEMAS.md §1, §2)."""

    def __init__(self, id: str, kind: str):
        super().__init__()
        self.id = id
        self.kind = kind

    def _cause(self) -> str:
        return f"`{self.id}` is {a_kind(self.kind)}, and it cannot hold children."


class ProtectedNode(BadEdit):
    def __init__(self, id: str):
        super().__init__()
        self.id = id

    def _cause(self) -> str:
        return f"The `{self.id}` cannot be edited."


class FieldsNotSeen(BadEdit):
    """An `amend` of a node whose current authored fields are not in the
    calling agent's context (PRINT.md §4; MCP_SPECIFICATION §3.1), checked
    before anything is built."""

    def __init__(self, id: str):
        super().__init__()
        self.id = id

    def _cause(self) -> str:
        return f"You have not read the node. Call `recall` on `{self.id}` first."


# ---------------------------------------------------------------------------
# ConstructionError — a construct tool refused (CONSTRUCT_INTERACTION §5)

class ConstructionError(TAT_Error, ABC):
    """`construct`, `cancel_construct` or `answer` refused the call
    (EXCEPTIONS.md §2, §3)."""


class ConstructNotSupported(ConstructionError):
    """`construct` or `cancel_construct` named no node with a construction
    job: the one id the call named, or None when it named several."""

    def __init__(self, id: str | None):
        super().__init__()
        self.id = id

    def _cause(self) -> str:
        if self.id is None:
            return "None of these nodes has anything to construct."
        return f"`{self.id}` has nothing to construct."


class ConstructOwnedByAnother(ConstructionError):
    """`answer` on a question of another agent's run; the sentence is the
    job class's `owned_by_another_refusal` (RENDER_BASELINES §2)."""

    def __init__(self, id: str, refusal: str):
        super().__init__()
        self.id = id
        self.refusal = refusal

    def _cause(self) -> str:
        return self.refusal


class NoQuestionPending(ConstructionError):
    """`answer` on a node where no question of the caller's waits: no
    construction job, a job not running, a run that asked nothing."""

    def __init__(self, id: str):
        super().__init__()
        self.id = id

    def _cause(self) -> str:
        return f"`{self.id}` has no question waiting for an answer."


# ---------------------------------------------------------------------------
# BadAnswer — the question refused the answer (CONSTRUCT_INTERACTION §3.4)

class BadAnswer(TAT_Error):
    """The question's `receive` refused a shape-valid answer, with its own
    sentence; the question stays pending.  Raised by a job class's
    `Interactive_Question`."""

    def __init__(self, message: str):
        super().__init__()
        self.message = message

    def _cause(self) -> str:
        return self.message
