# Jobs on a cluster: plan

Status: revision 2, 2026-12-24. Reviewed twice; the second review accepts it
with the corrections written in here. Of §17's steps, 1 to 3 are implemented.

- TAT_STARTUP_PLAN.md ("the start-up plan") is the other half: how a
  conversation starts, where the major runs, the watchdog, the ending. This
  plan points to it instead of repeating it.
- CLUSTER_PLAN_2.md is the record of the owner's decisions of 2026-10-27 to
  2026-12-23. Where it and this plan differ, this plan holds; §18 lists
  where this plan departs from an approved decision.

## 1. What it does

TAT runs two kinds of job on the Isabelle side: **construction jobs** (an AoA
run that proves a node's obligations) and **evaluation jobs** (a proof check:
a stored proof replayed). Today both run in the conversation's one Isabelle.
With this plan they run on any number of Isabelle processes, on this machine,
on other machines, or on machines started for the purpose.

- The Isabelle that holds every node's state, the major, stays the only one
  that evaluates nodes. Editing and evaluating do not change.
- A job sent to another Isabelle needs the node's state there. TAT replays on
  it the ML calls the evaluation of the nodes before it made (§5).
- The language model, the semantic retrieval and AoA's own Python half stay
  in the RPC host. The other machines run Isabelle and its provers alone.
- Without a configuration file, one Isabelle runs everything, as today.

## 2. Trust

These are conventions, written down and checked when the code is written;
nothing enforces them at run time.

- Node classes, job classes, plugins and drivers are trusted. That one of
  them *could* break a convention is no defect of this plan.
- The cluster's network is trusted. The RPC host listens for workers without
  a credential or encryption.

The conventions:

- A node class or a job class does not act on which Isabelle runs its calls
  or its jobs, although `Job.worker` can be read.
- An evaluation callback (the ML side of an operation) is registered by
  `register_callback`, through which a servant can replay it (§5.3), and
  calls no remote procedure. Its result and the slots it writes are
  determined by its arguments, the slots it reads and the loaded theories;
  its only effects on the process are the slot table, the theory table and
  the loader's cache.
- `operation_call` reads only what §4.3 allows.
- A node class or a job class makes no ML call of its own; only a plugin's
  tool does, always to the major. A call from a job would reach the major
  although the job runs elsewhere. A test fails when a class under
  `isabelle_theory_agent/std/` calls `isabelle_driver.call`.
- A subclass that extends `__init__` of a driver, `Machine` or `Worker` calls
  `super().__init__`; a driver keeps to its hooks' contracts (§8.2).

## 3. Terms

- **RPC host**: the Python process the conversation runs in.
- **major**: the Isabelle holding every node's state. **servant**: any other
  Isabelle that runs jobs. **worker**: the major or a servant.
- **worker id**: 0 for the major, from 1 for servants in the order they are
  made, never used again. A restarted servant is a new worker.
- **place**: which conversation, machine and worker of the machine
  (`tat-3f2a9c/cn-05/1`), the same across restarts (start-up plan §5.3).
- **machine**: a computer workers run on; what a driver starts, stops and
  pays for. `node` alone always means a node of the forest.
- **watchdog**: one program per machine, the parent of its workers (start-up
  plan §7).
- **driver**: an instance of a `Job_Driver` subclass (§8). It decides which
  workers to start, which to release, and which worker runs each job.
- **short job**: an evaluation job. **long job**: a construction job.
- **run id**: the number of one sending of a job's work, carried by every
  message about it.
- **operation**, **resulting slot**, **input slot**, **walk**: ARCHITECTURE
  §1 and §3.

## 4. Every operation declares its one call

Each evaluation hook today composes a message, makes one ML call and reads
the answer into a status and the class's records. A replay needs the call
alone, so the hook splits in two. No behaviour changes.

### 4.1 The pair

```python
class Operation_Name(Enum):         # the values are LOGGING.md's words
    THE_OPERATION = "own"           # a Leaf's one operation
    BEGINNING = "beginning"
    ENDING = "ending"

Operation = tuple[Node, Operation_Name]
Version = int

@dataclass(frozen=True)
class Operation_Call:
    callback: str
    arguments: Any                  # MessagePack-representable; slots by name

class Node:
    @final
    def operation_call(self, name: Operation_Name) -> Operation_Call | None: ...
    @final
    def operation_answer(self, name: Operation_Name, answer: Any) -> Ready | CannotEvaluate: ...
```

- The two are dispatchers. Behind them stands one pair of hooks per
  operation, in place of today's one: `_opr_call` and `_opr_answer` for
  `_eval_opr`; `_beginning_opr_call` and `_beginning_opr_answer` for
  `_eval_beginning_opr`; `_ending_opr_call` and `_ending_opr_answer` for
  `_eval_ending_opr`. What is abstract today stays abstract, and a class can
  still close one operation with `@final`, as `Beginning_Proof_Obligation`
  and `Lifting_Closing` do.
- A call hook answers `None` when the operation is only the copy of its input
  slot into its resulting slot: `StdBlock`'s ending by default, `Section`'s
  beginning, `Text`, `Lifting_Closing`'s ending when lifting is not set up.
  The framework makes the copy and the status is `Ready`.
- An answer hook answers the status and records on the node what the class
  keeps of the answer. By default it reads a list of messages: none is
  `Ready`, any is `CannotEvaluate`.
- The walk (`Leaf._evaluate`, `StdBlock._evaluate`) runs an operation as:
  the placement and field checks as today; the call hook; the round trip or
  the copy; the answer hook; the setter. After a `CannotEvaluate` it copies
  the input through as today.
- `None`, `"beginning"` and `"ending"` as operation names are gone from the
  framework and the plugins: `operation_slots`, `_slots_written_by`,
  `job_operation` and `on_invalidated` take or hold `Operation_Name`s.
- The loader's rule that `_eval_ending_opr` and `emit_ending` are overridden
  together (plugin.py) reads the ending's call hook instead.

### 4.2 The version and the run time

`_written`, the end of the three status setters (model.py), keeps two values
per operation, in memory only:

- its **version**, one more at every write: a run's (`Ready` over `Ready`
  included) and an invalidation's. A repeated `not_evaluated` marking writes
  nothing and adds nothing;
- the longest **run time** `_written` has received for it. The longest,
  because a `Theory`'s beginning may load its imports the first time and find
  them loaded afterwards.

The replay reads the version; the scheduler reads the run time (§5.5).
Nothing else is kept, no call and no answer.

### 4.3 What `operation_call` may read

It reads only what invalidates the operation when it changes: the node's
authored fields, the slots, and what `operation_answer` recorded, from an
earlier operation or from this operation's own last run (COMMON.md §5). It
reads no job's state, no check, nothing of an agent's.

Checked on every class on 2026-12-23:

| operation | its call reads |
| --- | --- |
| `Theory`'s beginning | the header's fields and the imports the forest resolves, those the plugins add included; the session's name, the theory's folder, the slots |
| `Theory`'s ending | the slots |
| `ConceptInstance`, `Datatype`, `QuotientType`, `ConceptFamily` | fields, slots |
| `LiftingContext`'s and `ConceptContext`'s beginnings | fields, slots |
| the concept blocks' ending (`Concept_Block`) | the slots |
| `LiftingContext`'s ending | `opened`, recorded by its beginning |
| `Typedef`'s and `QuotientType`'s endings (`Lifting_Closing`) | `lifting`, recorded by the beginning |
| `Theorem`, `Define`, `LiftDefinition`, `Typedef`, `Inductive`, `Record`, `Concept`'s beginning | fields, slots, what their own last run recorded (`concept_rule_attribute` and `cong_rule_attribute`, `form`, `with_code_dt`, `lifting`, `monos`, `parent_record`, `parent_concept`) |
| `Section`, `Text` | no call |

The table is checked again when this section is implemented, and
PLUGIN_SYSTEM §2 states the rule for later classes.

## 5. The replay

A servant holds states, never opinions: it reproduces what the major's
statuses say happened, up to and including the operation the job reads, by
making the calls the node classes declare for the forest as it stands. It
never runs `operation_answer`.

### 5.1 Which operations

`Forest.operations_before(node)` enumerates the operations a job on `node`
depends on, each with its input slot and its resulting slot, which the walk's
order has at hand:

- the trees its tree imports, directly or through others, each to its ending
  and each after the trees it imports itself;
- then its own tree, in the walk's order, up to and including the node's
  `job_operation`.

The imported trees are found by a memoised recursion over
`Forest._resolved_imports`, as a compile finds them, not in tree order: after
a `move` an import may stand after the tree that imports it while every
status stays `Ready`.

