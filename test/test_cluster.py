"""The driver, its machines and its workers (MODULE_STRUCTURE §4.7), on the
RPC library's own server: the case plays the watchdog and the major over the
wire, so that each message comes when it says; the watchdog's process is one
that never dials.  The acceptance and its refusals, the reports, a lost
major, the ending, and what an Isabelle that called becomes; the queue and
the placement of jobs, on workers made by hand.
Run: python -m pytest test/test_cluster.py
"""

import asyncio
import contextlib
import json
import logging
import math
import socket
import time
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from Isabelle_RPC_Host import Server, isabelle_remote_procedure

import stand_in_isabelle
import stand_ins
from harness import place_of, running, until
from isabelle_theory_agent import isabelle_driver, jobs, toplevel
from isabelle_theory_agent.cluster import cluster_driver, job_driver
from isabelle_theory_agent.cluster.cluster_driver import Cluster_Driver, runs_here, terminated
from isabelle_theory_agent.cluster.configuration import Cluster
from isabelle_theory_agent.cluster.job_driver import did_not_connect
from isabelle_theory_agent.cluster.local import Local_Driver
from isabelle_theory_agent.cluster.settings import Cluster_Settings, Major_Settings
from isabelle_theory_agent.cluster.worker import Isabelle, Machine, Worker, Worker_State
from isabelle_theory_agent.exceptions import TAT_ClusterError, TAT_Interrupt, TAT_MajorError, TAT_StartupError
from isabelle_theory_agent.jobs import LONG, CPU_Share, Load, Threads
from isabelle_theory_agent.launcher import Isabelle_Launcher
from isabelle_theory_agent.model import Conversation
from stand_in_isabelle import Wire

MACHINE = socket.gethostname()
LAUNCH = {"working_directory": "", "port": 0, "client": "claude-code", "cores": 6, "logic": "HOL",
          "directories": ["/d"], "options": ["o=1"], "plugins": ["S.T"]}


def run(scenario):
    asyncio.run(asyncio.wait_for(scenario(), 30))


def lost(reason: str) -> str:
    return f"TAT's major Isabelle process on machine {MACHINE} {reason}; TAT stops"


class Case:
    """One conversation, served in a task of its own as an RPC host or
    `launch_TAT` serves it, and the watchdog and the major that the case
    plays."""

    def __init__(self, directory: Path, monkeypatch: pytest.MonkeyPatch, driver: type[Cluster_Driver[Any]],
                 settings: Cluster_Settings):
        self.directory = directory / "work"
        self.directory.mkdir()
        self.place = f"{place_of(self.directory)}/local"
        self.records = directory / "records"
        monkeypatch.setenv("ISABELLE_TOOL", str(stand_in_isabelle.isabelle(directory)))
        monkeypatch.setenv("ISABELLE_HOME_USER", str(directory))
        monkeypatch.setenv("STAND_IN_RECORDS", str(self.records))
        monkeypatch.setenv("STAND_IN_FAULT", "watchdog never dials")
        monkeypatch.setattr(toplevel, "read_cluster", lambda named: Cluster(driver, settings, None))
        self.launcher = stand_ins.Recording_Launcher()
        self.server = Server("127.0.0.1:0", logging.getLogger(stand_ins.LOGGER))
        self.options = ["-o", "o=1", "-o", "threads=6"]     # Isabelle's, of the major's command
        self.wires: list[Wire] = []
        self.conversation: Conversation | None = None       # once it is served
        self.task: asyncio.Task[None] | None = None

    async def start(self, caller: Isabelle | None = None) -> None:
        """The conversation begun; returns once the major is awaited."""
        launcher = self.launcher if caller is None else Isabelle_Launcher(caller.connection)

        async def conversation() -> None:
            async with toplevel.served(str(self.directory), 0, "claude-code", [("TAT_LAUNCH", json.dumps(LAUNCH))],
                                       launcher, self.server, caller) as (forest, _, server):
                self.conversation = forest.conversation
                await server.serve()
        await self.server.start()
        self.task = asyncio.create_task(conversation())
        await until(self.records.exists, "the watchdog's start")

    async def call(self, procedure: str, *arguments: Any) -> Wire:
        wire = await Wire.dialled(self.server.addr)
        self.wires.append(wire)
        await wire.send(0, [procedure, arguments])
        return wire

    async def watchdog(self) -> Wire:
        """The watchdog accepted, its launch received."""
        wire = await self.call("launch_TAT_watchdog", self.place, "a host name")
        self.launch = json.loads((await wire.receive())[1])
        assert self.launch == {
            "keepalive": {"interval": 300, "timeout": 60}, "restart_backoff": [10, 60, 300],
            "memory_prover_kill_at": 0.9, "memory_restart_at": 0.95,
            "prover_executables": ["eprover", "vampire", "SPASS", "zipperposition", "cvc5-bin", "z3", "veriT"],
            "prover_memory_limit": 8, "prover_time_limit": 600,
            "workers": [{"place": f"{self.place}/1", "environment": {"RPC_Host": self.server.addr}, "major": True,
                         "command": [str(self.records.parent / "isabelle"), "TAT_worker",
                                     "-n", "-l", "HOL", "-d", "/d", *self.options, "-P", "S.T"]}]}
        return wire

    async def major(self) -> Wire:
        """The major connected, and TAT serving."""
        wire = await self.call("launch_TAT_worker", f"{self.place}/1", [], 4)
        callback = await wire.asked()
        assert callback is not None and callback[1] == "TAT.log_directory"
        await wire.send(callback[0], [None, None])
        await until(lambda: self.conversation is not None, "TAT serving")
        return wire

    def ended_report(self, return_code: int, killed_for_memory: dict[str, float] | None = None) -> dict[str, Any]:
        """The watchdog's report of the major's end."""
        return {"ended": {"place": f"{self.place}/1", "return_code": return_code, "failed": [],
                          "killed_for_memory": killed_for_memory}}

    async def refused(self, procedure: str, place: str, *arguments: Any) -> str:
        """The last line of the refusal of a call."""
        tag, text = await (await self.call(procedure, place, *arguments)).receive()
        assert tag == 1
        return text.splitlines()[-1]

    async def ended(self) -> BaseException:
        """What ended the conversation; afterwards the lock is free, and the
        process started for the watchdog is gone."""
        assert self.task is not None
        await asyncio.wait({self.task})
        with toplevel._held(self.directory):
            pass
        assert not any(running(json.loads(line)["pid"]) for line in self.records.read_text().splitlines())
        ended_by = self.task.exception()
        assert ended_by is not None
        return ended_by

    def cluster(self) -> list[tuple[str, dict[str, Any]]]:
        """The log's records of the cluster."""
        [directory] = (self.directory / ".tat" / "log").iterdir()
        return [(r["event"], r["data"]) for r in stand_ins.records("cluster", directory)]


