"""The watchdog (MODULE_STRUCTURE §4.7), run as `isabelle TAT_watchdog` runs
it, against a stand-in RPC host — the RPC library's own server, with a
`launch_TAT_watchdog` that does what the case says — and stand-in workers,
small Python scripts: its acceptance, what an earlier run left, the workers'
starts, ends and restarts, the orders, the watch on provers and memory, its
own end, its log; the tool.  Runs no Isabelle.  It finds processes through
`/proc`, so it needs one; what memory the machine has the case makes up.
Run: python -m pytest test/test_watchdog.py
"""

import asyncio
import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import msgpack
import pytest
from Isabelle_RPC_Host import Connection, Server
from Isabelle_RPC_Host.rpc import Remote_Procedures

from harness import running, until
from isabelle_theory_agent.cluster import watchdog as W
from isabelle_theory_agent.cluster.settings import Cluster_Settings

pytestmark = [pytest.mark.anyio,
              pytest.mark.skipif(not Path("/proc/self/environ").exists(), reason="needs /proc")]

COMPONENT = Path(__file__).resolve().parent.parent
PROGRAM = [sys.executable, "-I", str(COMPONENT / "isabelle_theory_agent" / "cluster" / "watchdog.py")]
TOOL = COMPONENT / "lib" / "Tools" / "TAT_watchdog"
WAIT = 60.0                            # the bound on every wait, in seconds: a failure's, never a passing case's
WATCH = {name: getattr(Cluster_Settings(), name) for name in (
    "memory_prover_kill_at", "memory_restart_at", "prover_executables", "prover_memory_limit", "prover_time_limit")}
MIB, GIB = 2**20, 2**30

# The watchdog on a machine of 100 GiB.  In use is what the case says, with
# what the workers' processes have.  It reads often, and notes each reading.
WATCHED = """
import asyncio, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import watchdog

def note():
    with Path(os.environ["ISABELLE_HOME_USER"], "readings").open("a") as file:
        file.write(".")

class Memory:
    def read(self):
        note()
        directory = Path(os.environ["ISABELLE_HOME_USER"])
        workers = sum(map(watchdog._resident, watchdog._processes(os.environ["TAT_WORKER_PLACE"])))
        return watchdog.Memory_Use(int((directory / "in use").read_text()) + workers, 100 << 30)

watchdog.Memory = Memory
watchdog.READ_EVERY = 0.05
if sys.argv[2:] == ["nothing ends"]:
    watchdog._has_ended = lambda pid: note()            # None: it has not
sys.exit(asyncio.run(watchdog.main()))
"""
MADE_UP = [sys.executable, "-I", "-c", WATCHED, str(Path(PROGRAM[-1]).parent)]

# What every stand-in worker begins with.  `note` appends to the case's notes.
WORKER = """
import json, os, signal, subprocess, sys, time
place, notes = os.environ["TAT_WORKER_PLACE"], os.environ["NOTES"]
def note(**what):
    with open(notes, "a") as file:
        file.write(json.dumps({"place": place, "time": time.monotonic(), **what}) + "\\n")
def child(**how):                                       # a process that outlives its worker
    note(child=subprocess.Popen(["sleep", "600"], **how).pid)
def wait_for_release():
    while not os.path.exists(notes + ".release"):
        time.sleep(0.01)
def use(mebibytes):                                     # so much memory from here on
    global held
    held = b"x" * (mebibytes << 20)
def prover(name, mebibytes):                            # one of the fixture `provers`, which uses so much
    process = subprocess.Popen(
        [os.path.join(os.environ["PROVERS"], name), "-S", "-c",
         f"import time; held = b'x' * ({mebibytes} << 20); print(flush=True); time.sleep(600)"],
        env={**os.environ, "PYTHONHOME": sys.base_prefix}, stdout=subprocess.PIPE)
    process.stdout.readline()
    note(prover=process.pid)
note(started=os.getpid())
print(json.dumps({"timeout_scale": 1}), flush=True)     # as `TAT_worker` does
with open(notes) as file:
    life = sum(1 for line in map(json.loads, file) if line["place"] == place and "started" in line)
"""
FOREVER = "signal.pause()"


def processes(place: str) -> list[int]:
    """The processes whose initial environment holds a place that begins so."""
    found = []
    for process in Path("/proc").iterdir():
        try:
            if process.name.isdecimal() and f"\0TAT_WORKER_PLACE={place}".encode() in \
                    b"\0" + (process / "environ").read_bytes():
                found.append(int(process.name))
        except OSError:
            pass
    return found