Each operation contributes one step, read from its status:

| status | step |
| --- | --- |
| `Ready`, with a call | the call |
| `Ready`, without a call | copy the operation's input slot into its resulting slot |
| `CannotEvaluate`, a leaf's operation or an ending | the same copy; the callback is not called |
| `CannotEvaluate`, a beginning | nothing, and the block's children are skipped |
| an ending `Ready` while its beginning is `CannotEvaluate` | copy the block's input slot (`state`) into its resulting slot |

This is what the walk wrote on the major. The call is asked of the class when
the step is made, so it names the slots as they stand: a result that an edit
moved into another slot is replayed into the slot that holds it now.

No operation that gives a step is `not_evaluated`: the job's own is `Ready`,
so the walk went through all those before it. Invalidation runs forward, so a
change to one of them reaches the job's own and cancels the job (§6.7).

### 5.2 The batch

Each servant's `Worker` keeps one record, true once the batches sent to it
have run and empty when it connects: `_holds: dict[str, tuple[Operation,
Version]]`, the operation, at its version, whose result each slot holds.

A batch is made from it and the forest, in one synchronous stretch:

1. **Deletions**, which leave the record: every slot held for an operation
   that the forest no longer has at that version in that slot. Its node left,
   its version moved on, or an edit moved its result to another slot. The
   slots the operations have now are read from §5.1's enumeration, over every
   tree, once for the batch.
2. **Steps**: for each operation of §5.1, in order, whose present resulting
   slot is not held for it at its present version, its step. The operation
   enters `_holds` for that slot and for the slots `_slots_written_by` names.

- The version alone decides that a result is out of date: an operation after
  a changed one has a new version of its own, since invalidation runs forward.
- Edits and walks know nothing of servants. After an edit that moved a result
  to another slot, the servant runs that one operation again.
- A servant with no work keeps what the major has dropped until its next job.
- A servant's theory table is never cleaned. Only a `Theory`'s beginning reads
  it, and a servant runs one only when it is `Ready`: each import that is a
  tree of the forest has its ending held at its present version or replayed
  just before, which overwrites the entry, and no other import can bear the
  name of a forest theory, past or present. The major still deletes a
  vanished name, since a header that imports it must fail there.

### 5.3 `TAT.replay`

A framework callback. Its argument is an id and a list of steps:

| step | what ML does |
| --- | --- |
| call: the callback's name, its packed arguments, the resulting slot | deletes the resulting slot, applies the callback, and finds the slot written |
| copy: from, to | `Slots.copy` |
| delete: slot names | `Slots.delete` |

- It runs the steps on a plain Isabelle thread of their own, as the major's
  operations run on the conversation's thread. On a Future worker Isabelle
  would fork a command's internal proofs instead of checking them, and a
  written slot would say less than it does on the major (EVALUATOR_DESIGN
  §6).
- The callback returns at once, so a heartbeat never waits behind a replay.
  The batch reports through `job_finished` under its id.
- A batch is not one of `Jobs`' futures: it is never cancelled, has no
  priority and sends no `job_started`. While it runs, the servant has one
  running thread more than `threads`.
- A call is applied by name through a table TAT builds beside its callbacks:
  for each callback registered by `register_callback`, a function from packed
  arguments to packed answer, made from the same schemas. Callbacks
  registered by `register_callbacks`, already packed, are not in it; they are
  a tool's or a library's, never an operation's (§2).

### 5.4 A step that fails

`operation'` answers a refusal as messages and leaves the resulting slot
unwritten. The major's operation went through, so a refusal of the same call
on a servant is an accident of that Isabelle (an interrupt, a breakdown that
came back in every run, a prover killed) or a different environment.

- The batch stops at the first call that leaves its resulting slot empty, or
  raises. It reports the step's index and the call's packed answer, or the
  exception as `outcome_of` renders it.
- The RPC host then declares the servant lost (§6.6), with the reason §14's
  T5 gives. The log's record names the node, the operation and the answer.
- A `TAT_Framework.Bug` ends the conversation, as it does for a job.

No job meets the emptied slot: a job's callback reads its slots when it is
called, and calls and batches take turns under the replay lock (§6.3).

### 5.5 What a replay costs

`_replay_cost(job, worker)` answers seconds: the sum of the run times (§4.2)
of the calls the worker lacks for the job, copies and deletions counting 0,
plus what remains of a batch in progress there. It is 0 on the major. It asks
no class for a call. It ignores the worker's speed and the theories the major
happened to have loaded already; it only orders workers.

## 6. Jobs

### 6.1 The base class

`Job` becomes the base class of `Construction_Job` and `Evaluation_Job`, in
place of today's union.

```python
@dataclass(frozen=True)
class Threads:
    count: int

@dataclass(frozen=True)
class CPU_Share:
    percent: float                       # of the cores of the worker the job runs on

@dataclass(frozen=True)
class Load:
    cpu: Threads | CPU_Share
    duration: float                      # seconds expected, or LONG, infinity: not known in advance

class Job(ABC):
    node: Node
    urgency: int                         # larger first (§6.2)
    @property
    def worker(self) -> Worker | None: ...       # None before it is assigned and after it left
    @property
    def started_at: float | None                 # §6.5
    @abstractmethod
    def load(self) -> Load: ...
    @final
    async def _send(self, name: str, args: Any) -> tuple[list[str], Any]: ...   # §6.3
```

| job | its load |
| --- | --- |
| proof check | `Threads(1)`; the wall time of its proofs' replay, stored with them (the product's `wall`, summed over a `Define`'s or an `Inductive`'s) |
| AoA construction | `CPU_Share(45)`, `LONG`. The 45 % is a first value, to be measured |

An evaluation job always states seconds. They are a standard machine's: a
duration ignores the speed of the worker, which is not chosen yet when
`load()` is asked.

An evaluation job ends itself, failed, when its own run goes far beyond them,
timed from when its work starts; 2 × the expected time + 5 s is the
reference, and the proof check's own limits (`replay_limits`) are below it
where `timeout_scale` is 1. The scheduler takes a job past its expected end
as ending at that reference, and one past the reference as never ending.

### 6.2 Urgency

| job | urgency | priority in Isabelle |
| --- | --- | --- |
| an evaluation job that an `evaluate_to` with `checks: "blocking"` waits for | 20 | 10 |
| any other job, an evaluation or a construction | 10 | 0 |

- A blocking walk raises its jobs where it passes a node
  (`Node._jobs_of_passing`): an evaluation job it starts is made at 20, one
  already on the node is raised to 20.
- A job's work is forked at urgency − 10. Below 1000 an Isabelle priority
  only orders its queue; it never adds threads. A raise after the fork does
  not reach Isabelle, which cannot reorder a forked task.
- A construction's own task runs from its start to its end, so its priority
  decides only when it starts: at 0, after the jobs forked before it on its
  worker and before those forked after it. Below the checks it would not
  start while checks keep coming to that worker. The tasks that it forks, such
  as sledgehammer's, have priorities of their own.

### 6.3 Sending a job's work

A job's work reaches ML through `Job._send` alone: `Construction_Job.forked`
calls it, and an evaluation job's task does.

```python
async def _send(self, name, args):
    try:
        the driver's schedule(self), once
        while True:
            worker = the worker the driver assigns, waited for
            entry = a fresh _Fork, its id the run id, in the table of reports
            try:
                await worker._run_job(self, entry.id, name, args)
                return await entry.reported
            except Worker_Lost:
                if the entry holds its report:      # it came before the loss, the callback's answer did not
                    return it
                # else `_lost` has scheduled the job again (§6.6)
    finally:
        withdraw this sending (§6.7)                # nothing once it has ended
```

`Worker._run_job`, on a servant:

1. takes the servant's `_replay_lock`;
2. makes the job's batch (§5.2), sends it as one `TAT.replay` and waits for
   its report; repeats, since the forest may have changed meanwhile, until
   the batch is empty;
3. calls the class's callback `name` with `(args, (id, priority))`, then
   releases the lock.

On the major it is step 3 alone.

- **No forest lock.** A blocking walk holds the forest lock while it waits
  for its checks, so a step that took it would never end. Making a batch
  needs none: status writes, invalidation and an edit's commit are
  synchronous, and a write of an operation the job depends on cancels the job
  in the same stretch. So the operations before a job that is queued,
  replayed for or sent again after a loss keep the versions they had at its
  start.
