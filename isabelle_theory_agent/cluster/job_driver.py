"""`Job_Driver` (MODULE_STRUCTURE §4.7): what the framework asks of a driver,
its hooks, and what it does for one, the services, whose names begin with
`_`."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from collections.abc import Coroutine, Sequence
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Generic, TypeVar

from ..exceptions import TAT_MajorError, TAT_StartupError
from .settings import Job_Driver_Settings
from .worker import Machine, Worker, Worker_State

if TYPE_CHECKING:
    from ..jobs import Job
    from ..launcher import Launch
    from ..model import Conversation

S = TypeVar("S", bound=Job_Driver_Settings)

EXPLANATION_BOUND = 10.0                # the seconds `explain_loss` has


def did_not_connect(seconds: float) -> str:
    return f"did not connect within {seconds:g} {'second' if seconds == 1 else 'seconds'}"


def cannot_use(cluster: str, reason: str) -> TAT_StartupError:
    """The refusal of a configuration that is well formed."""
    return TAT_StartupError(f"TAT cannot use the {cluster} cluster: {reason}")


class Job_Driver(ABC, Generic[S]):
    """The machines and the workers of one conversation, and which worker
    runs each job.  Once the ending is entered, no hook is called but
    `close`."""

    def __init__(self, conversation: Conversation, settings: S):
        self.conversation = conversation
        self.settings = settings
        self.machines: list[Machine] = []
        self.workers: list[Worker] = []         # the released and the lost ones included

    @property
    def major(self) -> Worker:
        return self.workers[0]

    # -- the hooks ---------------------------------------------------------------

    @classmethod
    async def check(cls, settings: S, launch: Launch | None) -> None:
        """Refuse (`cannot_use`) a configuration that cannot work, before
        anything is touched.  `launch` is how the user started TAT, None
        when an Isabelle began the conversation without saying it."""

    @classmethod
    def summary(cls, settings: S) -> str:
        """The cluster in a few words, for the user; may be empty."""
        return ""

    @abstractmethod
    async def provision(self) -> None:
        """Start what runs from the beginning, the major first."""

    @abstractmethod
    async def start_workers(self, workers: Sequence[Worker]) -> None:
        """Launch a watchdog on each machine of `workers`; returns once they
        are launched."""

    @abstractmethod
    def schedule(self, job: Job) -> Worker | None:
        """The worker that `job` runs on, now; None: the driver keeps the job
        and assigns it later (`_assign`).  A `TAT_ClusterError` when no worker
        can ever run it.  Neither this nor a hook below waits: what must wait
        goes to `_spawn`."""

    @abstractmethod
    def on_job_withdrawn(self, job: Job) -> None:
        """A job that the driver keeps was cancelled."""

    def on_job_left_worker(self, job: Job, worker: Worker) -> None:
        """Its work ended there, or was cancelled."""

    def on_worker_connected(self, worker: Worker) -> None: ...

    async def explain_loss(self, worker: Worker) -> str | None:
        """Why the major was lost, where the driver can tell: the whole line
        for the user, in place of the framework's.  Changes nothing."""
        return None

    @abstractmethod
    async def close(self) -> None:
        """End what the driver launched: the ending's last act on the
        cluster."""

    # -- the services ------------------------------------------------------------

    def _assign(self, job: Job, worker: Worker) -> None:
        """`job`, which `schedule` kept, runs on `worker`."""
        sending = job._sending
        assert sending is not None and sending.worker is None
        worker._jobs[job] = None
        sending.kept, sending.worker = False, worker
        self.conversation.log.cluster.assigned(
            node=job.node_id, id=sending.id, worker=worker.id, queued=time.monotonic() - sending.since)
        sending.assigned.set_result(worker)

    def _replay_cost(self, job: Job, worker: Worker) -> float:
        """The seconds `worker` needs before it holds the state that `job`
        reads: none on the major, which holds every node's."""
        return 0.0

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
