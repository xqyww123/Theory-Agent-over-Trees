"""The machines of a cluster and the workers on them (MODULE_STRUCTURE
§4.7): the RPC host's side of each, with the call that a watchdog and a
worker keep open."""

from __future__ import annotations

import asyncio
import hashlib
import os
import socket
from collections.abc import Coroutine, Sequence
from contextlib import suppress
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from Isabelle_RPC_Host import Connection

from .. import isabelle_driver

if TYPE_CHECKING:
    from ..jobs import Job, _Sending
    from .job_driver import Job_Driver


class Isabelle(NamedTuple):
    """An Isabelle that has called the RPC host, and what it reported."""
    connection: Connection
    python_packages: list[str]      # the ones its plugins' theories registered
    threads: int


def _conversation_part(working_directory: Path) -> str:
    """The first part of a conversation's places, the same at its next
    start."""
    key = os.fsencode(f"{socket.gethostname()}\0{working_directory.resolve()}")
    return "tat-" + hashlib.sha256(key).hexdigest()[:12]


class Machine:
    """A computer workers run on: what a driver starts, stops and pays for."""

    def __init__(self, driver: Job_Driver[Any], name: str, label: str):
        self.driver = driver
        self.name = name                    # its part of a place
        self.label = label                  # its name in the texts
        self.place = f"{_conversation_part(driver.conversation.working_directory)}/{name}"
        self._awaited = False               # its watchdog may still be accepted
        self._accepted = asyncio.Event()    # its watchdog is
        self._watchdog: Connection | None = None    # the accepted one's
        self._gone = asyncio.Event()        # which is closed
        driver.machines.append(self)

    @property
    def workers(self) -> Sequence[Worker]:
        """In the order they were made."""
        return [worker for worker in self.driver.workers if worker.machine is self]


class Worker_State(Enum):
    """STARTING becomes CONNECTED; either becomes RELEASED or LOST, which
    nothing leaves."""
    STARTING = "starting"
    CONNECTED = "connected"
    RELEASED = "released"
    LOST = "lost"


class Worker:
    """An Isabelle of the cluster: id 0 the major, from 1 the servants."""

    def __init__(self, machine: Machine, cores: int):
        """`cores`: what its Isabelle's `threads` is to be, until it connects
        and reports it."""
        self.id = len(machine.driver.workers)
        self.machine = machine
        self.place = f"{machine.place}/{len(machine.workers) + 1}"
        self.state = Worker_State.STARTING
        self.cores = cores
        self.python_packages: list[str] = []        # reported when it connects
        self._jobs: dict[Job, None] = {}
        self._connection: Connection | None = None
        self._connected = asyncio.Event()
        self._released = asyncio.Event()            # its call is to be answered
        machine.driver.workers.append(self)

    @property
    def jobs(self) -> Sequence[Job]:
        """The jobs on it, in the order they were assigned."""
        return tuple(self._jobs)

    async def _call(self, name: str, args: Any) -> Any:
        """One round trip to its callback `name`, recorded in the
        conversation's log.  When the connection of the major is gone, before
        the call or under it, the call reports the loss and never enters the
        ending itself: it waits for the ending and raises what ended the
        conversation (MODULE_STRUCTURE §4.7)."""
        driver = self.machine.driver
        conversation = driver.conversation
        assert self._connection is not None, "a call is made on a worker that has connected"
        try:
            return await isabelle_driver.round_trip(self._connection, name, args, conversation.log, self.id)
        except ConnectionError:
            driver._lost(self)
        await conversation.ending.wait()
        raise conversation.ending.ended_by

    async def _run_job(self, sending: _Sending, name: str, args: Any) -> None:
        """A job's work sent: the class's callback `name` called with `args`
        and the run, under which the callback forks the work."""
        sending.priority = sending.job.priority
        await self._call(name, (args, (sending.id, sending.priority)))

    async def _cancel_jobs(self, ids: list[int]) -> None:
        """Cancel the works of these run ids; one that has ended is no
        error."""
        self.machine.driver.conversation.log.job.cancel_sent(ids=ids, worker=self.id)
        await self._call("TAT.job_cancel", ids)

    async def _hold_connection(self, isabelle: Isabelle) -> None:
        """The worker serves on its Isabelle's connection until it is
        released; the connection's end is its loss."""
        driver = self.machine.driver
        self.state = Worker_State.CONNECTED
        self._connection, self.python_packages, self.cores = isabelle
        driver.conversation.log.cluster.worker_connected(id=self.id, cores=self.cores)
        if self is driver.major:
            driver.conversation.connect(isabelle.connection)
        self._connected.set()
        if not driver.conversation.ending.entered:
            driver.on_worker_connected(self)

        async def serving() -> None:
            with suppress(ConnectionError):
                await isabelle.connection.read()    # nothing comes but the end
            driver._lost(self)
        await until(self._released, serving())


async def until(released: asyncio.Event, work: Coroutine[Any, Any, None]) -> None:
    """`work`, cut short once `released` is set."""
    tasks = [asyncio.ensure_future(work), asyncio.ensure_future(released.wait())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
    for task in done:
        task.result()
