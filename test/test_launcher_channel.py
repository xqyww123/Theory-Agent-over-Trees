"""The launcher against a stand-in RPC host (MODULE_STRUCTURE §4.7, §5): what
`isabelle TAT` and `isabelle TAT_mcp` give the host they start, what they do
at each message of its channel, and every end — the conversation's, the
client's, an interrupt, a signal, the host's own.  `ISABELLE_RPC_PYTHON` names
a script that speaks the channel, so no Isabelle process is started; and what
`isabelle TAT_worker` refuses before it starts one.  Needs `isabelle` on the
path, the component registered and the heap of `Pure`.

A case is an `async def` under `@case`.  The cases run side by side, in one
fixture; each is a test of its own.
Run: python -m pytest test/test_launcher_channel.py
"""

import asyncio
import json
import os
import pty
import re
import shutil
import signal
import threading
from collections.abc import Awaitable, Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

import fake_agent_client as fake
from harness import deadline, running, until
from test_launcher import WAITING_LINE, Fake_Clients, executable, report_of, tool

pytestmark = pytest.mark.skipif(
    shutil.which("isabelle") is None, reason="isabelle must be on the path")

SIDE_BY_SIDE = 6                # the cases running at once: each runs a JVM or two
CASE_DEADLINE = 90.0            # one case's, on a machine that is busy

CLEANING_UP = ("Cleaning up the cluster (stopping its servants, releasing its machines)."
               " Press Ctrl-C to exit now")
CLEANED_UP = "The cluster is cleaned up."
LEFT_RUNNING = "Exiting without cleaning up; these machines may be left running: "
TERMINATED = "*** TAT's RPC host terminated: return code "
UNDECODED = "*** A message of TAT's RPC host could not be decoded: "

# The stand-in host.  It leaves the terminal's process group, as the host
# does, and then takes the steps of STAND_IN_STEPS in turn; its report says
# what it was given, how many steps it has taken and what it read.
HOST = r'''
import json, os, signal, subprocess, sys, time

report = {"pid": os.getpid(), "argv": sys.argv[1:], "launch": json.loads(os.environ["TAT_LAUNCH"]),
          "logs": os.path.join(os.environ["ISABELLE_HOME_USER"], "log"),
          "steps": 0, "answers": [], "end_of_file": False, "children": []}

def write_report():
    path = os.environ["STAND_IN_REPORT"]
    with open(path + ".tmp", "w") as file:
        json.dump(report, file)
    os.replace(path + ".tmp", path)

def say(message):
    print(message if isinstance(message, str) else json.dumps(message, ensure_ascii=False), flush=True)

def answer():
    report["answers"].append(sys.stdin.readline())

def end_of_file():
    report["end_of_file"] = sys.stdin.read() == ""

def wait_for(path):
    while not os.path.exists(path):
        time.sleep(0.02)

def complain(text):
    print(text, file=sys.stderr, flush=True)

def lose_the_log():
    os.unlink(sys.argv[-1])

def start_a_child():
    child = subprocess.Popen(["sleep", "600"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    report["children"].append(child.pid)

steps = {"say": say, "answer": answer, "end_of_file": end_of_file, "wait_for": wait_for,
         "complain": complain, "lose_the_log": lose_the_log, "start_a_child": start_a_child,
         "leave_group": os.setsid, "pause": signal.pause, "exit": sys.exit}
sys.stdout.reconfigure(encoding="utf-8")
write_report()
for name, *arguments in json.loads(os.environ["STAND_IN_STEPS"]):
    steps[name](*arguments)
    report["steps"] += 1
    write_report()
'''

Step = tuple[Any, ...]
LEAVE_GROUP: Step = ("leave_group",)
END_OF_FILE: Step = ("end_of_file",)


def say(**message: Any) -> Step:
    return ("say", message)


def ending(*messages: str) -> Step:
    return say(ending={"code": 2, "messages": messages})


