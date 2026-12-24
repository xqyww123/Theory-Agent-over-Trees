"""What a case that runs without Isabelle builds in place of the product's
start: a `Log` and an `Ending` on the case's temporary directory, and a
`Conversation` on them; `callbacks` in place of the ML side; a `Recorder`
in place of the RPC connection of an Isabelle that calls, and the RPC
host's cancellation of a task; a `Recording_Launcher` in place of the one
that started the RPC host.
`conftest.py`'s autouse fixture sets `directory` for every case, so no
`Log` ever writes into the repository.  `records` reads a log back, the
case's or a conversation's."""

import asyncio
import json
import logging
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from Isabelle_RPC_Host import Connection

from isabelle_theory_agent import isabelle_driver, toplevel
from isabelle_theory_agent.cluster.worker import Isabelle
from isabelle_theory_agent.jobs import Agent
from isabelle_theory_agent.launcher import Isabelle_Launcher, Launcher
from isabelle_theory_agent.log import Log
from isabelle_theory_agent.mcp_server import Ending
from isabelle_theory_agent.model import Conversation

LOGGER = "tat.test"
directory: Path | None = None           # the case's; set by conftest.py


def log() -> Log:
    """A `Log` into the case's temporary directory."""
    assert directory is not None, "a Log is built inside a case"
    directory.mkdir(exist_ok=True)
    return Log(directory, logging.getLogger(LOGGER))


def ending() -> Ending:
    return Ending(log())


def callbacks(monkeypatch, table: Mapping[str, Callable[[Any], Any]]) -> list[tuple[str, Any]]:
    """The ML side as a table of callbacks by name, each a function from its
    arguments to its answer: from here on `isabelle_driver.call` runs the
    one of its name.  A name the table does not hold is looked up in the
    one given before.  Returns the calls made to this table, `(name,
    arguments)` in order, each entered before its callback runs."""
    calls: list[tuple[str, Any]] = []
    before = isabelle_driver.call

    async def call(conversation, name, args):
        if name not in table:
            return await before(conversation, name, args)
        calls.append((name, args))
        return table[name](args)
    monkeypatch.setattr(isabelle_driver, "call", call)
    return calls


class Recorder(Connection):
    """The connection of an Isabelle on this machine that calls `launch_TAT`
    or `compile_TAT`: `calls`, its round trips, answered by `answer`;
    `lines`, what it was told to print; `served` once it was told that TAT
    serves, and `lock`, the lock's text at that moment, when the launcher may
    start the client; `goes()`, its end; the RPC host's logger, which the
    `Log` reports to."""
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.lines: list[str] = []
        self.served = asyncio.Event()
        self.lock: str | None = None
        self.client_addr = ("127.0.0.1", 0)
        self.server = cast(Any, SimpleNamespace(logger=logging.getLogger(LOGGER), host="127.0.0.1", port=0))
        self.callback_handler = None
        self._user_channel = asyncio.Queue()
        self._debug_buffer = None

    async def raw_callback(self, name: str, arg: Any) -> Any:
        if name != "log":
            self.calls.append((name, arg))
            return self.answer(name, arg)
        _, line = arg
        self.lines.append(line)
        if line.startswith("TAT is serving on "):
            _, log_directory = self.calls[0]                # `<working directory>/.tat/log/<start>`
            self.lock = (Path(log_directory).parents[2] / "tat.lock").read_text()
            self.served.set()

    def answer(self, name: str, arg: Any) -> Any:
        return None

    def goes(self) -> None:
        self._user_channel.put_nowait(None)

    def close(self) -> None:
        pass


def served(directory: Path, connection: Connection, port: int = 0, client: str = "claude-code",
           environment: Sequence[tuple[str, str]] = (), python_packages: Sequence[str] = (),
           launcher: Launcher | None = None):
    """`toplevel.served` as `launch_TAT` enters it for the Isabelle that
    calls on `connection`; with a `launcher` of the case's, that one is
    told."""
    return toplevel.served(str(directory), port, client, environment, launcher or Isabelle_Launcher(connection),
                           connection.server, Isabelle(connection, list(python_packages), 4))


class Recording_Launcher(Launcher):
    """A launcher that keeps what it is told, `told`: each message's name and
    its arguments, the log directory in place of the `Log`."""
    ending_bound = None

    def __init__(self) -> None:
        self.told: list[tuple[Any, ...]] = []

    async def log_directory(self, log: Log) -> None:
        self.told.append(("log_directory", log.directory))

    async def line(self, text: str) -> None:
        self.told.append(("line", text))

    async def serving(self, url: str, agent_directory: Path, launch_arguments: Sequence[str]) -> None:
        self.told.append(("serving", url, agent_directory, launch_arguments))

    async def build_base_heap(self) -> None:
        self.told.append(("build_base_heap",))

    async def ending(self, ended_by: BaseException) -> None:
        self.told.append(("ending", ended_by))

    async def cleaning_up(self) -> None:
        self.told.append(("cleaning_up",))


async def cancelled_by_the_host(task: asyncio.Task) -> None:
    """The RPC host cancelling the task, as when its connection closes."""
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def working_directory() -> Path:
    """The case's working directory, beside its log under the case's
    temporary directory: a `Theory`'s beginning makes its session's folder
    there, never in the repository."""
    assert directory is not None, "a working directory is built inside a case"
    path = directory.parent / "work"
    path.mkdir(parents=True, exist_ok=True)
    return path


def conversation(conn) -> Conversation:
    """A `Conversation` for a case that runs without Isabelle, whose round
    trips go to `conn`; it has no driver, as in a compile."""
    the_log = log()
    conv = Conversation(working_directory(), the_log, Ending(the_log))
    conv.connection = conn
    return conv


def agent(conversation: Conversation, identity: str = "main", main: bool = True) -> Agent:
    """The conversation's agent of that identity, created as the server
    would create it: the main conversation unless the case says otherwise."""
    return conversation.agents.setdefault(identity, Agent(identity, main))


def records(category: str, log_directory: Path | None = None) -> list[dict]:
    """The records of one category's file, each line parsed on its own
    (LOGGING.md §6); the case's log by default, none when the file is not
    there."""
    base = log_directory if log_directory is not None else directory
    assert base is not None, "a log directory: the case's, or a conversation's"
    path = base / f"{category}.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_bytes().split(b"\n") if line]


def events(category: str, log_directory: Path | None = None) -> list[str]:
    return [r["event"] for r in records(category, log_directory)]
