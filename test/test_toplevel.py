"""`launch_TAT` (MODULE_STRUCTURE §4.6): the start in its layers — the
working directory's lock, the log directory (LOGGING.md §2), the ending
object, the store — the served line, the conversation's ending when the
major is gone or the RPC host cancels the call, the records of
`conversation.jsonl`, and the lock's release; and `compile_TAT`
(COMPILATION.md §5) on a directory a conversation left.  The Isabelle that
calls, on this machine and so the major, is a recorder standing in for the
connection; nothing here crosses the wire.  The other order, the RPC host
first, is test_host.py's.
Run: python -m pytest test/test_toplevel.py
"""

import asyncio
import os
import re
import socket
from pathlib import Path
from typing import Any, cast

import pytest
from Isabelle_RPC_Host import IsabelleError

import stand_ins
from baselines import DOCS, fenced_blocks
from harness import free_port
from isabelle_theory_agent import edit, model, plugin, toplevel
from isabelle_theory_agent.exceptions import (
    TAT_DisasterError, TAT_IsabelleError, TAT_MajorError, TAT_StartupError)
from isabelle_theory_agent.mcp_server import HOST, Claude_Code_Server, Codex_Server

DIRECTORY_NAME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d\.\d{6}Z$")


def run(scenario):
    asyncio.run(asyncio.wait_for(scenario(), 30))


async def launch(directory, port, client="claude-code", environment=()):
    """A conversation started and serving: its task and recorder — or what
    refused it, raised.  `environment` as the wire delivers it, a list per
    variable; without a cluster configured, unless it names one."""
    environment = {"TAT_CLUSTER": "none", **dict(environment)}
    connection = stand_ins.Recorder()
    task = asyncio.create_task(cast(Any, toplevel.launch_TAT(
        cast(Any, ([], str(directory), port, client, [list(pair) for pair in environment.items()], 4)), connection)))
    served = asyncio.create_task(connection.served.wait())
    await asyncio.wait({task, served}, return_when=asyncio.FIRST_COMPLETED)
    if task.done():
        served.cancel()
        task.result()
    return task, connection


def log_directories(working_directory) -> list[Path]:
    return sorted((working_directory / ".tat" / "log").iterdir())


