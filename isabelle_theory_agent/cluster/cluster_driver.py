"""`Cluster_Driver` (MODULE_STRUCTURE §4.7): what the driver of every
cluster needs — the watchdog of the RPC host's own machine, what the
watchdogs report, the ending, and the queue of jobs and their placement —
and the two procedures that a watchdog and a worker call and that stay open
while each is needed."""

from __future__ import annotations

import asyncio
import heapq
import json
import math
import os
import signal
import socket
import tempfile
import time
from collections.abc import Sequence
from contextlib import suppress
from typing import IO, TYPE_CHECKING, Any, ClassVar, TypeVar, get_args

from Isabelle_RPC_Host import Connection, Server, isabelle_remote_procedure

from .. import isabelle_driver
from ..exceptions import TAT_ClusterError
from ..jobs import Construction_Job, Job, Load, Threads
from ..launcher import Launch, Launcher
from ..log import current_agent, current_call
from .job_driver import Job_Driver, did_not_connect
from .settings import Cluster_Settings
from .worker import Isabelle, Machine, Worker, Worker_State, until

if TYPE_CHECKING:
    from ..model import Conversation

C = TypeVar("C", bound=Cluster_Settings)

LOCAL = "local"                         # the RPC host's own machine, in a place
STDERR_LINES = 20                       # of a watchdog that was not accepted, for the user
ROUNDING = 1e-9                         # the cores that sums of shares may be off by

# The drivers a configuration can select, by the name it calls each
selectable: dict[str, type[Cluster_Driver[Any]]] = {}
# The drivers of this process's conversations, for the two procedures below
_drivers: set[Cluster_Driver[Any]] = set()


def runs_here(connection: Connection) -> bool:
    """Whether an Isabelle runs on the RPC host's machine: the address its
    connection comes from is one of this machine's, to which a socket can be
    bound."""
    address = connection.client_addr[0]
    with socket.socket(socket.AF_INET6 if ":" in address else socket.AF_INET) as probe:
        try:
            probe.bind((address, 0))
        except OSError:
            return False
        return True