class Case:
    """What a case gets: `directory`, its own; `working_directory`, one that
    `TAT_new` could have made; the stand-in host's report; `url`, which
    answers an HTTP request."""

    def __init__(self, directory: Path, fakes: Fake_Clients, host: Path, url: str):
        self.directory = directory
        self.working_directory = directory / "wd"
        self.working_directory.mkdir()
        (self.working_directory / "TAT.sqlite").touch()
        self.fakes = fakes
        self.url = url
        self.report_path = directory / "host.json"
        self.client_report_path = directory / "client.json"
        self.variables = {"ISABELLE_RPC_PYTHON": str(host), "STAND_IN_REPORT": str(self.report_path)}

    @property
    def host(self) -> dict[str, Any]:
        """The stand-in's report."""
        return report_of(self.report_path)

    def serving(self, *launch_arguments: str) -> Step:
        """The message a serving host sends, and the file the fake Claude
        Code reads TAT's URL from."""
        config = self.directory / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {"tat": {"url": self.url}}}))
        return say(serving={"url": self.url, "agent_directory": str(self.directory),
                            "launch_arguments": [f"--mcp-config={config}", *launch_arguments]})

    def start(self, argv: list[str], steps: list[Step], variables: dict[str, str] | None = None,
              **kwargs: Any):
        """The tool started, its host to take `steps` after leaving the
        group; `argv` without `isabelle`."""
        return tool(["isabelle", *argv],
                    {**self.fakes.env, **self.variables, "STAND_IN_STEPS": json.dumps(steps), **(variables or {})},
                    **kwargs)

    def tat_mcp(self, *steps: Step, **variables: str):
        return self.start(["TAT_mcp", "-l", "Pure", str(self.working_directory)], [LEAVE_GROUP, *steps], variables)

    async def host_exits(self) -> None:
        await until(lambda: not running(self.host["pid"]), "the stand-in host's exit")


CASES: list[Callable[[Case], Awaitable[None]]] = []


def case(function: Callable[[Case], Awaitable[None]]) -> Callable[[Case], Awaitable[None]]:
    CASES.append(function)
    return function


@case
async def the_command_line_and_the_client(c: Case):
    """`TAT_LAUNCH` from a full command line; the host's command; the log
    directory, a line and the URL printed in the channel's order, on the
    stderr; the client started in the agent directory the message names, with
    TAT's launch arguments and then the user's; its exit, first, the tool's
    code, the host's input closed and its own ending told no more."""
    wd = c.directory / "new"
    sessions = c.directory / "sessions"
    sessions.mkdir()
    (sessions / "ROOT").touch()
    master, slave = pty.openpty()
    try:
        async with c.start(
                ["TAT", "-P", "My_Nodes.Locale_Node", "-l", "Pure", "-p", "8191", "-d", os.path.relpath(sessions),
                 "-o", "timeout_scale=2", "-P", "My_Nodes.Other", "-o", "document", "-c", "claude-code",
                 str(wd), "--resume", "-p"],
                [LEAVE_GROUP, say(log_directory=str(c.directory / "log")), say(line="a line: ⟹ é"),
                 c.serving("--one"), END_OF_FILE, ending("Interrupt")],
                fake.variables("raw", c.client_report_path), stdin=slave, terminal=slave) as h:
            assert await h.exited == fake.RAW_EXIT
        assert h.stdout == fake.LINE + "\n"
        assert h.stderr.splitlines() == [WAITING_LINE, f"Log: {c.directory / 'log'}", "a line: ⟹ é",
                                         f"TAT is serving on {c.url}"]
    finally:
        os.close(master)
        os.close(slave)
    *command, log = c.host["argv"]
    assert command == ["-u", "-m", "isabelle_theory_agent.host"]
    assert os.path.dirname(log) == c.host["logs"]
    assert re.fullmatch(r"TAT_host_\d+_\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d\.log", os.path.basename(log)), log
    launch = c.host["launch"]
    assert launch["cores"] >= 1
    assert launch == {
        "working_directory": str(wd), "port": 8191, "client": "claude-code", "cores": launch["cores"], "logic": "Pure",
        "directories": [str(sessions)], "options": ["timeout_scale=2", "document"],
        "plugins": ["My_Nodes.Locale_Node", "My_Nodes.Other"]}
    assert c.host["end_of_file"]
    client = report_of(c.client_report_path)
    assert client["argv"][1:] == [f"--mcp-config={c.directory / 'mcp.json'}", "--one", "--resume", "-p"]
    assert client["cwd"] == str(c.directory)


