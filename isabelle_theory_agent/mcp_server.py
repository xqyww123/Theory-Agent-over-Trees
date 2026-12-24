"""The Streamable HTTP MCP server (MODULE_STRUCTURE §4.6): the endpoint
`http://127.0.0.1:<port>/mcp` and the path `/hook` the conversation's
hooks post to (CLIENT_HOOKS.md); the tool
boundary of EXCEPTIONS.md §1; the conversation's ending, `Ending`; one
subclass of the server per agent client (CONSTRUCT_INTERACTION §8),
which names the calling agent and judges the hooks.

TAT's own transport code, on the Python `mcp` SDK's low-level server and
session manager and on uvicorn.  Two lessons from AoA's server
(`contrib/Isa-Mini/IsaMini/AoA/mcp_http_server.py`): the session
manager's lifetime stays inside one asyncio task, and the port is bound
before anything is announced, never waited for.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import shutil
import socket
import stat
import sys
import time
from collections import deque
from collections.abc import Callable, Coroutine, Iterable, Iterator, Mapping
from contextlib import AsyncExitStack, contextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, ClassVar, Literal, NamedTuple, NoReturn, TypeVar

import anyio
import anyio.lowlevel
import starlette.requests
import uvicorn
from mcp import types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecurityMiddleware, TransportSecuritySettings

from .compile import _create, _is_folder
from .exceptions import (
    TAT_DisasterError, TAT_Error, TAT_InternalError, TAT_Interrupt, TAT_MajorError, TAT_StartupError)
from .guard import ALLOW, CLIENT_FILE_NAMES, CLIENT_FOLDER_NAMES
from .jobs import Agent, Key, blocked_reason, call_seen, deliver, standing, standings, waiting
from .log import Judged, Learned_From, Log, current_agent, current_call
from .model import CannotUseWorkingDirectory, Forest, JSON_Schema
from .plugin import Guidance, given_later_only

HOST = "127.0.0.1"
PATH = "/mcp"
HOOK = "/hook"
SERVER_NAME = "TAT"                     # the client's name for TAT's server entry (CONSTRUCT_INTERACTION §8)
TOOL_NAMESPACE = f"mcp__{SERVER_NAME}"  # the namespace of TAT's tools as Codex names it
TOOL_PREFIX = TOOL_NAMESPACE + "__"     # a TAT tool's name as the client sees it
# Codex's bound on a tool schema's bytes, the tool direct or nested in
# `exec`; generous beside `edit`'s (CLIENT_HOOKS.md §3)
CODEX_SCHEMA_MAX_BYTES = 1_000_000
# Claude Code's limit on a tool's successful result, in UTF-16 code units (CLIENT_HOOKS.md §2)
CLAUDE_CODE_RESULT_MAX_UNITS = 128_000
# Claude Code cuts an error result longer than this, its trailing white space removed (CLIENT_HOOKS.md §2)
CLAUDE_CODE_ERROR_MAX_UNITS = 11_024
# the `output_token_limit` TAT sets for each of its tools on Codex, in estimated tokens (CLIENT_HOOKS.md §3)
CODEX_OUTPUT_TOKEN_LIMIT = 32_000
TOOL_TIMEOUT_SECONDS = 12 * 3600
CODEX_RESULT_BUDGET = -(-6 * CODEX_OUTPUT_TOKEN_LIMIT // 5)
RESULT_RESERVE = 4096             # bytes for messages and the evaluation trailer


def _estimated_tokens(text: str) -> int:
    """The text's estimated tokens as Codex counts them: a quarter of its
    UTF-8 bytes, rounded up."""
    return -(-len(text.encode(errors="surrogatepass")) // 4)


def _codex_header_tokens(duration: float) -> int:
    return _estimated_tokens(f"Wall time: {duration:.4f} seconds\nOutput:")


# A call no `PreToolUse` announced (CONSTRUCT_INTERACTION §8): the client's
# hooks do not reach TAT; the `unannounced` record's message, never shown.
UNANNOUNCED = ("This call was not announced by the client's hooks, so TAT cannot tell which agent "
               "is calling.")


def second_announcement(tool_use_id: str) -> str:
    """The message of the bug a `tool_use_id` announced again before its
    call arrived is: the ids are unique by the clients' measured behaviour,
    so a repeat breaks TAT's premise about the client's hooks."""
    return (f"TAT received a second announcement of the call {tool_use_id} before that call arrived; "
            "the client's hooks cannot be trusted.")


# Claude Code's transcripts (CONSTRUCT_INTERACTION §8, CLIENT_HOOKS.md §2): the
# refusal of an agent whose transcript TAT does not find, and the two checks'
# messages, each the launcher prints.
SAVES_NO_TRANSCRIPT = ("TAT cannot serve this client: Claude Code saves no transcript of the conversation. "
                       "Start it without --no-session-persistence.")
SAVES_NO_TRANSCRIPT_REASON = "Claude Code saves no transcript"       # RENDER_BASELINES §4's fourth line


def boundary_before_announcement(identity: str) -> str:
    return (f"TAT found a compaction of agent {identity} recorded after a result it had already "
            "rendered for that agent; its reading of Claude Code's transcripts cannot be trusted.")


def post_compact_without_boundary(wait: float) -> str:
    return ("TAT received a PostCompact hook but found no compaction boundary in its session's transcripts within "
            f"{wait:g} seconds; its reading of Claude Code's transcripts cannot be trusted.")


AGENTS = "TAT.agents"                   # the agent directory (ARCHITECTURE §1)
DOT_TAT = ".tat"                        # the logs and the hooks' scripts (LOGGING.md §2, CLIENT_HOOKS.md §1)
HOOK_TIMEOUT = 10                       # seconds a client gives a hook
RESOLV_CONF = "/etc/resolv.conf"
# the system directories Codex's `:minimal` reads (CLIENT_HOOKS.md §5)
MINIMAL = ("/bin", "/sbin", "/usr", "/etc", "/lib", "/lib64", "/nix/store", "/run/current-system/sw")
SANDBOX_STATE = "codex/sandbox-state-meta"      # the capability, and the `_meta` key it brings (§5)
# Codex's `SessionStart` sources that replace a thread's context, `startup` (a new thread) not among them (§1)
CONTEXT_REPLACED = "resume|clear|compact|fork"


def agent_directory(working_directory: Path) -> Path:
    """The agent directory's canonical path, symbolic links resolved: the
    client's working directory, and on Codex its trust key (CLIENT_HOOKS.md
    §3)."""
    return (working_directory / AGENTS).resolve()


def toml_string(value: str) -> str:
    """The TOML basic string for `value` (TOML 1.0): `"` and `\\` escaped,
    every control character and DEL as `\\uXXXX`."""
    def escaped(c: str) -> str:
        if c in '"\\':
            return "\\" + c
        return f"\\u{ord(c):04X}" if ord(c) < 0x20 or ord(c) == 0x7F else c
    return '"' + "".join(map(escaped, value)) + '"'


def resolver_entry(resolv_conf: str) -> str | None:
    """The real path of the resolver's file when it lies outside the
    `:minimal` directories — the one read entry Codex's profile adds, never
    the symbolic link — else None (CLIENT_HOOKS.md §5)."""
    real = os.path.realpath(resolv_conf)
    return None if any(Path(real).is_relative_to(root) for root in MINIMAL) else real


def sandbox_is_the_profile(policy: Any, working_directory: Path) -> bool:
    """Whether the sandbox policy a Codex call carries is the profile TAT
    configured, recognised by its `deny` entry on the working directory
    (CLIENT_HOOKS.md §5): another profile, a disabled sandbox, no policy or
    one of another shape is not."""
    try:
        return any(entry["access"] == "deny" and entry["path"]["type"] == "path"
                   and os.path.realpath(entry["path"]["path"]) == os.path.realpath(working_directory)
                   for entry in policy["permissionProfile"]["file_system"]["entries"])
    except (KeyError, TypeError):
        return False


def _reached(directory: Path, name: str, make: bool) -> Path:
    """The path of `name` below `directory`, reached through real folders
    only (CLIENT_HOOKS.md §5): whatever is not a folder on the way — a
    symbolic link included — is unlinked, never followed, and a folder then
    missing is made when `make`."""
    path = directory
    for folder in Path(name).parts[:-1]:
        path /= folder
        if not _is_folder(path):
            path.unlink(missing_ok=True)
            if make:
                path.mkdir()
    return path / Path(name).name


def _replaced(directory: Path, name: str, content: str | bytes, mode: int) -> None:
    """`content` as the file `name` below `directory`, which is made when
    absent: what stands at the name, a symbolic link or a file, is removed
    first, never written through; a directory at the name stays, and the
    write fails, as compile's does (COMPILATION.md §2)."""
    directory.mkdir(exist_ok=True)
    path = _reached(directory, name, make=True)
    path.unlink(missing_ok=True)
    _create(path, content, mode)


def _removed(directory: Path, name: str) -> None:
    """Whatever stands at `name` below `directory` removed: a symbolic link
    or a file unlinked, a folder removed whole, no link inside it
    followed; `directory` itself is followed, as `_replaced` follows it."""
    if not directory.is_dir():
        return
    path = _reached(directory, name, make=False)
    if _is_folder(path):
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


@contextmanager
def _writing(path: Path) -> Iterator[None]:
    """An `OSError` within made the `TAT_StartupError` of a path `configure`
    cannot write (MODULE_STRUCTURE §4.6)."""
    try:
        yield
    except OSError as e:
        raise TAT_StartupError(f"TAT cannot write {path}: {e.strerror}") from e


def _skill_files(directory: Path) -> Iterable[tuple[Path, os.stat_result]]:
    """Each regular file below a skill's directory, links followed, with
    what the file system says of it; an error is raised."""
    def refused(e: OSError) -> NoReturn:
        raise e
    for folder, folders, files in os.walk(directory, onerror=refused, followlinks=True):
        folders.sort()
        for file in sorted(files):
            status = (Path(folder) / file).stat()
            if stat.S_ISREG(status.st_mode):
                yield Path(folder) / file, status


