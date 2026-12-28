"""The launcher of a conversation (MODULE_STRUCTURE §4.7): how it started
TAT, `Launch`, and the interface through which the conversation tells it
what its user should know, `Launcher`, with its two implementations:
`Channel`, the pipes of an `isabelle TAT` or `isabelle TAT_mcp` that started
this RPC host, and `Isabelle_Launcher`, the connection of an Isabelle that
called `TAT_Framework.start`.  A message to a launcher that is gone is
dropped.
"""

from __future__ import annotations

import asyncio
import json
import traceback
from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, NamedTuple

from Isabelle_RPC_Host import Connection

from . import isabelle_driver
from .exceptions import TAT_ClusterError, TAT_Interrupt, TAT_MajorError, TAT_StartupError
from .log import Log

if TYPE_CHECKING:
    from .mcp_server import Ending


class Launch(NamedTuple):
    """How the user started TAT: `TAT_LAUNCH`, which the launcher puts in
    the RPC host's environment as one JSON object."""
    working_directory: str
    port: int
    client: str
    cores: int                  # the machine's physical cores, as Isabelle counts them
    logic: str                  # the base heap
    directories: list[str]      # `-d`, absolute
    options: list[str]          # `-o`, as given
    plugins: list[str]          # the theories `TAT.sqlite` lists

    @classmethod
    def read(cls, environment: Iterable[tuple[str, str]]) -> Launch | None:
        """The one among the `TAT_` variables; None when it is not there."""
        text = dict(environment).get("TAT_LAUNCH")
        return cls(**json.loads(text)) if text else None


class Launcher(ABC):
    """Whom a conversation tells what its user should know."""

    # The seconds the end of the workers and of the driver may take; None: no bound
    ending_bound: ClassVar[float | None]

    def ends(self, ending: Ending) -> None:
        """From here on the launcher's end, and the user's, enter `ending`."""

    @abstractmethod
    async def log_directory(self, log: Log) -> None: ...

    @abstractmethod
    async def line(self, text: str) -> None:
        """A line to print."""

    @abstractmethod
    async def serving(self, url: str, agent_directory: Path, launch_arguments: Sequence[str]) -> None:
        """TAT serves on `url`.  `launch_arguments` are what the client is
        given before the user's arguments, in the agent directory
        (CLIENT_HOOKS.md §3)."""

    async def build_base_heap(self) -> None:
        """Returns once the base heap is built."""

    async def machines(self, labels: Sequence[str]) -> None:
        """What would stay running if this RPC host died now."""

    async def ending(self, ended_by: BaseException) -> None:
        """The conversation's end.  The first told counts."""

    async def cleaning_up(self) -> None:
        """The machines of the cluster are being released."""


class Isabelle_Launcher(Launcher):
    """The Isabelle that called `TAT_Framework.start`.  Its lines are
    ordinary output of the command that called.  Its end needs no word: the
    call returns, or raises what ended the conversation; and when the
    Isabelle goes, the RPC library cancels the call."""

    ending_bound = 30.0         # an attached RPC host outlives its Isabelle by as much

    def __init__(self, connection: Connection):
        self._connection = connection

    async def log_directory(self, log: Log) -> None:
        with suppress(ConnectionError):
            await isabelle_driver.log_directory(self._connection, log)
        await self.line(f"Log: {log.directory.absolute()}")

    async def line(self, text: str) -> None:
        with suppress(ConnectionError):
            await self._connection.writeln(text)

    async def serving(self, url: str, agent_directory: Path, launch_arguments: Sequence[str]) -> None:
        await self.line(f"TAT is serving on {url}")


class Channel(Launcher):
    """The launcher that started this RPC host.  What it is told goes to it
    as one JSON object a line.  From it come lines, each the answer to
    `build_base_heap`, and the end of file, which says that it ends the
    conversation or is dead."""

    ending_bound = None

    def __init__(self, from_launcher: int, to_launcher: int):
        """The descriptors of the two pipes, this object's from here on."""
        self._input = open(from_launcher, "rb", buffering=0)
        self._output = open(to_launcher, "w", encoding="utf-8")
        self._answered = asyncio.Event()                # `build_base_heap` is
        self._ending: Ending | None = None
        self._stopped: TAT_Interrupt | None = None      # the user ended the conversation
        self.ended_by: BaseException | None = None      # the end the launcher was told

    async def listen(self) -> None:
        """Read what comes from the launcher, to its end."""
        reader = asyncio.StreamReader()
        await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), self._input)
        while await reader.readline():
            self._answered.set()
        self.stop("the launcher's end of file")

    def stop(self, how: str) -> None:
        """The user ends the conversation: the end of file, SIGTERM or
        SIGHUP.  Nothing once the launcher was told of an end."""
        if self._stopped is not None or self.ended_by is not None:
            return
        self._stopped = TAT_Interrupt(how)
        if self._ending is not None:
            self._ending.end(self._stopped)

    def ends(self, ending: Ending) -> None:
        self._ending = ending
        if self._stopped is not None:                   # before there was anything to end
            ending.end(self._stopped)

    def _tell(self, **message: Any) -> None:
        with suppress(BrokenPipeError):
            print(json.dumps(message), file=self._output, flush=True)

    async def log_directory(self, log: Log) -> None:
        self._tell(log_directory=str(log.directory.absolute()))

    async def line(self, text: str) -> None:
        self._tell(line=text)

    async def serving(self, url: str, agent_directory: Path, launch_arguments: Sequence[str]) -> None:
        self._tell(serving={"url": url, "agent_directory": str(agent_directory),
                            "launch_arguments": list(launch_arguments)})

    async def build_base_heap(self) -> None:
        self._tell(build_base_heap=True)
        await self._answered.wait()

    async def machines(self, labels: Sequence[str]) -> None:
        self._tell(machines=list(labels))

    async def ending(self, ended_by: BaseException) -> None:
        if self.ended_by is not None:
            return
        self.ended_by = ended_by
        if isinstance(ended_by, (TAT_StartupError, TAT_MajorError, TAT_ClusterError)):
            message = str(ended_by)
        elif isinstance(ended_by, TAT_Interrupt):
            message = "Interrupt"
        else:
            message = "".join(traceback.format_exception(ended_by)).removesuffix("\n")
        self._tell(ending={"code": 2, "messages": [message]})

    async def cleaning_up(self) -> None:
        self._tell(cleaning_up=True)
