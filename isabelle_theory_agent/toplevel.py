"""A conversation and a compile, from the start to the end (MODULE_STRUCTURE
§4.6).

The start is three layers of context managers.  `conversation()` needs no
Isabelle: the lock, the log, the ending object, the `Conversation`, the
store.  `with_major()` adds the cluster's driver, the major and the `Forest`
its plugins define.  `served()` is both and the server.  Two callers enter
`served()`: `host.py`, the RPC host that `isabelle TAT` starts, and
`launch_TAT`, the procedure that an Isabelle calls through
`TAT_Framework.start`, which does not return: the call ends only by raising
what ended the conversation (ARCHITECTURE §9).  `TAT_Framework.compile`
calls `compile_TAT`, which enters `conversation()` alone, writes the stored
forest and returns (COMPILATION.md §5).
"""

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import threading
from collections.abc import AsyncGenerator, Awaitable, Callable, Coroutine, Generator, Iterable
from contextlib import asynccontextmanager, contextmanager
from functools import partial
from importlib.metadata import version
from pathlib import Path
from typing import Any, NoReturn

from Isabelle_RPC_Host import Connection, Server, _load_remote_procedures, isabelle_remote_procedure

from . import isabelle_driver, mcp, plugin
from .cluster.cluster_driver import runs_here
from .cluster.configuration import Cluster
from .cluster.configuration import read as read_cluster
from .cluster.worker import Isabelle
from .compile import compile, report_lines
from .configuration import Configuration
from .configuration import read as read_configuration
from .exceptions import TAT_StartupError
from .launcher import Isabelle_Launcher, Launch, Launcher
from .log import Log, now
from .mcp_server import DOT_TAT, SERVERS, Ending, TAT_Server, _bind, agent_directory
from .model import Conversation, Forest
from .store import SCHEMA_VERSION, Forest_Store

DATABASE = "TAT.sqlite"                 # the launcher's, shared with the plugins table (§5)
LOCK = "tat.lock"
LOG = Path(DOT_TAT) / "log"             # the logs' directory, under the working directory (LOGGING.md §2)

Announce = Callable[[int], None]        # the lock's port line, written once the server accepts


@contextmanager
def _held(working_directory: Path) -> Generator[Announce]:
    """The working directory's lock: an exclusive `flock` on a descriptor
    kept open for the life of the conversation or the compile, so the
    kernel releases it when the process dies and the `finally` when it
    ends any other way.  `flock`, not a POSIX record lock, because only
    `flock` conflicts between two descriptors in one process — what
    refuses a second holder in this host as well as in another.  The holder
    writes its pid into the file when it takes the lock and, a conversation
    only, through the `announce` it yields, its port once the server
    accepts, one line each, and clears the file on release; each reader
    takes the line it needs — the refusal here the first, the hooks of
    CLIENT_HOOKS.md the second, and the first to see the holder is alive.
    Between taking the lock and writing, the file is still empty or still
    a crashed holder's, and between clearing it on release and closing the
    descriptor it is empty."""
    try:
        fd = os.open(working_directory / LOCK, os.O_RDWR | os.O_CREAT, 0o644)
    except OSError as e:
        raise TAT_StartupError(
            f"TAT cannot use {working_directory} as its working directory: {e.strerror}") from e
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            holder = os.pread(fd, 64, 0).decode(errors="replace").split("\n")[0].strip()
            raise TAT_StartupError(
                f"{working_directory} is held by another TAT conversation or compile"
                + (f" (its Python process is pid {holder})" if holder.isdigit() else "")) from e
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())

        def announce(port: int) -> None:
            os.write(fd, f"{port}\n".encode())      # the descriptor stands after the pid line

        try:
            yield announce
        finally:
            os.ftruncate(fd, 0)
    finally:
        os.close(fd)


def _log_directory(working_directory: Path) -> Path:
    """A fresh directory under `.tat/log/`, named by this moment and made
    exclusively, under the lock (LOGGING.md §2)."""
    try:
        (working_directory / LOG).mkdir(parents=True, exist_ok=True)
        directory = working_directory / LOG / now().replace(":", "-")
        directory.mkdir()
    except OSError as e:
        raise TAT_StartupError(
            f"TAT cannot write its log under {working_directory}: {e.strerror}") from e
    return directory