@contextlib.asynccontextmanager
async def case(tmp_path, monkeypatch, driver: type[Cluster_Driver[Any]] = Local_Driver, **settings: Any):
    c = Case(tmp_path, monkeypatch, driver, Cluster_Settings(**settings))
    try:
        yield c
    finally:
        for wire in c.wires:
            wire.close()
        if c.task is not None and not c.task.done():
            c.task.cancel()
            await asyncio.wait({c.task})
        c.server.stop_server()


# -- the places --------------------------------------------------------------------

def test_a_place_is_accepted_once_and_only_while_it_is_awaited(tmp_path, monkeypatch):
    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            await c.start()
            nobody = "tat-000000000000/local"
            assert await c.refused("launch_TAT_watchdog", nobody, "h") == \
                f"LookupError: no watchdog is awaited at {nobody}"
            assert await c.refused("launch_TAT_worker", f"{nobody}/1", [], 4) == \
                f"LookupError: no worker is awaited at {nobody}/1"
            assert await c.refused("launch_TAT_worker", f"{c.place}/2", [], 4) == \
                f"LookupError: no worker is awaited at {c.place}/2"
            watchdog = await c.watchdog()
            assert await c.refused("launch_TAT_watchdog", c.place, "h") == \
                f"LookupError: no watchdog is awaited at {c.place}"
            major = await c.major()
            assert await c.refused("launch_TAT_worker", f"{c.place}/1", [], 4) == \
                f"LookupError: no worker is awaited at {c.place}/1"
            # the live ones are untouched
            assert c.conversation is not None and not c.conversation.ending.entered
            c.conversation.ending.end(TAT_Interrupt("SIGTERM"))
            assert await major.receive() == [0, None] == await watchdog.receive()
            # the ending is on, and awaits nobody any more
            assert await c.refused("launch_TAT_watchdog", c.place, "h") == \
                f"LookupError: no watchdog is awaited at {c.place}"
            watchdog.close()
            assert isinstance(await c.ended(), TAT_Interrupt)
            assert [event for event, _ in c.cluster()] == [
                "configured", "worker_starting", "worker_connected", "worker_released"]
    run(scenario)


# -- the ending --------------------------------------------------------------------

