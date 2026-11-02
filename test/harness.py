"""The harness of the Isabelle-backed cases (ai-artifacts/TEST_HARNESS_PLAN.md
§3, §4): one RPC host in the test process, one `isabelle TAT_mcp` per run, a
fresh conversation per case through `TAT.reset`.  `conftest.py` builds one
`Harness` inside the session-scoped fixture and hands each case a `Handle`.
Also `tool`, under which a case holds an Isabelle tool of its own — the
launcher's cases in test_launcher.py, and `Harness.run_tool`.
"""

from __future__ import annotations

import asyncio
import fcntl
import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import termios
import traceback
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from contextlib import ExitStack, asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple, NoReturn

import anyio
import httpx
import pytest
from Isabelle_RPC_Host import Connection, Server, isabelle_remote_procedure
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client

from isabelle_theory_agent import isabelle_driver, toplevel
from isabelle_theory_agent.mcp_compat import MCP_MAJOR
from isabelle_theory_agent.mcp_server import (
    HOOK, HOST, PATH, SERVER_NAME, TOOL_PREFIX, Claude_Code_Server, Ending, TAT_Server)

PLUGIN = "Theory_Agent_over_Trees.Test_TAT_Framework"
PACKAGES = ["tat_test_plugin"]          # what the plugin's registrations name, deduplicated
DEADLINE = 120.0                        # a case's, in seconds; the marker may override it
STARTUP = 900.0                         # the first run on a machine may build the base heap
# a group that outlived SIGINT: after SIGTERM, before SIGKILL.  Above tat.scala's
# CLIENT_BOUND (10 s) plus Isabelle's own termination (about 2 s: up to 1 s for
# Prover.terminate, then about 1.1 s for Bash.Process.terminate), so that a
# tool ending its client on SIGTERM is never killed under it
TERMINATION = 15.0
JOIN = 5.0                              # the readers' join: after the group has exited, until its pipes are closed

# The client the suite is: Claude Code, at the version the subclass requires,
# its main conversation announcing every call (CONSTRUCT_INTERACTION §8).
CLIENT_INFO = types.Implementation(name=Claude_Code_Server.client_name,
                                   version=Claude_Code_Server.measured_version)
SESSION_ID = "6c1f0e4a-2b7d-4f3e-9a58-0d2c7b1e8f90"            # invented, as the payloads' other ids
TRANSCRIPT_PATH = f"/home/agent/.claude/projects/-work-TAT-agents/{SESSION_ID}.jsonl"   # named; no file there
MAX_CONCURRENT_CONSTRUCTION_JOBS = "7"  # the child's environment; `launch_TAT` sees the text arrive

# The MCP eras a client opens in (`client`): the handshake, and on mcp 2
# also 2026-07-28, which an mcp 1 server does not serve.  The Isabelle-backed
# cases' clients open in the last, Claude Code's against the installed server.
ERAS = ["handshake", "2026-07-28"] if MCP_MAJOR >= 2 else ["handshake"]
REVISION = {"handshake": "2025-11-25", "2026-07-28": "2026-07-28"}     # what such a client's requests carry
# a case of the 2026-07-28 era alone
requires_2026_07_28 = pytest.mark.skipif("2026-07-28" not in ERAS, reason="an mcp 1 server serves the handshake alone")


def claude_code(tool: str, tool_use_id: str, agent_id: str | None = None,
                tool_input: dict[str, Any] | None = None,
                transcript_path: str = TRANSCRIPT_PATH) -> dict[str, Any]:
    """Claude Code's `PreToolUse` on a TAT tool, in the measured shape
    (ai-artifacts/AGENT_CLIENTS_MEASURED.md) with invented ids: a
    subagent's carries `agent_id`, the main conversation's does not
    (CLIENT_HOOKS.md §2).  `transcript_path` is the main conversation's
    transcript, which the server reads (`transcript()` writes one)."""
    payload: dict[str, Any] = {
        "session_id": SESSION_ID, "transcript_path": transcript_path, "cwd": "/work/TAT.agents",
        "permission_mode": "default", "hook_event_name": "PreToolUse",
        "tool_name": TOOL_PREFIX + tool, "tool_input": tool_input or {}, "tool_use_id": tool_use_id,
        "mcp_server": {"name": SERVER_NAME, "source": "dynamic"}}
    if agent_id is not None:
        payload |= {"agent_id": agent_id, "agent_type": "general-purpose"}
    return payload


def transcript_line(type_: str, **fields: Any) -> str:
    """One line of a Claude Code transcript, in the measured shape: a record
    with its own `uuid` and `timestamp`."""
    record = {"type": type_, "uuid": str(uuid.uuid4()),
              "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds")
              .replace("+00:00", "Z"), **fields}
    return json.dumps(record) + "\n"