- **The arguments** are made once, before the first sending. They name only
  the node's input slot and slots of the node's own, whose names never
  change. The resulting slot's name does, when a node is inserted after it.
- **On its worker.** A job is on a worker from its assignment until its
  work's report arrives, the sending is withdrawn (§6.7), or the worker is
  lost. It leaves in that same synchronous stretch, and `on_job_left_worker`
  is called.
- **A report that has arrived stands**, even when the worker is lost before
  the callback's own answer has come: the job was no longer on it, so `_lost`
  does not schedule it again, and `_send` returns the report.
- **A run** may send several works, one after another, each scheduled like
  the first; it has at most one sent at a time. While it waits in `ask` with
  none sent it is on no worker and takes no room.
- **A cancelled job** gives up its wait. A batch already sent runs to its
  end, and the lock is released when it ends, so the servant's record stays
  true.
- **An evaluation job** gets a task of its own, spawned through the ending;
  its class declares `work_call() -> tuple[str, Any]`, the callback and its
  arguments, in place of `_start`. The walk attaches the job and goes on; it
  never waits for the sending. The task runs the report's body when `_send`
  returns, and a drop cancels the task.

**The run on the ML side.** `type run = {id : int, priority : int}`. `env`
gains `run_unpacker`; `fork_job` takes `{run, retry, work}`, and `Jobs.fork`
forks at the run's priority. Each callback that forks a job reads the run
where it reads the id today and hands it on.

### 6.4 One call for all of a node's proofs

`Define`'s construction makes one call per open obligation today;
`Inductive`'s already makes one for all its lemmas. All classes with proof
obligations take one path, one call each:

- `TAT.Proof_Obligation.construct` takes a list of (slot, setup), in command
  order, and runs `construct_each`; it reports one proof per goal, or the
  index of the goal it failed on (`constructions_from_wire`). The report for
  a single goal (`construction_from_wire`) goes.
- A hook of `With_Proof_Obligations` answers the open obligations in order,
  each its key and what the callback needs, or nothing while no evaluation
  has gone through. `Proof_Obligation` answers one, its `goal_state`. A class
  may name its own callbacks, as `Inductive` does, whose lemmas hold no slot
  each.
- `Proof_Job` sends the list, stores the proofs by key and records the failed
  key as `failed_obligation`, `None` after a success or a failure naming none.
  `Proof_Check` replays the list. The stale failure block (DEFINE.md §7) is
  `Proof_Job.failure_header`'s.
- `Define_Proof_Job`, `Define_Proof_Check`, `Inductive_Proof_Job` and
  `Inductive_Proof_Check` go.

### 6.5 The two reports

A job's work may wait in its Isabelle's queue before a thread takes it. A
second remote procedure beside `job_finished` says when it begins:
`job_started(id)`.

- ML calls it in `fork`'s task, right after the job moves from Pending to
  Running, in the same uninterruptible stretch. It waits for the answer,
  which comes at once, so a start always arrives before the same job's end.
- Python sets `Job.started_at` to its own `time.monotonic()`. It is `None`
  until the work sent last starts. An id the table no longer holds is
  ignored.

**A report is sent until it is answered.** Both reports go through one ML
function. A call that fails, or is not answered within its timeout, is made
again on another connection after 1 s, until it is answered or the worker's
own call (`launch_TAT`, `launch_TAT_worker`) has ended, after which nobody
waits for it. A second delivery does no harm: the table no longer holds the
id. The log's `report_undelivered` is written once, at the first failure. So
a network that stops for a while loses no job. A work that TAT cancels while
its start is being reported does not run, and that report is not made again.

### 6.6 Losing a worker

`Job_Driver._lost(worker, reason)` is the one path of every loss and every
failed start. It acts once per worker, in one synchronous stretch:

1. the worker is LOST. When its connection still stands, its Isabelle may
   live on (a heartbeat missed, a step refused, its watchdog gone). The
   connection is closed without answering `launch_TAT_worker`, since an
   answer would dismiss the worker, and its machine's watchdog, when
   connected, is ordered to end it (start-up plan §7.2; the order is written
   by a task). A call on the worker, in flight or begun later, raises
   `Worker_Lost`;
2. each job on it leaves it and counts one failure. A job's count starts at 0
   when the job starts. Past `redispatch` the conversation ends with a
   `TAT_ClusterError` (§14, T2′); otherwise `schedule(job)` is asked again;
3. every entry of the table of reports sent to that worker, a job's or a
   batch's, is discarded, its waiter failing with `Worker_Lost`. No cancel is
   sent;
4. T5 is written: the framework's words, then what `on_worker_lost` answers.

Steps 2 to 4 are a servant's. When the major is lost or its start fails,
`_lost` marks it LOST and does what the start-up plan's §6 says. Its jobs stay
on it, their waiters unresolved, until the ending drops them.

- Only the ML work starts again. A construction keeps its `_Run`, its task
  and its questions, pending or answered. An evaluation job stays the same
  object on its node, so a blocking evaluate goes on waiting for it.
- The next sending has a new run id. A late message of the lost worker names
  an id the table no longer holds, and is ignored as such messages are today.
- Nothing of this is told to an agent.

### 6.7 Cancelling

A job is cancelled by today's mechanisms, with one simplification: a write of
an operation a running construction job depends on always cancels it, with
`CONTEXT_CHANGED`. The hook `_on_context_change`, which let a class carry on
and which no class overrides, goes.

- **Withdrawing a sending** is one synchronous step of `Job`. It acts on that
  sending alone and does nothing when it has ended. Its entry leaves the
  table and its waiter is cancelled.
  - A job still queued in the driver leaves the queue (`on_job_withdrawn`),
    and nothing is sent.
  - A job on a worker leaves it (`on_job_left_worker`), and the step answers
    the worker and the run id to cancel there. A walk or an edit collects
    them for its one `cancel_jobs`; anyone else sends the cancel in a task.
  - A construction's `cancel`, the drop of an evaluation job and the end of
    `_send` all use it. Once the ending is entered, no hook is called and no
    cancel is sent.
- The cancel goes to that worker after the job's work on the same connection,
  so it finds the work forked.
- `cancel_jobs` groups the run ids by worker, one round trip each. The
  major's is awaited, as today, so that it goes before the walk's next
  operation. A servant's is a task spawned through the ending, so that no
  edit and no walk waits for a servant.
- A servant lost or released before the cancel is sent, or while it is on its
  way, needs none; `Worker._cancel_jobs` takes the `Worker_Lost`.

**An edit's copies.** A `move` makes two copies today, one after the other,
and a job sent between them would read a table half changed. `TAT.state_copy`
takes a list of pairs, applied in order in one change of the table;
`_carry_forward` answers its pair instead of making the copy, and an edit
makes all its copies in one round trip, its commit following on the answer. A
job sent to the major meanwhile may read a slot the copies changed; the
commit has cancelled it before its answer is read.

## 7. Machines and workers

```python
class Machine:
    def __init__(self, driver: Job_Driver) -> None: ...     # registers it with the driver
    label: str                                              # the driver's short name for it, in the texts
    @property
    def workers(self) -> Sequence[Worker]: ...              # in the order they were made
    @property
    def cores(self) -> int: ...                             # the sum of its STARTING and CONNECTED workers' cores

class Worker:
    def __init__(self, machine: Machine, cores: int) -> None: ...   # STARTING; its id minted
    id: int
    machine: Machine
    state: Worker_State
    cores: int                                              # its Isabelle's `threads`
    @property
    def jobs(self) -> frozenset[Job]: ...

    # the framework's own
    _connection: Connection | None
    _holds; _replay_lock                                    # §5.2, §6.3
    async def _call(self, name, args) -> Any: ...
    async def _run_job(self, job, id, name, args) -> None: ...      # §6.3
    async def _cancel_jobs(self, ids: list[int]) -> None: ...       # §6.7
    async def _hold_connection(self, connection, cores) -> None: ...
```

A driver may derive its own of either, adding what it needs (a host, a VM's
id).

**States**

| from | to | by |
| --- | --- | --- |
| STARTING | CONNECTED | the worker connected; then `on_worker_connected` |
| STARTING, CONNECTED | RELEASED | `_release`, by its contract with no job on it; then `on_worker_released`. Or the ending, with no hook |
| STARTING, CONNECTED | LOST | `_lost` (§6.6); then, for a servant, `on_worker_lost` |

Nothing leaves RELEASED or LOST. The major is STARTING until it connects; its
loss ends the conversation (start-up plan §6).