class Machine:
    """A case's machine: its place, in a conversation of the case's own, and
    the processes started there."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.conversation = f"tat-{uuid.uuid4().hex[:12]}"
        self.place = f"{self.conversation}/local"
        self.children: list[subprocess.Popen[bytes]] = []
        self.runs: list[Run] = []
        self.memory_in_use(0)

    def memory_in_use(self, size: int) -> None:
        """What `WATCHED` finds in use of 100 GiB, besides the workers'."""
        (self.directory / "in use.new").write_text(str(size))
        (self.directory / "in use.new").rename(self.directory / "in use")

    async def readings(self, count: int) -> None:
        """So many more readings of the memory by `WATCHED`."""
        path = self.directory / "readings"
        already = path.stat().st_size if path.exists() else 0
        await until(lambda: path.exists() and path.stat().st_size >= already + count, "a reading", WAIT)

    def worker(self, index: int, code: str, *arguments: str, major: bool = False,
               environment: dict[str, str] | None = None) -> dict[str, Any]:
        """A worker's launch: the code after `WORKER`."""
        return {"place": f"{self.place}/{index}", "major": major,
                "command": [sys.executable, "-I", "-S", "-c", WORKER + code, *arguments],
                "environment": environment or {}}

    def start(self, command: list[str], place: str, **environment: str) -> subprocess.Popen[bytes]:
        """A process whose initial environment holds the place."""
        with (self.directory / "stderr").open("wb") as stderr:
            process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stderr=stderr, start_new_session=True,
                env={**os.environ, "TAT_WORKER_PLACE": place, "NOTES": str(self.directory / "notes"),
                     "ISABELLE_HOME_USER": str(self.directory), **environment})
        self.children.append(process)
        return process

    def left(self, place: str) -> int:
        """A process at the place that no watchdog of the case started."""
        return self.start(["sleep", "600"], place).pid

    async def run(self, *workers: dict[str, Any], program: list[str] = MADE_UP, refused: bool = False,
                  restart_backoff: Sequence[float] = (1000,), unwind: float = WAIT,
                  watch: dict[str, Any] = {}, **environment: str) -> "Run":
        """A watchdog of the machine started on an RPC host of its own, which
        gives it the workers or refuses it."""
        run = Run(self, None if refused else {
            "keepalive": {"interval": 300, "timeout": 60}, "restart_backoff": restart_backoff,
            **WATCH, **watch, "workers": list(workers), "a key it does not know": "x" * 70000})
        self.runs.append(run)
        await run.server.start()
        run.process = self.start(program, self.place, RPC_Host=run.server.addr,
                                 TAT_WATCHDOG_UNWIND_SECONDS=str(unwind), **environment)
        return run

    def notes(self, key: str, index: int | None = None) -> list[Any]:
        """What the workers, or one of them, noted under the key."""
        try:
            lines = [json.loads(line) for line in (self.directory / "notes").read_text().splitlines()]
        except FileNotFoundError:
            return []
        return [line[key] for line in lines
                if key in line and (index is None or line["place"] == f"{self.place}/{index}")]

    async def noted(self, key: str, count: int = 1, index: int | None = None) -> list[Any]:
        await until(lambda: len(self.notes(key, index)) >= count, f"note {count} of {key}", WAIT)
        return self.notes(key, index)

    def release(self) -> None:
        """Lets every worker in `wait_for_release` go on."""
        (self.directory / "notes.release").touch()

    def log(self) -> str:
        return "".join(path.read_text() for path in (self.directory / "log").glob("TAT_watchdog_*"))

    async def logged(self, text: str) -> None:
        await until(lambda: text in self.log(), f"the log's {text!r}", WAIT)

    async def exited(self, process: subprocess.Popen[bytes]) -> int:
        await until(lambda: process.poll() is not None, "the watchdog", WAIT)
        return process.returncode

    def stderr(self) -> str:
        return (self.directory / "stderr").read_text()

    async def close(self) -> None:
        """Ends every process of the conversation, the case having passed or not."""
        while found := processes(self.conversation):
            for pid in found:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            await asyncio.sleep(0.01)
        for process in self.children:
            process.kill()
            process.wait()
        for run in self.runs:
            if run.connection is not None:
                await asyncio.wait_for(run.closed.wait(), WAIT)
            run.server.stop_server()


class Run:
    """A watchdog and its stand-in RPC host.  `launch` None refuses it."""
    by_server: "dict[Server, Run]" = {}

    def __init__(self, machine: Machine, launch: dict[str, Any] | None):
        self.machine = machine
        self.launch = launch
        self.server = Server("127.0.0.1:0", logging.getLogger("tat.test.watchdog"))
        self.by_server[self.server] = self
        self.process: subprocess.Popen[bytes]
        self.call: tuple[str, str] | None = None
        self.connection: Connection | None = None
        self.reports: list[Any] = []
        self.closed = asyncio.Event()                   # the connection
        self.left_at_close: list[int] = []              # the workers' processes at that moment

    async def serve(self, connection: Connection) -> None:
        if self.launch is None:
            raise RuntimeError("no watchdog is awaited there")
        self.connection = connection
        connection.on_close.append(self._on_close)
        await connection.write(json.dumps(self.launch))
        while True:                                     # to the connection's end, `answer` included
            self.reports.append(json.loads(await connection.read()))

    def _on_close(self) -> None:
        self.left_at_close = processes(self.machine.place + "/")
        self.closed.set()

    async def answer(self) -> None:
        """The call's answer, as the library writes it when a procedure returns."""
        assert self.connection is not None
        await self.connection.write(None)

    async def order_end(self, place: str) -> None:
        assert self.connection is not None
        await self.connection.write(json.dumps({"end": place}))

    async def reported(self, count: int) -> list[Any]:
        await until(lambda: len(self.reports) >= count, f"report {count}", WAIT)
        return self.reports

    async def exited(self) -> int:
        """The watchdog's return code, its connection closed and its reports read."""
        code = await self.machine.exited(self.process)
        if self.connection is not None:
            await asyncio.wait_for(self.closed.wait(), WAIT)
        return code