def compact_boundary(**fields: Any) -> str:
    """The one line a compaction appends to the compacting agent's transcript
    (CLIENT_HOOKS.md §2, AGENT_CLIENTS_MEASURED.md)."""
    return transcript_line("system", subtype="compact_boundary", **fields)


@contextmanager
def transcript() -> Generator[Path]:
    """A session directory holding the main conversation's transcript, as
    Claude Code has written it before the first announcement
    (AGENT_CLIENTS_MEASURED.md); yields the transcript's path, and removes
    the directory afterwards."""
    directory = Path(tempfile.mkdtemp(prefix="TAT-transcript-"))
    try:
        path = directory / f"{SESSION_ID}.jsonl"
        path.write_text(transcript_line("user"))
        yield path
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


# -- the tools a case starts: processes, process groups, pipes --------------------
#
# A process the harness starts leads a session and a process group of its
# own (`start_new_session`) and takes `SIGINT` as a terminal's foreground
# process does (`default_sigint`, its `preexec_fn`).  A signal to the group
# reaches the tool's bash — `lib/Tools/java` keeps one between the pid and
# the JVM — the JVM, and under `isabelle TAT` the client; never the Isabelle
# process, which Isabelle's `bash_process` starts under `setsid`, nor the
# attached RPC host: the JVM ends those (MODULE_STRUCTURE §5).  So the group,
# not the pid, is what has exited: the leader is that bash, which dies of a
# signal first.  Everything here reads `/proc`.

def default_sigint() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)


class Proc(NamedTuple):
    """A running process, as `/proc/<pid>/stat` shows it."""
    pid: int
    comm: str
    ppid: int
    pgrp: int


def proc(pid: int) -> Proc | None:
    """The running process with the pid: None for a pid without one, and for
    a zombie, which has exited and only waits to be reaped."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(errors="replace")   # `comm` is raw bytes, cut at 15
    except OSError:
        return None
    head, _, tail = stat.rpartition(")")          # the fields after the last `)`: state, ppid, pgrp, ...
    state, ppid, pgrp = tail.split()[:3]
    if state == "Z":
        return None
    return Proc(pid, head.partition("(")[2], int(ppid), int(pgrp))


def running(pid: int) -> bool:
    """Every "is running" check and every "is not running" assertion."""
    return proc(pid) is not None


def group(pgid: int) -> list[Proc]:
    """The running processes of the group."""
    found = (proc(int(entry)) for entry in os.listdir("/proc") if entry.isdigit())
    return [p for p in found if p is not None and p.pgrp == pgid]


def command_line(pid: int) -> str:
    """The process's command line; empty once it is gone."""
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().rstrip(b"\0").replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return ""


def named(processes: list[Proc]) -> str:
    """How processes are named in a failure: the pid and the command line,
    or the `comm` of one already gone."""
    return ", ".join(f"{p.pid} ({command_line(p.pid) or p.comm})" for p in processes)


def signal_group(process: subprocess.Popen[Any], sig: int) -> None:
    try:
        os.killpg(process.pid, sig)
    except ProcessLookupError:              # the group is gone already
        pass


async def group_exited(pgid: int, bound: float) -> list[Proc]:
    """The bounded wait on a group: `/proc` polled until no running process
    carries the group's id; the survivors at the bound, none when the group
    has exited."""
    with anyio.move_on_after(bound):
        while group(pgid):
            await asyncio.sleep(0.05)
    return group(pgid)


async def end_group(process: subprocess.Popen[Any], exited: asyncio.Future[Any]) -> None:
    """A group that outlived its wait after `SIGINT`: terminated — the JVM's
    shutdown hook ending the client and Isabelle's own termination of the
    Isabelle process — and, when a process of it still runs at the bound,
    killed as a group (not pid by pid: a reused pid cannot be hit, a late
    fork cannot be missed), so that the run always ends."""
    signal_group(process, signal.SIGTERM)
    if await group_exited(process.pid, TERMINATION):
        signal_group(process, signal.SIGKILL)
    await asyncio.wait({exited})                # unbounded: the waiting thread must end


class _Pipe:
    """One pipe of a tool, read by one task from the start into `data`, so
    that a full pipe never gates the exit; `more()` waits for the next
    bytes or the end.  An `Event`, not a shared future: a waiter cancelled
    by a deadline leaves the reader untouched."""

    def __init__(self, transport: asyncio.ReadTransport, reader: asyncio.StreamReader):
        self.data = bytearray()
        self.closed = False
        self._changed = asyncio.Event()
        self._transport = transport
        self.task = asyncio.ensure_future(self._fill(reader))

    @classmethod
    async def connected(cls, stream: Any) -> _Pipe:
        """The pipe of Popen's file object `stream`, its reader running."""
        reader = asyncio.StreamReader()
        transport, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), stream)
        return cls(transport, reader)

    async def _fill(self, reader: asyncio.StreamReader) -> None:
        try:
            while chunk := await reader.read(65536):
                self.data += chunk
                self._changed.set()
        finally:
            self.closed = True
            self._changed.set()

    async def more(self) -> None:
        self._changed.clear()
        await self._changed.wait()

    def text(self) -> str:
        return bytes(self.data).decode(errors="replace")

    def lines(self) -> list[str]:
        """The complete lines so far."""
        return self.text().split("\n")[:-1]

    def close(self) -> None:
        self.task.cancel()
        self._transport.close()