def test_a_report_that_crosses_the_answer_closes_nothing(tmp_path, monkeypatch):
    """The watchdog's machine is clean when its connection closes, and not
    before, whatever it reports meanwhile."""
    read = asyncio.Event()
    reported = Cluster_Driver._reported

    def reading(self, machine, report):
        reported(self, machine, report)
        read.set()
    monkeypatch.setattr(Cluster_Driver, "_reported", reading)

    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            await c.start()
            watchdog, major = await c.watchdog(), await c.major()
            assert c.conversation is not None and c.task is not None
            c.conversation.ending.end(TAT_Interrupt("SIGTERM"))
            assert await major.receive() == [0, None] == await watchdog.receive()
            for _ in range(2):
                await watchdog.send(0, json.dumps({**c.ended_report(0), "later": 1}))
                await read.wait()
                read.clear()
            assert not c.task.done()
            with pytest.raises(TAT_StartupError, match=" is held by another TAT conversation"):
                with toplevel._held(c.directory):
                    pass
            watchdog.close()
            assert isinstance(await c.ended(), TAT_Interrupt)
            [told] = [m for m in c.launcher.told if m[0] == "ending"]
            assert isinstance(told[1], TAT_Interrupt) and ("cleaning_up",) not in c.launcher.told
    run(scenario)


def test_another_machine_is_cleaned_up_before_the_lock_is_free(tmp_path, monkeypatch):
    """The launcher is told of the end first, then of the clean-up; a slow
    `close` is waited for."""
    closing, closed = asyncio.Event(), asyncio.Event()

    class Driver(Local_Driver):
        async def provision(self):
            await super().provision()
            Machine(self, "cn-05", "cn-05")

        async def close(self):
            closing.set()
            await closed.wait()
            await super().close()

    async def scenario():
        async with case(tmp_path, monkeypatch, Driver) as c:
            await c.start()
            watchdog = await c.watchdog()
            await c.major()
            assert c.conversation is not None and c.task is not None
            c.conversation.ending.end(TAT_Interrupt("SIGTERM"))
            watchdog.close()
            await closing.wait()
            assert [m[0] for m in c.launcher.told] == [
                "line", "log_directory", "build_base_heap", "serving", "ending", "cleaning_up"]
            with pytest.raises(TAT_StartupError, match=" is held by another TAT conversation"):
                with toplevel._held(c.directory):
                    pass
            closed.set()
            assert isinstance(await c.ended(), TAT_Interrupt)
    run(scenario)


def test_the_ending_of_an_isabelle_that_called_is_bounded(tmp_path, monkeypatch):
    """A watchdog that never closes its connection: `close` still runs."""
    monkeypatch.setattr(Isabelle_Launcher, "ending_bound", 0.2)

    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            elsewhere = stand_ins.Recorder()
            elsewhere.client_addr = ("192.0.2.1", 0)
            await c.start(Isabelle(elsewhere, [], 4))
            await c.watchdog()
            await c.major()
            assert c.conversation is not None
            c.conversation.ending.end(RuntimeError("tat-bug"))
            assert str(await c.ended()) == "tat-bug"
    run(scenario)


# -- a lost major ------------------------------------------------------------------

@pytest.mark.parametrize("first", ["report", "connection", "watchdog"])
def test_a_connected_major_is_lost_once_whatever_tells_first(tmp_path, monkeypatch, first):
    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            await c.start()
            watchdog, major = await c.watchdog(), await c.major()
            assert c.conversation is not None
            if first == "report":
                await watchdog.send(0, json.dumps(c.ended_report(137)))
                assert await major.receive() is None        # its connection is closed, not answered
            elif first == "connection":
                major.close()
            if first != "watchdog":
                assert await watchdog.receive() == [0, None]
            watchdog.close()
            ended_by = await c.ended()
            assert isinstance(ended_by, TAT_MajorError) and str(ended_by) == lost("was lost: connection closed")
            assert [event for event, _ in c.cluster()].count("worker_lost") == 1
            # a call on it, begun now, raises what ended the conversation and enters nothing
            with pytest.raises(TAT_MajorError) as raised:
                await isabelle_driver.state_exists(c.conversation, "slot")
            assert raised.value is ended_by
    run(scenario)


def test_a_watchdog_gone_before_the_major_connected(tmp_path, monkeypatch):
    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            await c.start()
            (await c.watchdog()).close()
            assert str(await c.ended()) == lost("cannot be started: connection closed")
    run(scenario)


