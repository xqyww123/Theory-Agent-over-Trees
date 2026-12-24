"""A stand-in for the `isabelle` an RPC host starts its cluster with (not a
pytest module): `TAT_watchdog`, which is TAT's own program, and `TAT_worker`,
over the RPC library's wire and without Isabelle.  `isabelle(directory)`
makes the tool; from its environment:

- `STAND_IN_RECORDS`: a file to which each process appends what it does, one
  JSON object a line, its `event` and `pid` first;
- `STAND_IN_PACKAGES`: the Python packages the worker reports, a JSON list;
- `STAND_IN_FAULT`: what goes otherwise than well, one of
  `watchdog ends`, `watchdog never dials`, `worker never dials`,
  `worker fails`, `worker dies`, `worker outlives its Poly/ML`.
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, cast

import msgpack

WATCHDOG = Path(__file__).resolve().parent.parent / "isabelle_theory_agent" / "cluster" / "watchdog.py"
FAULT = os.environ.get("STAND_IN_FAULT")
FAILED = ['Bad theory "My_Nodes.Locale_Node"', 'At command "ML_file"']      # of a worker that fails
KILLED = ["Isabelle process terminated: return code 137 (KILL SIGNAL)"]     # of one whose Poly/ML was killed
STDERR = [f"line {n}" for n in range(1, 31)]                                # of a watchdog that ends


def isabelle(directory: Path) -> Path:
    tool = directory / "isabelle"
    tool.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{__file__}" "$@"\n')
    tool.chmod(0o755)
    return tool


def record(event: str, **data: Any) -> None:
    with open(os.environ["STAND_IN_RECORDS"], "a") as file:
        file.write(json.dumps({"event": event, "pid": os.getpid(), **data}) + "\n")


class Wire:
    """A connection to the RPC host, from Isabelle's side: messages, arrays
    of two."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self._reader = reader
        self._writer = writer
        self._unpacker = msgpack.Unpacker()

    @classmethod
    async def dialled(cls, address: str) -> "Wire":
        host, port = address.split(":")
        return cls(*await asyncio.open_connection(host, int(port)))

    async def send(self, tag: int, payload: Any) -> None:
        self._writer.write(cast(bytes, msgpack.packb((tag, payload))))
        await self._writer.drain()

    async def receive(self) -> Any:
        """The next message; None at the connection's end."""
        while True:
            try:
                return self._unpacker.unpack()
            except msgpack.OutOfData:
                try:
                    data = await self._reader.read(65536)
                except ConnectionError:
                    data = b""
                if not data:
                    return None
                self._unpacker.feed(data)

    async def asked(self) -> tuple[int, str, Any] | None:
        """The next callback, granted: its number, for the answer, its name
        and its argument; None when the call is answered."""
        number, name = await self.receive()
        if number <= 1:
            assert number == 0, name            # else the call was refused
            return None
        await self.send(number, [None, None])
        _, argument = await self.receive()
        return number, name, argument

    def close(self) -> None:
        self._writer.close()


def watchdog() -> None:
    record("watchdog", place=os.environ["TAT_WORKER_PLACE"], RPC_Host=os.environ["RPC_Host"])
    if FAULT == "watchdog ends":
        sys.exit("\n".join(STDERR))
    if FAULT == "watchdog never dials":
        time.sleep(3600)
    if FAULT == "worker never dials":           # nor does it end by itself
        os.environ["TAT_WATCHDOG_UNWIND_SECONDS"] = "0"
    os.execv(sys.executable, [sys.executable, "-I", str(WATCHDOG)])


async def worker() -> None:
    place = os.environ["TAT_WORKER_PLACE"]
    record("worker", place=place, RPC_Host=os.environ["RPC_Host"], argv=sys.argv[2:])
    if FAULT == "worker fails":
        print(json.dumps({"failed": FAILED}))
        sys.exit(2)
    if FAULT == "worker dies":
        os.kill(os.getpid(), signal.SIGKILL)
    if FAULT == "worker never dials":
        time.sleep(3600)
    if FAULT == "worker outlives its Poly/ML":      # the child, which the connection is of
        subprocess.run([sys.executable, *sys.argv], env={**os.environ, "STAND_IN_FAULT": ""})
        time.sleep(0.5)
        print(json.dumps({"failed": KILLED}))
        sys.exit(2)
    wire = await Wire.dialled(os.environ["RPC_Host"])
    await wire.send(0, ["launch_TAT_worker", [place, json.loads(os.environ["STAND_IN_PACKAGES"]), 4]])
    try:
        while (callback := await wire.asked()) is not None:
            number, name, argument = callback
            record("callback", name=name, argument=argument)
            if name != "Stand_In.hangs":
                await wire.send(number, [f"answered {argument}" if name == "Stand_In.answers" else None, None])
        record("dismissed")
    except TypeError:                           # `receive` answered None
        record("gone")
        sys.exit(2)


if __name__ == "__main__":
    if sys.argv[1] == "TAT_watchdog":
        watchdog()
    else:
        asyncio.run(worker())