class Tool_Handle:
    """What a case holds inside `tool`'s block: `pid`, the leader's, which
    is the group's id; `exited`, the leader's exit code, shielded so that
    awaiting it cannot cancel the task `end_group` waits on (the rule the
    settlements follow); `signal_group`; and `line(stream, predicate)`, the
    only read inside the block.  After the block `stdout` and `stderr` are
    the complete texts; before it ends, reading either raises."""

    def __init__(self, argv: list[str], process: subprocess.Popen[bytes],
                 exited: asyncio.Task[int], pipes: dict[str, _Pipe]):
        self.argv = argv
        self.pid = process.pid
        self._process = process
        self._exited = exited
        self._pipes = pipes
        self._joined = False

    @property
    def exited(self) -> asyncio.Future[int]:
        """A shield of the leader's task, fresh at each read: a cancelled
        await leaves the task, and the next read, untouched."""
        return asyncio.shield(self._exited)

    def signal_group(self, sig: int) -> None:
        signal_group(self._process, sig)

    async def line(self, stream: str, predicate: Callable[[str], bool]) -> str:
        """The first line of `stream` (`stdout` or `stderr`) that satisfies
        `predicate`; the stream ending without one fails, with both texts."""
        pipe = self._pipes[stream]
        seen = 0
        while True:
            lines = pipe.lines()
            for line in lines[seen:]:
                if predicate(line):
                    return line
            seen = len(lines)
            if pipe.closed:
                raise AssertionError(f"{self.argv}'s {stream} ended without the line awaited\n{self.texts()}")
            await pipe.more()

    def texts(self) -> str:
        """Both texts as they stand, for a failure's report."""
        return "".join(f"--- {name} ---\n{pipe.text()}" for name, pipe in self._pipes.items())

    def _text(self, stream: str) -> str:
        if not self._joined:
            raise RuntimeError(f"{stream} is complete only after the tool's block")
        if stream not in self._pipes:
            raise RuntimeError(f"{stream} was not a pipe")
        return self._pipes[stream].text()

    @property
    def stdout(self) -> str:
        return self._text("stdout")

    @property
    def stderr(self) -> str:
        return self._text("stderr")


@asynccontextmanager
async def tool(argv: list[str], env: dict[str, str], stdin: Any = subprocess.DEVNULL,
               stdout: Any = None, terminal: int | None = None) -> AsyncGenerator[Tool_Handle]:
    """A tool started for the block, in a session and group of its own.
    `terminal`, a pty's slave, becomes the controlling terminal through
    `TIOCSCTTY` in the `preexec_fn`, which CPython runs after `setsid` — an
    inherited descriptor gives a session no terminal on its own, so this is
    what gives the tool one, whatever its stdin.  `stdout`, when given, is
    the child's stdout in place of the pipe; stderr is always the pipe.
    The block's exit, shielded on either path, is the contract: on the
    exceptional path (the deadline's cancellation, a failed assertion)
    `SIGINT` to the group first; the bounded group wait; `end_group` when a
    process still runs; the readers' join, bounded by `JOIN`, whose expiry
    fails naming the pipes still open (a process outside the group can
    hold them).  Then, on the normal path, the failure naming the
    survivors if there were any; on the exceptional path, both texts added
    to the exception as a note, and the re-raise."""
    def preexec() -> None:
        default_sigint()
        if terminal is not None:
            fcntl.ioctl(terminal, termios.TIOCSCTTY, 0)

    process = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.PIPE if stdout is None else stdout,
                               stderr=subprocess.PIPE, env=env, start_new_session=True, preexec_fn=preexec)
    with anyio.CancelScope(shield=True):   # one loop turn: a cancellation lands in the block, under its exit
        pipes = {name: await _Pipe.connected(stream)
                 for name, stream in (("stdout", process.stdout), ("stderr", process.stderr)) if stream is not None}
    exited = asyncio.ensure_future(asyncio.to_thread(process.wait))
    handle = Tool_Handle(argv, process, exited, pipes)

    async def settled(failed: bool) -> str:
        """The shielded part of the exit; the survivors' names, if any."""
        with anyio.CancelScope(shield=True):
            if failed:
                signal_group(process, signal.SIGINT)
            survivors = await group_exited(process.pid, TERMINATION)
            names = named(survivors)
            if survivors:
                await end_group(process, exited)
            else:
                await asyncio.wait({exited})
            _, pending = await asyncio.wait([pipe.task for pipe in pipes.values()], timeout=JOIN)
            still_open = [name for name, pipe in pipes.items() if pipe.task in pending]
            for pipe in pipes.values():
                pipe.close()
            handle._joined = True
            if still_open:
                raise AssertionError(f"{argv}'s {' and '.join(still_open)} still open {JOIN:g} s after its group "
                                     f"exited: a process outside the group holds it\n{handle.texts()}")
        return names

    try:
        yield handle
    except BaseException as exc:
        await settled(failed=True)
        exc.add_note(f"the output of {argv}:\n{handle.texts()}")
        raise
    survivors = await settled(failed=False)
    if survivors:
        raise AssertionError(f"a process was left in the group of {argv}: {survivors}\n{handle.texts()}")