def test_the_user_ends_a_conversation_whose_major_has_not_connected(tmp_path, monkeypatch):
    """The major's end is ordered: it has no call that could be answered."""
    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            await c.start()
            watchdog = await c.watchdog()
            [driver] = cluster_driver._drivers
            driver.conversation.ending.end(TAT_Interrupt("SIGTERM"))
            assert await watchdog.receive() == [0, json.dumps({"end": f"{c.place}/1"})]
            await watchdog.send(0, json.dumps(c.ended_report(-9)))
            assert await watchdog.receive() == [0, None]
            watchdog.close()
            assert isinstance(await c.ended(), TAT_Interrupt)
    run(scenario)


@pytest.mark.parametrize("answer", ["a line", "nothing", "never"])
def test_the_driver_explains_the_loss_of_the_major(tmp_path, monkeypatch, answer):
    """Its line stands in place of the framework's; it has a bound."""
    monkeypatch.setattr(job_driver, "EXPLANATION_BOUND", 0.2 if answer == "never" else 10.0)

    class Driver(Local_Driver):
        async def explain_loss(self, worker: Worker) -> str | None:
            assert worker is self.major
            if answer == "never":
                await asyncio.Event().wait()
            return "The Slurm job 7 reached its time limit." if answer == "a line" else None

    async def scenario():
        async with case(tmp_path, monkeypatch, Driver) as c:
            await c.start()
            watchdog, major = await c.watchdog(), await c.major()
            major.close()
            assert await watchdog.receive() == [0, None]
            watchdog.close()
            assert str(await c.ended()) == ("The Slurm job 7 reached its time limit." if answer == "a line"
                                            else lost("was lost: connection closed"))
    run(scenario)


def test_a_drivers_task_that_fails_ends_the_conversation(tmp_path, monkeypatch):
    class Driver(Local_Driver):
        async def explain_loss(self, worker: Worker) -> str | None:
            raise RuntimeError("driver-bug")

    async def scenario():
        async with case(tmp_path, monkeypatch, Driver) as c:
            await c.start()
            watchdog, major = await c.watchdog(), await c.major()
            major.close()
            assert await watchdog.receive() == [0, None]
            watchdog.close()
            assert str(await c.ended()) == "driver-bug"
    run(scenario)


# -- memory ------------------------------------------------------------------------

def test_the_user_is_told_that_memory_runs_out(tmp_path, monkeypatch, caplog):
    """The log's record and its warning; the conversation goes on."""
    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            await c.start()
            watchdog = await c.watchdog()
            await c.major()
            await watchdog.send(0, json.dumps({"memory_running_out": {"used": 61.0, "limit": 62.5, "by_worker": 48.3}}))
            await until(lambda: "memory_running_out" in dict(c.cluster()), "the record")
            text = (f"Memory is running out on machine {MACHINE}: 61.0 of 62.5 GiB in use, 48.3 GiB by TAT's major "
                    "Isabelle process, and no prover or servant is left to kill. If it runs out, the system may kill "
                    "the major, which ends the conversation.")
            assert dict(c.cluster())["memory_running_out"] == {
                "machine": MACHINE, "used": 61.0, "limit": 62.5, "by_major": 48.3, "message": text}
            assert [r.message for r in caplog.records if r.levelname == "WARNING"] == [text]
            assert c.conversation is not None and not c.conversation.ending.entered
    run(scenario)


def test_a_kill_for_memory_is_in_the_record_of_a_workers_end(tmp_path, monkeypatch):
    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            await c.start()
            watchdog = await c.watchdog()
            figures = {"used": 61.0, "limit": 62.5, "by_worker": 48.3}
            await watchdog.send(0, json.dumps(c.ended_report(137, figures)))
            assert await watchdog.receive() == [0, None]
            watchdog.close()
            await c.ended()
            assert dict(c.cluster())["worker_ended"] == {
                "id": 0, "return_code": 137, "failed": [], "killed_for_memory": figures}
    run(scenario)


# -- an Isabelle that calls --------------------------------------------------------