**Cores.** A worker's cores are its own. This is TAT's accounting: every
worker is started with `threads` equal to its cores, and a machine's
`cores_per_node` are split among its `workers_per_node` as evenly as possible
(30 among 4 are 8, 8, 7, 7), the major first where it is there. The count a
worker reports when it connects replaces the planned one. "Cores" are
physical cores, as Isabelle counts them.

**`_call`** is one round trip on the worker's connection, recorded in the log
with the worker's id. On a servant, the connection's end or an answered
interrupt (`IsabelleInterrupt`) is its loss, raised as `Worker_Lost`; on the
major, the start-up plan's §6 holds. `isabelle_driver.call` keeps its name
and always reaches the major.

**`_hold_connection`** is the body of `launch_TAT_worker` (start-up plan
§5.2) for as long as the worker serves. On a servant it calls Isabelle_RPC's
`isabelle_heartbeat` every `heartbeat_interval`; one unanswered within
`heartbeat_timeout` is a loss, which finds an Isabelle that is alive but
hung. A job's callback, `TAT.job_cancel` and `TAT.replay` return at once, so
a heartbeat waits behind nothing. The major gets none.

## 8. Drivers

### 8.1 The classes

```
Job_Driver(ABC)                        the framework's services and the abstract hooks
└── Cluster_Driver(ABC)                the queue and the placement (§9); starting and restarting workers
    ├── Fixed_Cluster_Driver(ABC)      a preset: the servants all start at the beginning and stay
    │   ├── Local_Driver               `local`, the default
    │   ├── SSH_Driver                 `ssh`
    │   └── Slurm_Driver               `slurm`
    └── On_Demand_Cluster_Driver(ABC)  a preset: machines started and released as the work needs (§10)
        └── Cloud_Driver(ABC)          VMs: created, stopped and reused, found by tag (§12.4)
            ├── EC2_Driver             `ec2`
            └── Azure_Driver           `azure`
```

A user's driver derives from `Cluster_Driver` or any class below it, in a
module the configuration names (§11), and is selected by the name its
`cluster` gives.

The framework sends the work, replays, takes the reports and handles losses.
A driver decides three things: which workers to start, which to release,
which worker runs a job.

### 8.2 `Job_Driver`

```python
S = TypeVar("S", bound=Job_Driver_Settings)

class Job_Driver(ABC, Generic[S]):
    settings: S
    machines: Sequence[Machine]                 # read-only views, live
    workers: Sequence[Worker]                   # released and lost ones included
    major: Worker

    # hooks, called by the framework
    @classmethod
    async def check(cls, settings: S, launch: Launch | None) -> None: ...
        # the start's step 1; raises the refusal; `launch` holds the cores of the RPC host's machine
    async def provision(self) -> None: ...                    # starts what runs from the beginning
    @abstractmethod
    async def start_workers(self, workers: Sequence[Worker]) -> None: ...   # §8.3
    @abstractmethod
    def schedule(self, job: Job) -> Worker | None: ...
        # the worker the job runs on now; None: the driver keeps the job and assigns it later
    @abstractmethod
    def on_job_withdrawn(self, job: Job) -> None: ...         # a job the driver keeps was cancelled
    def on_job_left_worker(self, job: Job, worker: Worker) -> None: ...
    def on_worker_connected(self, worker: Worker) -> None: ...
    def on_worker_lost(self, worker: Worker, reason: Loss) -> str: ...      # the end of T5
    def on_worker_released(self, worker: Worker) -> None: ...
    async def explain_loss(self, worker: Worker) -> str | None: ...         # start-up plan §6
    async def close(self) -> None: ...                        # the ending: end what the driver launched
    @classmethod
    def summary(cls, settings: S) -> str: ...                 # for T4, before there is a driver

    # services, called by drivers, final
    def _assign(self, job: Job, worker: Worker) -> None: ...  # a job `schedule` kept
    def _release(self, worker: Worker) -> None: ...           # a worker with no job
    def _lost(self, worker: Worker, reason: Loss) -> None: ...              # §6.6
    def _spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]: ...
    def _replay_cost(self, job: Job, worker: Worker) -> float: ...          # §5.5
    def _watchdog_launch(self, machine: Machine, toward: str) -> tuple[list[str], dict[str, str]]: ...
    async def _start_local(self, machine: Machine, workers: Sequence[Worker]) -> None: ...
```

- A hook has a plain name, a service begins with `_`.
- The settings type is the generic argument a driver derives with
  (`class EC2_Driver(Cloud_Driver[EC2_Settings])`), read from there by
  `Cluster_Driver` at the class's definition; a class whose base takes none,
  such as one below `Local_Driver`, sets `settings_type`.
- `schedule` and the event hooks never wait. What must wait goes to `_spawn`:
  a task run through `Ending.spawn`, so cancelled when the ending is entered,
  before `close()`; an exception escaping it ends the conversation. A
  blocking library call goes through `asyncio.to_thread`.
- `schedule` raises `TAT_ClusterError` when no worker can ever run the job.
- Once the ending is entered, no hook is called but `close()`.
- `Loss` is one of: the connection closed, a heartbeat missed, a step of a
  replay that failed (§5.4), a start that failed with its reason, a machine
  not up within `start_timeout`.

### 8.3 Starting workers

`Cluster_Driver` owns what every cluster needs: the places, each machine's
settings resolved from its entry (§11.3), the start, the restart, and the
judgement that no worker can come any more (§9.4). How a start proceeds, when
it has failed and who restarts what is the start-up plan's §5 to §8.

- `start_workers(workers)` launches one watchdog on each machine of the
  workers given: every machine at once at the beginning, one machine at a
  restart. It returns once they are launched and raises
  `Worker_Start_Failed(<the platform's message>)` when they cannot be.
- `_watchdog_launch(machine, toward)` answers the command
  `<isabelle> TAT_watchdog` and the variables to give it: `RPC_Host`,
  `TAT_WORKER_PLACE` and the machine's `environment`. The workers' own
  commands reach the watchdog over its connection.
- `toward` is an address of the machine, from which the RPC host's address on
  the route to it is found (§11.4): the `hostname` that `ssh -G <host>`
  prints; a VM's private address, read after its start; under Slurm, the
  first node `sinfo -h -p <partition> -o %n` lists.
- `_start_local` starts the watchdog of the RPC host's own machine. Every
  driver with a worker there uses it.

While a machine's watchdog stands, it starts a lost servant again, whatever
the preset (start-up plan §7.7). The presets differ in what they start at the
beginning, and in what follows when the watchdog is gone or did not come:

- **Fixed**: `provision` starts every machine; a lost machine is started
  again under `restart_backoff` and `restarts_per_hour`; none is released.
- **On demand**: `provision` starts the major and `min_machines`; a lost
  machine is replaced only below `min_machines`, under the same two keys.
  After a machine's failed start the driver starts no machine, for this
  reason or for §10.3's, until a wait of `restart_backoff` has passed: the
  first, then the next at each further failure, the first again once a
  machine has connected. Starts that fail while a wait runs are one failed
  start with the one that began it, for the wait and for §9.4's count.

## 9. The queue and the placement

`Cluster_Driver` implements `schedule` and the job hooks:

```python
class Cluster_Driver(Job_Driver[CS]):
    cluster: ClassVar[str]                           # its name in the configuration
    settings_type: ClassVar[type[Cluster_Settings]]  # §8.2
    queue: Mapping[Job, float]                       # each waiting job, and when it was queued
    def capacity(self, worker: Worker) -> float: ...            # `worker.cores`
    def fit(self, job: Job) -> Worker | None: ...               # §9.1; None: none can take it now
    def priority_of(self, job: Job) -> tuple[int, float]: ...   # §9.3; larger first
    def on_resource_arrived(self) -> None: ...                  # §9.3
```

A user who wants another placement overrides `capacity`, `fit` or
`priority_of`.

### 9.1 Which worker

A worker's **room** is its capacity less the loads of the jobs on it, in
cores: `Threads(n)` is n, `CPU_Share(p)` is p % of the worker's cores. For a
long job only the long jobs on the worker count: a short job gives its core
back within seconds, a long one holds its cores until it ends. The major's
capacity is 0 when `major.jobs` is `none`; under `short_only` no long job
goes there.

`fit(job)` looks at the CONNECTED workers in two passes:

1. Those whose room takes the job. A short job tries the major first, a long
   job the servants first and the major last. Among several, `prefer` picks:
   `idlest` the most room, `tightest` the least that is enough, `nearest` the
   least `_replay_cost`; then the lower `_replay_cost`.