async def run_tool(argv: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """The tool run to its exit: its code and both texts; nothing may be
    left in its group."""
    async with tool(argv, env) as handle:
        rc = await handle.exited
    return subprocess.CompletedProcess(argv, rc, handle.stdout, handle.stderr)


async def until(condition: Callable[[], bool], what: str, seconds: float = 10.0) -> None:
    """`condition` polled until it holds, under a deadline."""
    with deadline(seconds, what):
        while not condition():
            await asyncio.sleep(0.05)


@contextmanager
def deadline(seconds: float, what: str,
             on_expiry: Callable[[TimeoutError], None] | None = None) -> Generator[None]:
    """Every deadline: an expiry is one `TimeoutError` naming what expired,
    raised while the cancellation is being handled, so that what the block
    noted on the cancellation — a tool's texts — prints under it; `on_expiry`
    sees the error first."""
    with anyio.move_on_after(seconds) as scope:
        try:
            yield
        except asyncio.CancelledError:
            if not scope.cancel_called:
                raise
            expired = TimeoutError(f"{what} did not finish within {seconds:g} s")
            if on_expiry is not None:
                on_expiry(expired)
            raise expired


def hook_url(url: str) -> str:
    """`/hook` beside the endpoint `url`."""
    return url.removesuffix(PATH) + HOOK


async def post_hook(url: str, payload: Any) -> httpx.Response:
    """One payload posted to `/hook` as the hook script does (CLIENT_HOOKS.md
    §1): to the address itself, whatever proxy the environment names."""
    async with httpx.AsyncClient(trust_env=False) as http:
        return await http.post(url, json=payload)


class Announcing_Session(ClientSession):
    """An `mcp` client session that announces each tool call to `/hook`
    the way Claude Code's main conversation does — a `PreToolUse` payload
    in the measured shape, with an invented `tool_use_id` and the path of
    the transcript it keeps — and then sends the call with the matching
    `_meta` (CONSTRUCT_INTERACTION §8).  The announcement is answered the
    grant; one the ending answers 503 does not stop the call, as it does
    not stop an interactive client whose user allows it: the call is sent,
    and the ending answers it (RENDER_BASELINES §4)."""

    def __init__(self, read: Any, write: Any, url: str, transcript_path: Path, **kwargs: Any):
        super().__init__(read, write, **kwargs)
        self._hook_url = hook_url(url)
        self._transcript_path = str(transcript_path)

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None, *args: Any,
                        meta: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        tool_use_id = "toolu_" + uuid.uuid4().hex
        answer = await post_hook(self._hook_url, claude_code(name, tool_use_id, tool_input=arguments,
                                                             transcript_path=self._transcript_path))
        if answer.status_code == 200:
            assert answer.json() == Claude_Code_Server.announcement_answer, answer.text
        else:
            assert answer.status_code == 503, (answer, answer.text)
        return await super().call_tool(name, arguments, *args,
                                       meta={Claude_Code_Server.call_key: tool_use_id, **(meta or {})}, **kwargs)


@asynccontextmanager
async def client(url: str, era: str, client_info: types.Implementation = CLIENT_INFO,
                 transcript_path: Path | None = None, announcing: bool = True) -> AsyncGenerator[ClientSession]:
    """An `mcp` client session on the endpoint, opened in `era` (`ERAS`) as
    Claude Code opens it — `initialize` in the handshake era,
    `server/discover` on 2026-07-28 — stating `client_info`.  It announces
    its calls as the main conversation whose transcript is
    `transcript_path` — one of its own when none is given — unless
    `announcing` is false, when the test announces them.  Two clients of
    one conversation share a transcript: another path would read as
    `/clear` (CLIENT_HOOKS.md §2)."""
    with ExitStack() as stack:
        async with streamable_http_client(url) as (read, write, *_):
            if announcing:
                if transcript_path is None:
                    transcript_path = stack.enter_context(transcript())
                session = Announcing_Session(read, write, url, transcript_path, client_info=client_info)
            else:
                session = ClientSession(read, write, client_info=client_info)
            async with session:
                opened: Any = session                   # `discover` is mcp 2's
                await (session.initialize() if era == "handshake" else opened.discover())
                yield session


def envelope(era: str, client_info: types.Implementation | None = CLIENT_INFO) -> dict[str, Any]:
    """The keys the SDK client stating `client_info` adds to every
    request's `_meta` in `era`: the envelope on 2026-07-28 — without
    `clientInfo` for None — none in the handshake era."""
    if era == "handshake":
        return {}
    keys: dict[str, Any] = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                            "io.modelcontextprotocol/clientCapabilities": {}}
    if client_info is not None:
        keys["io.modelcontextprotocol/clientInfo"] = {"name": client_info.name, "version": client_info.version}
    return keys