def test_an_isabelle_elsewhere_is_not_the_major(tmp_path, monkeypatch):
    """TAT starts one here, which it can only when it was started with
    `isabelle TAT` or `TAT_mcp`; the caller is told where TAT serves, and
    its end, the RPC host's cancellation, ends the conversation — one that
    comes while the ending waits cuts nothing short."""
    elsewhere = stand_ins.Recorder()
    elsewhere.client_addr = ("192.0.2.1", 0)            # an address reserved for documents

    async def scenario():
        async with case(tmp_path, monkeypatch) as c:
            with pytest.raises(TAT_StartupError) as refused:
                async with stand_ins.served(c.directory, elsewhere):
                    pass
            assert str(refused.value) == ("TAT was started the wrong way for the local cluster: it must be started "
                                          "with isabelle TAT or isabelle TAT_mcp")
            assert list(c.directory.iterdir()) == [] and elsewhere.calls == []

            await c.start(Isabelle(elsewhere, [], 4))
            watchdog, major = await c.watchdog(), await c.major()
            await elsewhere.served.wait()
            assert [name for name, _ in elsewhere.calls] == ["TAT.log_directory"]
            assert c.task is not None
            c.task.cancel()
            assert await major.receive() == [0, None] == await watchdog.receive()
            c.task.cancel()
            await asyncio.sleep(0)
            assert not c.task.done()
            watchdog.close()
            await asyncio.wait({c.task})
            assert c.task.cancelled()
            assert (c.directory / "tat.lock").read_bytes() == b""
    run(scenario)


def test_an_isabelle_here_calls_is_the_major_and_goes(tmp_path):
    """`launch_TAT` over the wire: what it is told, and its end, which is
    the major's."""
    async def scenario():
        with Server("127.0.0.1:0", logging.getLogger(stand_ins.LOGGER)) as server:
            await server.start()
            wire = await Wire.dialled(server.addr)
            await wire.send(0, ["launch_TAT", [[], str(tmp_path), 0, "claude-code", [["TAT_CLUSTER", "none"]], 4]])
            told: list[Any] = []
            while not told or not told[-1][1].startswith("TAT is serving on "):
                callback = await wire.asked()
                assert callback is not None
                number, name, argument = callback
                told.append((name, argument[1] if name == "log" else argument))
                await wire.send(number, [None, None])
            [log_directory] = (tmp_path / ".tat" / "log").iterdir()
            assert told[:-1] == [("log", "No cluster configured"), ("TAT.log_directory", str(log_directory)),
                                 ("log", f"Log: {log_directory}")]
            wire.close()
            await until(lambda: "ended" in stand_ins.events("conversation", log_directory), "the ending")
            *_, ending, _ = stand_ins.records("conversation", log_directory)
            assert ending["data"]["message"].endswith(lost("was lost: connection closed"))
            await until(lambda: (tmp_path / "tat.lock").read_bytes() == b"", "the lock's release")
    run(scenario)


def test_one_isabelle_is_the_major_of_one_conversation_after_another(tmp_path):
    """Each leaves its connection as it found it."""
    async def scenario():
        isabelle = stand_ins.Recorder()
        for name in ("one", "two"):
            directory = tmp_path / name
            directory.mkdir()
            with pytest.raises(TAT_Interrupt):
                async with stand_ins.served(directory, isabelle) as (forest, _, server):
                    assert await isabelle_driver.state_exists(forest.conversation, name) is None
                    assert isabelle.calls[-1] == ("TAT.state_exists", name)
                    forest.conversation.ending.end(TAT_Interrupt("SIGTERM"))
                    await server.serve()
        assert cluster_driver._drivers == set()
    run(scenario)


def test_an_isabelle_runs_here_when_its_address_is_this_machines():
    """On a server open on every address, dialled at the addresses of this
    machine; an address of another is not one."""
    found: list[bool] = []

    @isabelle_remote_procedure("TAT_test.runs_here")
    async def procedure(_: None, connection) -> None:
        found.append(runs_here(connection))
        connection.client_addr = ("192.0.2.1", connection.client_addr[1])
        found.append(runs_here(connection))

    async def scenario():
        with Server("0.0.0.0:0", logging.getLogger(stand_ins.LOGGER)) as server:
            await server.start()
            for address in ("127.0.0.1", "127.0.1.1"):
                wire = await Wire.dialled(f"{address}:{server.port}")
                await wire.send(0, ["TAT_test.runs_here", None])
                assert await wire.receive() == [0, None]
                wire.close()
        assert found == [True, False] * 2
    run(scenario)


# -- the start of a worker ---------------------------------------------------------

def test_a_worker_is_started_as_the_configuration_says(tmp_path, monkeypatch):
    """Its options are the ones TAT was started with, then the
    configuration's, one of which drops the first of that name, then its
    cores; its environment goes to the watchdog, which hands it on."""
    monkeypatch.setitem(LAUNCH, "options", ["o=1", "p=1", "threads=3"])
    environments: list[dict[str, str]] = []
    watchdog_launch = Cluster_Driver._watchdog_launch

    def recorded(self, machine):
        launch = watchdog_launch(self, machine)
        environments.append(launch[1])
        return launch
    monkeypatch.setattr(Cluster_Driver, "_watchdog_launch", recorded)

    async def scenario():
        async with case(tmp_path, monkeypatch, options={"p": "", "q": "2"}, major=Major_Settings(cores=5),
                        cores_per_node=7, environment={"A": "1", "RPC_Host": "nowhere"}) as c:
            c.options = ["-o", "o=1", "-o", "threads=3", "-o", "q=2", "-o", "threads=5"]    # Isabelle takes the last
            await c.start()
            await c.watchdog()
            assert environments == [{"A": "1", "RPC_Host": c.server.addr, "TAT_WORKER_PLACE": c.place}]
            assert dict(c.cluster())["worker_starting"]["cores"] == 5
    run(scenario)