class Cluster_Driver(Job_Driver[C]):
    """A class derived from this one that defines `cluster` can be selected by
    a configuration.  Its settings type is the argument it gives this class,
    or the one it sets, else its base's."""

    cluster: ClassVar[str]              # its name in the configuration
    settings_type: ClassVar[type[Cluster_Settings]]

    def __init_subclass__(cls, **keywords: Any) -> None:
        super().__init_subclass__(**keywords)
        for base in cls.__dict__.get("__orig_bases__", ()):
            for argument in get_args(base):
                if isinstance(argument, type) and issubclass(argument, Cluster_Settings):
                    cls.settings_type = argument
        if "cluster" in cls.__dict__:
            selectable[cls.cluster] = cls

    def __init__(self, conversation: Conversation, settings: C, launcher: Launcher, server: Server,
                 launch: Launch | None, adopted: Isabelle | None):
        """`server` is the RPC host's, which the processes of its own machine
        dial; `launch` how the user started TAT, from which workers are
        started, None only with `adopted`, the Isabelle that called and is
        the major."""
        super().__init__(conversation, settings)
        self._launcher = launcher
        self._server = server
        self._launch = launch
        self._adopted = adopted
        self._local_watchdog: asyncio.subprocess.Process | None = None    # of the RPC host's own machine
        self.queue: dict[Job, float] = {}           # each waiting job, and when it was queued
        self._arrival: asyncio.Task[None] | None = None     # the queue is about to be worked
        _drivers.add(self)

    # -- starting workers --------------------------------------------------------

    def _own_machine(self) -> Machine:
        """The RPC host's own."""
        return Machine(self, LOCAL, socket.gethostname())

    def _address(self) -> str:
        """What a process of the RPC host's own machine dials."""
        host = "127.0.0.1" if self._server.host in ("", "0.0.0.0") else self._server.host
        return f"{host}:{self._server.port}"

    def _watchdog_launch(self, machine: Machine) -> tuple[list[str], dict[str, str]]:
        """The command of a machine's watchdog and the variables to give it."""
        return ([_isabelle_tool(), "TAT_watchdog"],
                {**self.settings.environment, "RPC_Host": self._address(), "TAT_WORKER_PLACE": machine.place})

    def _worker_launch(self, worker: Worker) -> tuple[list[str], dict[str, str]]:
        """The command of a worker and the variables its watchdog gives it."""
        launch = self._launch
        assert launch is not None
        # on the RPC host's own machine the base heap was built, or found up to date, before the watchdog's start
        unchecked = ["-n"] if worker.machine.name == LOCAL else []
        configured = self.settings.options
        isabelle_options = [
            *(option for option in launch.options if option.partition("=")[0] not in configured),
            *(f"{name}={value}" for name, value in configured.items() if value),
            f"threads={worker.cores}"]
        options = [("-l", launch.logic), *(("-d", directory) for directory in launch.directories),
                   *(("-o", option) for option in isabelle_options), *(("-P", plugin) for plugin in launch.plugins)]
        return ([_isabelle_tool(), "TAT_worker", *unchecked, *(text for option in options for text in option)],
                {"RPC_Host": self._address()})

    async def _start_local(self, machine: Machine, workers: Sequence[Worker]) -> None:
        """Start the watchdog of the RPC host's own machine; the first time,
        have the launcher build the base heap before."""
        if self._local_watchdog is None:
            await self._launcher.build_base_heap()
        for worker in workers:
            self.conversation.log.cluster.worker_starting(
                id=worker.id, place=worker.place, machine=machine.label, cores=worker.cores)
        command, environment = self._watchdog_launch(machine)
        machine._awaited = True
        stderr = tempfile.TemporaryFile()
        # A session of its own: no signal to this process's group reaches it
        self._local_watchdog = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=stderr,
            env={**os.environ, **environment}, start_new_session=True)
        self._spawn(self._await_watchdog(machine, self._local_watchdog, stderr))

    async def _await_watchdog(self, machine: Machine, process: asyncio.subprocess.Process,
                              stderr: IO[bytes]) -> None:
        """From a watchdog's launch to its acceptance.  Its process ending
        first, or `start_timeout` passing, is the failed start of its
        workers."""
        async def ended() -> None:
            await process.wait()
        head = None
        with stderr:
            try:
                async with asyncio.timeout(self.settings.start_timeout):
                    await until(machine._accepted, ended())
            except TimeoutError:
                head, reason = "", did_not_connect(self.settings.start_timeout)
            else:
                if machine._accepted.is_set():
                    return
                stderr.seek(0)
                said = stderr.read().decode(errors="replace").splitlines()[-STDERR_LINES:]
                reason = "\n".join(said) or terminated(process.returncode or 0)
        machine._awaited = False
        for worker in machine.workers:
            self._lost(worker, reason, head)

    # -- a watchdog's connection -------------------------------------------------

    async def _hold_watchdog(self, machine: Machine, connection: Connection) -> None:
        """Accept the machine's watchdog with the machine's launch, then read
        its reports to the end of its connection, which is the loss of every
        worker still on the machine.  The answer to its call, that the machine
        is no longer needed, is `_end`'s to write: a report may cross it, which
        the RPC library, were it to write the answer, would take for the next
        request."""
        machine._watchdog = connection
        machine._accepted.set()
        launches = [(worker, *self._worker_launch(worker)) for worker in machine.workers]
        launch = {
            "keepalive": {"interval": self.settings.heartbeat_interval, "timeout": self.settings.heartbeat_timeout},
            **{name: getattr(self.settings, name) for name in (
                "restart_backoff", "memory_prover_kill_at", "memory_restart_at",
                "prover_executables", "prover_memory_limit", "prover_time_limit")},
            "workers": [{"place": worker.place, "command": command, "environment": environment,
                         "major": worker is self.major} for worker, command, environment in launches]}

        with suppress(ConnectionError):
            await connection.write(json.dumps(launch))
            while True:
                self._reported(machine, json.loads(await connection.read()))
        machine._gone.set()
        for worker in machine.workers:
            self._lost(worker)

    def _reported(self, machine: Machine, report: dict[str, Any]) -> None:
        match report:
            case {"memory_running_out": {"used": used, "limit": limit, "by_worker": by_major}}:
                self.conversation.log.cluster.memory_running_out(
                    machine=machine.label, used=used, limit=limit, by_major=by_major, message=(
                        f"Memory is running out on machine {machine.label}: {used:.1f} of {limit:.1f} GiB in use, "
                        f"{by_major:.1f} GiB by TAT's major Isabelle process, and no prover or servant is left to "
                        "kill. If it runs out, the system may kill the major, which ends the conversation."))
            case {"ended": {"place": place, "return_code": rc, "failed": failed, "killed_for_memory": killed}}:
                for worker in machine.workers:
                    if worker.place == place:
                        self.conversation.log.cluster.worker_ended(
                            id=worker.id, return_code=rc, failed=failed, killed_for_memory=killed)
                        if worker.state is Worker_State.STARTING:
                            self._lost(worker, "\n".join(failed) or terminated(rc))
                        else:       # this report came before the end of its connection
                            self._lost(worker)

    # -- the queue ---------------------------------------------------------------

    def schedule(self, job: Job) -> Worker | None:
        load = job.load()
        # once the major is lost, the job is only kept: that loss ends the conversation, in its own words
        if self.major.state is not Worker_State.LOST and not any(
                self._cores(load, worker) <= self._room(worker, load, ()) + self._overload(worker, load) + ROUNDING
                for worker in self.workers if worker.state in (Worker_State.STARTING, Worker_State.CONNECTED)):
            what = "construction jobs" if isinstance(job, Construction_Job) else "evaluation jobs"
            raise TAT_ClusterError(f"No servant is left to run the {what}, and none can be started (0 failed starts "
                                   "in the last hour); TAT stops.")
        if self._arrival is None and (worker := self.fit(job)) is not None:
            return worker
        self.queue[job] = time.monotonic()      # behind the waiting ones, when those are about to be placed
        return None

    def on_job_withdrawn(self, job: Job) -> None:
        del self.queue[job]

    def on_job_left_worker(self, job: Job, worker: Worker) -> None:
        self._resource_arrives()

    def on_worker_connected(self, worker: Worker) -> None:
        self._resource_arrives()

    def _resource_arrives(self) -> None:
        """Have the queue worked in a task of its own, one pending at a time:
        never here, since a job may leave in the middle of an edit's commit,
        the forest half changed."""
        async def arrived() -> None:
            current_agent.set(None)             # it is worked for no agent and no call (LOGGING.md §3)
            current_call.set(None)
            self._arrival = None
            self.on_resource_arrived()
        if self._arrival is None:
            self._arrival = self._spawn(arrived())

    def on_resource_arrived(self) -> None:
        """Assign each waiting job that `fit` places, in the queue's order."""
        for job in sorted(self.queue, key=self.priority_of, reverse=True):
            worker = self.fit(job)
            if worker is not None:
                del self.queue[job]
                self._assign(job, worker)

    def priority_of(self, job: Job) -> tuple[int, float]:
        """A waiting job's place in the queue, the largest first: by its
        urgency, then by how long it has waited for each second it is
        expected to take, so that a short job rises fast.  The 1 is there
        because a proof's stored time can be 0."""
        load = job.load()
        waited = time.monotonic() - self.queue[job]
        return job.urgency, waited / ((self.settings.long_seconds if load.long else load.duration) + 1)

    # -- the placement -----------------------------------------------------------

    def capacity(self, worker: Worker) -> float:
        """The cores of the worker that jobs may fill."""
        return 0 if worker is self.major and self.settings.major.jobs == "none" else worker.cores

    def fit(self, job: Job) -> Worker | None:
        """The worker that `job` runs on now, None when none can take it: one
        with room for it, else one that has room within the overload.  A short
        job prefers the major, a long one the servants."""
        load = job.load()

        def with_room(rooms: dict[Worker, float]) -> dict[Worker, float]:
            return {worker: room for worker, room in rooms.items() if self._cores(load, worker) <= room + ROUNDING}
        rooms = {worker: self._room(worker, load, worker.jobs)
                 for worker in self.workers if worker.state is Worker_State.CONNECTED}
        roomy = with_room(rooms)
        overloaded = with_room({worker: room + self._overload(worker, load) for worker, room in rooms.items()})
        if roomy:
            worker = self._preferred(job, roomy)
            if not load.long and worker is not self.major and self.major in overloaded and (
                    self._expected_wait(self.major, job) < self._replay_cost(job, worker)):
                return self.major
            return worker
        if not overloaded:
            return None
        if not load.long:                       # to where it starts soonest
            starts = {worker: max(self._expected_wait(worker, job), self._replay_cost(job, worker))
                      for worker in overloaded}
            soonest = min(starts.values())
            overloaded = {worker: room for worker, room in overloaded.items() if starts[worker] == soonest}
        return self._preferred(job, overloaded)

    def _preferred(self, job: Job, rooms: dict[Worker, float]) -> Worker:
        """Among workers that can take `job`, each with its room: a short job
        goes to the major where it can, a long one only when no other can;
        then as `prefer` says, then where the replay costs least."""
        if self.major in rooms:
            if not job.load().long or len(rooms) == 1:
                return self.major
            rooms = {worker: room for worker, room in rooms.items() if worker is not self.major}

        def rank(worker: Worker) -> tuple[float, float]:
            cost = self._replay_cost(job, worker)
            return {"idlest": -rooms[worker], "tightest": rooms[worker], "nearest": cost}[self.settings.prefer], cost
        return min(rooms, key=rank)

    def _cores(self, load: Load, worker: Worker) -> float:
        """What `load` is on `worker`, in cores."""
        cpu = load.cpu
        return cpu.count if isinstance(cpu, Threads) else worker.cores * cpu.percent / 100

    def _room(self, worker: Worker, load: Load, jobs: Sequence[Job]) -> float:
        """The cores left on `worker` beside `jobs`.  For a long job only the
        long ones count: a short one gives its core back within seconds."""
        if load.long and worker is self.major and self.settings.major.jobs == "short_only":
            return -math.inf
        beside = (job.load() for job in jobs)
        return self.capacity(worker) - sum(
            self._cores(other, worker) for other in beside if other.long or not load.long)

    def _overload(self, worker: Worker, load: Load) -> float:
        """The cores beyond its own that `worker` may be filled to with `load`."""
        return self.capacity(worker) * (self.settings.overload if load.long else self.settings.short_overload)

    def _expected_wait(self, worker: Worker, job: Job) -> float:
        """The seconds until `worker` is expected to have room for `job`: the
        jobs that run there give theirs back as they end, and the ones that
        its Isabelle's queue puts before `job` take it first."""
        now = time.monotonic()
        ends: list[tuple[float, float]] = []        # a heap: when cores come back, and how many
        room = self.capacity(worker)
        for running in worker.jobs:
            if running.started_at is not None:
                cores = self._cores(running.load(), worker)
                room -= cores
                heapq.heappush(ends, (_remaining(running, now - running.started_at), cores))
        waiting = [other for other in worker.jobs if other.started_at is None and other.priority >= job.priority]
        waiting.sort(key=lambda other: -other.priority)
        wait = 0.0
        for load in (*(other.load() for other in waiting), job.load()):
            cores = self._cores(load, worker)
            while cores > room + ROUNDING:
                if not ends:
                    return math.inf
                wait, freed = heapq.heappop(ends)
                room += freed
            room -= cores
            heapq.heappush(ends, (wait + load.duration, cores))
        return wait

    # -- the ending --------------------------------------------------------------

    async def _end(self) -> None:
        """The cluster's part of the ending: every worker's call answered, or
        its end ordered when it has not called yet, then every watchdog's
        answered; once the watchdogs' connections are closed,
        which says that their machines are clean, what the driver launched is
        ended."""
        _drivers.discard(self)
        for worker in self.workers:
            starting, watchdog = worker.state is Worker_State.STARTING, worker.machine._watchdog
            self._release(worker)
            if starting and watchdog is not None:
                with suppress(ConnectionError):
                    await watchdog.write(json.dumps({"end": worker.place}))
        accepted = [(machine, machine._watchdog) for machine in self.machines if machine._watchdog is not None]
        for _, watchdog in accepted:
            with suppress(ConnectionError):
                await watchdog.write(None)
        if any(machine.name != LOCAL for machine in self.machines):
            await self._launcher.cleaning_up()
        with suppress(TimeoutError):
            async with asyncio.timeout(self._launcher.ending_bound):
                try:
                    for machine, _ in accepted:
                        await machine._gone.wait()
                finally:
                    await self.close()

    async def close(self) -> None:
        """The watchdog of the RPC host's own machine, killed when it still
        runs: it was never accepted, or its machine is clean."""
        process = self._local_watchdog
        if process is not None and process.returncode is None:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            await process.wait()


