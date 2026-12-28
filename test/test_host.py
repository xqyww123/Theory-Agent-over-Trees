"""The RPC host first (MODULE_STRUCTURE §4.7): `python -m
isabelle_theory_agent.host` as a process of its own, the case its launcher at
the other end of the channel, TAT's watchdog, and a stand-in for the major's
Isabelle (stand_in_isabelle.py).  The start as far as serving, and the end
from every door and at every wait of the start: the launcher told, nothing
left running, the lock free.
Run: python -m pytest test/test_host.py
"""

import asyncio
import json
import os
import signal
import socket
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

import stand_in_isabelle
import stand_ins
from harness import client, running, text_of, until
from isabelle_theory_agent import toplevel
from isabelle_theory_agent.mcp_server import HOST, STOPPED_BY_USER, stopped_for

ROOT = Path(__file__).resolve().parent.parent
MACHINE = socket.gethostname()

# A plugin whose tools ask the major, and a procedure that leaves a child running; importing it
# prints, which the channel must not carry
PLUGIN = """
import asyncio, json, os
from Isabelle_RPC_Host import isabelle_remote_procedure
from isabelle_theory_agent import isabelle_driver, plugin

print("a line of the plugin's own")

def ask(name):
    @plugin.TAT_tool(name=name, description="Ask.", schema={
        "type": "object", "properties": {"what": {"type": "string"}}, "required": ["what"],
        "additionalProperties": False})
    async def run(call):
        return await isabelle_driver.call(call.conversation, f"Stand_In.{name}", call.arguments["what"])

ask("answers")
ask("hangs")

def record(event, pid):
    with open(os.environ["STAND_IN_RECORDS"], "a") as file:
        file.write(json.dumps({"event": event, "pid": pid}) + "\\n")

@isabelle_remote_procedure("another_request")
async def another_request(arg, connection):
    child = await asyncio.create_subprocess_exec("sleep", "3600")
    record("another request", child.pid)
    try:
        await asyncio.Event().wait()
    finally:
        await asyncio.sleep(0.1)
        record("cleaned up", child.pid)
"""
# One whose import never ends, and which says that it began
BLOCKING = """
import os, time
open(os.environ["STAND_IN_IMPORTING"], "w").close()
time.sleep(3600)
"""


NO_CLUSTER = "No cluster configured"


def run(scenario):
    asyncio.run(asyncio.wait_for(scenario(), 30))


class Host:
    """An RPC host and the launcher's two ends of its channel."""

    def __init__(self, process: asyncio.subprocess.Process, directory: Path, log: Path):
        self.process = process
        self.directory = directory              # the conversation's working directory
        self.log = log                          # the host's own
        self.records_path = directory.parent / "records"
        assert process.stdin is not None and process.stdout is not None
        self.stdin, self._stdout = process.stdin, process.stdout

    async def told(self) -> dict[str, Any] | None:
        """The next message of the channel; None at its end."""
        line = await self._stdout.readline()
        return json.loads(line) if line else None

    async def log_directory(self, line: str = NO_CLUSTER) -> Path:
        """The first two messages, the second of which names it; `line` is
        the first."""
        assert await self.told() == {"line": line}
        message = await self.told()
        assert message is not None and list(message) == ["log_directory"], message
        return Path(message["log_directory"])

    async def base_heap(self, builds: bool = True, line: str = NO_CLUSTER) -> Path:
        """The first three messages, answered as a launcher does whose build
        succeeds; the log directory."""
        log_directory = await self.log_directory(line)
        assert await self.told() == {"build_base_heap": True}
        if builds:
            self.stdin.write(b"\n")
        return log_directory

    async def serving(self) -> dict[str, Any]:
        await self.base_heap()
        message = await self.told()
        assert message is not None and list(message) == ["serving"], message
        return message["serving"]

    def records(self) -> list[dict[str, Any]]:
        """What the stand-ins recorded."""
        if not self.records_path.exists():
            return []
        return [json.loads(line) for line in self.records_path.read_text().split("\n")[:-1]]

    def events(self) -> list[str]:
        return [record["event"] for record in self.records()]

    async def recorded(self, event: str, **data: Any) -> dict[str, Any]:
        """The stand-ins' first record of `event` with `data`, waited for."""
        def found() -> list[dict[str, Any]]:
            return [r for r in self.records() if r["event"] == event and data.items() <= r.items()]
        await until(lambda: bool(found()), f"the stand-ins' {event}")
        return found()[0]

    async def ended(self, *messages: str) -> None:
        """The end: the launcher told so by `ending` and nothing more, and
        the host's exit."""
        assert await self.told() == {"ending": {"code": 2, "messages": list(messages)}}
        assert await self.told() is None
        await self.exited()

    async def exited(self) -> None:
        """Its exit with 0, and what must hold after every end."""
        assert await self.process.wait() == 0, self.log.read_text()
        assert "Traceback" not in self.log.read_text()
        await self.left_nothing()

    async def left_nothing(self) -> None:
        """No process of the stand-ins runs, and the lock is free."""
        await until(lambda: not any(running(record["pid"]) for record in self.records()), "the stand-ins' end")
        with toplevel._held(self.directory):
            pass