# -- the placement -----------------------------------------------------------------

CONSTRUCTION = Load(CPU_Share(45), LONG)


def check(seconds: float = 10) -> Load:
    return Load(Threads(1), seconds)


class Work(jobs.Job):
    """A job that is a load and an urgency."""

    def __init__(self, load: Load, urgency: int = jobs.URGENCY):
        super().__init__(cast(Any, SimpleNamespace(current_id=lambda: "a node")))
        self.urgency = urgency
        self._load = load

    @classmethod
    def title(cls, plural=False):
        return "works" if plural else "work"

    def load(self):
        return self._load


class Placing(Local_Driver):
    """A driver whose workers are made by hand, all connected, and cost what
    the case says to replay for."""

    def __init__(self, *cores: int, costs: Sequence[float] = (0, 0, 0), **settings: Any):
        super().__init__(stand_ins.conversation(None), Cluster_Settings(**settings), stand_ins.Recording_Launcher(),
                         Server("127.0.0.1:0", logging.getLogger(stand_ins.LOGGER)), None, None)
        cluster_driver._drivers.discard(self)
        self.costs = costs
        for n in cores:
            Worker(Machine(self, "m", "m"), n).state = Worker_State.CONNECTED

    def _replay_cost(self, job, worker):
        return self.costs[worker.id]

    def put(self, worker: int, *loads: Load, ran: float | None = None, urgency: int = jobs.URGENCY) -> None:
        """Works on a worker: running for `ran` seconds, else waiting in its
        Isabelle's queue."""
        for load in loads:
            work = Work(load, urgency)
            work._sending = cast(Any, SimpleNamespace(
                worker=self.workers[worker], priority=urgency - jobs.URGENCY,
                started_at=None if ran is None else time.monotonic() - ran))
            self.workers[worker]._jobs[work] = None

    def chosen(self, load: Load) -> int | None:
        """The id of the worker a job of this load goes to now."""
        worker = self.fit(Work(load))
        return None if worker is None else worker.id


def test_a_worker_takes_a_job_it_has_room_for():
    driver = Placing(8)
    assert driver.chosen(CONSTRUCTION) == 0
    driver.put(0, CONSTRUCTION, ran=0)
    assert driver.chosen(CONSTRUCTION) == 0
    driver.put(0, CONSTRUCTION, ran=0)                      # 90 % of its cores
    assert driver.chosen(CONSTRUCTION) is None
    assert Placing(8, overload=0.35).chosen(Load(CPU_Share(135), LONG)) == 0      # to the last core, rounded
    driver = Placing(8, overload=0.35)
    driver.put(0, CONSTRUCTION, CONSTRUCTION, ran=0)
    assert driver.chosen(CONSTRUCTION) == 0
    driver.put(0, CONSTRUCTION, ran=0)
    assert driver.chosen(CONSTRUCTION) is None


def test_checks_fill_a_worker_twice_and_do_not_count_for_a_construction():
    driver = Placing(4)
    driver.put(0, *[check()] * 7, ran=0)
    assert driver.chosen(check()) == 0
    driver.put(0, check(), ran=0)
    assert driver.chosen(check()) is None and driver.chosen(CONSTRUCTION) == 0


def test_constructions_count_for_a_check_with_their_share():
    """The more of them run, the fewer checks are placed beside them."""
    for overload, constructions, checks in ((0, 2, 8), (0.35, 3, 5), (0.8, 4, 1), (1.25, 5, 0)):
        driver = Placing(8, overload=overload)
        for load in (CONSTRUCTION, check()):
            while driver.chosen(load) == 0:
                driver.put(0, load, ran=0)
        longs = [job.load().long for job in driver.major.jobs]
        assert (longs.count(True), longs.count(False)) == (constructions, checks)


