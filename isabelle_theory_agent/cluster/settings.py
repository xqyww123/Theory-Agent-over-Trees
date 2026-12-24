"""The settings of a cluster (MODULE_STRUCTURE §4.7), one type per kind of
driver.  Times are in seconds."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Job_Driver_Settings:
    # TCP keepalive of a watchdog's connection: the idle time, and what the probes add up to
    heartbeat_interval: int = 300
    heartbeat_timeout: int = 60


@dataclass(frozen=True, kw_only=True)
class Cluster_Settings(Job_Driver_Settings):
    start_timeout: float = 300          # from the launch of a machine's watchdog to its acceptance
    restart_backoff: tuple[int, ...] = (10, 60, 300)    # before each restart of a servant, the last repeated