async def launch_TAT_watchdog(arg: tuple[str, str], connection: Connection) -> None:
    run = Run.by_server[connection.server]
    run.call = arg
    await run.serve(connection)


@pytest.fixture
async def machine(tmp_path, monkeypatch):
    monkeypatch.setitem(Remote_Procedures, "launch_TAT_watchdog", launch_TAT_watchdog)
    machine = Machine(tmp_path)
    try:
        yield machine
    finally:
        await machine.close()


def ended(machine: Machine, index: int, return_code: int, *failed: str) -> dict[str, Any]:
    return {"ended": {"place": f"{machine.place}/{index}", "return_code": return_code, "failed": list(failed),
                      "killed_for_memory": None}}


# -- the acceptance ----------------------------------------------------------------

async def test_a_refused_watchdog_touches_nothing(machine):
    left = machine.left(f"{machine.place}/1")
    run = await machine.run(refused=True)
    assert await run.exited() != 0
    assert run.call == [machine.place, socket.gethostname()]
    assert "no watchdog is awaited there" in machine.stderr()       # the RPC host's words
    assert running(left) and not (machine.directory / "log").exists()


async def test_a_watchdog_refused_beside_an_accepted_one_leaves_it_untouched(machine):
    first = await machine.run(machine.worker(1, FOREVER))
    [pid] = await machine.noted("started")
    second = await machine.run(refused=True)
    assert await second.exited() != 0
    assert running(first.process.pid) and running(pid) and first.reports == []