def test_a_check_goes_to_the_major_and_a_construction_to_a_servant_while_either_has_room():
    driver = Placing(4, 4, 8)
    assert (driver.chosen(check()), driver.chosen(CONSTRUCTION)) == (0, 2)
    driver.put(1, CONSTRUCTION, CONSTRUCTION, ran=0)
    driver.put(2, CONSTRUCTION, CONSTRUCTION, ran=0)
    assert driver.chosen(CONSTRUCTION) == 0
    for jobs_, of_check, of_construction in (("short_only", 0, None), ("none", None, None)):
        driver = Placing(4, major=Major_Settings(jobs=jobs_))
        assert (driver.chosen(check()), driver.chosen(CONSTRUCTION)) == (of_check, of_construction)


@pytest.mark.parametrize("prefer, chosen", [("idlest", 2), ("tightest", 1), ("nearest", 3)])
def test_prefer_picks_among_the_workers_with_room(prefer, chosen):
    driver = Placing(4, 4, 8, 8, costs=(0, 30, 20, 10), prefer=prefer)
    driver.put(3, CONSTRUCTION, ran=0)
    assert driver.chosen(CONSTRUCTION) == chosen
    assert Placing(4, 8, 8, costs=(0, 20, 10), prefer="idlest").chosen(CONSTRUCTION) == 2      # then the lower cost


def test_a_check_goes_to_the_full_major_when_that_starts_it_sooner_than_a_replay():
    for left, chosen in ((3, 0), (8, 1)):
        driver = Placing(1, 4, costs=(0, 5))
        driver.put(0, check(10), ran=10 - left)
        assert driver.chosen(check()) == chosen, left
    driver = Placing(1, 4, costs=(0, 5), short_overload=0)       # no room there within the overload either
    driver.put(0, check(10), ran=7)
    assert driver.chosen(check()) == 1


def test_a_check_that_finds_every_worker_full_goes_where_it_starts_soonest():
    driver = Placing(1, 1, 1, costs=(0, 2, 6))
    for worker, left in ((0, 9), (1, 4), (2, 1)):
        driver.put(worker, check(10), ran=10 - left)
    assert driver.chosen(check()) == 1                      # after 9 s, 4 s and 6 s, the replay's


def test_when_a_worker_has_room_for_a_job():
    """The jobs that run there give their cores back at their expected end —
    past that at twice the time and 5 s, past that never, and a construction
    never — and the jobs its Isabelle's queue puts before it go first."""
    def wait(driver: Placing, load: Load = check(), urgency: int = jobs.URGENCY) -> Any:
        return pytest.approx(driver._expected_wait(driver.major, Work(load, urgency)), abs=0.5)

    driver = Placing(2)
    assert wait(driver) == 0
    driver.put(0, check(10), ran=4)
    assert wait(driver) == 0 and wait(driver, Load(Threads(2), 1)) == 6
    driver.put(0, check(10), ran=12)                        # late: expected at 25 s
    assert wait(driver) == 6 and wait(driver, Load(Threads(2), 1)) == 13
    driver = Placing(2)
    driver.put(0, check(10), ran=26)
    driver.put(0, Load(Threads(1), LONG), ran=0)
    assert wait(driver) == math.inf

    driver = Placing(1)
    driver.put(0, check(10), ran=4)
    driver.put(0, check(20))                                # waits there, before one that comes now
    driver.put(0, check(0), urgency=jobs.BLOCKING_URGENCY)
    assert wait(driver) == 26 and wait(driver, urgency=jobs.BLOCKING_URGENCY) == 6
    driver.put(0, Load(Threads(1), LONG))
    assert wait(driver) == math.inf

    driver = Placing(20)
    driver.put(0, CONSTRUCTION, CONSTRUCTION, ran=0)        # nine cores each
    assert wait(driver) == 0 and wait(driver, Load(Threads(3), 1)) == math.inf


def test_the_order_of_the_queue():
    """By urgency, then by the time waited for each second expected; a stored
    time of 0 is no division by 0."""
    driver = Placing(1)
    now = time.monotonic()
    waiting = {"construction": (Work(CONSTRUCTION), 1801), "slow": (Work(check(99)), 200), "fast": (Work(check(9)), 30),
               "at once": (Work(check(0)), 2.5), "blocking": (Work(check(99), jobs.BLOCKING_URGENCY), 0)}
    driver.queue.update({work: now - waited for work, waited in waiting.values()})
    order = sorted(waiting, key=lambda name: driver.priority_of(waiting[name][0]), reverse=True)
    assert order == ["blocking", "fast", "at once", "slow", "construction"]