def _remaining(job: Job, ran: float) -> float:
    """The seconds a job that has run for `ran` is expected to go on: to its
    expected time; past that, to twice as long and 5 seconds, by when an
    evaluation job has ended itself; past that, for ever."""
    expected = job.load().duration
    for end in (expected, 2 * expected + 5):
        if ran <= end:
            return end - ran
    return math.inf


def _isabelle_tool() -> str:
    """The `isabelle` that TAT was started with."""
    return os.environ.get("ISABELLE_TOOL", "isabelle")


def terminated(rc: int) -> str:
    """The reason of an Isabelle process that ended and said nothing."""
    names = {0: "OK", 1: "ERROR", 2: "FAILURE", 127: "COMMAND NOT FOUND", 130: "INTERRUPT", 131: "QUIT SIGNAL",
             137: "KILL SIGNAL", 138: "BUS ERROR", 139: "SEGMENTATION VIOLATION", 142: "TIMEOUT",
             143: "TERMINATION SIGNAL"}         # Isabelle's `Process_Result.RC`
    rc = rc if rc >= 0 else 128 - rc            # a signal, as a shell gives it
    return f"Isabelle process terminated: return code {rc}" + (f" ({names[rc]})" if rc in names else "")


# -- the two procedures ----------------------------------------------------------

