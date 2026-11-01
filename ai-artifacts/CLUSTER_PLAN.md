# Jobs on a cluster: plan

Status: revision 1 (2026-10-26), the owner's decisions of 2026-10-24 to
2026-10-26; decision 11 and §8 as revised the same day (a placement's
failure ends in a `TAT_ClusterError`, nothing reported to the agent).
Not implemented. Three phases in order: the compiled theory
carries its proofs (ai-artifacts/PROOF_TEXT_PLAN.md), then §2 (every
operation declares its one call), then §3 to §6 (workers, the job driver,
the cluster, the servant). §2 changes no behaviour; §3 onward does nothing
until a cluster is configured.

## 0. Today

One conversation is one Python process and one Isabelle process
(ARCHITECTURE §9). The Python side holds the forest; every node owns state
slots, names in the Isabelle side's slot table (§3.1); a node class's
evaluation hook composes a message from the node's fields, calls its ML
callback through `isabelle_driver.call` with the slots' names, and reads
the answer into a status (MODULE_STRUCTURE §4.1, §4.3). A construction
job's `_run` calls `forked`, which calls the class's callback with a fresh
id; the callback reads its slot and forks the work as a Future task in the
Isabelle process; the work reports through the remote procedure
`job_finished`, found by id in a process-wide table (jobs.py). An
evaluation job's `_start` makes the same kind of call. A proof
construction's work is AoA: `hammer_or_AoA'` in the Isabelle process,
which calls the remote procedure `IsaMini.AoA` — the LLM client, the
semantic retrieval, the MCP server the model talks to — served by the
Python process the Isabelle process is connected to. The bound
`TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS` is a semaphore around `_run`
(CONSTRUCT_DECISIONS §15).

Measured on 2026-10-24 (ai-artifacts/probes/cluster/, the scratch
measurements' copies): one AoA run with the ClaudeCode driver costs the
Python process's main thread 8% of a core on average and 41 to 46 CPU
seconds per proof whatever the proof's length, in bursts of 10 to 19
seconds at 60 to 78%; the Isabelle side 5.3 times as much. 80% of the
main thread's time is one path, AoA's `query` tool fetching the whole
theorem table of the context (121,436 entries for MathBench_Prover, 22 to
40 MB) once per rendered entity. A simulation of that load on cslh19
saturated one main thread between 10 and 20 concurrent runs: at 20, a
query took ten times as long and half the offered work was not done.
Reducing that path is Isabelle_RPC's and Semantic_Embedding's, outside
this plan (§13).

## 1. Decisions (the owner)

1. (2026-10-24) One Python RPC host on the master node serves every
   Isabelle instance: the major's and the servants'. No compute node
   reaches the language model; AoA's Python half runs on the master.
2. (2026-10-24) The unit of distribution is a job's run, construction job
   and evaluation job alike.
3. (2026-10-24) One forest. A **worker** is one Isabelle instance in the
   Python process's view; the major is one. A servant's worker holds
   states, never opinions: it reproduces what the major's statuses say
   happened, up to and including the job's operation, by replaying the ML
   calls the major made — never by running node-class code (2026-10-26).
   The node classes cannot choose or learn which Isabelle instance runs
   their calls or their jobs (2026-10-26).
4. (2026-10-26) Every operation of a node is one ML call declared by the
   class, made by the framework: `operation_call` gives the callback and
   its arguments, `operation_answer` reads the answer. The three operation
   names become `Operation_Name`. `isabelle_driver.call` is the
   framework's alone.
5. (2026-10-26) Evaluation callbacks (the ML side of an operation) call
   no remote procedure; their result and the slots they write are
   determined by their arguments, the slots they read and the loaded
   theories; their only effects on the process are the slot table, the
   theory table and the theory loader's cache. Written into ARCHITECTURE
   §6.3 and PLUGIN_SYSTEM; replaces the earlier wording "hook
   replayable".
6. (2026-10-26) Every operation on the major carries a `Version`,
   incremented each time its result changes; a worker's bookkeeping is
   by version.
7. (2026-10-26) The proof store is not used: PROOF_TEXT_PLAN.md first.
8. (2026-10-26) The dispatch layer is `Job_Driver`; the adapter to a kind
   of cluster is `Cluster`, with `Local_Cluster`, `SSH_Cluster`,
   `Slurm_Cluster`, `EC2_Cluster` built in and user-defined subclasses
   loaded from a named module. `Servant_Handle` is a dedicated type;
   `size_limit` answers an `int`.
9. (2026-10-26) The connection to a servant is one long remote-procedure
   call; its end is one signal of loss, a heartbeat every five minutes the
   other.
10. (2026-10-26) A worker runs several jobs at once, up to a capacity; a
    job's stay on a worker is a `Placement`; `acquire`/`release` are the
    `Placement`'s `async with`.
11. (2026-10-26) A lost servant is restarted under a backoff with a cap
    per hour. A job whose placement failed — the servant lost, or its
    Isabelle refusing a replayed step — is started again on another
    worker, up to `redispatch` times (default 8); past that the
    conversation ends with a `TAT_ClusterError`, as it does when no
    servant is left and none can be started while the major takes no
    jobs. Nothing of this is reported to the agent but the stopped line
    (§8, T1′): an agent can do nothing about it.
12. (2026-10-26) Configuration: the Isabelle environment variable
    `TAT_CLUSTER` names a TOML file; unset or empty, the file
    `$ISABELLE_HOME_USER/etc/TAT_cluster.toml` when it exists;
    `TAT_CLUSTER=none` means no cluster whatever the default file.
13. (2026-10-26) `TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS` goes; capacities
    are `[pool] major_capacity` (0 when a file is read, unbounded when
    none is) and `[pool] servant_capacity`; a capacity counts placements
    of both kinds of job.
14. (2026-10-26) The RPC host is unauthenticated on the cluster's network;
    `Launch_Id` pairs a connection with a launch and is no secret.
15. (2026-10-26) The placement policy, the dispatch point, the defaults of
    the pool's numbers, the order of the built-in clusters, the documents
    and the tests are the author's; every sentence an agent reads, and
    every line the launcher or the servant tool prints, is approved by
    the owner one by one (§8).
16. (2026-10-26) The ML side's batched replay is the framework callback
    `TAT.replay`, applying callbacks by name from TAT's own table of
    byte-level appliers built in `make_callback`; the servant's tool is
    `isabelle TAT_servant`; its environment carries `TAT_SERVANT_LAUNCH`.

## 2. Every operation declares its one call (`model.py`, `std/`)

Verified 2026-10-26 on every evaluation hook of the framework and the
plugin: each operation is one call whose arguments come from the node's
fields and the operation's slots, followed by what the class records from
the answer; a passed-over operation is the framework's one `state_copy`.
No operation makes two calls, none decides a second call from a first
answer (`decide` is inside ML). The one effect outside ML,
`make_session_folder` in `Theory`'s beginning, goes with
PROOF_TEXT_PLAN.md.

```python
class Operation_Name(Enum):
    THE_OPERATION = auto()      # a Leaf's one operation
    BEGINNING = auto()          # a StdBlock's opening
    ENDING = auto()             # a StdBlock's closing