def test_a_conversation_serves_until_its_major_goes_and_releases_the_lock(tmp_path):
    async def scenario():
        port = free_port()
        first, connection = await launch(tmp_path, port)
        assert (tmp_path / "TAT.sqlite").is_file()
        # pid then port, one line each: the refusal reads the first, the
        # hooks the second (CLIENT_HOOKS.md)
        assert (tmp_path / "tat.lock").read_text() == f"{os.getpid()}\n{port}\n"
        # a fresh working directory: `.tat/log/` made, one directory in it,
        # named by its moment (LOGGING.md §2), the start recorded in order
        [log_directory] = log_directories(tmp_path)
        assert DIRECTORY_NAME.match(log_directory.name)
        # the Isabelle that called told the directory, absolute, and to print
        # it; then, the lock holding the port, to print the URL
        assert connection.calls == [("TAT.log_directory", str(log_directory.absolute()))]
        assert connection.lines == ["No cluster configured", f"Log: {log_directory.absolute()}",
                                    f"TAT is serving on http://{HOST}:{port}/mcp"]
        assert connection.lock == f"{os.getpid()}\n{port}\n"
        records = stand_ins.records("conversation", log_directory)
        assert [r["event"] for r in records] == [
            "start", "store_opened", "plugins_loaded", "configured", "serving"]
        start, store_opened, plugins_loaded, configured, serving = (r["data"] for r in records)
        assert start == {"version": start["version"], "pid": os.getpid(),
                         "working_directory": str(tmp_path), "port": port, "client": "claude-code"}
        assert store_opened == {"schema_version": 1, "nodes": 0}
        assert plugins_loaded["kinds"]["session"] == "isabelle_theory_agent.model"
        # the client's files and the scripts, written with the port bound
        assert configured == {"files": ["TAT.agents/.mcp.json", "TAT.agents/.claude/settings.json",
                                        ".tat/hook.py", ".tat/guard.py"]}
        assert (tmp_path / "TAT.agents" / ".mcp.json").is_file() and (tmp_path / ".tat" / "hook.py").is_file()
        assert serving == {"url": f"http://{HOST}:{port}/mcp"}
        # the Isabelle adopted as the major, with the threads it reported
        [cluster, connected] = stand_ins.records("cluster", log_directory)
        assert (cluster["event"], cluster["data"]["cluster"]) == ("configured", "local")
        assert (connected["event"], connected["data"]) == ("worker_connected", {"id": 0, "cores": 4})

        # a second conversation on the directory, and a compile, are refused
        # while the first holds it, and told who holds it (here: this very
        # process), in COMPILATION.md §7's sentence; refused at the lock,
        # neither writes a log
        held = (f"{tmp_path} is held by another TAT conversation or compile"
                f" (its Python process is pid {os.getpid()})")
        with pytest.raises(TAT_StartupError) as refused:
            await launch(tmp_path, free_port())
        assert str(refused.value) == held
        with pytest.raises(TAT_StartupError) as refused:
            await toplevel.compile_TAT(([], str(tmp_path), []), stand_ins.Recorder())
        assert str(refused.value) == held
        assert log_directories(tmp_path) == [log_directory]
        assert not (tmp_path / "theories").exists()

        # the connection gone: the major is lost, and the call ends by raising
        # so; the pid goes with the lock; `ending`, then `ended` once the
        # unwinding is over
        connection.goes()
        with pytest.raises(TAT_MajorError) as lost:
            await first
        assert str(lost.value) == (f"TAT's major Isabelle process on machine {socket.gethostname()} was lost: "
                                   "connection closed; TAT stops")
        assert (tmp_path / "tat.lock").read_bytes() == b""
        ending, ended = stand_ins.records("conversation", log_directory)[5:]
        assert (ending["event"], ending["level"]) == ("ending", "error")
        assert ending["data"]["class"] == "TAT_MajorError"
        assert ended["event"] == "ended" and list(ended["data"]) == ["duration"]
        [*_, record] = stand_ins.records("cluster", log_directory)
        assert (record["event"], record["level"], record["data"]) == ("worker_lost", "error", {
            "id": 0, "reason": "connection closed", "message": str(lost.value)})

        # the lock is released: the next conversation on the directory
        # starts, with a log directory of its own; the RPC host, which knows
        # of the connection's end too, may cancel the call
        again, _ = await launch(tmp_path, port)
        assert len(log_directories(tmp_path)) == 2
        await stand_ins.cancelled_by_the_host(again)
        *_, ending, ended = stand_ins.records("conversation", log_directories(tmp_path)[1])
        assert (ending["data"]["class"], ended["event"]) == ("CancelledError", "ended")
        assert (tmp_path / "tat.lock").read_bytes() == b""
    run(scenario)