async def test_a_watchdog_that_cannot_connect_touches_nothing(machine):
    left = machine.left(f"{machine.place}/1")
    with socket.socket() as deaf:                       # bound, not listening: it refuses
        deaf.bind(("127.0.0.1", 0))
        address = "127.0.0.1:%d" % deaf.getsockname()[1]
        assert await machine.exited(machine.start(PROGRAM, machine.place, RPC_Host=address)) != 0
    assert machine.stderr() == f"cannot connect to {address}: Connection refused\n"

    async def hang_up(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.read(1000)
        writer.close()
    async with await asyncio.start_server(hang_up, "127.0.0.1", 0) as server:
        address = "127.0.0.1:%d" % server.sockets[0].getsockname()[1]
        assert await machine.exited(machine.start(PROGRAM, machine.place, RPC_Host=address)) != 0
    assert machine.stderr() == "connection closed\n"
    assert running(left) and not (machine.directory / "log").exists()


async def test_what_an_earlier_run_left_is_killed(machine):
    """Its watchdog included, alive but stopped, so that it ends nothing
    itself; not a neighbour place, nor an ancestor of the new watchdog."""
    first = await machine.run(machine.worker(1, "child(start_new_session=True)\n" + FOREVER))
    [child] = await machine.noted("child")
    [worker] = machine.notes("started")
    os.kill(first.process.pid, signal.SIGSTOP)
    left = [first.process.pid, worker, child, machine.left(machine.place), machine.left(f"{machine.place}/10")]
    neighbours = [machine.left(place) for place in (
        f"{machine.place}2", f"{machine.place}2/1", f"{machine.conversation}", f"{machine.conversation}0/local/1")]
    second = await machine.run(machine.worker(1, "note(second=True)\nwait_for_release()"),
                               program=["sh", "-c", '"$@"; exit $?', "sh", *MADE_UP])
    await machine.noted("second")
    assert [pid for pid in left if running(pid)] == []
    assert all(map(running, neighbours))
    machine.release()
    assert await second.exited() == 0                   # the shell's, an ancestor at the machine's place
    assert all(map(running, neighbours))


# -- the workers -------------------------------------------------------------------

async def test_the_launch_reaches_the_worker(machine):
    run = await machine.run(
        machine.worker(1, "note(arguments=sys.argv[1:], environment=dict(os.environ), session=os.getsid(0))\n"
                          "print('for the log', file=sys.stderr)",
                       "-o", "an option", environment={"GIVEN": "launch", "OVERLAID": "launch"}),
        OVERLAID="watchdog", INHERITED="watchdog")
    assert await run.exited() == 0
    [pid], [environment] = machine.notes("started"), machine.notes("environment")
    assert machine.notes("arguments") == [["-o", "an option"]]
    assert {name: environment[name] for name in ("TAT_WORKER_PLACE", "GIVEN", "OVERLAID", "INHERITED")} == {
        "TAT_WORKER_PLACE": f"{machine.place}/1", "GIVEN": "launch", "OVERLAID": "launch", "INHERITED": "watchdog"}
    assert machine.notes("session") == [pid]            # a session of its own
    assert "for the log\n" in machine.log() and machine.stderr() == ""
    assert run.reports == [ended(machine, 1, 0)]


FAILED = ["line 1\nline 2", "\N{FOR ALL}x. P x", "x" * 300_000]            # more than a pipe holds


@pytest.mark.parametrize("code, return_code, failed", [
    (f"print(json.dumps({{'failed': {FAILED[:2]} + ['x' * 300_000]}}))\nsys.exit(2)", 2, FAILED),
    ("sys.exit(3)", 3, []),
    ("sys.exit(0)", 0, []),
    ("""print('{"failed": ["cut', end="", flush=True)\nos.kill(os.getpid(), signal.SIGKILL)""", 137, []),
    ("os.kill(os.getpid(), signal.SIGTERM)", 143, []),
], ids=["failed", "silent", "dismissed", "SIGKILL", "SIGTERM"])
async def test_the_majors_end_is_reported_and_it_is_not_started_again(machine, code, return_code, failed):
    """And the watchdog ends, since no worker runs and none waits."""
    run = await machine.run(machine.worker(1, code, major=True), restart_backoff=[0])
    assert await run.exited() == 0
    assert run.reports == [ended(machine, 1, return_code, *failed)]
    assert len(machine.notes("started")) == 1


async def test_a_command_that_cannot_be_started_is_a_workers_end(machine):
    missing = str(machine.directory / "missing")
    run = await machine.run({**machine.worker(1, "", major=True), "command": [missing]})
    assert await run.exited() == 0
    assert run.reports == [ended(machine, 1, 127, f"[Errno 2] No such file or directory: '{missing}'")]


async def test_a_workers_end_ends_what_it_left_and_nothing_else(machine):
    """Its processes in other sessions too, one holding its standard output;
    the neighbour `…/10` of `…/1` lives on."""
    run = await machine.run(machine.worker(1, "child(start_new_session=True)\nchild()\nwait_for_release()"),
                            machine.worker(10, FOREVER))
    children = await machine.noted("child", 2)
    [neighbour] = await machine.noted("started", index=10)
    other = machine.left(f"{machine.place}/100")
    machine.release()
    assert await run.reported(1) == [ended(machine, 1, 0)]
    assert not any(map(running, children)) and running(neighbour) and running(other)


async def test_a_servant_is_started_again_after_its_backoff(machine):
    """The waits of `restart_backoff` in turn, the last repeated; not after
    it exited 0, and then no worker is left."""
    run = await machine.run(machine.worker(1, "note(ended=True)\nsys.exit(0 if life == 4 else 3)"),
                            restart_backoff=[0.1, 0.3])
    assert await run.exited() == 0
    assert run.reports == [ended(machine, 1, code) for code in (3, 3, 3, 0)]
    assert len(machine.notes("started")) == 4
    times = machine.notes("time")                       # of each start and each end
    assert [after - before >= wait for before, after, wait in zip(times[1::2], times[2::2], (0.1, 0.3, 0.3))] == [
        True, True, True]


# -- the orders --------------------------------------------------------------------

async def test_an_order_ends_a_worker_and_it_is_started_again(machine):
    run = await machine.run(machine.worker(1, "child(start_new_session=True)\n" + FOREVER),
                            machine.worker(10, FOREVER), restart_backoff=[0])
    [child] = await machine.noted("child")
    [worker], [neighbour] = machine.notes("started", 1), await machine.noted("started", index=10)
    await run.order_end(f"{machine.place}/1")
    [_, again] = await machine.noted("started", 2, index=1)
    assert await run.reported(1) == [ended(machine, 1, 137)]
    assert not running(worker) and not running(child)
    assert running(again) and running(neighbour)


async def test_an_order_for_a_place_where_nothing_runs_does_nothing(machine):
    """A place the machine has not, and one waiting to be started again: the
    order after them is carried out, and is the only one to show."""
    run = await machine.run(machine.worker(1, "sys.exit(3)"), machine.worker(2, FOREVER))
    await run.reported(1)
    await machine.noted("started", index=2)
    for index in (7, 1, 2):
        await run.order_end(f"{machine.place}/{index}")
    assert await run.reported(2) == [ended(machine, 1, 3), ended(machine, 2, 137)]
    assert len(machine.notes("started")) == 2


async def test_an_order_ends_the_major_for_good(machine):
    run = await machine.run(machine.worker(1, FOREVER, major=True), restart_backoff=[0])
    await machine.noted("started")
    await run.order_end(f"{machine.place}/1")
    assert await run.exited() == 0
    assert run.reports == [ended(machine, 1, 137)] and len(machine.notes("started")) == 1


# -- the watch on provers and memory ------------------------------------------------

@pytest.fixture(scope="module")
def provers(tmp_path_factory):
    """The directory of stand-in provers: Python by other names, `other` not
    a prover's."""
    directory = tmp_path_factory.mktemp("provers")
    shutil.copy(os.path.realpath(sys.executable), directory / "other")
    for name in ("eprover", "z3"):
        os.link(directory / "other", directory / name)
    return str(directory)


async def test_a_prover_over_its_memory_is_killed(machine, provers):
    """The major's, as a servant's; its worker lives on."""
    run = await machine.run(
        machine.worker(1, "prover('z3', 0)\nprover('other', 300)\nprover('z3', 300)\n" + FOREVER, major=True),
        machine.worker(2, "prover('eprover', 300)\n" + FOREVER), program=MADE_UP,
        watch={"prover_memory_limit": 0.25}, PROVERS=provers)
    small, other, large = await machine.noted("prover", 3, index=1)
    [servants] = await machine.noted("prover", index=2)
    await until(lambda: not running(large) and not running(servants), "the kills", WAIT)
    await machine.readings(3)
    assert running(small) and running(other) and all(map(running, machine.notes("started"))) and run.reports == []


async def test_a_prover_over_its_time_is_killed(machine, provers):
    """The time limit times what each worker's Isabelle has for
    `timeout_scale`; a process at no worker's place is not looked at."""
    scale = "print(json.dumps({'timeout_scale': %g}), flush=True)\nprover('z3', 0)\n" + FOREVER
    neighbour = machine.start([str(Path(provers, "z3")), "-S", "-c", "import time; time.sleep(600)"],
                              f"{machine.conversation}/other/1", PYTHONHOME=sys.base_prefix)
    run = await machine.run(machine.worker(1, scale % 2), machine.worker(2, scale % 1000),
                            program=MADE_UP, watch={"prover_time_limit": 0.5}, PROVERS=provers)
    [short], [long] = await machine.noted("prover", index=1), await machine.noted("prover", index=2)
    before = time.monotonic()
    await until(lambda: not running(short), "the kill", WAIT)
    assert time.monotonic() - before > 0.5
    await machine.readings(3)
    assert running(long) and running(neighbour.pid) and run.reports == []


async def test_whom_the_kernel_kills_first(machine, provers):
    """A prover, then a servant, then the major, whose value stays."""
    def value(pid: int | str) -> int:
        return int(Path(f"/proc/{pid}/oom_score_adj").read_text())
    await machine.run(machine.worker(1, "prover('z3', 0)\nprover('other', 0)\n" + FOREVER, major=True),
                      machine.worker(2, FOREVER), PROVERS=provers)
    prover, other = await machine.noted("prover", 2)
    [major], [servant] = machine.notes("started", 1), await machine.noted("started", index=2)
    await until(lambda: value(prover) == 1000, "the prover's value", WAIT)
    assert value(servant) == 900 and value(major) == value(other) == value("self")


async def test_low_memory_ends_the_largest_provers(machine, provers):
    """Until enough of it is free."""
    machine.memory_in_use(90 * GIB - 250 * MIB)
    run = await machine.run(
        machine.worker(1, "prover('z3', 0)\nprover('other', 100)\nprover('eprover', 200)\n" + FOREVER, major=True),
        machine.worker(2, FOREVER), program=MADE_UP, PROVERS=provers)
    small, other, large = await machine.noted("prover", 3)
    await until(lambda: not running(large), "the kill", WAIT)
    await machine.readings(3)
    assert running(small) and running(other) and all(map(running, machine.notes("started"))) and run.reports == []


async def test_memory_lower_still_ends_the_largest_servant(machine, provers):
    """The provers first; then one servant, which is started again once
    memory is not low."""
    machine.memory_in_use(95 * GIB - 250 * MIB)
    run = await machine.run(
        machine.worker(1, "use(400)\n" + FOREVER, major=True),
        machine.worker(2, "use(100)\nnote(used=True)\n" + FOREVER),
        machine.worker(3, "wait_for_release()\nprover('z3', 0)\nuse(300 if life == 1 else 0)\n" + FOREVER),
        program=MADE_UP, restart_backoff=[0], watch={"memory_restart_at": 0.9548}, PROVERS=provers)
    await machine.noted("used")
    machine.release()
    [report] = await run.reported(1)
    figures = report["ended"].pop("killed_for_memory")
    assert report == {"ended": {"place": f"{machine.place}/3", "return_code": 137, "failed": []}}
    assert figures["limit"] == 100 and 95.5 <= figures["used"] <= 95.9 and 0.2 <= figures["by_worker"] <= 0.4
    assert not any(map(running, machine.notes("prover")))
    await machine.logged("waits until memory is not low")
    await machine.readings(3)
    assert len(machine.notes("started")) == 3 and running(*machine.notes("started", 1))
    machine.memory_in_use(0)
    await machine.noted("started", 2, index=3)
    assert len(run.reports) == 1 and len(machine.notes("started")) == 4


@pytest.mark.parametrize("arguments, kills", [([], 2), (["nothing ends"], 1)], ids=["ended", "still ending"])
async def test_one_servant_after_another_ends_while_memory_stays_low(machine, arguments, kills):
    """The next one only once the last has ended: until then its memory is
    not free yet.  None is on the major's machine, so nothing is told."""
    machine.memory_in_use(96 * GIB)
    run = await machine.run(machine.worker(1, FOREVER), machine.worker(2, FOREVER), program=MADE_UP + arguments,
                            restart_backoff=[0])
    await run.reported(kills)
    await machine.readings(5)
    assert len(run.reports) == kills and all(report["ended"]["killed_for_memory"] for report in run.reports)
    assert len(machine.notes("started")) == 2


async def test_memory_running_out_with_nothing_left_to_kill_is_told_once(machine, provers):
    """And again only once the use was 2 GiB below what counts as low, not
    when it wavers there."""
    machine.memory_in_use(96 * GIB)
    run = await machine.run(machine.worker(1, "use(200)\nprover('z3', 0)\n" + FOREVER, major=True), program=MADE_UP,
                            PROVERS=provers)
    [report] = await run.reported(1)
    figures = report["memory_running_out"]
    assert figures["limit"] == 100 and 96 <= figures["used"] <= 96.4 and 0 <= figures["by_worker"] <= 0.4
    for size, reports in (92, 1), (89, 1), (96, 1), (87, 1), (96, 2):
        machine.memory_in_use(size * GIB)
        await machine.readings(3)
        assert len(run.reports) == reports
    [prover] = await machine.noted("prover")
    assert running(*machine.notes("started")) and not running(prover)


# -- the watchdog's own end --------------------------------------------------------

async def test_the_call_answered_lets_the_workers_end_by_themselves(machine):
    """Its connection stays open meanwhile, and their ends are reported; a
    servant is not started again, nor is one that waits for it."""
    run = await machine.run(machine.worker(1, "wait_for_release()\nnote(ended=True)", major=True),
                            machine.worker(2, "wait_for_release()\nnote(ended=True)\nsys.exit(2)"),
                            machine.worker(3, "sys.exit(3)"), restart_backoff=[0.1, 1000])
    await run.reported(2)                               # the third worker's two ends
    await machine.noted("started", 4)
    [major] = machine.notes("started", 1)
    await run.answer()
    await machine.logged("The call is answered")
    assert running(major) and not run.closed.is_set()
    machine.release()
    assert await run.exited() == 0
    assert len(machine.notes("ended")) == 2 and len(machine.notes("started")) == 4
    assert run.reports[:2] == [ended(machine, 3, 3)] * 2 and run.left_at_close == []
    assert sorted(run.reports[2:], key=str) == [ended(machine, 1, 0), ended(machine, 2, 2)]


async def test_a_worker_that_does_not_end_by_itself_is_killed(machine):
    run = await machine.run(machine.worker(1, "child(start_new_session=True)\n" + FOREVER, major=True),
                            machine.worker(2, "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n" + FOREVER), unwind=0.5)
    pids = await machine.noted("child") + await machine.noted("started", 2)
    before = time.monotonic()
    await run.answer()
    assert await run.exited() == 0
    assert time.monotonic() - before >= 0.5
    assert run.left_at_close == [] and not any(map(running, pids))
    assert sorted(run.reports, key=str) == [ended(machine, 1, 137), ended(machine, 2, 137)]


HOST = """
import asyncio, logging, sys
from Isabelle_RPC_Host import Server, isabelle_remote_procedure

@isabelle_remote_procedure("launch_TAT_watchdog")
async def launch_TAT_watchdog(arg, connection):
    await connection.write(sys.argv[1])
    await connection.read()

async def main():
    server = Server("127.0.0.1:0", logging.getLogger())
    await server.start()
    print(server.addr, flush=True)
    await server.run_server()

asyncio.run(main())
"""


@pytest.mark.parametrize("code, unwind, by_itself", [
    ("wait_for_release()\nnote(ended=True)", WAIT, [True]), (FOREVER, 0.5, [])], ids=["ends", "killed"])
async def test_the_rpc_host_killed_the_machine_is_cleaned(machine, code, unwind, by_itself):
    """As when the call is answered."""
    launch = {"keepalive": {"interval": 300, "timeout": 60}, "restart_backoff": [0], **WATCH,
              "workers": [machine.worker(1, "child(start_new_session=True)\n" + code)]}
    host = await asyncio.create_subprocess_exec(sys.executable, "-c", HOST, json.dumps(launch),
                                                stdout=asyncio.subprocess.PIPE)
    try:
        assert host.stdout is not None
        address = (await asyncio.wait_for(host.stdout.readline(), WAIT)).decode().strip()
        watchdog = machine.start(MADE_UP, machine.place, RPC_Host=address, TAT_WATCHDOG_UNWIND_SECONDS=str(unwind))
        pids = await machine.noted("child") + machine.notes("started")
    finally:
        host.kill()
        await host.wait()
    await machine.logged("The RPC host is gone")
    machine.release()
    assert await machine.exited(watchdog) == 0
    assert machine.notes("ended") == by_itself
    assert not any(map(running, pids)) and len(machine.notes("started")) == 1


async def test_with_no_worker_it_ends(machine):
    left = machine.left(f"{machine.place}/1")
    run = await machine.run()
    assert await run.exited() == 0
    assert run.reports == [] and not running(left)


async def test_without_proc_it_keeps_the_workers_by_their_process_groups(machine):
    left = machine.left(f"{machine.place}/1")
    program = [sys.executable, "-c", f"""
import asyncio, pathlib, sys
sys.path.insert(0, {str(Path(PROGRAM[-1]).parent)!r})
import watchdog
watchdog.PROC = pathlib.Path("/nonexistent")
sys.exit(asyncio.run(watchdog.main()))
"""]
    run = await machine.run(machine.worker(1, "child()\nif life == 1: sys.exit(3)\n" + FOREVER),
                            program=program, restart_backoff=[0], unwind=0)
    children = await machine.noted("child", 2)
    assert await run.reported(1) == [ended(machine, 1, 3)] and not running(children[0]) and running(children[1])
    await run.order_end(f"{machine.place}/1")
    children = await machine.noted("child", 3)
    assert await run.reported(2) == [ended(machine, 1, 3), ended(machine, 1, 137)] and not running(children[1])
    await run.answer()
    assert await run.exited() == 0
    assert not any(map(running, children + machine.notes("started")))
    assert running(left)                                # it looks for no leftovers


# -- the pieces --------------------------------------------------------------------

NONE_V1 = 9223372036854771712           # what cgroup v1 says when nothing is set
# The files of the limits and of the use, and the lines of `memory.stat` that the kernel can take back
V1 = ["memory.limit_in_bytes"], "memory.usage_in_bytes", ["total_active_file", "total_inactive_file"]
V2 = ["memory.high", "memory.max"], "memory.current", ["active_file", "inactive_file", "slab_reclaimable"]


@pytest.mark.parametrize("cgroup, mounts, files, found", [
    # systemd's, the limit two levels up; the root of a hierarchy has no such files
    ("0::/user.slice/user-1.slice/run.scope", "/ {}/c - cgroup2 cgroup2 rw", {
        "c/user.slice/user-1.slice/run.scope": (V2, ("max", "max"), 5, 1),
        "c/user.slice/user-1.slice": (V2, ("max", "max"), 7, 2),
        "c/user.slice": (V2, ("max", 40), 30, 5)}, (15, 40)),
    # the nearest of two; a mount with no name for its source before it
    ("0::/a/b", "/ {}/tmp - tmpfs  rw\n/ {}/c - cgroup2 cgroup2 rw", {
        "c/a/b": (V2, ("max", 50), 30, 0), "c/a": (V2, ("max", 40), 30, 0)}, (30, 50)),
    # a container that sees its own part of the hierarchy, and one that sees its own as the whole
    ("0::/docker/x/job", "/docker/x {}/c - cgroup2 cgroup2 rw", {"c/job": (V2, ("max", 40), 30, 0)}, (30, 40)),
    ("0::/", "/ {}/c - cgroup2 cgroup2 rw", {"c": (V2, ("max", 40), 30, 5)}, (15, 40)),
    # Slurm's on cgroup v1, beside a v2 hierarchy without controllers
    ("0::/system.slice\n4:cpuset:/\n9:memory:/slurm/uid_1/job_2/step_0",
     "/ {}/u - cgroup2 cgroup2 rw\n/ {}/cpu - cgroup cgroup rw,cpuset\n/ {}/m - cgroup cgroup rw,memory", {
         "u/system.slice": (V2, ("max", 10), 10, 0), "cpu/slurm": (V1, (10,), 10, 0),
         "m/slurm/uid_1/job_2/step_0": (V1, (NONE_V1,), 5, 1), "m/slurm/uid_1/job_2": (V1, (40,), 30, 5),
         "m": (V1, (NONE_V1,), 90, 0)}, (20, 40)),
    # `memory.high` holds too, alone or as the lower
    ("0::/a", "/ {}/c - cgroup2 cgroup2 rw", {"c/a": (V2, (40, "max"), 30, 0)}, (30, 40)),
    ("0::/a", "/ {}/c - cgroup2 cgroup2 rw", {"c/a": (V2, (40, 50), 30, 0)}, (30, 40)),
    # no limit below the machine's memory
    ("0::/a", "/ {}/c - cgroup2 cgroup2 rw", {"c/a": (V2, ("max", 200), 30, 0)}, (75, 100)),
    ("0::/a", "/ {}/c - cgroup2 cgroup2 rw", {}, (75, 100)),
    (None, None, {}, (75, 100)),
], ids=["v2", "nearest", "container", "namespace", "v1", "high alone", "high below max", "above the machine",
        "no memory controller", "no cgroups"])
def test_the_memory_watched(tmp_path, monkeypatch, cgroup, mounts, files, found):
    """Its use and its limit, in GiB, on a machine of 100 GiB with 25
    available; each part of a cgroup's use that the kernel can take back is of
    the size given last."""
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "meminfo").write_text(f"MemTotal:  {100 << 20} kB\nMemFree:  1 kB\nMemAvailable:  {25 << 20} kB\n"
                                  "HugePages_Total:       0\n")
    if cgroup is not None:
        (proc / "self" / "cgroup").write_text(cgroup + "\n")
        (proc / "self" / "mountinfo").write_text("".join(
            f"30 28 0:32 {line}\n".replace(" - ", " rw,nosuid shared:10 - ").replace("{}", str(tmp_path))
            for line in mounts.splitlines()))
    for directory, ((limit_files, use_file, parts), limits, use, reclaimable) in files.items():
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
        for name, limit in zip(limit_files, limits, strict=True):
            (tmp_path / directory / name).write_text(f"{limit if limit in ('max', NONE_V1) else limit * GIB}\n")
        (tmp_path / directory / use_file).write_text(f"{use * GIB}\n")
        (tmp_path / directory / "memory.stat").write_text(
            f"anon 1\nfile {use * GIB}\n" + "".join(f"{part} {reclaimable * GIB}\n" for part in parts))
    monkeypatch.setattr(W, "PROC", proc)
    used, limit = W.Memory().read()
    assert (used / GIB, limit / GIB) == found