@asynccontextmanager
async def conversation(configuration: Configuration, working_directory: Path, logger: logging.Logger,
                       tell_log_directory: Callable[[Log], Awaitable[None]],
                       port: int | None = None, client: str | None = None, read_only: bool = False
                       ) -> AsyncGenerator[tuple[Conversation, Forest_Store, Announce]]:
    """The first layer, a conversation's and a compile's, torn down in
    reverse when the block ends: the lock; the log directory, told to the
    launcher at once, and the `Log`, `logger` being the RPC host's; the
    ending object, which whatever escapes from here on enters; the
    `Conversation`; the store, `read_only` for a compile.  `port` and
    `client` are a conversation's, recorded in `start`.  Yields the lock's
    `announce` too, for the third layer."""
    with _held(working_directory) as announce:
        log = Log(_log_directory(working_directory), logger)
        await tell_log_directory(log)
        async with Ending(log) as ending:
            log.conversation.start(version=version("isabelle_theory_agent"), pid=os.getpid(),
                                   working_directory=str(working_directory), port=port, client=client)
            with Forest_Store(working_directory / DATABASE, log, read_only=read_only) as store:
                log.conversation.store_opened(schema_version=SCHEMA_VERSION, nodes=len(store.nodes()))
                yield Conversation(working_directory, log, ending, configuration), store, announce


_loading = threading.Lock()             # `plugin.load`, over the conversations of one RPC host


def _load(python_packages: list[str], configuration: Configuration) -> plugin.Loaded:
    with _loading:
        return plugin.load(python_packages, configuration)


async def _forest(conversation: Conversation, store: Forest_Store,
                  python_packages: list[str]) -> tuple[Forest, plugin.Loaded]:
    """The plugins loaded and the `Forest` the store holds.  In a thread, so
    that the RPC host goes on answering while a package is imported."""
    loaded = await conversation.ending.run(
        asyncio.to_thread(_load, python_packages, conversation.configuration))
    conversation.log.conversation.plugins_loaded(
        kinds={kind: cls.__module__ for kind, cls in loaded.kinds.items()})
    forest = Forest(conversation, store, loaded.kinds, loaded.imports)
    conversation.ending.forest = forest
    return forest, loaded


async def _uncancelled(work: Coroutine[Any, Any, None]) -> None:
    """`work` to its end: the RPC host cancels `launch_TAT` once the Isabelle
    that called is gone, and the ending goes on."""
    task = asyncio.ensure_future(work)
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            pass
    task.result()


@asynccontextmanager
async def with_major(conversation: Conversation, store: Forest_Store, cluster: Cluster, launcher: Launcher,
                     server: Server, launch: Launch | None, adopted: Isabelle | None
                     ) -> AsyncGenerator[tuple[Forest, plugin.Loaded]]:
    """The second layer: the cluster's driver; the major, `adopted` or else started as
    `launch` says; and the `Forest` of the plugins it reports.  Every long
    wait is the ending's to cancel, and then raises what ended the
    conversation.  On the way out, the server stopped, the launcher is told
    of the end, and the driver ends its workers and what it launched."""
    ending = conversation.ending
    conversation.log.cluster.configured(cluster=cluster.driver.cluster, file=str(cluster.file) if cluster.file else None,
                                        settings=cluster.settings.model_dump())
    driver = conversation.driver = cluster.driver(conversation, cluster.settings, launcher, server, launch, adopted)
    launcher.ends(ending)

    async def leave() -> None:
        if ending.entered:
            await ending.unwound()
            await launcher.ending(ending.ended_by)
        await driver._end()
    try:
        if adopted is None:     # the major's theories may call them; an RPC host that Isabelle started has them
            await ending.run(asyncio.to_thread(_load_remote_procedures, server.logger))
        await ending.run(driver.provision())
        await ending.run(driver.major._connected.wait())
        yield await _forest(conversation, store, driver.major.python_packages)
    except BaseException as escaped:
        ending.end(escaped)
        raise
    finally:
        await _uncancelled(leave())