@asynccontextmanager
async def host(tmp_path: Path, fault: str | None = None, packages: list[str] | None = None, port: int = 0,
               code: str | None = None, **environment: str) -> AsyncGenerator[Host]:
    """The host started for the block; `code` runs in its place to alter it
    and is to call `host.main()`.  Whatever the block leaves is killed."""
    directory = tmp_path / "work"
    directory.mkdir(exist_ok=True)
    plugins = tmp_path / "plugins"
    plugins.mkdir(exist_ok=True)
    (plugins / "asking_pkg.py").write_text(PLUGIN)
    (plugins / "blocking_pkg.py").write_text(BLOCKING)
    launch = {"working_directory": str(directory), "port": port, "client": "claude-code", "cores": 6, "logic": "HOL",
              "directories": ["/a dir"], "options": ["quick_and_dirty=true", "browser_info"],
              "plugins": ["My_Nodes.Locale_Node"]}
    inherited = {name: value for name, value in os.environ.items() if not name.startswith("TAT_")}
    python_path = os.pathsep.join([str(ROOT), str(plugins), *filter(None, [os.environ.get("PYTHONPATH")])])
    log = tmp_path / "home" / "log" / f"TAT_host_{os.getpid()}_2026-12-24T00-00-00.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "ab") as stderr:
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-u", *(["-m", "isabelle_theory_agent.host"] if code is None else ["-c", code]), str(log),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=stderr,
            env={**inherited, "PYTHONPATH": python_path, "ISABELLE_TOOL": str(stand_in_isabelle.isabelle(tmp_path)),
                 "ISABELLE_HOME_USER": str(tmp_path / "home"), "TAT_LAUNCH": json.dumps(launch),
                 "STAND_IN_RECORDS": str(tmp_path / "records"), "STAND_IN_PACKAGES": json.dumps(packages or []),
                 "STAND_IN_IMPORTING": str(tmp_path / "importing"),
                 **({"STAND_IN_FAULT": fault} if fault else {}), **environment})
    launched = Host(process, directory, log)
    try:
        yield launched
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
        for record in launched.records():
            if running(record["pid"]):
                os.kill(record["pid"], signal.SIGKILL)


# What ends a conversation from outside: how the user, or whoever stops the user's programs, does it
def end_of_file(host: Host) -> None:
    host.stdin.close()


def terminated(host: Host) -> None:
    host.process.send_signal(signal.SIGTERM)


def hung_up(host: Host) -> None:
    host.process.send_signal(signal.SIGHUP)


def lost(reason: str) -> str:
    return f"TAT's major Isabelle process on machine {MACHINE} {reason}; TAT stops"