def test_the_memory_of_this_machine():
    used, limit = W.Memory().read()
    assert 0 < used < limit


@pytest.mark.parametrize("limit, fraction, at", [(100, 0.9, 90), (100, 0.95, 95), (16, 0.9, 14), (16, 0.95, 14)])
def test_memory_is_low_at_a_fraction_or_two_gib_from_the_limit(limit, fraction, at):
    assert W.Memory_Use(round(at * GIB), limit * GIB).reaches(fraction)
    assert not W.Memory_Use(round(at * GIB) - 1, limit * GIB).reaches(fraction)


@pytest.mark.parametrize("stat, over", [
    ("7 (z3) R 1 7 7 0 -1 4194304 1 0 0 0 5 1 0 0 39 19 1 0 55 0", False),
    ("7 (a) Z (b) Z 1 7 7 0 -1 4194304 1 0 0 0 5 1 0 0 39 19 1 0 55 0", True),
    # its first thread over, and others ending still
    ("7 (poly) Z 1 7 7 0 -1 4194304 1 0 0 0 5 1 0 0 39 19 9 0 55 0", False),
    (None, True)], ids=["runs", "zombie", "threads left", "gone"])
def test_a_process_is_over_once_its_memory_is_free(tmp_path, monkeypatch, stat, over):
    monkeypatch.setattr(W, "PROC", tmp_path)
    if stat is not None:
        (tmp_path / "7").mkdir()
        (tmp_path / "7" / "stat").write_text(stat + "\n")
    assert W._has_ended(7) is over


