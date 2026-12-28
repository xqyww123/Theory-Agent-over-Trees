"""`Local_Driver`, the cluster `local` (MODULE_STRUCTURE §4.7)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from .cluster_driver import Cluster_Driver
from .job_driver import cannot_use
from .settings import Cluster_Settings
from .worker import Worker

if TYPE_CHECKING:
    from ..launcher import Launch


class Local_Driver(Cluster_Driver[Cluster_Settings]):
    """The major alone, on the RPC host's machine: the cluster of a
    conversation without a configuration of one."""

    cluster = "local"

    @classmethod
    async def check(cls, settings: Cluster_Settings, launch: Launch | None) -> None:
        match settings.major.jobs:
            case "short_only":
                raise cannot_use(cls.cluster, "No construction job can run: major.jobs is short_only but no servant "
                                              "machine can be started")
            case "none":
                raise cannot_use(cls.cluster, "nothing could ever run: major.jobs is none and no servant can be "
                                              "started")
        if launch is not None:          # else the major is the Isabelle that called, with the cores it has
            cores, asked = settings.cores_per_node or launch.cores, settings.major.cores
            if asked is not None and asked > cores:
                raise cannot_use(cls.cluster, f"major.cores ({asked}) is too high: cores_per_node is {cores}, and the "
                                              "machine's 1 worker needs a core")

    @classmethod
    def summary(cls, settings: Cluster_Settings) -> str:
        return "no local servants"

    async def provision(self) -> None:
        if self._adopted is not None:
            major = Worker(self._own_machine(), self._adopted.threads)
            self._spawn(major._hold_connection(self._adopted))
        else:
            assert self._launch is not None
            cores = self.settings.major.cores or self.settings.cores_per_node or self._launch.cores
            await self.start_workers([Worker(self._own_machine(), cores)])

    async def start_workers(self, workers: Sequence[Worker]) -> None:
        await self._start_local(workers[0].machine, workers)
