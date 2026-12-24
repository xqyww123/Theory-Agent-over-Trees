"""The forest: nodes, state slots, evaluation and invalidation, ids,
persistence, the `Conversation`, and the two node classes that carry the
forest's structure, `Session` and `Theory` (ARCHITECTURE §3,
MODULE_STRUCTURE §4.1).  Changing the forest is `edit.py`; what a node
class may declare is `plugin.py`.

Every method that touches Isabelle is async, since `Connection.callback` is.
"""

from __future__ import annotations

import asyncio
import difflib
import io
import itertools
import os
import re
import stat
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field
from enum import Enum
from functools import partial
from pathlib import Path
from typing import (TYPE_CHECKING, Annotated, Any, ClassVar, Literal, NamedTuple, NotRequired, Self,
                    TextIO, TypeAlias, TypedDict, TypeVar, final)

from Isabelle_RPC_Host import Connection
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode, is_identifier, pretty_unicode, symbol_explode

from . import isabelle_driver
from .exceptions import (
    AmbiguousId, BadEdit, BadSessionNodeParent, BadTheoryNodeParent, DuplicateName,
    DuplicateTheoryShortName, InvalidField, InvalidName, NodeNotFound, ReservedSessionName,
    ReservedTheoryName, TAT_Error, TAT_InternalError, TAT_StartupError, compose_refusal)
from .jobs import (
    NOT_STARTED, RUNNING, Cancel_Reason, Check_Outcome, Dropped_By, Evaluation_Job, Failed, Passed, Stored_Check,
    Succeeded, Unchecked, Unfinished, Unfinished_Check, Unfinished_Construction, call_seen, cancel_jobs,
    cancel_jobs_at_once, check_image, check_of_image, current_run, discard, job_image, job_of_image,
    register, with_message)
from .configuration import Configuration
from .log import Log
from .prose import _comments_translated, document_cartouche
from .store import Forest_Store, MissingRow, Node_Rows

if TYPE_CHECKING:
    from .cluster.job_driver import Job_Driver
    from .jobs import Agent, Construction_Job, Key
    from .mcp_server import Ending


# A JSON schema, as `json` reads it.  (`TypeAlias` rather than the `type`
# statement: the package supports Python 3.11.)
JSON_Schema: TypeAlias = dict[str, Any]

# What an id is made of (MCP_SPECIFICATION §2, MODULE_STRUCTURE §4.1).
Id: TypeAlias = str                      # the dotted string the agent sees
Id_Component: TypeAlias = str            # one `<kind>_<name>`, or `<id_head>_<name>`
Id_Components: TypeAlias = list[Id_Component]
Identity: TypeAlias = int                # the stored, opaque number


def id_components(id: Id) -> Id_Components:
    return id.split(".")


# ---------------------------------------------------------------------------
# State slots

class Isar_State_Slot:
    """A name in the ML side's state slot table (EVALUATOR_DESIGN §1.1).

    Python never holds the `Toplevel.state`; it holds the name.  Whether the
    table currently has a value under the name is asked of the table
    (`is_initialized`), never mirrored here.  On the wire a slot is its name.
    """

    _counter: ClassVar[int] = 0

    def __init__(self, conversation: Conversation, name: str):
        self.conversation = conversation
        self.name = name

    @classmethod
    def assign(cls, conversation: Conversation) -> Isar_State_Slot:
        cls._counter += 1
        return cls(conversation, f"${cls._counter}")

    def to_msgpack(self) -> str:
        return self.name

    @staticmethod
    def from_msgpack(conversation: Conversation, name: str) -> Isar_State_Slot:
        return Isar_State_Slot(conversation, name)

    async def is_initialized(self) -> bool:
        return await isabelle_driver.state_exists(self.conversation, self.name)

    async def delete(self) -> None:
        """Remove the value from the table.  The slot keeps its name."""
        await isabelle_driver.state_delete(self.conversation, [self.name])

    async def copy_to(self, other: Isar_State_Slot) -> None:
        await isabelle_driver.state_copy(self.conversation, [(self.name, other.name)])

    def __repr__(self) -> str:
        return f"Isar_State_Slot({self.name})"


# ---------------------------------------------------------------------------
# Evaluation status (ARCHITECTURE §3.2, §3.3)

class _Singleton:
    """One instance per class, so `is` is always right."""

    def __new__(cls) -> Self:
        inst = cls.__dict__.get("_instance")
        if inst is None:
            inst = super().__new__(cls)
            cls._instance = inst
        return inst

    def __repr__(self) -> str:
        return type(self).__name__


class NotEvaluated(_Singleton):
    """No current result; nothing in the resulting state to rely on."""

@dataclass(frozen=True)
class Status_Message:
    """A status's message with a header of its own, or none, and the key of
    the seen set it is shown once under (PRINT.md §3, §4).  A bare
    `IsaTerm` among a status's messages stands under the status's header,
    `Error:` or `Notice:`, with no key."""
    text: IsaTerm
    header: str | None         # a line ending in a colon; None, no header
    key: Key | None = None


@dataclass(frozen=True)
class Ready:
    """The operation ran and its resulting state is current.  Evaluation
    passes through.  `messages`: what the run reported — warnings, or the
    failure the class carried on past — empty for a clean run
    (ARCHITECTURE §3.2)."""
    messages: tuple[IsaTerm | Status_Message, ...] = ()

@dataclass(frozen=True)
class CannotEvaluate:
    """The operation ran and its class judged the failure fatal, or the
    placement check or the field check refused the node and the framework
    did not run it:
    the node is an obstacle (ARCHITECTURE §3.3) — while it
    stands it is not rerun unless a walk rewrote its input, and its input
    stands as its result; once invalidated (ARCHITECTURE §3.4) it is
    `NotEvaluated` and runs when a walk reaches it unblocked.  What it
    blocks is `NotEvaluated` too.
    `messages`: the reason."""
    messages: tuple[IsaTerm | Status_Message, ...] = ()

NOT_EVALUATED = NotEvaluated()
READY_CLEAN = Ready()              # the clean run's value: a `Ready`, compared with `==`

EvaluationStatus = NotEvaluated | Ready | CannotEvaluate


def _wrote(status: EvaluationStatus) -> bool:
    """Whether an operation in this status has written its resulting state:
    `ready`, or an obstacle, which copied its input through
    (ARCHITECTURE §3.1)."""
    return status is not NOT_EVALUATED


def message_text(message: IsaTerm | Status_Message) -> IsaTerm:
    """A status message's text, of either form."""
    return message.text if isinstance(message, Status_Message) else message


# The stored form of a status (COMPILATION.md §4): the kind, and the
# messages — a bare one its `unicode` spelling, a `Status_Message` a map of
# its text so spelt, its header, and its key where it has one.
_STATUS_KINDS: dict[type, str] = {NotEvaluated: "not_evaluated", Ready: "ready",
                                  CannotEvaluate: "cannot_evaluate"}
_STATUS_OF_KIND: dict[str, Callable[[tuple[IsaTerm | Status_Message, ...]], EvaluationStatus]] = {
    "not_evaluated": lambda _: NOT_EVALUATED, "ready": Ready, "cannot_evaluate": CannotEvaluate}


def _message_to_store(message: IsaTerm | Status_Message) -> Any:
    if not isinstance(message, Status_Message):
        return message.unicode
    stored: dict[str, Any] = {"text": message.text.unicode, "header": message.header}
    if message.key is not None:
        stored["key"] = list(message.key)
    return stored


def _message_from_store(value: Any) -> IsaTerm | Status_Message | None:
    if isinstance(value, str):
        return IsaTerm.from_agent(value)
    if not (isinstance(value, dict) and set(value) in ({"text", "header"}, {"text", "header", "key"})
            and isinstance(value["text"], str) and isinstance(value["header"], (str, type(None)))):
        return None
    key = value.get("key")
    if key is not None and not (isinstance(key, list) and len(key) == 2 and isinstance(key[0], int)
                                and isinstance(key[1], (str, type(None)))):
        return None
    return Status_Message(IsaTerm.from_agent(value["text"]), value["header"],
                          None if key is None else (key[0], key[1]))


def _status_to_store(status: EvaluationStatus) -> list[Any]:
    messages = () if isinstance(status, NotEvaluated) else status.messages
    return [_STATUS_KINDS[type(status)], [_message_to_store(m) for m in messages]]


def _status_from_store(value: Any) -> EvaluationStatus | None:
    """The status a stored value means, or None for a value no status
    writes."""
    if not (isinstance(value, list) and len(value) == 2 and value[0] in _STATUS_OF_KIND
            and isinstance(value[1], list)):
        return None
    messages = [_message_from_store(m) for m in value[1]]
    if any(m is None for m in messages):
        return None
    return _STATUS_OF_KIND[value[0]](tuple(m for m in messages if m is not None))


# ---------------------------------------------------------------------------
# Operations (ARCHITECTURE §3.1, §6.2)

class Operation_Name(Enum):
    """What a node calls one of its own operations; the value is LOGGING.md's
    word for it."""
    THE_OPERATION = "own"      # a `Leaf`'s one
    BEGINNING = "beginning"    # a `StdBlock`'s two
    ENDING = "ending"

Operation: TypeAlias = "tuple[Node, Operation_Name]"
Version: TypeAlias = int       # how many times an operation's status was written


@dataclass(frozen=True)
class Operation_Call:
    """The one ML call that runs an operation."""
    callback: str
    arguments: Any             # MessagePack-representable; a slot by its name


# ---------------------------------------------------------------------------
# One evaluation (ARCHITECTURE §3.5)

_N = TypeVar("_N", bound="Node")


class Evaluation:
    """One walk, or one edit's commit (MODULE_STRUCTURE §4.1): its
    constants, the nodes it passed, the nodes whose status it wrote, and
    the states it releases, deleted in one round trip at each flush — an
    evaluating walk's at each tree's end and when it ends
    (`Forest._handle_tree`, `Forest._run`), an edit's after its commit.
    `destination` is the last node to run, its beginning alone with
    `beginning_only`; given as a location, the node before the location, or
    the beginning it directly follows.  An edit's invalidation has none."""

    def __init__(self, destination: Node | Location | None, ignore_error: bool, starter: Agent | None = None,
                 checks: str = "no"):
        self.beginning_only = isinstance(destination, Location) and destination.index == 0
        if isinstance(destination, Location):
            destination = destination.parent if self.beginning_only else \
                destination.parent.sub_nodes[destination.index - 1]
        self.destination = destination
        self.ignore_error = ignore_error
        self.starter = starter               # the caller: the starter of the jobs the walk starts; None starts none
        self.checks = checks                 # "no" | "quick" | "blocking" (CONSTRUCT_INTERACTION §5)
        self.passed: list[Node] = []         # the nodes the walk passed, each at its `job_operation` (`Node._passes`)
        self.stopped_at: Node | None = None  # where the walk stopped, once it ended (`Forest._run`)
        self.started: list[Construction_Job] = []   # the constructions the walk started automatically (§3.3)
        self.was_not_ready: set[Node] = set()       # the stored status of an operation these nodes' jobs depend on
                                                    # was not `ready` before the walk wrote it
        self.stored: set[Node] = set()       # the nodes whose status the walk wrote (COMPILATION.md §4)
        self.dropped: list[int] = []         # the evaluation jobs dropped, their ids sent as cancel(ids) at flush
        self._released: set[str] = set()
        self.releases = 0                    # the slots deleted over every flush: `walk_ended`'s `slots_released`

    def ends_under(self, node: Node) -> bool:
        """Whether the walk's end lies under `node`: its destination, or the
        place after `node`'s own beginning."""
        return self.destination is not None and (
            self.destination._is_under(node) or self.beginning_only and self.destination is node)

    def release(self, slot: Isar_State_Slot) -> None:
        self._released.add(slot.name)

    async def flush(self, conversation: Conversation) -> None:
        """The round trips a stretch ends on: the released slots deleted, the
        dropped jobs' works cancelled (CONSTRUCT_INTERACTION §3.3)."""
        if self._released:
            await isabelle_driver.state_delete(conversation, sorted(self._released))
            self.releases += len(self._released)
            self._released.clear()
        if self.dropped:
            ids, self.dropped = self.dropped, []
            await cancel_jobs(conversation, ids)


@dataclass(frozen=True)
class Evaluating:
    """Where an evaluating walk is: before the destination, running what
    is `not_evaluated`.  A written operation is never rerun: whatever
    stands after one that ran is `not_evaluated` already, since every
    invalidation runs forward to the tree's end (ARCHITECTURE §3.4)."""


@dataclass(frozen=True)
class EvaluationResult:
    stopped_at: Node | None      # the node evaluation stopped at, if it stopped
    mode: Evaluating | None      # the mode the node after this one runs under; None past the
                                 # destination, past a stop when `ignore_error` is unset, or at
                                 # a failed beginning the destination lies under: nothing more runs


# ---------------------------------------------------------------------------
# Nodes

_NAME_GRAMMAR = re.compile(r"[A-Za-z][A-Za-z0-9_'-]*")


# ---------------------------------------------------------------------------
# Rendering (PRINT.md): the print modes, the indent, the error block

class Out_Focus(_Singleton):
    """Not on the path to a focus: the node itself, no children."""

class Briefing(_Singleton):
    """The outline: every node, to the bottom."""

@dataclass(frozen=True)
class Relative_Focus:
    """The quickview's mode (PRINT.md §2, §5): every node of `nodes` is a
    focus, with what lies `depth` levels under it — its whole subtree at
    -1; a node above one is on the path."""
    nodes: frozenset[Node]
    depth: int

class Recall(_Singleton):
    """The recalled node and what is under it."""

OUT_FOCUS = Out_Focus()
BRIEFING = Briefing()
RECALL = Recall()

PrintMode = Out_Focus | Briefing | Relative_Focus | Recall

INDENT = "  "                            # one level
LAST_PRINTED_DEPTH = 3                   # under `Recall`: the level below the grandchildren (PRINT.md §2)
FIELDS = "fields"                        # the seen set's key `(identity, FIELDS)`: the node's authored fields (PRINT.md §4)
QUICKVIEW = "quickview"                  # ... and `(identity, QUICKVIEW)`: a quickview's focus was written, without every one of them


def _shows_children(mode: PrintMode, depth: int) -> bool:
    """Whether a node printed in `mode` at `depth` shows its children
    (PRINT.md §2): in the briefing, in a recall above the last printed
    depth, and in the quickview, whose every node is a focus or on the
    path to one; never out of focus."""
    if isinstance(mode, Relative_Focus):
        return True
    return mode is BRIEFING or (mode is RECALL and depth < LAST_PRINTED_DEPTH)


def _indented(indent: int, text: str) -> list[str]:
    """The lines of `text`, each at `indent`."""
    return [INDENT * indent + line for line in text.split("\n")]


def emit_lines(indent: int, out: TextIO, text: str) -> None:
    """Write `text` as whole lines at `indent`, each ending in a newline
    (COMPILATION.md §3)."""
    out.write("".join(line + "\n" for line in _indented(indent, text)))


_P = TypeVar("_P")


class Tree_Output(io.StringIO):
    """A tree's `.thy` text, as `emit` writes it, and what its emission
    shares (COMPILATION.md §3): the per-tree objects `data` makes, each a
    plugin's own, of which the framework knows only that one may define
    `async def emit_auxiliary(self, folder)`."""

    def __init__(self, tree: Theory) -> None:
        super().__init__()
        self.tree = tree
        self._data: dict[Callable[[Tree_Output], Any], Any] = {}

    def data(self, cls: Callable[[Tree_Output], _P]) -> _P:
        """This tree's one instance of the class `cls`, made as `cls(self)`
        on first use."""
        if cls not in self._data:
            self._data[cls] = cls(self)
        return self._data[cls]

    async def emit_auxiliary(self, folder: Path) -> None:
        """Each per-tree object's `emit_auxiliary`, in the order they were
        made: what the compile awaits once the tree's `.thy` is written
        into `folder`."""
        for obj in list(self._data.values()):
            if (emit_auxiliary := getattr(obj, "emit_auxiliary", None)) is not None:
                await emit_auxiliary(folder)


def string_token(text: str) -> str:
    """`text` as Isabelle's outer-syntax string token, by the rule of
    `Symbol_Pos.quote_string_qq` (COMPILATION.md §3): Isabelle symbols left
    intact; a double quote and a lone backslash escaped with a backslash;
    an ASCII control character that is not a blank written as a backslash
    and its three-digit code; a carriage return read as a newline, as
    `Symbol.explode` reads it."""
    out = ['"']
    for symbol in symbol_explode(text):
        if len(symbol) == 1 and ord(symbol) < 32 and symbol not in " \t\n\v\f":
            out.append(f"\\{ord(symbol):03d}")
        elif symbol in ('"', "\\"):
            out.append("\\" + symbol)
        else:
            out.append(symbol)
    out.append('"')
    return "".join(out)


def print_name(text: str | IsaTerm) -> str:
    """A piece of Isabelle text — a name, a term, a type, a sort — as every
    message writes it, and `recall` the pieces each class's §8 names
    (SESSION_AND_THEORY §2), in the
    `unicode` spelling: bare when its `ascii` is one token `Parse.embedded`
    reads unquoted (`is_embedded_token`), Isabelle's string token
    otherwise; a `str` is the text's `ascii`.  A tree's file is written by
    its theory's `print_name`."""
    if isinstance(text, str):
        text = IsaTerm.from_isabelle(text)
    return text.unicode if is_embedded_token(text.ascii) else string_token(text.unicode)