Operation = tuple[Node, Operation_Name]
Version = int                   # +1 each time the operation's result changes

@dataclass(frozen=True)
class Operation_Call:
    callback: str               # the class's own callback, or a framework one
    arguments: Any              # MessagePack-representable; the slots by name inside

@dataclass(frozen=True)
class Operation_Record:         # on the node, one per operation that ran; dropped when the version moves
    version: Version
    call: Operation_Call | None # None: the framework's copy-through
    answer: Any                 # the major's answer: what a replay must get too
    accepted: bool              # the status was Ready; false: a refusal, the result the copy-through
    result_slot: str            # the resulting slot's name when the operation ran
```

- `_operation_names()` answers `Operation_Name`s; `operation_slots`,
  `job_operation`, `_slots_written_by` take and hold them. The three
  literals `None`, `"beginning"`, `"ending"` are gone from the framework
  and the plugin.
- `Node.operation_call(name) -> Operation_Call | None`, pure: the call
  this operation is, or `None` for a copy-through (`StdBlock`'s default
  ending, `Section`'s beginning, `Text`). `Node.operation_answer(name,
  answer) -> EvaluationStatus`: the status, and whatever the class
  records on the node from the answer (`Theory`'s `import_sessions` and
  `keywords`, `Define`'s form and methods, `LiftingContext`'s `opened`,
  `Locale`'s annotations, `Proof_Obligation`'s
  `record_from_evaluation`). The base classes carry both: `Leaf`,
  `StdBlock`, `Proof_Obligation` (`_eval_goal` becomes the pair, its
  `message()` and `record_from_evaluation` as today),
  `Beginning_Proof_Obligation`, `Lifting_Closing`; `Theory` in model.py;
  the plugin classes with hooks of their own (`Datatype`, `Define`,
  `Record`, `LiftingContext`, `Locale`, `Section`, `Text`) give their
  pair. `_eval_opr`, `_eval_beginning_opr`, `_eval_ending_opr` go.
- The walk (`Leaf._evaluate`, `StdBlock._evaluate`) runs an operation as:
  `call = node.operation_call(name)`; the round trip, or the copy when
  `call is None`; `status = node.operation_answer(name, answer)`; then
  the status setter as today, which now also bumps the operation's
  `Version` and stores the `Operation_Record` (version, call, answer, the
  resulting slot's name, whether the status was `Ready`) beside the
  statuses; invalidation bumps the version and drops the record. The
  copy-through after a `CannotEvaluate` is part of the record (`call`
  kept, `answer` the refusal, `accepted` false; the replay copies without
  calling, §3.1). A `Session` and the root have no operations and no
  records.
- `isabelle_driver.call` becomes `_call`, used by the walk, the slots'
  methods, the framework's own round trips, `Construction_Job.forked` and
  the evaluation job's work. `Evaluation_Job._start` becomes
  `work_call() -> Operation_Call`, the framework appending the job's id
  and making the call (`Proof_Check`, `Define_Proof_Check`). The plugin
  imports nothing from `isabelle_driver`; a baseline test asserts it over
  every module under `isabelle_theory_agent/std/`.
- Nothing else changes: the same calls at the same moments, the same
  statuses, the same stores. Every existing test passes unchanged but for
  the renamed hooks and literals.

## 3. Workers and the replay (`model.py`, `jobs.py`, `TAT_Framework.ML`)

### 3.1 The worker

```python
class Worker:
    """One Isabelle instance: the major, or a connected servant."""
    launch: Launch | None                   # None for the major
    connection: Connection
    capacity: int
    placements: set[Placement]              # the jobs on it now
    holds: dict[Operation, tuple[Version, str]]   # what this worker's slots hold: the operation's
                                            # version, and the slot name holding its result
    fast_forwarding: asyncio.Lock           # one replay at a time on a worker
    last_heartbeat: float

    def plan(self, node: Node) -> list[Replay_Step]:
        """Synchronous; the caller holds the forest lock.  The operations the walk
        ran to make `node`'s job operation ready, the job operation included, in
        walk order — the trees it transitively imports to their `end` first —
        against `holds`: for each, replay, copy, or nothing."""

    async def replay(self, steps: list[Replay_Step]) -> None:
        """Outside the lock, under `fast_forwarding`: the steps as TAT.replay on
        this connection, in one or several round trips; `holds` updated per step
        that went through.  Worker_Refused(messages) at the first step whose
        answer differs from the record's; Worker_Lost when the connection ends."""