async def post_2026_07_28(url: str, method: str, params: dict[str, Any] | None = None, *,
                          client_info: types.Implementation | None = CLIENT_INFO, meta: dict[str, Any] | None = None,
                          request_id: int | None = 1) -> httpx.Response:
    """One 2026-07-28 request over raw HTTP, for what no SDK client sends:
    `params` with the envelope stating `client_info`, `meta` laid over it,
    and the headers the revision asks for; a notification when
    `request_id` is None."""
    body: dict[str, Any] = {"jsonrpc": "2.0", "method": method,
                            "params": {**(params or {}), "_meta": envelope("2026-07-28", client_info) | (meta or {})}}
    if request_id is not None:
        body["id"] = request_id
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2026-07-28",
               "Mcp-Method": method} | ({"Mcp-Name": params["name"]} if params and "name" in params else {})
    async with httpx.AsyncClient(trust_env=False) as http:
        return await http.post(url, json=body, headers=headers)


def text_of(result) -> str:
    """A tool result's text; one text block is what every tool answers."""
    assert len(result.content) == 1 and result.content[0].type == "text", result.content
    return result.content[0].text


def mcp_field(model: Any, name: str) -> Any:
    """The field `name` of an `mcp` model, `is_error` or `input_schema`,
    which mcp 1 spells in camelCase."""
    if MCP_MAJOR < 2:
        first, *rest = name.split("_")
        name = first + "".join(word.capitalize() for word in rest)
    return getattr(model, name)


def server_capabilities(session: Any) -> Any:
    """The capabilities the server stated as `session` opened; mcp 1 names
    the reader differently."""
    return session.server_capabilities if MCP_MAJOR >= 2 else session.get_server_capabilities()


Cancel = Callable[["asyncio.Task[Any]"], Awaitable[None]]


@asynccontextmanager
async def cancelling(server: TAT_Server, session: ClientSession) -> AsyncGenerator[Cancel]:
    """Entered before a tool call of `session`'s: yields what cancels that
    call in flight, returning once the cancellation has reached TAT's
    handler (CONSTRUCT_INTERACTION §3.4).  On mcp 2 the call is abandoned,
    which makes the measured clients' gesture of the session's era —
    `notifications/cancelled` in the handshake era, the stream closed on
    2026-07-28 — and a watcher beside the handler, cancelled with the
    handler's enclosing scopes, tells when the cancellation reached it.  On
    mcp 1, whose client sends nothing for an abandoned call,
    `notifications/cancelled` is sent by hand, and the SDK's answer, given
    once it has cancelled the handler's scope, tells it."""
    if MCP_MAJOR >= 2:
        reached = asyncio.Event()

        async def watcher(context: Any, call_next: Any) -> Any:
            if context.method != "tools/call":
                return await call_next(context)
            answered = False

            async def watch() -> None:
                try:
                    await anyio.sleep_forever()
                finally:
                    if not answered:
                        reached.set()
            async with anyio.create_task_group() as group:
                group.start_soon(watch)
                try:
                    return await call_next(context)
                finally:
                    answered = True
                    group.cancel_scope.cancel()

        async def abandoned(call: asyncio.Task[Any]) -> None:
            call.cancel()
            await asyncio.wait({call})
            await reached.wait()
        app: Any = server._manager.app
        middleware: list[Any] = app.middleware
        middleware.append(watcher)
        try:
            yield abandoned
        finally:
            middleware.remove(watcher)
        return

    from mcp.shared.exceptions import McpError
    untyped: Any = session
    request_id = untyped._request_id                   # the id the call takes

    async def cancelled_by_hand(call: asyncio.Task[Any]) -> None:
        untyped_types: Any = types
        await session.send_notification(untyped_types.ClientNotification(untyped_types.CancelledNotification(
            method="notifications/cancelled", params=untyped_types.CancelledNotificationParams(requestId=request_id))))
        try:
            await call
        except McpError as answer:
            assert str(answer) == "Request cancelled", answer
        else:
            raise AssertionError("the SDK did not answer the cancelled call")
    yield cancelled_by_hand