@case
async def the_conversation_ends_first(c: Case):
    """The client ended, the end's messages printed after that, and only then
    what the host has said meanwhile of its clean-up."""
    served = c.directory / "served"
    async with c.start(["TAT", "-l", "Pure", str(c.working_directory)],
                       [LEAVE_GROUP, c.serving(), ("wait_for", str(served)), ending("one\ntwo", "three"),
                        say(cleaning_up=True), END_OF_FILE],
                       fake.variables("hold_a_child", c.client_report_path)) as h:
        await h.line("stdout", lambda line: line == fake.LINE)
        served.touch()
        assert await h.exited == 2
    assert h.stderr.splitlines() == [WAITING_LINE, f"TAT is serving on {c.url}", "*** one", "*** two", "*** three",
                                     CLEANING_UP + ".", CLEANED_UP]
    client = report_of(c.client_report_path)
    assert client["signals"] == ["SIGTERM"]
    assert not running(client["pid"]) and not any(running(child) for child in client["children"])
    assert c.host["end_of_file"]


@case
async def the_base_heap_that_is_there_is_answered(c: Case):
    """One line answers `build_base_heap`, and nothing is printed for a heap
    that is up to date."""
    async with c.tat_mcp(say(build_base_heap=True), ("answer",), ending("one"), END_OF_FILE) as h:
        assert await h.exited == 2
    assert (h.stdout, h.stderr) == ("*** one\n", "")
    (answer,) = c.host["answers"]
    assert answer.strip() and answer.endswith("\n")


@case
async def the_host_ends_without_ending(c: Case):
    """The host's return code and the last 20 lines of its standard error."""
    lines = [f"line {i}" for i in range(1, 26)]
    async with c.tat_mcp(("complain", "\n".join(lines)), ("exit", 3)) as h:
        assert await h.exited == 2
    assert h.stdout.splitlines() == [TERMINATED + "3", *(f"*** {line}" for line in lines[-20:])]


@case
async def the_hosts_log_is_gone(c: Case):
    """The end is told all the same, with why the log could not be read."""
    async with c.tat_mcp(("lose_the_log",), ("exit", 3)) as h:
        assert await h.exited == 2
    first, second = h.stdout.splitlines()
    assert first == TERMINATED + "3" and second.startswith("*** ") and c.host["argv"][-1] in second, h.stdout


@case
async def the_host_cannot_start(c: Case):
    missing = "/nonexistent/python"
    async with c.tat_mcp(ISABELLE_RPC_PYTHON=missing) as h:
        assert await h.exited == 2
    first, second = h.stderr.splitlines()
    assert h.stdout == "" and first == TERMINATED + "127 (COMMAND NOT FOUND)"
    assert second.startswith("*** ") and missing in second


@case
async def the_host_fails_after_its_ending(c: Case):
    """The recorded end stands, the host's failure told after it."""
    async with c.tat_mcp(ending("one"), END_OF_FILE, ("complain", "a failure"), ("exit", 3)) as h:
        assert await h.exited == 2
    assert h.stdout.splitlines() == ["*** one", TERMINATED + "3", "*** a failure"]


@case
async def a_message_cannot_be_decoded(c: Case):
    """A line that is no JSON is an end; the channel is heard to its end."""
    async with c.tat_mcp(("say", "a stray line"), END_OF_FILE, say(cleaning_up=True)) as h:
        assert await h.exited == 2
    first, *rest = h.stdout.splitlines()
    assert first.startswith(UNDECODED), first
    assert rest == ["*** a stray line", CLEANING_UP + ".", CLEANED_UP]
    assert c.host["end_of_file"]


@case
async def a_message_is_unknown(c: Case):
    async with c.tat_mcp(say(no_such_message=True), END_OF_FILE) as h:
        assert await h.exited == 2
    assert h.stdout.splitlines() == [UNDECODED + "Unknown message", '*** {"no_such_message": true}']


@case
async def an_interrupt_without_a_client(c: Case):
    async with c.tat_mcp(say(line="waiting"), END_OF_FILE, ending("Interrupt")) as h:
        await h.line("stdout", lambda line: line == "waiting")
        h.signal_group(signal.SIGINT)
        assert await h.exited == 2
    assert h.stdout.splitlines() == ["waiting", "*** Interrupt"]
    assert c.host["end_of_file"]


