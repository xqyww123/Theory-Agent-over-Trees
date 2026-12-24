"""`Local_Driver`, the cluster `local` (MODULE_STRUCTURE §4.7)."""

from __future__ import annotations

from collections.abc import Sequence

from .cluster_driver import Cluster_Driver
from .settings import Cluster_Settings
from .worker import Worker


class Local_Driver(Cluster_Driver[Cluster_Settings]):
    """The major alone, on the RPC host's machine: the cluster of a
    conversation without a configuration of one."""

    cluster = "local"

    async def provision(self) -> None:
        major = Worker(self._own_machine())
        if self._adopted is not None:
            self._spawn(major._hold_connection(self._adopted))
        else:
            await self.start_workers([major])

    async def start_workers(self, workers: Sequence[Worker]) -> None:
        await self._start_local(workers[0].machine, workers)
