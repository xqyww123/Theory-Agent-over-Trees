"""The settings of a cluster (MODULE_STRUCTURE §4.7), one type per kind of
driver.  Times are in seconds and memory is in GiB."""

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
    # The part of a machine's memory in use, or 2 GiB below all of it where that is less, at which the watchdog
    memory_prover_kill_at: float = 0.90     # kills external provers
    memory_restart_at: float = 0.95         # kills a servant, and starts it again
    # An external prover, by the name of its executable, and what one may use
    prover_executables: tuple[str, ...] = ("eprover", "vampire", "SPASS", "zipperposition", "cvc5-bin", "z3", "veriT")
    prover_memory_limit: float = 8
    prover_time_limit: float = 600          # times its Isabelle's `timeout_scale`