@pytest.mark.parametrize("end", [end_of_file, terminated, hung_up])
def test_the_whole_start_a_call_served_and_the_users_end(tmp_path, end):
    """Every step to serving, then the end by the user while a call of the
    major's is in flight."""
    async def scenario():
        async with host(tmp_path, packages=["asking_pkg"]) as h:
            log_directory = await h.base_heap(builds=False)
            assert h.events() == []                 # nothing is started before the heap is built
            h.stdin.write(b"\n")
            message = await h.told()
            assert message is not None
            serving = message["serving"]
            agents = (h.directory / "TAT.agents").resolve()
            assert serving == {"url": serving["url"], "agent_directory": str(agents),
                               "launch_arguments": ["--strict-mcp-config", f"--mcp-config={agents / '.mcp.json'}"]}
            port = int(serving["url"].removeprefix(f"http://{HOST}:").removesuffix("/mcp"))
            assert (h.directory / "tat.lock").read_text() == f"{h.process.pid}\n{port}\n"
            assert os.getsid(h.process.pid) == h.process.pid

            # the watchdog and the major: their places, what they dial, the options as the user gave them
            [watchdog, worker, *callbacks] = h.records()
            assert (watchdog["event"], worker["event"]) == ("watchdog", "worker")
            address, place = watchdog["RPC_Host"], watchdog["place"]
            assert address.startswith("127.0.0.1:")
            assert (worker["RPC_Host"], worker["place"], worker["argv"]) == (address, f"{place}/1", [
                "-n", "-l", "HOL", "-d", "/a dir", "-o", "quick_and_dirty=true", "-o", "browser_info",
                "-o", "threads=6", "-P", "My_Nodes.Locale_Node"])
            assert os.getsid(watchdog["pid"]) == watchdog["pid"]        # out of reach of a signal to the host's group
            # the major is told the log directory before anything else
            assert [(c["name"], c["argument"]) for c in callbacks[:1]] == [("TAT.log_directory", str(log_directory))]

            # the log: `start` before the major is there
            events = [r["event"] for r in stand_ins.records("conversation", log_directory)]
            assert events == ["start", "store_opened", "plugins_loaded", "configured", "serving"]
            assert [(r["event"], r["data"]) for r in stand_ins.records("cluster", log_directory)][1:] == [
                ("worker_starting", {"id": 0, "place": f"{place}/1", "machine": MACHINE, "cores": 6}),
                ("worker_connected", {"id": 0, "cores": 4})]
            assert "a line of the plugin's own\n" in h.log.read_text()

            async with client(serving["url"], "2026-07-28") as session:
                assert text_of(await session.call_tool("answers", {"what": "this"})) == "answered this"
                call = asyncio.create_task(session.call_tool("hangs", {"what": "that"}))
                await h.recorded("callback", name="Stand_In.hangs")
                end(h)
                result = await call
                assert result.is_error and text_of(result) == STOPPED_BY_USER
            await h.ended("Interrupt")
            assert h.events()[-1] == "dismissed"
            assert [(r["event"], r["data"]) for r in stand_ins.records("cluster", log_directory)][3:] == [
                ("worker_released", {"id": 0}), ("worker_ended", {"id": 0, "return_code": 0, "failed": []})]
            [ending, ended] = stand_ins.records("conversation", log_directory)[-2:]
            assert (ending["data"]["class"], ended["event"]) == ("TAT_Interrupt", "ended")
    run(scenario)


def test_the_majors_other_requests_clean_up_before_the_host_exits(tmp_path):
    """AoA's among them; and a child that one left running is ended."""
    async def scenario():
        async with host(tmp_path, packages=["asking_pkg"]) as h:
            await h.serving()
            major = await h.recorded("worker")
            wire = await stand_in_isabelle.Wire.dialled(major["RPC_Host"])
            await wire.send(0, ["another_request", None])
            child = await h.recorded("another request")
            h.stdin.close()
            await h.recorded("dismissed")
            wire.close()                            # as the major's process does by its end
            await h.ended("Interrupt")
            assert h.records()[-1] == {"event": "cleaned up", "pid": child["pid"]}
    run(scenario)


async def the_heap(h: Host) -> None:
    await h.base_heap(builds=False)


async def the_watchdog(h: Host) -> None:
    await h.base_heap()
    await h.recorded("watchdog")


async def the_major(h: Host) -> None:
    await h.base_heap()
    await h.recorded("worker")


async def the_import(h: Host) -> None:
    await h.base_heap()
    await until((h.directory.parent / "importing").exists, "the plugin's import")