@dataclass(frozen=True)
class Replay_Step:
    operation: Operation
    record: Operation_Record
    copy: tuple[str, str] | None   # (from, to): one state_copy instead of the call — a result held
                                   # under another name, or a refused operation's copy-through
```

- The major is a `Worker` whose `plan` is empty and whose `holds` is not
  kept: it holds every current result by definition.
- `plan` reads `Forest.operations_before(node)` — a synchronous
  enumeration in the walk's order — and each operation's
  `Operation_Record`. For an operation in `holds` at the record's version
  whose `result_slot` equals the held slot name: nothing. Same version,
  other name (an edit copied the result into another slot, ARCHITECTURE
  §3.4): a copy from the held name to the current one. Otherwise: the
  record replayed — its call with its expected answer when `accepted`;
  when not, the copy from the operation's input slot to its resulting
  slot alone, since a refused operation writes nothing and the state
  after it is the copy. From the first operation replayed on, every
  later operation is replayed too, its input having changed.
- `holds` records the version from the plan, not the major's current
  one, so a result the major changed meanwhile is replayed next time.
- Released names: when the major's walk deletes released slots at a
  tree's end (`_released`), the same `state_delete` goes to every
  connected worker whose `holds` names them, best effort; a worker's
  entry for a deleted node goes with the node.

### 3.2 The ML side: `TAT.replay`

A framework callback of the conversation, on every worker's connection:
its argument a list of steps, each `["call", name, arguments, expected]`
or `["copy", from, to]`; it applies each in order — a call through TAT's
own table from a callback's name to its byte-level applier, a function
from the packed argument to the packed answer that `make_callback` builds
beside every callback it wraps (the typed `arg_schema`, `ret_schema` and
`function` being in view there and nowhere else: Isabelle_RPC's
`callback'` reads its argument from the connection's stream) — comparing
each packed answer to `expected` byte for byte, and answers
`["done"]` or `["differs", index, actual]`. Isabelle_RPC is unchanged.