class Next(BaseException):
    """`Harness.await_ending` ends the conversation the harness is serving;
    the loop goes round.  The only ending that does."""


class Suite_Over(Exception):
    """The suite has run its last Isabelle-backed case: the loop's end,
    through the product's own ending chain (an `Exception`, which the host
    writes back to the ML side as its traceback)."""


class Run_Ended(Exception):
    """The Isabelle-backed part of the run ended for another reason: the
    cause is `__cause__`, the text names the case and carries the child's
    output as it stands when the exception is rendered.  Every wait of the
    harness raises it first."""

    def __init__(self, text: str, output: Callable[[], str]):
        super().__init__(text)
        self.text, self.output = text, output

    def __str__(self) -> str:
        return f"{self.text}\n--- isabelle TAT_mcp's output ---\n{self.output()}"


class Request:
    """One conversation: its working directory, the case's node id and the
    two settlements — the hand-over, which the case's setup awaits, and
    `ended`, which its teardown awaits; both carry success values only."""

    def __init__(self, working_directory: Path, nodeid: str):
        loop = asyncio.get_running_loop()
        self.working_directory = working_directory
        self.nodeid = nodeid
        self.handed_over: asyncio.Future[Handle] = loop.create_future()
        self.ended: asyncio.Future[None] = loop.create_future()
        self.successor: Handle | None = None    # the handle `restart()` returned
        self.transcripts = ExitStack()          # the conversation's one transcript, once a client asks
        self.transcript_path: Path | None = None


class Handle:
    """What a case gets.  Every attribute is read through one guard: a
    handle has ended exactly when its request is no longer the one the
    harness is serving, and then every read raises — the recorded
    `Run_Ended` when there is one, else a sentence naming the successor."""

    def __init__(self, harness: Harness, request: Request, **fields: Any):
        self.__dict__.update(_harness=harness, _request=request, _fields=fields)

    def _live(self) -> tuple[Harness, Request]:
        harness, request = self.__dict__["_harness"], self.__dict__["_request"]
        if harness.serving is None or harness.serving[0] is not request:
            harness.raise_if_ended()
            raise RuntimeError("this conversation has ended"
                               + ("; use the handle `restart()` returned"
                                  if request.successor is not None else ""))
        return harness, request

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        self._live()
        try:
            return self.__dict__["_fields"][name]
        except KeyError:
            raise AttributeError(name) from None

    @asynccontextmanager
    async def client(self) -> AsyncGenerator[ClientSession]:
        """A client of this conversation; every client of it announces under
        the conversation's one transcript."""
        _, request = self._live()
        if request.transcript_path is None:
            request.transcript_path = request.transcripts.enter_context(transcript())
        async with client(self.url, ERAS[-1], transcript_path=request.transcript_path) as session:
            yield session

    async def restart(self) -> Handle:
        """End this conversation, and once it has ended — the directory's
        lock is released only then — begin the next on the same working
        directory (ARCHITECTURE §9): the returned handle's."""
        harness, request = self._live()
        await harness.await_ending()
        request.successor = await harness.converse(request.working_directory, request.nodeid)
        return request.successor