def test_the_queue_is_worked_as_jobs_leave(monkeypatch):
    """Two constructions run on the major alone and a third waits; the check
    that a blocking walk waits for goes before it; what leaves makes room in
    a task of the driver's, and nothing is placed ahead of the waiting ones
    before that."""
    calls = stand_ins.callbacks(monkeypatch, {"Case.work": lambda args: None, "TAT.job_cancel": lambda ids: None})

    async def scenario():
        driver = Placing(4, short_overload=0)
        conversation = driver.conversation
        conversation.driver = driver
        driver.major._connection = cast(Any, object())

        def begun(work: Work, name: str) -> asyncio.Task[Any]:
            work._conversation = conversation
            return asyncio.create_task(work._send("Case.work", name))
        first, second, third = Work(CONSTRUCTION), Work(CONSTRUCTION), Work(CONSTRUCTION)
        tasks = [begun(first, "first"), begun(second, "second"), begun(third, "third")]
        await asyncio.sleep(0.01)
        assert [args for _, (args, _) in calls] == ["first", "second"] and list(driver.queue) == [third]
        urgent = Work(Load(Threads(2), 1), jobs.BLOCKING_URGENCY)       # beside one construction only
        tasks.append(begun(urgent, "urgent"))
        await asyncio.sleep(0.01)
        assert list(driver.queue) == [third, urgent] and driver.major.jobs == (first, second)
        tasks[0].cancel()                                   # given up, and cancelled there
        await asyncio.sleep(0.01)
        assert driver.major.jobs == (second, urgent, third) and driver.queue == {}
        assert calls[2:] == [("TAT.job_cancel", [calls[0][1][1][0]]),
                             ("Case.work", ("urgent", (urgent._sending.id, 10))),
                             ("Case.work", ("third", (third._sending.id, 0)))]
        await jobs.job_finished((second._sending.id, ["ok"]), cast(Any, None))
        assert driver.major.jobs == (urgent, third)
        fourth = Work(CONSTRUCTION)
        assert driver.schedule(fourth) is None              # the queue is about to be worked: behind it
        driver.on_job_withdrawn(fourth)
        assert await tasks[1] == ([], None)

        with pytest.raises(TAT_ClusterError) as raised:
            driver.schedule(Work(Load(Threads(5), 1)))
        assert str(raised.value) == ("No servant is left to run the evaluation jobs, and none can be started "
                                     "(0 failed starts in the last hour); TAT stops.")
        for work in (urgent, third):
            work._withdraw(work._sending)
        await asyncio.wait(tasks)
    run(scenario)


def test_a_job_that_comes_after_the_major_was_lost_is_kept_for_the_ending():
    """While the driver explains the loss: the conversation ends by that
    loss, not by the job that no worker can run."""
    async def scenario():
        explained = asyncio.Event()

        class Explaining(Placing):
            async def explain_loss(self, worker):
                await explained.wait()
                return "why"
        driver = Explaining(4)
        driver._lost(driver.major)
        assert driver.schedule(Work(check())) is None
        explained.set()
        ending = driver.conversation.ending
        await ending.wait()
        assert isinstance(ending.ended_by, TAT_MajorError) and str(ending.ended_by) == "why"
    run(scenario)


def test_an_exception_of_the_users_placement_ends_the_conversation():
    class Broken(Placing):
        def priority_of(self, job):
            raise RuntimeError("placement-bug")

    async def scenario():
        driver = Broken(4)
        driver.queue[Work(check())] = 0
        driver.on_job_left_worker(Work(check()), driver.major)
        await driver.conversation.ending.wait()
        assert str(driver.conversation.ending.ended_by) == "placement-bug"
    run(scenario)


# -- the small things --------------------------------------------------------------

@pytest.mark.parametrize("listens, dialled", [
    ("127.0.0.1", "127.0.0.1"), ("0.0.0.0", "127.0.0.1"), ("10.1.2.3", "10.1.2.3")])
def test_a_process_of_this_machine_dials_the_listener(listens, dialled):
    driver = Local_Driver(stand_ins.conversation(None), Cluster_Settings(), stand_ins.Recording_Launcher(),
                          Server(f"{listens}:4711", logging.getLogger(stand_ins.LOGGER)), None, None)
    cluster_driver._drivers.discard(driver)
    assert driver._address() == f"{dialled}:4711"


def test_the_words_of_a_loss():
    assert did_not_connect(300) == "did not connect within 300 seconds"
    assert did_not_connect(1) == "did not connect within 1 second"
    # as Isabelle's `Process_Result.RC` prints a return code
    assert terminated(2) == "Isabelle process terminated: return code 2 (FAILURE)"
    assert terminated(-9) == terminated(137) == "Isabelle process terminated: return code 137 (KILL SIGNAL)"
    assert terminated(3) == "Isabelle process terminated: return code 3"