### 3.3 The placement

```python
class Placement:
    """One job on one worker, from the choice to the job's settlement."""
    job: Job
    worker: Worker
    replayed: bool
    placed_at: float

    async def __aenter__(self): ...     # waits for a worker with free capacity (the driver's choice), registers
    async def __aexit__(self, *exc): ...   # releases, whatever ended the block
    async def prepare(self) -> None:
        async with forest.lock:
            steps = self.worker.plan(self.job.node)
        async with self.worker.fast_forwarding:
            await self.worker.replay(steps)
        async with forest.lock:
            self._check_versions(steps)     # a mismatch is a framework bug: the job should have been cancelled
```

- The run wrapper (`Construction_Job._running`), in place of the
  semaphore block:

  ```python
  async with driver.placing(self) as placement:
      await placement.prepare()
      result = await self._run()          # this task's calls reach placement.worker
  ```

  `Node.start_evaluation_job` attaches the job under the lock as today
  and spawns `driver.run_evaluation(job)` through the ending: the same
  three steps, then the job's `work_call()` with its id.
- Which Isabelle a task talks to is a `contextvars.ContextVar` of the
  framework's, default the major, set by the framework in two places
  only — `Worker.replay` and the placement's block — and read in
  `_call`, the slots' methods and `forked`. It has no public name; a node
  class cannot set or read it. `job_finished` is unchanged: by id.
- Consistency without a lock across the replay: a worker's slot is
  rewritten only when the major's version changed; a change of any
  operation a job depends on cancels the job synchronously in the status
  setter (`_on_context_change`, as today), the replay running in the
  job's task and cancelled with it; the ML work reads its state at the
  fork. The version check after the replay is an assertion of that.
- Cancellation routes by the fork, not by the task variable:
  `_Fork` and an evaluation job record the worker their work was forked
  on, and `cancel_jobs_at_once` sends `job_cancel` to that worker.