class _App(Server):
    """The SDK's server, declaring the experimental capabilities the client
    subclass states (CLIENT_HOOKS.md §5) wherever the SDK builds its
    capabilities: the `initialize` result and the `server/discover`
    answer."""

    def __init__(self, experimental: dict[str, dict[str, Any]], **handlers: Any):
        super().__init__(SERVER_NAME, **handlers)
        self._experimental = experimental

    def get_capabilities(self, notification_options: Any = None,
                         experimental_capabilities: dict[str, dict[str, Any]] | None = None,
                         *args: Any, **kwargs: Any) -> types.ServerCapabilities:
        return super().get_capabilities(
            notification_options, {**self._experimental, **(experimental_capabilities or {})}, *args, **kwargs)


class Request(NamedTuple):
    """What TAT reads of a request reaching its handlers: the client's
    `clientInfo`, None when the request states none; the request's
    protocol revision; its `_meta` in the wire form, None when it carries
    none."""
    client: types.Implementation | None
    protocol_version: str
    meta: Mapping[str, Any] | None


def _read_request(context: ServerRequestContext) -> Request:
    params = context.session.client_params
    return Request(None if params is None else params.client_info, context.protocol_version,
                   (context.params or {}).get("_meta"))


# What stands at a call's return, written last on its result: asked for by the
# body, made by the boundary once the caller's messages are taken; None for nothing.
Trailer = Callable[[], str | None]


@dataclass(frozen=True)
class With_Trailer:
    """A body's text together with the trailer it asks for
    (CONSTRUCT_INTERACTION §5); a body that returns its text alone asks for
    none, and its result is plain."""
    text: str
    trailer: Trailer


Body = Callable[[Agent, dict[str, Any]], Coroutine[Any, Any, str | With_Trailer]]


@dataclass(frozen=True)
class Tool:
    """One tool as the server advertises and runs it (`mcp.py` builds
    them): `run` takes the calling agent and the call's arguments and
    returns the body's text, alone or with the trailer it asks for, or
    raises — a `TAT_Error` for the agent, anything else ending the
    conversation; `read_only` is advertised as MCP's `readOnlyHint`
    (MCP_SPECIFICATION §5)."""
    name: str
    description: str
    input_schema: JSON_Schema
    run: Body
    read_only: bool


@dataclass(frozen=True)
class Over:
    """A result its client would not pass to the model whole, in the
    client's own measure (`TAT_Server.over_limit`): the measure, the limit
    it exceeds, and their unit."""
    measure: int
    limit: int
    unit: str

    def message(self, tool: str, is_error: bool) -> str:
        """The `result_over_limit` record's sentence (LOGGING.md §4)."""
        return (f"The {'error result' if is_error else 'result'} of {tool} is {self.measure:,} {self.unit}, "
                f"over the client's limit of {self.limit:,}; the client does not pass it to the model whole.")


def connection_went(ended_by: BaseException) -> bool:
    """Whether what ended the conversation is an Isabelle going: the major
    lost, the connection error a dead wire answers a round trip with, or the
    RPC host's cancellation of `launch_TAT`."""
    return isinstance(ended_by, (TAT_MajorError, ConnectionError, asyncio.CancelledError))


def stopped_for(reason: str) -> str:
    """The form every line of RENDER_BASELINES §4 has, for one reason."""
    return (f"TAT has stopped: {reason}; this is a critical error, and this call did not complete. "
            "Stop now and call TAT no more. If another agent started you, tell it to stop as well; "
            "otherwise tell the user that TAT has stopped.")


# The line of RENDER_BASELINES §4 when the user ended the conversation, which is no error
STOPPED_BY_USER = ("TAT has stopped: the user stopped it; this call did not complete. Stop now and call TAT no "
                   "more. If another agent started you, tell it to stop as well; otherwise tell the user that "
                   "TAT has stopped.")


class ClientRefused(TAT_StartupError):
    """A refusal raised while serving (EXCEPTIONS.md §3): the client's
    version or name, Codex's sandbox, an agent with no transcript.  `line`
    is the ending's answer to every tool call meanwhile (RENDER_BASELINES
    §4), required here so that no refusal is answered as an internal
    error; the message is what the launcher prints."""

    def __init__(self, message: str, line: str):
        super().__init__(message)
        self.line = line


def stopped(ended_by: BaseException) -> str:
    """The one answer while the conversation is ending (RENDER_BASELINES
    §4), by what ended it: a refusal, which carries its line; the user; a
    `TAT_DisasterError`; Isabelle gone; a `Session`'s folder that cannot be
    made; else a bug."""
    if isinstance(ended_by, ClientRefused):
        return ended_by.line
    if isinstance(ended_by, TAT_Interrupt):
        return STOPPED_BY_USER
    if isinstance(ended_by, TAT_DisasterError):
        return stopped_for("the sessions could not be saved")
    if connection_went(ended_by):
        return stopped_for("Isabelle is gone")
    if isinstance(ended_by, CannotUseWorkingDirectory):
        return stopped_for("it cannot use its working directory")
    return stopped_for("an internal error")


T = TypeVar("T")


@dataclass(frozen=True)
class Announcement:
    """A `PreToolUse` on a TAT tool (CONSTRUCT_INTERACTION §8), as the
    payload states it: the call's `tool_use_id`, the identity the payload
    gives the announcing agent — None when it gives none — whether that is
    the main conversation, and the payload's `transcript_path`."""
    tool_use_id: str
    identity: str | None
    main: bool
    transcript_path: str | None


@dataclass(frozen=True)
class Internal_Announcement:
    """A `PreToolUse` on a TAT tool by one of Claude Code's internal agents
    (CONSTRUCT_INTERACTION §8; CLIENT_HOOKS.md §2): an `agent_id` with no
    `agent_type`.  Answered the grant and nothing else — Claude Code
    refuses the call itself after the hooks."""
    tool_use_id: str


@dataclass(frozen=True)
class Compaction:
    """A compaction hook that names its agent (CLIENT_HOOKS.md §1's Codex
    rows): the agent, looked up and never created — None for one TAT has
    not met — how TAT learned of the compaction, and the facts its record
    carries (LOGGING.md §4)."""
    agent: Agent | None
    learned_from: Learned_From
    facts: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Stop:
    """A `Stop` or `SubagentStop` hook (CONSTRUCT_INTERACTION §7): the agent
    about to stop, looked up and never created — None for one TAT has not
    met, which nothing holds."""
    agent: Agent | None


@dataclass(frozen=True)
class Interruption:
    """A `PreToolUse` on the client's tool that stops a subagent
    (CONSTRUCT_INTERACTION §7, §8): the agents the call may stop — every
    agent but the caller and the main conversation, looked up and never
    created; an empty set is allowed."""
    agents: frozenset[Agent]


# The interruption's denial (CONSTRUCT_INTERACTION §7), the parent's error result.
INTERRUPTION_DENIED = ("This agent cannot be interrupted: it may still have work in `TAT`.\n"
                       "Send it a message asking it to finish its work in `TAT` and exit, then wait for it.")


@dataclass(frozen=True)
class Post_Compact:
    """Claude Code's `PostCompact`, which names no agent (CLIENT_HOOKS.md
    §2): the session it belongs to, by the payload's `transcript_path` —
    None when the payload names none."""
    transcript_path: str | None


@dataclass
class _Transcript:
    """One transcript file as the Claude Code subclass reads it
    (MODULE_STRUCTURE §4.6): how far it is read — past its last complete
    line — the file's identity and the bytes just before `offset`, which
    tell the file cut short or rewritten since, the `compact_boundary`
    lines recorded from it, by `uuid`, and what its agent is yet to be
    handed at its next announcement: the boundaries read since, and
    whether the file was found changed."""
    path: Path
    offset: int = 0
    inode: int | None = None            # None until the file is first read
    tail: bytes = b""
    recorded: set[str] = field(default_factory=set)
    pending: list[tuple[str, datetime]] = field(default_factory=list)
    changed: bool = False


@dataclass
class _Reading:
    """What the Claude Code subclass keeps of one agent: the
    `transcript_path` of its last announcement, the agent's own file under
    it, and when the previous announcement was served — None while none
    was served under the file, so that nothing was shown under it."""
    session: str
    file: _Transcript
    announced: datetime | None = None


@dataclass
class _Session:
    """One session the Claude Code subclass reads, by its `transcript_path`:
    the second check's account (CLIENT_HOOKS.md §2) — the `PostCompact`
    hooks no boundary has matched, by their arrival, and the boundaries no
    hook has matched, by their timestamps."""
    path: Path
    hooks: deque[datetime] = field(default_factory=deque)
    boundaries: deque[datetime] = field(default_factory=deque)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _field(payload: dict[str, Any], name: str) -> Any:
    """A field the client documents for the hook; its absence breaks TAT's
    premise about the client, a bug like any other on the path."""
    try:
        return payload[name]
    except KeyError:
        raise TAT_InternalError(
            f"the {payload.get('hook_event_name')} payload carries no {name}") from None


def _text(value: Any) -> str | None:
    return str(value) if value is not None else None


def _version_numbers(version: str) -> tuple[int, ...]:
    """The leading dotted numbers of a version, `2.1.286` of `2.1.286-beta`;
    empty when it starts with none, which is lower than any version."""
    m = re.match(r"\d+(?:\.\d+)*", version)
    return tuple(int(n) for n in m.group().split(".")) if m else ()


