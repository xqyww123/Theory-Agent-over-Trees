"""The settings of a cluster (CLUSTER.md), one type per kind of driver: what
the configuration file may say, and the defaults.  Times are in seconds and
memory is in GiB."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


class Settings(BaseModel):
    """What a mapping of the file is read into: a value of another type than
    its key's, or a key that is not there, is refused."""
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")


def _option_text(value: Any) -> Any:
    """An Isabelle option's value, which YAML reads by its form, as `-o`
    takes it."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value) if isinstance(value, (int, float)) else value


Positive = Annotated[float, Field(gt=0)]
Part = Annotated[float, Field(gt=0, le=1)]


class Job_Driver_Settings(Settings):
    # TCP keepalive of a watchdog's connection: the idle time, and what the probes add up to
    heartbeat_interval: Annotated[int, Field(ge=1)] = 300
    heartbeat_timeout: Annotated[int, Field(ge=1)] = 60


class Major_Settings(Settings):
    cores: Annotated[int, Field(ge=1)] | None = None    # None: its share of its machine's
    jobs: Literal["all", "short_only", "none"] = "all"  # what runs on it: `short_only`, evaluation jobs alone


class Cluster_Settings(Job_Driver_Settings):
    # The placement of a job
    prefer: Literal["idlest", "tightest", "nearest"] = "idlest"
    overload: Annotated[float, Field(ge=0)] = 0         # the part of its cores a worker is filled beyond, by
    short_overload: Annotated[float, Field(ge=0)] = 1   # construction jobs, and by evaluation jobs
    long_seconds: Positive = 1800                       # what a construction counts as in the queue's order
    # The machines the driver reaches
    cores_per_node: Annotated[int, Field(ge=1)] | None = None   # None: the physical cores, on the RPC host's machine
    options: dict[str, Annotated[str, BeforeValidator(_option_text)]] = {}  # `-o`, over the ones TAT was started
                                                                            # with; an empty value drops one of them
    environment: dict[str, str] = {}
    major: Major_Settings = Major_Settings()
    # Starting
    start_timeout: Positive = 300       # from the launch of a machine's watchdog to its acceptance
    restart_backoff: Annotated[list[Annotated[int, Field(ge=0)]], Field(min_length=1)] = [
        10, 60, 300]                    # before each restart of a servant, the last repeated
    # The part of a machine's memory in use, or 2 GiB below all of it where that is less, at which the watchdog
    memory_prover_kill_at: Part = 0.90  # kills external provers
    memory_restart_at: Part = 0.95      # kills a servant, and starts it again
    # An external prover, by the name of its executable, and what one may use
    prover_executables: list[str] = ["eprover", "vampire", "SPASS", "zipperposition", "cvc5-bin", "z3", "veriT"]
    prover_memory_limit: Positive = 8
    prover_time_limit: Positive = 600   # times its Isabelle's `timeout_scale`