_SYMBOLIC_CHARS = frozenset("!#$%&*+-/<=>?@^_|~")   # `Symbol.is_symbolic_char`


def is_id_nat(text: str) -> bool:
    """`Lexicon.scan_id_nat`: an identifier, optionally a dot and an index."""
    name, dot, index = text.partition(".")
    return is_identifier(name) and (not dot or index.isascii() and index.isdigit())


def is_embedded_token(ascii: str) -> bool:
    """`ascii` one token of a kind Isabelle's `Parse.embedded` reads
    unquoted, as `Token.explode` cuts it against no keyword (token.ML,
    lexicon.ML): an identifier, a long identifier (`List.list`), a symbolic
    identifier (`+`, `\\<le>`), a schematic variable (`?x`, `?x.1`), a type
    variable (`'a`, `?'a`), a natural number."""
    def symbolic(symbol: str) -> bool:  # `Symbol.is_symbolic`, less the comment symbol, a comment's start
        return (symbol.startswith("\\<") and symbol.endswith(">") and not symbol.startswith("\\<^")
                and symbol not in ("\\<open>", "\\<close>", "\\<comment>"))
    symbols = symbol_explode(ascii)
    return (all(map(is_identifier, ascii.split(".")))
            or ascii[:2] == "?'" and is_id_nat(ascii[2:])
            or ascii[:1] == "?" and is_id_nat(ascii[1:])
            or ascii[:1] == "'" and is_identifier(ascii[1:])
            or ascii.isascii() and ascii.isdigit()
            or len(symbols) == 1 and symbolic(symbols[0])
            or bool(symbols) and all(s in _SYMBOLIC_CHARS for s in symbols))


def _always_quoted(text: str | IsaTerm) -> str:
    """The theory's always-quoted writer (COMPILATION.md §3): the text's
    `\\<name>` spelling through the comment translation, written back in
    the `unicode` spelling as Isabelle's string token; a `str` in either
    spelling."""
    ascii = ascii_of_unicode(text.ascii if isinstance(text, IsaTerm) else text)
    return string_token(pretty_unicode(_comments_translated(ascii)))


def is_valid_name(name: str) -> bool:
    """The name grammar of MCP_SPECIFICATION §2: a letter followed by
    letters, digits, underscores, primes and interior hyphens — a hyphen or
    underscore may not end a name, and a hyphen cannot begin one, since a
    name starts with a letter.  Judged on both halves of an id component
    `<kind>_<name>`: the agent's name by `edit._construct_siblings`, a
    class's kinds and `id_head` by `plugin._check_class`.  The forest root's id
    `Sessions` needs no reservation: an id component always carries an
    underscore."""
    return bool(_NAME_GRAMMAR.fullmatch(name)) and not name.endswith(("-", "_"))


@dataclass(frozen=True)
class Location:
    """A resolved place in the forest (ARCHITECTURE §1): the parent and the
    index within its `sub_nodes`."""
    parent: NonLeaf_Node
    index: int