@asynccontextmanager
async def served(working_directory: str, port: int, client: str, environment: Iterable[tuple[str, str]],
                 launcher: Launcher, server: Server, caller: Isabelle | None = None
                 ) -> AsyncGenerator[tuple[Forest, plugin.Loaded, TAT_Server]]:
    """The whole start.  First the `TAT_` variables, `environment`, and the
    cluster's configuration, before anything is touched (CONFIGURATION.md,
    CLUSTER.md), the user told of the cluster; then a conversation, the port
    bound, 0 for one the system assigns, so that every refusal that needs no
    Isabelle comes before the major; then its server — the `TAT_Server`
    subclass `client` names — which writes the client's files and accepts,
    the bound port then announced in the lock and the launcher told.
    Whoever holds the block serves it.

    `server` is the RPC host's.  `caller` is the Isabelle that called
    `TAT_Framework.start`, if one did: on this machine it is the major; one
    elsewhere is refused before anything is touched when the variables hold
    no `TAT_LAUNCH`."""
    environment = list(environment)
    configuration = read_configuration(environment)
    launch = Launch.read(environment)
    cluster = await asyncio.to_thread(read_cluster, configuration.cluster)
    adopted = caller if caller is not None and runs_here(caller.connection) else None
    if adopted is None and launch is None:
        raise TAT_StartupError(f"TAT was started the wrong way for the {cluster.driver.cluster} cluster: it must be "
                               "started with isabelle TAT or isabelle TAT_mcp")
    await cluster.driver.check(cluster.settings, launch)
    await launcher.line(cluster.line())
    async with conversation(configuration, Path(working_directory), server.logger, launcher.log_directory,
                            port, client) as (conv, store, announce):
        with _bind(port) as sock:           # the port is TAT's from here on: the files name its URL
            async with with_major(conv, store, cluster, launcher, server, launch, adopted) as (forest, loaded):
                tat_server = SERVERS[client](conv.ending, sock, await mcp.tools(forest, loaded, SERVERS[client]),
                                             conv.agents)
                tat_server.configure(conv.working_directory, loaded.guidance)
                async with tat_server:
                    announce(tat_server.port)       # accepting: the hooks may call
                    conv.log.conversation.serving(url=tat_server.url)
                    # the launcher starts the client on this, after the port line
                    directory = agent_directory(conv.working_directory)
                    await launcher.serving(tat_server.url, directory, tat_server.launch_arguments(directory))
                    yield forest, loaded, tat_server


@isabelle_remote_procedure("launch_TAT")
async def launch_TAT(arg: tuple[list[str], str, int, str, list[tuple[str, str]], int],
                     connection: Connection) -> NoReturn:
    """`arg` as `TAT_Framework.start'` packs it: the packages the node class
    theories registered, the working directory, the port, the client's name,
    the `TAT_` variables of the Isabelle side's environment, as `(name,
    value)` pairs, and the Isabelle's `threads` (MODULE_STRUCTURE §2.6).
    The conversation, served until its ending."""
    python_packages, working_directory, port, client, environment, threads = arg
    async with served(working_directory, port, client, environment, Isabelle_Launcher(connection), connection.server,
                      Isabelle(connection, python_packages, threads)) as (_, _, server):
        await server.serve()


@isabelle_remote_procedure("compile_TAT")
async def compile_TAT(arg: tuple[list[str], str, list[tuple[str, str]]],
                      connection: Connection) -> tuple[bool, list[str]]:
    """`arg` as `TAT_Framework.compile` packs it: the packages, the working
    directory, the `TAT_` variables as `launch_TAT`'s.  The stored forest
    written into `theories/` under the working directory (COMPILATION.md
    §5): whether every tree was written, and the report's lines, answered
    once the output stands there.  Its calls over the connection are
    `TAT.log_directory`, `TAT.check_output` and the plugins' compile
    callbacks, and its store cannot write."""
    python_packages, working_directory, environment = arg
    async with conversation(read_configuration(environment), Path(working_directory), connection.server.logger,
                            partial(isabelle_driver.log_directory, connection), read_only=True) as (conv, store, _):
        conv.connect(connection)
        forest, _ = await _forest(conv, store, python_packages)
        trees = await compile(forest)
        return all(reason is None for _, reason in trees), report_lines(trees)