async def test_the_log_replaces_logs_a_week_old(machine):
    directory = machine.directory / "log"
    directory.mkdir()
    gone = subprocess.Popen(["true"])
    gone.wait()
    old, live, recent = (directory / f"TAT_watchdog_{pid}_{name}.log" for pid, name in (
        (gone.pid, "old"), (os.getpid(), "live"), (gone.pid, "recent")))
    other = directory / "RPC_attached_1-1-1.log"
    for path in (old, live, recent, other):
        path.touch()
    week_ago = time.time() - 7 * 86400 - 1
    for path in (old, live, other):
        os.utime(path, (week_ago, week_ago))
    run = await machine.run()
    assert await run.exited() == 0
    names = {path.name for path in directory.iterdir()}
    assert {live.name, recent.name, other.name} < names and old.name not in names
    assert [name for name in names if name.startswith(f"TAT_watchdog_{run.process.pid}_")]


@pytest.mark.parametrize("size", [0, 31, 32, 255, 256, 65535, 65536, 200_000])
async def test_a_message_of_any_size_is_read(size):
    ours, theirs = socket.socketpair()
    reader, writer = await asyncio.open_connection(sock=ours)
    connection = W.Connection(reader, writer)
    text = "x" * max(0, size - 2)                       # the JSON text's quotes
    _, peer = await asyncio.open_connection(sock=theirs)
    peer.writelines(map(msgpack.Packer().pack, [(0, json.dumps(text)), (1, "y" * size), (0, None)]))
    assert await connection.receive() == text
    with pytest.raises(W.Refused) as refused:
        await connection.receive()
    assert str(refused.value) == "y" * size
    assert await connection.receive() is None
    peer.close()
    with pytest.raises(ConnectionResetError, match="connection closed"):
        await connection.receive()
    writer.close()