def test_the_client_selects_the_server_and_the_cluster_is_read(tmp_path):
    """MODULE_STRUCTURE §4.6: the client's name selects the `TAT_Server`
    subclass and is recorded in `start`; `edit` is built with the schema
    the class's `advertised_schema` gives (PLUGIN_SYSTEM §4);
    the user is told of the cluster that `TAT_CLUSTER` names, before
    anything else, and one that cannot be used refuses the start before the
    directory is touched."""
    async def scenario():
        file = tmp_path / "cluster.yaml"
        file.write_text("cluster: local\noverload: 0.5")
        for client, server_class, cluster, line in (
                ("claude-code", Claude_Code_Server, "none", "No cluster configured"),
                ("codex", Codex_Server, str(file), f"Cluster: local, no local servants ({file})")):
            directory = tmp_path / client
            directory.mkdir()
            launcher = stand_ins.Recording_Launcher()
            async with stand_ins.served(directory, stand_ins.Recorder(), free_port(), client,
                                        [("TAT_CLUSTER", cluster)],
                                        launcher=launcher) as (forest, _, server):
                assert type(server) is server_class
                defs = server._tools["edit"].input_schema["$defs"]
                for cls in (model.Session, model.Theory):
                    declared = dict(cls.construct_schema["properties"]["children"])
                    description = declared.pop("description")
                    shown = plugin.GIVEN_LATER_ARM if client == "codex" else \
                        {"anyOf": [declared, plugin.GIVEN_LATER_ARM]}
                    assert defs[cls.__name__]["properties"]["children"] == {"description": description, **shown}
                assert forest.conversation.driver.settings.overload == (0 if cluster == "none" else 0.5)
                [log_directory] = log_directories(directory)
                assert stand_ins.records("conversation", log_directory)[0]["data"]["client"] == client
                # the launcher told the class's launch arguments for the agent directory's canonical path
                agents = (directory / "TAT.agents").resolve()
                configured = stand_ins.records("cluster", log_directory)[0]
                assert (configured["event"], configured["data"]["cluster"], configured["data"].get("file")) == \
                    ("configured", "local", None if cluster == "none" else cluster)
                assert launcher.told == [("line", line), ("log_directory", log_directory),
                                         ("serving", server.url, agents, server_class.launch_arguments(agents))]
        directory = tmp_path / "refused"
        directory.mkdir()
        file.write_text("cluster: local\nmajor: {jobs: none}")
        for cluster, refusal in (
                (tmp_path / "nowhere", f"TAT_CLUSTER names {tmp_path / 'nowhere'}, which does not exist"),
                (file, "TAT cannot use the local cluster: nothing could ever run: major.jobs is none and no servant "
                       "can be started")):
            with pytest.raises(TAT_StartupError) as refused:
                await launch(directory, free_port(), environment=[("TAT_CLUSTER", str(cluster))])
            assert str(refused.value) == refusal
        assert list(directory.iterdir()) == []
    run(scenario)


def test_port_0_serves_on_a_port_the_system_assigns(tmp_path):
    """MODULE_STRUCTURE §4.6: `start` records the port asked for; the
    server's `port` and URL, the lock's second line, the `serving` record
    and what the Isabelle side is told all carry the one bound."""
    async def scenario():
        connection = stand_ins.Recorder()
        async with stand_ins.served(tmp_path, connection) as (_, _, server):
            assert server.port != 0 and server.url == f"http://{HOST}:{server.port}/mcp"
            assert (tmp_path / "tat.lock").read_text() == f"{os.getpid()}\n{server.port}\n"
            [log_directory] = log_directories(tmp_path)
            start, *_, serving = stand_ins.records("conversation", log_directory)
            assert start["data"]["port"] == 0 and serving["data"] == {"url": server.url}
            assert connection.lines[-1] == f"TAT is serving on {server.url}"
    run(scenario)


def test_a_configure_refusal_closes_the_socket_served_bound(tmp_path, monkeypatch):
    """The socket is bound before `configure` writes the files that name
    its URL, and a `configure` that raises leaves no bound socket behind."""
    sockets = []
    bind = toplevel._bind

    def keeping(port):
        sockets.append(bind(port))
        return sockets[-1]
    monkeypatch.setattr(toplevel, "_bind", keeping)
    (tmp_path / "TAT.agents").write_text("a file")        # nothing can be made below it
    async def scenario():
        with pytest.raises(TAT_StartupError, match="^TAT cannot write "):
            await launch(tmp_path, free_port())
    run(scenario)
    [sock] = sockets
    assert sock.fileno() == -1


def test_a_port_in_use_is_refused_and_leaves_no_lock_behind(tmp_path):
    async def scenario():
        port = free_port()
        (tmp_path / "one").mkdir()
        (tmp_path / "two").mkdir()
        holder, _ = await launch(tmp_path / "one", port)
        with pytest.raises(TAT_StartupError, match=f"TAT cannot serve on {HOST}:{port}: "):
            await launch(tmp_path / "two", port)
        await stand_ins.cancelled_by_the_host(holder)
        # `two`'s lock was released on the way out
        second, _ = await launch(tmp_path / "two", port)
        await stand_ins.cancelled_by_the_host(second)
    run(scenario)