2. Only when there is none, those whose room takes it within `overload`, or
   within `short_overload` for a short job. Room counts there as capacity ×
   (1 + the overload). A short job goes to the one that will start it
   soonest: the later of its expected wait there (§9.2) and the worker's
   `_replay_cost`. A long job, and a short one where that leaves several, is
   placed as in the first pass.

- A worker filled beyond its room with short jobs does not run them slower:
  Isabelle runs at most `threads` tasks, and TAT forks each job as one. The
  job waits in Isabelle's queue.
- A long job placed on a worker full of short jobs waits in the same queue
  (§6.2). Once it runs, its provers work beside the threads, and the short
  jobs there run slower. The first pass sends that worker no further short
  job until it has room for one.

### 9.2 A short job when the major is full

In the first pass, when the major has no room for a short job but has room
within `short_overload`, and the pass would give the job to a servant: the
job goes to the major if the major would start it sooner, that is, if its
expected wait there is shorter than the servant's `_replay_cost`.

One function answers when a worker will have room for a job of a given
priority; it serves here and in §9.1's second pass:

- a job running there frees its load at its expected end (§6.1), a long one
  never;
- the jobs assigned there and not started that Isabelle's queue puts ahead of
  this one (a higher priority, or an equal one assigned earlier) take the
  freed room first, in that order.

### 9.3 The order of the queue

`priority_of` answers `(urgency, waited / (expected + 1))`, both in seconds:
`expected` is the job's duration, `long_seconds` for `LONG`. The 1 is there
because a proof's stored time can be 0. Within one urgency a short job rises
fast, and a long one rises as long as it waits.

`on_resource_arrived` walks the queue in that order and assigns each job that
`fit` places. A worker that connected and a job that left call for it. It
runs in a task of its own, one pending at a time, never inside the event
itself: a job may leave in the middle of an edit's commit, when the
forest that `_replay_cost` reads is half changed.

### 9.4 When no worker can ever run a job

- At the start, `check` refuses a configuration under which a kind of job
  could never run (§14).
- While TAT serves, the conversation ends with a `TAT_ClusterError` (T2′)
  when a queued job can run on no worker that is up or on its way, the major
  included, and the driver can start none: a fixed preset whose servants are
  all past `restarts_per_hour`, an on-demand one whose starts fail up to the
  same number. "Can run" means that its kind is allowed there and that its
  load fits the worker empty.
- Once the major is lost this is not judged: the driver keeps the job, and
  the conversation ends by that loss, with its own line.

## 10. Starting and releasing machines on demand

A machine costs money, so it is started only

- when a construction has no place;
- when a check has no worker that could ever run it;
- or when, if checks keep coming as they did over the last H (§10.1), the
  machines there are would still have checks to do `margin` (3 minutes) after
  a new one could be at work.

It is never started to save one job's wait. The rule is
`On_Demand_Cluster_Driver`'s.

```python
@dataclass(frozen=True)
class Machine_Shape:
    worker_cores: tuple[int, ...]                    # of each worker on a machine
    cores: int                                       # their sum

class On_Demand_Cluster_Driver(Cluster_Driver[OS]):
    @abstractmethod
    def shape_of_new_machine(self) -> Machine_Shape: ...        # the machine it would start next
    def startup_latency(self) -> float: ...                     # L
    def machines_allowed_to_scale_up(self) -> int: ...
    def on_insufficient_resources(self, shortage: Sequence[Job], missing_cores: float) -> None: ...
```

### 10.1 The quantities

- **M**: the cores of a new machine.
- **L**: seconds from deciding a machine to a job of its running: the median
  of the recent starts, `startup_latency` before the first. A start's sample
  is its time to the connection, plus the time from its first job's
  assignment to that job's start, which covers the first replay.
- **H**: the horizon, L + `margin`. A machine decided now is at work for the
  last `margin` seconds of it.
- **D**: the cores the short jobs need steadily: the work (cores × time run,
  from `started_at`) of the short jobs that ended within the last H, divided
  by H. It is 0 one H after the last of them.
- A queued `CPU_Share` job is sized on the mean worker of a new machine. A
  job that would not fit an empty new machine is left out, or machines would
  start without end.

### 10.2 The missing cores

`missing_cores = S + F`. Long jobs count by the cores they hold, since nobody
knows when they end; short jobs by the work they are.

**S, the long jobs.** The queued long jobs, in the queue's order, are placed
on paper by §9.1's rules into the room there is now and the room of the
STARTING machines. S is the cores of those that fit nowhere.

**F, the short jobs.** Over the horizon H:

- the work W: the short jobs not started, plus what remains of the running
  ones, plus D·H. A running one past its reference (§6.1) takes its core for
  the whole of H;
- the room K: for each CONNECTED or STARTING worker, its capacity less the
  cores of the long jobs on it or placed there by S, at least 0, times the
  part of H in which it is up: all of H for a CONNECTED worker, what remains
  of H once it is expected for a STARTING one;
- F = (W − K) / `margin`: the cores that would do, in the last `margin`
  seconds of H, what the others leave undone.
  - F is at most the cores of the short jobs in the queue, less the room the
    STARTING workers have for them (their capacity less the long jobs S
    placed there). A job already assigned waits in its worker's Isabelle and
    cannot move to a new machine.
  - Below a quarter of M, F is 0: the machines there are will do. But while a
    queued short job can run on no worker that is up or on its way (§9.4), F
    is at least a quarter of M, whatever the work and the cap: one machine
    starts, or the job would wait for ever.

Checked on a simulator, on 32-core machines of one worker, the major taking
no job, with L = 120 s and `margin` 180 s. Then H = 300 s, and a quarter of M
over `margin` is 8 × 180 = 1,440 core-seconds.

- 2,200 checks of 10 s arrive at two idle machines: W = 22,000, K = 64 × 300
  = 19,200 and F = 2,800 / 180 = 15.6: one machine. With it STARTING, K =
  19,200 + 32 × 180 = 24,960 is above W, and nothing more is asked.
- 2,000 such checks: W − K = 800, under 1,440: no machine. The two are done
  after about 320 s.
- 6,000 such checks: F = 40,800 / 180 = 226.7. Each machine started takes 32
  off it, so seven would start, the seventh leaving 2.7, under a quarter of
  M; `max_starts` allows three.
- 2,000 such checks, and 100 more at 300 s: D·H = K at 301 s, so F = 10 and
  one machine starts, released unused at 520 s. The rule cannot tell the end
  of a burst from a steady load; this is accepted.
- 100 checks of 300 s: 64 run and 36 wait on the two workers within
  `short_overload`. None is in the queue, so F = 0, although (30,000 −
  19,200) / 180 = 60: a new machine could take none of them.
- A third construction arriving at a machine that runs two (28.8 of its 32
  cores): S = 14.4, one machine at once.

### 10.3 Starting

The rule is computed at every event that changes the queue or the workers,
and every 10 s, in §9.3's task. While `missing_cores` is above 0 it calls
`on_insufficient_resources` with it and the jobs it counts, in the queue's
order. By default that starts one machine, when
`machines_allowed_to_scale_up()` is above 0:

- it is the lower of `max_machines` less those up or starting, and
  `max_starts` less the starts this rule asked for in the last 10 minutes;
- it is 0 while the wait after a failed start lasts (§8.3).

A driver that overrides `on_insufficient_resources` keeps to that number. A
machine it makes is STARTING at once, which changes the workers, so the rule
is computed again with that machine counted, until it asks for nothing or no
more may start.

### 10.4 Releasing

- A machine is released when it has no job and, without interruption for L +
  the platform's billing minimum, no long job was on it and the rule would
  ask for nothing without it: `missing_cores` = 0 and W ≤ K, both computed
  without it. A check on it does not interrupt the time: W counts that check,
  so the other machines can do its work.
- A STARTING machine is a machine without a job, and this rule alone stops
  it. When the rule no longer asks for it, its start goes on; by the time it
  is released it has usually connected, and it takes a job that comes
  meanwhile.
- A start needs a quarter of a machine too little over `margin`, a release a
  whole machine to spare over H, so on a steady load the two do not
  alternate.
- Never below `min_machines`, and never the RPC host's machine. A machine
  with a job is never emptied in order to shrink; `prefer` is `tightest` by
  default here, so that new jobs fill the busy machines and the others become
  idle.

Checked with §10.2's machines and a billing minimum of 60 s, so that the time
is 180 s:

- Three machines, the checks steadily taking 50 cores (D = 50) and none
  waiting. Without the third, W = 50 × 300 = 15,000 and K = 64 × 300 =
  19,200: it is released after 180 s, although a check overflows to it now
  and then. At D = 70, W = 21,000 is above K, and it stays.