def test_keepalive():
    with socket.socket() as sock:
        W.keep_alive(sock, 300, 60)
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE) == 1
        idle, interval, count, bound = (sock.getsockopt(socket.IPPROTO_TCP, option) for option in (
            socket.TCP_KEEPIDLE, socket.TCP_KEEPINTVL, socket.TCP_KEEPCNT, socket.TCP_USER_TIMEOUT))
    assert idle == 300 and interval * count == 60 and bound == 360_000


# -- the tool ----------------------------------------------------------------------

USAGE = """
Usage: isabelle TAT_watchdog

  For TAT's cluster only: run a TAT conversation's Isabelle processes on
  one machine, and watch their memory and external provers. TAT starts it
  on the machines of its cluster; it is not run by hand.

"""


@pytest.mark.parametrize("argument", ["-?", "-v", "anything"])
def test_the_tools_usage(argument):
    result = subprocess.run([TOOL, argument], capture_output=True, text=True)
    assert (result.returncode, result.stdout, result.stderr) == (1, USAGE, "")


async def test_the_tool_runs_the_watchdog(machine):
    run = await machine.run(machine.worker(1, "sys.exit(2)", major=True), program=[str(TOOL)],
                            TAT_HOME=str(COMPONENT), ISABELLE_RPC_PYTHON=sys.executable)
    assert await run.exited() == 0
    assert ended(machine, 1, 2) in run.reports