class Harness:
    """One per run.  Holds everything shared — the host, its `run_server`
    task, the child and its exit task, the request queue, the record of the
    end of the Isabelle-backed part of the run — as attributes; nothing
    lives at module scope."""

    def __init__(self, logger: logging.Logger, directory: Path, plugin: str = PLUGIN,
                 registered: list[str] = PACKAGES, packages: list[str] | None = None,
                 logic: str | None = None):
        loop = asyncio.get_running_loop()
        self.logger = logger
        self.plugin = plugin                                # what `TAT_new -P` records
        self.registered = registered                        # what the plugin's registrations name: the wire's packages
        self.packages = registered if packages is None else packages   # what the conversations load
        self.logic = logic                                  # `isabelle TAT_mcp`'s -l (the base heap)
        self.launcher_directory = directory / "launcher"    # what `isabelle TAT_mcp` is started on
        self.log_path = directory / "isabelle_TAT_mcp.log"
        self.port = free_port()                             # the conversations' MCP port
        self.host_address = f"{HOST}:{free_port()}"         # the RPC host's
        self.requests: asyncio.Queue[Request | None] = asyncio.Queue()
        self.launched: asyncio.Future[None] = loop.create_future()
        self.run_end: asyncio.Future[BaseException] = loop.create_future()   # the record
        self.serving: tuple[Request, Ending] | None = None
        self.last_taken: Request | None = None              # the request the loop took last
        self.server = Server(self.host_address, logger)
        self.server_task: asyncio.Task[None] | None = None
        self.child: subprocess.Popen[bytes] | None = None
        self.child_exit: asyncio.Task[int] | None = None

    # -- the record of the end of the Isabelle-backed part of the run --------

    def end_run(self, cause: BaseException) -> None:
        """Enter the record; the first entry wins.  Any cause but `Suite_Over`
        also ends the conversation being served and signals the child: the
        run has failed, and a signal is the only thing that stops a running
        ML callback."""
        if self.run_end.done():
            return
        if isinstance(cause, Suite_Over):
            self.run_end.set_result(cause)
            return
        taken = self.last_taken
        if taken is None:
            when = "before any conversation"
        elif not taken.handed_over.done():
            when = f"while beginning {taken.nodeid}'s conversation"
        elif not taken.ended.done():
            when = f"during {taken.nodeid}"
        else:
            when = f"between conversations, after {taken.nodeid}"
        ended = Run_Ended(f"the Isabelle-backed part of the run ended {when}: "
                          f"{type(cause).__name__}: {cause}", self.child_output)
        ended.__cause__ = cause
        self.run_end.set_result(ended)
        self.end_conversation(ended)
        self.signal_child(signal.SIGINT)

    def raise_if_ended(self) -> None:
        """Raise the recorded `Run_Ended`, if there is one — afresh, so that
        its traceback does not grow with every case that reports it."""
        if self.run_end.done() and isinstance(self.run_end.result(), Run_Ended):
            raise self.run_end.result().with_traceback(None)

    def _child_done(self, task: asyncio.Task[int]) -> None:
        try:
            if task.cancelled():
                return
            self.end_run(RuntimeError(f"isabelle TAT_mcp exited with code {task.result()}"))
        except Exception:                       # a done-callback must not raise
            self.logger.exception("the child's exit could not be recorded")

    def _server_done(self, task: asyncio.Task[None]) -> None:
        try:
            if not task.cancelled() and task.exception() is not None:
                self.end_run(RuntimeError(f"the host could not serve on {self.host_address}: "
                                          f"{task.exception()!r}"))
        except Exception:
            self.logger.exception("the host's failure could not be recorded")

    # -- the two helpers -------------------------------------------------------

    async def wait(self, settlement: asyncio.Future[Any]) -> Any:
        """The only way the harness waits for a settlement: raced against
        the record, which wins when it holds `Run_Ended`; the settlement is
        never awaited directly (a deadline would cancel it)."""
        await asyncio.wait({settlement, self.run_end}, return_when=asyncio.FIRST_COMPLETED)
        self.raise_if_ended()
        return settlement.result()

    @contextmanager
    def deadline(self, seconds: float, what: str) -> Generator[None]:
        """Every deadline of the harness: an expiry enters the record."""
        with deadline(seconds, what, on_expiry=self.end_run):
            yield

    # -- the conversation the harness is serving -------------------------------

    def end_conversation(self, ended_by: BaseException) -> Request | None:
        """End the conversation being served, if any, and answer its
        request; waiting on its `ended` is the caller's business."""
        if self.serving is None:
            return None
        request, ending = self.serving
        ending.end(ended_by)
        return request

    async def await_ending(self) -> None:
        """End the conversation being served with `Next` and wait until it
        has ended — the case's teardown, and the first half of `restart()`."""
        request = self.end_conversation(Next())
        if request is None:
            self.raise_if_ended()
            raise AssertionError("no conversation is being served")
        with self.deadline(DEADLINE, f"the ending of {request.nodeid}'s conversation"):
            await self.wait(request.ended)

    async def converse(self, working_directory: Path, nodeid: str) -> Handle:
        """The next conversation, on the directory given, for the case named."""
        self.raise_if_ended()
        request = Request(working_directory, nodeid)
        self.requests.put_nowait(request)
        with self.deadline(DEADLINE, f"the hand-over to {nodeid}"):
            return await self.wait(request.handed_over)

    # -- the procedure -----------------------------------------------------------

    async def launch_TAT(self, arg: list[Any], connection: Connection) -> NoReturn:
        """What the ML side calls under the product's wire name: one
        conversation per request, `TAT.reset` first, until the suite is over."""
        # the wire delivers a list; the child is started without -c, so the
        # default client arrives, and with the bound in its environment
        packages, launcher_directory, port, client, max_concurrent_construction_jobs = arg
        assert packages == self.registered, packages
        packages = self.packages
        assert (launcher_directory, port, client, max_concurrent_construction_jobs) == \
            (str(self.launcher_directory), self.port, Claude_Code_Server.name,
             MAX_CONCURRENT_CONSTRUCTION_JOBS), arg
        self.launched.set_result(None)
        try:
            while True:
                request = await self.requests.get()
                if request is None:
                    raise Suite_Over("the suite has run its last Isabelle-backed case")
                self.last_taken = request
                try:
                    await isabelle_driver.reset(connection)
                    async with toplevel.served(packages, str(request.working_directory), port, client,
                                               max_concurrent_construction_jobs, connection
                                               ) as (forest, loaded, server):
                        self.serving = (request, forest.conversation.ending)
                        request.handed_over.set_result(Handle(
                            self, request, forest=forest, url=server.url,
                            working_directory=request.working_directory,
                            log=forest.conversation.log))
                        await server.serve()
                except Next:
                    pass
                finally:                                    # no await here
                    self.serving = None
                    request.transcripts.close()
                request.ended.set_result(None)              # the Next path only
        except BaseException as cause:
            self.end_run(cause)
            raise

    # -- the three stages: their starts, and their releases in reverse (§4) ------

    def start_host(self) -> None:
        """Stage 1: the host serving, and the harness's `launch_TAT` under
        the product's wire name.  Released by the `Server`'s own context
        manager."""
        self.server_task = asyncio.ensure_future(self.server.run_server())
        self.server_task.add_done_callback(self._server_done)
        isabelle_remote_procedure("launch_TAT")(self.launch_TAT)

    async def start_child(self) -> None:
        """Stage 2: `isabelle TAT_mcp` on a directory that carries the plugin
        list, its output to one log, its exit as a task."""
        await asyncio.to_thread(subprocess.run,
                                ["isabelle", "TAT_new", "-P", self.plugin, str(self.launcher_directory)],
                                check=True)
        options = ["-p", str(self.port)] + (["-l", self.logic] if self.logic else [])
        with self.log_path.open("wb") as log:
            self.child = subprocess.Popen(
                ["isabelle", "TAT_mcp", *options, str(self.launcher_directory)],
                stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, "RPC_Host": self.host_address,
                     "TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS": MAX_CONCURRENT_CONSTRUCTION_JOBS,
                     "AOA_ALLOW_NONINTERACTIVE": "no"},   # no language model: AoA's gate shut for the child
                start_new_session=True, preexec_fn=default_sigint)
        self.child_exit = asyncio.ensure_future(asyncio.to_thread(self.child.wait))
        self.child_exit.add_done_callback(self._child_done)

    async def run_tool(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        """An `isabelle` tool of a case's own, beside the child and on the
        run's RPC host (`tool`'s contract: when the caller's wait ends
        first — the case's deadline — the group is ended as the child's is;
        nothing may be left in it either way)."""
        return await run_tool(argv, {**os.environ, "RPC_Host": self.host_address, "AOA_ALLOW_NONINTERACTIVE": "no"})

    async def await_launch(self) -> None:
        """Stage 3: the harness's `launch_TAT` called.  The child's exit and
        a `run_server` failure reach the record and end this wait as
        themselves; an expiry is reported as the record too, with the
        child's output."""
        try:
            with self.deadline(STARTUP, "isabelle TAT_mcp's start"):
                await self.wait(self.launched)
        except TimeoutError:
            self.raise_if_ended()
            raise

    def child_output(self) -> str:
        try:
            return self.log_path.read_text(errors="replace")
        except OSError:
            return ""

    def signal_child(self, sig: int) -> None:
        if self.child is not None:              # None: a host that could not bind, no child yet
            signal_group(self.child, sig)

    async def await_child(self, what: str) -> int:
        """The child's exit — not a settlement: waited on alone, whatever
        the record holds, so that after `Run_Ended` the child is still waited
        for and checked."""
        assert self.child_exit is not None
        with self.deadline(DEADLINE, what):
            await asyncio.wait({self.child_exit})
        return self.child_exit.result()

    async def release_run(self) -> None:
        """Stage 3's: the run's end through the product's ending chain."""
        self.raise_if_ended()
        self.requests.put_nowait(None)
        rc = await self.await_child("isabelle TAT_mcp's exit after the suite")
        self.raise_if_ended()
        over = self.run_end.result()
        echoed = "*** " + traceback.format_exception_only(over)[-1].rstrip("\n")
        output = self.child_output()
        assert rc == 2 and echoed in output, (rc, output)       # an exception: 2 (MODULE_STRUCTURE §5)

    async def release_child(self) -> None:
        """Stage 2's: a child still alive is signalled and waited for —
        `SIGINT`, as at a terminal; a child that outlives the wait is
        ended (`end_group`).  Nothing may be left in the child's process
        group."""
        assert self.child is not None and self.child_exit is not None
        if not self.child_exit.done():
            self.signal_child(signal.SIGINT)
            try:
                await self.await_child("isabelle TAT_mcp's exit after SIGINT")
            except TimeoutError as expired:
                await end_group(self.child, self.child_exit)
                raise expired
        survivors = group(self.child.pid)
        assert not survivors, f"a process is left in isabelle TAT_mcp's group: {named(survivors)}"