@pytest.mark.parametrize("waits_for, fault, packages, end", [
    (the_heap, None, [], end_of_file), (the_watchdog, "watchdog never dials", [], terminated),
    (the_major, "worker never dials", [], hung_up), (the_import, None, ["blocking_pkg"], end_of_file)])
def test_the_users_end_at_every_wait_of_the_start(tmp_path, waits_for, fault, packages, end):
    """The wait is given up at once, a plugin's import that goes on in its
    thread included, and what was started is ended."""
    async def scenario():
        async with host(tmp_path, fault, packages) as h:
            await waits_for(h)
            end(h)
            await h.ended("Interrupt")
            assert ("dismissed" in h.events()) == (waits_for is the_import)
    run(scenario)


def test_an_end_before_the_start_waits_for_anything(tmp_path):
    """The end of file is there before the host reads its first byte."""
    async def scenario():
        async with host(tmp_path) as h:
            h.stdin.close()
            await h.log_directory()
            await h.ended("Interrupt")
            assert h.events() == []
    run(scenario)


def test_a_launcher_that_is_gone_stops_nothing_of_the_ending(tmp_path):
    """No message of the ending can be written any more."""
    async def scenario():
        async with host(tmp_path) as h:
            await h.serving()
            h._stdout._transport.close()            # type: ignore[attr-defined]
            h.stdin.close()
            await h.exited()
            assert h.events()[-1] == "dismissed"
    run(scenario)


def test_a_killed_hosts_connections_close(tmp_path):
    """The watchdog and the major learn of it, each by its connection."""
    async def scenario():
        async with host(tmp_path) as h:
            await h.serving()
            h.process.kill()
            assert await h.told() is None
            await h.recorded("gone")
            await h.left_nothing()
    run(scenario)


STARTS_THAT_FAIL = {
    "watchdog ends": "cannot be started: " + "\n".join(stand_in_isabelle.STDERR[-20:]),
    "worker fails": "cannot be started: " + "\n".join(stand_in_isabelle.FAILED),
    "worker dies": "cannot be started: Isabelle process terminated: return code 137 (KILL SIGNAL)"}


@pytest.mark.parametrize("fault", STARTS_THAT_FAIL)
def test_a_major_that_cannot_be_started(tmp_path, fault):
    async def scenario():
        async with host(tmp_path, fault) as h:
            await h.base_heap()
            await h.ended(lost(STARTS_THAT_FAIL[fault]))
    run(scenario)


def test_a_watchdog_that_does_not_come(tmp_path):
    async def scenario():
        file = tmp_path / "home" / "etc" / "TAT_cluster.yaml"       # the file read when none is named
        file.parent.mkdir(parents=True)
        file.write_text("cluster: local\nstart_timeout: 0.5")
        async with host(tmp_path, "watchdog never dials") as h:
            await h.base_heap(line=f"Cluster: local, no local servants ({file})")
            await h.ended(lost("did not connect within 0.5 seconds"))
    run(scenario)


@pytest.mark.parametrize("called", [True, False])
def test_a_major_lost_while_tat_serves(tmp_path, called):
    """The user is told why, by the line alone; the agent of a call on the
    major is told that Isabelle is gone."""
    async def scenario():
        async with host(tmp_path, packages=["asking_pkg"]) as h:
            serving = await h.serving()
            major = await h.recorded("worker")
            if called:
                async with client(serving["url"], "2026-07-28") as session:
                    call = asyncio.create_task(session.call_tool("hangs", {"what": "that"}))
                    await h.recorded("callback", name="Stand_In.hangs")
                    os.kill(major["pid"], signal.SIGKILL)
                    assert text_of(await call) == stopped_for("Isabelle is gone")
            else:
                os.kill(major["pid"], signal.SIGKILL)
            await h.ended(lost("was lost: connection closed"))
    run(scenario)