@isabelle_remote_procedure("launch_TAT_watchdog")
async def launch_TAT_watchdog(arg: tuple[str, str], connection: Connection) -> None:
    """A machine's watchdog, by the machine's place and its host name;
    answered once the machine is no longer needed.  Each launch of a
    watchdog is accepted once."""
    place, _hostname = arg
    for driver in _drivers:
        for machine in driver.machines:
            if machine._awaited and machine.place == place:
                machine._awaited = False
                return await driver._hold_watchdog(machine, connection)
    raise LookupError(f"no watchdog is awaited at {place}")


@isabelle_remote_procedure("launch_TAT_worker")
async def launch_TAT_worker(arg: tuple[str, list[str], int], connection: Connection) -> None:
    """A worker, by its place, with the Python packages that its plugins'
    theories registered and its `threads`; answered once it is released."""
    place, python_packages, threads = arg
    for driver in _drivers:
        for worker in driver.workers:
            if worker.state is Worker_State.STARTING and worker.place == place:
                # on the RPC host's machine: its records go to the conversation's log
                await isabelle_driver.log_directory(connection, driver.conversation.log)
                if worker.state is Worker_State.STARTING:       # neither released nor lost meanwhile
                    await worker._hold_connection(Isabelle(connection, python_packages, threads))
                return
    raise LookupError(f"no worker is awaited at {place}")
