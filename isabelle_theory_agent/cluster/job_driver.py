"""`Job_Driver` (MODULE_STRUCTURE §4.7): what the framework asks of a driver,
its hooks, and what it does for one, the services, whose names begin with
`_`."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Coroutine, Sequence
from contextlib import suppress
from typing import TYPE_CHECKING, Any, ClassVar, Generic, TypeVar

from ..exceptions import TAT_MajorError
from .settings import Job_Driver_Settings
from .worker import Machine, Worker, Worker_State

if TYPE_CHECKING:
    from ..model import Conversation

S = TypeVar("S", bound=Job_Driver_Settings)

EXPLANATION_BOUND = 10.0                # the seconds `explain_loss` has


def did_not_connect(seconds: float) -> str:
    return f"did not connect within {seconds:g} {'second' if seconds == 1 else 'seconds'}"


class Job_Driver(ABC, Generic[S]):
    """The machines and the workers of one conversation.  Once the ending
    is entered, no hook is called but `close`."""

    cluster: ClassVar[str]              # its name in the configuration

    def __init__(self, conversation: Conversation, settings: S):
        self.conversation = conversation
        self.settings = settings
        self.machines: list[Machine] = []
        self.workers: list[Worker] = []         # the released and the lost ones included

    @property
    def major(self) -> Worker:
        return self.workers[0]

    # -- the hooks ---------------------------------------------------------------

    @abstractmethod
    async def provision(self) -> None:
        """Start what runs from the beginning, the major first."""

    @abstractmethod
    async def start_workers(self, workers: Sequence[Worker]) -> None:
        """Launch a watchdog on each machine of `workers`; returns once they
        are launched."""

    async def explain_loss(self, worker: Worker) -> str | None:
        """Why the major was lost, where the driver can tell: the whole line
        for the user, in place of the framework's.  Changes nothing."""
        return None

    @abstractmethod
    async def close(self) -> None:
        """End what the driver launched: the ending's last act on the
        cluster."""

    # -- the services ------------------------------------------------------------

    def _lost(self, worker: Worker, reason: str = "connection closed", head: str | None = None) -> None:
        """The one path of every loss and every failed start of the major,
        which ends the conversation.  Acts once per worker.  The line says
        `head`, by default what the worker's state tells, then `reason`."""
        if worker.state in (Worker_State.RELEASED, Worker_State.LOST):
            return
        if head is None:
            head = "cannot be started: " if worker.state is Worker_State.STARTING else "was lost: "
        worker.state = Worker_State.LOST
        line = f"TAT's major Isabelle process on machine {worker.machine.label} {head}{reason}; TAT stops"
        self.conversation.log.cluster.worker_lost(id=worker.id, reason=reason, message=line)
        if worker._connection is not None:
            worker._connection.close()

        async def end() -> None:
            explained = None
            with suppress(TimeoutError):
                async with asyncio.timeout(EXPLANATION_BOUND):
                    explained = await self.explain_loss(worker)
            self.conversation.ending.end(TAT_MajorError(explained or line))
        self._spawn(end())

    def _release(self, worker: Worker) -> None:
        """Answer the worker's call: it is no longer needed."""
        if worker.state in (Worker_State.STARTING, Worker_State.CONNECTED):
            worker.state = Worker_State.RELEASED
            worker._released.set()
            self.conversation.log.cluster.worker_released(id=worker.id)

    def _spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        """`work` as a task of the conversation's, cancelled when the ending
        is entered; an exception escaping it ends the conversation."""
        ending = self.conversation.ending

        def done(task: asyncio.Task[None]) -> None:
            if not task.cancelled() and (bug := task.exception()) is not None:
                ending.end(bug)
        task = ending.spawn(work)
        task.add_done_callback(done)
        return task