def test_a_start_that_fails_after_the_log_exists_writes_ending_and_ended(tmp_path):
    """The store refusing the database (`TAT_StartupError`): the ending
    object's exit enters the ending and writes `ending` at `error` and
    `ended`, which carries only the duration; the error is raised out of
    the procedure."""
    (tmp_path / "TAT.sqlite").write_text("not a database")
    async def scenario():
        with pytest.raises(TAT_StartupError):
            await launch(tmp_path, free_port())
    run(scenario)
    [log_directory] = log_directories(tmp_path)
    records = stand_ins.records("conversation", log_directory)
    assert [(r["event"], r["level"]) for r in records] == [
        ("start", "info"), ("ending", "error"), ("ended", "info")]
    assert records[1]["data"]["class"] == "TAT_StartupError"
    assert "Traceback" in records[1]["data"]["traceback"]
    assert list(records[2]["data"]) == ["duration"]
    assert (tmp_path / "tat.lock").read_bytes() == b""


def test_a_librarys_callback_goes_through_call(tmp_path):
    """MODULE_STRUCTURE §4.3: `Connection.callback` is routed to the
    conversation's `call`, which logs it and takes a failure for a bug."""
    class Library_Wire(stand_ins.Recorder):
        def answer(self, name, arg):
            if name == "Library.fails":
                raise IsabelleError(["library-bug"], None)

    async def scenario():
        wire = Library_Wire()
        async with stand_ins.served(tmp_path, wire) as (forest, _, _):
            assert wire.callback_handler is not None
            await wire.callback_handler("Library.ask", 1)
            assert wire.calls[-1] == ("Library.ask", 1)
            with pytest.raises(TAT_IsabelleError, match="library-bug"):
                await wire.callback_handler("Library.fails", 2)
            trips = stand_ins.records("round_trip", forest.conversation.log.directory)
            assert [t["data"]["name"] for t in trips] == [
                "TAT.log_directory", "log", "Library.ask", "Library.fails"]    # `log`: the served line's
    run(scenario)


MOMENT = "2026-10-01T07:24:05.039123Z"


def a_file_at_the_logs(wd):
    (wd / ".tat").mkdir()
    (wd / ".tat" / "log").write_text("")


def the_leaf_existing(wd):
    (wd / ".tat" / "log" / MOMENT.replace(":", "-")).mkdir(parents=True)


@pytest.mark.parametrize("obstacle", [a_file_at_the_logs, the_leaf_existing])
def test_a_log_directory_that_cannot_be_made_is_a_startup_error(tmp_path, monkeypatch, obstacle):
    """`.tat/log` taken by a file, or the directory existing already (it is
    made exclusively): refused with LOGGING §2's sentence, after the lock
    and before the store, which is never opened."""
    monkeypatch.setattr(toplevel, "now", lambda: MOMENT)
    obstacle(tmp_path)
    async def scenario():
        with pytest.raises(TAT_StartupError) as refused:
            await launch(tmp_path, free_port())
        assert str(refused.value) == f"TAT cannot write its log under {tmp_path}: File exists"
    run(scenario)
    assert not (tmp_path / "TAT.sqlite").exists()
    assert (tmp_path / "tat.lock").read_bytes() == b""
    assert not list((tmp_path / ".tat").rglob("*.jsonl"))       # the existing leaf gained nothing


# --- `compile_TAT` ------------------------------------------------------------

BROKEN = "Type unification failed"


class Wire(stand_ins.Recorder):
    """The Isabelle side of the conversation that leaves a forest behind:
    creation's checks pass, and so does every operation of a `Theory` but
    the header of one named `Broken`."""
    def answer(self, name: str, arg: Any) -> Any:
        match name:
            case "TAT.check_session":
                return ["ok"]
            case "TAT.check_new_theory_short_name":
                return ["free"]
            case "TAT.Theory.begin":
                _slot, (_session, _master_dir, header) = arg
                return ([BROKEN], [], []) if header.startswith('theory "Broken"') else ([], ["HOL"], [])
            case "TAT.Theory.end":
                return []