@case
async def an_interrupt_while_the_base_heap_is_checked(c: Case):
    """The end, as at any other time without a client."""
    async with c.tat_mcp(say(build_base_heap=True), say(line="checking"), END_OF_FILE, ending("Interrupt")) as h:
        await h.line("stdout", lambda line: line == "checking")
        h.signal_group(signal.SIGINT)
        assert await h.exited == 2
    assert h.stdout.splitlines() == ["checking", "*** Interrupt"]


@case
async def an_interrupt_that_reaches_the_host_too(c: Case):
    """A host still in the terminal's process group dies of the interrupt,
    of which nothing more is said."""
    async with c.start(["TAT_mcp", "-l", "Pure", str(c.working_directory)],
                       [say(line="waiting"), ("pause",)]) as h:
        await h.line("stdout", lambda line: line == "waiting")
        h.signal_group(signal.SIGINT)
        assert await h.exited == 2
    assert h.stdout.splitlines() == ["waiting", "*** Interrupt"]


@case
async def an_interrupt_during_the_clean_up(c: Case):
    """The host killed, with what it has started, and the machines of its
    last `machines` named."""
    async with c.tat_mcp(("start_a_child",), say(machines=["vm-1"]), ending("one"), END_OF_FILE,
                         say(cleaning_up=True), say(machines=["vm-1", "vm-2"]), ("pause",)) as h:
        await h.line("stdout", lambda line: line.startswith(CLEANING_UP))
        await until(lambda: c.host["steps"] == 7, "the stand-in's last message")
        h.signal_group(signal.SIGINT)
        assert await h.exited == 2
    assert h.stdout.splitlines() == ["*** one", CLEANING_UP + "; machines may then be left running.",
                                     LEFT_RUNNING + "vm-1, vm-2"]
    await c.host_exits()
    (child,) = c.host["children"]
    await until(lambda: not running(child), "the end of the stand-in's child")


@case
async def an_interrupt_during_the_clean_up_after_the_client(c: Case):
    """After the client's exit the terminal is the launcher's again: the
    interrupt kills the host, and the code is 2, not the client's."""
    master, slave = pty.openpty()
    try:
        async with c.start(["TAT", "-l", "Pure", str(c.working_directory)],
                           [LEAVE_GROUP, c.serving(), END_OF_FILE, say(cleaning_up=True), ("pause",)],
                           fake.variables("raw", c.client_report_path), stdin=slave, terminal=slave) as h:
            await h.line("stderr", lambda line: line.startswith(CLEANING_UP))
            h.signal_group(signal.SIGINT)
            assert await h.exited == 2
    finally:
        os.close(master)
        os.close(slave)
    assert h.stderr.splitlines()[-1] == CLEANING_UP + "."
    await c.host_exits()


@case
async def the_machines_released(c: Case):
    """The line's last clause while a machine is there; the cluster cleaned
    up once none is left and the host exits 0."""
    printed = c.directory / "printed"
    async with c.tat_mcp(say(machines=["vm-1"]), ending("one"), END_OF_FILE, say(cleaning_up=True),
                         ("wait_for", str(printed)), say(machines=[])) as h:
        await h.line("stdout", lambda line: line.startswith(CLEANING_UP))
        printed.touch()
        assert await h.exited == 2
    assert h.stdout.splitlines() == ["*** one", CLEANING_UP + "; machines may then be left running.", CLEANED_UP]


@case
async def a_refused_deletion(c: Case):
    """A machine left when the host has done its clean-up and exits 0."""
    async with c.tat_mcp(say(machines=["vm-1", "vm-2"]), ending("one"), END_OF_FILE, say(cleaning_up=True),
                         say(machines=["vm-2"])) as h:
        assert await h.exited == 2
    assert h.stdout.splitlines() == ["*** one", CLEANING_UP + "; machines may then be left running.",
                                     LEFT_RUNNING + "vm-2"]


@case
async def sigterm_to_the_launchers_group(c: Case):
    """The JVM's shutdown hook closes the host's input and waits for its
    clean-up; no message of an end is printed."""
    async with c.tat_mcp(say(line="waiting"), END_OF_FILE, ending("Interrupt"), say(cleaning_up=True)) as h:
        await h.line("stdout", lambda line: line == "waiting")
        h.signal_group(signal.SIGTERM)
        assert await h.exited == -signal.SIGTERM        # the bash between the pid and the JVM (harness.py)
    assert h.stdout.splitlines() == ["waiting", CLEANING_UP + ".", CLEANED_UP]
    assert c.host["end_of_file"] and not running(c.host["pid"])