def test_how_a_lost_major_ended_is_in_the_log(tmp_path):
    """The connection is Poly/ML's, a child of the major's Isabelle: it
    closes before the Isabelle ends, which says why."""
    async def scenario():
        async with host(tmp_path, "worker outlives its Poly/ML") as h:
            log_directory = await h.base_heap()
            assert "serving" in (await h.told() or {})
            os.kill((await h.recorded("callback"))["pid"], signal.SIGKILL)
            await h.ended(lost("was lost: connection closed"))
            [*_, lost_record, ended_record] = stand_ins.records("cluster", log_directory)
            assert (lost_record["event"], ended_record["event"], ended_record["data"]) == (
                "worker_lost", "worker_ended", {"id": 0, "return_code": 2, "failed": stand_in_isabelle.KILLED})
    run(scenario)


def test_a_plugin_that_does_not_load(tmp_path):
    async def scenario():
        async with host(tmp_path, packages=["no_such_pkg"]) as h:
            await h.base_heap()
            await h.ended("cannot load no_such_pkg: ModuleNotFoundError: No module named 'no_such_pkg'")
    run(scenario)


def test_a_bug_is_told_by_its_traceback(tmp_path):
    async def scenario():
        async with host(tmp_path, code="""
from isabelle_theory_agent import host
from isabelle_theory_agent.cluster.local import Local_Driver
async def provision(self):
    raise RuntimeError("provision-bug")
Local_Driver.provision = provision
host.main()
""") as h:
            await h.log_directory()
            message = await h.told()
            assert message is not None
            [text] = message["ending"]["messages"]
            assert text.startswith("Traceback (most recent call last):\n")
            assert text.splitlines()[-1] == "RuntimeError: provision-bug"
            assert await h.told() is None
            await h.exited()
    run(scenario)


async def refused(h: Host, refusal: str) -> None:
    """The end by `refusal`, and nothing started."""
    assert await h.told() == {"ending": {"code": 2, "messages": [refusal]}}
    assert await h.told() is None and await h.process.wait() == 0
    assert h.events() == []


def test_a_port_in_use_is_refused_before_anything_is_started(tmp_path):
    async def scenario():
        with socket.socket() as taken:
            taken.bind((HOST, 0))
            taken.listen()
            port = taken.getsockname()[1]
            async with host(tmp_path, port=port) as h:
                await h.log_directory()
                await refused(h, f"TAT cannot serve on {HOST}:{port}: Address already in use")
                await h.left_nothing()
    run(scenario)


def test_a_held_directory_is_refused_before_anything_is_started(tmp_path):
    async def scenario():
        directory = tmp_path / "work"
        directory.mkdir()
        with toplevel._held(directory):
            async with host(tmp_path) as h:
                assert await h.told() == {"line": NO_CLUSTER}
                await refused(h, f"{directory} is held by another TAT conversation or compile"
                                 f" (its Python process is pid {os.getpid()})")
        assert not (directory / ".tat").exists()
    run(scenario)


def test_a_bad_variable_is_refused_before_anything_is_touched(tmp_path):
    async def scenario():
        async with host(tmp_path, TAT_NO_SUCH="1") as h:
            await refused(h, "TAT does not know the environment variable TAT_NO_SUCH.")
            assert list(h.directory.iterdir()) == []
    run(scenario)


def test_a_bad_cluster_file_is_refused_before_anything_is_touched(tmp_path):
    file = tmp_path / "cluster.yaml"
    file.write_text("cluster: local\nmajor: {cores: 0}\n")

    async def scenario():
        async with host(tmp_path, TAT_CLUSTER=str(file)) as h:
            await refused(h, f"TAT cannot read the cluster configuration {file}: "
                             "major.cores: Input should be greater than or equal to 1")
            assert list(h.directory.iterdir()) == []
    run(scenario)


def test_an_ending_that_fails_exits_1_and_says_why(tmp_path):
    async def scenario():
        async with host(tmp_path, code="""
from isabelle_theory_agent import host
from isabelle_theory_agent.cluster.local import Local_Driver
async def close(self):
    raise RuntimeError("close-bug")
Local_Driver.close = close
host.main()
""") as h:
            await h.serving()
            h.stdin.close()
            assert await h.told() == {"ending": {"code": 2, "messages": ["Interrupt"]}}
            assert await h.told() is None
            assert await h.process.wait() == 1
            assert h.log.read_text().endswith("RuntimeError: close-bug\n")
            await h.left_nothing()
    run(scenario)