class Node(ABC):
    """The Python half of a node class (ARCHITECTURE §6).

    `state` is the state before the node.  The state after it,
    `resulting_state()`, is under a chaining parent the next sibling's
    `state` or the parent's state after all children, and under an
    `Unchained_Node` a slot the node owns (`Theory`).
    """

    parent: NonLeaf_Node | None
    state: Isar_State_Slot
    name: str            # the name as the agent supplied it, set by `gen`: the `P`
                         # of `lemma_P` (MCP_SPECIFICATION §2); `id_component` is
                         # what the id shows
    # The framework's two fields, set by it when the node enters the forest
    # (`edit._construct_element`) or is loaded (`Forest._load_subtree`); no class
    # sets or stores them.
    identity: Identity   # opaque; survives renaming, moving and restarts
    kind: str            # the construct's `kind`, under which the class was registered

    # The three id properties a node class declares (MCP_SPECIFICATION §2.1).
    # Among droppable components the lowest `drop_priority` goes first;
    # it matters only when `output_omissible`.
    output_omissible: ClassVar[bool] = False
    input_omissible: ClassVar[bool] = False
    drop_priority: ClassVar[int] = 0

    # The two schemas of a construct of this class (PLUGIN_SYSTEM §2): the
    # complete JSON schema for the agent, and a TypedDict of the same fields
    # the framework checks a submitted construct against before `gen` is
    # consulted, and which types `gen`'s `raw` for the static checker.  The
    # loader requires both and holds them to each other (PLUGIN_SYSTEM §5).
    construct_schema: ClassVar[JSON_Schema | None] = None
    argument_schema: ClassVar[Any] = None

    # The forest-wide namespace the node's `name` lives in, if any
    # (PLUGIN_SYSTEM §2): `Theory`'s short names.  The framework checks the
    # name against the forest and the call when the node is built
    # (`edit._take_name`).
    namespace: ClassVar[Namespace | None] = None

    # What heads the node's id component in place of its kind
    # (MCP_SPECIFICATION §2); None, the kind.
    id_head: ClassVar[str | None] = None

    # The class's job classes (CONSTRUCT_INTERACTION §3.1; PLUGIN_SYSTEM §2):
    # the construction job `construct` starts on the node, built with the
    # node, and the evaluation job an evaluation starts on it.
    construction_job_class: ClassVar[type[Construction_Job] | None] = None
    evaluation_job_class: ClassVar[type[Evaluation_Job] | None] = None

    # The operation that writes what the node's jobs read (CONSTRUCT_INTERACTION
    # §3.1), named as `_operation_names()` names it; the jobs depend on it and
    # on every own operation before it — the operations the node's jobs
    # depend on.  A `Leaf`'s is its one operation, a `StdBlock`'s its ending
    # unless the class names its beginning: a class that declares nothing has
    # jobs depending on every operation.
    job_operation: ClassVar[Operation_Name]

    # What joins the id and the caption on the node's line (PRINT.md §1).
    caption_joiner: ClassVar[str] = ": "
    # Whether, at a quickview's focus, the node's line and what
    # `print_fields` writes hold every authored field an amend must resend;
    # under `Recall` they always do (PRINT.md §3, §4).
    shows_every_field: ClassVar[bool] = False
    # The phrase over the children where a keyed line stands under the
    # node's line; None puts them directly under it (PRINT.md §2).
    children_header: ClassVar[str | None] = None

    @classmethod
    async def gen(cls, config: NodeConfig, raw: Any) -> Self:
        """Semantic construction from the agent's construct — `raw`, the
        RawAST, which the class annotates with its own `argument_schema`
        TypedDict (MODULE_STRUCTURE §4.1): judge the node's own name and
        the names it is computed from (`InvalidName`, or the class's own
        refusal of a field that yields no name), read the rest and
        build the node from `config` — every other judgement the class
        makes of the fields is the field check's and where it may stand
        inside its theory the placement check's, both at evaluation; the
        forest's shape is the edit's (MODULE_STRUCTURE §4.2).  May read over
        the wire through the framework's query functions (MODULE_STRUCTURE
        §4.3); must not write.  Raises
        `TAT_Error`s bare — the framework prefixes the `raw_ast_path`
        (EXCEPTIONS.md §5)."""
        raise TAT_InternalError(f"{cls.__name__} has no gen")

    # --- Persistence (ARCHITECTURE §4.1, the plan's §2): each class writes
    # and reads its own fields; the rows `kind`, `children` and the stored
    # statuses are the framework's.

    def to_store(self, rows: Node_Rows) -> None:
        """Write the authored fields, and the recorded fields the class keeps
        across a restart — not one held only for the life of the
        conversation, such as `Theory`'s error messages.  Every value must
        be MessagePack-representable, and no recorded value may mean "work
        is running": a loaded forest holds results, never work in flight."""
        raise TAT_InternalError(f"{type(self).__name__} has no to_store")

    @classmethod
    def from_store(cls, config: NodeConfig, rows: Node_Rows) -> Self:
        """Rebuild the node from what `to_store` wrote: `gen` with `rows` in
        place of `raw` — `config.parent` the rebuilt parent, `config.state` a
        fresh slot, no batch and nothing leaving, so a node the field check
        refuses loads as it was stored.  Synchronous: nothing over the wire.
        Returns the node without children; the framework loads them."""
        raise TAT_InternalError(f"{cls.__name__} has no from_store")

    # The stored statuses (COMPILATION.md §4): one entry per own operation
    # in `_own_statuses()`'s order, the value each `evaluation_status` was
    # last given; one framework row, restored at load (`Forest._load_subtree`).
    _last_evaluation_statuses: list[EvaluationStatus]

    # What each own operation's last run, or its refusal, left, in the same
    # order, which no other write changes (PRINT.md §4);
    # `not_evaluated` before the first.  Never stored: the seen sets a
    # restart empties are all it serves.
    _last_run_statuses: list[EvaluationStatus]

    # Of each own operation, never stored: its version, and the longest run
    # time `_written` received for it, in seconds, 0 before the first run —
    # the longest, since a `Theory`'s beginning may load its imports the
    # first time and find them loaded afterwards.
    versions: dict[Operation_Name, Version]
    longest_run_times: dict[Operation_Name, float]

    def __init__(self, parent: NonLeaf_Node | None, state: Isar_State_Slot):
        self.parent = parent
        self.state = state
        self._last_evaluation_statuses = [NOT_EVALUATED for _ in self._operation_names()]
        self._last_run_statuses = list(self._last_evaluation_statuses)
        self.versions = dict.fromkeys(self._operation_names(), 0)
        self.longest_run_times = dict.fromkeys(self._operation_names(), 0.0)
        job_class = type(self).construction_job_class
        self._construction_job = job_class(self) if job_class is not None else None
        self._evaluation_job: Evaluation_Job | None = None
        self._check_outcome: Stored_Check | None = None # the stored check (CONSTRUCT_INTERACTION §3.3)

    @final
    def last_evaluation_statuses(self) -> tuple[EvaluationStatus, ...]:
        """The stored statuses, what `can_emit` and a compile read."""
        return tuple(self._last_evaluation_statuses)

    @final
    def evaluation_statuses(self) -> tuple[EvaluationStatus, ...]:
        """The instant statuses, in `last_evaluation_statuses()`'s order: what
        the walk and `mark` read, never `can_emit` or `emit` (ARCHITECTURE
        §3.2; COMPILATION.md §3)."""
        return tuple(self._own_statuses())

    # --- What the three setters share (MODULE_STRUCTURE §4.1, "Status").
    # A setter: the guard; the release when its operation goes from written
    # to unwritten; the instant status; `_written`.

    def _unchanged(self, index: int, new: EvaluationStatus) -> bool:
        """The setter's guard: `not_evaluated` for an operation whose stored
        status is already `not_evaluated` writes nothing, so a repeated
        marking stores and logs nothing again."""
        return new is NOT_EVALUATED and self._last_evaluation_statuses[index] is NOT_EVALUATED

    def _slots_written_by(self, operation: Operation_Name) -> Sequence[Isar_State_Slot]:
        """The further slots the operation writes besides its resulting
        state (MODULE_STRUCTURE §4.1, "States"): slots of the class's own,
        which it mints in its constructor and appends in `_states_inside`.
        The framework releases them with the operation's result.  None by
        default."""
        return ()

    def _release(self, ev: Evaluation, index: int) -> None:
        """Operation `index` went from written to unwritten: its resulting
        slot is released, and with it the further slots the class says the
        operation wrote."""
        operation = self._operation_names()[index]
        ev.release(self.operation_slots(operation)[1])
        for further in self._slots_written_by(operation):
            ev.release(further)

    def _written(self, ev: Evaluation, index: int, old: EvaluationStatus,
                 duration: float | None) -> None:
        """What every setter ends on, the instant status of operation `index`
        assigned (COMPILATION.md §4): the stored entry, the operation's
        version and longest run time, the seen set's key of its messages
        (`_forget_messages`), the walk's store, and the `operation` record
        (LOGGING.md §4) — `duration` is how long the run took, None when no
        run produced the write; when the node's jobs depend on the
        operation, the node's evaluation job dropped, the stored check
        cleared when the stored status leaves `Ready` (CONSTRUCT_INTERACTION
        §3.3), and the running construction job told (§3.2); and, both
        fields written, `on_invalidated` when the instant status, `old`
        before the write, left `Ready`."""
        new = self.evaluation_statuses()[index]
        reported = duration is not None or isinstance(new, CannotEvaluate)   # a run, or a refusal, left `new`
        stored_before = self._last_evaluation_statuses[index]
        self._last_evaluation_statuses[index] = new
        operation = self._operation_names()[index]
        self.versions[operation] += 1
        if duration is not None:
            self.longest_run_times[operation] = max(self.longest_run_times[operation], duration)
        forest = self.forest()
        if reported:
            self._forget_messages(index, new)
        ev.stored.add(self)
        jobs_depend = self._jobs_depend_on(index)     # another operation's write leaves the jobs alone
        if jobs_depend:
            self.drop_evaluation_job("status_write", ev)
            if isinstance(stored_before, Ready) and not isinstance(new, Ready):
                self._clear_check()
            if not isinstance(stored_before, Ready) and isinstance(new, Ready):
                ev.was_not_ready.add(self)
        kind, messages = _status_to_store(new)
        forest.conversation.log.evaluation.operation(
            node=forest.full_id(self), operation=operation.value, ran=duration is not None,
            status=kind, messages=messages if reported else None,
            duration=duration)
        if isinstance(old, Ready) and not isinstance(new, Ready):
            _completed(self.on_invalidated, operation)
        # a running construction job is told of every write of an operation
        # its node's jobs depend on, a rerun's rewrite of `ready` included
        # (CONSTRUCT_INTERACTION §3.2)
        job = self.job()
        if jobs_depend and job is not None and job.outcome is RUNNING:
            _completed(job._on_context_change)

    def _forget_messages(self, index: int, new: EvaluationStatus) -> None:
        """A run of operation `index`, or its refusal, left `new`: its
        messages are shown again to every agent, but for the notice its
        last run left already and a keyed message whose key is seen
        (PRINT.md §4)."""
        if isinstance(new, CannotEvaluate) or new != self._last_run_statuses[index]:
            self.forest().conversation.forget(self._messages_key(self._operation_names()[index]))
        self._last_run_statuses[index] = new

    def _messages_key(self, operation: Operation_Name) -> Key:
        """The seen sets' key of the operation's messages (PRINT.md §4): a
        leaf's one operation has no word in it."""
        return self.identity, None if operation is Operation_Name.THE_OPERATION else operation.value

    def id_component(self) -> Id_Component:
        """The node's one component of an id, `<kind>_<name>`, the class's
        `id_head` in place of the kind where it sets one
        (MCP_SPECIFICATION §2): `lemma_P`, `theory_X`, `session_Arith`."""
        return f"{type(self).id_head or self.kind}_{self.name}"

    def index_of(self) -> int:
        """The node's position in its parent's `sub_nodes` — computed, never
        stored (MODULE_STRUCTURE §4.1)."""
        if self.parent is None:
            raise TAT_InternalError("a node without a parent has no position")
        for i, c in enumerate(self.parent.sub_nodes):
            if c is self:
                return i
        raise TAT_InternalError("not my child")

    def resulting_state(self) -> Isar_State_Slot:
        if self.parent is None:
            raise TAT_InternalError(
                "a node without a parent has no resulting state")
        return self.parent._resulting_state_of_child(self)

    def forest(self) -> Forest:
        n = self
        while n.parent is not None:
            n = n.parent
        assert isinstance(n, Forest)
        return n

    def ancestors(self) -> Iterator[NonLeaf_Node]:
        """The node's ancestors, nearest first, the forest root last."""
        n = self.parent
        while n is not None:
            yield n
            n = n.parent

    def nearest(self, cls: type[_N]) -> _N | None:
        """The nearest ancestor that is an instance of `cls`, or None
        (PLUGIN_SYSTEM §2)."""
        return next((n for n in self.ancestors() if isinstance(n, cls)), None)

    def enclosing(self, cls: type[_N]) -> _N:
        """`nearest`, where an ancestor of class `cls` must exist:
        `TAT_InternalError` when none (PLUGIN_SYSTEM §2)."""
        n = self.nearest(cls)
        if n is None:
            raise TAT_InternalError(f"no {cls.__name__} above a {type(self).__name__}")
        return n

    def _is_under(self, ancestor: Node) -> bool:
        """Whether `ancestor` is one of this node's ancestors — strictly:
        no node is under itself."""
        return any(n is ancestor for n in self.ancestors())

    def cannot_stand_under(self, ancestor: NonLeaf_Node, depth: int) -> str | None:
        """The remedy when this node does not stand under `ancestor`,
        `depth` steps above it (1: its parent); None, the default, admits
        the place (PLUGIN_SYSTEM §2).  Synchronous; reads the classes, the
        kinds, the authored fields, the ancestor's full id and what its
        beginning recorded — nothing that changes without an invalidation."""
        return None

    def check_fields(self) -> None:
        """The field check (PLUGIN_SYSTEM §2): raise `InvalidField` for the
        first thing wrong with the node's authored fields, in the class's
        order, with the class's sentence under the field's path; nothing by
        default.  Synchronous; reads the node's class, kind and authored
        fields alone (ARCHITECTURE §6.1) — never its recorded fields, its
        ancestors, its children or the wire."""

    def _ancestors_in_tree(self) -> Iterator[NonLeaf_Node]:
        """The node's ancestors in its tree, nearest first: every ancestor
        below the first `Unchained_Node` (MODULE_STRUCTURE §4.1) — for a
        node inside a theory, the parent up to the theory; none for a tree."""
        return itertools.takewhile(lambda n: not isinstance(n, Unchained_Node), self.ancestors())

    def _refusal(self) -> str | None:
        """The placement check (MODULE_STRUCTURE §4.1): for each ancestor in
        the node's tree, outermost first, the ancestor's `cannot_hold` and
        then this node's `cannot_stand_under`, with the distance between
        the two; the first remedy composed with the head (RENDER_BASELINES
        §3), or None where no answer refuses."""
        for depth, ancestor in reversed(list(enumerate(self._ancestors_in_tree(), 1))):
            remedy = ancestor.cannot_hold(self, depth)
            if remedy is None:
                remedy = self.cannot_stand_under(ancestor, depth)
            if remedy is not None:
                return compose_refusal(self.kind, self.forest().full_id(ancestor), remedy)
        return None

    @final
    def operation_call(self, name: Operation_Name) -> Operation_Call | None:
        """The one ML call that runs the operation on the forest as it stands
        (ARCHITECTURE §6.2); None when the operation is only the copy of its
        input slot into its resulting slot.  The class's call hook answers."""
        call, _ = self._operation_hooks(name)
        return call()

    @final
    def operation_answer(self, name: Operation_Name, answer: Any) -> Ready | CannotEvaluate:
        """The status the call's answer leaves; the class's answer hook, which
        also records on the node what the class keeps of the answer."""
        _, read = self._operation_hooks(name)
        return read(answer)

    async def _run_operation(self, operation: Operation_Name) -> tuple[Ready | CannotEvaluate, float]:
        """The operation run, its call or its copy: the status the run leaves
        and how long it took."""
        started = time.monotonic()
        call = self.operation_call(operation)
        if call is None:
            await self._copy_through(operation)
            status = READY_CLEAN
        else:
            answer = await isabelle_driver.call(self.forest().conversation, call.callback, call.arguments)
            status = self.operation_answer(operation, answer)
        return status, time.monotonic() - started

    async def _copy_through(self, operation: Operation_Name) -> None:
        """The operation's input slot copied into its resulting slot."""
        input_slot, resulting_slot = self.operation_slots(operation)
        await input_slot.copy_to(resulting_slot)

    async def _placed(self, operation: Operation_Name) -> tuple[Ready | CannotEvaluate, float | None]:
        """The node's first own operation, run where the node may stand and
        its fields hold (PLUGIN_SYSTEM §2): what `_run_operation` answers;
        where the placement check refuses the node, or else the field check,
        a `CannotEvaluate` carrying the refusal or the `InvalidField`'s
        sentence, the operation never run.  That `InvalidField` is the one
        `TAT_Error` handled outside the tool boundary (EXCEPTIONS.md §1)."""
        refusal = self._refusal()
        if refusal is None:
            try:
                self.check_fields()
            except InvalidField as e:
                refusal = str(e)
        if refusal is not None:
            return CannotEvaluate((IsaTerm.from_agent(refusal),)), None
        return await self._run_operation(operation)

    # --- Subtree traversals.  Each appends to `out` and returns it, so a
    # walk over many nodes fills one list instead of concatenating one per
    # node; a nesting class extends them over its children.

    def _tree_order(self, out: list[Node] | None = None) -> list[Node]:
        """The node and its subtree: parents before children, siblings in
        order (ARCHITECTURE §1)."""
        if out is None:
            out = []
        out.append(self)
        return out

    def _children_first(self, out: list[Node] | None = None) -> list[Node]:
        """The subtree with children before parents: the order of
        `on_deleting` and `on_deleted` (MODULE_STRUCTURE §4.1)."""
        if out is None:
            out = []
        out.append(self)
        return out

    @final
    def is_finished(self) -> bool:
        """Whether the node still owes anything (ARCHITECTURE §3.2): every
        operation of the node and of its subtree `Ready`, and `_unfinished`
        None on it and on every node below.  The one question asked of a
        node from outside, and the framework's derivation: a class
        overrides `_unfinished`, never this (PLUGIN_SYSTEM §5)."""
        return all(n._operations_ready() and n._unfinished() is None for n in self._tree_order())

    def _unfinished(self) -> Unfinished | None:
        """What the node itself still owes (CONSTRUCT_INTERACTION §3.1's
        table): None when it has no compulsory construction job, or that
        job `SUCCEEDED` and the check, if its class names an evaluation
        job, `PASSED`; else the `Unfinished` saying what — the construction,
        the check, or a check not yet run.  A class may override it;
        `Theorem` does not."""
        job = self.job()
        if job is None or not job.compulsory:
            return None
        if not isinstance(job.outcome, Succeeded):
            return Unfinished_Construction(job)
        job_class = type(self).evaluation_job_class
        if job_class is None:
            return None
        check = self.check_outcome()
        if isinstance(check, Passed):
            return None
        if check is None:
            return Unchecked(job_class)
        return Unfinished_Check(check, job_class)

    # --- The construction job (CONSTRUCT_INTERACTION §3.1): built with the
    # node when its class names a job class.

    @final
    def job(self) -> Construction_Job | None:
        return self._construction_job

    def _carries_job_from(self, old: Self) -> bool:
        """Whether `old`'s job outcome still holds for this node, its
        replacement (CONSTRUCT_INTERACTION §3.1): asked by an amend's commit
        first, with the forest untouched, only of a replacement of `old`'s
        own class when the class names a construction job class.
        Synchronous and free of side effects; false by default.  What it
        raises is the class's bug (EXCEPTIONS.md §1)."""
        return False

    def _copy_carried_job(self, old: Node) -> None:
        """The commit's half of `_carries_job_from`: the question asked
        through `_completed`, the old job's image copied on true."""
        job, old_job = self.job(), old.job()
        if (type(self) is type(old) and job is not None and old_job is not None
                and _completed(self._carries_job_from, old)):
            job._carry_from(old_job)

    def _store_alone(self) -> None:
        """The node stored in a transaction of its own: a job's synchronous
        step that changes the job or the check on it (ARCHITECTURE §4.1)."""
        forest = self.forest()
        with forest.store.transaction():
            forest._store_node(self)

    # --- The evaluation job (CONSTRUCT_INTERACTION §3.3): the class builds
    # it; the framework attaches, starts, reads and drops it.

    @final
    def evaluation_job(self) -> Evaluation_Job | None:
        return self._evaluation_job

    @final
    def check_outcome(self) -> Check_Outcome | None:
        """The check's one accessor (§3.3): `RUNNING` while a running
        evaluation job is on the node, else the stored check — None when
        there is none."""
        job = self._evaluation_job
        return RUNNING if job is not None and job.outcome is RUNNING else self._check_outcome

    @final
    def attach_evaluation_job(self, job: Evaluation_Job) -> None:
        """Put a job on the node, dropping the one there; a settled job's
        outcome becomes the stored check, a running one clears it; the node
        is stored.  From inside a construction run — the run's own code or
        a task it spawned — a settled job alone, and the attach takes
        effect at the run's settlement; an attach from a run that is no
        longer the job's is discarded with it (§3.3)."""
        run = current_run()
        if run is not None and run.job is self.job():
            if job.outcome is RUNNING:
                raise TAT_InternalError("from inside a run, a settled evaluation job alone is attached")
            if run is run.job._current:
                run.attach = job
            return
        self._attach_now(job)
        self._store_alone()

    def _attach_now(self, job: Evaluation_Job) -> None:
        """The attach's step: the job on the node, the one there dropped, a
        settled job's outcome the stored check, a running one clearing it."""
        self.drop_evaluation_job("attached")
        self._evaluation_job = job
        if isinstance(job.outcome, (Passed, Failed)):
            self._check_outcome = job.outcome
        else:
            self._clear_check()

    def _clear_check(self) -> None:
        """The stored check cleared (§3.3): when the stored status of an
        operation the node's jobs depend on leaves `Ready`, when a
        construction starts, when a running job is attached in its place,
        and when the class's answer hook has recorded obligations other
        than the stored ones (node_classes/COMMON.md §3)."""
        self._check_outcome = None

    @final
    def drop_evaluation_job(self, dropped_by: Dropped_By, ev: Evaluation | None = None) -> None:
        """One synchronous step (§3.3): the job taken off the node, marked
        ended, its starter woken, `evaluation_dropped`; for a job whose work
        is running, the cancel — the id onto `ev.dropped` for a walk's or an
        edit's one `cancel(ids)`, else sent at once through a task of the
        ending's; the ending itself sends none.  Nothing when no job is on
        the node."""
        job = self._evaluation_job
        if job is None:
            return
        self._evaluation_job = None
        discard(job.id)                                  # out of the process table at every drop (§3.3)
        running = job.outcome is RUNNING
        job.mark_ended()
        conversation = job.conversation
        conversation.log.job.evaluation_dropped(id=job.id, dropped_by=dropped_by)
        if job.starter is not None:
            job.starter.wake()
        if not running:
            return
        if ev is not None:
            ev.dropped.append(job.id)
        elif dropped_by != "ending":
            conversation.ending.spawn(cancel_jobs_at_once(conversation, [job.id]))

    @final
    def jobs_leave(self, reason: Cancel_Reason | None, dropped_by: Dropped_By,
                   ev: Evaluation | None = None) -> None:
        """The node's jobs at its leaving, or at the ending (CONSTRUCT_INTERACTION
        §9): a running construction job cancelled with `reason` — None
        tells the owner nothing — and the evaluation job dropped."""
        job = self.job()
        if job is not None:
            job.cancel(reason)
        self.drop_evaluation_job(dropped_by, ev)

    @final
    async def start_evaluation_job(self, starter: Agent) -> None:
        """§3.3, in this order: `make`, the attach — the job on its node with
        its id before any work begins — `evaluation_started`, `_start`.  A
        `TAT_Error` from `make` or `_start` is the class's bug."""
        job_class = type(self).evaluation_job_class
        if job_class is None:
            raise TAT_InternalError(f"{type(self).__name__} names no evaluation job class")
        try:
            job = job_class.make(self, starter)
        except TAT_Error as e:
            raise TAT_InternalError(f"{job_class.__name__}.make raised a TAT_Error") from e
        self.attach_evaluation_job(job)
        starter.wake()                                   # its jobs changed (CONSTRUCT_INTERACTION §4)
        job.conversation.log.job.evaluation_started(node=job.node_id, id=job.id, starter=starter.identity)
        register(job)                                    # in the table only now, just before the work (§3.3)
        try:
            await job._start()
        except TAT_Error as e:
            raise TAT_InternalError(f"{job_class.__name__}._start raised a TAT_Error") from e

    def _store_check(self, outcome: Stored_Check) -> None:
        """The report's write (§3.3): the settled outcome kept as the stored
        check, the node stored in a transaction of its own."""
        self._check_outcome = outcome
        self._store_alone()

    def current_id(self) -> str | None:
        """The node's full id while it is in a forest; None once it has left."""
        top = self
        while top.parent is not None:
            top = top.parent
        return top.full_id(self) if isinstance(top, Forest) else None

    @abstractmethod
    def _own_statuses(self) -> list[EvaluationStatus]:
        """The statuses of the node's own operations, in the order it runs
        them: a leaf's one, a nesting node's beginning and ending, none for
        a container that runs nothing.  What `evaluation_statuses()`
        returns; the three base classes answer, no class of its own
        (PLUGIN_SYSTEM §5)."""

    @classmethod
    @abstractmethod
    def _operation_names(cls) -> list[Operation_Name]:
        """The name of each own operation, in `_own_statuses()`'s order;
        `job_operation` is one of them."""

    @abstractmethod
    def operation_slots(self, operation: Operation_Name) -> tuple[Isar_State_Slot, Isar_State_Slot]:
        """An operation's input slot and resulting slot (MODULE_STRUCTURE
        §4.1, "States"): what it runs from and into; the framework releases
        the resulting slot with the operation.  The three base classes
        answer; a class's call hook reads its own operation's."""

    @abstractmethod
    def _operation_hooks(self, operation: Operation_Name
                         ) -> tuple[Callable[[], Operation_Call | None], Callable[[Any], Ready | CannotEvaluate]]:
        """The operation's call hook and its answer hook.  The three base
        classes answer."""

    def _runs_no(self, operation: Operation_Name) -> TAT_InternalError:
        return TAT_InternalError(f"{type(self).__name__} runs no operation {operation}")

    @final
    def _operations_ready(self) -> bool:
        """Whether every operation of this node — not its subtree — is
        `Ready`."""
        return all(isinstance(s, Ready) for s in self.evaluation_statuses())

    @final
    def _jobs_depend_on(self, index: int) -> bool:
        """Whether the node's jobs depend on own operation `index`: it is
        `job_operation` or comes before it."""
        return index <= self._operation_names().index(type(self).job_operation)

    @final
    def job_operation_status(self) -> EvaluationStatus:
        """The one status the node's jobs see, of the operations they depend
        on, in PRINT.md §1's order of rows: an obstacle among them, else one
        not evaluated, else `job_operation`'s `Ready` — `Ready` exactly when
        every slot the jobs read is filled.  What `can_start`,
        `_jobs_of_passing`, the failure blocks and the summary read; a
        class's mark may read it too."""
        statuses = [s for i, s in enumerate(self.evaluation_statuses()) if self._jobs_depend_on(i)]
        for kind in (CannotEvaluate, NotEvaluated):
            found = next((s for s in statuses if isinstance(s, kind)), None)
            if found is not None:
                return found
        return statuses[-1]

    @final
    def _job_operation_ready(self) -> bool:
        """Whether the node's jobs can run as far as its operations go:
        `job_operation_status()` is `Ready`."""
        return isinstance(self.job_operation_status(), Ready)

    # --- Rendering (PRINT.md).  The framework writes the line, the
    # operations' messages and descends; a class writes its fields, and
    # may say more in `mark`.

    def print(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> None:
        """The line at `indent` — the id, the caption after the class's
        `caption_joiner`, the mark and the framework's tags inside the
        parentheses — then
        `print_fields` where `_shows_fields` holds, the
        messages, the owing line, the line telling the agent to call
        `construct`, the failure blocks, the children — one
        level deeper, or two under the children header when a keyed line
        was written and the class has one; for a nesting node with no
        children, where they would be shown, the empty node's line, unless
        the node refuses children — and under `Recall` the summary below
        an `incomplete` nesting node at the last printed depth (PRINT.md
        §1, §2).  The root's only child, reached from the root, writes its
        line without the dash and its body at the same indent (§6)."""
        forest = self.forest()
        mark = self.mark(mode, depth)
        caption = self.caption(mode, depth)
        inside = [part for part in (mark, *self._tags(forest.agent)) if part]
        line = (forest.id_of(self) + (self.caption_joiner + caption if caption else "")
                + (f" ({', '.join(inside)})" if inside else ""))
        alone = self.parent is forest and len(forest.sub_nodes) == 1 and depth >= 1
        out.write(INDENT * indent + ("" if alone else "- ") + line + "\n")
        below = indent if alone else indent + 1
        keyed = False
        if self._shows_fields(mode, depth):
            keyed = self.print_fields(below, out, mode, depth)
            forest.agent.seen.add((self.identity, FIELDS if mode is RECALL or self.shows_every_field else QUICKVIEW))
        keyed |= self._print_messages(below, out, mode, depth)
        self._print_owing_line(below, out, mode, depth)
        self._print_construct_line(below, out, mode, depth)
        keyed |= self._print_failures(below, out, mode, depth)
        children = self._children_to_print(mode, depth)
        empty = (isinstance(self, NonLeaf_Node) and not self.sub_nodes and _shows_children(mode, depth)
                 and not self.refuses_children())
        header = self.children_header if keyed and (children or empty) else None
        children_indent = below
        if header is not None:
            out.write(INDENT * below + header + ":\n")
            children_indent += 1
        for child, child_mode in children:
            child.print(children_indent, out, child_mode, depth + 1)
        if empty:
            out.write(INDENT * children_indent + EMPTY_NODE.format(id=forest.id_of(self)) + "\n")
        if (mode is RECALL and depth == LAST_PRINTED_DEPTH and isinstance(self, NonLeaf_Node)
                and self._default_mark() == "incomplete"):
            self._print_summary(below, out)

    @final
    def _shows_fields(self, mode: PrintMode, depth: int) -> bool:
        """Whether `print_fields` is called (PRINT.md §2): where the node is
        detailed — under `Recall` at depths 0 and 1, and at a quickview's
        focus of which the agent has seen neither the authored fields nor
        an earlier quickview's print (§4)."""
        return self.detailed(mode, depth) and (
            mode is RECALL
            or self.forest().agent.seen.isdisjoint({(self.identity, FIELDS), (self.identity, QUICKVIEW)}))

    @final
    def _tags(self, agent: Agent) -> list[str]:
        """The framework's tags after the mark (CONSTRUCT_INTERACTION §6):
        `automatic construction` for every agent; after it, for the owner
        of a construction job waiting for an answer, `needs your answer`."""
        job = self.job()
        if job is None:
            return []
        tags = ["automatic construction"] if job.auto_construct else []
        if job.pending_question is not None and job.owner is agent:
            tags.append("needs your answer, call `check_construct` to see it")
        return tags

    def owing_line(self) -> str | None:
        """The class's: one sentence on what the node still owes, written
        under the line wherever the node is detailed, after the messages
        and before the failure blocks (PRINT.md §2); None, the default,
        writes nothing.  A class that defines answers one while its
        definition is unverified (node_classes/COMMON.md §3)."""
        return None

    @final
    def _print_owing_line(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> None:
        if not self.detailed(mode, depth):
            return
        line = self.owing_line()
        if line is not None:
            out.write(INDENT * indent + line + "\n")

    @final
    def _print_construct_line(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> None:
        """The line telling the agent to call `construct` (PRINT.md §2), under
        a detailed node that owes its construction, the job `NOT_STARTED`,
        automatic construction off, `can_start()`: the framework's sentence
        the first time the agent sees it for the node class, the job class's
        shorter form after, `recall` alike (§4)."""
        owed = self._unfinished() if self.detailed(mode, depth) else None
        if not isinstance(owed, Unfinished_Construction):
            return
        job = owed.job
        if job.outcome is not NOT_STARTED or job.auto_construct or not job.can_start():
            return
        seen = self.forest().agent.seen
        key = (Forest.ROOT_IDENTITY, f"construct {type(self).__name__}")
        line = job.short_construct_line() if key in seen else job.construct_line()
        seen.add(key)
        out.write(INDENT * indent + line + "\n")

    @final
    def _print_failures(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> bool:
        """The failure blocks (PRINT.md §2; CONSTRUCT_INTERACTION §6): where
        the node is detailed, the construction job's `failure_header` over
        its message while its outcome is `FAILED`, and the check's class's
        over the check's while `check_outcome()` is `FAILED` — unless an
        operation the node's jobs depend on is an obstacle, which makes the
        failure stale; a None header prints nothing; the seen set does not
        apply.  Answers whether it wrote a keyed line: a header with its
        colon, over a message (PRINT.md §2)."""
        if not self.detailed(mode, depth):
            return False
        failures: list[tuple[Any, Failed]] = []        # the header's bearer: the job, or the check's class
        job = self.job()
        if job is not None and isinstance(job.outcome, Failed):
            failures.append((job, job.outcome))
        check, job_class = self.check_outcome(), type(self).evaluation_job_class
        if isinstance(check, Failed) and job_class is not None:
            failures.append((job_class, check))
        # an Unchained_Node has no failure (its class names no job class) and no job_operation_status()
        if not failures or isinstance(self.job_operation_status(), CannotEvaluate):
            return False
        keyed = False
        for bearer, failure in failures:
            header = bearer.failure_header(failure)
            if header is not None:
                emit_lines(indent, out, with_message(header, failure.message))
                keyed = keyed or bool(failure.message)
        return keyed

    @final
    def _print_summary(self, indent: int, out: TextIO) -> None:
        """The summary under a cut-off `incomplete` nesting node (PRINT.md
        §2): one line per group with members — the nodes below that are not
        `failed` and whose `job_operation_status()` is `ready`, by the
        title their `Unfinished` carries, construction titles first, then
        evaluation titles, alphabetical within; then the nodes `failed`,
        then the nodes `not evaluated` — ids in tree order, relative to
        this node, up to five, the count alone past five."""
        owed: dict[str, tuple[Unfinished, list[Node]]] = {}
        failed: list[Node] = []
        not_evaluated: list[Node] = []
        for node in self._tree_order()[1:]:
            row = node._own_row()
            if row == "failed":
                failed.append(node)
            elif row == "not evaluated":
                not_evaluated.append(node)
            elif (unfinished := node._unfinished()) is not None and node._job_operation_ready():
                owed.setdefault(unfinished.title(plural=True), (unfinished, []))[1].append(node)
        groups = [(f"{unfinished.title()} incomplete", f"{unfinished.title(plural=True)} incomplete", nodes)
                  for unfinished, nodes in sorted(owed.values(), key=lambda owing: (
                      not isinstance(owing[0], Unfinished_Construction), owing[0].title()))]
        groups += [("node failed", "nodes failed", failed), ("node not evaluated", "nodes not evaluated", not_evaluated)]
        for singular, plural, nodes in groups:
            if nodes:
                ids = ": " + ", ".join(self._id_below(n) for n in nodes) if len(nodes) <= 5 else ""
                out.write(INDENT * indent + f"{len(nodes)} {singular if len(nodes) == 1 else plural}{ids}\n")

    @final
    def _id_below(self, node: Node) -> str:
        """`node`'s id relative to this node, an ancestor: the components
        below this one, dotted."""
        return ".".join(n.id_component() for n in node._chain_below(self))

    @final
    def _chain_below(self, ancestor: Node) -> list[Node]:
        """This node and its ancestors below `ancestor`, outermost first."""
        chain: list[Node] = []
        n: Node | None = self
        while n is not None and n is not ancestor:
            chain.append(n)
            n = n.parent
        if n is not ancestor:
            raise TAT_InternalError("not in this forest")
        chain.reverse()
        return chain

    def print_fields(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> bool:
        """The class's: its fields, written through `emit_lines` at `indent`
        — under `Recall` at depths 0 and 1 every field an amend must
        resend; at a quickview's focus whose fields the agent has not seen,
        what the class chooses to show there once; whether a line it wrote
        is keyed, a `key: value` (PRINT.md §2, §3).  The framework calls it
        only there (`_shows_fields`).  Nothing and false by default."""
        return False

    def _print_messages(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> bool:
        """The framework's (PRINT.md §3): the own operations' messages,
        gathered by header in the order each header is first written — a
        bare message under `Error:` in a `CannotEvaluate` and `Notice:` in
        a `Ready` — one block per header, and the messages without one at
        `indent`, an empty line between two.  Whole under `recall` where
        detailed; elsewhere an operation's messages while the agent has not
        seen them, a keyed one while its key is unseen too (§4); never in
        the briefing.  Answers whether it wrote a message."""
        if mode is BRIEFING:
            return False
        seen = self.forest().agent.seen
        whole = mode is RECALL and self.detailed(mode, depth)
        blocks: dict[str | None, list[str]] = {}
        for operation, status in zip(self._operation_names(), self.evaluation_statuses()):
            if isinstance(status, NotEvaluated) or not status.messages:
                continue
            key = self._messages_key(operation)
            if not whole and key in seen:
                continue
            seen.add(key)
            default = "Error:" if isinstance(status, CannotEvaluate) else "Notice:"
            for message in status.messages:
                if isinstance(message, Status_Message):
                    text, header, once = message.text, message.header, message.key
                else:
                    text, header, once = message, default, None
                if once is not None:
                    if not whole and once in seen:
                        continue
                    seen.add(once)
                blocks.setdefault(header, []).append(text.unicode.rstrip("\n"))
        for header, texts in blocks.items():
            if header is not None:
                emit_lines(indent, out, with_message(header, "\n".join(texts)))
                continue
            for i, text in enumerate(texts):
                if i:
                    out.write("\n")
                emit_lines(indent, out, text)
        return bool(blocks)

    @final
    def detailed(self, mode: PrintMode, depth: int) -> bool:
        """Whether the node is detailed (PRINT.md §2): a focus, or under
        `recall` above the grandchildren — the one place this depth rule
        is written."""
        return ((isinstance(mode, Relative_Focus) and self in mode.nodes)
                or (mode is RECALL and depth < 2))

    def mark(self, mode: PrintMode, depth: int) -> str | None:
        """The default of PRINT.md §1, its four rows, the first that applies
        winning; a class overrides it to say more."""
        return self._default_mark()

    def caption(self, mode: PrintMode, depth: int) -> str | None:
        """The class's: a short text on the node's line, after the id and
        `caption_joiner`, before the mark (PRINT.md §1) — `Section`'s title
        where the node is detailed; None, the default, leaves the line
        `- <id> (<mark>)`."""
        return None

    @final
    def _default_mark(self) -> str:
        """PRINT.md §1's four rows — the framework's classification of the
        node, which the default `mark` and the summary read: `complete`,
        else the own operations' row, else `incomplete`."""
        if self.is_finished():
            return "complete"
        return self._own_row() or "incomplete"

    @final
    def _own_row(self) -> str | None:
        """What the node's own operations say of PRINT.md §1's rows:
        `failed` under an obstacle, `not evaluated` when the first has not
        run, else None."""
        statuses = self.evaluation_statuses()
        if any(isinstance(s, CannotEvaluate) for s in statuses):
            return "failed"
        if statuses and statuses[0] is NOT_EVALUATED:
            return "not evaluated"
        return None

    def _children_to_print(self, mode: PrintMode, depth: int) -> list[tuple[Node, PrintMode]]:
        """The children `print` descends into and the mode each gets
        (PRINT.md §2's table); none for a leaf."""
        return []

    # --- Emission (COMPILATION.md §3): the two questions a compile asks of
    # a node.  A compile runs on a forest loaded from the database and
    # never evaluated, so both read only what is stored — authored fields,
    # the recorded fields the class stores, `last_evaluation_statuses()`;
    # never an instant status.

    def can_emit(self) -> bool:
        """Whether the node writes its text.  Default: every stored status
        is a `Ready`; a class narrows it with `super().can_emit() and …`,
        or replaces it."""
        return all(isinstance(s, Ready) for s in self._last_evaluation_statuses)

    @abstractmethod
    def emit(self, indent: int, out: Tree_Output) -> int:
        """Write the node at `indent`, whole lines each ending in a newline;
        return the indent in effect after it.  Called only on the nodes of
        a tree every node of which answered `can_emit`, `out` the tree's."""

    # --- Event hooks (MODULE_STRUCTURE §4.1), empty by default, driven by
    # the framework; three more, on_removing_child, on_adding_child and
    # on_added_child, live on NonLeaf_Node.  The tense is the contract: a
    # progressive hook is a gate — it fires before the commit, is free of
    # side effects, and `BadEdit` is its only veto; a completed hook is for
    # effect, and raising there is the class's bug (EXCEPTIONS.md §1).

    def on_invalidated(self, operation: Operation_Name) -> None:
        """Completed: the status of `operation` truly left `ready`
        (ARCHITECTURE §3.6).  A class with work in flight overrides it; a
        running construction job is told by `_on_context_change`, of an
        operation the node's jobs depend on alone."""

    def on_deleting(self, reason: Literal["delete", "amend"]) -> None:
        """Gate: the node is to leave for good — `delete` takes the whole
        subtree, children first; `amend`, the replaced node alone."""

    def on_deleted(self, reason: Literal["delete", "amend"]) -> None:
        """Completed: it left; the Python object is still whole — cancel
        running work here."""

    def on_inserted(self) -> None:
        """Completed: linked in, children and all."""

    def on_inheriting(self, new_parent: NonLeaf_Node) -> None:
        """Gate: this node, a direct child of a replaced node, is to pass to
        the replacement; never recursive — grandchildren see nothing."""

    def on_inherited(self, old_parent: NonLeaf_Node) -> None:
        """Completed: the reparenting happened."""

    def on_moving(self, new_location: Location) -> None:
        """Gate: the node is to move; `new_location` is where it is going."""

    def on_moved(self, old_location: Location) -> None:
        """Completed: it moved; `old_location` is where it came from."""

    @abstractmethod
    def _resulting_status(self) -> EvaluationStatus:
        """The status of the operation that writes `resulting_state()`.
        Framework-only: what a node class asks of another node is
        `is_finished()`."""

    def _states_inside(self, out: list[Isar_State_Slot] | None = None
                       ) -> list[Isar_State_Slot]:
        """Every state owned by this subtree, appended to `out`: `state` and,
        under a nesting node, its children's and the one after them.  The
        resulting state is not among them — it is the successor's — unless
        the node owns it, as a `Theory` does.  A class appends the further
        slots it owns; what is listed here is deleted with the node."""
        if out is None:
            out = []
        out.append(self.state)
        return out

    @abstractmethod
    async def _evaluate(self, ev: Evaluation, mode: Evaluating) -> EvaluationResult:
        """The evaluating recursion (ARCHITECTURE §3.5): run what is
        `not_evaluated`, and what the walk rewrote the input of, up to the
        destination or a stop.  A nesting node is reached at its ending, so
        its children come before it."""

    @abstractmethod
    def _invalidate(self, ev: Evaluation) -> None:
        """Invalidate the node whole (ARCHITECTURE §3.4): every operation of
        it and of its subtree written `not_evaluated` through the setters,
        which release, store and log onto `ev`.  Runs and awaits nothing."""

    def _mode_after(self, ev: Evaluation, stop: Node | None) -> Evaluating | None:
        """The mode after a node the walk reached: None at the destination
        and at a stop — nothing more runs in the tree; otherwise
        `Evaluating`.  The other answer of None is a nesting node's whose
        beginning failed with the destination under it
        (`StdBlock._evaluate`)."""
        if self is ev.destination or stop is not None:
            return None
        return Evaluating()

    @final
    async def _passes(self, ev: Evaluation, operation: Operation_Name) -> None:
        """The walk settled `operation` of the node — rerun, or `ready` and
        left as it stands.  When it is `job_operation`, the node is passed:
        it joins `ev.passed` and its jobs start (`_jobs_of_passing`); any
        other operation passes nothing.  The one place a node is passed; the
        walk settles each operation once, so no node is passed twice."""
        if operation is type(self).job_operation:
            ev.passed.append(self)
            await self._jobs_of_passing(ev)

    async def _reached(self, ev: Evaluation) -> EvaluationResult:
        """The walk reached the node, its last operation settled: the node is
        passed when that operation is its `job_operation`, and it is the
        walk's stop when that operation is not `Ready` and `ignore_error`
        is unset."""
        await self._passes(ev, self._operation_names()[-1])
        stop = self if not isinstance(self._resulting_status(), Ready) and not ev.ignore_error else None
        return EvaluationResult(stop, self._mode_after(ev, stop))

    async def _jobs_of_passing(self, ev: Evaluation) -> None:
        """What an evaluation starts on a node it passes (CONSTRUCT_INTERACTION
        §3.3), `job_operation_status()` `ready`: the evaluation job — its
        class naming one, none on the node, `_unfinished()` answering
        `Unchecked`, `checks` allowing — and, under automatic construction,
        the construction job — `can_start()`, and the node holding no result
        worth keeping: the job `NOT_STARTED`, `FAILED` with an invalidation
        since, or `SUCCEEDED` with its check `FAILED`.  A walk with no
        caller starts nothing."""
        if ev.starter is None or not self._job_operation_ready():
            return
        # the class and the empty node follow from `Unchecked` under the
        # default `_unfinished()`; an override may answer it otherwise
        if (ev.checks != "no" and type(self).evaluation_job_class is not None
                and self.evaluation_job() is None and isinstance(self._unfinished(), Unchecked)):
            await self.start_evaluation_job(ev.starter)
        job = self.job()
        if job is not None and job.auto_construct and job.can_start() and (
                job.outcome is NOT_STARTED
                or (isinstance(job.outcome, Failed) and self in ev.was_not_ready)
                or (isinstance(job.outcome, Succeeded) and isinstance(self.check_outcome(), Failed))):
            job.start(ev.starter)
            ev.started.append(job)

    async def evaluate_to(self, agent: Agent | None, ignore_error: bool, checks: str = "no") -> EvaluationResult:
        """A walk up to and including this node for `agent`, the starter of
        the jobs it starts, taking the forest's lock itself; the tool
        entries hold the lock already and drive the walk through
        `Forest._run` (MODULE_STRUCTURE §4.1)."""
        forest = self.forest()
        async with forest.lock:
            return await forest._run(Evaluation(self, ignore_error, agent, checks))


class Leaf(Node):

    _status: EvaluationStatus
    job_operation = Operation_Name.THE_OPERATION

    def __init__(self, parent, state):
        super().__init__(parent, state)
        self._status = NOT_EVALUATED

    @final
    def _resulting_status(self):
        return self._status

    @final
    def _own_statuses(self):
        return [self._status]

    @final
    @classmethod
    def _operation_names(cls):
        return [Operation_Name.THE_OPERATION]

    @final
    def operation_slots(self, operation):
        if operation is not Operation_Name.THE_OPERATION:
            raise self._runs_no(operation)
        return self.state, self.resulting_state()

    @final
    def _operation_hooks(self, operation):
        if operation is not Operation_Name.THE_OPERATION:
            raise self._runs_no(operation)
        return self._opr_call, self._opr_answer

    def _set_status(self, ev: Evaluation, new: EvaluationStatus, duration: float | None) -> None:
        """The operation's one setter: the instant status and its stored
        entry (COMPILATION.md §4); `duration` as `_written` takes it."""
        if self._unchanged(0, new):
            return
        old = self._status
        if _wrote(old) and not _wrote(new):       # written -> unwritten; a rewrite releases nothing
            self._release(ev, 0)
        self._status = new
        self._written(ev, 0, old, duration)

    def _invalidate(self, ev):
        self._set_status(ev, NOT_EVALUATED, None)

    @abstractmethod
    def _opr_call(self) -> Operation_Call | None:
        """The call that runs the node from `state` into `resulting_state()`;
        None when the copy of the one into the other is the whole
        operation.  Reads only what invalidates the operation when it
        changes: the authored fields, the slots, and what an answer hook of
        the node recorded."""

    def _opr_answer(self, answer: Any) -> Ready | CannotEvaluate:
        """The status the call's answer leaves, carrying what it reported;
        what the class keeps of the answer is recorded here.  On a
        `CannotEvaluate` the framework copies `state` into
        `resulting_state()`, which `ignore_error` will run from.  Default:
        the answer is the errors (`status_of_errors`)."""
        return status_of_errors(answer)

    async def _evaluate(self, ev, mode):
        if not _wrote(self._status):              # a Ready operation, or an obstacle, is not rerun
            status, duration = await self._placed(Operation_Name.THE_OPERATION)
            if isinstance(status, CannotEvaluate):
                await self._copy_through(Operation_Name.THE_OPERATION)
            self._set_status(ev, status, duration)
        return await self._reached(ev)


class NonLeaf_Node(Node):

    sub_nodes: list[Node]

    def __init__(self, parent, state):
        super().__init__(parent, state)
        self.sub_nodes = []                    # the framework places every child

    def _tree_order(self, out=None):
        out = super()._tree_order(out)
        for c in self.sub_nodes:
            c._tree_order(out)
        return out

    def _children_first(self, out=None):
        if out is None:
            out = []
        for c in self.sub_nodes:
            c._children_first(out)
        out.append(self)
        return out

    def _states_inside(self, out=None):
        out = super()._states_inside(out)
        for c in self.sub_nodes:
            c._states_inside(out)
        return out

    def _children_to_print(self, mode: PrintMode, depth: int) -> list[tuple[Node, PrintMode]]:
        if not _shows_children(mode, depth):
            return []
        if not isinstance(mode, Relative_Focus):     # the briefing and a recall go on in their mode
            return [(c, mode) for c in self.sub_nodes]
        if self in mode.nodes:                       # a focus: its children are focuses one level shallower
            if mode.depth == 0:
                return [(c, OUT_FOCUS) for c in self.sub_nodes]
            below = Relative_Focus(frozenset(self.sub_nodes), max(mode.depth - 1, -1))
            return [(c, below) for c in self.sub_nodes]
        above = self.forest()._above                 # on the path: only what leads to a focus continues
        assert above is not None and self in above, "Relative_Focus off its path"
        return [(c, mode if c in mode.nodes or c in above else OUT_FOCUS) for c in self.sub_nodes]

    def _resulting_state_of_child(self, child: Node) -> Isar_State_Slot:
        for i, c in enumerate(self.sub_nodes):
            if c is child:
                if i + 1 < len(self.sub_nodes):
                    return self.sub_nodes[i + 1].state
                return self._resulting_state_of_all_children()
        raise TAT_InternalError("not my child")

    @abstractmethod
    def _resulting_state_of_all_children(self) -> Isar_State_Slot: ...

    def on_removing_child(self, child: Node,
                          mode: Literal["insert_or_delete", "move",
                                        "inheritance", "amend"]) -> None:
        """Gate: `child` is to leave this node's `sub_nodes`; `mode` says
        why the membership changes (MODULE_STRUCTURE §4.1)."""

    def on_adding_child(self, child: Node,
                        mode: Literal["insert_or_delete", "move",
                                      "inheritance", "amend"]) -> None:
        """Gate: `child` is to enter this node's `sub_nodes`; fires before
        the commit wherever `on_added_child` fires after it
        (MODULE_STRUCTURE §4.1)."""

    def cannot_hold(self, descendant: Node, depth: int) -> str | None:
        """The remedy when this node does not hold `descendant`, which
        stands `depth` steps below it (1: a child of its own); None, the
        default, admits it (PLUGIN_SYSTEM §2).  Synchronous; reads the
        classes, the kinds, the authored fields and what this node's
        beginning recorded — nothing that changes without an invalidation."""
        return None

    def refuses_children(self) -> bool:
        """Whether this node takes no child now, by what its beginning
        recorded; False, the default (MODULE_STRUCTURE §4.1).  Asked
        without a child: by the class's own `cannot_hold`, and by `print`,
        which writes no empty node's line under a node answering true
        (PRINT.md §2)."""
        return False

    def on_added_child(self, child: Node,
                       mode: Literal["insert_or_delete", "move",
                                     "inheritance", "amend"]) -> None:
        """Completed: `child` entered this node's `sub_nodes`."""

    def _state_at(self, index: int) -> Isar_State_Slot:
        """The state before position `index`: the child there, or the state
        after all children when the position is the end."""
        if index < len(self.sub_nodes):
            return self.sub_nodes[index].state
        return self._resulting_state_of_all_children()

    def _beginning_status(self) -> EvaluationStatus:
        """The status of the operation that writes the first child's input.
        A class without a beginning operation has nothing ready."""
        return NOT_EVALUATED

    def _predecessor_wrote(self, index: int) -> bool:
        """Whether the predecessor operation — the one that writes the state
        at position `index` — has written it, judged with no round trip
        (MODULE_STRUCTURE §4.2 step 3).  An obstacle wrote too: it copied
        its input through, so whatever follows has something to run from
        (ARCHITECTURE §3.1).  A failed beginning writes nothing — at
        position 0 only `ready` counts."""
        if index > 0:
            return _wrote(self.sub_nodes[index - 1]._resulting_status())
        return isinstance(self._beginning_status(), Ready)

    # The one copy of ARCHITECTURE §3.4, seen from the parent: a node
    # arriving at a position takes the predecessor's result that already
    # sits there (`_source_before`), and a node leaving one carries it into
    # the successor's slot (`_carry_forward`).  A container whose children
    # are not chained overrides both to do nothing.

    def _source_before(self, index: int) -> Isar_State_Slot | None:
        """The slot holding the predecessor's result at position `index`, for
        a node arriving there to take — or None when nothing was written."""
        return self._state_at(index) if self._predecessor_wrote(index) else None

    def _carry_forward(self, index: int, node: Node) -> tuple[Isar_State_Slot, Isar_State_Slot] | None:
        """The source side of removing `node` from position `index`: the
        copy, a source and a target, that carries the predecessor's result,
        which lives under `node.state`, into the successor's slot — or None
        when the predecessor wrote nothing: then `node` wrote nothing either
        (ARCHITECTURE §3.4)."""
        return (node.state, self._state_at(index + 1)) if self._predecessor_wrote(index) else None

    async def _evaluate_children(self, ev: Evaluation, mode: Evaluating) -> EvaluationResult:
        """The children in order, each under the mode the one before it
        answered.  A child answering no mode — the destination or a stop
        lies in it — ends the loop, its result returned as it is."""
        for child in self.sub_nodes:
            r = await child._evaluate(ev, mode)
            if r.mode is None:
                return r
            mode = r.mode
        return EvaluationResult(None, mode)


class StdBlock(NonLeaf_Node):
    """A node with a beginning operation, children, and an ending operation
    (which by default is a copy: the class has no closing command).  Each of
    the two operations has its own status."""

    _state_before_ending: Isar_State_Slot      # after all children; the ending runs from it
    evaluation_status_beginning: EvaluationStatus
    evaluation_status_ending: EvaluationStatus
    job_operation = Operation_Name.ENDING      # the jobs depend on both operations unless the class names the beginning

    def __init__(self, parent, state):
        super().__init__(parent, state)
        self._state_before_ending = Isar_State_Slot.assign(state.conversation)
        self.evaluation_status_beginning = NOT_EVALUATED
        self.evaluation_status_ending = NOT_EVALUATED

    def _resulting_state_of_all_children(self) -> Isar_State_Slot:
        return self._state_before_ending

    @final
    def _resulting_status(self):
        return self.evaluation_status_ending

    def _beginning_status(self):
        return self.evaluation_status_beginning

    @final
    def _own_statuses(self):
        return [self.evaluation_status_beginning, self.evaluation_status_ending]

    @final
    @classmethod
    def _operation_names(cls):
        return [Operation_Name.BEGINNING, Operation_Name.ENDING]

    @final
    def operation_slots(self, operation):
        if operation is Operation_Name.BEGINNING:
            return self.state, self._state_after_beginning()
        if operation is Operation_Name.ENDING:
            return self._state_before_ending, self.resulting_state()
        raise self._runs_no(operation)

    @final
    def _operation_hooks(self, operation):
        if operation is Operation_Name.BEGINNING:
            return self._beginning_opr_call, self._beginning_opr_answer
        if operation is Operation_Name.ENDING:
            return self._ending_opr_call, self._ending_opr_answer
        raise self._runs_no(operation)

    def _state_after_beginning(self) -> Isar_State_Slot:
        if self.sub_nodes:
            return self.sub_nodes[0].state
        return self._state_before_ending

    def _states_inside(self, out=None):
        out = super()._states_inside(out)
        out.append(self._state_before_ending)
        return out

    def _set_beginning(self, ev: Evaluation, new: EvaluationStatus, duration: float | None) -> None:
        """The beginning's one setter: the instant status and its stored
        entry (COMPILATION.md §4); `duration` as `_written` takes it."""
        if self._unchanged(0, new):
            return
        old = self.evaluation_status_beginning
        if isinstance(old, Ready) and not isinstance(new, Ready):   # written -> unwritten: a failed beginning writes nothing
            self._release(ev, 0)
        self.evaluation_status_beginning = new
        self._written(ev, 0, old, duration)

    def _set_ending(self, ev: Evaluation, new: EvaluationStatus, duration: float | None) -> None:
        """The ending's one setter: the instant status and its stored
        entry (COMPILATION.md §4); `duration` as `_written` takes it."""
        if self._unchanged(1, new):
            return
        old = self.evaluation_status_ending
        if _wrote(old) and not _wrote(new):       # written -> unwritten; a rewrite releases nothing
            self._release(ev, 1)
        self.evaluation_status_ending = new
        self._written(ev, 1, old, duration)

    def _invalidate(self, ev):
        self._set_beginning(ev, NOT_EVALUATED, None)
        for child in self.sub_nodes:
            child._invalidate(ev)
        self._set_ending(ev, NOT_EVALUATED, None)

    @abstractmethod
    def _beginning_opr_call(self) -> Operation_Call | None:
        """The call that runs the opening from `state` into
        `_state_after_beginning()`; as `Leaf._opr_call`."""

    def _beginning_opr_answer(self, answer: Any) -> Ready | CannotEvaluate:
        """As `Leaf._opr_answer`, but on a `CannotEvaluate` the children
        cannot run; when the walk goes on after the block the framework
        copies `state` into `resulting_state()`, so the block's input stands
        as its result, and evaluation resumes after it — unless the
        destination lies under the block: then the tree's walk ends there
        (ARCHITECTURE §3.3)."""
        return status_of_errors(answer)

    def _ending_opr_call(self) -> Operation_Call | None:
        """The call that runs the closing from `_state_before_ending` into
        `resulting_state()`; as `Leaf._opr_call`.  Default: no closing
        command, the copy is the whole operation."""
        return None

    def _ending_opr_answer(self, answer: Any) -> Ready | CannotEvaluate:
        """As `Leaf._opr_answer`, the copy from `_state_before_ending`."""
        return status_of_errors(answer)

    @final
    def emit(self, indent, out):
        """The framework's (COMPILATION.md §3): the beginning command, the
        children in order with one empty line between siblings, the ending
        command."""
        below = self.emit_beginning(indent, out)
        for i, child in enumerate(self.sub_nodes):
            if i:
                out.write("\n")
            below = child.emit(below, out)
        return self.emit_ending(indent, out)      # the block's own indent, not the last child's

    @abstractmethod
    def emit_beginning(self, indent: int, out: Tree_Output) -> int:
        """The beginning command at `indent`; returns the indent the
        children get."""

    def emit_ending(self, indent: int, out: Tree_Output) -> int:
        """The ending command at the block's own `indent`; returns the indent
        in effect after the block.  Default: no ending command, the indent
        unchanged — a class overrides it exactly when it overrides
        `_ending_opr_call` (PLUGIN_SYSTEM §5)."""
        return indent

    async def _evaluate(self, ev, mode):
        if self.evaluation_status_beginning is NOT_EVALUATED:          # an obstacle is not rerun
            status, duration = await self._placed(Operation_Name.BEGINNING)
            self._set_beginning(ev, status, duration)
        await self._passes(ev, Operation_Name.BEGINNING)       # settled, a failed beginning included: passed before the children
        if isinstance(self.evaluation_status_beginning, CannotEvaluate):   # the children have no context
            for child in self.sub_nodes:
                child._invalidate(ev)
            if ev.ends_under(self):
                # the tree's walk ends here: a stop to this call alone (ARCHITECTURE §3.3)
                return EvaluationResult(None if ev.ignore_error else self, None)
            # The input stands as the result; a standing copy is left alone.
            # The copy is no operation's pair: the beginning's result is unwritten.
            if not isinstance(self.evaluation_status_ending, Ready):
                await self.state.copy_to(self.resulting_state())
                self._set_ending(ev, READY_CLEAN, None)
            return await self._reached(ev)

        if ev.beginning_only and ev.destination is self:
            return EvaluationResult(None, None)
        r = await self._evaluate_children(ev, mode)
        if r.mode is None:                        # the destination or a stop lies under: nothing more runs
            return r
        if not _wrote(self.evaluation_status_ending):
            status, duration = await self._run_operation(Operation_Name.ENDING)
            if isinstance(status, CannotEvaluate):
                await self._copy_through(Operation_Name.ENDING)
            self._set_ending(ev, status, duration)
        return await self._reached(ev)


class Unchained_Node(NonLeaf_Node):
    """A container whose children are not chained — a `Session`'s trees,
    the root's `Session`s: no child's result is the next child's input, and
    the container runs no operation of its own
    (ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6).  It mints no slot: a
    child that has a result owns the slot for it, as a `Theory` does."""

    def _resulting_state_of_child(self, child) -> Isar_State_Slot:
        raise TAT_InternalError(
            f"{type(self).__name__} chains no children: a child owns its resulting state")

    def _resulting_state_of_all_children(self) -> Isar_State_Slot:
        raise TAT_InternalError(
            f"{type(self).__name__} keeps no slot after its children")

    @final
    def _resulting_status(self):
        return NOT_EVALUATED                     # no operation: nothing written

    @final
    def _own_statuses(self):
        return []                                # no operation: nothing owed

    @final
    @classmethod
    def _operation_names(cls):
        return []

    @final
    def operation_slots(self, operation):
        raise self._runs_no(operation)

    @final
    def _operation_hooks(self, operation):
        raise self._runs_no(operation)

    def _predecessor_wrote(self, index) -> bool:
        return False                             # no child writes another's input

    def _source_before(self, index) -> Isar_State_Slot | None:
        return None                              # no predecessor's result to take

    def _carry_forward(self, index, node) -> tuple[Isar_State_Slot, Isar_State_Slot] | None:
        return None                              # nor to carry

    def _invalidate(self, ev):
        for child in self.sub_nodes:             # no operation of its own
            child._invalidate(ev)

    def emit(self, indent, out):
        raise TAT_InternalError(
            f"{type(self).__name__} emits no Isar: a compile writes the trees under it")


# ---------------------------------------------------------------------------
# The shared types of the node class contract (MODULE_STRUCTURE §4.1), and
# the firing of a completed hook

# The JSON object the agent submitted.  `kind` and `children` belong to the
# framework; the other fields are the node class's own.
RawAST = Mapping[str, Any]


class _Non_Empty:
    """The marker of a non-empty list in an argument schema,
    `Annotated[list[X], NON_EMPTY]` — the construct schema's `minItems: 1`
    (MODULE_STRUCTURE §4.4)."""
    def __repr__(self) -> str:
        return "NON_EMPTY"


NON_EMPTY = _Non_Empty()


@dataclass(frozen=True)
class Insertion:
    """The batch joins `parent`'s children and none of them leaves:
    `append`, `insert_before`, `insert_after`, and every construct's
    `children`, an amend's included."""


@dataclass(frozen=True)
class Amendment:
    """`amend`: `old`, one of `parent`'s children, leaves the forest with
    the call — every construct of the batch leaves it out of whatever it
    looks up among the forest's nodes, uniqueness and existence alike;
    never mutate it.  The batch's first construct takes its place, the
    rest follow it."""
    old: Node


Role: TypeAlias = Insertion | Amendment


def _leaving(role: Role) -> Node | None:
    """The node the call takes out of the forest, if any."""
    return role.old if isinstance(role, Amendment) else None


class NodeConfig(NamedTuple):
    state: Isar_State_Slot   # the state before the node.  A name: the slot
                             # may hold nothing, and gen neither reads nor
                             # writes through it — only an operation's run
                             # may assume a slot holds a state
    parent: NonLeaf_Node     # never None: the forest root is not made this
                             # way.  Its sub_nodes are the children before
                             # the call; during an edit the parent may itself
                             # be a node not yet in the forest
    batch_before: tuple[Node, ...]
                             # the batch's constructs built before this one,
                             # in submission order.  Built, not placed:
                             # fields, kind and identity set, `parent` the
                             # one their gen was given, but not among its
                             # children and not in the forest — read their
                             # fields; never resolve, print or walk up from
                             # them
    role: Role               # what the call does to `parent`'s children

    def replaces(self) -> Node | None:
        """The node this construct takes the place of: an amendment's `old`
        for the batch's first construct, else None.  Read it to carry over
        recorded fields the class judges still valid; the job outcome is
        not one of them — the commit asks `_carries_job_from`
        (CONSTRUCT_INTERACTION §3.1)."""
        return _leaving(self.role) if not self.batch_before else None

    def siblings(self) -> tuple[Node, ...]:
        """The nodes this construct will stand among, as far as they are
        built: `parent`'s children that the call keeps, then
        `batch_before`.  The framework refuses an id component one of
        them holds (`DuplicateName`)."""
        leaving = _leaving(self.role)
        return (*(c for c in self.parent.sub_nodes if c is not leaving), *self.batch_before)


class Namespace(NamedTuple):
    """A forest-wide namespace a class's names live in (PLUGIN_SYSTEM §2):
    its name, and the `BadEdit` raised when the name is taken, built as
    `duplicate(name, holder)` with `holder` the holder's id or its full path
    in the call (RENDER_BASELINES §2)."""
    name: str
    duplicate: Callable[[str, str], BadEdit]


def _completed(hook, *args):
    """Fire a completed hook, or ask `_carries_job_from`, and return what it
    answers: raising anything is the class's bug — in particular a
    `TAT_Error` must not escape dressed as agent-actionable (EXCEPTIONS.md
    §1)."""
    try:
        return hook(*args)
    except TAT_Error as e:
        raise TAT_InternalError(f"hook {hook.__qualname__} raised") from e


@dataclass
class Conversation:
    """What one conversation, or one compile, is given and the forest does
    not store (ARCHITECTURE §1, §9; MODULE_STRUCTURE §4.1): the working
    directory (ARCHITECTURE §4), the log (LOGGING.md) and the ending object
    (MODULE_STRUCTURE §4.6); the configuration (CONFIGURATION.md), a
    compile's too; the agents of the client process, by the identity the
    client gives them (CONSTRUCT_INTERACTION §4) — the server creates them,
    the seen sets are theirs (PRINT.md §4); the driver, which holds the
    major (MODULE_STRUCTURE §4.7), none in a compile; and the connection to
    the Isabelle side, from `connect` on.  A node reaches it through
    `forest().conversation`."""
    working_directory: Path
    log: Log
    ending: Ending
    configuration: Configuration = Configuration()
    agents: dict[str, Agent] = field(default_factory=dict)
    driver: Job_Driver[Any] | None = None
    connection: Connection = field(init=False)

    def connect(self, connection: Connection) -> None:
        """The Isabelle that every round trip goes to from here on: the major,
        once it has connected, or in a compile the compile's own.  What a
        library asks through `Connection.callback` goes through
        `isabelle_driver.call` too (MODULE_STRUCTURE §4.3)."""
        self.connection = connection
        connection.callback_handler = partial(isabelle_driver.call, self)    # cleared as the request ends

    def forget(self, key: Key) -> None:
        """Remove a key from every agent's seen set: the status setter's,
        when the operation the key names left messages to show again
        (PRINT.md §4)."""
        for agent in self.agents.values():
            agent.seen.discard(key)

    def forget_node(self, identity: int) -> None:
        """Remove every key of a node from every agent's seen set: an
        amend's, whose replacement counts as new, and a correcting
        evaluation's (PRINT.md §4)."""
        for agent in self.agents.values():
            agent.seen.difference_update([key for key in agent.seen if key[0] == identity])

    def remember(self, agent: Agent, key: Key) -> None:
        """Add a key to one agent's seen set outside a rendering — the
        edit's commit, the background line (PRINT.md §4) — and record it
        (`seen_added`); nothing when it is there."""
        if key not in agent.seen:
            agent.seen.add(key)
            self.seen_added([key])

    def seen_added(self, keys: list[Key]) -> None:
        """Keys just added to the calling agent's seen set: each one's
        `agent.seen` record (LOGGING.md §4), and each kept on the running
        tool call's list, which the boundary withdraws when the client
        gives up on the call (MODULE_STRUCTURE §4.6)."""
        for key in keys:
            self.log.agent.seen(key=key)
        if (call := call_seen.get()) is not None:
            call.extend(keys)


# The empty forest's one line under `Sessions:` (PRINT.md §6), approved wording.
EMPTY_FOREST = ('There are no Isabelle sessions yet. Call `edit` with action `append` and'
                ' target_id `Sessions` to declare one.')
# The line under a nesting node with no children where they would be shown (PRINT.md §2), approved wording.
EMPTY_NODE = 'Empty so far. Call `edit` with action `append` and target_id `{id}` to add children.'


class TreeRecord(NamedTuple):
    """What an edit compares per tree (ARCHITECTURE §3.4): the two things
    an edit can change without moving any ending."""
    qualified_name: str
    resolved_imports: frozenset[Theory]     # the nodes themselves: an `amend` replaces one


Tree_Records: TypeAlias = dict[Identity, TreeRecord]


class Forest(Unchained_Node):
    """The root above every `Session` (MODULE_STRUCTURE §4.1): holds the
    lock, the store, the `Conversation` and the kind table, resolves and
    prints ids."""

    conversation: Conversation
    lock: asyncio.Lock                         # held across every evaluation and tree change
    store: Forest_Store                        # the working directory's database (the plan's §2)
    _index: dict[Id_Component, list[Node]] | None   # id component -> its bearers, while `render` runs
    _above: frozenset[Node] | None             # the nodes above a focus, while `render` runs in Relative_Focus
    _agent: Agent | None                       # the agent the rendering is for, while `render` runs

    ROOT_IDENTITY: ClassVar[Identity] = 0      # `next_identity` starts at 1

    @classmethod
    def item_key(cls, name: str, item: str) -> Key:
        """The seen set's key of an item shown under `name`, a plugin tool's
        name or a node class's Python name (PRINT.md §4)."""
        return cls.ROOT_IDENTITY, f"{name}: {item}"

    def __init__(self, conversation: Conversation, store: Forest_Store,
                 kinds: Mapping[str, type[Node]], imports: Sequence[str] = ()):
        """The forest the store holds, loaded whole: its trees are the root's
        `children` row, each rebuilt by `_load_subtree` with the classes of
        `kinds`; a fresh database, one without a row, is the empty forest.
        `not_evaluated` throughout, every slot fresh (ARCHITECTURE §4.1).
        A database TAT could not have written is refused (`TAT_StartupError`).
        `imports` are the theories the loaded plugins declare, which
        `Theory.header` writes (PLUGIN_SYSTEM §1); `kinds` is kept, the one
        kind table of the conversation: what an edit dispatches on and a
        load from the store rebuilds nodes with."""
        super().__init__(None, Isar_State_Slot.assign(conversation))
        self.conversation = conversation
        self.kinds = dict(kinds)
        self.imports = tuple(imports)
        self.identity = self.ROOT_IDENTITY
        self.store = store
        self.lock = asyncio.Lock()
        self._index = None
        self._above = None
        self._agent = None
        bound = conversation.configuration.max_concurrent_construction_jobs
        self._construction_slots = asyncio.Semaphore(bound) if bound is not None else None
        try:
            if store.nodes():
                seen = {self.identity}
                for identity in self._child_identities(self.identity, seen):
                    self.sub_nodes.append(self._load_subtree(identity, self, seen))
        except MissingRow as e:                # a framework row, or a field a class reads
            raise TAT_StartupError(
                f"the forest database has no field `{e.field}` for node {e.node}") from e

    # --- persistence: what the framework stores of a node, and how it
    # rebuilds one (the plan's §2).  Two writers, each one transaction:
    # `_store_written` for a walk's stretch and an edit's commit, and a
    # node's `_store_alone` for a job's step (ARCHITECTURE §4.1).

    def _in_forest(self, node: Node) -> bool:
        """Whether the node's parent chain reaches this root."""
        return node is self or node._is_under(self)

    def construction_slot(self) -> AbstractAsyncContextManager[Any]:
        """One of the conversation's places for a construction run, held
        around the work (CONSTRUCT_INTERACTION §3.2; CONSTRUCT_DECISIONS
        §15): a run waits for its turn when every place is taken, and
        nothing waits under no bound."""
        return self._construction_slots if self._construction_slots is not None else nullcontext()

    def _store_node(self, node: Node) -> None:
        """Rewrite one node's rows, inside an open transaction: `kind`, a
        nesting node's `children`, the stored statuses, then what the class
        writes; of the root, its `children` row alone.  A node that is not
        in the forest is refused (MODULE_STRUCTURE §4.2)."""
        if node is self:
            self._store_children(self)
            return
        if not self._in_forest(node):
            raise TAT_InternalError(
                f"{type(node).__name__} `{getattr(node, 'name', '?')}` is not in the forest:"
                " its rows cannot be stored")
        self.store.delete_node(node.identity)
        self.store.put(node.identity, "kind", node.kind)
        if isinstance(node, NonLeaf_Node):
            self._store_children(node)
        self.store.put(node.identity, "last_evaluation_statuses",
                       [_status_to_store(s) for s in node._last_evaluation_statuses])
        job = node.job()
        if job is not None:                    # the job's image and its setting (ARCHITECTURE §4.1)
            self.store.put(node.identity, "job", job_image(job.outcome))
            self.store.put(node.identity, "auto_construct", job.auto_construct)
        if node._check_outcome is not None:    # the stored check; none has no row
            self.store.put(node.identity, "check", check_image(node._check_outcome))
        node.to_store(self.store.rows(node.identity))

    def _store_written(self, ev: Evaluation, changed: Sequence[Node] = (),
                       deleted: Sequence[Node] = ()) -> None:
        """The one store of a walk's stretch or of an edit's commit
        (COMPILATION.md §4, MODULE_STRUCTURE §4.2): every node whose status
        `ev` wrote, and each node of `changed` that is still in the forest,
        whole and once, the rows of `deleted` removed first — one
        transaction with nothing awaited inside, none when there is nothing
        to write.  A status written on a node outside the forest is refused
        before the transaction opens."""
        for node in ev.stored:
            if not self._in_forest(node):
                raise TAT_InternalError(
                    f"a status was written on {type(node).__name__}"
                    f" `{getattr(node, 'name', '?')}`, which is not in the forest")
        nodes = list(ev.stored)
        nodes += [n for n in dict.fromkeys(changed) if n not in ev.stored and self._in_forest(n)]
        if nodes or deleted:
            with self.store.transaction():
                for node in deleted:
                    self.store.delete_node(node.identity)
                for node in nodes:
                    self._store_node(node)
        ev.stored.clear()

    def _restore_statuses(self, node: Node, identity: int) -> None:
        """The `last_evaluation_statuses` row (COMPILATION.md §4): a missing
        row, or one not of the node's number of operations, reads as the
        constructor's list; a row that is not a list of statuses is
        refused."""
        row = self.store.fields(identity).get("last_evaluation_statuses")
        if row is None:
            return
        statuses = [_status_from_store(v) for v in row] if isinstance(row, list) else [None]
        if any(s is None for s in statuses):
            raise TAT_StartupError(
                f"the forest database's `last_evaluation_statuses` row of node {identity}"
                " is not a list of statuses")
        if len(statuses) == len(node._last_evaluation_statuses):
            node._last_evaluation_statuses = [s for s in statuses if s is not None]

    def _restore_jobs(self, node: Node, identity: int) -> None:
        """The `job`, `auto_construct` and `check` rows (ARCHITECTURE §4.1): a
        missing `job` row reads as `NOT_STARTED`, a missing setting as off,
        a missing `check` as none; a row of another shape is refused.  A
        loaded forest re-attaches no job."""
        fields = self.store.fields(identity)
        if "check" in fields:
            check = check_of_image(fields["check"])
            if check is None:
                raise TAT_StartupError(
                    f"the forest database's `check` row of node {identity} is not a check's image")
            node._check_outcome = check
        job = node.job()
        if job is None:
            return
        if "job" in fields:
            outcome = job_of_image(fields["job"])
            if outcome is None:
                raise TAT_StartupError(
                    f"the forest database's `job` row of node {identity} is not a job's image")
            job.outcome = outcome
        if "auto_construct" in fields:
            if not isinstance(fields["auto_construct"], bool):
                raise TAT_StartupError(
                    f"the forest database's `auto_construct` row of node {identity} is not a boolean")
            job.auto_construct = fields["auto_construct"]

    def _store_children(self, parent: NonLeaf_Node) -> None:
        """The ordered identities of `parent`'s children — the root's one
        row, the only one it has."""
        self.store.put(parent.identity, "children",
                       [c.identity for c in parent.sub_nodes])

    def _child_identities(self, identity: int, seen: set[int]) -> list[int]:
        """The `children` row of `identity`, checked before it is walked: a
        list of identities, none seen before in this load — a damaged row
        is refused, not recursed into or loaded twice."""
        children = self.store.get(identity, "children")
        if not isinstance(children, list) or not all(type(c) is int for c in children):
            raise TAT_StartupError(
                f"the forest database's `children` row of node {identity} is not a"
                " list of identities")
        for child in children:
            if child in seen:
                raise TAT_StartupError(
                    f"the forest database names node {child} as a child, but it is"
                    " already in the forest being loaded")
            seen.add(child)
        return children

    def _load_subtree(self, identity: int, parent: NonLeaf_Node, seen: set[int]) -> Node:
        kind = self.store.get(identity, "kind")
        cls = self.kinds.get(kind) if isinstance(kind, str) else None
        if cls is None:
            raise TAT_StartupError(
                f"the forest database holds a node of kind `{kind}`, for which no"
                " node class is loaded")
        config = NodeConfig(state=Isar_State_Slot.assign(parent.state.conversation),
                            parent=parent, batch_before=(), role=Insertion())
        node = cls.from_store(config, self.store.rows(identity))
        if isinstance(node, NonLeaf_Node) and node.sub_nodes:
            raise TAT_InternalError(
                f"{cls.__name__}.from_store returned children; the framework loads them")
        node.parent = parent                   # the framework sets `parent`
        node.kind = kind
        node.identity = identity
        self._restore_statuses(node, identity)
        self._restore_jobs(node, identity)
        if isinstance(node, NonLeaf_Node):
            for child_identity in self._child_identities(identity, seen):
                node.sub_nodes.append(self._load_subtree(child_identity, node, seen))
        return node

    # --- ids: resolution and shortest-form printing (MCP_SPECIFICATION §2.1).
    # Ambiguity is judged across the whole forest, so both live here.

    def _all_nodes(self) -> list[Node]:
        """Every node below the root, in tree order."""
        out: list[Node] = []
        for t in self.sub_nodes:
            t._tree_order(out)
        return out

    def _chain(self, node: Node) -> list[Node]:
        """The node's ancestors below the root and itself, outermost first."""
        return node._chain_below(self)

    def _bearing(self, component: Id_Component) -> list[Node]:
        """The nodes whose own component is `component`, in tree order: from
        the index while a rendering runs, else by walking the forest."""
        if self._index is not None:
            return self._index.get(component, [])
        return [n for n in self._all_nodes() if n.id_component() == component]

    def _read(self, parts: Id_Components) -> list[Node]:
        """Every node the id designates: its chain's component sequence
        yields `parts` by dropping input-omissible components — never the
        node's own."""
        if not parts:
            return []
        def admits(chain: list[Node]) -> bool:
            if chain[-1].id_component() != parts[-1]:
                return False
            memo: dict[tuple[int, int], bool] = {}
            def match(ci: int, pi: int) -> bool:   # chain[ci:-1] vs parts[pi:-1]
                key = (ci, pi)
                if key not in memo:
                    if pi == len(parts) - 1:
                        memo[key] = all(c.input_omissible
                                        for c in chain[ci:-1])
                    elif ci == len(chain) - 1:
                        memo[key] = False
                    else:
                        memo[key] = (
                            (chain[ci].id_component() == parts[pi]
                             and match(ci + 1, pi + 1))
                            or (chain[ci].input_omissible
                                and match(ci + 1, pi)))
                return memo[key]
            return match(0, 0)
        return [n for n in self._bearing(parts[-1]) if admits(self._chain(n))]

    def resolve(self, id: Id) -> Node:
        """The node an agent-supplied id designates; `Sessions` is the forest
        itself.  No match: `NodeNotFound`, with the closest printed ids as
        guesses.  Several: the exact match wins — the one whose chain
        equals the id component for component, nothing dropped; sibling
        names are unique, so there is at most one, and a full id therefore
        always designates its node (MCP_SPECIFICATION §2.1).  Otherwise:
        `AmbiguousId`, the candidates in tree order."""
        if id == "Sessions":
            return self
        parts = id_components(id)
        matches = self._read(parts)
        if len(matches) > 1:
            for n in matches:
                if self.full_id(n) == id:
                    return n
        if len(matches) == 1:
            return matches[0]
        if not matches:
            # Guess by the last component — printing an id for every node
            # would be quadratic in the forest.
            nodes = self._all_nodes()
            close = set(difflib.get_close_matches(
                parts[-1], sorted({n.id_component() for n in nodes})))
            near = [self.id_of(n)
                    for n in [n for n in nodes if n.id_component() in close][:3]]
            raise NodeNotFound(id, near)
        raise AmbiguousId(id, [self.id_of(m) for m in matches])

    def full_id(self, node: Node) -> Id:
        """The full id (MCP_SPECIFICATION §2): the components of the node's
        ancestors and its own, dotted; `Sessions` for the root.  Linear in
        the node's depth, so the one the log's records use."""
        if node is self:
            return "Sessions"
        return ".".join(c.id_component() for c in self._chain(node))

    def id_of(self, node: Node) -> Id:
        """The shortest form: starting from the full id, repeatedly delete —
        among the output-omissible components whose deletion still resolves
        to exactly this node — the one with the lowest drop priority, the
        outermost on ties, until none can go."""
        if node is self:
            return "Sessions"
        chain = self._chain(node)
        kept = list(range(len(chain)))
        while True:
            best = None
            for pos in kept:
                c = chain[pos]
                if not c.output_omissible:
                    continue
                candidate = [chain[p].id_component() for p in kept if p != pos]
                if self._read(candidate) == [node]:
                    key = (c.drop_priority, pos)
                    if best is None or key < best[0]:
                        best = (key, pos)
            if best is None:
                return ".".join(chain[p].id_component() for p in kept)
            kept.remove(best[1])

    # --- rendering (PRINT.md §5, §6)

    @property
    def agent(self) -> Agent:
        """The agent the running rendering is for (PRINT.md §4): the framework
        reads its seen set for the operations' messages, and a class may in
        its `mark` and `print_fields`; reading it outside a rendering is a
        bug."""
        if self._agent is None:
            raise TAT_InternalError("the agent is read outside a rendering")
        return self._agent

    def render(self, node: Node, mode: PrintMode, agent: Agent) -> str:
        """Every rendering's entry (MODULE_STRUCTURE §4.1), for `agent`.  The
        index that makes every printed id linear in the forest lives
        exactly as long as this call, which is synchronous: a move could
        change a short form.  So do `_above`, what `Relative_Focus`'s path
        is made of — every focus must lie under `node` and under no other
        focus — and the agent.  Every key the rendering adds to the agent's
        seen set is recorded (`Conversation.seen_added`)."""
        if self._index is not None:
            raise TAT_InternalError("a rendering started inside a rendering")
        out = io.StringIO()
        index: dict[Id_Component, list[Node]] = {}
        for n in self._all_nodes():
            index.setdefault(n.id_component(), []).append(n)
        above: set[Node] = set()
        if isinstance(mode, Relative_Focus):
            if not mode.nodes:
                raise TAT_InternalError("a Relative_Focus with no focus")
            for focus in mode.nodes:
                ancestors: list[Node] = []
                p = focus.parent
                while p is not None:
                    ancestors.append(p)
                    p = p.parent
                if focus is not node and node not in ancestors:
                    raise TAT_InternalError("a focus outside the rendered node")
                if any(a in mode.nodes for a in ancestors):
                    raise TAT_InternalError("a focus under another focus")
                above.update(ancestors)
        seen_before = set(agent.seen)
        self._index, self._above, self._agent = index, frozenset(above), agent
        try:
            node.print(0, out, mode, 0)
        finally:
            self._index = self._above = self._agent = None
            # also what a rendering that raised had added; in a fixed order
            self.conversation.seen_added(sorted(agent.seen - seen_before, key=lambda key: (key[0], key[1] or "")))
        return out.getvalue()

    def print(self, indent, out, mode, depth):
        """The root's three forms (PRINT.md §6): `Sessions:` over the list,
        the lone session alone — its own `print` drops the dash — or the
        empty forest's hint.  `Sessions:` carries no dash and opens no
        level; the hint, the root's one line under it, sits one level in."""
        if not self.sub_nodes:
            out.write(INDENT * indent + "Sessions:\n")
            out.write(INDENT * (indent + 1) + EMPTY_FOREST + "\n")
            return
        if len(self.sub_nodes) > 1:
            out.write(INDENT * indent + "Sessions:\n")
        for child, child_mode in self._children_to_print(mode, depth):
            child.print(indent, out, child_mode, depth + 1)

    # --- the walk (ARCHITECTURE §3.5): its entries, the trees, the import
    # graph, and `_evaluate` over the trees.  The graph is a function of
    # the forest, recomputed by every walk and every edit that reads it,
    # never stored; it may hold a cycle, a self-import included, since
    # `Theory.gen` judges nothing about what an item names, and every
    # reading of it is finite under cycles.

    async def _run(self, ev: Evaluation) -> EvaluationResult:
        """The evaluating walk `ev` describes, up to and including its
        destination, under the lock, already held.  Each tree stores and
        flushes at its end (`_handle_tree`), and the walk once more when it
        ends; under `blocking` the walk then waits, the lock kept, until
        every evaluation job running on a node it passed has ended
        (CONSTRUCT_INTERACTION §5).  A `TAT_Error` escaping the walk comes
        from a node class's code, `InvalidField` from `check_fields` aside,
        and is its class's bug, so that none is rendered to the agent;
        anything else passes as it is (EXCEPTIONS.md §1)."""
        assert self.lock.locked(), "a walk runs under the forest lock"
        destination = ev.destination
        assert destination is not None, "an evaluating walk has a destination"
        log = self.conversation.log.evaluation
        log.walk_started(destination=self.full_id(destination), beginning_only=ev.beginning_only,
                         ignore_error=ev.ignore_error, checks=ev.checks)
        started = time.monotonic()
        try:
            r = await self._evaluate(ev, Evaluating())
        except TAT_Error as e:
            raise TAT_InternalError("a node class raised a TAT_Error in the walk") from e
        self._store_written(ev)
        await ev.flush(self.conversation)
        ev.stopped_at = r.stopped_at
        log.walk_ended(outcome="continue" if r.stopped_at is None else self.full_id(r.stopped_at),
                       slots_released=ev.releases, duration=time.monotonic() - started)
        if ev.checks == "blocking":
            running = [job for node in ev.passed
                       if (job := node.evaluation_job()) is not None and job.outcome is RUNNING]
            await asyncio.gather(*(job.wait_ended() for job in running))
        return r

    def _invalidate_from(self, position: Location, ev: Evaluation) -> None:
        """Invalidate from `position` to the end of its tree (ARCHITECTURE
        §3.4, §3.5): the siblings from that index, each whole, then the
        parent's ending, then the parent's later siblings, and so on up to
        the tree's `end`; the index after the last child is the parent's
        ending.  Nothing under a `Session` or the root, where sibling trees
        are independent — what an edit there disturbed is
        `_invalidate_changed_trees`'.  Runs and awaits nothing."""
        parent, index = position.parent, position.index
        while isinstance(parent, StdBlock):
            for child in parent.sub_nodes[index:]:
                child._invalidate(ev)
            parent._set_ending(ev, NOT_EVALUATED, None)
            index, parent = parent.index_of() + 1, parent.parent

    def trees(self) -> list[Theory]:
        """The trees in tree order: the `Theory` nodes under the `Session`
        nodes under the root, selected by class at both levels — a root
        holding something else, as a test double's does, holds no tree."""
        return [t for s in self.sub_nodes if isinstance(s, Session)
                for t in s.sub_nodes if isinstance(t, Theory)]

    def _tree_of(self, node: Node) -> Node:
        """The child of an `Unchained_Node` above `node`, or `node` itself:
        the outermost of `node` and its ancestors in its tree."""
        *_, tree = (node, *node._ancestors_in_tree())
        return tree

    def cannot_place(self, cls: type[Node], parent: NonLeaf_Node) -> str | None:
        """The forest's shape, at the edit (MODULE_STRUCTURE §4.2): the remedy
        when a node of class `cls` cannot stand under `parent` — any class
        but `Session` and `Theory` under the root or a `Session`, which no
        evaluation reaches —, or None.  A `Session` and a `Theory` check
        their own parent in `gen` and `on_moving`."""
        if isinstance(parent, Unchained_Node) and not issubclass(cls, (Session, Theory)):
            return "Put it in a theory."
        return None

    def _trees_under(self, node: Node) -> list[Theory]:
        """The trees a destination stands for (ARCHITECTURE §3.5): every
        tree for the root, every tree under a `Session`, else the tree
        containing the node."""
        if node is self:
            return self.trees()
        if isinstance(node, Session):
            return [t for t in node.sub_nodes if isinstance(t, Theory)]
        tree = self._tree_of(node)
        assert isinstance(tree, Theory), "a node outside every tree"
        return [tree]

    def _name_table(self) -> dict[str, Theory]:
        return {t.qualified_name(): t for t in self.trees()}

    @staticmethod
    def _import_of(tree: Theory, item: str, table: dict[str, Theory]) -> Theory | None:
        """The forest tree an `imports` item names, or None when the item is
        external: a dotted item as written, a bare one under the tree's own
        `Session`.  This agrees with `Resources.theory_name`: on a dotted
        item it is the same rule; on a bare item the two differ exactly
        when the name is global, and then both answer no tree — no tree
        bears a global name (`ReservedTheoryName`), and every qualified name
        carries a dot."""
        return table.get(item if "." in item else f"{tree.session().name}.{item}")

    def _resolved_imports(self, tree: Theory,
                          table: dict[str, Theory] | None = None) -> list[Theory]:
        """The forest trees among `tree`'s `imports`, in the items' order as
        the agent wrote them, each at its first occurrence."""
        if table is None:
            table = self._name_table()
        out: list[Theory] = []
        for item in tree.imports:
            target = self._import_of(tree, item, table)
            if target is not None and target not in out:
                out.append(target)
        return out

    def _importers(self, tree: Theory) -> list[Theory]:
        """The trees whose resolved imports contain `tree`, in tree order —
        `tree` itself when it imports itself."""
        table = self._name_table()
        return [t for t in self.trees() if tree in self._resolved_imports(t, table)]

    def _closure(self, trees: Sequence[Theory]) -> list[Theory]:
        """The least set containing `trees` and closed under resolved
        imports, in tree order."""
        table = self._name_table()
        closed: set[Theory] = set()
        pending = list(trees)
        while pending:
            tree = pending.pop()
            if tree not in closed:
                closed.add(tree)
                pending.extend(self._resolved_imports(tree, table))
        return [t for t in self.trees() if t in closed]

    def _order_violation(self, node: Node) -> tuple[str, Theory] | None:
        """The order constraint (ARCHITECTURE §3.3): the first `imports`
        item, as the agent wrote it, whose forest tree does not lie strictly
        earlier in tree order — placed after the tree, or the tree itself —
        with that tree; or None.  Total on nodes, None off a `Theory`, so
        the renderer may ask it of any `stopped_at` and compose
        RENDER_BASELINES §3's sentence from the answer.  No edit refuses the
        state; the check runs before every run of the tree, so a repairing
        `move` clears it by itself."""
        if not isinstance(node, Theory):
            return None
        misplaced = self._misplaced_imports(node)
        return misplaced[0] if misplaced else None

    def _misplaced_imports(self, tree: Theory, table: dict[str, Theory] | None = None
                           ) -> list[tuple[str, Theory]]:
        """The order constraint's position test, which the walk and the
        compile share (COMPILATION.md §2): the `imports` items of `tree`
        whose forest tree does not lie strictly earlier in tree order, each
        with that tree, in the items' order."""
        trees = self.trees()
        if table is None:
            table = {t.qualified_name(): t for t in trees}
        position = trees.index(tree)
        out: list[tuple[str, Theory]] = []
        for item in tree.imports:
            target = self._import_of(tree, item, table)
            if target is not None and trees.index(target) >= position:
                out.append((item, target))
        return out

    async def _evaluate_tree(self, ev: Evaluation, tree: Node) -> Node | None:
        """The run of one tree and its one `_invalidate_from`
        (MODULE_STRUCTURE §4.1): after the stop the run ended at — after the
        destination instead when that stop is a nesting node above it whose
        beginning failed; else after the destination, when it lies in the
        tree; not at all for a tree run to its own `end`.  Returns the
        stop."""
        destination = ev.destination
        assert destination is not None                    # an evaluating walk has one (`_run`)
        stop = (await tree._evaluate(ev, Evaluating())).stopped_at
        after = destination if stop is None or ev.ends_under(stop) else stop
        if self._tree_of(after) is tree:
            if ev.beginning_only and after is destination:
                assert isinstance(after, NonLeaf_Node)
                self._invalidate_from(Location(after, 0), ev)
            else:
                assert after.parent is not None           # a node of a tree
                self._invalidate_from(Location(after.parent, after.index_of() + 1), ev)
        return stop

    async def _handle_tree(self, ev: Evaluation, tree: Theory) -> Node | None:
        """One tree of an evaluating walk, and its stop, if any, by the
        first case that applies: the order constraint's stop, the stop
        crossing an import dependency, the run (MODULE_STRUCTURE §4.1;
        ARCHITECTURE §3.3).  Under either stop the tree is not run but
        invalidated whole.  The walk's store and flush at the tree's end
        are here, so a slot released for one tree is gone before a later
        tree of the walk could write it."""
        if self._order_violation(tree) is not None:
            tree._invalidate(ev)
            stop: Node | None = tree                      # reported whatever ignore_error says
            reason = "order_constraint"
        else:
            # both operations: after a failed header the ending is ready with no theory value
            missing = next((i for i in self._resolved_imports(tree)
                            if not i._operations_ready()), None)
            if missing is not None:
                tree._invalidate(ev)
                stop = None if ev.ignore_error else missing
                reason = "import_without_theory"
            else:
                stop = await self._evaluate_tree(ev, tree)
                reason = "command_failed"         # any obstacle's, the placement check's and the field check's refusals included
        if stop is not None:                              # the one place a stop is recorded (LOGGING.md §4)
            self.conversation.log.evaluation.stopped(
                node=self.full_id(stop), reason=reason,
                tree=self.full_id(tree) if reason == "import_without_theory" else None)
        self._store_written(ev)
        await ev.flush(self.conversation)
        return stop

    async def _evaluate(self, ev, mode):
        """The forest's part of the recursion (ARCHITECTURE §3.5), which
        works on the trees directly: the closure of the trees the
        destination stands for, in tree order, each by `_handle_tree` — a
        tree reaching the second case there has every resolved import
        earlier in tree order and already handled, so its statuses are
        current.  The result names the first stop in tree order
        (MCP_SPECIFICATION §4)."""
        assert ev.destination is not None                 # an evaluating walk has one (`_run`)
        stopped_at: Node | None = None
        for tree in self._closure(self._trees_under(ev.destination)):
            stop = await self._handle_tree(ev, tree)
            if stopped_at is None:
                stopped_at = stop
        return EvaluationResult(stopped_at, None)

    # --- what an edit compares (ARCHITECTURE §3.4)

    def _record(self) -> Tree_Records:
        """Every tree's `TreeRecord`, by identity."""
        table = self._name_table()
        return {t.identity: TreeRecord(t.qualified_name(),
                                       frozenset(self._resolved_imports(t, table)))
                for t in self.trees()}

    def _invalidate_changed_trees(self, ev: Evaluation, before: Tree_Records
                                  ) -> tuple[list[Theory], list[str]]:
        """Inside an edit's commit, against the record taken at its start:
        every tree present in both whose record changed — its `Session`
        renamed, itself renamed, moved into another `Session`, a tree it
        imports vanished, appeared or replaced by an `amend`, or a name it
        imports now naming another tree — is invalidated whole, its ending
        then carrying the rule of `Theory._set_ending` onward.  Returns
        those trees, for the edit's `committed` record, and every qualified
        name present before and absent after, sorted, which the edit
        removes from the ML theory table after its commit
        (EVALUATOR_DESIGN §3)."""
        after = self._record()
        changed = [t for t in self.trees()
                   if t.identity in before and before[t.identity] != after[t.identity]]
        for tree in changed:
            tree._invalidate(ev)
        kept = {record.qualified_name for record in after.values()}
        vanished = sorted(record.qualified_name for record in before.values()
                          if record.qualified_name not in kept)
        return changed, vanished


# ---------------------------------------------------------------------------
# The framework's own node classes (node_classes/SESSION_AND_THEORY.md): the
# two that carry the forest's structure — a `Session` groups trees, a
# `Theory` roots one — which is why they live here and not in `builtins.py`
# (the plan's §6).  `plugin.load` registers them before any package
# (PLUGIN_SYSTEM §1).

def _parent_id(config: NodeConfig) -> str:
    """The parent's full id, for a `Bad<Class>NodeParent` (RENDER_BASELINES
    §2); a parent still under construction in the same call has one too."""
    return config.parent.forest().full_id(config.parent)


# The two names that become path elements — `<session>/<short name>.thy`,
# and every import through `Path.explode` — and so take no prime, which
# Isabelle refuses in a path element (Pure/General/path.ML, `illegal_char`).
# A theory short name is an Isabelle identifier without the prime: no
# hyphen, no dot; a trailing underscore, legal here, is the framework's
# name grammar to refuse, with the rendering that says so.  A session name
# is the same with interior hyphens (`HOL-Library`), not ending in a hyphen
# or an underscore: strictly narrower than the framework's grammar, whose
# rendering therefore never fires for a `Session`.
_THEORY_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_SESSION_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")


def is_valid_session_name(name: str) -> bool:
    return bool(_SESSION_NAME.fullmatch(name)) and not name.endswith(("-", "_"))


# A `Session`'s folder, `Session.folder()` under the working directory: a
# theory's header is evaluated under it.  `session_folder_refusal` answers
# what holds a folder's place that cannot be one, and each caller builds
# its own sentence from it: `make_session_folder` and the compile's check
# of `theories` (COMPILATION.md §7).

def session_folder_refusal(working_directory: Path, folder: Path
                           ) -> Literal["a symbolic link", "not a directory"] | None:
    """What the path is, when it cannot be a folder; None when it is a
    directory or absent."""
    try:
        mode = os.lstat(working_directory / folder).st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        return "a symbolic link"
    if not stat.S_ISDIR(mode):
        return "not a directory"
    return None


def make_session_folder(working_directory: Path, folder: Path) -> str | None:
    """Make a `Session`'s folder when it is absent.  Answers None, or the
    reason it cannot be made: what `session_folder_refusal` finds there, or
    the system's."""
    kind = session_folder_refusal(working_directory, folder)
    if kind is not None:
        return f"{folder}/ is {kind}; a session's folder must be a directory or absent"
    try:
        (working_directory / folder).mkdir(exist_ok=True)
    except OSError as e:
        return f"{folder}/ cannot be made: {e.strerror}"
    return None


class CannotUseWorkingDirectory(TAT_StartupError):
    """A `Session`'s folder cannot be made when a theory of it begins
    (MODULE_STRUCTURE §4.1): the working directory's structure is TAT's
    alone, nothing an agent can do repairs it, and the conversation ends."""


def is_theory_name_item(item: str) -> bool:
    """An item of `imports` (SESSION_AND_THEORY §2): `<short name>` or
    `<session>.<short name>`, each half in the session name's grammar so
    that the AFP's hyphenated theory names (`AList-Utils`) can be imported;
    no quotes, no path, no `.thy`.  Isabelle's two steps in Isabelle's
    order — the `.thy` suffix refused on the whole item before the halves
    are read (`Thy_Header.import_name`, Pure/Thy/thy_header.ML:141-144),
    since `thy` is itself a legal half — so that on this domain
    `Thy_Header.import_name` is the identity and the forest's reading of
    an item (`Forest._import_of`) agrees with Isabelle's."""
    if item.endswith(".thy"):
        return False
    halves = item.split(".")
    return len(halves) <= 2 and all(is_valid_session_name(half) for half in halves)


class Session_Option(TypedDict):
    name: str
    value: str


def _option_value(option: Session_Option) -> str:
    """An option's value as Isabelle is to read it: what the agent
    supplied, less the double quotes it may have come in
    (SESSION_AND_THEORY §1).  The one reading: creation's check sends it,
    and the ROOT carries it."""
    value = option["value"]
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    return value


class Session_RawAST(TypedDict):
    kind: Literal["session"]
    name: str
    parent_session: str
    options: NotRequired[list[Session_Option]]
    description: NotRequired[str]


THEORIES = Path("theories")     # where a compile writes, under the working directory (COMPILATION.md §2)


class Session(Unchained_Node):
    """One Isabelle session under construction (SESSION_AND_THEORY §1): the
    ROOT entry's fields, and the trees under it.  It runs no Isabelle
    commands and is not on the evaluation path — the forest works on the
    trees directly, so a walk reaching a `Session` is a framework bug (the
    plan's §6)."""

    construct_schema = {
        "type": "object",
        "description": "Isabelle session",
        "properties": {
            "kind": {"const": "session"},
            "name": {"type": "string"},
            "parent_session": {"type": "string"},
            "options": {"type": "array", "items": {"$ref": "#/$defs/Session_Option"},
                        "description": "Session options, as in a ROOT entry"},
            "description": {"type": "string"},
            "children": {"type": "array", "items": {"$ref": "#/$defs/Theory"},
                         "description": "The session's theories"},
        },
        "required": ["kind", "name", "parent_session"],
        "additionalProperties": False,
        "$defs": {
            "Session_Option": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "value": {"type": "string"}},
                "required": ["name", "value"],
                "additionalProperties": False,
            },
        },
    }
    argument_schema = Session_RawAST
    output_omissible = input_omissible = True
    drop_priority = 1                   # after `Section`, before `Theory` (MCP_SPECIFICATION §2.1)
    # Names compared without regard to case (SESSION_AND_THEORY §1), the
    # refusal the id component's: on a file system that does not
    # distinguish case, two such sessions would share one folder.
    namespace = Namespace("session names",
                          lambda name, holder: DuplicateName(f"session_{name}", holder))

    name: str                           # the Isabelle session name
    parent_session: str
    options: list[Session_Option]
    description: str

    def __init__(self, parent, state, name: str, parent_session: str,
                 options: list[Session_Option], description: str):
        super().__init__(parent, state)
        self.name = name
        self.parent_session = parent_session
        self.options = options
        self.description = description

    @classmethod
    async def gen(cls, config, raw: Session_RawAST):
        if not isinstance(config.parent, Forest):
            raise BadSessionNodeParent(raw["kind"], _parent_id(config))
        name = raw["name"]
        if not is_valid_session_name(name):
            raise InvalidName(name, "session name")
        if name.upper() == "ROOT":          # the session's folder would be the ROOT file's path
            raise ReservedSessionName(name)
        if not raw["parent_session"]:
            raise InvalidField("parent_session", "must not be empty")
        options = raw.get("options", [])
        seen: set[str] = set()
        for i, option in enumerate(options):
            for field in ("name", "value"):
                if not option[field]:
                    raise InvalidField(f"options[{i}].{field}", "must not be empty")
            if option["name"] in seen:
                raise InvalidField(f"options[{i}].name",
                                   f"sets the option `{option['name']}` a second time")
            seen.add(option["name"])
        # What only Isabelle can say, in one round trip that answers the
        # first defect, after every check that costs none: the name
        # reserved, the name one the Isabelle session layout knows, an
        # option refused, the parent unknown.  The parent is judged last
        # (SESSION_AND_THEORY §1), and Isabelle is not asked about it in
        # two cases: a session the call keeps in the forest or adds before
        # this one bears its name; or it is the session's own name, so
        # that "must not name the session itself", below, is not hidden
        # behind "must name an existing session".
        parent_session = raw["parent_session"]
        sessions = [s for s in config.siblings() if isinstance(s, Session)]
        settled = parent_session == name or any(s.name == parent_session for s in sessions)
        match await isabelle_driver.check_session(
                config.parent.conversation, name, None if settled else parent_session,
                [(option["name"], _option_value(option)) for option in options]):
            case isabelle_driver.Name_Reserved():
                raise ReservedSessionName(name)
            case isabelle_driver.Name_Known():
                raise InvalidField(
                    "name", f"must not be the name of an existing Isabelle session; `{name}` is one")
            case isabelle_driver.Option_Refused(i, message):
                raise InvalidField(f"options[{i}]",                 # one line: the agent's sentence is one
                                   f"is not accepted by Isabelle: {' '.join(message.splitlines())}")
            case isabelle_driver.Parent_Unknown():
                raise InvalidField("parent_session",
                                   f"must name an existing session; `{parent_session}` is not one")
            case isabelle_driver.Session_Ok():
                pass
        if parent_session == name:
            raise InvalidField("parent_session", "must not name the session itself")
        return cls(config.parent, config.state, name, parent_session,
                   list(options), raw.get("description", ""))

    def on_moving(self, new_location):
        if not isinstance(new_location.parent, Forest):
            raise BadSessionNodeParent(self.kind, self.forest().full_id(new_location.parent))

    def folder(self) -> Path:
        """The session's folder, relative to the working directory: its
        name (COMPILATION.md §2).  The one place that says so — its trees'
        files, the folder made for them and the ROOT's `in` path follow."""
        return Path(self.name)

    def to_store(self, rows):
        rows.put("name", self.name)
        rows.put("parent_session", self.parent_session)
        rows.put("options", self.options)
        rows.put("description", self.description)

    @classmethod
    def from_store(cls, config, rows):
        return cls(config.parent, config.state, rows.get("name"), rows.get("parent_session"),
                   rows.get("options"), rows.get("description"))

    shows_every_field = True                # SESSION_AND_THEORY §4: at a quickview's focus too
    children_header = "theories"            # SESSION_AND_THEORY §4

    def print_fields(self, indent, out, mode, depth):
        """SESSION_AND_THEORY §4: `parent_session`, `options` when there are
        any and `description` when there is one; every line keyed."""
        emit_lines(indent, out, "\n".join([
            f"parent_session: {self.parent_session}",
            *(["options: " + ", ".join(f"{o['name']} = {o['value']}" for o in self.options)] if self.options else []),
            *([with_message("description:", self.description)] if self.description else [])]))
        return True

    async def _evaluate(self, ev, mode):
        raise TAT_InternalError(
            "a walk reached a Session: evaluation is transparent to the Session layer")


class Theory_RawAST(TypedDict):
    kind: Literal["theory"]
    name: str
    imports: Annotated[list[str], NON_EMPTY]
    description: NotRequired[str]


THEORY_CHILDREN_HEADER = "declarations"     # `Theory`'s children header (SESSION_AND_THEORY §4), `Section`'s too


class Theory(StdBlock):
    """The root of every tree (SESSION_AND_THEORY §2): the header, the
    imports and the `end`.  Its beginning runs the header through the
    framework's `begin_theory`, from a fresh toplevel state — its input
    slot `state` is written by nobody; its ending runs `end` into a
    resulting slot of its own, which nothing reads, and puts the theory
    value into the theory table (the plan's §6).  The ML half is
    `TAT_Common_Nodes.ML`'s `Theory` section."""

    construct_schema = {
        "type": "object",
        "properties": {
            "kind": {"const": "theory"},
            "name": {"type": "string", "description": "The theory's short name"},
            "imports": {"type": "array", "items": {"type": "string"}, "minItems": 1,
                        "description": "Theories to import"},
            "description": {"type": "string", "description": "A summary of the theory, in English"},
            "children": {"type": "array", "items": {"$ref": "#/$defs/Construct"},
                         "description": "The theory's declarations"},
        },
        "required": ["kind", "name", "imports"],
        "additionalProperties": False,
    }
    argument_schema = Theory_RawAST
    output_omissible = input_omissible = True
    drop_priority = 2
    namespace = Namespace("theory short names", DuplicateTheoryShortName)

    name: str                           # the short name; the qualified name is computed
    imports: list[str]
    description: str                    # as written, empty by default (SESSION_AND_THEORY §2)
    import_sessions: list[str]          # recorded when the header runs: the session of each
                                        # import, which the ROOT's `sessions` clause is written
                                        # from (COMPILATION.md §2); stored
    keywords: frozenset[str] | None     # recorded when the header runs: the words of the theory's
                                        # keyword table that are identifiers, in the `\<name>`
                                        # spelling, which `print_name` quotes (SESSION_AND_THEORY
                                        # §2); None until a run records it; stored
    _state_after_ending: Isar_State_Slot    # the resulting slot: owned, since no successor's
                                            # input is (`Unchained_Node`); nothing reads it

    def __init__(self, parent, state, name: str, imports: list[str], description: str = ""):
        super().__init__(parent, state)
        self.name = name
        self.imports = imports
        self.description = description
        self.import_sessions = []
        self.keywords = None
        self._state_after_ending = Isar_State_Slot.assign(state.conversation)

    @classmethod
    async def gen(cls, config, raw: Theory_RawAST):
        if not isinstance(config.parent, Session):
            raise BadTheoryNodeParent(raw["kind"], _parent_id(config))
        name = raw["name"]
        if not _THEORY_NAME.fullmatch(name):
            raise InvalidName(name, "theory name")
        # The Isabelle half of the short-name check; the forest half is the
        # framework's, through `namespace` (the plan's §3).
        conversation = config.parent.forest().conversation
        match await isabelle_driver.check_new_theory_short_name(conversation, name):
            case isabelle_driver.Taken(holder):
                raise DuplicateTheoryShortName(name, holder)
            case isabelle_driver.Reserved():
                raise ReservedTheoryName(name)
            case isabelle_driver.Free():
                pass
        # The item's shape only; whether it names anything is
        # `begin_theory`'s report at evaluation (SESSION_AND_THEORY §2).
        for i, item in enumerate(raw["imports"]):
            if not item:
                raise InvalidField(f"imports[{i}]", "must not be empty")
            if not is_theory_name_item(item):
                raise InvalidField(f"imports[{i}]",
                                   "must be a theory name without quotes; a path is not allowed")
        return cls(config.parent, config.state, name, list(raw["imports"]), raw.get("description", ""))

    def on_moving(self, new_location):
        if not isinstance(new_location.parent, Session):
            raise BadTheoryNodeParent(self.kind, self.forest().full_id(new_location.parent))

    def to_store(self, rows):
        rows.put("name", self.name)
        rows.put("imports", self.imports)
        rows.put("description", self.description)
        rows.put("import_sessions", self.import_sessions)
        if self.keywords is not None:              # not yet recorded: no row (COMPILATION.md §4)
            rows.put("keywords", sorted(self.keywords))

    @classmethod
    def from_store(cls, config, rows):
        # a missing row reads as empty, `keywords` as None (COMPILATION.md §4, "Storage")
        node = cls(config.parent, config.state, rows.get("name"), rows.get("imports"),
                   rows.fields().get("description", ""))
        node.import_sessions = rows.fields().get("import_sessions", [])
        keywords = rows.fields().get("keywords")
        node.keywords = frozenset(keywords) if keywords is not None else None
        return node

    def resulting_state(self):
        return self._state_after_ending

    def _states_inside(self, out=None):
        out = super()._states_inside(out)
        out.append(self._state_after_ending)
        return out

    def session(self) -> Session:
        assert isinstance(self.parent, Session)     # gen and on_moving admit no other parent
        return self.parent

    def qualified_name(self) -> str:
        """`<Session name>.<short name>`, computed, never stored: the key of
        the ML theory table (EVALUATOR_DESIGN §7)."""
        return f"{self.session().name}.{self.name}"

    def file_path(self) -> Path:
        """The tree's file, `<Session name>/<short name>.thy`, relative to
        the working directory (COMPILATION.md §2): what a compile writes,
        and its folder the `master_dir` the header is evaluated under."""
        return self.session().folder() / f"{self.name}.thy"

    def header(self) -> str:
        """The `theory … begin` span, as the tree's file will open — the one
        text its evaluation runs and its emission writes: the name and every
        import a string token, so a keyword or a hyphenated name is one
        token to whoever reads the file (SESSION_AND_THEORY §2); after the
        agent's, on a theory none of whose imports resolves to a theory of
        the forest, the imports the loaded plugins declare."""
        forest = self.forest()
        items = list(self.imports)
        if not forest._resolved_imports(self):
            items += [item for item in forest.imports if item not in items]
        imports = " ".join(string_token(item) for item in items)
        return f"theory {string_token(self.name)}\n  imports {imports}\nbegin"

    def emit_beginning(self, indent, out):
        """A non-empty `description` as a `text ‹…›` block, then the header,
        the one the beginning runs (SESSION_AND_THEORY §2)."""
        if self.description:
            emit_lines(indent, out, f"text {document_cartouche(self.description, lists=True)}")
        emit_lines(indent, out, self.header())
        return indent

    def emit_ending(self, indent, out):
        emit_lines(indent, out, "end")
        return indent

    def can_emit(self):
        """The framework's default and `keywords` known: a tree whose keyword
        table was never recorded is not written (SESSION_AND_THEORY §2;
        COMPILATION.md §4)."""
        return super().can_emit() and self.keywords is not None

    def print_name(self, text: str | IsaTerm) -> str:
        """A piece of Isabelle text as the tree's file writes it
        (SESSION_AND_THEORY §2): bare, in the `unicode` spelling, when its
        `ascii` is an identifier not among the theory's `keywords` (none
        known while they are None), else through the always-quoted writer,
        which translates the formal comments inside it (COMPILATION.md §3);
        a `str` is the text's `ascii`.  An identifier holds no comment
        symbol and no cartouche mark."""
        if isinstance(text, str):
            text = IsaTerm.from_isabelle(text)
        return text.unicode if is_identifier(text.ascii) and text.ascii not in (self.keywords or ()) \
            else _always_quoted(text)

    def _set_ending(self, ev, new, duration):
        """ARCHITECTURE §3.4's rule, a property of the stored status: whenever
        a stored `Ready` ending is replaced by a value that is not a `Ready`,
        the tree's direct importers are invalidated whole under the same
        `Evaluation`, each ending so moved firing the same rule for its own
        importers.  The assignment comes first, so within one cascade no
        ending leaves `Ready` twice, cycles included: a tree importing
        itself re-enters its own invalidation, and the inner call finds the
        ending already `not_evaluated`."""
        old = self._last_evaluation_statuses[1]
        super()._set_ending(ev, new, duration)
        if isinstance(old, Ready) and not isinstance(new, Ready):
            for importer in self.forest()._importers(self):
                importer._invalidate(ev)

    shows_every_field = True                # SESSION_AND_THEORY §4: at a quickview's focus too
    children_header = THEORY_CHILDREN_HEADER    # SESSION_AND_THEORY §4

    def print_fields(self, indent, out, mode, depth):
        """SESSION_AND_THEORY §4: `description` when there is one and
        `imports`, every line keyed.  The operations' messages are the
        framework's (PRINT.md §3)."""
        emit_lines(indent, out, "\n".join([
            *([with_message("description:", self.description)] if self.description else []),
            f"imports: {' '.join(self.imports)}"]))
        return True

    # The two callbacks are `TAT_Common_Nodes.ML`'s; each answers the
    # operation's errors, empty when it passed (ARCHITECTURE §6.2) — the
    # beginning's also the session of each import and the theory's
    # keywords, recorded when it passed — and whatever it lets escape is a
    # bug (`isabelle_driver.call`).  The status the run leaves carries the
    # errors (COMPILATION.md §4); a rendering inside the call — a `recall`
    # takes no lock — reads the previous run's.

    def _beginning_opr_call(self):
        session = self.session()
        conversation = self.forest().conversation
        # The session's folder, before the header runs: AoA's proof store
        # beside the tree's file needs a directory to be written in.
        reason = make_session_folder(conversation.working_directory, session.folder())
        if reason is not None:
            raise CannotUseWorkingDirectory(
                f"TAT cannot use {conversation.working_directory} as its working directory:"
                f" {reason}")
        return Operation_Call(
            "TAT.Theory.begin",
            (self._state_after_beginning().to_msgpack(),
             (session.name,
              str(conversation.working_directory / self.file_path().parent),   # the `master_dir`
              self.header())))

    def _beginning_opr_answer(self, answer):
        errors, import_sessions, keywords = answer
        if not errors:                                      # stored with the status this run leaves
            self.import_sessions = import_sessions
            self.keywords = frozenset(keywords)
        return status_of_errors(errors)

    def _ending_opr_call(self):
        return Operation_Call(
            "TAT.Theory.end",
            (self._state_before_ending.to_msgpack(), self._state_after_ending.to_msgpack()))


def status_of_errors(errors: list[str]) -> Ready | CannotEvaluate:
    """The status a callback's answer leaves (ARCHITECTURE §6.2): the
    errors it reported, in Isabelle's spelling, or a clean `Ready`."""
    if errors:
        return CannotEvaluate(tuple(IsaTerm.from_isabelle(e) for e in errors))
    return READY_CLEAN


FRAMEWORK_NODE_CLASSES: list[type[Node]] = [Session, Theory]