- Failures of a placement: `Worker_Refused` (the worker's Isabelle
  refused a step the major accepted) and `Worker_Lost` (the connection
  ended, or the driver declared the worker lost) are caught by the run
  wrapper and by `run_evaluation`, never reaching the class's code. Both
  mean the worker is broken: the driver dismisses it (`cluster.stop`,
  then the slot's restart under the backoff) and places the job again —
  a construction job's run called anew, its forks discarded and its
  questions withdrawn as at a cancellation, the run still the job's; an
  evaluation job's work called again — counting one failure on the job;
  a job failing `redispatch` times ends the conversation with a
  `TAT_ClusterError` (decision 11), whose message is §8's T2′. `lost`
  fails every pending `_Fork.reported` of the worker's placements with
  `Worker_Lost`, which is how a run waiting in `forked` learns of it. A
  job cancelled meanwhile is simply gone.
- The major's own placements need no replay and no connection change;
  `major_capacity` bounds them as the semaphore did.

## 4. The job driver (`jobs.py`)

```python
@dataclass(frozen=True)
class Pool_Policy:
    size: int                            # servants wanted alive
    major_capacity: int | None           # None: unbounded (no file read)
    servant_capacity: int
    start_timeout: float                 # seconds from `start` to the connection
    heartbeat_interval: float            # 300
    heartbeat_timeout: float
    restart_backoff: tuple[float, ...]   # waits before restarting one slot, the last repeated
    restarts_per_hour: int
    redispatch: int                      # 8: placements a job may lose before the conversation ends

class Job_Driver:
    def __init__(self, cluster: Cluster | None, policy: Pool_Policy, conversation: Conversation): ...
    def placing(self, job: Job) -> Placement
    async def supervise(self) -> None    # a task of the ending's
    def connected(self, launch: Launch_Id, connection: Connection) -> Worker   # launch_TAT_servant's
    def lost(self, worker: Worker, reason: str) -> None
```

- The choice (the author's): among the workers with free capacity, the
  one whose `plan` for the job's node has the fewest replayed
  operations; ties to the fewest placements; the major's plan is empty,
  so the major is taken first whenever it has capacity. No free capacity:
  the placement waits; the job shows as running (`proving`), as under
  the bound today. A refinement left for later: weighting operations by
  their last measured durations.
- `supervise`: keeps `policy.size` launches alive — `cluster.start` for
  each empty slot, the connection awaited within `start_timeout` (else
  `cluster.stop` and the slot counts as lost), `cluster.state` polled
  with the heartbeat, `isabelle_heartbeat` (Isabelle_RPC's own callback)
  called on every worker every `heartbeat_interval` with
  `heartbeat_timeout`; a missed heartbeat, an ended connection or `GONE`
  is `lost`. A lost slot restarts after `restart_backoff[k]`, k the
  restarts of that slot so far, the last value repeated; past
  `restarts_per_hour` the slot stays empty and a `warning` record says
  so. `size` beyond `cluster.size_limit()` is a `TAT_StartupError`.
- `lost`: every placement on the worker fails as §3.3 says; the worker is
  forgotten; the slot restarts. When every slot is past
  `restarts_per_hour` and `major_capacity` is 0, no job can ever run: the
  conversation ends with a `TAT_ClusterError` (decision 11, T2′'s third
  message) rather than waiting.
- The ending: every placement cancelled as the jobs are today, every
  launch stopped through `cluster.stop`, the supervisor cancelled.
- Without a cluster (no file, or `none`): `Job_Driver` with
  `cluster=None` and the major alone; nothing else exists.

## 5. The cluster (`cluster.py`)

```python
Launch_Id = NewType("Launch_Id", str)             # the pool's name for one start
Servant_Handle = NewType("Servant_Handle", str)   # the cluster's own name for a servant; opaque to the pool

@dataclass(frozen=True)
class Servant_Command:
    """How every servant of this conversation is run, fixed at its start:
    `isabelle TAT_servant <launcher_arguments> <working_directory>` with RPC_Host
    and TAT_SERVANT_LAUNCH in its environment."""
    rpc_host: str                        # the master's reachable address, from the configuration
    working_directory: str
    launcher_arguments: tuple[str, ...]  # -l BASE, -d DIR..., -o OPTION..., as the master was started

class Servant_State(Enum):
    STARTING = auto()
    RUNNING = auto()
    GONE = auto()

class Cluster(ABC):
    kind: ClassVar[str]
    kinds: ClassVar[dict[str, type[Cluster]]]        # filled by __init_subclass__; a kind twice is TAT_StartupError

    @classmethod
    @abstractmethod
    def from_settings(cls, settings: Mapping[str, Any], command: Servant_Command) -> Self: ...
    @abstractmethod
    async def start(self, launch: Launch_Id) -> Servant_Handle: ...   # accepted, not yet connected; Servant_Start_Failed
    @abstractmethod
    async def state(self, handle: Servant_Handle) -> Servant_State: ...
    @abstractmethod
    async def stop(self, handle: Servant_Handle) -> None: ...          # idempotent
    @abstractmethod
    def size_limit(self) -> int: ...

class Launch:
    id: Launch_Id
    handle: Servant_Handle
    started_at: float
    state: Servant_State
```

- Built in: `Local_Cluster` (subprocesses on the master; `state` by pid;
  for one machine and the tests), `SSH_Cluster` (`hosts`, one servant per
  host; `ssh host env … isabelle TAT_servant …`; `state` by the remote
  pid), `Slurm_Cluster` (`sbatch`; `state` from `squeue`/`sacct`; `stop`
  is `scancel`), `EC2_Cluster` (run-instances with user data; `state`
  from describe-instances; `stop` terminates). Order of implementation:
  the first two, then Slurm, then EC2.
- A user's cluster: a subclass in an importable module, named by
  `[cluster] module`; registered by its `kind` at import, like a node
  class by its `kind`. The interface above and `Servant_Command` are
  documented in PLUGIN_SYSTEM; a baseline test keeps the built-in four
  to it.
- The configuration file, read with `tomllib`:

  ```toml
  [pool]
  size = 4
  major_capacity = 0
  servant_capacity = 4
  start_timeout = 600
  heartbeat_interval = 300
  heartbeat_timeout = 60
  restart_backoff = [10, 60, 300]
  restarts_per_hour = 6
  redispatch = 8

  [cluster]
  kind = "ssh"
  module = "mycorp.tat_cluster"      # optional: imported first, for a user's kind

  [cluster.ssh]
  hosts = ["cn-05", "cn-06"]
  isabelle = "/lustre/.../contrib/Isabelle2025-2/bin/isabelle"
  rpc_host_address = "10.0.0.1:27182"
  ```

  `[pool]` is `Pool_Policy`, every key optional (defaults the author's)
  but `size`, required with a `[cluster]` section and refused without
  one; `[cluster.<kind>]` goes whole to `from_settings`. A file with
  `[pool]` and no `[cluster]` bounds the major alone. Resolution of
  the file: decision 12; a named file that does not exist, a file that
  does not parse, or a setting refused by the pool or the cluster is a
  `TAT_StartupError`, printed by the launcher, exit 2.
- The ML side reads `TAT_CLUSTER` and `ISABELLE_HOME_USER` with `getenv`
  and hands both texts to `launch_TAT`, as it hands the working
  directory; the Python side resolves and reads.

## 6. The servant (`src/scala/tat.scala`, `TAT_Framework.ML`, `toplevel.py`)

- `isabelle TAT_servant [-l BASE] [-d DIR]... [-o OPTION]... WORKING_DIRECTORY`:
  `RPC_Host` and `TAT_SERVANT_LAUNCH` must be set, else exit 2 with a
  message; `WORKING_DIRECTORY` is the master's path as a string and is
  not looked at locally; the base heap, the `-d` directories and the
  options are as the master's (`Servant_Command.launcher_arguments`);
  `launch`'s directory and `TAT.sqlite` checks are skipped, the rest of
  steps 2 to 5 of MODULE_STRUCTURE §5 as they are, the protocol command
  `TAT.servant`. Exit 0 when the master dismissed it (the call returned),
  2 otherwise, as the other tools.
- `TAT.servant`'s entry: the remote procedure `TAT_servant_plugins
  (working_directory)` answers the plugins' theory names of the
  conversation serving that directory — the Python process keeps a table
  of its conversations by working directory —, loaded with
  `Loader.fetch_named` before `start' "launch_TAT_servant"` (the
  callbacks are fixed per call); the same `env`, slots, theories and
  jobs tables as a conversation's; `TAT.replay` among the framework
  callbacks of every conversation and servant alike.
- `launch_TAT_servant(working_directory, launch_id)`: finds the
  conversation, hands the connection to `driver.connected`; an unknown
  directory or launch id ends the call with a `TAT_StartupError`; the
  call returns when the conversation ends or the driver dismisses the
  worker, and raises when the connection ends first (the driver's `lost`
  already ran).
- Nothing of a servant's is stored; a servant's Isabelle holds no forest
  and writes no file under any working directory.

## 7. Removed

`TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS` and its parsing
(`_max_concurrent_construction_jobs`, the `start'` text, the launcher's
mention, `Conversation.max_concurrent_construction_jobs`,
`Forest._construction_slots`, `construction_slot`), replaced by
`major_capacity`; the three operation literals; `_eval_opr`,
`_eval_beginning_opr`, `_eval_ending_opr`; `Evaluation_Job._start`;
`isabelle_driver.call` as a public name.

## 8. Texts to approve

Every line approved by the owner on 2026-10-26. Where they show: under
`isabelle TAT` the client holds the terminal, so T4 is printed before
the client starts (with the `Log:` and URL lines), T5 goes to the log
alone (the launcher echoes warnings only without a client,
`Log_Follower(progress, warnings = client.isEmpty)`), and T2′ is printed
after the client has been ended and the terminal restored; under
`TAT_mcp` all of them are on the tool's output. No status word is new:
a job waiting for a placement shows `proving`, as one waiting under the
bound did.

- T1′ (approved), the stopped line of RENDER_BASELINES §4 for a
  `TAT_ClusterError`, what every tool call is answered while the
  conversation ends: `TAT has stopped: the servants running its proofs
  failed; this is a critical error, and this call did not complete. Stop
  now and call TAT no more. If another agent started you, tell it to stop
  as well; otherwise tell the user that TAT has stopped.`
- T2′ (approved), the `TAT_ClusterError`'s message, printed by the
  launcher before it exits 2: `The proof construction on <node> was lost
  with its servant <n> times; TAT stops.` / `The proof construction on
  <node> could not be reproduced on <n> servants (last: <the refused
  step's messages>); TAT stops.` / `No servant is left and none can be
  started (<restarts_per_hour> restarts in the last hour); TAT stops.` A
  proof check reads `The proof check of <node>` in place of `The proof
  construction on <node>`.
- T4 (approved), the launcher at start, one line on its own output —
  stderr under `isabelle TAT`, where the `Log:` and `TAT is serving on`
  lines go; `TAT_mcp`'s output otherwise: `Cluster: <kind>, <size>
  servants wanted (<file>)`, or `No cluster configured`.
- T5 (approved), `warning` records of the conversation's log
  (`.tat/log/<start>/`), which the launcher echoes on the same output as
  T4 as it echoes every warning (LOGGING §7): `Servant <launch id>
  (<handle>) was lost: <reason>; restarting in <n> seconds`, the reason
  one of `heartbeat missed`, `connection closed`, `reported gone by the
  cluster`; `Servant <launch id> did not connect within <start_timeout>
  seconds; restarting in <n> seconds`; `Servant <launch id> is not
  restarted: <restarts_per_hour> restarts in the last hour`.
- T6 (approved), `isabelle TAT_servant`'s own lines: `Serving <working
  directory> for <rpc host> as servant <launch id>` once connected;
  `Dismissed by the master` at a normal end (exit 0); any other end's
  messages as the other tools print them (exit 2).
- T7 (approved), refusals at start, each a `TAT_StartupError` the
  launcher prints before exiting 2: `TAT_servant requires RPC_Host to be set`;
  `TAT_servant requires TAT_SERVANT_LAUNCH to be set`; `TAT_CLUSTER names
  <path>, which does not exist`; `TAT cannot read the cluster
  configuration <path>: <reason>`; `The cluster configuration names the
  kind <kind>, which no module registers`; `The cluster configuration
  asks for <n> servants, but the cluster runs at most <m>`; and, ending
  a servant's call, `No TAT conversation serves <working directory>` and
  `Launch <id> is not one this conversation started`.

## 9. Logging (LOGGING.md)

New records, the author's names: `servant.started` (launch id, handle),
`servant.connected`, `servant.lost` (reason), `servant.restarted`,
`servant.heartbeat_missed`; `placement.placed` (job, worker, steps to
replay), `placement.replayed` (steps, duration), `placement.refused`
(step, messages), `placement.lost`; every round trip's record gains the
worker it went to. A servant's Isabelle writes its own `isabelle.jsonl`
beside the conversation's, named by the launch id.

## 10. Documents

ARCHITECTURE §3.1 (slots per Isabelle instance; the worker), §3.5 (the
walk runs an operation through its declared call), §3.6, §6.2, §6.3
(decision 5), §9 (the major, the servants, one host; the conversation's
lifetime and the servants'), §10; MODULE_STRUCTURE §2.4 (`TAT.replay`,
the applier table), §2.6 (`TAT.servant`, `launch_TAT_servant`,
`TAT_servant_plugins`), §4.1 (`Operation_Name`, the pair, the record, the
version), §4.2, §4.3 (`_call`; the task variable), §4.6 (`Job_Driver`,
the configuration), §5 (`TAT_servant`), a new §4.7 for `cluster.py`;
PLUGIN_SYSTEM §2 (the pair; decision 5; `Cluster` for a user's kind);
CONSTRUCT_INTERACTION §3.2, §3.3 (placement, the failures), §9;
EXCEPTIONS §1 (`TAT_ClusterError`, a fifth kind: the cluster can no
longer carry the work, the conversation ends; `Worker_Lost`,
`Worker_Refused`, `Servant_Start_Failed` as its internal causes);
RENDER_BASELINES §4 (T1′, chosen for a `TAT_ClusterError`);
LOGGING §4, §5, §7; node_classes/COMMON.md §3 and every class document
that names a hook (DATATYPE, DEFINE, LIFT_DEFINITION, LIFTING_CONTEXT,
LOCALE, QUOTIENT_TYPE, RECORD, SECTION_AND_TEXT, THEOREM, TYPEDEF,
INDUCTIVE); CONSTRUCT_DECISIONS (§15's bound superseded by decision 13;
a new section for the decisions above); README (the servant tool, the
configuration).

## 11. Tests

- §2: the quick suite unchanged but for renames; the baseline test on
  `std/` and `isabelle_driver`; a mutation check of the version bump and
  the record (an operation rerun without a bump, a record kept across an
  invalidation).
- §3: `Worker.plan` as a pure function over a forest with recorded
  versions and a `holds` — replay, copy, skip, the suffix rule, the
  refusal case — with mutation checks; `TAT.replay` through the Isabelle
  harness: a call step with a matching answer, one with a differing
  answer, a copy step; a placement's `prepare` with a fake worker.
- §4: the driver with a fake `Cluster` (no process): the choice, the
  wait at capacity, `lost` with redispatch and without, the heartbeat
  miss, the backoff and the hourly cap, the ending's stops.
- §5: the configuration's resolution (decision 12) and its refusals; a
  user kind from a module; each built-in's `from_settings` refusals.
- §6, Isabelle-backed: `Local_Cluster` with one servant on this machine:
  a construction job placed on it from a forest of a few nodes, its
  replay, its product settling on the major; a job cancelled while on the
  servant (the cancel reaches it); the servant killed mid-job
  (redispatched, the servant restarted); a servant that keeps dying under
  `redispatch = 1` (the conversation ends with T2′, the launcher exits 2,
  the calls answered T1′); `isabelle TAT_servant` without `RPC_Host`
  (exit 2); the launcher's T4 line. `SSH_Cluster` against `localhost` in
  the same shape when `ssh localhost` works, skipped otherwise.

## 12. Outside this plan

- The size of AoA's `Context.theorems` enumeration (Isabelle_RPC's
  context.ML and context.py, Semantic_Embedding's semantics.py): one
  full theorem table per rendered entity, the Python main thread's one
  large cost, decides how many servants one host serves (today about ten
  comfortably, twelve at most); an incremental transfer is under
  discussion in a forked session.
- Several hosts on one master, each with its own servants, when one is
  not enough: a later plan.
- Authentication of the RPC host: decision 14.