class Ending:
    """The conversation's ending (MODULE_STRUCTURE §4.6), the one state a
    conversation has besides running.  `toplevel.conversation()` enters it
    as a context right after the `Log` and hands it to the `Conversation`
    and to the server.  It holds the `Log`, the `Forest` once that is
    built, and the tasks it cancels and `unwound` waits for: the start's
    long waits, the tool bodies the server runs through `spawn`, a
    compaction check's wait, a construction job's run.
    Whichever door is reached first calls `end`, which enters the ending
    once; the server's exit drains (the calls answered, the tasks unwound);
    the context's exit enters it for an exception escaping the start and
    writes `ended`."""

    def __init__(self, log: Log):
        self.log = log
        self.forest: Forest | None = None
        self._causes: list[BaseException] = []      # recorded: the end, then each cause reaching it after
        self._cancelled: set[asyncio.Task[Any]] = set()   # the tasks the ending's cancel reached
        self._entered = asyncio.Event()
        self._tasks: set[asyncio.Task[Any]] = set()
        self._since = 0.0                   # when `end` ran

    @property
    def entered(self) -> bool:
        return bool(self._causes)

    @property
    def ended_by(self) -> BaseException:
        """What ended the conversation; asked once the ending is entered."""
        if not self._causes:
            raise TAT_InternalError("the conversation is not ending")
        return self._causes[0]

    async def wait(self) -> None:
        await self._entered.wait()

    def spawn(self, coroutine: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
        """A task of the conversation's: cancelled by `end` — at once, when
        spawned after it, as `end` would have — and waited for by
        `unwound`."""
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        if self._causes:
            self._cancel(task)
        return task

    async def run(self, work: Coroutine[Any, Any, T]) -> T:
        """A long wait of the start: `work` as a task of the conversation's.
        Its failure enters the ending; once that is entered, by whatever
        door, what ended the conversation is raised."""
        task = self.spawn(work)
        await asyncio.wait({task})
        if not task.cancelled() and (failure := task.exception()) is not None:
            self.end(failure)
        if self.entered:
            raise self.ended_by
        return task.result()

    def _cancel(self, task: asyncio.Task[Any]) -> None:
        if task.cancel():                   # not one already done
            self._cancelled.add(task)

    def cancelled(self, task: asyncio.Task[Any]) -> bool:
        """Whether the ending's cancellation reached `task` before it was
        done, whoever else cancelled it too; one done before the ending
        reached it is not among them."""
        return task in self._cancelled

    def end(self, cause: BaseException) -> None:
        """Enter the ending, unless it is entered, in one synchronous
        stretch, the event set first, so that nothing below can leave the
        ending half entered: write the `ending` record (LOGGING.md §4),
        cancel every running construction job through its own
        `cancel(None)` — the run detached, its question withdrawn, nothing
        told, no round trip (CONSTRUCT_INTERACTION §9) — drop every
        evaluation job, with `evaluation_dropped` and no `cancel(ids)`
        sent, and cancel every spawned task; each tool handler answers its
        own call.  `forest` is None when the start failed before it was
        built: nothing to walk.  A cause reaching here once the ending is
        entered, whenever it arose — for example a tool body's failure read
        only after another door entered the ending, the unwinding's own
        work failing, the connection going after another cause — is
        written `while_ending` and changes nothing; a cause arriving again
        by another door, the first at the context's exit included, is
        written once."""
        if any(recorded is cause for recorded in self._causes):
            return
        self._causes.append(cause)
        if len(self._causes) > 1:
            self.log.conversation.while_ending(cause)
            return
        self._since = time.monotonic()
        self.log.conversation.ending(cause)
        self._entered.set()
        if self.forest is not None:
            for node in self.forest._tree_order():
                node.jobs_leave(None, "ending")
        for task in self._tasks:
            self._cancel(task)

    async def unwound(self) -> None:
        """Every spawned task has ended: the server waits for this before it
        stops, so before the store closes (MODULE_STRUCTURE §4.6)."""
        while self._tasks:
            await asyncio.wait(set(self._tasks))

    async def __aenter__(self) -> Ending:
        return self

    async def __aexit__(self, _: object, exc: BaseException | None, __: object) -> None:
        if exc is not None:
            self.end(exc)
        if not self._causes:                # a compile that returned
            return
        await self.unwound()                # nothing left on the serving path
        self.log.conversation.ended(duration=time.monotonic() - self._since)


class TAT_Server:
    """The server of one conversation, constructed on the running loop
    over a socket `served` bound and listening (`_bind`), from which its
    port and URL derive: `async with` starts the session manager and
    accepts, and on leaving stops; `serve`
    runs the conversation until its ending and raises what ended it.  The
    ending is `ending`'s, given; the server keeps no ending state of its
    own.  One subclass per agent client (CONSTRUCT_INTERACTION §8), each
    stating the name `isabelle TAT_mcp -c` takes for it, the
    `clientInfo.name` its client states, the client's
    version its facts were measured on, the `_meta` key under which a call
    carries the id its announcement named, and what the announcement is
    answered; each names the agent of a call its own way.  The server
    creates the client's agents into `agents`, the conversation's, by the
    identity the client gives them, and keeps the calls announced and not
    yet sent."""

    name: ClassVar[str]
    client_name: ClassVar[str]
    measured_version: ClassVar[str]
    call_key: ClassVar[str]
    announcement_answer: ClassVar[Any]
    interrupting_tool: ClassVar[str]        # the parent's tool that stops a subagent (CONSTRUCT_INTERACTION §7)
    experimental: ClassVar[dict[str, dict[str, Any]]] = {}     # declared in the server's capabilities
    skills_directory: ClassVar[str]         # where the client reads the agent directory's skills
    written_whole: ClassVar[tuple[str, ...]]    # removed at every launch before the files are written
    result_bound: ClassVar[int]              # a plugin tool's UTF-8 byte budget
    tool_meta: ClassVar[dict[str, Any] | None] = None   # every listed tool's `_meta`

    def __init__(self, ending: Ending, sock: socket.socket, tools: list[Tool], agents: dict[str, Agent]):
        self.ending = ending
        self._socket = sock
        self.port: int = sock.getsockname()[1]      # the socket's, bound by `served`
        port = self.port
        self._tools = {tool.name: tool for tool in tools}
        self.url = f"http://{HOST}:{port}{PATH}"

        self.agents = agents
        # tool_use_id -> the agent the announcement named, or None where the
        # call names it; an entry whose call never comes stays, small and unique
        self._announced: dict[str, Agent | None] = {}
        self.client: types.Implementation | None = None     # the first clientInfo that passed the check
        self._working_directory: Path | None = None  # `configure`'s: what the sandbox policy is checked against

        self._requests = 0                  # in flight, the standalone GET stream excepted
        self._idle = asyncio.Event()        # no request in flight
        self._idle.set()

        # the SDK checks no call's arguments; it checks a 2026-07-28 call's
        # `Mcp-Param` headers against `_input_schema`, which without it would
        # run `tools/list` inside the call
        app = _App(self.experimental, get_tool_input_schema=self._input_schema,
                   on_list_tools=self._list_tools, on_call_tool=self._call_tool)
        # the SDK checks Host and Origin only when told what to accept;
        # the spelling is the printed URL's, and `/hook` checks with the
        # same settings, so the two paths cannot drift
        authority = f"{HOST}:{port}"
        security = TransportSecuritySettings(
            allowed_hosts=[authority], allowed_origins=["http://" + authority])
        self._security = TransportSecurityMiddleware(security)
        # a handshake-era session lives until its client ends it or TAT stops
        self._manager = StreamableHTTPSessionManager(app, security_settings=security, session_idle_timeout=None)
        self._running = AsyncExitStack()    # holds the manager's `run` while the endpoint is open

        # not `uvicorn.Server.serve`: it takes over SIGINT and SIGTERM for
        # the whole process, which are the RPC host's
        config = uvicorn.Config(
            self._asgi, host=HOST, port=port,
            interface="asgi3",              # uvicorn's detection reads a bound method as ASGI 2
            lifespan="off", ws="none",
            # an idle connection is the client's to close: closed here, it could cut off a call just sent
            timeout_keep_alive=TOOL_TIMEOUT_SECONDS,
            log_config=None, log_level="warning", access_log=False)
        config.load()
        self._uvicorn = uvicorn.Server(config)
        self._uvicorn.lifespan = config.lifespan_class(config)   # `serve` would set it; nothing else does

    def configure(self, working_directory: Path, guidance: Guidance) -> None:
        """The client's files, the guidance among them, written whole into the
        agent directory, and the scripts its hooks run into `.tat/`
        (CLIENT_HOOKS.md); called with the port bound, so `url` is final,
        before the server accepts (MODULE_STRUCTURE §4.6).  The skills'
        files are read first; then what a launch writes whole is removed;
        then each file replaces whatever stands at its name; then each name
        of the files of the agent clients stands as itself: a symbolic link
        there unlinked, a name missing made, empty (CLIENT_HOOKS.md §5).  A
        file that cannot be read, or written, is a `TAT_StartupError`."""
        self._working_directory = working_directory
        agents = working_directory / AGENTS
        skills: dict[str, tuple[bytes, int]] = {}
        try:
            for name, source in guidance.skills.items():
                for path, status in _skill_files(source):
                    skills[f"{self.skills_directory}/{name}/{path.relative_to(source).as_posix()}"] = (
                        path.read_bytes(), 0o777 if status.st_mode & stat.S_IXUSR else 0o666)
        except OSError as e:
            raise TAT_StartupError(f"TAT cannot read {e.filename}: {e.strerror}") from e
        for name in self.written_whole:
            with _writing(agents / name):
                _removed(agents, name)
        instructions = "\n\n".join(guidance.instructions)
        files = {(AGENTS, name): (text, 0o666)
                 for name, text in self._client_files(working_directory, instructions).items()}
        files |= {(AGENTS, name): file for name, file in skills.items()}
        files |= {(DOT_TAT, script): ((Path(__file__).parent / script).read_text(encoding="utf-8"), 0o666)
                  for script in ("hook.py", "guard.py")}
        for (directory, name), (content, mode) in files.items():
            with _writing(working_directory / directory / name):
                _replaced(working_directory / directory, name, content, mode)
        for name in CLIENT_FILE_NAMES:
            # anything but a link left as it is; Codex refuses a link and
            # races on a missing path under its "read" entries
            path = agents / name
            with _writing(path), suppress(FileExistsError):
                if path.is_symlink():
                    path.unlink()
                if name in CLIENT_FOLDER_NAMES:
                    path.mkdir()
                else:
                    _create(path, b"")
        self.ending.log.conversation.configured(files=[f"{directory}/{name}" for directory, name in files])

    def _client_files(self, working_directory: Path, instructions: str) -> dict[str, str]:
        """The client's files but the skills, by name within the agent
        directory: a JSON or TOML file the text its format's one encoder
        gives, the instructions file the texts as given (MODULE_STRUCTURE
        §4.6); `instructions` is the joined text, empty when there is none."""
        raise NotImplementedError

    @staticmethod
    def launch_arguments(agent_directory: Path) -> list[str]:
        """What the launcher gives the client before the user's arguments,
        for the client it starts in `agent_directory`, the agent directory's
        canonical path (CLIENT_HOOKS.md §3); static: nothing of the server's
        goes into them."""
        raise NotImplementedError

    @staticmethod
    def advertised_schema(schema: JSON_Schema) -> JSON_Schema:
        """`edit`'s assembled schema as this client is shown it, applied
        before the tools are built (`mcp.tools`), so that what a call is
        checked against is what the client shows (PLUGIN_SYSTEM §4): as
        assembled by default."""
        return schema

    @staticmethod
    def over_limit(text: str, is_error: bool, duration: float) -> Over | None:
        """The client's own measure of a result whose call took `duration`
        seconds: an `Over` when the client would not pass the text to the
        model whole, None when it would (CLIENT_HOOKS.md §2, §3)."""
        raise NotImplementedError

    def _input_schema(self, name: str) -> JSON_Schema | None:
        """The schema `tools/list` shows for the tool `name`, None for a
        name TAT has no tool of: what the SDK checks a call's headers
        against."""
        tool = self._tools.get(name)
        return tool.input_schema if tool is not None else None

    def _hook(self, working_directory: Path, script: str, matcher: str | None = None) -> dict[str, Any]:
        """One hook entry as both clients take it: the script run under the
        interpreter TAT's Python side runs under, each path quoted."""
        command = shlex.join([sys.executable, "-I", str(working_directory / DOT_TAT / script)])
        entry: dict[str, Any] = {} if matcher is None else {"matcher": matcher}
        entry["hooks"] = [{"type": "command", "timeout": HOOK_TIMEOUT, "command": command}]
        return entry

    # --- the agents (CONSTRUCT_INTERACTION §4, §8) ------------------------

    def _main_identity(self, payload: dict[str, Any]) -> str | None:
        """How the client names its main conversation in a hook payload,
        which carries no `agent_id` for it (CLIENT_HOOKS.md §2, §3); None
        when the payload does not say."""
        raise NotImplementedError

    def _identity(self, payload: dict[str, Any]) -> str | None:
        """The agent a hook payload names: `agent_id`, else the main
        conversation's."""
        agent_id = payload.get("agent_id")
        return str(agent_id) if agent_id else self._main_identity(payload)

    def event_of_hook(self, payload: dict[str, Any]) -> (
            Announcement | Internal_Announcement | Interruption | Stop | Compaction | Post_Compact | None):
        """The client's JSON as an event (CONSTRUCT_INTERACTION §7, §8): a
        `PreToolUse` on a TAT tool is the announcement of a call — on
        Claude Code an internal agent's when it names an agent of no type —
        one on the client's tool that stops a subagent an interruption, a
        `Stop` or `SubagentStop` the stop of its agent, a compaction hook
        what the subclass makes of it; every other hook is consumed — None.
        Reads the payload and changes nothing; `_judge` acts on the event."""
        hook = payload.get("hook_event_name")
        if hook in ("Stop", "SubagentStop"):
            return Stop(self._known(self._identity(payload)))
        if hook != "PreToolUse":
            return self._compaction_of_hook(payload)
        tool = str(payload.get("tool_name", ""))
        if tool == self.interrupting_tool:
            caller = self._known(self._identity(payload))
            return Interruption(frozenset(a for a in self.agents.values() if a is not caller and not a.main))
        if not tool.startswith(TOOL_PREFIX):
            return None
        return Announcement(str(_field(payload, "tool_use_id")), self._identity(payload),
                            main=not payload.get("agent_id"),
                            transcript_path=_text(payload.get("transcript_path")))

    def _stop_answer(self, agent: Agent | None) -> Any:
        """The stop rule (CONSTRUCT_INTERACTION §7): allowed — nothing
        answered — when `check_construct` would answer `No job is running.`
        and deliver no message; else blocked with the reason."""
        stands = standing(self.ending.forest, agent) if agent is not None else None
        reason = blocked_reason(stands) if stands is not None else None
        self.ending.log.agent.stop_judged(
            allowed=reason is None, stands=stands.facts() if stands is not None and reason is not None else None)
        return None if reason is None else {"decision": "block", "reason": reason}

    def _interruption_answer(self, agents: frozenset[Agent]) -> Any:
        """The interruption judgement (CONSTRUCT_INTERACTION §7): denied when
        any of the agents the call may stop would be held, or has a call
        still working; else allowed — nothing answered."""
        stands = standings(self.ending.forest, agents)
        holding = [agent.identity for agent in self.agents.values()
                   if agent in agents and (agent.working_calls > 0 or not stands[agent].nothing())]
        self.ending.log.agent.interruption_judged(allowed=not holding, holding_work=holding or None)
        if not holding:
            return None
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": INTERRUPTION_DENIED}}

    def _compaction_of_hook(self, payload: dict[str, Any]) -> Compaction | Post_Compact | None:
        """The event a hook other than `PreToolUse` is on this client, or
        None (CLIENT_HOOKS.md §1): a compaction hook naming its agent is a
        `Compaction`; Claude Code's `PostCompact`, naming none, a
        `Post_Compact`."""
        raise NotImplementedError

    def _known(self, identity: str | None) -> Agent | None:
        """The agent so named, if TAT has met it: a compaction hook looks an
        agent up and never creates one (CONSTRUCT_INTERACTION §8)."""
        return self.agents.get(identity) if identity is not None else None

    def _announcing_agent(self, event: Announcement) -> Agent | None:
        """The agent an announcement names, created at it when new; None on
        a client whose calls name their agent themselves."""
        raise NotImplementedError

    def _post_compact(self, event: Post_Compact) -> None:
        """What a `Post_Compact` does: Claude Code's second check
        (CONSTRUCT_INTERACTION §8); no other client sends one."""
        raise NotImplementedError

    def _compaction(self, agent: Agent | None, learned_from: Learned_From, **facts: Any) -> None:
        """One compaction event (CONSTRUCT_INTERACTION §8, PRINT.md §4): the
        agent's seen set and per-tool state cleared — nothing to clear for an
        agent TAT has not met; the `compaction` record."""
        cleared = 0
        if agent is not None:
            cleared = len(agent.seen)
            agent.seen.clear()
            for state in agent.tool_state.values():     # each kept: a call running now may hold it
                state.clear()
        self.ending.log.agent.compaction(learned_from=learned_from, seen_cleared=cleared, **facts)

    def _check_failed(self, check: str, message: str, **facts: Any) -> None:
        """A compaction check failed (CONSTRUCT_INTERACTION §8): the
        `check_failed` record, and the conversation ends as for an
        unannounced call, the launcher printing `message`."""
        self.ending.log.agent.check_failed(check=check, message=message, **facts)
        self.ending.end(TAT_InternalError(message))

    def _agent(self, identity: str, main: bool, first: Literal["call", "hook"]) -> Agent:
        """The agent so named, created when its first call or hook reaches
        TAT (CONSTRUCT_INTERACTION §4) and never discarded."""
        agent = self.agents.get(identity)
        if agent is None:
            agent = self.agents[identity] = Agent(identity, main)
            self.ending.log.agent.created(identity=identity, main=main, first=first)
        return agent

    def call_id(self, meta: Mapping[str, Any] | None) -> str | None:
        """The client's id of a tool call, under the subclass's key of its
        `_meta`; None when the call carries none."""
        return _text((meta or {}).get(self.call_key))

    def _take_announcement(self, meta: Mapping[str, Any] | None) -> tuple[bool, Agent | None]:
        """Whether an announcement named this call, and the agent it named
        when the client's announcements name one; the announcement is
        spent, so a second call under it is unannounced."""
        call_id = self.call_id(meta)
        if call_id is None or call_id not in self._announced:
            return False, None
        return True, self._announced.pop(call_id)

    def agent_of_call(self, meta: Mapping[str, Any] | None) -> Agent | None:
        """The agent making the call its `_meta` belongs to; None when no
        announcement named the call — TAT never guesses
        (CONSTRUCT_INTERACTION §8)."""
        raise NotImplementedError

    # --- the client (CONSTRUCT_INTERACTION §8) ----------------------------

    def _check_client(self, request: Request) -> None:
        """At every request that reaches TAT: its `clientInfo` against the
        client `-c` chose and the version TAT's facts were measured on.
        The first request that passes sets the conversation's client; one
        that fails, or states no `clientInfo`, refuses the client, which
        ends the conversation.  Nothing once the ending is entered."""
        if self.ending.entered:
            return
        client = request.client
        if client is None:
            self._refuse(f"TAT cannot serve this client: it did not state its name and version; "
                         f"TAT requires {self.name} {self.measured_version} or newer.",
                         "a client TAT does not serve connected", None, request.protocol_version)
        elif (client.name != self.client_name
              or _version_numbers(client.version) < _version_numbers(self.measured_version)):
            self._refuse(f"TAT cannot serve this client: it is {client.name} {client.version}; "
                         f"TAT requires {self.name} {self.measured_version} or newer.",
                         "a client TAT does not serve connected", client, request.protocol_version)
        elif self.client is None:
            self.client = client
            self.ending.log.conversation.client_connected(
                name=client.name, version=client.version, protocol_version=request.protocol_version)

    def _refuse(self, message: str, reason: str, client: types.Implementation | None,
                protocol_version: str | None, meta: Mapping[str, Any] | None = None) -> None:
        """The one way a client is refused (CONSTRUCT_INTERACTION §8): the
        `client_refused` record of `client` — an empty name and version for
        None, a request stating none — and of the refused request's
        `protocol_version`, None for a refusal decided at an announcement;
        then the ending entered with the `ClientRefused`: `message` for the
        launcher, `reason` completing the line of RENDER_BASELINES §4 every
        tool call is answered meanwhile, `meta` the call's when a call's
        policy refused."""
        self.ending.log.conversation.client_refused(
            name=client.name if client is not None else "", version=client.version if client is not None else "",
            protocol_version=protocol_version, message=message, _meta=meta)
        self.ending.end(ClientRefused(message, stopped_for(reason)))

    def _caller(self, meta: Mapping[str, Any] | None) -> Agent | None:
        """The agent making this call, `current_agent` set to it; None once
        the ending is entered, or when no announcement named the call."""
        agent = self.agent_of_call(meta) if not self.ending.entered else None
        if agent is not None:
            current_agent.set(agent.identity)
        return agent

    def _check_sandbox(self, request: Request) -> None:
        """At every tool call, the sandbox the client runs its agents in,
        where the client tells it (CLIENT_HOOKS.md §5): Codex does, Claude
        Code does not."""

    async def __aenter__(self) -> TAT_Server:
        try:
            await self._running.enter_async_context(self._manager.run())
            await self._uvicorn.startup(sockets=[self._socket])
        except BaseException:
            await self._running.aclose()
            # cancelled inside `create_server`: uvicorn has no server to
            # close yet, but the loop has a reader on this descriptor
            asyncio.get_running_loop().remove_reader(self._socket.fileno())
            raise
        return self

    async def __aexit__(self, _: object, exc: BaseException | None, __: object) -> None:
        """The one drain (MODULE_STRUCTURE §4.6): whatever escapes the block
        enters the ending; once it is entered, nothing new is accepted, the
        calls in flight are answered and the spawned tasks unwound, and only
        then does the server stop — so the store is still open for them.
        The stop comes even when the drain is cancelled."""
        if exc is not None:
            self.ending.end(exc)
        try:
            if self.ending.entered:
                self._stop_accepting()
                while self._requests:
                    await self._idle.wait()
                await self.ending.unwound()
        finally:
            self._stop_listening()          # nothing accepts while the manager unwinds
            # the manager first: joining its handlers ends every stream a client
            # held open, so the connections close and uvicorn's shutdown returns
            await self._running.aclose()
            await self._uvicorn.shutdown(sockets=[self._socket])

    async def serve(self) -> NoReturn:
        """Serve until the conversation's ending, then raise what ended it;
        the drain is the exit's.  Cancelled — the RPC host ending
        `launch_TAT`'s call because the connection is gone — it enters the
        ending itself and raises that cancellation the same way."""
        main_loop = asyncio.ensure_future(self._uvicorn.main_loop())
        main_loop.add_done_callback(self._main_loop_done)
        try:
            await self.ending.wait()
        except asyncio.CancelledError as gone:
            self.ending.end(gone)
        self._uvicorn.should_exit = True
        # returns once the loop was told to exit, or once it failed on its
        # own, which `_main_loop_done` has entered as a bug
        await asyncio.wait({main_loop})
        self._stop_accepting()              # the exit does the rest of the drain
        raise self.ending.ended_by

    def _main_loop_done(self, main_loop: asyncio.Task[None]) -> None:
        """uvicorn's loop failing on its own is a bug, which ends the
        conversation like any other."""
        if not main_loop.cancelled() and (bug := main_loop.exception()) is not None:
            self.ending.end(bug)

    def _stop_listening(self) -> None:
        for server in self._uvicorn.servers:
            server.close()
        self._socket.close()

    def _stop_accepting(self) -> None:
        """The first steps of uvicorn's own `shutdown`: no new connection,
        every idle one closed, one mid-response closed after it."""
        self._stop_listening()
        for connection in list(self._uvicorn.server_state.connections):
            connection.shutdown()

    # --- the endpoint ----------------------------------------------------

    async def _asgi(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":         # cannot fire: lifespan off, ws none
            return
        if scope["path"] == HOOK:
            await self._counted(self._hook_request(scope, receive, send))
            return
        if scope["path"] != PATH:
            await _answer(send, 404, b"", "text/plain")
            return
        if scope["method"] == "GET":        # the standalone stream, held as long as the client likes
            await self._manager.handle_request(scope, receive, send)
            return
        await self._counted(self._manager.handle_request(scope, receive, send))

    async def _counted(self, handling: Coroutine[Any, Any, None]) -> None:
        """A request the conversation's ending waits for."""
        self._requests += 1
        self._idle.clear()
        try:
            await handling
        finally:
            self._requests -= 1
            if self._requests == 0:
                self._idle.set()

    async def _post(self, scope: dict[str, Any], receive: Any, send: Any) -> starlette.requests.Request | None:
        """A request on a path of TAT's own: the transport check as for
        `/mcp` — `Host` and `Origin`, no content type — and POST alone;
        None when it was answered here."""
        request = starlette.requests.Request(scope, receive)
        refused = await self._security.validate_request(request, is_post=False)
        if refused is not None:
            await refused(scope, receive, send)
            return None
        if scope["method"] != "POST":
            await _answer(send, 405, b"", "text/plain")
            return None
        return request

    async def _hook_request(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        """`POST /hook` (MODULE_STRUCTURE §4.6; CLIENT_HOOKS.md §1): the
        payload read, the agent and the call it names set for the records
        (LOGGING.md §3), the payload recorded, then in one synchronous step
        under no lock the ending tested — an empty 503 while the
        conversation is ending — and the event judged, its answer the
        client's JSON or nothing; anything the judgement raises, a payload
        that is no JSON object included, enters the ending and is answered
        an empty 500."""
        started = time.monotonic()
        request = await self._post(scope, receive, send)
        if request is None:
            return
        body = await request.body()
        try:
            payload: Any = json.loads(body)
        except ValueError:
            payload = body.decode(errors="replace")
        if isinstance(payload, dict):
            current_agent.set(self._identity(payload))
            current_call.set(_text(payload.get("tool_use_id")))
        log = self.ending.log.hook
        log.request(payload=payload)
        judged: Judged | None = None
        answer = None
        if self.ending.entered:
            status = 503
        else:
            try:
                if not isinstance(payload, dict):
                    raise TAT_InternalError("the hook's payload is not a JSON object")
                judged, answer = self._judge(payload)
                status = 200
            except Exception as bug:
                self.ending.end(bug)
                status = 500
        if answer is None:
            await _answer(send, status, b"", "text/plain")
        else:
            await _answer(send, status, json.dumps(answer).encode(), "application/json")
        log.answer(judged=judged, status=status, body=answer, duration=time.monotonic() - started)

    def _judge(self, payload: dict[str, Any]) -> tuple[Judged, Any]:
        """What the hook is and what it is answered (CLIENT_HOOKS.md §1's
        table): an announcement records the call for `agent_of_call` — one
        of a call still announced and not arrived is a bug of the path — an
        internal agent's is granted and records nothing; a compaction hook
        is the compaction event of the agent it names, or, naming none, the
        subclass's check, and is answered nothing."""
        event = self.event_of_hook(payload)
        if event is None:
            return "ignored", None
        if isinstance(event, Stop):
            return "stop", self._stop_answer(event.agent)
        if isinstance(event, Interruption):
            return "interruption", self._interruption_answer(event.agents)
        if isinstance(event, Compaction):
            self._compaction(event.agent, event.learned_from, **event.facts)
            return ("session_start" if event.learned_from == "session_start" else "compaction"), None
        if isinstance(event, Post_Compact):
            self._post_compact(event)
            return "compaction", None
        if isinstance(event, Internal_Announcement):   # no agent, no reading, no entry: a call under
            return "internal_announcement", self.announcement_answer      # its id would be unannounced
        if event.tool_use_id in self._announced:
            raise TAT_InternalError(second_announcement(event.tool_use_id))
        self._announced[event.tool_use_id] = self._announcing_agent(event)
        # granted even when the announcement ended the conversation — its agent
        # refused, a check failed: the call is then sent, and answered the
        # ending's line (RENDER_BASELINES §4)
        return "announcement", self.announcement_answer

    # --- the tool boundary (EXCEPTIONS.md §1) ----------------------------

    async def _list_tools(self, context: ServerRequestContext,
                          _: types.PaginatedRequestParams | None) -> types.ListToolsResult:
        self._check_client(_read_request(context))
        if self.ending.entered and isinstance(self.ending.ended_by, ClientRefused):
            return types.ListToolsResult(tools=[])     # no tool is listed once a client is refused
        return types.ListToolsResult(tools=[
            types.Tool(name=tool.name, description=tool.description, input_schema=tool.input_schema,
                       annotations=types.ToolAnnotations(read_only_hint=tool.read_only), meta=self.tool_meta)
            for tool in self._tools.values()])

    async def _call_tool(self, context: ServerRequestContext,
                         params: types.CallToolRequestParams) -> types.CallToolResult:
        """Every call writes `call`, then exactly one of `result`,
        `given_up` and `while_ending` (LOGGING.md §4), each carrying the
        call's id and its agent (§3), both set before `call` is written —
        the id so that a `while_ending` carries it too; after a `result`,
        a `result_over_limit` when the client would not pass the text
        sent to the model whole, the text sent all the same.  The client's
        checks come first, their records belonging to no call.  A call no
        announcement named ends the conversation (CONSTRUCT_INTERACTION
        §8).  The keys the call adds to the caller's seen set are kept on
        a list, `call_seen`, and withdrawn when the client gives up: they
        stand for text the agent received (PRINT.md §4).  The SDK runs each
        request in a task of its own, so the three context variables are
        this call's alone and need no reset."""
        request, name, arguments = _read_request(context), params.name, params.arguments or {}
        self._check_client(request)
        if not self.ending.entered:
            self._check_sandbox(request)
        current_call.set(self.call_id(request.meta))
        added: list[Key] = []
        call_seen.set(added)
        agent = self._caller(request.meta)
        log = self.ending.log.tool
        log.call(tool=name, arguments=arguments, protocol_version=request.protocol_version)
        if agent is None and not self.ending.entered:
            log.unannounced(tool=name, _meta=request.meta, message=UNANNOUNCED)
            self.ending.end(TAT_InternalError(UNANNOUNCED))
        started = time.monotonic()
        tool = self._tools.get(name)
        if agent is None:
            result: Result | None = None    # the ending answers
        elif tool is None:
            result = Result(f"unknown tool `{name}`", True, None, None)
        else:
            # The body runs as a task of its own, outside the request's
            # cancel scope, and the wait is shielded: neither a client's
            # cancellation nor the SDK's unwind reaches it mid-edit.
            # `asyncio.wait` never cancels what it waits on.  The agent's
            # working-call count holds for exactly as long (CONSTRUCT_INTERACTION §4).
            with agent.working():
                body = self.ending.spawn(_run(tool, agent, arguments))
                with anyio.CancelScope(shield=True):
                    await asyncio.wait({body})
                result = self._result_of(name, body)
        duration = time.monotonic() - started
        try:
            # a cancellation that arrived meanwhile passes here, and this call
            # is nobody's to answer: in the handshake era the SDK answers the
            # client itself once this handler returns; on 2026-07-28 the
            # client closed the stream
            await anyio.lowlevel.checkpoint()
        except asyncio.CancelledError:
            # the mailbox is left as it was, for the caller's next call (CONSTRUCT_INTERACTION §3.4)
            if agent is not None:
                agent.seen.difference_update(added)
            log.given_up(tool=name, text=None if result is None else result.text,
                         messages=[] if agent is None else waiting(agent),
                         seen_withdrawn=added, duration=duration)
            raise
        delivered = None if result is None or agent is None else self._delivered(agent, result)
        if result is None or delivered is None:
            log.while_ending(tool=name)
            return _call_tool_result(stopped(self.ending.ended_by), is_error=True)
        messages, trailer = delivered
        log.result(tool=name, is_error=result.is_error, text=result.text, messages=messages,
                   trailer=trailer, class_=result.class_, duration=duration)
        text = _composed(result.text, messages, trailer)
        over = self.over_limit(text, result.is_error, duration)
        if over is not None:
            log.result_over_limit(tool=name, is_error=result.is_error, measure=over.measure, limit=over.limit,
                                  unit=over.unit, message=over.message(name, result.is_error))
        return _call_tool_result(text, result.is_error)

    def _result_of(self, name: str, body: asyncio.Task[tuple[str, Trailer | None]]) -> Result | None:
        """What the body did decides (MODULE_STRUCTURE §4.6): its text, with
        the trailer it asked for; a `TAT_Error`, rendered; anything else
        enters the ending, which answers — None.  The boundary itself
        failing is a bug like any other."""
        try:
            if body.cancelled():
                if not self.ending.cancelled(body):   # the body let a cancellation escape: a bug
                    self.ending.end(TAT_InternalError(f"the body of `{name}` was cancelled"))
            else:
                exn = body.exception()
                if exn is None:
                    text, trailer = body.result()
                    return Result(text, False, None, trailer)
                if isinstance(exn, TAT_Error):
                    return Result(str(exn), True, type(exn).__name__, exn._trailer)
                self.ending.end(exn)
        except Exception as bug:
            self.ending.end(bug)
        return None

    def _delivered(self, agent: Agent, result: Result) -> tuple[list[str], str | None] | None:
        """Past the checkpoint (MODULE_STRUCTURE §4.6): the caller's messages,
        taken from its mailbox, and the trailer the body asked for, made
        now, after them.  Either failing is a bug that enters the ending,
        which answers — None."""
        try:
            messages = deliver(self.ending.log, agent)
            trailer = result.trailer() if result.trailer is not None else None
            if trailer is not None and not isinstance(trailer, str):
                raise TAT_InternalError(f"a trailer is a {type(trailer).__name__}, not a text")
            return messages, trailer
        except Exception as bug:
            self.ending.end(bug)
            return None


class Claude_Code_Server(TAT_Server):
    """Claude Code names the agent in its announcement, and no compaction
    hook of its names the agent that compacted: a compaction is detected at
    the agent's next announcement, from the agent's own transcript
    (CLIENT_HOOKS.md §2), the two checks of CONSTRUCT_INTERACTION §8
    guarding that reading."""
    name = "claude-code"
    client_name = "claude-code"
    measured_version = "2.1.345"
    call_key = "claudecode/toolUseId"
    announcement_answer = ALLOW             # the grant, without which Claude Code refuses the call under -p
    interrupting_tool = "TaskStop"          # the parent's tool that stops a subagent (CONSTRUCT_INTERACTION §7)
    instructions_file = ".claude/rules/TAT.md"
    skills_directory = ".claude/skills"
    written_whole = (instructions_file, skills_directory)
    tool_meta = {"anthropic/maxResultSizeChars": CLAUDE_CODE_RESULT_MAX_UNITS}
    result_bound = CLAUDE_CODE_RESULT_MAX_UNITS - RESULT_RESERVE
    main_identity = "main"                  # LOGGING.md §3
    boundary_wait: ClassVar[float] = 10.0   # seconds a `PostCompact` and its boundary may lie apart (the second check)
    boundary_poll: ClassVar[float] = 0.25   # seconds between the readings while a hook waits

    def __init__(self, ending: Ending, sock: socket.socket, tools: list[Tool], agents: dict[str, Agent]):
        super().__init__(ending, sock, tools, agents)
        self._readings: dict[str, _Reading] = {}            # by the agent's identity
        self._transcripts: dict[Path, _Transcript] = {}
        self._sessions: dict[str, _Session] = {}            # by `transcript_path`
        self._poller: asyncio.Task[None] | None = None      # the second check's reading, while a hook waits

    @staticmethod
    def launch_arguments(agent_directory: Path) -> list[str]:
        """CLIENT_HOOKS.md §2: the MCP servers of the agent directory's
        `.mcp.json` alone — TAT — and none of the user's own; the strict
        flag ignores every configuration but `--mcp-config`'s, whose path
        is joined to it by `=`, so that no argument of the user's that
        follows is read as another file."""
        return ["--strict-mcp-config", f"--mcp-config={agent_directory / '.mcp.json'}"]

    @staticmethod
    def over_limit(text: str, is_error: bool, duration: float) -> Over | None:
        """CLIENT_HOOKS.md §2: a result longer than the limit `tool_meta`
        sets is saved to a file, and an error result longer than its own
        limit, its trailing white space removed, is cut; in UTF-16 code
        units, the duration playing no part."""
        units, limit = ((_utf16_units(text.rstrip()), CLAUDE_CODE_ERROR_MAX_UNITS) if is_error
                        else (_utf16_units(text), CLAUDE_CODE_RESULT_MAX_UNITS))
        return Over(units, limit, "UTF-16 code units") if units > limit else None

    def _main_identity(self, payload: dict[str, Any]) -> str:
        return self.main_identity

    def _identity(self, payload: dict[str, Any]) -> str | None:
        """A `PostCompact` names nobody: no compaction hook of Claude Code's
        says which agent compacted (CLIENT_HOOKS.md §2)."""
        return None if payload.get("hook_event_name") == "PostCompact" else super()._identity(payload)

    def event_of_hook(self, payload: dict[str, Any]) -> (
            Announcement | Internal_Announcement | Interruption | Stop | Compaction | Post_Compact | None):
        """An announcement naming an agent of no type — `agent_id` without
        `agent_type` — is an internal agent's (CLIENT_HOOKS.md §2): every
        subagent, teammate and custom agent carries its type."""
        event = super().event_of_hook(payload)
        if isinstance(event, Announcement) and not event.main and "agent_type" not in payload:
            return Internal_Announcement(event.tool_use_id)
        return event

    def _announcing_agent(self, event: Announcement) -> Agent:
        """The announcement names the agent: `agent_id`, or the main
        conversation (CLIENT_HOOKS.md §2); its transcript is read here."""
        agent = self._agent(event.identity or self.main_identity, event.main, first="hook")
        self._read_transcript(agent, event)
        return agent

    def agent_of_call(self, meta: Mapping[str, Any] | None) -> Agent | None:
        return self._take_announcement(meta)[1]

    def _compaction_of_hook(self, payload: dict[str, Any]) -> Post_Compact | None:
        """`PostCompact` names no agent; its `transcript_path` names the
        session, and nothing else is read from it (CLIENT_HOOKS.md §2)."""
        if payload.get("hook_event_name") != "PostCompact":
            return None
        return Post_Compact(_text(payload.get("transcript_path")))

    # --- the second check (CONSTRUCT_INTERACTION §8) -------------------------

    @property
    def _wait(self) -> timedelta:
        return timedelta(seconds=self.boundary_wait)

    def _post_compact(self, event: Post_Compact) -> None:
        """For a session TAT reads, the hook is matched with a boundary of
        that session's: one timestamped within `boundary_wait` before it,
        else one the reading finds within `boundary_wait` after it, or the
        check fails.  A session TAT does not read yet is not checked."""
        session = self._sessions.get(event.transcript_path) if event.transcript_path is not None else None
        if session is None:
            return
        now = _now()
        session.boundaries = deque(when for when in session.boundaries if when >= now - self._wait)
        if session.boundaries:
            session.boundaries.popleft()
            return
        session.hooks.append(now)
        if self._poller is None:
            self._poller = self.ending.spawn(self._boundaries_appear())

    def _matched(self, session: _Session, when: datetime) -> None:
        """A boundary timestamped `when`, read in the session's transcripts:
        it matches the oldest hook waiting, if written within
        `boundary_wait` before that hook; else it waits for a hook, which
        takes it while it is that recent — a session's past, read with a
        file's first lines, matches nothing."""
        if session.hooks and when >= session.hooks[0] - self._wait:
            session.hooks.popleft()
        else:
            session.boundaries.append(when)

    async def _boundaries_appear(self) -> None:
        """The second check's wait, one task while any hook waits: every
        transcript of a session with a hook waiting is read each
        `boundary_poll`, and a hook unmatched for `boundary_wait` fails
        the check; whatever the reading raises ends the conversation, as
        on the hook path."""
        try:
            while True:
                for path, session in list(self._sessions.items()):
                    if not session.hooks:
                        continue
                    self._read_session(session)
                    if session.hooks and _now() - session.hooks[0] >= self._wait:
                        self._check_failed("post_compact_without_boundary",
                                           post_compact_without_boundary(self.boundary_wait),
                                           session=path, waited=self.boundary_wait, unmatched=len(session.hooks))
                        return
                if not any(session.hooks for session in self._sessions.values()):
                    return
                await asyncio.sleep(self.boundary_poll)
        except Exception as bug:
            self.ending.end(bug)
        finally:
            self._poller = None

    # --- the transcripts (CLIENT_HOOKS.md §2) -------------------------------

    def _read_transcript(self, agent: Agent, event: Announcement) -> None:
        """At an announcement, the agent's transcript: a `transcript_path`
        other than the previous announcement's is a compaction event, and
        the agent's file is found anew under it; the lines the file gained
        are read, and what the file holds for the agent is handed to it.
        When the main conversation's file is not found it cannot be
        served; a subagent whose file TAT has not yet found is served, its
        file read from the first announcement at which it exists
        (CLIENT_HOOKS.md §2); a file that can no longer be read, or a
        payload naming no transcript, refuses either."""
        reading = self._readings.get(agent.identity)
        try:
            if reading is None or reading.session != event.transcript_path:
                if event.transcript_path is None:
                    self._refuse(SAVES_NO_TRANSCRIPT, SAVES_NO_TRANSCRIPT_REASON, self.client, None)
                    return
                file = self._agent_file(Path(event.transcript_path), agent)
                if file is None and agent.main:
                    self._refuse(SAVES_NO_TRANSCRIPT, SAVES_NO_TRANSCRIPT_REASON, self.client, None)
                    return
                if reading is not None:     # the event at the path change, the file found anew under it
                    self._compaction(agent, "transcript_path_changed", previous=reading.session,
                                     current=event.transcript_path)
                    del self._readings[agent.identity]
                if file is None:
                    return                  # a subagent's file not written yet
                reading = self._readings[agent.identity] = _Reading(event.transcript_path,
                                                                    self._transcript(file))
            self._read(reading.file, self._session(reading.session))
        except OSError:                     # no file, or one TAT cannot read
            self._refuse(SAVES_NO_TRANSCRIPT, SAVES_NO_TRANSCRIPT_REASON, self.client, None)
            return
        self._handed(agent, reading)
        # to the millisecond, the transcript's own precision: a boundary written
        # in the same millisecond does not precede the announcement
        now = _now()
        reading.announced = now.replace(microsecond=now.microsecond // 1000 * 1000)

    def _handed(self, agent: Agent, reading: _Reading) -> None:
        """What the agent's file holds for it since its previous
        announcement, read by that announcement or by the second check:
        no event while nothing was served under the file, nothing having
        been shown under it; else the file found changed is the agent's
        compaction event, and so is each boundary read — unless its
        timestamp precedes the previous served announcement, the first
        check."""
        file = reading.file
        changed, pending = file.changed, file.pending
        file.changed, file.pending = False, []
        if reading.announced is None:
            return
        if changed:
            self._compaction(agent, "transcript_changed", file=str(file.path))
        for uuid, timestamp in pending:
            if timestamp < reading.announced:
                self._check_failed("boundary_before_previous_announcement",
                                   boundary_before_announcement(agent.identity), uuid=uuid,
                                   timestamp=timestamp.isoformat(),
                                   previous_announcement=reading.announced.isoformat())
                return
            self._compaction(agent, "compact_boundary", uuid=uuid)

    def _transcript(self, path: Path) -> _Transcript:
        transcript = self._transcripts.get(path)
        if transcript is None:
            transcript = self._transcripts[path] = _Transcript(path)
        return transcript

    def _session(self, transcript_path: str) -> _Session:
        """The session so named, read by TAT from its first announcement on."""
        session = self._sessions.get(transcript_path)
        if session is None:
            session = self._sessions[transcript_path] = _Session(Path(transcript_path))
        return session

    @staticmethod
    def _agent_file(transcript_path: Path, agent: Agent) -> Path | None:
        """The agent's own file (CLIENT_HOOKS.md §2): the main conversation's
        is `transcript_path`; a subagent's is `agent-<id>.jsonl` under
        `<transcript_path minus .jsonl>/subagents/`, at any depth.  None
        when there is no such file."""
        if agent.main:
            return transcript_path if transcript_path.is_file() else None
        subagents = transcript_path.with_suffix("") / "subagents"
        if not subagents.is_dir():
            return None
        return next(subagents.rglob(f"agent-{agent.identity}.jsonl"), None)

    def _read(self, transcript: _Transcript, session: _Session) -> None:
        """The complete lines the file gained since it was last read — a
        last line without its newline waits — and the `compact_boundary`
        lines among them, each not recorded before recorded, left for the
        file's agent, and matched against the session's hooks; the record
        `transcript_read`.  A file no longer holding what was read of it
        — another inode, or not ending where the reading stopped — is read
        again from its first line, and found changed."""
        with open(transcript.path, "rb") as file:
            inode = os.fstat(file.fileno()).st_ino
            if transcript.inode is not None and (
                    inode != transcript.inode or not _ends_with(file, transcript.offset, transcript.tail)):
                transcript.offset, transcript.changed = 0, True
            file.seek(transcript.offset)
            data = file.read()
        complete = data.rfind(b"\n") + 1
        lines = data[:complete].split(b"\n")[:-1]
        boundaries = _boundaries(lines)
        self.ending.log.agent.transcript_read(file=str(transcript.path), offset=transcript.offset,
                                              bytes=len(data), lines=len(lines),
                                              boundaries=[uuid for uuid, _ in boundaries])
        if complete:
            transcript.tail = data[:complete][-_TAIL:]
        transcript.offset, transcript.inode = transcript.offset + complete, inode
        for uuid, timestamp in boundaries:
            if uuid not in transcript.recorded:
                transcript.recorded.add(uuid)
                transcript.pending.append((uuid, timestamp))
                self._matched(session, timestamp)

    def _read_session(self, session: _Session) -> None:
        """Every transcript of the session read for the lines gained: the
        main conversation's file and each `.jsonl` under its directory
        (CLIENT_HOOKS.md §2).  A file that cannot be read is passed over
        here; an agent's own refuses at its announcement."""
        directory = session.path.with_suffix("")
        try:
            files = [session.path, *(directory.rglob("*.jsonl") if directory.is_dir() else ())]
        except OSError:
            return
        for path in files:
            try:
                self._read(self._transcript(path), session)
            except OSError:
                continue

    def _client_files(self, working_directory: Path, instructions: str) -> dict[str, str]:
        """CLIENT_HOOKS.md §2: the server entry; the environment, the
        permissions and sandbox settings of §5, and the hooks; the
        instructions."""
        agents = agent_directory(working_directory)
        def hook(script: str, matcher: str | None = None) -> dict[str, Any]:
            return self._hook(working_directory, script, matcher)
        settings = {
            "env": {"CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "0", "CLAUDE_CODE_STOP_HOOK_BLOCK_CAP": "0",
                    "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "0", "CLAUDE_CODE_FORCE_SESSION_PERSISTENCE": "1",
                    "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false"},
            "permissions": {"allow": ["Bash"], "deny": ["EnterWorktree"],
                            "blockReadsOutsideWorkingDirectories": True},
            "sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                        "network": {"allowAllUnixSockets": True, "allowedDomains": ["*"]},
                        "filesystem": {"denyRead": [str(working_directory), "/run"],
                                       "denyWrite": [str(agents / name) for name in CLIENT_FILE_NAMES]}},
            "hooks": {
                "PreToolUse": [hook("hook.py", TOOL_PREFIX + ".*"), hook("hook.py", self.interrupting_tool),
                               hook("guard.py", "Write|Edit|NotebookEdit|MultiEdit"),
                               hook("guard.py", "Agent|Task")],
                "Stop": [hook("hook.py")],
                "SubagentStop": [hook("hook.py")],
                "PostCompact": [hook("hook.py")],
                "WorktreeCreate": [hook("guard.py")]}}
        return {".mcp.json": _json({"mcpServers": {SERVER_NAME: {"type": "http", "url": self.url,
                                                                 "timeout": TOOL_TIMEOUT_SECONDS * 1000}}}),
                ".claude/settings.json": _json(settings),
                # the empty frontmatter block, which Claude Code drops, so no text is read as one
                **({self.instructions_file: "---\n---\n" + instructions} if instructions else {})}


class Codex_Server(TAT_Server):
    name = "codex"
    result_bound = 4 * (CODEX_RESULT_BUDGET - _codex_header_tokens(TOOL_TIMEOUT_SECONDS)) - RESULT_RESERVE
    client_name = "codex-mcp-client"
    measured_version = "0.175.0"
    call_key = "callId"
    announcement_answer = None              # Codex rejects a bare `allow`; nothing is needed
    interrupting_tool = "collaborationinterrupt_agent"
    experimental = {SANDBOX_STATE: {}}      # under which Codex sends the policy in force with every call
    skills_directory = ".codex/skills"
    written_whole = (skills_directory,)

    def _main_identity(self, payload: dict[str, Any]) -> str | None:
        return _text(payload.get("session_id"))     # the main conversation's own thread id

    def _announcing_agent(self, event: Announcement) -> None:
        """The announcement names no agent: the call does, by its thread
        (CLIENT_HOOKS.md §3)."""
        return None

    def agent_of_call(self, meta: Mapping[str, Any] | None) -> Agent | None:
        """The thread the call's `_meta.threadId` names (CONSTRUCT_INTERACTION
        §8), the main conversation when it is the session's own; created
        at the call."""
        announced, _ = self._take_announcement(meta)
        thread = _text((meta or {}).get("threadId"))
        if not announced or thread is None:
            return None
        return self._agent(thread, main=thread == _text((meta or {}).get("sessionId")), first="call")

    def _compaction_of_hook(self, payload: dict[str, Any]) -> Compaction | None:
        """`PreCompact` and `PostCompact` name the thread by `agent_id`, the
        main conversation when there is none; a `SessionStart` — configured
        for the sources that replace the context — is the main
        conversation's (CLIENT_HOOKS.md §1, §3)."""
        hook = payload.get("hook_event_name")
        if hook in ("PreCompact", "PostCompact"):
            return Compaction(self._known(self._identity(payload)),
                              "pre_compact" if hook == "PreCompact" else "post_compact")
        if hook == "SessionStart":
            return Compaction(self._known(self._main_identity(payload)), "session_start",
                              {"source": _text(payload.get("source"))})
        return None

    def _check_sandbox(self, request: Request) -> None:
        """The policy in force comes with every call under `SANDBOX_STATE`; a
        call whose policy is not the profile TAT configured — one without
        the key included — refuses the client (CLIENT_HOOKS.md §5,
        CONSTRUCT_INTERACTION §8)."""
        if self._working_directory is None:
            self.ending.end(TAT_InternalError("a call reached TAT before configure"))
            return
        if not sandbox_is_the_profile((request.meta or {}).get(SANDBOX_STATE), self._working_directory):
            self._refuse(f"TAT refuses this Codex session: its sandbox is not the one TAT configured. "
                         f"Start Codex in {self._working_directory / AGENTS} without a sandbox option.",
                         "Codex's sandbox is not the one TAT configured",
                         request.client, request.protocol_version, meta=request.meta)

    def _client_files(self, working_directory: Path, instructions: str) -> dict[str, str]:
        """CLIENT_HOOKS.md §3: the configuration with the instructions, for
        the main thread and for every subagent, the permission profile of §5,
        TAT's tools given to the model as direct model tools, the server
        entry, and each tool's output limit; the hooks."""
        resolver = resolver_entry(RESOLV_CONF)
        config = [
            "check_for_update_on_startup = false",
            'default_permissions = "tat-agent"',
            *([f"developer_instructions = {toml_string(instructions)}"] if instructions else []),
            "",
            "[features]",
            "code_mode_only_strict_3p_tools = false",
            "",
            "[features.multi_agent_v2]",
            "enabled = true",
            *([f"subagent_developer_instructions = {toml_string(instructions)}"] if instructions else []),
            "",
            "[features.code_mode]",
            f"direct_only_tool_namespaces = [{toml_string(TOOL_NAMESPACE)}]",
            "",
            "[permissions.tat-agent.filesystem]",
            '":minimal" = "read"',
            f'{toml_string(str(working_directory))} = "deny"',
            *([f'{toml_string(resolver)} = "read"'] if resolver is not None else []),
            "",
            '[permissions.tat-agent.filesystem.":workspace_roots"]',
            '"." = "write"',
            *(f'{toml_string(name)} = "read"' for name in CLIENT_FILE_NAMES),
            "",
            "[permissions.tat-agent.network]",
            "enabled = true",
            "",
            f"[mcp_servers.{SERVER_NAME}]",
            f"url = {toml_string(self.url)}",
            f"tool_timeout_sec = {TOOL_TIMEOUT_SECONDS}",
            f"tool_input_schema_max_bytes = {CODEX_SCHEMA_MAX_BYTES}",
            'default_tools_approval_mode = "approve"',
            "",
            *(line for name in self._tools
              for line in (f"[mcp_servers.{SERVER_NAME}.tools.{toml_string(name)}]",
                           f"output_token_limit = {CODEX_OUTPUT_TOKEN_LIMIT}", ""))]
        hook = self._hook(working_directory, "hook.py")
        hooks = {"hooks": {
            "PreToolUse": [self._hook(working_directory, "hook.py", TOOL_PREFIX + ".*"),
                           self._hook(working_directory, "hook.py", self.interrupting_tool)],
            "Stop": [hook], "SubagentStop": [hook],
            "SessionStart": [self._hook(working_directory, "hook.py", CONTEXT_REPLACED)],
            "PreCompact": [hook], "PostCompact": [hook]}}
        return {".codex/config.toml": "\n".join(config), ".codex/hooks.json": _json(hooks)}

    @staticmethod
    def advertised_schema(schema: JSON_Schema) -> JSON_Schema:
        """The model behind Codex reads a nested `children` item as `any`
        (CLIENT_HOOKS.md §3), so each class's `children` offers `GivenLater`
        alone; a list is still accepted."""
        return given_later_only(schema)

    @staticmethod
    def over_limit(text: str, is_error: bool, duration: float) -> Over | None:
        """CLIENT_HOOKS.md §3: the header Codex puts before the text and the
        text each cost a quarter of their UTF-8 bytes, rounded up, against
        a budget of 1.2 times the tool's `output_token_limit`, rounded up;
        an error result alike."""
        measure = _codex_header_tokens(duration) + _estimated_tokens(text)
        return Over(measure, CODEX_RESULT_BUDGET, "estimated tokens") if measure > CODEX_RESULT_BUDGET else None

    @staticmethod
    def launch_arguments(agent_directory: Path) -> list[str]:
        """CLIENT_HOOKS.md §3: project hooks run only under the flag and in a
        trusted project, so the agent directory is trusted at launch."""
        trust = f'projects={{{toml_string(str(agent_directory))}={{trust_level="trusted"}}}}'
        return ["--dangerously-bypass-hook-trust", "-c", trust]


def _json(value: Any) -> str:
    return json.dumps(value, indent=2) + "\n"


def _record(line: bytes) -> dict[str, Any]:
    """One transcript line as the JSON object it holds; a line that is no
    JSON object is nothing."""
    try:
        record = json.loads(line)
    except ValueError:
        return {}
    return record if isinstance(record, dict) else {}


def _boundaries(lines: Iterable[bytes]) -> list[tuple[str, datetime]]:
    """The `compact_boundary` lines among transcript lines (CLIENT_HOOKS.md
    §2), each by its `uuid` and its `timestamp`; one that carries either
    not breaks TAT's premise about the client.  The substring is tested
    first: a long transcript is not parsed line by line."""
    found: list[tuple[str, datetime]] = []
    for line in lines:
        if b'"compact_boundary"' not in line:
            continue
        record = _record(line)
        if record.get("type") != "system" or record.get("subtype") != "compact_boundary":
            continue
        uuid, timestamp = record.get("uuid"), record.get("timestamp")
        try:
            if not isinstance(uuid, str) or not isinstance(timestamp, str):
                raise ValueError
            when = datetime.fromisoformat(timestamp)
        except ValueError:
            raise TAT_InternalError("a compact_boundary line carries no uuid or no timestamp") from None
        found.append((uuid, when if when.tzinfo is not None else when.replace(tzinfo=timezone.utc)))
    return found


_TAIL = 256                             # the bytes before the offset by which a transcript is known again


def _ends_with(file: Any, offset: int, tail: bytes) -> bool:
    """Whether the open file still holds `tail` just before `offset`: false
    for one cut short or rewritten since it was read to there."""
    file.seek(max(offset - len(tail), 0))
    return file.read(len(tail)) == tail


# The subclass for each name `isabelle TAT_mcp -c` takes; the launcher
# refuses any other (MODULE_STRUCTURE §5).
SERVERS: dict[str, type[TAT_Server]] = {cls.name: cls for cls in (Claude_Code_Server, Codex_Server)}


class Result(NamedTuple):
    """What a tool's body came to, as the boundary decides it: the body's
    text — or the rendered `TAT_Error` — whether it is an error, the
    `TAT_Error`'s class when one refused the call, and the trailer the
    body asked for."""
    text: str
    is_error: bool
    class_: str | None
    trailer: Trailer | None


async def _run(tool: Tool, agent: Agent, arguments: dict[str, Any]) -> tuple[str, Trailer | None]:
    """The body: its text, and the trailer it asks for, None for a text alone."""
    answer = await tool.run(agent, arguments)   # a malformed tool fails as its body fails
    text, trailer = (answer.text, answer.trailer) if isinstance(answer, With_Trailer) else (answer, None)
    if not isinstance(text, str):
        raise TAT_InternalError(
            f"the body of `{tool.name}` returned a {type(text).__name__}, not a text")
    return text, trailer


def _composed(text: str, messages: list[str], trailer: str | None) -> str:
    """A tool result (CONSTRUCT_INTERACTION §5): the body's text, then the
    caller's messages, then the trailer, each separated from the one before
    by one blank line; a part that is empty is left out, and a plain result
    with no message is the body's text as it is."""
    for part in (*messages, *([] if trailer is None else [trailer])):
        if part:
            text = text.rstrip("\n") + "\n\n" + part if text else part
    return text


def _utf16_units(text: str) -> int:
    """The text's length as Claude Code counts it."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2   # a lone surrogate is one unit


def _call_tool_result(text: str, is_error: bool) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=is_error)


async def _answer(send: Any, status: int, body: bytes, content_type: str) -> None:
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", content_type.encode()),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


def _bind(port: int) -> socket.socket:
    """A socket bound to `port` — 0 for one the system assigns — and
    listening, the server's from its construction on (`served`); it listens
    here because under `SO_REUSEADDR` a bound socket that does not listen
    keeps no second bind off its port."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((HOST, port))
        sock.listen()
    except OSError as e:
        sock.close()
        raise TAT_StartupError(f"TAT cannot serve on {HOST}:{port}: {e.strerror}") from e
    return sock
