# The cluster

TAT runs its proof constructions and proof checks, its **jobs**, in an
Isabelle process that it starts, the **major**. A configuration file says how
much of the machine the major may use and how many jobs run at once. Without
one, TAT uses every core and runs at most two constructions at once.

## 1. The file

`TAT_CLUSTER` names it (CONFIGURATION.md §1). When that is unset, it is
`$ISABELLE_HOME_USER/etc/TAT_cluster.yaml`, if there is one. TAT reads it when
a conversation starts. This one gives the major 12 cores and lets three
constructions run at once:

```yaml
cluster: local
major: {cores: 12}
overload: 0.35
```

It is YAML 1.2, so `yes` and `24:00:00` are texts. `cluster` must be there; TAT
comes with one, `local`, which is your own machine. Every other key may be left
out. TAT refuses to start with a key it does not know, a key given twice or a
value of another type (§4).

## 2. The keys

Times are in seconds and memory is in GiB.

### How many jobs run at once

| key | default | what it sets |
| --- | --- | --- |
| `cores_per_node` | the machine's physical cores | the cores TAT may use; it may be more than the machine has |
| `major.cores` | `cores_per_node` | the cores of the major, at most `cores_per_node`; they are the `threads` of its Isabelle, whatever `-o threads` says |
| `overload` | `0` | how far constructions may go beyond the major's cores, as a part of them |
| `short_overload` | `1.0` | how far checks, with the constructions that run, may go beyond them |
| `long_seconds` | `1800` | what a construction is taken to last, for its place in the queue |

A construction counts as 45 % of the major's cores, whatever their number, and
a check as one core. So two constructions run at once, or three with an
`overload` of `0.35`.

By default the major is given checks until all its jobs come to twice its
cores: the ones it has no thread for wait inside Isabelle, and start as soon as
one is free. The more constructions an `overload` lets run, the fewer checks run
beside them.

Jobs that fit nowhere wait in a queue. The checks that an agent's blocking
`evaluate_to` waits for come first. Otherwise the next one is the job that has
waited longest for each second it is expected to last, so a short check soon
passes a construction.

### The major's Isabelle

| key | default | what it sets |
| --- | --- | --- |
| `options` | `{}` | Isabelle options, over the ones given by `-o`; an empty value drops one of those |
| `environment` | `{}` | environment variables for the major and the provers it runs; a value is a text, so a number needs quotes |
| `start_timeout` | `300` | how long the program that starts the major may take to report to TAT |

The base heap is found and built with the command line's `-l`, `-d` and `-o`
alone, so an option that decides which heap is used, such as `ML_system_64`,
belongs in `-o`. The session directories are always the ones given by `-d`, for
which the file has no key; to keep one without giving `-d` each time, list it
in `$ISABELLE_HOME_USER/ROOTS`.

### Provers and memory

TAT kills external provers that Isabelle has lost track of, and kills provers
when the machine's memory runs low.

| key | default | what it sets |
| --- | --- | --- |
| `prover_executables` | `[eprover, vampire, SPASS, zipperposition, cvc5-bin, z3, veriT]` | the executables that count as provers |
| `prover_memory_limit` | `8` | the memory beyond which a prover is killed |
| `prover_time_limit` | `600` | the running time beyond which one is killed, times Isabelle's `timeout_scale` |
| `memory_prover_kill_at` | `0.90` | the part of the memory in use at which provers are killed, the largest first |
| `memory_restart_at` | `0.95` | the part at which, with no prover left to kill, the log warns that memory is running out |

Each of the last two also applies as soon as less than 2 GiB is free.

## 3. A driver of your own

A driver is a Python class that starts the major and decides when each job goes
to it. `module` names a Python module that TAT imports first. It must be on
the path of TAT's Python, for instance by `PYTHONPATH`. A class in it that
derives from `Local_Driver` and sets `cluster` can then be selected by that
name. This one, in `my_cluster.py`, takes the constructions out of the queue
before the checks:

```python
from isabelle_theory_agent.cluster.local import Local_Driver


class Constructions_First(Local_Driver):
    cluster = "constructions-first"

    def priority_of(self, job):
        return (job.load().long, *super().priority_of(job))
```

```yaml
cluster: constructions-first
module: my_cluster
```

A driver may have keys of its own. Its class then also sets `settings_type`, to
a subclass of `Cluster_Settings` with a field for each key, and reads them from
`self.settings`. MODULE_STRUCTURE §4.7 says what a driver does. The methods
that place the jobs, `capacity`, `fit` and `priority_of`, are in
`isabelle_theory_agent/cluster/cluster_driver.py`; the others that a driver may
define are in `job_driver.py` beside it.

## 4. What the start prints

TAT first prints the cluster it uses, or that no file configures one:

```
Cluster: local, no local servants (/home/me/.isabelle/etc/TAT_cluster.yaml)
```

```
No cluster configured
```

A servant is an Isabelle process beside the major; the local cluster has none.

A file that TAT cannot use stops the start before anything is touched, with a
line that says what is wrong. For example:

```
TAT_CLUSTER names /home/me/cluster.yaml, which does not exist
```

```
TAT cannot read the cluster configuration /home/me/cluster.yaml: major.cores: Input should be greater than or equal to 1; unknown key margin
```

```
TAT cannot use the local cluster: major.cores (16) is too high: cores_per_node is 8, and the machine's 1 worker needs a core
```

The names and values under `options` are checked by Isabelle, when the major
starts. TAT gives them to it as `-o`, so its message speaks of that option.