async def leave(directory: Path, *theories: str) -> None:
    """A conversation on `directory` that builds `session_S` holding the
    theories named, evaluates them all, and ends: what a compile finds."""
    async with stand_ins.served(directory, Wire()) as (forest, _, _):
        async with forest.lock:
            (session,) = await edit.insert(forest, 0, [
                {"kind": "session", "name": "S", "parent_session": "HOL",
                 "children": [{"kind": "theory", "name": name, "imports": ["Main"]}
                              for name in theories]}])
        await session.evaluate_to(None, True)


def test_a_compile_writes_the_stored_forest_and_returns_its_report(tmp_path):
    """COMPILATION.md §5: on a directory a conversation left, `compile_TAT`
    writes the files into `theories/` and returns whether every tree was
    written and the report's lines; its round trips are
    `TAT.log_directory` and Isabelle's check of the new output, it writes
    nothing to the database, and a compile that returns writes neither
    `ending` nor `ended` (LOGGING.md §4)."""
    async def scenario():
        await leave(tmp_path, "A", "Broken")
        database = (tmp_path / "TAT.sqlite").read_bytes()
        connection = stand_ins.Recorder()
        answer = await toplevel.compile_TAT(([], str(tmp_path), []), connection)
        assert answer == (False, ["S/A.thy written",
                                  "S/Broken.thy not written: theory_Broken failed",
                                  f"  {BROKEN}",
                                  "ROOT written"])
        theories = tmp_path / "theories"
        assert (theories / "S" / "A.thy").read_text() == 'theory "A"\n  imports "Main"\nbegin\nend\n'
        assert not (theories / "S" / "Broken.thy").exists()
        assert (theories / "ROOT").read_text() == \
            'session "S" in "S" = "HOL" +\n  theories\n    "A"\n'
        _, log_directory = log_directories(tmp_path)        # the conversation's, the compile's
        assert connection.calls == [("TAT.log_directory", str(log_directory.absolute())),
                                    ("TAT.check_output", str(tmp_path / "theories.new"))]
        assert connection.lines == []
        records = stand_ins.records("conversation", log_directory)
        assert [r["event"] for r in records] == ["start", "store_opened", "plugins_loaded"]
        assert "port" not in records[0]["data"]             # a conversation's (LOGGING.md §4)
        assert (tmp_path / "TAT.sqlite").read_bytes() == database
        assert (tmp_path / "tat.lock").read_bytes() == b""  # held with the pid line alone, released
    run(scenario)


def test_a_compile_of_a_forest_written_whole_answers_true(tmp_path):
    async def scenario():
        await leave(tmp_path, "A", "B")
        answer = await toplevel.compile_TAT(([], str(tmp_path), []), stand_ins.Recorder())
        assert answer == (True, ["S/A.thy written", "S/B.thy written", "ROOT written"])
    run(scenario)


def test_a_compile_cannot_write_the_database(tmp_path):
    """COMPILATION.md §5: a compile's store is read-only — a database
    `TAT_new` made, which holds the launcher's table alone, is read as the
    empty forest and left byte for byte as it was; and once a conversation
    has set the store up, a compile reads its nodes and cannot write."""
    import sqlite3
    from isabelle_theory_agent.store import Forest_Store
    with sqlite3.connect(tmp_path / "TAT.sqlite") as fresh:
        fresh.execute("CREATE TABLE plugins (theory TEXT PRIMARY KEY)")
    fresh.close()
    database = (tmp_path / "TAT.sqlite").read_bytes()
    async def scenario():
        assert await toplevel.compile_TAT(([], str(tmp_path), []), stand_ins.Recorder()) == \
            (True, ["ROOT written"])
        assert (tmp_path / "TAT.sqlite").read_bytes() == database
        await leave(tmp_path, "A")
    run(scenario)
    with Forest_Store(tmp_path / "TAT.sqlite", stand_ins.log(), read_only=True) as store:
        assert store.nodes() == [0, 1, 2]                   # the root, the session, the theory
        with pytest.raises(TAT_DisasterError) as refused:   # a write is what the store's transaction raises
            with store.transaction():
                store.put(1, "name", "renamed")
        assert "readonly" in str(refused.value.__cause__)


