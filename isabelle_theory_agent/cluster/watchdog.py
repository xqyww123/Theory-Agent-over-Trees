"""The watchdog (MODULE_STRUCTURE §4.7): the parent of one machine's workers.
`isabelle TAT_watchdog` runs this file by itself, with the standard library
alone: it imports nothing of the package.

It dials the RPC host and calls `launch_TAT_watchdog`, which stays open for
the conversation's life.  The RPC host accepts it by sending the machine's
launch: until then the watchdog touches nothing, and refused it exits
non-zero.  Accepted, it kills what an earlier run left on the machine, starts
the workers, reports each one's end, starts a servant again, and carries out
the RPC host's orders.  Meanwhile it watches the workers' external provers
and the machine's memory, and kills when either goes over its limits.  It
ends when the call is answered, when the connection is gone, or when no
worker runs and none waits to be started again; its connection closes only
once the machine is clean.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
import os
import re
import shlex
import signal
import socket
import sys
import tempfile
import time
from collections.abc import Collection
from contextlib import suppress
from pathlib import Path
from typing import IO, Any, NamedTuple

PLACE = "TAT_WORKER_PLACE"              # in the initial environment of every process of a place
PROC = Path("/proc")                    # absent on macOS
RESCAN = 0.05                           # seconds between two scans for the processes of a place
READ_EVERY = 0.5                        # seconds between two readings of the memory and the provers
GIB = 2**30
MARGIN = 2 * GIB                        # memory runs low this far below its limit, whatever the fraction
OOM_PROVER, OOM_SERVANT = 1000, 900     # `oom_score_adj`: whom a kernel out of memory kills before the major
KEEPALIVE = 60                          # seconds idle, and of probes, until the launch brings its own
PROBES = 6                              # of a TCP keepalive
LOG_LIFE = 7 * 24 * 3600                # seconds
# How long the workers have to end by themselves when the watchdog ends.
# TAT_WATCHDOG_UNWIND_SECONDS exists for the test suite only.
UNWIND = float(os.environ.get("TAT_WATCHDOG_UNWIND_SECONDS", "5"))

log = logging.getLogger("TAT_watchdog")


# -- the connection to the RPC host ------------------------------------------------

def keep_alive(sock: socket.socket, interval: float, timeout: float) -> None:
    """TCP keepalive: a peer that is gone is noticed after `interval` seconds
    without traffic and probes adding up to `timeout`; data it never
    acknowledges after the sum of both.  Each option where the platform has it."""
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for option, value in (("TCP_KEEPIDLE", interval),
                          ("TCP_KEEPALIVE", interval),              # macOS's name for it
                          ("TCP_KEEPINTVL", max(1, timeout / PROBES)),
                          ("TCP_KEEPCNT", PROBES),
                          ("TCP_USER_TIMEOUT", 1000 * (interval + timeout))):
        if hasattr(socket, option):
            sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), round(value))


class Refused(Exception):
    """The RPC host answered the call with an error, its text."""


def _string(text: str) -> bytes:
    """The text in MessagePack."""
    data = text.encode()
    return b"\xdb" + len(data).to_bytes(4, "big") + data


class Connection:
    """The connection to the RPC host, in the RPC library's frames
    (Isabelle_RPC's rpc.py): MessagePack arrays of two, 0 and what is said or
    1 and an error.  After the call each side says strings of JSON, until nil
    answers it."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader = reader
        self.writer = writer
        writer.transport.set_write_buffer_limits(high=0)    # `drain` returns once the kernel has it all

    async def call(self, place: str, hostname: str) -> None:
        self.writer.write(b"\x92\x00" + b"\x92" + _string("launch_TAT_watchdog")
                          + b"\x92" + _string(place) + _string(hostname))
        await self.writer.drain()

    async def report(self, report: dict[str, Any]) -> None:
        self.writer.write(b"\x92\x00" + _string(json.dumps(report)))
        with suppress(OSError):         # the connection is gone, which `receive` tells
            await self.writer.drain()

    async def receive(self) -> Any:
        """The next message, or None: the call is answered.  Raises `Refused`,
        and `OSError` when the connection is gone."""
        try:
            _, tag, kind = await self.reader.readexactly(3)
            if kind == 0xc0:
                return None
            if kind < 0xc0:             # a short string, its size in the low bits
                size = kind & 0x1f
            else:
                size = int.from_bytes(await self.reader.readexactly({0xd9: 1, 0xda: 2, 0xdb: 4}[kind]), "big")
            text = (await self.reader.readexactly(size)).decode()
        except asyncio.IncompleteReadError:
            raise ConnectionResetError("connection closed") from None
        if tag == 1:
            raise Refused(text)
        return json.loads(text)


# -- the processes of a place ------------------------------------------------------

def _pids() -> list[int]:
    """Every process of the machine; none without `/proc`."""
    return [int(name) for name in os.listdir(PROC) if name.isdecimal()] if PROC.is_dir() else []


def _place(pid: int) -> str | None:
    """The place in the initial environment of a process of this user."""
    process, entry = PROC / str(pid), f"{PLACE}=".encode()
    with suppress(OSError):             # it is gone, or not ours to read
        if process.stat().st_uid == os.geteuid():
            for variable in (process / "environ").read_bytes().split(b"\0"):
                if variable.startswith(entry):
                    return os.fsdecode(variable.removeprefix(entry))
    return None


def _processes(place: str) -> list[int]:
    """Every process of this user at the place, or at one below it."""
    return [pid for pid in _pids() if f"{_place(pid)}/".startswith(f"{place}/")]


def _kill(place: str, spared: Collection[int] = ()) -> list[int]:
    """SIGKILL to every process of the place but the spared ones; answers
    them."""
    found = [pid for pid in _processes(place) if pid not in spared]
    for pid in found:
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    if found:
        log.info("Killed at %s: %s", place, ", ".join(map(str, found)))
    return found


def _stat(pid: int) -> list[bytes]:
    """The fields of `/proc/<pid>/stat` from the third on, the state."""
    return (PROC / str(pid) / "stat").read_bytes().rpartition(b")")[2].split()


def _this_process_and_its_ancestors() -> set[int]:
    pids: set[int] = set()
    pid = os.getpid()
    with suppress(OSError):             # an ancestor that is not ours to read
        while pid != 0:
            pids.add(pid)
            pid = int(_stat(pid)[1])
    return pids


def _has_ended(pid: int) -> bool:
    """Whether a process is over and its memory given back, which takes a
    large one seconds after its kill: it is gone, or a zombie whose threads
    are."""
    try:
        stat = _stat(pid)
    except OSError:
        return True
    return stat[0] == b"Z" and int(stat[17]) <= 1


def _resident(pid: int) -> int:
    """The bytes of a process that are in memory."""
    with suppress(OSError):             # it is gone
        return int((PROC / str(pid) / "statm").read_bytes().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    return 0


def _set_oom_score_adj(pid: int, value: int) -> None:
    with suppress(OSError):             # it is gone, or there is no `/proc`
        (PROC / str(pid) / "oom_score_adj").write_text(str(value))


class Prover(NamedTuple):
    """An external prover that a worker runs."""
    pid: int
    name: str
    worker: Worker
    resident: int                       # bytes
    age: float                          # seconds


# -- the machine's memory ----------------------------------------------------------

class Memory_Use(NamedTuple):
    """In bytes."""
    used: int
    limit: int

    def reaches(self, fraction: float) -> bool:
        """Whether the use is at the fraction of the limit, or `MARGIN` below
        the limit where that is lower."""
        return self.used >= min(fraction * self.limit, self.limit - MARGIN)

    def __str__(self) -> str:
        return f"{self.used / GIB:.1f} of {self.limit / GIB:.1f} GiB in use"


class Cgroup_Files(NamedTuple):
    """The names in a cgroup's directory: of its limits, the lowest of which
    holds; of its use; and, in its `memory.stat`, of the parts of the use that
    the kernel can take back."""
    limits: tuple[str, ...]
    use: str
    reclaimable: tuple[str, ...]


CGROUP_V1 = Cgroup_Files(("memory.limit_in_bytes",), "memory.usage_in_bytes",
                         ("total_active_file", "total_inactive_file"))
CGROUP_V2 = Cgroup_Files(("memory.high", "memory.max"), "memory.current",
                         ("active_file", "inactive_file", "slab_reclaimable"))


def _memory_cgroups() -> tuple[Cgroup_Files, list[Path]]:
    """The directories of the cgroups that count this process's memory, its
    own first; none where they cannot be told."""
    try:
        cgroups = (PROC / "self" / "cgroup").read_text().splitlines()
        mounts = (PROC / "self" / "mountinfo").read_text().splitlines()
    except OSError:
        return CGROUP_V2, []
    paths = dict(line.split(":", 2)[1:] for line in cgroups)        # by their controllers, "" for v2
    v1 = next((controllers for controllers in paths if "memory" in controllers.split(",")), None)
    for mount in mounts:
        place, _, what = mount.partition(" - ")
        kind, _, options = what.split(" ", 2)
        if kind == "cgroup" and "memory" in options.split(",") if v1 else kind == "cgroup2":
            path, (mounted, directory) = Path(paths.get(v1 or "", "/")), place.split(" ")[3:5]
            below = path.relative_to(mounted).parts if path.is_relative_to(mounted) else ()
            return CGROUP_V1 if v1 else CGROUP_V2, [
                Path(directory, *below[:depth]) for depth in range(len(below), -1, -1)]
    return CGROUP_V2, []


class Memory:
    """What this user may use of the machine's memory: the limit of the
    nearest cgroup, from this process's up, that sets one below the machine's
    memory, else that memory."""

    def __init__(self) -> None:
        self.files, self.levels = _memory_cgroups()

    def read(self) -> Memory_Use:
        """The use without what the kernel can take back."""
        machine = {key: int(value) * 1024 for key, value in
                   re.findall(r"^(MemTotal|MemAvailable): +(\d+) kB$", (PROC / "meminfo").read_text(), re.M)}
        for level in self.levels:
            with suppress(OSError):     # it counts no memory
                limits = [(level / name).read_text().strip() for name in self.files.limits]
                limit = min((int(limit) for limit in limits if limit != "max"), default=machine["MemTotal"])
                if limit < machine["MemTotal"]:
                    stat = dict(line.split() for line in (level / "memory.stat").read_text().splitlines())
                    use = int((level / self.files.use).read_text())
                    return Memory_Use(use - sum(int(stat[name]) for name in self.files.reclaimable), limit)
        return Memory_Use(machine["MemTotal"] - machine["MemAvailable"], machine["MemTotal"])


# -- the workers -------------------------------------------------------------------

def _messages(output: bytes) -> dict[str, Any]:
    """What a worker told the watchdog on its standard output: the keys of
    its JSON lines."""
    messages: dict[str, Any] = {}
    for line in output.splitlines():
        try:
            messages |= json.loads(line)
        except (ValueError, TypeError):                 # cut short by a kill
            log.warning("Not a message: %r", line)
    return messages


class Worker:
    """A worker of this machine, over all its lives.  `process` is the one it
    runs in, from its start until its place is swept, `output` that one's
    standard output, and `killed_for_memory` the figures of its kill, in GiB,
    when the watchdog ended this life to free memory."""

    def __init__(self, launch: dict[str, Any]):
        self.place: str = launch["place"]
        self.major: bool = launch["major"]
        self.command: list[str] = launch["command"]
        self.environment: dict[str, str] = {**os.environ, **launch["environment"], PLACE: self.place}
        self.process: asyncio.subprocess.Process | None = None
        self.output: IO[bytes]
        self.killed_for_memory: dict[str, float] | None = None

    async def run(self) -> tuple[int, list[str]]:
        """One life, to the sweep after it: its return code, as a shell gives
        it, and what it said in `failed`."""
        self.killed_for_memory = None
        try:
            self.output = tempfile.TemporaryFile()      # no pipe: a process left behind could hold it open
            self.process = await asyncio.create_subprocess_exec(
                *self.command, stdin=asyncio.subprocess.DEVNULL, stdout=self.output,
                env=self.environment, start_new_session=True)
        except OSError as e:
            return 127, [str(e)]
        if not self.major:              # what it starts inherits it
            _set_oom_score_adj(self.process.pid, OOM_SERVANT)
        log.info("Started %s, process %d: %s", self.place, self.process.pid, shlex.join(self.command))
        with self.output:
            code = await self.process.wait()
            await self.sweep()
            return code if code >= 0 else 128 - code, self.said().get("failed", [])

    def said(self) -> dict[str, Any]:
        """What it has told so far in this life."""
        output = self.output.fileno()               # the worker writes at the file's position, which stays
        return _messages(os.pread(output, os.fstat(output).st_size, 0))

    def resident(self) -> int:
        """The bytes that its processes have in memory."""
        return sum(map(_resident, _processes(self.place)))

    def kill(self) -> list[int]:
        """SIGKILL to every process of the worker; answers them.  Without
        `/proc`, to its process group."""
        if PROC.is_dir():
            return _kill(self.place)
        if self.process is not None:
            with suppress(OSError):     # no such group is left
                os.killpg(self.process.pid, signal.SIGKILL)
                return [self.process.pid]
        return []

    async def sweep(self) -> None:
        """Kills until no process of the worker is left."""
        while self.kill():
            await asyncio.sleep(RESCAN)
        if self.process is not None:
            await self.process.wait()
            self.process = None


class Watchdog:
    """The accepted watchdog: the machine's workers, from their start to the
    end of them all."""

    def __init__(self, connection: Connection, launch: dict[str, Any]):
        self.connection = connection
        self.restart_backoff: list[float] = launch["restart_backoff"]
        self.prover_kill_at: float = launch["memory_prover_kill_at"]
        self.restart_at: float = launch["memory_restart_at"]
        self.prover_executables: list[str] = launch["prover_executables"]
        self.prover_memory_limit: float = launch["prover_memory_limit"]
        self.prover_time_limit: float = launch["prover_time_limit"]
        self.workers = [Worker(worker) for worker in launch["workers"]]
        self.memory = Memory() if PROC.is_dir() else None
        self.memory_low = False                 # at the watch's last reading
        self.running_out = False                # the RPC host was told so
        self.ending = asyncio.Event()           # no worker is started again

    async def run(self) -> None:
        workers = asyncio.gather(*map(self._keep, self.workers))
        orders = asyncio.create_task(self._take_orders())
        watch = asyncio.create_task(self._watch())
        await asyncio.wait((workers, orders), return_when=asyncio.FIRST_COMPLETED)
        if not orders.done():
            log.info("No worker runs, and none waits to be started again")
        self.ending.set()
        orders.cancel()
        watch.cancel()
        await asyncio.wait((workers,), timeout=UNWIND)
        for worker in self.workers:
            await worker.sweep()
        for outcome in await asyncio.gather(workers, orders, watch, return_exceptions=True):
            if isinstance(outcome, Exception):
                log.error("Ended by an error", exc_info=outcome)
        log.info("No process is left")

    async def _keep(self, worker: Worker) -> None:
        """Runs the worker and reports its end; a servant again and again,
        each time after the next wait of `restart_backoff`, the last one
        repeated, and once memory is not low, until it exits 0: it was
        dismissed.  Once the watchdog is ending, no worker is started again."""
        for wait in itertools.chain(self.restart_backoff, itertools.repeat(self.restart_backoff[-1])):
            code, failed = await worker.run()
            log.info("Ended %s, return code %d%s", worker.place, code, "".join(f"\n{line}" for line in failed))
            await self.connection.report({"ended": {"place": worker.place, "return_code": code, "failed": failed,
                                                    "killed_for_memory": worker.killed_for_memory}})
            if worker.major or code == 0 or self.ending.is_set():
                return
            log.info("Starting %s again in %g s", worker.place, wait)
            if await self._ends_within(wait):
                return
            if self.memory_low:
                log.info("%s waits until memory is not low", worker.place)
                while self.memory_low:
                    if await self._ends_within(READ_EVERY):
                        return

    async def _ends_within(self, seconds: float) -> bool:
        with suppress(TimeoutError):
            return await asyncio.wait_for(self.ending.wait(), seconds)
        return False

    async def _take_orders(self) -> None:
        """Carries out the RPC host's orders until the call is answered or the
        connection is gone.  An order kills; `_keep` does what follows a
        worker's end."""
        try:
            while (order := await self.connection.receive()) is not None:
                log.info("Ordered: %s", order)
                for worker in self.workers:
                    if worker.place == order.get("end") and worker.process is not None:
                        worker.kill()
            log.info("The call is answered")
        except (OSError, Refused) as e:
            log.info("The RPC host is gone: %s", e)

    # -- the watch on provers and memory

    async def _watch(self) -> None:
        """Reads every `READ_EVERY` seconds, except while a process that the
        last reading killed is still ending: until then its memory is in use."""
        killed: list[int] = []
        try:
            while self.memory is not None:
                if all(map(_has_ended, killed)):
                    memory = self.memory.read()     # first: a prover that grows meanwhile is not taken for too small
                    self.memory_low = memory.reaches(self.prover_kill_at)
                    provers = self._provers()
                    killed = self._end_provers_over_a_limit(provers) or await self._free_memory(provers, memory)
                await asyncio.sleep(READ_EVERY)
        except Exception:
            log.exception("Provers and memory are not watched any more: an error")
            self.memory_low = False             # no servant waits for it

    def _provers(self) -> list[Prover]:
        """The provers that the workers run."""
        workers = {worker.place: worker for worker in self.workers if worker.process is not None}
        now = time.clock_gettime(time.CLOCK_BOOTTIME)
        provers = []
        for pid in _pids():
            with suppress(OSError):     # it is gone, a zombie, or not ours to read
                name = os.path.basename(os.readlink(PROC / str(pid) / "exe"))
                if name in self.prover_executables and (worker := workers.get(_place(pid) or "")) is not None:
                    age = now - int(_stat(pid)[19]) / os.sysconf("SC_CLK_TCK")
                    provers.append(Prover(pid, name, worker, _resident(pid), age))
        return provers

    def _kill_prover(self, prover: Prover, why: str) -> int:
        with suppress(ProcessLookupError):
            os.kill(prover.pid, signal.SIGKILL)
        log.info("Killed %s, process %d of %s, %.1f GiB: %s",
                 prover.name, prover.pid, prover.worker.place, prover.resident / GIB, why)
        return prover.pid

    def _end_provers_over_a_limit(self, provers: list[Prover]) -> list[int]:
        """Kills each prover that uses too much memory or has run for too
        long; answers them.  The others become the first that a kernel out of
        memory kills."""
        killed = []
        for prover in provers:
            _set_oom_score_adj(prover.pid, OOM_PROVER)
            if prover.resident > self.prover_memory_limit * GIB:
                killed.append(self._kill_prover(prover, f"it uses more than {self.prover_memory_limit:g} GiB"))
            elif prover.age > (limit := self.prover_time_limit * prover.worker.said()["timeout_scale"]):
                killed.append(self._kill_prover(prover, f"it has run for more than {limit:g} s"))
        return killed

    async def _free_memory(self, provers: list[Prover], memory: Memory_Use) -> list[int]:
        """When memory is low, kills provers, the largest first, until enough
        of it is free; if all of them are not enough, also the servant that
        uses most.  Answers the processes killed.  With neither left on the
        major's machine it tells the RPC host, and again only after the use
        has been `MARGIN` below what counts as low."""
        if not memory.reaches(self.prover_kill_at):
            if not memory._replace(used=memory.used + MARGIN).reaches(self.prover_kill_at):
                self.running_out = False
            return []
        killed = []
        for prover in sorted(provers, key=lambda prover: prover.resident, reverse=True):
            if memory.reaches(self.prover_kill_at):
                killed.append(self._kill_prover(prover, f"memory is low, {memory}"))
                memory = memory._replace(used=memory.used - prover.resident)
        if not memory.reaches(self.restart_at):
            return killed

        def figures(worker: Worker) -> dict[str, float]:
            return {"used": round(memory.used / GIB, 1), "limit": round(memory.limit / GIB, 1),
                    "by_worker": round(worker.resident() / GIB, 1)}
        servants = [worker for worker in self.workers
                    if not worker.major and worker.process is not None and worker.killed_for_memory is None]
        major = next((worker for worker in self.workers if worker.major), None)
        if servants:
            worker = max(servants, key=Worker.resident)
            worker.killed_for_memory = figures(worker)
            log.info("Memory is low, %s: %s is killed, which uses %.1f GiB",
                     memory, worker.place, worker.killed_for_memory["by_worker"])
            killed += worker.kill()
        elif major is not None and not self.running_out:
            self.running_out = True
            log.warning("Memory is running out, %s, and nothing is left to kill", memory)
            await self.connection.report({"memory_running_out": figures(major)})
        return killed


# -- the program -------------------------------------------------------------------

def _runs(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def remove_old_logs(directory: Path, program: str) -> None:
    """Removes the files `TAT_<program>_<pid>_<time>.log` older than 7 days
    whose process is gone, as RPC.ML removes an attached host's."""
    for old in directory.iterdir():
        named = re.fullmatch(rf"TAT_{program}_(\d+)_.*\.log", old.name)
        if named is not None and not _runs(int(named[1])):
            with suppress(FileNotFoundError):           # another process removed it
                if old.stat().st_mtime < time.time() - LOG_LIFE:
                    old.unlink()


def _open_log() -> None:
    """From here on this process's standard error, which its workers inherit,
    is a file under `$ISABELLE_HOME_USER/log/`."""
    directory = Path(os.environ["ISABELLE_HOME_USER"], "log")
    directory.mkdir(parents=True, exist_ok=True)
    remove_old_logs(directory, "watchdog")
    name = f"TAT_watchdog_{os.getpid()}_{time.strftime('%Y-%m-%dT%H-%M-%S')}.log"
    with (directory / name).open("a") as file:
        os.dup2(file.fileno(), 2)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


async def main() -> str | None:
    """The whole run.  Its result is for `sys.exit`: None, or why the
    watchdog was not accepted."""
    address, place = os.environ["RPC_Host"], os.environ[PLACE]
    host, _, port = address.rpartition(":")
    try:
        sock = socket.create_connection((host, int(port)))
    except OSError as e:
        return f"cannot connect to {address}: {e.strerror}"
    try:
        keep_alive(sock, KEEPALIVE, KEEPALIVE)
        connection = Connection(*await asyncio.open_connection(sock=sock))
        await connection.call(place, socket.gethostname())
        launch = await connection.receive()
    except (OSError, Refused) as e:
        return str(e)
    if launch is None:                  # answered at once: the machine is not needed
        return None
    keep_alive(sock, launch["keepalive"]["interval"], launch["keepalive"]["timeout"])
    _open_log()
    log.info("Accepted at %s by the RPC host %s", place, address)
    spared = _this_process_and_its_ancestors()
    while _kill(place, spared):         # what an earlier run left
        await asyncio.sleep(RESCAN)
    await Watchdog(connection, launch).run()
    return None


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