@case
async def sigkill_of_the_launcher(c: Case):
    """The host's input ends with the launcher that held it."""
    async with c.tat_mcp(say(line="waiting"), END_OF_FILE) as h:
        await h.line("stdout", lambda line: line == "waiting")
        h.signal_group(signal.SIGKILL)
    await c.host_exits()
    assert c.host["end_of_file"]


@case
async def a_worker_without_its_base_heap(c: Case):
    """`TAT_worker` builds nothing: the refusal is all that it says on its
    standard output, for the watchdog, and an error on the standard error."""
    (c.directory / "ROOT").write_text("session TAT_No_Heap = Pure +\n")
    text = ("TAT_worker requires the base heap TAT_No_Heap, built and up to date on this machine;"
            " build it there first")
    async with c.start(["TAT_worker", "-l", "TAT_No_Heap", "-d", str(c.directory)], []) as h:
        assert await h.exited == 2
    assert json.loads(h.stdout) == {"failed": [text]}
    assert h.stderr == f"*** {text}\n"


@case
async def a_worker_told_not_to_check_its_base_heap(c: Case):
    """With `-n` the check of the same heap refuses nothing: what fails is
    the start of the Isabelle process, on a heap that is not there.  The
    watchdog is told the process's `timeout_scale` before that."""
    (c.directory / "ROOT").write_text("session TAT_No_Heap = Pure +\n")
    async with c.start(["TAT_worker", "-n", "-l", "TAT_No_Heap", "-d", str(c.directory),
                        "-o", "timeout_scale=2.5"], []) as h:
        assert await h.exited == 2
    first, second = map(json.loads, h.stdout.splitlines())
    assert first == {"timeout_scale": 2.5}
    (text,) = second["failed"]
    assert "heap" in text and "TAT_worker requires" not in text, text


@case
async def a_worker_of_an_unknown_session(c: Case):
    text = 'Undefined session(s): "TAT_No_Such_Session"'
    async with c.start(["TAT_worker", "-l", "TAT_No_Such_Session"], []) as h:
        assert await h.exited == 2
    assert json.loads(h.stdout) == {"failed": [text]}
    assert h.stderr == f"*** {text}\n"


class Answering(BaseHTTPRequestHandler):
    """Every request answered 404, silently."""

    def do_GET(self) -> None:
        self.send_error(404)

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture(scope="module")
async def outcomes(anyio_backend, request, tmp_path_factory) -> dict[Any, BaseException | None]:
    """The cases this run has collected, run side by side: what each ended
    in, None for one that passed."""
    root = tmp_path_factory.mktemp("launcher_channel")
    fakes = Fake_Clients(root)
    host = root / "stand_in_host"
    executable(host, f"#!{shutil.which('python3')}\n{HOST}")
    server = HTTPServer(("127.0.0.1", 0), Answering)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    slots = asyncio.Semaphore(SIDE_BY_SIDE)
    found: dict[Any, BaseException | None] = {}

    async def run(function: Callable[[Case], Awaitable[None]]) -> None:
        directory = root / function.__name__
        directory.mkdir()
        c = Case(directory, fakes, host, f"http://127.0.0.1:{server.server_port}/mcp")
        async with slots:
            try:
                with deadline(CASE_DEADLINE, function.__name__):
                    await function(c)
                found[function] = None
            except Exception as failure:
                found[function] = failure
        if c.report_path.exists():          # the log the launcher made for the stand-in
            Path(c.host["argv"][-1]).unlink(missing_ok=True)

    collected = [item.callspec.params["function"] for item in request.session.items
                 if item.module is request.module and hasattr(item, "callspec")]
    try:
        await asyncio.gather(*map(run, collected))
    finally:
        server.shutdown()
        server.server_close()
    return found


@pytest.mark.parametrize("function", CASES, ids=lambda function: function.__name__)
def test_the_channel(function, outcomes):
    if outcomes[function] is not None:
        raise outcomes[function]