def test_what_escapes_a_compile_enters_its_ending(tmp_path):
    """`theories` holding a file: refused with COMPILATION.md §7's
    sentence, raised out of the procedure; the compile's log gains `ending`
    and `ended`."""
    _, (_, not_a_directory) = fenced_blocks(DOCS / "COMPILATION.md", "7.")
    async def scenario():
        await leave(tmp_path, "A")
        (tmp_path / "theories").write_text("not a directory")
        with pytest.raises(TAT_StartupError) as refused:
            await toplevel.compile_TAT(([], str(tmp_path), []), stand_ins.Recorder())
        assert str(refused.value) == not_a_directory.replace("<working directory>", str(tmp_path))
    run(scenario)
    _, log_directory = log_directories(tmp_path)
    records = stand_ins.records("conversation", log_directory)
    assert [(r["event"], r["level"]) for r in records[3:]] == [("ending", "error"), ("ended", "info")]
    assert records[3]["data"]["class"] == "TAT_StartupError"
    assert (tmp_path / "tat.lock").read_bytes() == b""


class Refusing(stand_ins.Recorder):
    """An Isabelle whose check refuses a compile's output."""
    def answer(self, name: str, arg: Any) -> Any:
        return 'Duplicate session "S"' if name == "TAT.check_output" else None


def test_isabelle_s_refusal_ends_the_compile_with_its_message(tmp_path):
    """COMPILATION.md §2, §5: Isabelle refusing the output, `compile_TAT`
    raises its message as a `TAT_StartupError`, `theories/` as it was; the
    compile's log gains `ending` and `ended`."""
    async def scenario():
        await leave(tmp_path, "A")
        await toplevel.compile_TAT(([], str(tmp_path), []), stand_ins.Recorder())
        before = (tmp_path / "theories" / "S" / "A.thy").read_bytes()
        with pytest.raises(TAT_StartupError) as refused:
            await toplevel.compile_TAT(([], str(tmp_path), []), Refusing())
        assert str(refused.value) == 'Duplicate session "S"'
        assert (tmp_path / "theories" / "S" / "A.thy").read_bytes() == before
    run(scenario)
    *_, log_directory = log_directories(tmp_path)
    records = stand_ins.records("conversation", log_directory)
    assert [(r["event"], r["level"]) for r in records[3:]] == [("ending", "error"), ("ended", "info")]


class Compiling_Again(stand_ins.Recorder):
    """An Isabelle that, asked for its check, starts a second compile on
    the same directory: `refusal`, what refused it."""
    refusal: str | None = None

    async def raw_callback(self, name: str, arg: Any) -> Any:
        if name == "TAT.check_output":
            try:
                await toplevel.compile_TAT(([], str(Path(arg).parent), []), stand_ins.Recorder())
            except TAT_StartupError as e:
                self.refusal = str(e)
        self.calls.append((name, arg))
        return self.answer(name, arg)


def test_a_second_compile_cannot_take_the_lock_while_the_first_holds_it(tmp_path):
    """COMPILATION.md §2: every disk change of a compile is made while it
    holds the working directory's lock, which a second compile is refused."""
    async def scenario():
        await leave(tmp_path, "A")
        connection = Compiling_Again()
        assert await toplevel.compile_TAT(([], str(tmp_path), []), connection) == \
            (True, ["S/A.thy written", "ROOT written"])
        assert connection.refusal == (f"{tmp_path} is held by another TAT conversation or compile"
                                      f" (its Python process is pid {os.getpid()})")
    run(scenario)


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anywhere")
def test_a_directory_tat_cannot_write_is_a_startup_error(tmp_path):
    directory = tmp_path / "sealed"
    directory.mkdir(mode=0o500)
    async def scenario():
        with pytest.raises(TAT_StartupError) as refused:
            await launch(directory, free_port())
        assert str(refused.value) == \
            f"TAT cannot use {directory} as its working directory: Permission denied"
    try:
        run(scenario)
    finally:
        directory.chmod(0o700)