- Three constructions arrive at one machine, and one of them ends after 51 s.
  The machine decided at 0 for the third is no longer needed from then. It
  connects at 120 s and is released at the first computation after 51 + 180 =
  231 s.

## 11. The configuration

### 11.1 The file

- `TAT_CLUSTER` names the file: a parameter of `configuration.Configuration`,
  in place of `TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS`. Unset or empty, it is
  `$ISABELLE_HOME_USER/etc/TAT_cluster.yaml` when that exists. `none`, or no
  file, is the `local` cluster with its defaults. A relative path is taken
  from the directory TAT was started in.
- `TAT_LAUNCH` and `TAT_WORKER_PLACE`, which TAT sets for its own processes,
  join `configuration.PASSED_OVER`.
- `cluster:` selects the driver. `module:`, optional, names a Python module
  imported first, which defines further drivers. The rest of the file is the
  driver's settings.

```yaml
cluster: ssh
isabelle: /lustre/tools/Isabelle2026/bin/isabelle
major: {jobs: none}
nodes:
  - {host: cn-05, cores_per_node: 32, workers_per_node: 2}    # two workers of 16 cores
  - host: gpu-01
    cores_per_node: 64
    workers_per_node: 4
    isabelle: /opt/Isabelle2026/bin/isabelle
    directories: [/opt/afp/thys]
```

It is read with `Core_Schema_Loader`, a `yaml.SafeLoader` that knows YAML
1.2's core schema: `true` and `false` the only booleans, decimal integers and
floats, no base-60 numbers, no dates. So `time_limit: 24:00:00` stays text.
The settings type then validates the tree by pydantic, strictly, refusing
unknown keys and telling every fault with its location.

### 11.2 The settings

`Settings` (strict, frozen, extra keys refused) is the base of every settings
type. Required keys have no default.

