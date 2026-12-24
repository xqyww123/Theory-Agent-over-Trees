"""`python -m isabelle_theory_agent.host`: the RPC host that `isabelle TAT` and
`isabelle TAT_mcp` start, and the conversation in it (MODULE_STRUCTURE §4.7).

The launcher is the other end of its standard input and output (`Channel`),
and gives it `TAT_LAUNCH`.  Its one argument is the path of its log, where
its standard error goes, and `main` sends its standard output.  It exits 0 when
the conversation's ending is complete, whatever ended the conversation; else 1,
its log saying why.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import time
import traceback
from contextlib import suppress
from pathlib import Path

from Isabelle_RPC_Host import Server, end_host, mk_logger_

from .exceptions import TAT_StartupError
from .launcher import Channel, Launch
from .toplevel import served

ADDRESS = "127.0.0.1:0"                 # the RPC host's own listener, at a port the system assigns
LOG_LIFE = 7 * 24 * 3600                # the seconds a log of an earlier RPC host is kept
UNWIND = 30                             # the seconds the major's other requests have to clean up, as an attached host's


def _logger(log: Path) -> logging.Logger:
    """The RPC library's logger into this host's file; the files of earlier
    ones removed, once nothing was written to them for 7 days."""
    for old in log.parent.glob("TAT_host_*.log"):
        with suppress(FileNotFoundError):           # another host removed it
            if old.stat().st_mtime < time.time() - LOG_LIFE:
                old.unlink()
    return mk_logger_(ADDRESS, str(log))


async def run(from_launcher: int, to_launcher: int, log: Path) -> None:
    """The conversation from its start to the end of its ending, over the
    two pipes of the launcher."""
    channel = Channel(from_launcher, to_launcher)
    listening = asyncio.ensure_future(channel.listen())
    loop = asyncio.get_running_loop()
    for number in (signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(number, channel.stop, number.name)
    environment = [(name, value) for name, value in os.environ.items() if name.startswith("TAT_")]
    launch = Launch.read(environment)
    assert launch is not None, "the launcher sets TAT_LAUNCH"
    try:
        server = Server(ADDRESS, _logger(log))
        try:
            await server.start()
        except OSError as e:
            raise TAT_StartupError(f"TAT cannot listen on {ADDRESS}: {e.strerror}") from e
        try:
            async with served(launch.working_directory, launch.port, launch.client, environment, channel, server
                              ) as (_, _, tat_server):
                await tat_server.serve()
        finally:        # the major's other requests, which the RPC library cancels, clean up
            with suppress(TimeoutError):
                async with asyncio.timeout(UNWIND):
                    await server.answered()
    except BaseException as ended_by:
        await channel.ending(ended_by)              # unless the launcher was told
        if channel.ended_by is not ended_by:        # the ending itself failed
            raise
    finally:
        listening.cancel()


def main() -> None:
    os.setsid()     # out of reach of a signal to the terminal's process group, and its children with it
    # The launcher's pipes to descriptors that no child inherits; in their places /dev/null and the log
    from_launcher, to_launcher = os.dup(0), os.dup(1)
    with open(os.devnull, "rb") as null:
        os.dup2(null.fileno(), 0)
    os.dup2(2, 1)
    code = 1
    try:
        asyncio.new_event_loop().run_until_complete(run(from_launcher, to_launcher, Path(sys.argv[1])))
        code = 0
    except BaseException:
        traceback.print_exc()
    logging.shutdown()
    end_host(code)  # at once: a plugin's import may still run in its thread


if __name__ == "__main__":
    main()