| type | keys and defaults |
| --- | --- |
| `Job_Driver_Settings` | `redispatch` 8; `heartbeat_interval` 300; `heartbeat_timeout` 60 |
| `Cluster_Settings`: placement | `prefer` `idlest`; `overload` 0; `short_overload` 1.0; `long_seconds` 1800 |
| — a machine | `isabelle` and `cores_per_node` (§11.3); `options`, `environment` and `rpc_host` (none); `workers_per_node` 1; for a machine other than the RPC host's, `directories` (none; §11.3) |
| — the major | `major`: `cores` (its share of the split); `jobs` `all`, `short_only` or `none`; under `ssh` and the clouds also a machine's keys |
| — starting | `start_timeout` 300; `restart_backoff` [10, 60, 300]; `restarts_per_hour` 6 |
| — the RPC host | `rpc_listen` and `rpc_host` (none; §11.4) |
| — the watchdog (start-up plan §7) | `memory_prover_kill_at` 0.90; `memory_restart_at` 0.95; `prover_executables`; `prover_memory_limit` 8 GiB; `prover_time_limit` 600 |
| `SSH_Settings` | `nodes`, each `host` and the machine's keys; `ssh_options` (none) |
| `Slurm_Settings` | `count`; `time_limit`; `partition` (Slurm's default); `srun_arguments` (none); `request_replacement_nodes` true |
| `On_Demand_Cluster_Settings` | `max_machines`; `min_machines` 1; `max_starts` 3; `margin` 180; `startup_latency` 120; `prefer` `tightest`; `major.jobs` `short_only` |
| `Cloud_Settings` | `machine_type`; `region`; `template`; `keep_stopped` false |
| `EC2_Settings` | `template_version` (the template's default) |
| `Azure_Settings` | `subscription_id`; `resource_group` |

- Times are in seconds and memory is in GiB. `time_limit` is Slurm's own
  text, given to `srun --time` as written. `restart_backoff` gives the wait
  before each restart of a place, its last value repeated; under the
  on-demand preset it is also the wait after a machine's failed start (§8.3).
- `overload` 0 and `CPU_Share(45)` let every worker run two AoA
  constructions; raising `overload` allows more.
- Keys nobody needs under a cluster are refused as unknown: a fixed preset
  has no `margin`.

### 11.3 A machine's settings

- An SSH node's entry may give the machine's keys and `ssh_options`; what it
  does not give is the top level's. `options` and `environment` merge by key,
  the entry's winning. The other keys are the whole driver's and stand at the
  top level alone.
- The top level's machine keys describe the machines the driver reaches: the
  SSH hosts, the Slurm nodes, the VMs; under `local`, the RPC host's machine.
- The `major` entry:
  - under `local` and `slurm`, `cores` and `jobs` alone: the major runs on a
    machine the top level describes, under Slurm the job's first node;
  - under `ssh` with a `host`, a node like the others;
  - under `ssh` without one, and under the clouds, it describes the RPC
    host's machine and inherits no machine key.
- `major.cores` fixes the major's cores, at least 1. The machine's other
  workers split the rest, which must give each of them a core.
- On the RPC host's machine, `isabelle` is the one TAT was started with and
  `cores_per_node` the machine's physical cores. Elsewhere both are required,
  except that a cloud answers `cores_per_node` itself. Under `slurm` and the
  clouds they are keys of the top level, required there like any other; under
  `ssh` they stand in the node's entry or at the top level.
- On the RPC host's machine the session directories, too, are the ones TAT
  was started with. The launcher resolves the base heap against them, refuses
  a session under the working directory by them and builds the heap from them
  before the file is read, and `TAT_compile` knows no others. So `directories`
  is refused as an unknown key where it could only describe that machine: at
  the top level under `local`, and in a `major` entry that describes the RPC
  host's machine. Under `ssh` and the clouds the top level's `directories` are
  the other machines'.
- A worker's options are the ones TAT was started with, then `options`, a
  value `""` dropping one, then `threads`, its cores. On another machine than
  the RPC host's, its directories are that machine's `directories` where
  given, else the ones TAT was started with.

A machine must have Isabelle with TAT's components, the base heap built, the
session directories, and a route to the RPC host. `check` finds what it can
before any machine is used (§12); a base heap that is missing or out of date
is told by the worker (start-up plan §6). TAT compares no heap and no sources
between machines.

### 11.4 Addresses

The RPC host's own listener serves its own machine (start-up plan §3.4). The
other machines are served by further listeners, opened with `Server.listen`:

- **`rpc_listen`**, `host:port`, at the top level only: the one address the
  other machines are served at, opened at step 1 unless the host already
  listens there. A firewall that opens one port needs this key alone, as in
  `rpc_listen: 0.0.0.0:27182`.
- **Without it**, a listener is opened at the routed address, on a port the
  system assigns. It is shared by the machines whose route is the same, and
  closed when none needs it. The routed address is the local address the
  kernel would use toward the machine, asked by a UDP `connect`, which sends
  nothing.
- **`rpc_host`**, on a machine or at the top level: what that machine dials,
  for an address translation in between (a container, a forwarded port). It
  never decides where the host listens, so a forwarded port needs both keys.
- **A machine without `rpc_host`** dials the listener that serves it, at the
  routed address when that listener is open on every address.

## 12. The built-in drivers

### 12.1 `Local_Driver`

The major and, with `workers_per_node` above 1, servants beside it on the RPC
host's machine. It starts them by `_start_local` and adds no check of its
own: `cores_per_node` may be more than the machine has.

### 12.2 `SSH_Driver`

- Each node is one machine, its label the host. User, port and jump hosts are
  `~/.ssh/config`'s.
- Its watchdog is started as `ssh -o BatchMode=yes <ssh_options> <host> env
  <variables> <isabelle> TAT_watchdog`, the driver's child. `BatchMode` makes
  a host that asks for a password fail instead of waiting.
- `check` runs `ssh <host> test -x <isabelle>` on every host at once, 30 s
  each, and refuses a host listed twice, the major's included.
- It never shuts a machine down.

### 12.3 `Slurm_Driver`

The start-up plan's §10.

### 12.4 `Cloud_Driver`

Every servant machine is a VM of the one `machine_type`; the major runs on the
RPC host's machine. What no cloud changes is `Cloud_Driver`'s.

- **A VM's start**: a stopped VM reused, else a new one created; its private
  address read, after every start; then its watchdog started as
  `SSH_Driver` does, with `-o StrictHostKeyChecking=no -o
  UserKnownHostsFile=/dev/null` (a new VM has a new host key) and `-o
  ConnectTimeout=5`.
- **While a VM boots**, `ssh` itself fails (exit code 255). The driver runs it
  again every 2 s, until the watchdog has been accepted or `start_timeout` has
  passed since the first; the `<reason>` is `ssh`'s last message. `Permission
  denied` is a wrong user or key, and fails the start at once.
- **Its label** is the machine's part of its place until it has an id, then
  the id (EC2) or its name (Azure).
- **Its tags**, given in the request that creates it: its machine's place,
  the template with its resolved version, and the machine type.
- **Release** stops it. A stopped VM keeps its disk warm and costs its disk
  alone. It is started again before a new one is created, when its tags say
  the configured template, version and machine type; otherwise it is deleted.
- **At the beginning**, one search by the conversation's part of the place
  finds the VMs an earlier conversation left. Those that run are stopped, and
  all of them are this conversation's from then on, among its stopped ones.
- **At the ending**, `close()` deletes every VM of the conversation, made or
  found, running or stopped. Under `keep_stopped` it stops those that run and
  deletes none. It never touches the RPC host's machine.
- **The cloud's library** is called through one helper around
  `asyncio.to_thread`. A call sends its request and returns; waiting is
  polling with `asyncio.sleep`, never the library's own waiter.
- `cores_per_node` is the cloud's answer for the machine type unless written.
- `check`: the credentials, the template, the machine type, and a request
  that only asks for permission.

Each cloud gives: create, start, stop, delete, find by tag, a VM's state and
private address, a machine type's physical cores, the permission request, and
its billing minimum.

| | EC2 | Azure |
| --- | --- | --- |
| `template` | a launch template; the call adds the machine type and the tags | a Template Spec version; TAT fills its parameters `vmName`, `vmSize`, `location`, `tags` |
| create | `RunInstances`, one VM a call, with a `ClientToken`, so that a repeated request makes no second VM | a deployment named after the VM |
| stop | `StopInstances` | deallocate; a VM only shut down stays billed |
| find | `DescribeInstances` by tag, terminated ones left out | resources of the group by tag |
| cores | `VCpuInfo.DefaultCores` | `vCPUsAvailable / vCPUsPerCore` of the size |
| permission request | `DryRun` | `Validate` at level `Provider` |
| billing minimum | 60 s | 60 s |

- The image, the login, the network and the disks are the template's. TAT
  ships an example Bicep template for Azure, whose disk and network interface
  are deleted with the VM.
- `boto3` and Azure's libraries are optional dependencies.
- Spot VMs are not supported.
- The documentation walks through making the image, the template and the
  `~/.ssh/config` pattern for each cloud, and says that a VM whose RPC host
  died stays billed until the next conversation in that working directory.

## 13. Errors

- `TAT_ClusterError`, a fifth kind in EXCEPTIONS §1: the cluster can no longer
  run the jobs. It ends the conversation and is told to the user (T2′) and in
  the stopped line (T1′).
- `Worker_Lost` and `Worker_Start_Failed` are internal: `Job._send` and
  `Worker._cancel_jobs` take the first, `Cluster_Driver` the second.
- A refused configuration is a `TAT_StartupError`.

## 14. Texts

All approved by the owner. A count of one takes the singular (`1 time`, `1
restart`, `1 servant`).

- **T1′**, the stopped line for a `TAT_ClusterError`: `TAT has stopped: the
  servants running its proofs failed; this is a critical error, and this call
  did not complete. Stop now and call TAT no more. If another agent started
  you, tell it to stop as well; otherwise tell the user that TAT has stopped.`
- **T2′**, the error's message:
  - `The proof construction on <node> was lost with its servant <n> times; TAT
    stops.`, and `The proof check of <node> …` alike;
  - `No servant is left to run <what>, and none can be started (<n> failed
    starts in the last hour); TAT stops.`, `<what>` `the construction jobs` or
    `the evaluation jobs`.
- **T4**, printed once the configuration is read: `Cluster: <cluster>,
  <summary> (<file>)`, without `, <summary>` when it is empty; `No cluster
  configured` without a file. The summaries: `local` `<n> local servants` or
  `no local servants`; `ssh` `<n> servants on <m> hosts`; `slurm` `<n>
  servants on <m> nodes, asked of Slurm`; `ec2` and `azure` `<machine_type>,
  <min> to <max> machines`.
- **T5**, a warning in the conversation's log:
  - its head: `Servant <id> on machine <machine> was lost: <reason>`,
    `<reason>` `heartbeat missed`, `connection closed` or `it could not
    reproduce the major's state`; `Servant <id> on machine <machine> did
    not connect within <start_timeout> seconds`; `Servant <id> on machine
    <machine> cannot be started: <reason>`;
  - its end:
    - while the machine's watchdog stands, `; restarting in <n> seconds`,
      under every preset and past `restarts_per_hour` too;
    - otherwise a fixed preset's `; restarting in <n> seconds` or `; not
      restarted: <n> restarts in the last hour`, and an on-demand one's
      below `min_machines`, `; replacing it in <n> seconds` or `; not
      replaced: <n> failed starts in the last hour`;
  - then ` [machines up: <labels>; starting: <labels>]`, `none` for an empty
    list, at most ten labels and `and <n> more`; not under `local`.
- **A cloud VM whose login is refused** (`Permission denied`): T5's `cannot
  be started: <ssh's message>; check ~/.ssh/config against the template's
  user and key`.
- **A slow start**, a warning when L exceeds `margin`: `Starting
  a servant (<machine_type>) takes <L> seconds. The cluster may not keep up
  with a backlog`.
- **Refusals of a file**: `TAT_CLUSTER names <path>, which does not exist`;
  `TAT cannot read the cluster configuration <path>: <reason>`, the reasons
  joined by `; `: `invalid YAML at line <l>, column <c>: <message>`, `unknown
  key <location>`, `missing key <location>`, `<location>: <message>`,
  `unknown cluster type <cluster> (known: <names>)`.
- **Refusals of a cluster**: `TAT cannot use the <cluster> cluster:
  <reason>`:
  - `No construction job can run: major.jobs is short_only but no servant
    machine can be started`;
  - `nothing could ever run: major.jobs is none and no servant can be
    started`;
  - `host <host> is listed twice`;
  - `<location> has more workers_per_node (<w>) than cores_per_node (<c>)`,
    `<location>` `the top level` where the machine has no entry;
  - `major.cores (<m>) is too high: cores_per_node is <c>, and each of the
    machine's <w> workers needs a core`;
  - `no isabelle is specified on <location>` and `no cores_per_node is
    specified on <location>`, under `ssh`;
  - `cannot load <module>: <error>`, for a `module:` and for a cloud's missing
    library;
  - `min_machines (<a>) is above max_machines (<b>)`;
  - `cannot reach <host> over ssh: <message>`;
  - `<host> has no executable <path>`;
  - `Slurm refuses: <srun's message>`; `AWS refuses: <message>`; `Azure
    refuses: <message>`.

T4 goes to the launcher over the channel (start-up plan §3.2). The waiting
line, the lost major's lines, the watchdog's two warnings and the texts of
`TAT_worker` and `TAT_watchdog` are the start-up plan's.

## 15. The log

LOGGING.md gains the category `cluster`:

| event | data |
| --- | --- |
| `configured` | the cluster, the file, the settings |
| `worker_starting` | the worker's id, its place, its machine's label, its cores |
| `worker_connected` | the id, the cores reported, the worker's own log directory |
| `worker_lost` | the id, the reason; for a failed step, the node, the operation and the answer; `message`: T5 |
| `worker_released` | the id |
| `assigned` | the job's node, the worker's id, the seconds it was queued |
| `replayed` | the worker's id, the steps, the duration |
| `scaling` | what the rule computed, when it starts or releases a machine: S, F, W, K, D, L |

- `round_trip` gains the worker's id.
- `evaluation_started`, `evaluation_reported` and `evaluation_dropped` name
  the node; the run id is `round_trip`'s and the Isabelle side's.
- A worker's own records stay on its machine (start-up plan §5.2).

## 16. Where it goes

- `isabelle_theory_agent/cluster/`: `worker.py` (`Machine`, `Worker`),
  `job_driver.py`, `settings.py`, `cluster_driver.py` (§8.3, §9),
  `on_demand.py` (§10), `local.py`, `ssh.py`, `slurm.py`, `cloud.py`,
  `ec2.py`, `azure.py`.
- `jobs.py`: `Job` and `_send`; `model.py`: §4 and `operations_before`;
  `edit.py`: an edit's copies in one round trip (§6.7); `std/`: §4's hooks,
  §6.4.
- `ML/TAT_Framework.ML`: `TAT.replay` and the table of packed functions; the
  run and its priority; `job_started`; the function that sends a report until
  it is answered; `TAT.state_copy`'s list of pairs. `Jobs.fork` and
  `TAT.replay` share the part that renders, records and reports an outcome.
  `Isabelle_Std/ML/TAT_Proof_Obligation.ML`: §6.4.
- Removed: the bound (`TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS`,
  `Forest.construction_slot`); `Evaluation_Job._start`;
  `_on_context_change`; `_Run.forks` and `forked`'s own clean-up, §6.7's
  withdrawal in their place; the three `_eval_…opr` hooks.

**Documents**: ARCHITECTURE §3.1, §3.5, §3.6, §6.2, §6.3, §9;
MODULE_STRUCTURE §2.4 to §2.6, §4.1 to §4.3, §4.6 and a new section for
`cluster/`; EVALUATOR_DESIGN §6; PLUGIN_SYSTEM §2 and §5 (the pair, the
conventions of §2, a driver of one's own); CONSTRUCT_INTERACTION §3 (without
§3.2's hook), §9; OPEN_QUESTIONS §2, which would have used it; EXCEPTIONS §1;
RENDER_BASELINES §4; LOGGING §4; CONFIGURATION; node_classes/COMMON.md §3
and §5 and every class document that names a hook; and a new CLUSTER.md for
users: the file, each cluster, the clouds' preparation, a bound on what one
RPC host serves.

## 17. Work, in order, and its tests

Each step leaves TAT working. Steps 1 and 2 need nothing of the start-up plan;
3 follows its phase A.

1. **The pair, the version, the run time** (§4). First the quick tests change
   alone: one fake table of callbacks keyed by name, in place of each test's
   own fake of `isabelle_driver.call`. Then the hooks, after which the tests
   change by renames only.
2. **One call for all of a node's proofs** (§6.4), and an edit's copies in
   one round trip (§6.7).
3. **The driver with the major alone** (§6.1 to §6.3, §6.5, §7, §8, §9):
   `Local_Driver`, the queue, the load, the run's priority, the two reports,
   the configuration's reading; the bound and `_on_context_change` go.
   - Tests: `fit`, the major's expected wait and `priority_of` on workers made
     by hand, a check whose stored time is 0 among the jobs; the
     configuration's refusals, and the table of YAML values; the fork's
     priority as Isabelle sees it.
   - Tests: a report whose first two tries fail still settles its job; one
     still being tried stops when the worker's call has ended; a run gives up
     a sending, once queued and once running, then sends another.
4. **The replay and local servants** (§5, §6.6).
   - Quick: a differential test with fake callbacks that fold what they read
     into what they write and fail on an empty slot. After each edit of a
     script, a servant is given a job: its slots equal the major's on the
     job's path, and it holds no slot the major lacks. The script: append,
     insert at the front, delete, move, amend, a failed beginning with nodes
     after it, a refused placement, a class with a slot of its own, a renamed
     `Session`, and a move that puts an import after the tree that imports
     it, the last on a fresh servant as well. An imported tree that did not
     change is not replayed.
   - Quick: a loss while the job is queued, replayed, sent, running, or
     reported with its callback not yet answered; between two works of one
     run; past `redispatch`; a late report of a lost worker.
   - Quick: a step that is refused while a second job waits for the replay
     lock: both are scheduled again, and the place serves again afterwards.
   - Quick: an edit that drops a check on a servant that never answers
     returns, and the conversation goes on when that servant is lost.
   - Quick: with `major.jobs: none` and one servant, a blocking evaluate that
     starts a check returns.
   - Isabelle: two jobs in a row on one servant, their contexts' facts
     compared with the major's; a cancel that reaches the servant; a servant
     killed in the middle of a job; a step that is refused; a `Theory`'s
     beginning that loads its imports from source inside `TAT.replay`.
5. **`SSH_Driver`**, tried on cslh19 and, where `ssh localhost` works, by a
   test.
6. **The on-demand rule** (§10) with a stand-in driver and a made-up clock:
   the cases of §10.2 and §10.4, a burst, a steady rise, the release of the
   last machine, `max_starts`, and:
   - no machine up, `min_machines` 0 and `major.jobs: none`: one check, one
     check whose stored time is 0, and 100 checks of 10 s each start exactly
     one machine and run, also when a start takes longer than the release
     time;
   - three constructions queued at once under `overload` 0.35, beside a
     machine that runs three, start one machine;
   - a start that is refused at once, alone and three together.
7. **`Slurm_Driver`**, after the start-up plan's measurements on a real
   cluster.
8. **`Cloud_Driver`**, EC2, then Azure, against stand-ins of the clouds'
   libraries; then once for real, which costs money and is asked first.

To measure when convenient: an AoA construction's share of a worker's cores,
on cslh19 (5 to 10 goals), for `CPU_Share(45)`.

**The limit of one RPC host.** AoA's Python half runs on its main thread. On
2026-10-24 ten AoA runs at once were comfortable and twenty saturated it, a
query then taking ten times as long. Most of that time fetched whole theorem
tables; reducing it is Isabelle_RPC's and Semantic_Embedding's work.

## 18. Departures from approved decisions

For the owner to know. Items 1 to 3 and 6 to 15 were decided by Fable agents
or by the review of 2026-12-23; 4 and 5 are the author's.

1. **A replayed call that is refused is the servant's loss** (§5.4), not a
   bug that ends the conversation (2026-10-27). Since then operations answer
   an interrupt or a repeated breakdown as a refusal, so a refusal on a
   servant can be a passing accident.
2. **After a loss the run goes on and its work is sent again under a new run
   id** (§6.6), in place of a new run (2026-11-01). So a report need not name
   the worker it comes from (2026-10-30), and the callback `TAT.worker_id`
   goes.
3. **No DRAINING state and no `_resume`** (2026-10-28): no built-in driver
   drains. One that wants to stops assigning to a worker and releases it once
   it is empty.
4. **The two lines of the servant's tool go** (`Serving … as servant <id>`,
   `Dismissed by the master`; 2026-10-26): its output is the watchdog's to
   read, and the conversation's log records both events.
5. **The queue is worked in a task of its own** (§9.3), not inside
   `on_job_left_worker`.
6. **What a servant must drop is worked out at each sending** (§5.2), in
   place of queueing every copy and deletion of the major on every servant
   (2026-10-30). A servant keeps the theories the major has deleted: nothing
   there can read them.
7. **A report is sent until it is answered** (§6.5), in place of ending the
   process after 300 s without an answer. The price is a thread held while a
   report is tried again.
8. **The hook `_on_context_change` goes** (§6.7; CONSTRUCT_INTERACTION §3.2).
   A later job class that is to survive a change of its context brings its
   own mechanism.
9. **A run may send several works one after another** (§6.3), where one job
   had one (2026-10-30). No shipped class does.
10. **The priority travels beside the run id** (§6.3), without the callback
    `TAT.run_job` (2026-10-30). **A check's expected duration is the stored
    time alone** (§6.1), without `timeout_scale`.
11. **TAT reads neither `RPC_Host` nor `RPC_Listen`** (§11.4; start-up plan
    §3.4), and a listening address no longer needs a dialled one (2026-10-28,
    2026-11-01). The refusal `its <key> <a> conflicts with the environment
    variable <VARIABLE>=<b>` goes.
12. **One rule starts machines for checks** (§10.2), with the one setting
    `margin`. `window`, `theta`, `max_wait_short` and `max_wait_long` go
    (2026-10-27, 2026-11-01), and a start is never taken back (2026-10-28).
    - Machines are started one at a time, the rule computed again after each,
      in place of ⌈`missing_cores` / M⌉ at once (§10.3; 2026-10-28).
    - A check on a machine does not keep it (§10.4), where every worker had to
      be idle for the whole time (2026-10-28). The price is a machine now and
      then released while the load is still rising, and started again.
    - The wait after a failed start holds for the scaling rule's starts too,
      and starts that fail together count once (§8.3), where only a
      replacement below `min_machines` waited (2026-10-28).
13. **A construction is placed whatever checks a worker has, and is forked at
    their priority** (§6.2, §9.1; 2026-10-28 had it behind every check). A
    short job that finds every worker full goes where it starts soonest.
14. **`ssh` is run again while a VM boots** (§12.4), in place of the option
    `ConnectionAttempts` (2026-11-01), which repeats only the TCP connection.
15. **`directories` is no key of the RPC host's machine** (§11.3), where it
    replaced the directories of `-d` for the worker alone, after the launcher
    had resolved and built the base heap with the others.
