# Jobs on a cluster, revision 2: the decisions since 2026-10-27

Status: the owner's decisions of 2026-10-27 to 2026-12-23, taken while
answering the adversarial review of ai-artifacts/CLUSTER_PLAN.md
(Workflow run `wf_c72361c5-73d`; the judge's report is
ai-artifacts/CLUSTER_REVIEW_JUDGEMENT_2026-10-26.md) and going through
the open list that followed. Every item is the owner's unless marked
*author's*: those the owner delegated to the author (documents, tests,
defaults, implementation details, and §7.4 "in the owner's spirit").
§10.0 lists what is still open; the rest of §10 records, item by item,
what was decided where. The framework (§10.2) and the drivers (§10.3)
are settled. Since 2026-12-23 this file is the record of the decisions
alone: the plan is CLUSTER_PLAN.md, revision 2, which holds where the two
differ (its §18).

Related plans: ai-artifacts/PROOF_TEXT_PLAN.md (the first phase; its §5,
the owner's `stored_proof` and the proof-replay refactoring across
auto_sledgehammer and Isa-Mini); an Isabelle_RPC plan to come (§8,
"Where the master listens for servants").

This file supersedes, in ai-artifacts/CLUSTER_PLAN.md:

- decision 3's wording (§1.5 here); decisions 8 and 10 whole; decision
  13's capacities (`TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS` still goes);
  decision 11's restart and refusal parts (§4–§7 here); decisions 1, 2,
  4, 5, 6, 7, 9, 12, 14, 16 stand (decision 4 without the record §2
  built on it); decision 15 stands for the defaults, the documents and
  the tests, while the placement policy and the dispatch point are now
  the drivers' (§4–§7);
- the review's Q2 (proof checks on the major or on servants): both kinds
  of job go through the driver (§4.1); a check an agent is blocked on is
  kept ahead by its urgency (§6.2) and `short_overload` (§7.2);
- §2's `Operation_Record` and the sentences built on it (§1 here);
- §3.1's `Worker`, `Replay_Step.copy` and the "same version, other name"
  and "released names" bullets (§1, §5 here; the review's A5 stands);
- §3.2's expected answers, its byte comparison and its `["differs", …]`
  answer (§1.1, §1.7 here);
- §3.3's `Placement`, its prepare and the task variable (§1.8, §4–§6
  here: the review's A2, approved);
- §4 and §5 whole (§3–§8 here);
- §6's command line and `TAT_servant_plugins` (§2 here);
- in §8, T2′'s second sentence (removed, §1.7); the wording of T2′'s
  third sentence, T4 and T5; and the two T7 sentences built on the old
  terms, `The cluster configuration names the kind <kind>, which no
  module registers` and `The cluster configuration asks for <n>
  servants, but the cluster runs at most <m>` (to be redrafted or
  dropped, §10);
- §9's records about placements and servants, §10's entries for
  `Worker_Refused`, `Servant_Start_Failed`, `Cluster` and
  `TAT_servant_plugins`, and §11's cases for differing answers,
  refusals, the suffix rule, the fake `Cluster`, `Local_Cluster` and
  `from_settings`: rewritten with CLUSTER_PLAN.md (*author's*).

- decision 4's rename of `isabelle_driver.call` to `_call` (§1.8: the
  name stays, the review's A20); the compile's "runs nothing in
  Isabelle" (PROOF_TEXT_PLAN.md §5, item 6: revoked).
- decision 16's `TAT_SERVANT_LAUNCH` and the launch id throughout: the
  worker id, which the master gives a worker when it connects, and
  `TAT_WORKER_PLACE`, the place a worker presents (§5.3; the owner,
  2026-10-30 and 31).

CLUSTER_PLAN.md is rewritten from this file and the review's A1–A20
(revision 2, 2026-12-23); the sections named above are its revision 1's.

## Trust: rules on plugins and drivers are conventions (the owner)

Everything that runs inside TAT is trusted: the node classes, their job
classes, every plugin, every driver. This is not a security setting.
Every rule this plan, CLUSTER_PLAN.md or the documents place on such code
is a **convention**, written down and checked against each plugin or
driver once it is written; nothing enforces it at run time, and no shape
is chosen to make a convention impossible to break. Among them:

- decision 3: a node class or a job class does not act on which Isabelle
  instance runs its calls or its jobs, although `Job.worker` (§6.3) is
  there to read;
- decision 5 and §1.4: an evaluation callback calls no remote procedure
  and has no effect beyond the slot table, the theory table and the
  loader's cache; `operation_call` reads only what invalidates its
  operation;
- a driver, `Machine` or `Worker` subclass that extends `__init__` calls
  `super().__init__`; a driver keeps to its hooks' contracts (§4.3).

**For every review of this work:** that trusted code *could* break a
convention — read an attribute it should not use, call what it should
not call — is neither a design conflict nor a finding (the owner,
2026-10-27; for this plan and the documents, not as a memory, the owner
2026-10-29). Such a finding is thrown out; it is not to
be raised with the owner, and no design change, runtime check, guard or
narrowed interface is to be proposed for it. A finding stands only when
code that keeps every convention still goes wrong.

**The cluster's network is trusted too** (the owner, 2026-10-28): the
whole system runs inside an internal network, and everything in the
cluster is trusted. The master's RPC host listens for servants with no
credential, password or encryption; anything that reaches its port may
call its procedures. That another machine on the network could connect,
call a procedure or read the traffic is not a finding either, and no
authentication is to be proposed for it.

## 1. Replay (review Q1)

### 1.1 The version

Every operation of a node carries a `Version` (`int`) beside its status.
`_written` — the one tail of the three status setters `_set_status`,
`_set_beginning`, `_set_ending` (model.py), shared by every node class —
adds one at every write that passes the setters' guard `_unchanged`: a
run's write (`Ready` over `Ready` included) and an invalidation. A
repeated `not_evaluated` marking writes nothing and adds nothing. The
version lives in memory only and is not stored.

Nothing else is kept for the replay: no call, no answer, no record.
`Operation_Record` (`call`, `answer`, `accepted`, `result_slot`) goes, and
no answer is ever compared.

### 1.2 The call is asked at plan time

For each operation a plan replays as a call, the plan calls the node
class's `operation_call(name)` then and there. The call names the
operation's slots as they stand, so a result an edit moved into another
slot (insert, delete, move: ARCHITECTURE §3.4's one copy) is replayed
into the slot that holds it now. The plan is one synchronous stretch
(the review's A1).

### 1.3 The step each operation contributes, read from the statuses

| the operation's status | the replay step |
| --- | --- |
| `Ready`, the class declares a call | the call (§1.2) |
| `Ready`, the class declares no call (`Text`, `Section`'s beginning, `StdBlock`'s default ending, `Lifting_Closing`'s ending with no setup) | copy the operation's input slot into its resulting slot |
| a leaf's operation or an ending, `CannotEvaluate` (the hook's refusal, the placement check's, the field check's) | the same copy; the callback is never called |
| a beginning, `CannotEvaluate` | nothing; the block's children are `not_evaluated` and skipped |
| an ending `Ready` while its beginning is `CannotEvaluate` | copy the block's input slot (`state`) into the block's resulting slot |

This is what the walk wrote (model.py, `Leaf._evaluate`,
`StdBlock._evaluate`), so the kind of write needs no record. A failed
operation's callback also empties its goal slot on the major; the replay
does not, which is harmless: no job reads the goal of a node whose
operation failed, and the replayed call of a later success writes it.

### 1.4 The contract on `operation_call`

Beside decision 5, in PLUGIN_SYSTEM: *`operation_call` reads only what
invalidates the operation when it changes: the node's authored fields,
the slots, and what `operation_answer` recorded — from an earlier
operation, or, under COMMON.md §5's recorded-choice convention, from this
operation's own last run. It reads no job's state, no check, nothing of an
agent's.*

Verified 2026-10-27 on every hook:

| operation | its call reads |
| --- | --- |
| `Theory`'s beginning | the header's fields, the session's name, the theory's folder, the slots |
| `Theory`'s and `Locale`'s endings | the slots |
| `Theorem`, `Datatype`, `Record`, `QuotientType` | fields, slots |
| `Locale`'s and `LiftingContext`'s beginnings | fields, slots |
| `LiftingContext`'s ending | `opened`, recorded by its beginning |
| `Typedef`'s and `QuotientType`'s endings (`Lifting_Closing`) | `lifting`, recorded by the beginning |
| `Define`, `LiftDefinition`, `Typedef` | fields, slots, their own recorded choice (`form`, `with_code_dt`, `lifting`); read in ML: `TAT_Define.run`, `TAT_Proof_Obligation.decide`, `TAT_Typedef.after_admission` run the recorded choice alone and decide under `None`, ending in the same command |
| `Section`, `Text` | no call |

`Theory`'s beginning's `make_session_folder`, its one effect outside ML,
goes with PROOF_TEXT_PLAN.md.

### 1.5 Decision 3, reworded

*One forest. A **worker** is one Isabelle instance in the Python process's
view; the major is one. A servant holds states, never opinions:
it reproduces what the major's statuses say happened, up to and including
the job's operation, by replaying the ML calls the node classes declare
for those operations as the forest stands — never by running an
evaluation hook. The node classes cannot choose or learn which Isabelle
instance runs their calls or their jobs.*

### 1.6 The replay's one assertion (the owner, 2026-10-27)

Each call step carries the operation's resulting slot, which the
framework knows from the forest (the step's format is `TAT.replay`'s,
not the callback's). `TAT.replay` asserts that the call wrote that
slot; one that did not is a `Bug`, the contract of §1.4 broken.

Beside call and copy steps, a batch carries the table operations the
major made outside an operation (the review's A5; §5.4): `delete` (slot
names) and `theory_delete` (theory names), applied by the existing
`Slots.delete` and `Theories.delete` as a copy is by `Slots.copy`; all
three are total, a missing name being no error (*author's*, 2026-10-30).

### 1.7 What goes with it

- `Worker_Refused` and every path built on it (the review's A7 refusal
  part, Q6(i)).
- T2′'s second sentence, `… could not be reproduced on <n> servants …`.
- A servant whose environment differs from the master's is the driver's
  matter (§4.4), not the replay's.

### 1.8 Where the replay is done (the review's A2; the owner, 2026-10-29)

Replaces the approved design's `Placement.prepare` (one replay before
`_run`), its version check, and the task variable naming the Isabelle a
task talks to.

- **At the door.** A job's work reaches ML through one door:
  `Construction_Job.forked` (`@final`) for a construction, the job's
  start for an evaluation job. It calls `job.worker._run_job` (§5.4),
  which, on a servant, each time:
  1. takes that worker's replay lock (one per worker: one replay at a
     time on a servant). No step of the door takes the forest lock (the
     review's A1; the second review's B1, approved by the owner,
     2026-10-29);
  2. plans, in one synchronous stretch (§1.2): compares the versions the
     worker's slots hold with the major's, giving the steps it lacks;
     queues them behind the table operations already queued for that
     worker (the review's A5), and sends the queue as one `TAT.replay`;
     then plans again — the forest may have changed meanwhile — until a
     plan leaves the queue empty (a plan with nothing to do costs no
     round trip);
  3. sends the job's work on that worker's connection, then releases the
     replay lock.
  On the major the door works as today. An evaluation job's door runs in
  the job's own task, spawned through the ending (the review's A6: the
  job keeps its task), and is never awaited inside the walk: a
  `blocking` walk holds the forest lock while it waits for its checks
  (model.py, `Forest._run`). A test: under `Local_Driver` with one
  servant and `major_cores: 0`, a `blocking` evaluate that starts a
  check returns.
- **One callback per job** (the owner, 2026-10-30): a job corresponds to
  one callback call, so its work passes the door once. Every message of
  that call carries one id, the run's, minted at each start (the owner,
  2026-10-30): a construction job on a node is started again with a new
  `_Run` (jobs.py, `Construction_Job.start`), which takes a new id; an
  evaluation job is made anew at each start and is its own one run. A
  job has no id of its own: its node names it (the owner, 2026-10-30).
  Reports name their sender (§6.5). `Define`'s construction, which
  called `TAT.Proof_Obligation.construct` once per open obligation
  (define.py, `Define_Proof_Job._run`; DEFINE.md §7), makes one call
  (the owner, 2026-10-30): `construct` takes a list of (slot, setup) in
  command order, one item for `Theorem` and `Typedef`; one Future task
  calls AoA on each in turn, each under its own setup as before, and
  stops at the first failure; the report is either one proof per item,
  in order, or the failed item's index with its message and kind, from
  which Python records `failed_obligation`. Each obligation keeps its own
  AoA call; only the callback calls go from one per obligation to one.
  This is generalised into `Proof_Job` and `Proof_Check` themselves (the
  owner, 2026-10-30, at the Inductive session's proposal), every class
  with proof obligations taking one path that differs only in the list's
  length: a hook of `With_Proof_Obligations` answers the open
  obligations in order — each its key and what the callback needs — and
  whether an evaluation has gone through; `Proof_Job` sends the list and
  records the failed index as `failed_obligation`, `Proof_Check` replays
  the list, and the stale failure block (DEFINE.md §7) is the base's;
  `Proof_Obligation` answers one item, its `goal_state`;
  `Define_Proof_Job` and `Define_Proof_Check` go. The hook assumes no
  item is a slot: a class may name its own callback and arguments
  (`Inductive`'s monotonicity lemmas, which hold no slot each:
  ai-artifacts/MONOS_PLAN.md), the list, the failed index and the stale
  block staying shared. With the Inductive session (2026-10-30,
  *author's*; MONOS_PLAN.md rev 3 §4.1, §8a): `Proof_Job._check` is
  `owes_proof()` and today's condition, `Define_Proof_Job._check` going;
  `_unfinished` moves onto `With_Proof_Obligations` as
  `super()._unfinished() if self.owes_proof() else None`, `Define`'s
  override going (both in `monos`'s commit 1);
  every run sets `failed_obligation` from its own report — the indexed
  item on an indexed failure, `None` on success and on a failure naming
  no item (an engine error, a proper interrupt); the ML construction and
  check loops, their report packer and `constructions_from_wire` come
  from `monos`'s commits and are taken over here.
- **Why.** A class may override `_on_context_change` to carry on after
  its context changes (jobs.py; PLUGIN_SYSTEM.md). On the major its next
  work reads the major's slots, the current ones; on a servant replayed
  once before `_run`, it would read the old copy, or the version check
  would end the conversation — the class could tell where it runs,
  against decision 3. Replayed at every door, a servant's slots are
  current whenever work is sent, as the major's are.
- **Cancellation is unchanged.** A change to an operation a job depends
  on cancels the job when the status is written (§6.4); the door's loop
  stops with the job's task. A batch already sent runs to its end, the
  replay lock released when it ends, so the worker's record of what its
  slots hold stays true (the review's A3, the author's). Between the
  last plan and the send, a change is met as on the major: the work
  uses what its callback read, and the cancellation does the rest.
- **Routing.** No task variable: every send to a servant names its
  worker, through the connection-level `_call`; the conversation-level
  call reaches the major. A context variable is inherited by every task
  a run spawns — cancels, settlements — which would have sent them to the
  servant.
- **The framework's alone** (decision 4; the review's A20, the owner,
  2026-10-29): plugins make no ML call of their own, since one would miss
  this routing and reach the major. `isabelle_driver.call` keeps its
  name — the approved rename to `_call` would clash with the
  connection-level `_call` — and a test (test code, not run in
  production) fails when a node class or a job class under
  `isabelle_theory_agent/std/` calls it. A convention, as the "Trust"
  section says: nothing stops a plugin at run time. *Relaxed for a
  plugin's tools* (*author's*, the owner told, 2026-12-23): a tool that
  reads at a location (`concept_rules`, `concept_syntax`) runs for the
  agent, not for a job, so it calls `isabelle_driver.call` itself, always
  on the major.

## 2. The servant's command line (review Q3, option (a))

- `isabelle TAT_servant [-l BASE] [-d DIR]... [-o OPTION]... [-P THEORY]...`:
  no `WORKING_DIRECTORY` operand, no remote procedure
  `TAT_servant_plugins`, no table of conversations by working directory.
  The master finds the worker, and through it the conversation, by the
  worker's place in `TAT_WORKER_PLACE` (§5.3). T6 keeps its approved wording;
  the working directory it names arrives from the master once connected.
- `Job_Driver._servant_command(isabelle, threads=None, directories=None,
  options={})` answers the whole command, `[isabelle, "TAT_servant", …]`
  (a step of `_servant_launch`, which drivers call, §4.3):
  - `-l` and `-P` as the master was started;
  - `-d`: `directories` when given (the paths on the driver's machines),
    the master's otherwise;
  - `-o`: every option the master was started with, as given, then
    `options`, which therefore override; `threads=n` is applied after
    `options`, so it always wins (the worker's cores, §5.1); an option whose value in `options` is `""`
    is dropped, the machine then using Isabelle's default (a string
    option whose default is not empty can therefore not be set to `""`).
  No list of machine-dependent options is kept: Isabelle declares 426
  options here (`threads`, `process_policy`, `kodkod_max_threads`,
  `timeout_scale`, `threads_stack_limit` among the machine-dependent
  ones), components declare more, and a forgotten override only costs
  speed, where a dropped option could change what Isabelle computes.
- The servant's texts are approved: §10.1, items 1–4.

## 3. The start of a conversation

The Python side's steps (`launch_TAT`, toplevel.py), the two new ones
marked:

1. **The configuration read and checked** (new; in place of the parse of
   `TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS`): §8's resolution and parse,
   then `await cls.check(settings)` (§4.3). Nothing is touched yet; a
   refusal is a `TAT_StartupError` the launcher prints, exit 2. A
   `check` refusal reads `TAT cannot use the <cluster> cluster:
   <reason>`, `<cluster>` the type's name (§8): approved as `… the <kind>
   cluster …`, the placeholder following the owner's rename of `kind` to
   `cluster`.
2. The working directory's lock.
3. The log directory and the `Log`.
4. The ending object.
5. The `Conversation`; the driver constructed, `cls(settings,
   conversation)`.
6. The store opened.
7. The plugins' Python packages loaded.
8. The forest loaded.
9. The port bound, the MCP server built, the client's files written.
10. The server accepting; the port announced in the lock.
11. **Provisioning** (new): `await driver.provision()`; it starts what
    the driver wants running from the start and does not wait for
    connections.
12. `TAT.serving` to the launcher, which then starts the client.
13. Serving until the ending (the second review's A5, the owner,
    2026-10-30). Once the ending is entered, the framework calls no
    driver hook but `close()`: it drops the jobs without telling the
    driver, marks every worker RELEASED, dismisses every servant, then
    awaits `driver.close()` under one time bound (a cloud driver's
    stops or deletes every servant VM it made — deletes unless
    `keep_stopped` —, sending its requests without waiting for them to
    complete; no driver touches the master's machine). The ending runs
    under the RPC host the Isabelle process starts too: that host, when
    its lifeline drops, lets its open connections unwind within about
    30 s before it exits (the Isabelle_RPC plan, §10.0 item 4), so
    MODULE_STRUCTURE's "no ending runs" goes, and the working
    directory's lock is held up to that bound after Isabelle ends.

## 4. The driver framework

### 4.1 The division of labour (the owner)

The framework runs jobs: several jobs at once on one worker, each
worker's communication with its Isabelle (the replay at each door a
job's work goes through, §1.8; the
routing of a job's calls and cancels, heartbeats, noticing a lost
connection), and the jobs' execution and management (re-dispatch after a
loss, the bound on it, the ending). A driver decides exactly three
things: which workers to start, which to release, and which worker each
job goes to. Every job goes through the driver, construction jobs and
evaluation jobs alike. Isabelle/ML's own scheduling of Future tasks inside one
worker is left as it is.

### 4.2 The classes

```
Job_Driver(ABC)                     the barest base: the framework's services, abstract hooks
└── Cluster_Driver(ABC)             the waiting queue and fitting by load (§7.1–§7.3, §7.5); the start
    │                               and restart of workers (§4.5); matching Cluster_Settings
    ├── Fixed_Cluster_Driver(ABC)   a preset: a fixed set of servants
    │   ├── Local_Driver            the default: the major alone unless configured; cluster = "local"
    │   ├── SSH_Driver
    │   └── Slurm_Driver
    └── On_Demand_Cluster_Driver(ABC)  a preset: servants started on demand; the scaling rule (§7.4, §7.4a)
        └── Cloud_Driver(ABC)       cloud VMs: stopped ones reused, tags, servants started over SSH (the owner)
            ├── EC2_Driver          AWS
            └── Azure_Driver        Azure, in the first version (the owner)
```

`Cluster_Driver` holds both the queue with its fitting and the start of
workers (the owner, 2026-12-23): every driver starts at least the major,
and the two depend on each other, `fit` reading `major.jobs`, a machine's
key, and T2′ and the check for a job that could never run reading the
queue and the starts together. A user who wants another placement
overrides `fit`, `priority_of` or `capacity`.

The owner named and approved the two presets and their contents (the
fixed one: a servant per target started at provisioning, jobs placed by
`fit`, a lost servant restarted under a backoff and an hourly cap; the
on-demand one: a servant started for a shortage, an idle one released).
Which preset each built-in derives from is the *author's* placement. A
user's driver derives from any of them. Plugins and drivers are trusted:
a subclass that extends `__init__` calls `super().__init__`.

### 4.3 `Job_Driver`

```python
class Settings(BaseModel):
    """The base of every settings type, nested ones included (the owner, 2026-10-27):
    pydantic validates the YAML tree directly, strictly, refusing extra keys."""
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

class Job_Driver_Settings(Settings):
    redispatch: int = 8          # times a job may lose its worker before the conversation ends
    heartbeat_interval: float = 300   # decision 9
    heartbeat_timeout: float = ...    # an unanswered heartbeat after this is a loss (author's default)

S = TypeVar("S", bound=Job_Driver_Settings)

class Job_Driver(ABC, Generic[S]):
    cluster: ClassVar[str]       # the type's name in the configuration (§8)
    settings: S                  # the configuration, parsed (§8)

    def __init__(self, settings: S, conversation: Conversation) -> None: ...

    # read-only views (the owner, 2026-10-28): `Machine.__init__` and `Worker.__init__` alone
    # register; live, so a loop that may register copies first
    @property
    def machines(self) -> Sequence[Machine]: ...   # the master's and every machine the driver made
    @property
    def workers(self) -> Sequence[Worker]: ...     # the major and every worker the driver made,
                                                    # released and lost ones included
    @property
    def major(self) -> Worker: ...                 # on the master's machine (§5.1); read-only (the owner)

    # hooks: called by the framework
    @classmethod
    async def check(cls, settings: S) -> None: ...          # start step 1; nothing by default
    async def provision(self) -> None: ...                   # start step 11; nothing by default
    @abstractmethod
    def schedule(self, job: Job) -> Worker | None:
        """A job wants to run. Answer the worker it runs on now; or None: the driver
        keeps the job and assigns it later with _assign — never both. Synchronous:
        it never waits. TAT_ClusterError when no worker can ever be provided."""
    @abstractmethod
    def on_job_withdrawn(self, job: Job) -> None: ...       # a job the driver keeps was cancelled
    def on_job_left_worker(self, job: Job, worker: Worker) -> None: ...
    def on_worker_connected(self, worker: Worker) -> None: ...
    def on_worker_lost(self, worker: Worker, reason: Loss) -> str: ...   # T5's tail; "" by default (§4.5)
    def on_worker_released(self, worker: Worker) -> None: ...
    async def close(self) -> None: ...                       # the ending: release what the driver holds
    def summary(self) -> str: ...                           # a phrase for T4 at the start; "" by default
                                                            # (the owner, 2026-10-29; §10.1 item 6)

    # services: called by subclasses, never overridden
    @final
    def _assign(self, job: Job, worker: Worker) -> None: ...
    @final
    def _release(self, worker: Worker) -> None: ...         # §5.2
    @final
    def _resume(self, worker: Worker) -> None: ...          # §5.2
    @final
    def _lost(self, worker: Worker, reason: Loss) -> None: ...
        # STARTING, CONNECTED or DRAINING → LOST (§5.2): its jobs re-scheduled, then
        # T5 written — the head from `reason`, the tail on_worker_lost answers, the
        # machines in brackets (§4.5; the second review's A6, the owner, 2026-10-30)
    @final
    def _spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]: ...
        # a task of the driver's own (approved 2026-10-28; its implementation the author's):
        # run through `Ending.spawn`, so cancelled when the ending is entered, before close();
        # an exception escaping it ends the conversation; the driver may cancel the task it gets
    @final
    def _replay_cost(self, job: Job, worker: Worker) -> float: ...
        # seconds before the job could start running there, a replay already under way on
        # that worker included: one worker replays one batch at a time (the owner, 2026-10-28)
    @final
    def _servant_launch(self, worker: Worker, servant: Machine_Settings,
                        toward: str) -> tuple[list[str], dict[str, str]]: ...
        # what starts `worker`'s servant, asked as the driver starts it (the second review's
        # A7, the owner, 2026-10-30): the command, through _servant_command with `threads`
        # the worker's cores, and the variables to add — `servant.environment`,
        # TAT_WORKER_PLACE (the worker's place, §5.3), and RPC_Host:
        # `servant.rpc_host` where written, else _rpc_address_for(toward)
    @final
    def _servant_command(self, isabelle: str, threads: int | None = None,
                         directories: Sequence[str] | None = None,
                         options: Mapping[str, str] = {}) -> list[str]: ...   # §2; _servant_launch's step
    @final
    def _rpc_address_for(self, host: str) -> str: ...
        # the master's address on the route toward host, a listener opened there if none;
        # what a servant on that host dials (§8, "Where the master listens"); named by the owner;
        # _servant_launch's step
```

- A servant's address is known only when it starts — a cloud VM's once
  it is up, a Slurm node once allocated — so its launch is put together
  then, from `toward`, an address of the servant's machine the driver
  gives: SSH, the `hostname` `ssh -G <host>` prints (an `~/.ssh/config`
  alias resolves no other way); a cloud, the VM's private address, read
  after the start; Slurm, the first node `sinfo -h -p <partition> -o %n`
  lists, resolved in `check`; `Local_Driver`, 127.0.0.1.
  `Machine_Settings` is a machine's settings resolved from its entry and
  the top level (§8). A listener opened for a route is closed once no
  worker it served remains. A host behind a jump host is not refused:
  its failed start says so, and `rpc_host` or `RPC_Listen` covers it.

- Naming: a service is `_`-prefixed and `@final`; a hook is public.
- The settings type is declared once, as the generic argument of the
  class a driver derives from (`class EC2_Driver(Cloud_Driver[EC2_Settings])`);
  the base reads it from there at class definition and validates the
  configuration into it. Every driver's settings type derives from
  `Job_Driver_Settings`, and every nested one (an SSH node, a Slurm group)
  from `Settings`: a convention for driver authors. TAT requires
  Python ≥ 3.11, hence `typing.Generic`.
- `schedule` and the event hooks are synchronous and never wait; what
  must await (starting a machine, a timer) goes to `_spawn`.
- The framework calls `schedule` when a job's run wants a worker, and
  again for each job of a lost worker. `on_job_withdrawn` is abstract: a
  driver that keeps jobs and ignored it would keep cancelled jobs in its
  queue, assign them later, and could start machines for them.
- `on_worker_lost` follows the framework's re-scheduling of that
  worker's jobs; a driver's own `_release` raises no `on_worker_lost`.
  `Loss` is one of: the connection closed, a heartbeat missed (both the
  framework's), not connected within `start_timeout`, a start that
  failed with the platform's message (both `Cluster_Driver`'s, §4.5).

### 4.4 The servant's environment

A servant a driver starts runs the master's Isabelle, base heap and
directories (the owner: the driver's matter, not the framework's). A
driver whose machines guarantee it by construction (one machine; a
shared file system) checks nothing. One that cannot checks by its own
means, in `check`, before any machine exists: the SSH driver's
`ssh <host> test -x <isabelle>`, Slurm's `srun --test-only`, a cloud's
template and permission dry run (§10.3).

**No heap is compared** (the owner, 2026-10-29). A servant reports no
heap digest, and the framework compares nothing. A heap digest is the
SHA1 `isabelle build` appends to the heap file
(src/Pure/Build/build_job.scala, `ML_Heap.write_file_digest`): equal
digests mean the very same file, so a cluster whose nodes each built
their heaps from the same sources could be refused if Poly/ML's heaps
are not reproduced byte for byte — a check that may reject sound
clusters is not worth having. The servant still checks that its own
base heap is built and up to date (the review's A17; §10.1 item 4).

### 4.5 `Cluster_Driver` (the second review's A6, the owner, 2026-10-30)

The class matching `Cluster_Settings` (§8): what the fixed and the
on-demand presets share, owning the keys that have no other home. This
section is its half that starts workers; the queue and the fitting are
§7's.

```python
CS = TypeVar("CS", bound=Cluster_Settings)

class Cluster_Driver(Job_Driver[CS]):
    @abstractmethod
    async def start_servants(self, machine: Machine, workers: Sequence[Worker]) -> None:
        """Start these workers' servants on `machine` — an `ssh` each, one Slurm job,
        one VM — and return once they are launched (a Slurm job RUNNING, a VM up);
        raise Servant_Start_Failed(<the platform's message>) when they cannot be."""
    # services, @final: a machine's start, start_servants run through _spawn and then
    # the start_timeout watch; the restart backoff and the hourly cap; the workers' places;
    # each machine's settings resolved from its entry and the top level; T2′'s
    # "none can be started"
```

- A start is per machine, not per worker: one Slurm job or one VM
  serves several workers. `start_timeout` counts from `start_servants`'
  return, so a Slurm job waiting in the queue is not a failed start.
- A failed start and a loss take one path, `_lost` (§4.3): a start that
  raised, or a servant not connected within `start_timeout`, moves its
  workers from STARTING to LOST. The preset's `on_worker_lost` decides
  the restart and answers T5's tail: the fixed preset restarts under
  the backoff and the hourly cap, the on-demand one replaces a lost
  servant below `min_machines`; both through this class's bookkeeping.
- T5's `reported gone by the cluster` goes: no built-in driver learns
  of a loss sooner than the connection or the heartbeat (§10.1 item 7).

## 5. Machines and workers

### 5.1 `Machine` and `Worker`

Approved by the owner on 2026-10-28, and revised the same day: a
worker's cores are its own, exclusively, and room is counted per worker
(§7.2). A machine is a computer some workers run on: the unit a driver
starts, stops and pays for, and that `min_machines` and `max_machines`
count. One `Machine` class and one `Worker` class serve the master and
the servants; a driver may derive its own of either, adding what it
needs (a host, an instance id, an instance type), and a subclass
extending `__init__` calls `super().__init__`.

```python
class Machine:
    """A computer workers run on: the master's, or one a driver obtained."""
    def __init__(self, driver: Job_Driver) -> None:
        """Registers the machine with the driver."""
    driver: Job_Driver
    label: str                                      # the driver's short name for it, in T5 (§10.1 item 7)
    @property
    def workers(self) -> Sequence[Worker]: ...      # every worker started on it, in order;
                                                    # a read-only view, like Job_Driver.workers (the owner)
    @property
    def cores(self) -> int: ...                     # the sum of its STARTING, CONNECTED and DRAINING
                                                    # workers' cores, derived, never stored (the owner)

class Worker:
    """An Isabelle instance that runs jobs: the major, or one a driver started."""
    def __init__(self, machine: Machine, cores: int) -> None:
        """Registers a new worker on `machine`: a servant STARTING, its worker id minted;
        the major, made by the framework alone, CONNECTED, its id 0 (§5.3). `cores`: the cores it holds exclusively, its Isabelle's `threads`;
        replaced by the count the servant reports when it connects."""
    id: int                             # the worker id (§5.3): 0 for the major, from 1 for servants
    machine: Machine
    state: Worker_State
    cores: int
    @property
    def jobs(self) -> frozenset[Job]: ...   # a copy at each read: safe across an await

    # the framework's own (§5.4): `_`-prefixed and @final; drivers neither override nor call them
    _connection: Connection | None      # a servant's from launch_TAT_servant; the major's, launch_TAT's
    _holds: dict[str, tuple[Operation, Version]]   # a servant's: what each slot holds once every
                                                   # queued step is applied (the review's A5)
    _pending: list[Replay_Step]         # queued for the head of the next TAT.replay, already in _holds
    _replay_lock: asyncio.Lock          # one batch at a time on this worker (the review's A3)

    @final
    async def _call(self, name: str, args: Any) -> Any:
        """One round trip on this worker's connection, logged in its conversation with this
        worker's id. On a servant, the connection ending is its loss (`connection closed`),
        raised as Worker_Lost; on the major, as today."""
    @final
    async def _run_job(self, job: Job, id: int, name: str, args: Any) -> None:
        """The work of `job`'s run `id`, sent to this worker, `job.worker`: under
        `_replay_lock`, plan for `job`, `_queue` the plan's steps, send `_pending` as one
        TAT.replay and await its batch, until a plan queues nothing; then
        TAT.run_job(name, packed (args, id), id, job.urgency - 10). Nothing to replay on
        the major."""
    @final
    async def _cancel_jobs(self, ids: list[int]) -> None:
        """TAT.job_cancel(ids) on this worker, `cancel_sent` recorded with its id; nothing
        once it holds no connection (lost or released: its runs ended with it)."""
    @final
    async def _hold_connection(self, connection: Connection, cores: int) -> None:
        """launch_TAT_servant's body, for as long as this servant serves: `connection` kept,
        `cores` taken, CONNECTED, `on_worker_connected`; then every `heartbeat_interval`
        Isabelle_RPC's own callback `isabelle_heartbeat`, unanswered within
        `heartbeat_timeout` a loss (`heartbeat missed`). Returns when the worker is released
        (the servant dismissed, exit 0); the connection ending first is a loss (`connection
        closed`), the RPC host then cancelling this call."""
    @final
    def _queue(self, step: Replay_Step) -> None:
        """Synchronous. On a CONNECTED or DRAINING servant, `step` appended to `_pending` and
        applied to `_holds`; on the major, and on a worker in any other state, nothing."""
```

- **Exclusive cores** (the owner, 2026-10-28): the cores a worker holds
  are its own. This is TAT's accounting, not the operating system's
  binding: the driver starts each worker with `threads` equal to its
  cores, and the workers of one machine hold together no more than the
  machine has. CPU spent outside Isabelle's threads (AoA's external
  provers) is what a job's `CPU_Share` estimates (§6.1).
- **Splitting a machine** (the owner, 2026-10-28). A configuration giving
  a machine `cores_per_node` and `workers_per_node` (the keys' names in
  every driver, the owner 2026-10-29: SSH per host, Slurm per group, EC2
  per instance) splits the cores as evenly as possible: each worker gets
  ⌊cores / workers⌋, and the first `cores mod workers` of them one more
  — 30 cores among 4 workers are 8, 8, 7, 7. Workers of one machine may
  thus differ by a core; nothing assumes them equal. `check` refuses more
  `workers_per_node` than `cores_per_node`.
- The driver makes its machines and the workers on them, declaring each
  worker's cores; the servant reports its `threads` when it connects, and
  the report replaces the declared figure (*author's*: a cgroup's limit
  can make them differ). The framework makes the master's machine and the
  major on it, the major's cores being `major_cores` as §7.2 caps it. A
  `Local_Driver`'s servants are workers on the master's machine, each
  with cores of its own.
- Isabelle counts physical cores (`num_processors` prefers
  `Thread.numPhysicalProcessors`), and without a `threads` option uses
  min(physical cores, 8) threads (src/Pure/Concurrent/multithreading.ML,
  lines 27–42). `_servant_launch` passes the worker's cores as `threads`.

The driver starts the servant with what `_servant_launch` answers as it
starts it (§4.3): the command, and the variables to add to its own —
`TAT_WORKER_PLACE`, and `RPC_Host`, the master's address on the route
toward the servant's machine, a listener opened there if none (§8,
"Where the master listens for servants"), or that machine's `rpc_host`
where one is written. `Worker.environment` is gone (the second review's
A7, the owner, 2026-10-30).

### 5.2 States

| from | to | by |
| --- | --- | --- |
| STARTING | CONNECTED | the servant connected with its worker id; then `on_worker_connected` |
| STARTING | RELEASED | `_release`; a later connection is dismissed (T6's `Dismissed by the master`) |
| STARTING | LOST | `_lost`: its start raised, or it did not connect within `start_timeout` (§4.5); then `on_worker_lost` |
| CONNECTED | RELEASED | `_release` with no job on it |
| CONNECTED | DRAINING | `_release` with jobs on it: no new job; it ends when its last job leaves |
| DRAINING | RELEASED | its last job left |
| DRAINING | CONNECTED | `_resume` |
| CONNECTED, DRAINING | LOST | the connection ended or a heartbeat went unanswered; each of its jobs re-scheduled, one failure counted on each; then `on_worker_lost` |

- `on_worker_released` is called when a worker reaches RELEASED, at once
  for one released while STARTING or idle; when no worker of its machine
  is STARTING, CONNECTED or DRAINING any more, the driver does there
  what releasing a machine means for it: an SSH host, nothing (never
  shut down); a Slurm job ends with its servants; a cloud VM is stopped,
  and deleted at the ending unless `keep_stopped` (§10.3).
- STARTING becomes LOST when its start fails — the start raised, or the
  servant did not connect within `start_timeout` — through `_lost`, the
  one path of failed starts and losses (§4.5).
- The major is always CONNECTED; when its Isabelle goes, the conversation
  ends, as today.
- Releasing never abandons a job; a job is lost only with its worker.
- At the ending the jobs are dropped and every worker is marked
  RELEASED with no hook called; then `close()` alone (§3, step 13: a
  task `_spawn` started would be cancelled by the ending, and a job
  leaving would schedule anew and could start a machine).

### 5.3 The worker id and the worker's place

Two things identify a worker (the owner, 2026-10-31):

- **The worker's place**: which conversation, which machine, which of
  its workers — e.g. `tat-3f2a9c/cn05/1`, the conversation's part
  derived from the master's host and the working directory, then the
  machine's label and the worker's index. It never changes: a servant
  the watchdog starts again (§10.0 item 7) holds the same place. It is
  the variable `TAT_WORKER_PLACE` every process the watchdog starts
  inherits, by which the watchdog finds the provers and leftovers are
  found (item 23), and what an Isabelle presents in
  `launch_TAT_servant`, with the number of cores it can use.
- **The worker id**, `Worker.id`: which life — 0 for the major (the
  owner, 2026-10-30), for a servant an integer counted from 1 within
  the process (the owner, 2026-10-29), never used again. A servant
  started again is a new worker with a new id (§5.2: nothing leaves
  RELEASED or LOST). `Worker.__init__` mints it: when the master asks
  for a start, the worker is made STARTING then; when a place the
  watchdog restarted connects with no worker STARTING there, the master
  makes a new worker for that place then. The master answers the id in
  `launch_TAT_servant`'s handshake; the texts name a servant by it (T5,
  T6), and reports carry it (§6.5).

A process-wide table maps places to the conversations awaiting them
(one process may host several conversations, ARCHITECTURE §9). A place
no conversation awaits — a servant that arrived after its conversation
ended or released its machine — is refused: the servant writes a line
to its log and exits 2, and its watchdog stops (the owner, 2026-10-31,
leaving the words to the author; formerly §10.1 item 3's T7). The driver
never handles the id.

### 5.4 What is sent to one worker (the second review's B2 and its sequel; *author's*, approved by the owner, 2026-10-30)

Everything sent to one Isabelle is a method of its `Worker`, which holds
the connection and the bookkeeping that sending needs (§5.1).

- **A job's work: `_run_job`.** The door (§1.8) calls
  `job.worker._run_job(job, id, name, args)`, `id` the run id (§1.8, §9),
  `name` and `args` the class's callback and its arguments (a
  construction's `forked(name, args)`; an evaluation job's `work_call()`,
  decision 4). Replaying and sending are one method, so no work reaches
  a servant whose slots are not current. On the ML side, the framework
  callback `TAT.run_job (name, packed (args, id), id, priority)`:
  `run_job : string * Word8Vector.vector * int * int -> unit`, its
  arguments `unpackTuple4 (unpackString, unpackBytes, unpackInt,
  unpackInt)`. It records `priority` under `id` while it applies the
  callback `name` through decision 16's table of byte-level appliers;
  `Jobs.fork` forks at the priority recorded under its id and raises
  `Bug` when none is (work forked outside the door). Plugins' callbacks,
  their wires and `fork_job` are unchanged. The Python side packs
  `(args, id)` with `msgpack.packb`, as Isabelle_RPC packs a callback's
  argument (rpc.py). The round trip is logged under the plugin's callback
  name and the unpacked arguments, with the priority and the worker id.
- **Cancels: `_cancel_jobs`.** A cancel goes to the worker the job is on,
  on its connection: Isabelle_RPC writes one request at a time on a
  connection and ML serves them in order (rpc.py, `Connection.callback`;
  RPC.ML, `dispatch_loop`), so a cancel sent after `TAT.run_job` finds
  the run forked. `cancel_jobs` takes the cancelled runs and groups them
  by worker, one round trip each; a flush's dropped evaluation jobs go
  the same way (§6.4).
- **The connection and the heartbeat: `_hold_connection`.** Decision 9's
  "one long remote-procedure call" is this method: `launch_TAT_servant`
  finds the worker by its id (§5.3) and awaits it. The heartbeat is
  Isabelle_RPC's own ML callback `isabelle_heartbeat` (RPC.ML), sent to
  every worker, the major included (the startup review's A3, the owner,
  2026-10-31); an unanswered one is a loss for a servant only (the
  review's A8: the major runs operations synchronously on its
  connection, so a heartbeat may wait minutes behind one; a dead
  machine is noticed by TCP keepalive instead, §10.0 item 7). A servant,
  and a major TAT started, ends itself when no
  heartbeat has reached it for `heartbeat_interval + heartbeat_timeout`
  (the second review's A5, the owner, 2026-10-30): it calls
  `launch_TAT_servant` with that timeout, which Isabelle_RPC applies to
  each message the call reads (RPC.ML, `read_tagged`), so a master gone
  silent — power lost, the network cut — leaves no servant waiting, nor
  a Slurm allocation held to its time limit; the first review's A8
  probe confirms it. A heartbeat waits behind nothing:
  `TAT.run_job` and `TAT.job_cancel` return at once, and `TAT.replay`
  forks its batch and reports through `job_finished` (the review's A8,
  its probe still to run).
- **Table operations: `_queue` and `table_operation`.** A table operation
  the major makes outside an operation — an edit's copy (edit.py, the
  two `copy_to` of an insert and a move), a flush's `state_delete`
  (`Evaluation.flush`, walks and edits alike), `theory_delete`
  (`_after_commit`) — goes through one framework function,
  `table_operation(conversation, step)`: the step `_queue`d on every
  worker, synchronously, before the major's round trip, then made on the
  major. The copies a walk makes inside an operation (`model.py`, the
  copy writes of §1.3; `Text`, `Section`) are not table operations: the
  replay reproduces them. A queued copy applies to `_holds` as ML's
  `Slots.copy` does — the destination holds what the source held, or
  nothing —; a delete removes the names. A servant that connects holds
  nothing, so nothing queued before it connected concerns it.

## 6. Jobs

### 6.1 The load

```python
@dataclass(frozen=True)
class Threads:
    count: int

@dataclass(frozen=True)
class CPU_Share:
    percent: float               # of the cores of the worker the job runs on

LONG = Long()                    # duration: very long, not known in advance

@dataclass(frozen=True)
class Load:
    cpu: Threads | CPU_Share
    duration: float | Long       # seconds expected, or LONG; an evaluation job's is always seconds

class Job:
    def load(self) -> Load: ...
```

- Every evaluation job states its expected duration in seconds (the
  owner, 2026-10-28); `SHORT` and `short_seconds` are gone. A
  construction job states seconds or `LONG`.
- A convention, not implemented by the framework (the owner, 2026-10-28):
  an evaluation job ends itself, failed, once its run goes far beyond its
  expected duration, timed from when its work starts running (its own ML
  code times itself, so waiting and replay are not counted). The
  reference is 2 × the expected duration + 5 s; each evaluation job sets
  its own. The scheduler counts a job past its expected end as ending by
  that reference (room about to free, §7.4; the major's expected wait, §7.2),
  and one past the reference as never ending.
- A proof check: `Load(Threads(1), <the wall time of its proofs' replay>)`
  — the time AoA measured replaying the proof when it found it, stored
  with the proof (the product's `wall`, in milliseconds; for a `Define`,
  the sum over its obligations), converted to this machine's time by
  `timeout_scale` as the replay's limits are (the stored times are a
  standard machine's). The check already ends itself at 2 × that wall
  time + 3 s, or at 1.5 × the stored thread CPU time + 1 s
  (`replay_limits`, auto_sledgehammer/library/cache_file.ML), within the
  convention.
- An AoA proof construction: `Load(CPU_Share(45), LONG)` (the owner,
  2026-10-28; to be measured).

### 6.2 Urgency

`Job.urgency: int`, larger first (§7.3). Evaluation jobs (the proof
checks) 10 by default, construction jobs 0. While an `evaluate_to` with
`checks: "blocking"` waits, holding the forest lock, for the evaluation
jobs on the nodes its walk passed (model.py, `Forest._run`), the
framework raises each of them to 20.

Inside Isabelle (the owner, 2026-10-28), each job's work is forked at
priority urgency − 10: a construction −10, an evaluation job 0 (today's
priority for every TAT job), a check awaited by a blocking evaluate 10.
Below 1000 an Isabelle priority only orders the queue, never exceeding
`threads` (task_queue.ML, `urgent_pri`); the offset keeps evaluation jobs
where they stand today among Isabelle's own tasks (default forks 0,
future proofs −1), so a background check never overtakes the work of an
evaluation the agent awaits. A raise after the fork is not seen by
Isabelle, which cannot reorder a forked task; not handled for now (the
owner). The priority reaches `Jobs.fork` through `TAT.run_job`, on
every worker, the major included (§5.4; the second review's B2).

### 6.3 The worker

`Job.worker: Worker | None` (read-only; the owner): the worker the job is
on, `None` before it is assigned and after it left. The framework routes
the job's calls, cancels and reports by it, and drivers read it.
Decision 3's last sentence is a convention, like every rule on plugins
(the owner: everything in TAT is trusted; each plugin is checked against
the conventions once written): a job class does not act on where its job
runs.

### 6.4 Cancellation

A job is cancelled by today's mechanisms: a construction on its node's
deletion, amendment or context change, and by `cancel_construct`; an
evaluation job dropped at a status write, a deletion, the ending. On the
ML side `TAT.job_cancel` takes the ids off the job table, ends a job still
waiting in Isabelle's Future queue, and cancels a running one's Future
group, which interrupts its work alone; a cancelled job reports nothing.
For a job on a worker, the framework sends the cancel to that worker
(`Worker._cancel_jobs` with the run id, §5.4), then
`on_job_left_worker`; for one a driver keeps, `on_job_withdrawn`. A
flush's dropped evaluation jobs are grouped by worker, one round trip
each.

### 6.5 When a job starts

Approved by the owner on 2026-10-28, the message and this design. A
job's work may wait in its worker's Isabelle queue
before a thread runs it (§7.2); Python learns when it starts through a
second remote procedure beside `job_finished`.

- **ML** (`TAT.Jobs`, ML/TAT_Framework.ML): a command `started`, named
  `job_started`, its argument the run id and the worker id (below), its
  timeout `report_timeout`.
  `fork`'s task calls it right after it moves the job from Pending to
  Running, before the work runs, in the same uninterruptible stretch,
  and treats a failure as `report` does. A job cancelled before it starts
  never sends it; a cancel arriving during the call takes effect as the
  work begins, as today.
- **Synchronous, deliberately.** Python answers at once, so the job waits
  one round trip, far below a check's duration; and `job_started` always
  reaches Python before the same job's `job_finished`, so no end is ever
  seen before its start.
- **Python** (jobs.py): `job_started(id, worker)`, a remote procedure
  like `job_finished`, synchronous in body: the table's entry for the id
  (a construction's `_Run`, which takes `_Fork`'s place now that a run
  makes one callback call, §1.8; or an evaluation job), left in the
  table, gets `started_at` = `time.monotonic()` — the master's clock,
  never the worker's, which is another machine's. An id the table no
  longer holds, or a conversation that ended, is ignored.
- **Reports name their sender** (the owner, 2026-10-30). `job_started`
  and `job_finished` carry the sending worker's id: a servant's as the
  master answered it in the handshake (§5.3); an Isabelle that was given
  none sends 0. Python takes a report only from the worker
  the run's job is on; any other — a worker declared lost that still
  runs, the run having moved on — is recorded `report_ignored` with the
  worker and leaves the table's entry in place. A run keeps its id when
  it moves to another worker.
- **`Job.started_at: float | None`**, read-only and public like
  `Job.worker` (§6.3): when an Isabelle thread started the job's work, by
  the master's monotonic clock; `None` before; for a construction job,
  its current run's. `Cluster_Driver` reads it for the major's expected
  wait (§7.2), `On_Demand_Cluster_Driver` for a running job's expected end
  (§7.4) and the time a job ran (§7.4a).
- **Logging:** nothing new; the ML side's `job_ended` already records the
  duration from the start.

## 7. The queue, the fitting and the scaling

### 7.1 Interface

The class below is split at the rewrite, its name and
`Queued_Driver_Settings` going (§4.2; §10.0 item 6, R1):

- `Cluster_Driver` takes `queue`, `capacity`, `fit`, `priority_of`,
  `on_resource_arrived` and the implemented hooks; `Cluster_Settings`
  takes `prefer`, `overload`, `short_overload` and `long_seconds`.
- `On_Demand_Cluster_Driver` takes `shape_of_new_machine` (abstract, no
  `None` case), `startup_latency` and `on_insufficient_resources`; its
  settings take `window`, `theta`, `max_wait_short`, `max_wait_long` and
  `startup_latency`.
- `major_cores` and `major_short_only` are `major.cores` and `major.jobs`
  (§10.0 item 7).

```python
class Queued_Driver_Settings(Job_Driver_Settings):
    prefer: Literal["idlest", "tightest", "nearest"] = "idlest"
    overload: float = 0.0        # how far beyond its room a worker may be filled; 0.1 is 10%
    short_overload: float = 1.0  # the same for a short job, i.e. an evaluation job (§7.4a; default author's)
    window: float = 900          # T, §7.4a (the owner: 15 min)
    theta: float = 0.25          # F counts from theta × one machine's cores (§7.4a; approved)
    max_wait_short: float = 30   # §7.4a (approved)
    max_wait_long: float = 300   # §7.4a (approved)
    major_cores: int | None = None    # the master's cores for jobs; None: all of them (approved)
    major_short_only: bool = False    # the major takes short jobs only (approved; off by default)
    long_seconds: float = 1800   # HRRN's nominal duration of LONG (author's)

QS = TypeVar("QS", bound=Queued_Driver_Settings)

@dataclass(frozen=True)
class Machine_Shape:
    worker_cores: tuple[int, ...]   # each worker's own cores, as the split gives them: (8, 8, 7, 7)
                                    # (the owner, 2026-10-28)
    @property
    def cores(self) -> int: ...     # their sum: M (§7.4a); derived, like Machine.cores

class Queued_Driver(Job_Driver[QS], ABC):
    queue: Mapping[Job, float]   # read-only: each waiting job → when it was queued, in queue order

    def capacity(self, worker: Worker) -> float: ...       # cores for jobs; §7.2
    def fit(self, job: Job) -> Worker | None: ...          # §7.2; None: none can take it now
    def priority_of(self, job: Job) -> tuple[int, float]: ...   # §7.3; larger first
    def shape_of_new_machine(self) -> Machine_Shape | None: ...
        # the machine this driver would start next; None (the default): it starts none, and
        # then no S + F is computed and on_insufficient_resources is never called (the owner)
    def startup_latency(self) -> float: ...
        # seconds from deciding a worker to its connection; 0 by default (no worker to start);
        # the presets that start servants answer what they learned (§7.4)
    def on_insufficient_resources(self, shortage: Sequence[Job], missing_cores: float) -> None:
        """Waiting will not clear the backlog within the window T: start machines now (§7.4).

        Whether to wait is judged before the call, not here: room freeing within the
        start-up latency, machines already starting, and what the running machines drain
        within T are counted; a shortfall under theta of a machine is ignored; a job queued
        past its kind's maximum wait is counted whatever theta. The driver decides only how
        to respond: how many machines, which, within its limits. It may decline: the call
        comes again at every evaluation while missing_cores > 0. The machines it starts here
        count as room on the way from the next evaluation on, so a later call means: still
        missing beyond them. Never called when shape_of_new_machine is None.

        shortage: the queued jobs that fit nowhere, in priority order.
        missing_cores: S + F (§7.4a), the cores to add.
        Does nothing by default."""
    def on_resource_arrived(self) -> None: ...             # §7.5
    # implemented: schedule, on_job_withdrawn, on_job_left_worker, on_worker_connected,
    # on_worker_lost, on_worker_released
```

- `schedule`: `fit`, else queue the job (its time recorded).
- `on_job_withdrawn`: take the job off the queue.
- `on_insufficient_resources` is not abstract: doing nothing is right
  for a driver with a fixed set of machines, which can only wait. Such a
  driver answers `None` to `shape_of_new_machine` and is never called.
- `shape_of_new_machine` (the owner, 2026-10-28) gives what the scaling
  rule (§7.4a) needs of a machine not yet started: M, the size of a
  queued `CPU_Share` job, and whether a job would fit even an empty new
  machine (by `fit`'s rules); one that would not is left out of S, or
  machines would start without end. `On_Demand_Cluster_Driver` redeclares
  it abstract; a `Cloud_Driver` (EC2, Azure) answers the shape of its
  one `machine_type` (§10.3, item 25). A
  driver that starts machines of several kinds answers the one it would
  start next. Its workers' cores are listed one by one (the owner,
  2026-10-28, for a split that is uneven), so the number of workers is
  now part of it, as the list's length. A job fits a new machine when it
  fits its largest worker by `fit`'s rules. A queued `CPU_Share` job is
  sized on the mean worker, M ÷ the number of workers (the owner,
  2026-10-28): 45 % of 30 ÷ 4 = 7.5 cores is 3.375; the same measure as
  M, which the missing cores are divided by.

### 7.2 Room and fit

Room is counted per worker, whose cores are its own (the owner,
2026-10-28, §5.1). A worker's **room** is `capacity(worker)` minus the
loads of the jobs on it, a load in cores: `Threads(n)` is n,
`CPU_Share(p)` is p % of the worker's `cores`. `capacity` defaults to
`worker.cores`; for the major it is `major_cores` (approved: all of the
master's cores by default, under every preset), since the master's
machine also runs the RPC host.

`major_cores` is at most the major's thread count (the owner,
2026-10-28): once the configuration is read, the value given, or all the
master's physical cores when none is, is capped at the number of tasks
the major's Isabelle runs at once (its `threads`; without the option,
min(physical cores, 8)). Above it, the major's room would be partly
Isabelle's own queue, and its expected wait (below) too short: a 32-core
master started without `threads` runs 8 jobs at once, not 32. The
major's `Worker.cores` is the capped value. A user who wants all 32
cores starts TAT with `-o threads=32`. A cap that lowers a `major_cores`
the user wrote is recorded in the log alone (the owner, 2026-10-28).

`fit(job)` picks a worker directly (the owner, 2026-10-28) among the
CONNECTED ones, in two passes (the owner, 2026-10-28): the first keeps
those whose plain room takes the job; only when none does, the second
keeps those whose room takes it within `overload` (within
`short_overload` for a short job). Overload room is thus a last resort,
used only when every worker is full, and `tightest` cannot squeeze a job
into a full worker while another has room. Within each pass the same
rules choose. A short job tries the major first, a long job the servants
first and the major last; `major_short_only` keeps long jobs off the
major (§7.4a). Among the workers kept, `prefer` picks: `idlest` the most
room, `tightest` the room closest to the job's load, `nearest` the least
`_replay_cost`; ties by the lower `_replay_cost`. A DRAINING worker takes
no job. (The order approved earlier for the workers of one picked
machine — for a short job the lower `_replay_cost` first — has no
machine to apply to any more; its aim, a check reaching the major before
a local servant, is kept by "a short job tries the major first".)

**The major for a short job, by which starts sooner** (the owner,
2026-10-28; the Opus team's rule, ai-artifacts/MAJOR_PRIORITY_TEAM_REPORT_2026-10-28.md
§1, never committed). In the first pass, when the major has no plain
room for a short job but has room for it within `short_overload`,
and the first pass would otherwise give the job to a servant, the job
goes to the major if the major's expected wait is shorter than that
servant's `_replay_cost`: it starts sooner there. Its own duration is the
same either way and does not enter.

- Overload room on a worker is a queue, not a slowdown: Isabelle runs at
  most `threads` tasks at once (src/Pure/Concurrent/future.ML), TAT forks
  each job as one task (ML/TAT_Framework.ML, `fork`) at a priority below
  1000 (§6.2), and the queue serves higher priorities first, equal ones
  oldest first (task_queue.ML, `task_ord`). A job beyond the room waits,
  then runs at full speed. The expected wait (below) takes the jobs
  ahead of it in that order.
- The major's expected wait is the time until the major would have plain
  room for the job: each running job frees its load at its
  expected end (one past it, by the reference of §6.1; a LONG job, or one
  past the reference too, never); the jobs assigned to the major and not
  yet started that Isabelle's queue puts ahead of this one — a higher
  priority, or an equal one assigned earlier — take the freed room first,
  in that order; those behind it (a queued construction, for a check) do
  not delay it.
- It moves a job only between the major and the servant the first pass
  picked, never to another servant, so which servant goes idle, and
  when, is unchanged: it costs no money. An estimate that errs makes the
  wait longer and so falls back to the servant.
- This deviates, as approved, from "overload room only when every
  worker is full": for a short job, on the major, when it starts sooner.

### 7.3 Priority

Two levels: `job.urgency` first; within one urgency, Highest Response
Ratio Next, `(waited + expected) / expected`, `expected` the job's
duration in seconds — `long_seconds` for LONG.
`priority_of` answers `(urgency, ratio)`; larger first. Short jobs rise
fast; a long job's ratio grows while it waits, so none starves. A strict
urgency level, not a weight, keeps a job an agent is blocked on ahead of
background work whatever the ratios.

### 7.4 Shortage and scaling up

The owner's constraints: a machine started needlessly is money lost, so the
start must be just right, never more; the driver always knows how big a
machine it starts; and how many machines to start, and which, is the concrete
driver's strategy, not the rule's. Within them the owner delegated
the rest to the author "in the owner's spirit"; what follows is the
*author's*.

- A job enters the shortage through S, through F once F reaches θ of a
  machine, or by outliving its kind's maximum queueing time (§7.4a); no
  waiting threshold. The bullets below stand where §7.4a does not say
  otherwise.
- Room on the way counts: a STARTING worker gives its room (§7.2), and
  the queued jobs are placed into that room virtually, in
  priority order, by `fit`'s rules. A STARTING worker stops counting when
  it is released (its start failed or took too long).
- Room about to free counts: a job on a worker whose duration is a number
  frees its load at its expected end — counted from when a thread started
  it (§6.5), and past it by the reference of §6.1 — and room that frees
  within `startup_latency()` counts as available. LONG jobs free nothing
  early.
- The shortage is the queued jobs that fit nowhere, neither now nor in
  room on the way or about to free, in priority order.
  `on_insufficient_resources(shortage, missing_cores)` (the owner,
  2026-10-28) is called at every evaluation that finds `missing_cores`
  (S + F, §7.4a) above 0 — replacing "when the shortage grows, never when
  it shrinks", since the shortage is now a number, not a list. The
  machines the driver starts in the hook count as room on the way at the
  next evaluation, so a call again means: missing beyond what is
  starting. Each call means that waiting will not clear the backlog
  within T; the driver decides how to respond.
- The shortage is recomputed when a job is queued, a worker connects,
  is released or lost, or loses a job, and on the 10 s tick (§7.4a,
  "Cadence and limits").
- The start-up latency is learned, not configured: a preset that starts
  servants answers the median of its recent starts, from the decision to
  the connection, its setting giving only the value before the first
  start. The research of 2026-10-27 (§11) found it spans two orders of
  magnitude across platforms and set-ups, so no single default fits.
- The on-demand preset's strategy: §7.4a, "Starting and releasing
  machines" (approved 2026-10-28), replaces the author's earlier
  refinements here (the `idle_timeout` among them).

### 7.4a Scaling for throughput (the owner, 2026-10-27; replaces §7.4's waiting threshold)

- **The goal** (approved): a machine is started because throughput falls
  short — without it, jobs would pile up within the next T. Scaling
  prevents accumulation; it does not price individual delays. Urgent
  short jobs are served by `short_overload`, not by scaling.
- **T = 15 minutes** (approved; a setting): the time within which the
  present backlog must drain. It is not the decision interval (decisions
  run on events and on a short tick); it trades queueing time against
  machines started for a burst. It must exceed start-up plus release
  (2–3 min) several times over.
- **Approved from the team's recommendation (the owner, 2026-10-27):**
  jobs counted by work or by cores, missing cores = S + F (below); D
  measured at completion over a sliding window of T; the scale-down gap
  of one machine. The rest was settled item by item (§10.2, items
  11–17).
- **The owner's answers (2026-10-27):** an AoA construction is
  `CPU_Share(45)` (the owner, 2026-10-28, in place of 50; two
  constructions on a 32-core worker then hold 28.8 cores, leaving plain
  room for checks), to be measured later; "cores" are physical cores (the
  owner's cluster is ARM, one vCPU per core), though it depends on the
  platform; one 32 GiB worker may run two constructions.
- **Short and long jobs, throughout the system (the owner, 2026-10-27),
  by the job's kind:** evaluation jobs are short, construction jobs long.
  Short jobs are counted by work, long jobs by cores (the S + F rule);
  `short_overload` is for short jobs.
- **Maximum queueing times** (approved): `max_wait_short` = 30 s,
  `max_wait_long` = 5 min. A job queued longer enters the shortage at
  once, counted by its cores, whatever θ: it forces a start.
- **Placement** (the owner's proposal): a short job tries the major
  first, then the servants (no replay on the major), including the
  major's room within `short_overload` when the major would start it
  sooner than the servant the first pass picks (§7.2); a long job tries the
  servants first and the major last. `major_short_only` (approved; off
  unless the user turns it on) gives the major short jobs only.
  `major_cores` defaults to all the master's cores under every preset
  (approved).
- **The time a job ran** (the owner, 2026-10-28), in D's work (cores ×
  time) and in a running job's expected end: from when an Isabelle thread
  starts the job (§6.5) to its end — not its wait in a worker's queue,
  not its replay. Counted from its assignment instead, the wait would be
  work that does not exist: 8 checks queued on an 8-core master add
  8 × 900 = 7,200 core-seconds to W, above a 16-core machine's threshold
  of 3,120, and a machine starts that nothing needs.
- **θ = 0.25** (approved). **F's cap** counts the short jobs queued *and*
  those running in overload room (approved), so short jobs living on
  overload room for long enough start a machine.
- **The team's recommendation (the full report:
  ai-artifacts/SCALING_TEAM_REPORT_2026-10-27.md, never committed).** A job
  whose expected duration is a number below T − L is counted by work
  (cores × duration: the checks); a LONG job, or one at least T − L, is
  counted by cores, since it cannot finish within the window (the
  constructions). Scale-up: missing cores = S + F. S: the cores of the
  queued jobs counted by cores that fit nowhere — now, on STARTING
  machines, or in room freeing within L — any S > 0 starts. F: the fluid
  term over the window for jobs counted by work, F = (W − K) /
  max(T − L, T/4), W = queued work + running jobs' remaining work + D·T,
  K = the capacity the window offers less the cores held by jobs counted
  by cores; F counts only from θ·M (θ = 0.25 of a machine of M cores),
  replacing `scale_up_delay`. D: the work completed in the last T,
  divided by T (a sliding window, so it reaches zero). Scale-down: a
  machine all of whose workers are idle is released when the rule
  computed without it asks for nothing, held for τ = L + the billing
  minimum; the gap of one machine follows. Room is counted per machine
  (the driver gives each worker its machine; superseded by per-worker
  room under exclusive cores, §7.2); `CPU_Share` stays relative
  to the worker's cores; the on-demand preset packs (`prefer` =
  `tightest`) and never drains a machine to shrink. The driver receives
  the shortage and the missing cores.
- **Starting and releasing machines, under the on-demand preset** (the
  owner, 2026-10-28). Only on-demand machines are ever released; a fixed
  preset's are not, and the master's never.
  - *Starting:* by default ⌈`missing_cores` / M⌉ machines, within the
    number `machines_allowed_to_scale_up()` gives (below); a concrete driver may override
    `on_insufficient_resources` to decide otherwise.
  - *Releasing:* a machine is released when, continuously for τ = L + the
    platform's billing minimum, all its workers are idle and the rule
    computed without it asks for nothing (S = 0, and the other machines
    drain the expected work within T with a whole machine to spare). τ is
    ski rental: an idle machine is kept about as long as getting it back
    would cost. The start needs a shortfall of θ·M, the release a spare
    of M: the gap of one machine.
  - *Cancelling a start:* a STARTING machine the rule no longer needs is
    cancelled at once, without τ, where cancelling costs nothing (an EC2
    instance still pending is not billed); the driver knows where it
    does.
  - *No draining to shrink:* only idle machines are released; the rule
    never puts a busy machine into DRAINING, since its long constructions
    would keep it billed while it takes no work. A driver may still drain
    for its own reasons (none of the built-in drivers does).
  - *Packing:* `prefer` defaults to `tightest` under the on-demand preset
    alone (best fit: the fullest worker that takes the job), so that
    other machines empty and can be released; `idlest` stays the default
    elsewhere, where machines are paid for anyway and spreading gives
    each job more CPU. A running construction cannot move, so two
    machines each left with one long construction stay until it ends.
  - *A minimum* (the owner, 2026-10-28): `min_machines`, the fewest
    machines an on-demand driver keeps, 1 by default, counted in machines
    like the maximum (billing and scaling are per machine). Provisioning
    starts them, without waiting for their connections; the release rule
    never goes below them, idle or not; one lost, or whose start failed,
    is replaced at once, under the restart backoff and hourly cap the
    fixed preset uses (§8, "The settings of the two cluster presets"); 0 is allowed, a purely on-demand
    driver; `check` refuses a minimum above the maximum. A machine kept
    this way stays warm for the theories the agent works in.
- **Cadence and limits** (the owner, 2026-10-28).
  - The rule is evaluated on events and on a 10 s tick: what changes with
    time alone — D's window moving, the hold τ, the maximum waits, a
    STARTING machine nearing its connection — is seen within 10 s.
  - F's denominator is max(T − L, T/4): when starting is slow (L near T),
    T − L would near 0 and F, and the machines started, would soar. At
    T = 900 s a machine of M = 32 cores then needs 32 × 225 = 7,200
    core-seconds the window cannot do.
  - A warning when L > T/3, from an on-demand driver alone: starting
    takes more than a third of the window, too slow to clear a backlog
    within it (its text: §10.1 item 7).
  - `max_machines`, the most machines an on-demand driver runs, has no
    default: the user who pays sets it, and `check` refuses a
    configuration without it.
  - `max_starts`: at most 3 machine starts in any 10 minutes, by
    default; the 10 minutes are fixed. A bound per evaluation would not
    bound anything, the tick coming every 10 s. It bounds, and counts,
    the starts the scaling rule asks for alone — a start cancelled later
    counts; provisioning's `min_machines` and the replacement of a lost
    machine are bounded by their own rules instead.
  - `On_Demand_Cluster_Driver.machines_allowed_to_scale_up() -> int`:
    how many machines may start for scaling now — the fewer of
    `max_machines` minus the machines running or starting, and
    `max_starts` minus the scaling starts of the last 10 minutes. The
    default strategy starts the fewer of ⌈`missing_cores` / M⌉ and it; a
    driver overriding `on_insufficient_resources` keeps to it (a
    convention). Held back, the call comes again at the next evaluation.
- **Machines** (the owner's assumptions): a scaling step is at least 16
  cores and 32 GiB, preferably 32 cores and 64 GiB. A machine runs one
  worker by default (the owner, 2026-10-28, replacing "one worker per
  32 GiB"); the configuration may give more (`workers_per_node`, §8), the
  machine's cores then split among them, each worker's its own (§5.1).

The literature behind the rule (Ambati et al., SC 2020: estimating the
wait beats a fixed threshold at equal cost; Villegas et al., CCGrid
2012: a waiting-time trigger cost 126 against 52 for an execution-time
trigger on a bursty workload) is in the scaling team's report.

### 7.5 `on_resource_arrived`

An event: room may have appeared. `on_worker_connected` and
`on_job_left_worker` call it. By default it walks the queue by
`priority_of`, largest first, and assigns with `_assign` each job `fit`
places; a job that fits nowhere stays. A subclass overriding it calls
`super()`; one that learns of room by other means calls it.

## 8. Configuration

Approved by the owner, 2026-10-27 to 29 (the later bullets dated):

- The configuration is YAML. Resolution as decision 12, the default file
  renamed: the Isabelle environment variable `TAT_CLUSTER` names the
  file; unset or empty, `$ISABELLE_HOME_USER/etc/TAT_cluster.yaml` when
  it exists; `TAT_CLUSTER=none`, or no file, means the local cluster
  with its defaults, the major alone (§10.0 item 7). `TAT_CLUSTER` is a
  field of TAT's `configuration.Configuration` and a row of
  docs/CONFIGURATION.md; `TAT_LAUNCH` and `TAT_WORKER_PLACE`, which TAT
  sets for its own processes, are in its `PASSED_OVER`
  (CONFIGURATION_PLAN.md §2.2).
- The whole file is the configuration: its top-level `cluster:` selects
  the driver, the class whose `cluster` is that name; an optional
  `module:` names a module imported first, whose drivers then register.
  The rest of the tree is the driver's settings.
- Reading: `yaml.safe_load`, then the driver's settings type's
  `model_validate` on the tree, strict and refusing extra keys (§4.3,
  `Settings`): YAML's syntax, an unknown key at any depth, a missing key,
  a value of the wrong type (`cores_per_node: '32'`, an unquoted `no`
  read as a boolean, an unquoted date) are all refused, each with its
  location (`nodes.0.cores_per_node`); verified 2026-10-27 with pydantic 2.12.5 and PyYAML
  6.0.3. PyYAML and pydantic become direct dependencies of TAT (PyYAML is
  already required by IsaMini; the version bounds are the *author's*).
  The errors become the reason of the approved `TAT cannot read the
  cluster configuration <path>: <reason>`, worded as §10.1 item 9
  approves.
- A driver whose settings list several entries of one kind (SSH nodes,
  Slurm groups) takes its top-level keys as the defaults of every entry;
  an entry overrides any of them, and `options` and `environment` merge
  by key, the entry's winning.
- `SSH_Driver` (the owner, ahead of its own discussion): `host` and
  `cores_per_node` are required; user, port and jump hosts belong to the
  user's `~/.ssh/config`. Each item of `nodes` is one host, one machine,
  running `workers_per_node` workers, defaulting from the top level like
  every key, and to 1 there (the owner, 2026-10-28, for every driver
  but `Local_Driver`, whose default is 0: §10.3, item 26);
  the host's cores are split among its workers, each worker's its own
  (§5.1); `check` refuses a host listed twice, which would give its
  cores twice (the owner,
  2026-10-28, replacing "each item of `nodes` is one servant; a host
  listed twice runs two").
- `EC2_Driver` (the owner, 2026-10-28, ahead of its own discussion):
  every servant machine is the same — one instance type, its
  `cores_per_node`, its `workers_per_node` — while the master's machine
  may be much smaller. Being the
  same is `EC2_Driver`'s assumption, not the on-demand preset's.
- **The settings of the two cluster presets** (the owner, 2026-10-28).
  `Cluster_Settings(Job_Driver_Settings)` is the top level of every
  cluster driver's file, one for the whole driver, the base of
  `Fixed_Cluster_Settings` and `On_Demand_Cluster_Settings`:
  `isabelle` (the `isabelle` executable on a servant's machine),
  `directories` (`-d`; none: the master's), `options` (`-o` over the
  master's, `""` dropping one; `threads` is set from the worker's cores
  whatever it says), `environment` (variables added to a servant's),
  `rpc_host` (the master's RPC host as servants dial it, `host:port`),
  `start_timeout` (a servant not connected by then: its start failed),
  `restart_backoff` and `restarts_per_hour` (restarting a lost servant,
  or replacing a lost `min_machines` one), `cores_per_node` and
  `workers_per_node` (§5.1); and the placement keys of §7.1.
  `startup_latency` (L before the first start is measured) is
  `On_Demand_Cluster_Settings`' (§10.0 item 6, R1). Defaults are the
  author's.
  - `isabelle` has no default for any cluster driver but `Local_Driver`
    (SSH, Slurm, EC2, Azure): written at the top level or on every
    machine, else `check` refuses; `Local_Driver` alone defaults it to
    the master's own, its servants sharing the master's machine.
  - A machine's entry (an SSH node, a Slurm group) may override the keys
    that concern a machine — `isabelle`, `directories`, `options`,
    `environment`, `rpc_host`, `cores_per_node`, `workers_per_node`, and
    for SSH `ssh_options` — and no other: keys of the
    whole driver (`startup_latency`, `min_machines`, `max_machines`,
    `max_starts`) are written at the top level alone. This narrows the
    rule above, "an entry overrides any of them" (the owner). Which keys
    each driver's entry takes is settled driver by driver (§10.3). A
    machine's value is its entry's, else the top level's, `options` and
    `environment` merged by key; one helper of the framework's resolves
    it for every driver, into a `Machine_Settings` (§4.3,
    `_servant_launch`).
- **Where the master listens for servants** (the owner, 2026-10-28).
  - By default the master's RPC host listens for a servant on the local
    address the kernel routes toward the servant's machine (asked by a
    UDP `connect`, which sends nothing; measured 2026-10-28: towards
    8.8.8.8 the Wi-Fi address, towards a Tailscale peer the Tailscale
    one), on a port the system assigns, and the servant dials that same
    address: listening and dialling coincide, and only the interface
    servants need is open. A servant on the master's own machine dials
    the host's existing loopback listener. The listener opened for one
    local address is shared by the conversations of the process, and
    closed when none needs it (*author's*).
  - `rpc_host`, optional and per machine, is the address a servant dials
    when an address translation stands between it and the master (a
    container, a port forward); the master still listens on its routed
    address.
  - In Isabelle_RPC (the owner's proposal): an environment variable
    `RPC_Listen`, the address an externally launched Python host listens
    on, falling back to `RPC_Host`; Isabelle still connects to
    `RPC_Host`; an attached host (no `RPC_Host`) is untouched, listening
    on 127.0.0.1; `RPC_Listen` without `RPC_Host` is an error. A user who
    needs a fixed port (a firewall, a port forward) starts the master's
    host so; when it already listens where a servant can reach it, TAT
    uses it and opens nothing. No `rpc_port`.
  - No authentication ("Trust").
  - Isabelle_RPC needs two changes, in a small plan of its own for the
    owner: `RPC_Listen` (launcher.py reads `RPC_Host` alone, and `Server`
    holds one address, rpc.py 301–303), and a way for code inside the
    host to open another listener served the same way (rpc.py 436).
- A configuration under which a job of some kind could never run is
  refused at start step 1 by the preset's `check` (the review's Q5; the
  owner, 2026-10-28): `major_cores: 0` where no servant can be started
  (under `single_host`, an empty `nodes`, a maximum of none), or
  `major_short_only` where none can, which leaves construction jobs
  nowhere. Its reasons are worded in §10.1 item 9; at run time the same
  situation stops TAT (§10.1 item 5).

```yaml
cluster: ssh
major_cores: 0
isabelle: /lustre/tools/Isabelle2025-2/bin/isabelle
nodes:
  - {host: cn-05, cores_per_node: 32, workers_per_node: 2}    # one machine, two workers of 16 cores each
  - host: gpu-01
    cores_per_node: 64
    workers_per_node: 4
    isabelle: /opt/Isabelle2025-2/bin/isabelle
    directories: [/opt/afp/thys]
```

Settled key names: `cluster`, `module`, `nodes` with `host` (the owner);
`redispatch`, `prefer`, `overload`, `short_overload` (approved);
`cores_per_node` and `workers_per_node` in every driver (the owner,
2026-10-29, in place of `cores` and `workers`); the keys of
`Cluster_Settings` (above); Slurm's `groups` with `count`, `partition`,
`time_limit`, `srun_arguments` (§10.3, item 24); the clouds' keys and
the settings tree (§10.3, item 25).

**The built-in drivers.** Their designs are settled and recorded in
§10.3: `SSH_Driver` (item 23), `Slurm_Driver` (item 24), `Cloud_Driver`
with `EC2_Driver` and `Azure_Driver` (item 25, with the settings tree),
`Local_Driver` (item 26). What every cluster driver shares:
- `ssh_options` is `SSH_Driver`'s alone; a cloud driver's extra `ssh`
  options go, like its user and key, into the `~/.ssh/config` pattern
  (the owner, 2026-10-29);
- `isabelle` has no default for any cluster driver but `Local_Driver`
  (SSH, Slurm, EC2, Azure), `check` refusing where none is written (the
  owner confirmed, 2026-10-29);
- **the worker's place** (§5.3; item 23) identifies its leftovers: by
  environment over `ssh` (SSH, Local, clouds), as the job's name (Slurm,
  by the conversation's part of it), in the VM's tags (clouds);
- at the ending (§3, step 13) a cloud driver's `close()` stops or
  deletes every servant VM it made, deleting unless `keep_stopped`; no
  driver touches the master's machine;
- `Cloud_Driver`'s hooks, each cloud's: create VMs of the machine type
  with tags, start, stop (Azure: deallocate), delete, find by tag, a
  VM's state and private address, the machine type's cores, a permission
  dry run; the billing minimum in τ (§7.4a) is the concrete driver's, a
  class attribute (60 s for EC2 and for Azure) (*author's*);
- `On_Demand_Cluster_Settings` overrides `prefer`'s default with
  `"tightest"` (§7.4a).

## 9. Terms

- **RPC host**: the Python process the conversation runs in (the MCP
  server, the scheduler, the driver), the one Isabelle_RPC host every
  Isabelle of the conversation connects to; **the RPC host's machine**:
  the machine it runs on. The plans' word "master" is dropped for it
  (the owner, 2026-10-31); each "master" left in these plans goes at
  their rewrite, "the master's machine" becoming the RPC host's machine
  or the major's machine as meant. **major**: the Isabelle holding every
  node's state, worker id 0; **the major's machine**: the machine it
  runs on, which may differ from the RPC host's (§10.0 item 7).
- **worker**: an Isabelle instance that runs jobs — the major, or one a
  driver started; **servant**: a worker a driver started; **the
  launcher's Isabelle**: an Isabelle connected to the RPC host that is
  not the major (§10.0 item 7), holding the attached host's lifeline
  and carrying `TAT.serving` and `TAT.finished` to the launcher; **the
  watchdog**: `TAT_watchdog`, the program on each machine that starts
  that machine's Isabelle processes, watches memory and external
  provers, and restarts servants (§10.0 item 7). **worker id**:
  `Worker.id` (§5.3), 0 for the major, from 1 for servants; the `<id>` of
  `Servant <id>` in the texts.
- **the worker's place**: which conversation, which machine and which of
  its workers, stable across runs of one working directory and across
  the watchdog's restarts; what a worker presents when it connects, and
  by which leftovers are found (§5.3; §10.3, item 23). Not "slot",
  which names a state slot (`Isar_State_Slot`).
- **machine**: a computer workers run on, the unit a driver starts,
  stops and pays for (§5.1).
- **driver**: an instance of a `Job_Driver` subclass.
- **room**: §7.2. **shortage**: §7.4. **provisioning**: start step 11.
- **draining**: a worker's state between `_release` and its last job
  leaving (§5.2), the term Slurm and Kubernetes use.
- **run**: one execution of a job, from a start until it settles or is
  cancelled; an evaluation job is its own one run. **run id**: the
  number every message of a run carries (§1.8), `_Run.id` or
  `Evaluation_Job.id`; the ML side's job id (`job_finished`,
  `TAT.job_cancel`) is the run id.

## 10. The open list of 2026-10-27, and what became of it

The owner asked on 2026-10-27 that no undecided question be left out;
the thirty items below were that list. Each now says where its answer
went, or that it is still open. Items the owner delegated (defaults,
documents, tests, decision wording, implementation details, the learned
start-up latency) are not listed.

### 10.0 Still open, and the decisions after 2026-10-29

Open on 2026-12-23: items 4 and 5, the plans to write; and the
measurement of an AoA construction's CPU and memory (item 6, A10). Where
this section and an earlier one differ, this one holds; where
TAT_STARTUP_PLAN.md §13 names a departure from it, that plan holds.

*Decided 2026-12-23 (the owner):* the first version asks Slurm for its
nodes by one `srun`, run as the driver's child, in place of `sbatch` with
a script (TAT_STARTUP_PLAN.md §10). Wherever this file says `sbatch`,
read `srun`; the key is `srun_arguments`. Clusters that forbid or shorten
jobs without a batch script are not served.

1. *Texts approved 2026-10-29* (§10.1, items 1–9; the Slurm time-limit
   T2′, item 24), saying "construction jobs" and "evaluation jobs"
   throughout (the owner).
2. `mcp` (item 28) — **done**: everything runs on mcp 2
   (ai-artifacts/MCP2_UPGRADE_PLAN.md, its §8 for what is left). The
   record of 2026-10-29 to 2026-11-02, to which that plan refers: the
   question was to stay on 1.x with `<2` in every declaration, or to move
   TAT, AoA and Semantic_Embedding to 2.x. Found 2026-10-29: the
   newest `claude-agent-sdk` (0.2.174) takes `mcp>=1.23,<3` and the
   installed 0.2.97 (`mcp<2`) is yanked from PyPI; the newest
   `openai-agents` (0.24.0) takes `mcp>=1.19,<3`; `fastmcp` 4.1.4
   (Isabelle-MCP is on 3.2.4) needs `mcp>=2.3,<3` through `fastmcp-slim`
   — so the shared environment can move once Isabelle-MCP moves to
   `fastmcp` 4. Measured in the fork (2026-10-29, on a scratch copy;
   Isabelle-MCP unchanged): Isabelle-MCP on `fastmcp` 4.1.4 and mcp 2.3.0
   needs two changes in server.py — `ToolResult` imported from
   `fastmcp.tools` (`fastmcp.tools.tool` was a deprecated alias in 3.x,
   gone in 4), and `ctx.session.list_roots()` for the removed
   `ctx.list_roots()` (the roots capability is deprecated in the
   2026-07-28 protocol, which has no server-initiated requests) — and
   three root tests pinned to the handshake (`Client(..., mode="legacy")`);
   then all 957 unit tests pass (the 56 Isabelle-backed ones not run).
   Over stdio, on 2025-11-25, the server asks `roots/list` once and
   adopts the answer; on 2026-07-28 the request fails, is logged, and the
   working directory stays the root. conda-forge carries `fastmcp`
   4.1.4, mcp 2.3.0, `claude-agent-sdk` 0.2.174 and `openai-agents`
   0.24.0. `openai-agents` from 0.21 needs `openai>=3` (Isa-Mini's
   `driver_openai_api` is on `openai>=2.33`); 0.20.0 takes `mcp<3` with
   `openai>=2.45,<3`; only the ICSE27 snapshot imports `openai-agents`.
   *Decided 2026-10-29 (the owner):* Isabelle-MCP moves to `fastmcp` 4
   (done in its working tree: `fastmcp>=4.1,<5`, `mcp>=2.3`; the code
   also runs on 3.2.4, which the shared `.venv`'s servers still use);
   `openai-agents` goes to 0.24.0 once AoA's drivers are tested on
   `openai` 3.x, with the ClaudeCode driver for the live run, never
   DeepSeek. Measured: 0.24.0 alone, with mcp 1.26 kept, also takes
   `openai` 3.41.0 and `starlette` 0.52.1 → 1.10.0 (its own floor
   `>=1.3.1`); TAT's 165 MCP tests pass there. On `openai` 3 (HTTPX2)
   the SDK wraps mid-stream transport errors as `APIConnectionError` /
   `APITimeoutError`, so the Chat path retries as before, but
   `CodexResponsesProvider` (`FAIL_FAST_NON_TRANSIENT`) then gives up
   with `LMUnreachable` on a dropped or stalled stream where it retried,
   and `OpenAIResponsesProvider`'s `except httpx.ReadTimeout` (immediate
   background fallback) is never reached (recorded in
   contrib/Isa-Mini/ai-artifacts/BUG_CODEX_DRIVER_OPENAI3_FAIL_FAST.md;
   the fix deferred by the owner, 2026-10-29). Live, on that environment
   (an RPC host from it, Isa-REPL on `Minilang_AoA`), the ClaudeCode
   driver proved `itrev xs [] = rev xs` through AoA's MCP HTTP server.
   Isabelle-MCP's integration tests on `fastmcp` 4: 50 pass; the 6 that
   fail fail identically at HEAD on 3.2.4.
   *Done 2026-10-29 in the shared `.venv`* (the owner's order: these two,
   then mcp 2 with `fastmcp` 4): `openai-agents` 0.24.0, and
   `claude-agent-sdk` 0.2.174 (bundled CLI 2.1.310; it negotiates
   2025-11-25 with AoA's MCP server; a live AoA run on it proved
   `itrev xs [] = rev xs`); mcp stays 1.26.0, `fastmcp` 3.2.4. The
   versions before: ai-artifacts/venv_freeze_before_openai_agents_0.24_2026-10-29.txt
   at the MLML root (then `claude-agent-sdk` 0.2.97). Isabelle-MCP's port
   is committed (e33a4d1), not pushed.
   *Decided 2026-10-30 (the owner), for the move to 2.x:* a cancelled
   call answered only when its body ends is acceptable. TAT supports the
   2026-07-28 protocol now, if two Opus reviews pass (the owner's
   order): that the absence of the MCP session id itself costs TAT
   nothing (TAT never reads it; it identifies the calling agent per call,
   from `_meta` and the hooks' announcements), and the plan — the client
   check on every request from `_meta["io.modelcontextprotocol/clientInfo"]`
   (refused when absent), Codex's `codex/sandbox-state-meta` read per
   request from `_meta["io.modelcontextprotocol/clientCapabilities"]`, the
   handshake path kept. What the handshake gives (`clientInfo`, the
   capabilities) is what the 2026-07-28 protocol lacks, not the session id.
   AoA's and Semantic_Embedding's MCP servers support it too (the owner,
   2026-10-30); their reliance on the session is checked when they are
   ported.
   The first review (2026-10-30) refuted the session-id claim, for mcp
   1.26 (probes in ai-artifacts/probes/mcp_session_id_claim/): TAT's code
   reads no session id, but TAT depends on it through the SDK's stateful
   session manager. A request without it is answered 400 before TAT, and
   leaves an orphan session. The handshake's `clientInfo` reaches later
   requests only through the `ServerSession` the id selects. A client's
   cancellation acts only on requests in flight on the same `ServerSession`
   (`mcp/shared/session.py:403-406`), so without the id a call the client
   gave up on takes the caller's messages, against CONSTRUCT_INTERACTION
   §3.4. Also found: while the conversation ends, an unchecked session is
   listed the tools (`_list_tools` tests `is False`).
   The second review (2026-10-30; probes, live Claude Code 2.1.314 and
   Codex 0.163.0 against fake model APIs, in
   ai-artifacts/probes/mcp_2026_07_28_plan/) found the plan unsound as
   written. Claude Code opens with `server/discover` at 2026-07-28 and
   falls back to the handshake only because mcp 1.26 refuses it; against
   mcp 2.3.0 it stays on 2026-07-28, so after the port that protocol is
   its main path (checked in logs/C_claude.jsonl). `codex/sandbox-state-meta`
   is a server capability, never a client one: it would have to be
   advertised in `server/discover` (override `Server.get_capabilities`).
   Also: every request gets a new `ServerSession` in 2.3.0 in both eras;
   identity must come from `ctx.session.client_params`, the era from
   `ctx.protocol_version`, never `_meta` (forgeable on HTTP); the SDK
   runs `_list_tools` inside each new-era call (`get_tool_input_schema=`
   avoids it); a missing `clientInfo` is today a `TAT_InternalError`, so
   a refusal and its texts are new; on 2026-07-28 a client cancels by
   closing the stream, TAT's body runs on and ends in `given_up`, the
   mailbox kept (`json_response=False` required); TAT's measured client
   facts (hooks, compaction, subagents, Esc) are all of the handshake era.
   Size: 2-4 days, new texts, re-measurement. The alternative it
   measured: refuse 2026-07-28 with a 400 carrying -32022 whose
   `supported` lists only the handshake versions; Claude Code and Codex
   (flag `mcp_2026_07_28` on) both fall back; a plain 400 makes Codex
   drop the server silently (logs/Q_codex_R400). Half a day.
   *The owner, 2026-10-30:* discuss how to support 2026-07-28, not
   whether. The author's inventory of what in TAT assumes the
   handshake-era session model (an independent Opus audit for omissions
   is running):
   (1) the client check at a session's first request, cached per
   `ServerSession` (mcp_server.py:536, 745-765), a refused session
   listed no tools (978-981), `client_connected` once per session; docs
   CONSTRUCT_INTERACTION §8, MODULE_STRUCTURE §4.6, EXCEPTIONS.md 70-79,
   LOGGING.md:101, RENDER_BASELINES:334 ("in a later MCP session"),
   ARCHITECTURE:892, CLIENT_HOOKS.md:8 — to become a check per request,
   the record written once, a refusal for a request without `clientInfo`
   (texts for the owner);
   (2) Codex's capability declared in the `initialize` result only — to
   be declared through `Server.get_capabilities`, for both eras;
   (3) cancellation by `notifications/cancelled` within the session
   (1014-1034) — on 2026-07-28 the closed stream reaches `given_up`;
   (4) the standalone GET stream (873-875, 540) — 405 on 2026-07-28;
   nothing lost, TAT sends nothing;
   (5) a session assumed to live as long as the conversation — mcp 2.3.0
   closes a session idle 30 minutes in the handshake era:
   `session_idle_timeout=None`;
   (6) the drain closing the manager's per-session tasks (823) —
   harmless.
   Independent of the MCP session: agent identification (`_meta`, the
   hooks' announcements), the seen set (`Agent.seen`, jobs.py:51; per
   agent, cleared at a compaction), compaction detection (hooks,
   transcripts), mailboxes, `working_calls`, `/hook`, Host/Origin, the
   drain's counting; TAT handles no `DELETE`. Codex opens one MCP
   session per thread (AGENT_CLIENTS_MEASURED.md:443-448), so no
   per-agent state could be keyed by it anyway. To measure live on
   2026-07-28: subagents, compaction, `/clear`, `/resume`, Esc, Codex's
   threads with its flag on.
   The audit (2026-10-30; probes in ai-artifacts/probes/mcp_session_model_audit/)
   confirmed the six and added: on per-request checks a refused client's
   later `tools/list` must still answer `[]`; `self.client` is set at
   every request (keep the first); the era is chosen by TAT's answer to
   the client's opening request, and today, on 1.26, a Codex with
   `mcp_2026_07_28` on gets no TAT tools at all (logs/Q); in the
   handshake era a response stream dropped without
   `notifications/cancelled` is no cancellation, so the caller's messages
   are taken and lost, on 1.26 as on 2.3.0 (p3, rerun by the author; Codex
   keeps an interrupted call open, ACM:670-677), which 2026-07-28 does
   not have; the SDK's hidden `tools/list` per call with arguments; the
   long-call limits (12 h) unmeasured on 2026-07-28, where a call past
   15 s becomes SSE with pings; `_meta` carries the envelope keys and is a
   plain dict on 2.3.0 (`.model_extra`, `.model_dump` break); every
   measured client fact is of the handshake era (ACM); the wording that
   names the session or `initialize`, the launcher sentence `TAT refuses
   this Codex session: …` included; the tests speak only the handshake
   and use `session._request_id`, and three cancellation tests would hang
   on 2.3.0; AoA's MCP server runs in TAT's process (std/common.py:26),
   so the two move together. Also: an escaping exception becomes a
   JSON-RPC error on 2.3.0 (against MS:1504-1505); requests are capped at
   4 MiB. Open, for live measurement: whether `claudecode/toolUseId` and
   Codex's `callId`/`threadId` still match the hooks' ids on 2026-07-28;
   Codex's discovery per thread; which cancellation gestures close the
   stream; idle sessions in the handshake era; near-12-hour calls;
   whether a client retries a `tools/call` after a transport error (a
   spent call id would be unannounced and end the conversation); the
   fall back after -32022 in interactive use; interactive (TUI) clients.
   *Measured live 2026-10-31* (the owner's order; on cslh19, Claude Code
   2.1.316 and Codex 0.163.0 with fake model APIs against an mcp 2.3.0
   server shaped like TAT's, TAT's hook scripts and client files; 53 runs
   in ai-artifacts/probes/mcp_era_live/, the decisive lines checked by
   the author): on 2026-07-28 as in the handshake era, for both clients,
   main conversation and subagents, `-p`/`exec` and TUI, every call
   matched its hook announcement and the hook came first, 4-22 ms, the
   first call after a reconnection up to 74 ms (logs/check_ids.txt;
   corrected after review R2, the author first wrote 4-22 ms alone). No client re-sends a `tools/call` after a
   transport error; after a handshake-era 404 both re-initialize and
   re-send a call the 404 kept from TAT, its announcement unspent. Claude
   Code on 2026-07-28 cancels (its timeout, `TaskStop`, Esc) by closing
   the stream, and does not wait for an answer; in the handshake era it
   sends `notifications/cancelled`. Codex signals no cancellation in
   either era (timeout, interrupt, Esc): the call runs on and its late
   result is delivered and discarded. This is no new loss (the author's
   first reading, withdrawn after the owner's question): the guarantee
   covers a call given up before the checkpoint, losses TAT cannot see
   are accepted (CONSTRUCT_DECISIONS 2026-10-02; CONSTRUCT_INTERACTION
   §3.4); the parent's interrupt is denied while its target has a call
   working (§7; the probe server ran with that denial off); TAT's
   time limits are twelve hours, `check_construct` returning a minute
   before; Codex's Escape and SIGINT bypass every hook and are accepted
   (§1, CLIENT_HOOKS.md §4). Claude Code does not notice a reset after the SSE
   headers, in either era, and waits out its tool timeout. Codex runs
   `server/discover` per thread; neither client re-lists tools despite
   `ttlMs: 0`; Codex sends `codex/sandbox-state-meta` (and
   `codex/sandbox-state`) when `server/discover` advertises it. In the
   handshake era both hold the GET stream, so the idle timeout never
   fired. 610-second calls survived on 2026-07-28 (SSE from 15 s, pings
   every 15 s). After -32022 the TUI falls back; Claude Code remembers no
   era across a reconnect or restart. Every 2026-07-28 request carries
   `io.modelcontextprotocol/clientInfo`. Also: Claude Code's TUI runs
   subagents in the background; its new default permission mode (auto)
   routes calls through a classifier, not measured against TAT's
   `allow`; Codex leaves `bwrap` processes behind. cslh19: scratch
   `~/tmp/tat_mcp_era_measure/` (1.2 GB) left, nothing installed outside
   it, no process left.
   *Checked against the design by the author (2026-11-01), no decision
   needed:* a reset after the SSE headers happens only when TAT's
   process dies (the drain answers calls in flight first), and under
   `isabelle TAT` the launcher then ends the client — SIGTERM, 10 s,
   SIGKILL to it and its descendants (MODULE_STRUCTURE §5); under
   `TAT_mcp` the client is the user's and the launcher prints the end.
   The TUI's background subagents are known (ACM, 2026-09-28: Escape
   reaches a foreground subagent only with
   `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`) and Escape is accepted
   (CONSTRUCT_INTERACTION §1). Codex's orphaned sandboxed commands are
   known (ACM, 2026-09-28: "in every abnormal case the subagent's shell
   command lived on as an orphan"), the launcher reaching no process
   already orphaned (MODULE_STRUCTURE §5); neither depends on the MCP
   era. TAT reads only `codex/sandbox-state-meta` from `_meta`, so
   `codex/sandbox-state` and `progress_token` change nothing but the
   logged `_meta` (decision 10 of the list below). Running: an Opus
   measurement of Claude Code's permission modes against TAT's settings
   (on cslh19), and an Opus audit of AoA's and Semantic_Embedding's MCP
   servers.
   *To discuss with the owner, one by one, after both:* (1) the client
   check per request, `client_connected` once, `[]` after a refusal, the
   first passing client kept; (2) a request without `clientInfo` refused,
   and its texts; (3) Codex's capability through `get_capabilities`; (4)
   whether TAT pins Codex's `mcp_2026_07_28`; (5) `get_tool_input_schema`;
   (6) `session_idle_timeout=None`, `max_sessions`; (7) the cancellation
   docs and tests; (8) whether a handshake-era stream dropped without a
   cancellation is among the losses accepted on 2026-10-02; (9)
   reading `_meta` on 2.3.0; (10) the reserved keys in logged `_meta`;
   (11) the measured facts for the modern era in ACM; (12) TAT and AoA
   ported together, the order, the shared `.venv`'s move to mcp 2.3 and
   `fastmcp` 4, the dependency declarations, the stdio stub; (13) an
   escaping exception as a JSON-RPC error on 2.3.0 (against MS:1504-1505);
   (14) the 4 MiB request limit; (15) the launcher sentence `TAT refuses
   this Codex session: …`; then what the two running studies bring.
   The AoA and Semantic_Embedding audit (2026-11-01; probes in
   contrib/Isa-Mini/ai-artifacts/probes/mcp2_session_audit/): neither
   server depends on the MCP session — AoA names the caller by its URL
   path `/mcp/<n>`, one per AoA `Session`; Semantic_Embedding likewise.
   Port: AoA 25-40 lines, Semantic_Embedding's HTTP server (its Codex
   driver's) 20-25; its ClaudeCode and DeepSeek drivers use the
   in-process `create_sdk_mcp_server`, which claude-agent-sdk ≥ 0.2.140
   ports itself, the CLI always using the handshake there. Found: 2.3.0
   drops the SDK's input validation against `inputSchema` (TAT validates
   itself, `validate_input=False`); AoA's `raise
   asyncio.CancelledError("connection lost")` (mcp_http_server.py
   2864-2865) on 2.3.0 ends every call on the session and the session
   (handshake) or answers 500 (2026-07-28); exceptions become JSON-RPC
   errors (as for TAT); unregistering an endpoint no longer cancels a
   2026-07-28 call; Semantic_Embedding declares neither `mcp` nor
   `uvicorn`; its Codex is pinned at 0.144.4, which has no 2026-07-28;
   `Agent/IsaMini_MCP/` fails to import on 2.3.0, unused. All three share
   one `mcp`, and TAT imports AoA, which imports Semantic_Embedding: the
   ports land before the environment moves, or with it, unless written
   for both majors (as claude-agent-sdk's `_mcp_compat.py`). Claude
   Code's era is decided by `MCP_PROTOCOL_NEGOTIATION` (`legacy` or
   `auto`, checked in the 2.1.316 binary) and, when it is unset, by
   remote flags (`tengu_mcp_protocol_negotiation_http`, a server
   denylist): `legacy` forces the handshake, `auto` skips the flags and,
   against mcp 2.3.0, gives 2026-07-28 (corrected after review R1; the
   author first wrote "never 2026-07-28"). Not caused by the upgrade,
   recorded: uvicorn 0.54 keeps the caller's context in requests (the
   move to mcp 2.3 keeps uvicorn 0.41.0, dry run checked); Claude Code's
   MCP idle timeout (300 s by default for HTTP servers, pings not
   resetting it) aborts AoA calls silent that long, AoA setting no
   per-server `timeout` (TAT sets 43,200,000 ms).
   Added to the list: (16) the SDK's input validation gone, for AoA and
   Semantic_Embedding; (17) AoA's `CancelledError` raise; (18) whether
   TAT and AoA set `MCP_PROTOCOL_NEGOTIATION`; (19) the ports for both
   majors or with the environment's move; (20) Semantic_Embedding's
   declarations and its Codex pin; and, apart from the upgrade, AoA's
   300-second idle timeout.
   Claude Code's permission modes against TAT (measured 2026-11-01 on
   cslh19, 2.1.316, 38 runs, fake API; ai-artifacts/probes/claude_permission_mode/):
   `-p` starts in `default`, the TUI in `auto` (remote flags at their
   built-in defaults; a real client fetches them). In `auto`, TAT's tools
   (hook `allow`), `TaskStop` (hook deny held) and the guarded Write/Edit
   never reach the classifier; Agent launches and subagent handbacks
   always do (a block refuses a launch, prefixes a handback); TAT's
   `allow: ["Bash"]` is dropped in `auto`, Bash then judged by the API's
   server-side check (`safeguards`) where the endpoint answers it; three
   blocks turn into refusals under `-p`. The billing notice (an endpoint
   giving no server-side verdict, i.e. a gateway) holds the first Agent
   launch in the TUI, not a TAT call. `permissions.defaultMode:
   "default"` in TAT's `.claude/settings.json` is honoured from the
   project, overrides a user's `auto`, and keeps every hook behaviour;
   `auto`/`bypassPermissions` cannot be granted from the project;
   `disableAutoMode: "disable"` removes auto outright. Also seen: the
   interactive client tries to `git clone` the official plugin
   marketplace, over SSH after HTTPS failed, likely offering
   `/home/xero/.ssh`'s public key to GitHub (refused; stopped with
   `CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL=1`); with long
   `TMPDIR` paths the sandbox failed to start ("Failed to create bridge
   sockets") and Claude Code ran on despite `failIfUnavailable`, every
   Bash refused (not investigated). Added: (21) whether TAT pins the
   permission mode; (22) the sandbox start failure; apart from the
   upgrade, the marketplace clone.
   *Decided (1), the owner, 2026-11-01:* in both eras every request is
   checked, name and version; `client_connected` is written once, at the
   first pass (no second record on a change); once a request is refused,
   every `tools/list` after it answers `[]`; `self.client` is set at the
   first pass only, with that record.
   *Decided (2), the owner, 2026-11-01:* a request without `clientInfo`
   (optional on 2026-07-28, `name` and `version` required within it, a
   malformed one answered 400 by the SDK) is a `ClientRefused`, recorded
   with an empty name and version, the agent answered the existing line
   `a client TAT does not serve connected`; the launcher prints, approved
   verbatim: `TAT cannot serve this client: it did not state its name and
   version; TAT requires claude-code 2.1.296 or newer.` (the client `-c`
   chose and its measured version). The Codex sandbox check's
   `client_params is None` case is then left only before `configure`, an
   internal error as now.
   *Decided (3), the owner, 2026-11-01:* `codex/sandbox-state-meta` is
   declared by overriding `Server.get_capabilities` (public; it builds
   both the `initialize` result and the `server/discover` answer), which
   replaces the `create_initialization_options` override; a test checks
   `server/discover` advertises it. Claude Code is unaffected (it
   declares nothing); Codex then also sends `codex/sandbox-state`, which
   TAT does not read. (The owner: weigh TAT's costs on the new protocol,
   not the SDK's possible future changes.)
   *Decided (4), the owner, 2026-11-01:* TAT pins neither client's era:
   no `MCP_PROTOCOL_NEGOTIATION` for Claude Code (its premise "it could
   force only `legacy`" was wrong — `auto` forces negotiation — and the
   decision stands, R1-3), no
   `features.mcp_2026_07_28` in Codex's config; TAT serves and is tested
   in both eras, the era of each request logged. AoA's own CLI: with
   AoA's items.
   *Decided (5), the owner, 2026-11-01:* TAT's `Server` gets
   `get_tool_input_schema=`, a lookup of the advertised schema in TAT's
   tool table (None for an unknown name), so the SDK's `Mcp-Param` check
   no longer runs `_list_tools` inside a 2026-07-28 `tools/call`: TAT's
   handlers run exactly for the client's own requests. (Checked: an
   unadvertised tool makes the SDK skip the check and dispatch, so a
   refused client still reads TAT's stopped line.)
   *Decided (6), the owner, 2026-11-01:* `session_idle_timeout=None` for
   the handshake era, so a session lives until its client ends or TAT
   stops, as on 1.26 (measured: a held GET stream keeps a live client's
   session from idling anyway; an expired one is re-initialized and the
   call re-sent, harmlessly); `max_sessions` stays at its default.
   *Decided (7), the owner, 2026-11-01:* cancellation itself is unchanged
   (body to its end, `given_up` at the checkpoint, mailbox kept); the
   comment at mcp_server.py:1026-1027 and MODULE_STRUCTURE §4.6
   (≈1506-1514) are reworded (the SDK answers once the handler returns
   in the handshake era, nothing on 2026-07-28); the three cancellation
   tests (test_mcp_server.py ≈660, ≈1115; test_hooks.py ≈282) check TAT's
   records instead of waiting for the SDK's answer, drop the SDK's private
   fields, and gain 2026-07-28 counterparts (a closed stream).
   *Decided (8), the owner, 2026-11-01:* no code change. A handshake-era
   response stream dropped without `notifications/cancelled` (on 1.26
   already) is invisible to TAT, so CONSTRUCT_INTERACTION §3.4's
   guarantee is worded precisely — the mailbox is kept for a call whose
   cancellation reached TAT before the checkpoint — with a sentence that
   such a drop happens only when the client exits, its messages then
   nobody's (2026-10-02), and that on 2026-07-28 the closed stream is the
   cancellation.
   *(9), the author's (the owner, 2026-11-01: implementation that keeps
   the design is the author's):* a call's `_meta` is read once, in the
   wire form (on 2.x from `ctx.params`), and `_extra` and `_dumped` go
   (amended after review R1; the author first wrote: on 2.3.0 `_meta` is
   a plain dict, and `_extra` returns it without the SDK's reserved keys).
   *Decided (10), the owner:* `_dumped` logs a call's
   `_meta` whole, reserved keys included, in the two records that carry
   it (`unannounced`; the sandbox refusal's `client_refused`) — since
   (9)'s amendment, the wire-form mapping itself, `_dumped` gone.
   *(11), (12), the author's:* ACM marks every existing fact as measured
   in the handshake era and gains the era runs on cslh19 (2026-10-31) as
   new entries (amended after review R2; the author first wrote: the
   cslh19 runs, the permission-mode study of 2026-11-01 included). The
   ports are written to run on both mcp majors (TAT with one module that
   reads the installed major; AoA and Semantic_Embedding leaving it to
   claude-agent-sdk's tool server), so TAT, AoA and
   Semantic_Embedding land one by one while the shared `.venv` stays on
   1.26; then the `.venv` moves to mcp 2.3 and `fastmcp` 4; then the 1.x
   branches go. Declarations: `mcp>=1.26,<3` in phases A and B,
   `>=2.3,<3` in phase C (TAT pyproject:30; Isa-Mini pyproject:80,
   recipe:333); Isa-Mini's and Semantic_Embedding's
   `claude-agent-sdk>=0.2.140`; Semantic_Embedding declares `mcp` and
   `uvicorn` (its `codex` extra). *Decided, the owner,
   2026-11-01:* `contrib/Isa-Mini/Agent/IsaMini_MCP/` (an unused stdio
   prototype, "WIP" 2026-03-12, referenced nowhere) is deleted, with the
   port.
   *(13), (14), the author's:* TAT lets no exception escape a handler
   (MODULE_STRUCTURE §4.6, the out-of-band hand-off), so 2.3.0 turning an
   escaping one into a JSON-RPC error changes only that paragraph's
   reason sentence; the 4 MiB body limit stays (a call's arguments are a
   model's output; `/hook` is TAT's own path). *Decided (15), the owner:*
   the launcher sentence `TAT refuses this Codex session: …` stays — its
   "session" is Codex's own (the user's run), true in both eras; the
   docs' "refuses the session" (CONSTRUCT_INTERACTION §8, MODULE_STRUCTURE)
   become "refuses the client, ending the conversation".
   *(16), the author's:* for AoA and Semantic_Embedding, argument
   validation and the mapping of an exception to `isError` come from
   `create_sdk_mcp_server`, which gives 1.26's texts on both majors
   (amended after review R1; the author first wrote: the handlers
   validate themselves with `jsonschema`). *Decided (17), the owner,
   2026-11-01:* AoA's `raise asyncio.CancelledError("connection lost")`
   (mcp_http_server.py:2864-2865) stays as it is — it happens only as AoA
   ends. *Decided (18):* AoA pins no era either, as TAT; the port's live
   AoA proof (a worker and a fork) checks the fork's prompt-cache reuse,
   and `MCP_PROTOCOL_NEGOTIATION=legacy` in `_CLI_ENV` is the remedy
   should it break.
   *The owner, 2026-11-01:* the task is the upgrade alone. Claude Code's
   permission mode (21), the sandbox start failure (22), AoA's
   300-second idle timeout and the marketplace clone are not the
   upgrade's: recorded above as found along the way, not discussed
   further until the owner takes them up. With that, every item of the
   upgrade is decided. The plan of the work:
   ai-artifacts/MCP2_UPGRADE_PLAN.md (revision 1, 2026-11-01), to be
   reviewed before any code changes (the owner).
   *Decided after review R1, the owner, 2026-11-01:* (R1-1) Claude Code's
   measured version rises from 2.1.296 to 2.1.316 (the handshake-era facts
   carried forward, as at the raise to 2.1.296; the live checks run on
   2.1.316). (R1-2) The protocol revision is logged as `protocol_version`
   in `client_connected`, `client_refused` and `call`, the records that
   open a request's trace; D4's wording relaxed accordingly ("the
   protocol revision of each request TAT records is logged"). (R1-3) D4's
   premise corrected — `MCP_PROTOCOL_NEGOTIATION=auto` does force
   negotiation, so TAT could force either era — and D4's conclusion
   stands: no pin. (R1-4) `ISABELLE_RPC_PYTHON` in the user's Isabelle
   settings becomes a default (`${ISABELLE_RPC_PYTHON:-…}`), so a phase-A
   run on the scratch interpreter really runs there. (R1-5) Phase C raises
   TAT's IsaMini floor and IsaMini's Isabelle_Semantic_Embedding floor to
   new releases carrying the ports, each version raised by 0.0.1.
   (R1-6) D1 relaxed: `tools/list` answers `[]` once the conversation has
   ended with a `ClientRefused` (the predicate `stopped()` already uses),
   with no stored flag — refusals decided at an announcement included.
   Applied in the plan's revision 2 (2026-11-02).
   *Decided after review R2, the owner, 2026-11-02:* (R2-1) D7 relaxed for
   the cancellation helper's 1.x branch only (phases A and B, deleted in
   phase C): it keeps today's lines — `session._request_id`,
   `CancelledNotification`, the 1.26 answer "Request cancelled" (code 0)
   awaited as the point where the cancellation has reached TAT; the
   tests' assertions read TAT's records on both majors. (R2-2) Should
   D18's live check fail, it is rerun once with
   `MCP_PROTOCOL_NEGOTIATION=legacy` in place of `auto` (paid, about
   $0.5–3): a fork that then reuses the cache puts `legacy` into
   `_CLI_ENV` within A2, before the move; one that still does not leaves
   `_CLI_ENV` unchanged and both runs go to the owner. *The owner,
   2026-11-02:* choices about documents and tests that keep the design
   are the author's; D18's live check is not weighed by its cost.
   Applied, with R2's author fixes, in the plan's revision 3
   (2026-11-02).
   *Decided after review R3, the owner, 2026-11-02:* (R3-1) D18 stands as
   written, a worker and a fork: Isa-Mini's
   `ai-artifacts/probes/ClaudeCode_Fork_Cache_Live.thy` is run until one
   run has both, at most five runs, five without a worker going to the
   owner; every run that forks is judged by the cache criterion (R2-2
   for a miss); a worker passes when its tool calls are answered on
   2026-07-28 without a transport error and its endpoint is registered
   and unregistered. *Decided (19), (20), the owner, 2026-11-02:* the
   entry "(11), (12)" above answers (19) and (20)'s declarations;
   Semantic_Embedding's Codex stays pinned at 0.144.4 for now, its
   upgrade to be discussed once this work is done. *The owner,
   2026-11-02:* AutoCorrode's MCP server,
   `contrib/AutoCorrode/ir/mcp_server.py`, imports `mcp.server.fastmcp`,
   absent from mcp 2.3.0, and is left as it is — none of the upgrade's
   servers, registered with no Claude Code configuration; after phase B
   it no longer runs on the shared environment.
   *Decided in phase A, the owner, 2026-11-02:* phase A starts; the
   Isabelle-backed suite and A1's live check may run even should
   `isabelle TAT_mcp` build a base heap. Then found: TAT's Scala side is
   not yet ported to the Isabelle2026 in `contrib/` (`tat.jar` fails with
   a `NoSuchMethodError` on `File.relative_path`, now `get_relative_path`;
   `tat.scala` has four compile errors against Isabelle2026), so neither
   runs on either mcp major. *Decided:* A1 is committed on the rest of
   the evidence (the plan's §9), and the Isabelle-backed cases and A1's
   live check run once TAT runs on Isabelle2026. Likewise for A2
   (decided the same day): Isa-Mini does not yet build on Isabelle2026
   (`addsimps`), and on Isabelle2025-2 the REPL server does not start
   (Semantic_Embedding's jar is built for Isabelle2026's Java), so D18's
   live check waits until Isa-Mini runs on Isabelle2026; A2 is committed
   on the rest. A3 followed (Semantic_Embedding 146852e), and MLML
   d7757729 moves the two submodules' pointers. *The owner, 2026-11-02:*
   phase B starts after a compaction.
   *Phase B done, 2026-11-02:* the shared `.venv` runs mcp 2.3.0 and
   `fastmcp` 4.1.4 (the versions before:
   ai-artifacts/venv_freeze_before_mcp2_2026-11-02.txt at the MLML root);
   TAT's, AoA's, Semantic_Embedding's and Isabelle-MCP's suites give the
   scratch environment's results (the plan's §9). The `isabelle-mcp`
   servers started before the move fail every tool call until their
   sessions reconnect them; restarting them is the owner's.
   *Phase C, the owner's start, 2026-11-02:* the code of the three
   packages runs on mcp 2 alone, TAT's `mcp_compat.py` deleted, the
   suites as in phase B (the plan's §9). *Decided, the owner, the same
   day:* the commits approved; IsaMini is not released before Isa-Mini
   runs on Isabelle2026 (its floor on Semantic_Embedding and TAT's on
   IsaMini wait with it); Semantic_Embedding 0.5.1 may be released unless
   it needs further tests first — the author's answer, that it does, in
   the plan's §9.
3. *Decided 2026-10-29:* the memory note (item 30) goes into the
   documents, not the memory: this plan's "Trust" section, and, with the
   rewrite and the implementation, CLUSTER_PLAN.md and the plugin
   documentation's conventions.
4. Plans to write, each for the owner: the Isabelle_RPC plan
   (`RPC_Listen`; a second listener opened from inside the host; §8;
   the attached host letting its connections unwind within about 30 s
   when its lifeline drops, §3 step 13, for which it leaves the process
   group Isabelle kills: TAT_STARTUP_PLAN.md §11), still to write. The
   proof-replay refactoring
   (contrib/auto_sledgehammer/ai-artifacts/PROOF_REPLAY_PLAN.md) and
   PROOF_TEXT's implementation plan
   (ai-artifacts/PROOF_TEXT_IMPLEMENTATION_PLAN.md) are written, revised
   2026-12-23 by the session "TAT framework", which carries them.
5. TAT_STARTUP_PLAN.md is rewritten and re-reviewed (revision 3,
   2026-12-23), nothing in it open. Then the rewrite of
   CLUSTER_PLAN.md from this file and the review's A1–A20 (A8 needs a
   probe in the REPL), with a focused review.
6. The second review (Workflow `wf_32640cc1-add`; the judge's report
   ai-artifacts/CLUSTER_REVIEW2_JUDGEMENT_2026-10-29.md), gone through
   with the owner item by item; then a focused re-review of what
   changed. *Decided:* B1 (§1.8; 2026-10-29); one callback per job
   (§1.8; the owner, 2026-10-30), its consequences open there; the run
   id, no job id (§1.8, §9); the worker id, 0 for the major, with
   `TAT_WORKER_ID` and the texts of §10.1 items 2, 3, 7 and 24 (§5.3;
   2026-10-30); T6 keeps its words, `as servant <worker id>`;
   CLUSTER_PLAN.md's T7 `TAT_servant requires TAT_SERVANT_LAUNCH to be
   set` becomes `TAT_servant requires TAT_WORKER_ID to be set` (approved
   2026-10-30; with the variable renamed on 2026-10-31, `… requires
   TAT_WORKER_PLACE to be set`); then (the owner, 2026-10-31) the worker
   presents its place, `TAT_WORKER_PLACE`, and the master gives its id at
   connection, `TAT_WORKER_ID` going (§5.3), item 2's text drops the
   environment, item 3's T7 becomes a log line; reports name their
   sender (§6.5; 2026-10-30); B2 and
   what is sent to one worker (§5.4; the author's design, approved
   2026-10-30); `Define`'s construction in one call (§1.8; 2026-10-30);
   A1, the goal's hash recorded at evaluation as `goal_hash`
   (PROOF_TEXT_PLAN.md §5, decision 2; 2026-10-30); A2, three levels of
   store access, `stored_proof` read only (PROOF_TEXT_PLAN.md §5, item 7;
   2026-10-30); A3, the replay parameter takes the record, the author's
   (item 7; 2026-10-30); A4, the store written at compile by appending,
   proof by proof, through `emit_auxiliary` and `Tree_Output` in place of
   compile hooks (item 8), and the compile's output in
   `<working directory>/theories/`, replaced whole (PROOF_TEXT_PLAN.md
   §6; 2026-10-30); A5, the ending (§3 step 13, §5.2, §5.4, item 25;
   2026-10-30); A6, `Cluster_Driver` and `_lost`, T5's third reason
   dropped (§4.2, §4.3, §4.5, §5.2, §10.1 item 7; 2026-10-30); A7,
   `_servant_launch` at the start, `Worker.environment` gone, the route
   default kept (§2, §4.3, §5.1, §8; 2026-10-30). A8 in part: Slurm's
   start (item 24; 2026-10-30); open, item 7 below. Then (2026-11-01):
   A9 is overtaken by item 7's every worker's `threads` its cores,
   `major.cores` ≥ 1 and `major.jobs`; A11 by one callback per job (a
   run passes the door once; after a loss the job starts again with a
   new run, and nothing a run finished is held in Python alone); B9 by
   `TAT_LAUNCH` (item 7). A10 (the owner, 2026-11-01): two AoA
   constructions per worker, as `CPU_Share(45)` with `overload` 0 gives,
   is accepted as the default everywhere, `overload` raising it (it
   applies to long jobs alone); the 45 % is to be measured on cslh19 (an
   AoA construction's CPU and memory, as the provers were); under the
   on-demand preset `major.jobs` defaults to `short_only`, as `prefer`
   defaults to `tightest` there. A12 (the owner, 2026-11-01): beside
   each operation's Version the scheduler keeps in memory the longest
   run time `_written` has received for it (the longest, so that a
   `Theory` beginning's cold import load is not hidden by a warm
   re-run); `_replay_cost` sums the run times of a worker's missing call
   steps, copies costing 0, and against a batch in flight diffs with
   the versions that batch leaves and adds its remaining time; §1.1
   reads "the replay reads nothing else; the scheduler keeps each
   operation's run time for `_replay_cost`". A13 (the owner,
   2026-11-01), in place of §7.4a's "a job queued longer … forces a
   start": a job past its maximum wait stops counting θ and room about
   to free, but still counts room on the way (a STARTING machine), so
   one waiting job starts one machine; a short job past `max_wait_short`
   forces a start only when the workers up or starting will not clear
   the backlog of short jobs within L plus 3 minutes (the owner's
   margin, a constant, not a setting), F's own computation over that
   horizon in place of T, recomputed at every tick. A long job gets no
   such margin (the owner, 2026-11-01, at the author's advice): room
   about to free is what made it wait, short jobs taking it first, so
   trusting it again could starve the long job. B5 (the owner,
   2026-11-01): a sample of L is (connection − decision) plus (the first
   job's `started_at` − that job's assignment), a worker given no job
   giving none; the warning's words stay, `<L>` now including that first
   replay. B7 (the owner, 2026-11-01): TAT's cloud-only ssh options add
   `-o ConnectionAttempts=<⌈start_timeout⌉> -o ConnectTimeout=5`, so ssh
   waits for a booting VM's sshd, an authentication failure still
   failing at once; until a VM has its id, its label is the machine's
   part of its workers' place. B8 (the owner, 2026-11-01): a VM is
   tagged at creation with its `template`, the template's resolved
   version, and its `machine_type` — what creation fixes — and a stopped
   one is reused only when these match the configuration, else deleted
   and made anew; only `keep_stopped: true` ever reuses one across
   conversations, and the keys passed at each start, or scoping the
   search (`region`, Azure's resource group), need no match. R1 (the
   owner, 2026-11-01): the scaling rule — S + F, the tick, L,
   `on_insufficient_resources`, `window`, `theta`, `max_wait_short`,
   `max_wait_long`, `startup_latency`, `shape_of_new_machine` abstract
   with no `None` case — moves to `On_Demand_Cluster_Driver` and its
   settings, a fixed preset refusing those keys as unknown;
   the queue and `fit` are `Cluster_Driver`'s, `Queued_Driver` merged
   into it (§4.2; the owner, 2026-12-23). R2 (the owner, 2026-11-01): the configuration is
   read with a `yaml.SafeLoader` subclass, `Core_Schema_Loader`, YAML
   1.2's core schema — `true`/`false` the only booleans, decimal
   integers (`010` is 10) and floats, no sexagesimals, no timestamps —
   so `time_limit: 24:00:00` stays text and an unquoted `no` is text a
   boolean key refuses; tried 2026-11-01 on PyYAML 6.0.3, its test the
   table of cases tried. R3 rejected (the owner, 2026-11-01): no
   fingerprint of a worker's session sources is compared; §4.4 stands.
   A14, B3, B4, B6, B10: the author's,
   the owner raising no objection (2026-11-01).
7. *Where the major runs* (the owner, 2026-10-30), to be designed: under
   SSH the master's machine — the major's — may be a host other than the
   RPC host's (a setting, the RPC host's machine by default); under
   Slurm the RPC host is on the login node and the major in a Slurm job;
   under the on-demand preset the master's machine is the RPC host's.
   So the RPC host is started first and the major started elsewhere,
   connecting back (the "outer wrapper" of 2026-10-29). Open with it: one
   Slurm job for every node, the major's included, or one job per node
   (item 24); what follows a node lost mid-conversation (A8's choice);
   whether every fixed-preset driver waits for all its servants before
   serving, or Slurm alone; the critical failure's words.
   *The owner, 2026-10-30:* both orders are supported — an Isabelle that
   starts the RPC host, and an RPC host started first that waits for an
   Isabelle. Once started, TAT looks whether the major is connected and
   starts it where the configuration places it if not (`Local_Driver`
   alike); an Isabelle connected first that is not on the configured
   machine is not the major and stays connected: **the launcher's
   Isabelle**, which holds the attached host's lifeline and is the one
   the launcher hears `TAT.serving` and `TAT.finished` from. `isabelle
   TAT` itself starts the RPC host first and then what the
   configuration says, the default configuration being the local
   cluster; it hands the Python side, through environment variables,
   the Isabelle it runs (its path) and how it was started (the base
   heap, `-d`, `-o`, the plugins), from which the major and the local
   servants are started. The draft: ai-artifacts/TAT_STARTUP_PLAN.md
   (2026-10-30), its open questions in its §9. Its review
   (STARTUP_REVIEW_JUDGEMENT_2026-10-30.md) A1 is the owner's decision
   above, carried out (the owner, 2026-10-31: already decided): the
   master begins the conversation — the configuration, the lock, the
   log, the ending, the `Conversation` and its driver — before any
   Isabelle starts; the major is then adopted (the Isabelle that began
   it) or started (a STARTING worker, provisioned with the servants,
   under Slurm in the one `sbatch`), a started major attaching as a
   servant does and reporting its plugins' Python packages; steps 6–10
   follow its attaching; the `Conversation` holds no connection of its
   own; a failed start or a loss of the major ends the conversation. The
   approved sentences this restates (§3's order, §5.1–§5.3 on the major,
   `Job_Driver.major`'s comment, ARCHITECTURE §9 and MODULE_STRUCTURE
   §4.6 on `launch_TAT`) change with the draft's rewrite. The review's
   A2 (the owner, 2026-10-31): its relaxation 1 is declined and the
   decisions above stand. Any Isabelle calling `TAT_Framework.start`
   may begin a conversation, whoever started it (the owner: a refusal
   gains nothing and closes off extensions). That Isabelle started the
   attached host, so it runs on the RPC host's machine: it is adopted as
   the major when the configuration places the major there, and is the
   launcher's Isabelle otherwise. The launch parameters (the Isabelle's
   path, the base heap, `-d`, `-o`, the plugins) reach the Python side
   in `launch_TAT`'s argument, read by ML as `getenv "TAT_LAUNCH"` (the
   name: the draft's Q8), as `TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS`
   travels; ML never assembles them, knowing only the sessions'
   resolved directories and the options' current values. A
   configuration that must start an Isabelle when no launch parameters
   arrived is refused at step 1: a `TAT_StartupError`, exit 2, before
   anything is touched (its words: the review's A9). The review's A3,
   its first half (the owner, 2026-10-31): heartbeats go to the major
   too, a major TAT started ending itself on their silence as a servant
   does, the major never judged by them (§5.4). Its second half (the
   owner, 2026-10-31): the RPC host learns of a dead machine or a cut
   network by TCP keepalive, set on its side of the connection of every
   worker on another machine — idle time about `heartbeat_interval`, the
   probes adding up to about `heartbeat_timeout` — with
   `TCP_USER_TIMEOUT` for data sent and never acknowledged; the
   connection closing is then a loss as any other (for the major, the
   conversation's end). An Isabelle process that dies on a living
   machine needs neither: its machine's kernel closes the connection,
   and Isabelle_RPC fails every call awaiting it (`rpc.py`,
   `_reader_loop`). A probe measures both cases at implementation. The
   line for a lost major is among the review's A9 texts. The review's
   A4 (the owner, 2026-10-31): the major's machine is written under a
   top-level key `major`, under SSH an entry of the node type, resolved
   and checked as the others are, SSH without its `host` running the
   major on the RPC host's machine (under Slurm it names no machine:
   A5 below). The major is a worker
   of its machine like any other: the machine's cores are split among
   its workers as §5.1's split does, the major first, and the major's
   command carries `threads` = its cores, as a servant's does: every
   worker's `threads` is its `Worker.cores` (the owner, 2026-11-01,
   dropping the distinction of 10-31 between the two for the major).
   The major's cores are its share, or the key `cores` of the `major`
   entry when written (`major_cores` moved there, the owner,
   2026-10-31), the machine's other workers then splitting the rest;
   `options` giving `threads`, or a `-o threads` on the command line,
   is overridden for the major as for servants. An adopted major's
   cores are the `threads` it reports when it connects. A major alone
   on its machine (a Slurm major's node) so runs all its cores, the
   draft's Q2 needing no rule of its own. This replaces the 10-28 rule
   (`major_cores` all the machine's cores, capped at Isabelle's own
   `threads`, `-o threads=32` to use 32) and §7.2's sentences on it, at
   the rewrite. `cores_per_node` in the `major` entry keeps its meaning
   elsewhere, the machine's cores to split. `cores` is at least 1 (the
   owner, 2026-11-01): "no job on the major", 10-28's `major_cores: 0`,
   becomes a value of the mode below. `workers_per_node` there counts the major, a worker
   like any other (the owner, 2026-10-31), so it means what it means on
   every entry; item 26's `Local_Driver` keys change with it, their
   behaviour not: `workers_per_node` defaults to 1, the major alone,
   and `cores_per_node` is the machine's cores, its physical ones by
   default, split among them. `major_short_only` moves under `major`
   as `short_job_only` (the owner, 2026-10-31), its meaning and its
   check unchanged; then (the owner, 2026-11-01) it widens into a mode
   of three values — every job, short jobs only, no job — the last
   taking over `major_cores: 0` and its check: `major.jobs`, `all` (the
   default), `short_only` or `none` (the owner, 2026-11-01). §10.1 item
   9's two reasons become (approved 2026-11-01) `No construction job can
   run: major.jobs is short_only but no servant machine can be started`
   and `nothing could ever run: major.jobs is none and no servant can be
   started`; item 5's condition is read alike. A major TAT starts is started through the driver's
   start hook, as the servants are, wherever it runs (the owner,
   2026-11-01, in place of the judge's framework-only start on the RPC
   host's machine): the framework offers helpers, and each driver
   handles its own case of a machine that is the RPC host's own (no
   `ssh`, no VM there). Names (the owner, 2026-11-01, open to the
   author's revision): the hook `start_workers` (was `start_servants`),
   the launch helper `_worker_launch` (was `_servant_launch`), and a new
   helper `_start_local(machine, workers)` starting, on the RPC host's
   machine, its watchdog with these workers — `Local_Driver`'s every
   start, SSH's when `major` names no `host`, a cloud driver's for the
   major's machine, never Slurm's. The draft's Q6 (the owner,
   2026-11-01): `single_host` and `Single_Host_Driver` go, the local
   cluster with its defaults (the major alone) taking their place —
   `TAT_CLUSTER=none` or no file included —, and `single_host` leaves
   §10.1 item 8's example list of cluster types. The review's A5 (the
   owner, 2026-11-01): under Slurm the major's node is no different from
   the servants' — the major is a worker of the job's first node, the
   `major` entry naming no partition or node size there — so a Slurm
   configuration has one group, and the one `sbatch` is a plain one, no
   heterogeneous job; the 10-29 `groups` list goes (item 24): its keys
   `partition`, `count`, `time_limit`, `sbatch_arguments` move to the
   top level, beside `cores_per_node` and `workers_per_node`, and
   `count` is the job's nodes, the major's included (the owner,
   2026-11-01). The start hook becomes `start_workers(workers:
   Sequence[Worker])` (the owner, 2026-11-01): any number of workers,
   each on its `worker.machine`, all of them at provisioning, one or one
   machine's at a restart; the driver groups them by machine — one
   `sbatch` for all (Slurm), an `ssh` (SSH) or a VM (clouds) per
   machine, `_start_local` (`Local_Driver`). Texts (approved
   2026-11-01): a Slurm machine's label is `job <job id>` while its job
   is pending — the bracket of T5 and of the waiting line listing a
   label once when several machines share it — and its node's name once
   the job runs (a replacement node's job alike); the time-limit T2′
   becomes `The Slurm job <job id> reached its time limit,
   <time_limit>; TAT stops. Set a longer time_limit in the cluster
   configuration <path>.`, printed only if the ending may ask Slurm why
   the job ended (the review's relaxation 4, settled below as
   `explain_loss`). The review's A6 is
   overtaken by §5.3 (the owner's 10-31 decisions): an Isabelle presents
   its place, the RPC host knowing which awaited place is the major's
   and answering id 0 for it, so 0 stays the major's (relaxation 3 not
   needed) and a major arriving after its conversation is refused as a
   servant is. The draft's Q7 (the owner, 2026-11-01): one tool for the
   major and the servants, `isabelle TAT_servant` renamed
   `TAT_worker` (the remote procedure `launch_TAT_servant` with it,
   `launch_TAT_worker`); §10.1 item 2's usage text becomes (approved
   2026-11-01):

   ```
   Usage: isabelle TAT_worker [OPTIONS]

     Options are:
       -l BASE      the base heap (default: ISABELLE_LOGIC="…")
       -d DIR       as Isabelle's -d: a further directory whose ROOT declares
                    Isabelle sessions
       -o OPTION    as Isabelle's -o: override an Isabelle system option
       -P THEORY    a theory declaring TAT plugins (repeatable)

     For TAT's cluster only: run one of a TAT conversation's Isabelle
     processes. TAT starts it on the machines of its cluster; it is not
     run by hand.
   ```

   and item 4's T7 `TAT_worker requires the base heap <BASE>, built and
   up to date on this machine; build it there first` (approved
   2026-11-01). The review's A7, its first half, is the owner's
   decisions carried out (§8's `RPC_Listen` of 10-28 and the RPC host
   first of 10-30): `isabelle TAT` and `TAT_mcp` always start TAT's own
   RPC host, which listens on `RPC_Listen`, else on `RPC_Host`, else on
   127.0.0.1 at a port the system assigns; `RPC_Host` stays the address
   Isabelle dials. Today's reading — `RPC_Host` set, `isabelle TAT`
   starting no host and its Isabelle dialling one started elsewhere —
   goes with the Isabelle the launcher no longer starts. Then (the
   owner, 2026-11-01, widening 10-28's "the user starts the host so"):
   the configuration's top level may also write `rpc_listen` and
   `rpc_host`, the RPC host's listening and dialled addresses, a
   machine's entry overriding `rpc_host` alone; where the configuration
   and the environment variable both give one and differ, TAT refuses
   at start step 1 (neither overrides the other); 10-28's rule that a
   listening address needs a dialled one applies to what results. In
   the Isabelle-first order the attached host keeps its own listener,
   and a written `rpc_listen` is opened beside it (author's). Texts at
   step 1, exit 2 (the owner, 2026-11-01): a listener that cannot be
   opened, `TAT cannot listen on <address>: <the system's message>`
   (approved); a conflict (approved): `TAT cannot use the <cluster>
   cluster: its <key> <a> conflicts with the environment variable
   <VARIABLE>=<b>`. The review's A8 is the owner's 10-30 decision
   carried out: before serving, any worker reaching LOST, for whatever
   reason, is a critical failure, restarts beginning only once TAT
   serves; the rule lives in the framework's wait alone. The draft's Q4
   (the owner, 2026-11-01): every fixed preset waits so (Local, SSH,
   Slurm), the on-demand one does not. The draft's Q5 (approved
   2026-11-01): T5's head, then `; TAT stops`, then T5's bracket —
   `Servant <worker id> on machine <machine> cannot be started:
   <reason>`, `… did not connect within <start_timeout> seconds`, `…
   was lost: <reason>` — and for the major `TAT's major Isabelle process
   on machine <machine>` (the owner's wording, 2026-11-01: the user
   meets the term `major` in the configuration) in place of `Servant
   <worker id> on machine <machine>`,
   the last of these being the lost major's line at any time (the
   review's A3); a Slurm job failing before its workers connect gives
   the `<reason>` `the Slurm job <job id> ended: <state>`. The review's
   A9 (2026-11-01): when the RPC host ends without its end message, or
   cannot start, the launcher prints `TAT's RPC host terminated: <rc>`
   (approved), then the last lines of the host's standard error, exit 2,
   in place of `Isabelle process terminated: <rc>`. The ending under
   `isabelle TAT` and `TAT_mcp` (the owner, 2026-11-01, in place of the
   second review's A5's one time bound there; the Isabelle-first order,
   with no terminal, keeps the bound): when the cluster has machines
   besides the RPC host's own, the launcher prints `Cleaning up the
   cluster (stopping its servants, releasing its machines). Press
   Ctrl-C to exit now; machines may then be left running.` (no "again":
   it also prints when no Ctrl-C started the ending), waits
   for `driver.close()` with no bound, then prints `The cluster is
   cleaned up.` and exits by the existing rule; a second Ctrl-C exits at
   once, exit 2, printing `Exiting without cleaning up; these machines
   may be left running: <labels>` (all three approved). The agents'
   line when the launcher ends the conversation (RENDER_BASELINES §4,
   approved 2026-11-01): `TAT has stopped: the user stopped it; this
   call did not complete. Stop now and call TAT no more. If another
   agent started you, tell it to stop as well; otherwise tell the user
   that TAT has stopped.` A2's refusal at step 1 (approved 2026-11-01):
   `TAT was started the wrong way for the <cluster> cluster: it must be
   started with isabelle TAT or isabelle TAT_mcp`. The review's
   relaxation 4, reshaped (the owner, 2026-11-01): when the major is
   lost, the framework first asks the driver, once and read-only, with
   a bound of about 10 s, `async def explain_loss(self, worker: Worker)
   -> str | None`, and only then enters the ending, with the driver's
   line if it gave one, else the lost major's line — so step 13's "no
   driver hook but `close()`" stands unchanged; only `Slurm_Driver`
   answers (`sacct -j <job id> -o State`, TIMEOUT giving the time-limit
   T2′), and item 24's per-servant `sacct` lookup goes, a time limit
   always ending the major too. The review's A10 (the owner,
   2026-11-01): `isabelle TAT_compile` keeps starting its own Isabelle
   (the Isabelle-first order; a compile has no agent, no cluster, no
   major), `tat.scala` writing the end, the exit code and the interrupt
   once, the source of the messages (the RPC host's pipe, or Isabelle's
   protocol messages) a parameter. The draft's Q8 (the owner,
   2026-11-01): one variable, `TAT_LAUNCH`, a JSON object (the working
   directory, the MCP port, the client, the base heap, `-d`, `-o`, the
   plugins); the `isabelle` executable is Isabelle's own exported
   `ISABELLE_TOOL` (lib/scripts/getsettings), a worker on another
   machine using its entry's `isabelle`. The draft's Q9 (the owner,
   2026-11-01): no shared file system is required; the working
   directory lives on the RPC host's machine alone (the Isabelle side
   uses its paths only to resolve import names, and writes only its own
   log), every machine needing its Isabelle, base heap and `-d`
   directories as §4.4 says; this holds once PROOF_TEXT turns AoA's
   store off at construction, so the cluster's implementation follows
   PROOF_TEXT's. The test harness's change
   (TEST_HARNESS_PLAN.md §1 item 1) is the author's (the owner,
   2026-11-01: documents and tests are the author's where the design
   does not change).
   *The owner, 2026-10-30 and 31, after the draft (to be folded into it
   once its review has reported):* every driver runs its Isabelle
   processes under **the watchdog**, `TAT_watchdog` (the owner's name,
   2026-10-31), one per machine: a Python program using the standard
   library alone, shipped with TAT's component, a process of its own so
   that it outlives what it watches (the owner: a watchdog sharing a JVM
   with its Isabelles would die with that JVM). Each Isabelle is
   still started by `isabelle TAT_servant`, one JVM per Isabelle as
   today (the owner: "不需要创新"), the watchdog its parent; that tool
   passes its Isabelle's `timeout_scale` (for the prover time limit
   below) and a boot's failure to the watchdog as JSON lines on its
   standard output. The watchdog watches memory and, when it nears its
   limit, kills and restarts a servant, the restarted servant
   reconnecting; the major is never restarted. It also watches external
   prover processes (Sledgehammer leaks orphaned SMT solvers): those
   running far beyond their time limit, and those using too much
   memory, are killed. The memory watched is the user's own quota and
   use (the owner, 2026-10-30, in place of the whole machine's): the
   nearest cgroup up from the watchdog's that sets a memory limit (a Slurm
   job's, a user's systemd slice), its use (`memory.current`, or v1's
   `memory.usage_in_bytes`, less the reclaimable `inactive_file`) against
   its limit (`memory.max`, or v1's `memory.limit_in_bytes`); with no
   limit on any level, the machine's (`MemAvailable` against
   `MemTotal`). Two thresholds (the owner, 2026-10-30):
   `memory_prover_kill_at` (0.90: external prover processes killed,
   largest first) and `memory_restart_at` (0.95: the servant using most
   with its children killed and restarted), each crossed at the lower
   of its fraction and the limit less 2 GiB; read every 0.5 s; emergency
   kills by SIGKILL.

   *The major's machine* (decided by Fable on the owner's word, agreed
   by the owner, 2026-12-23). Servants share it under
   `local`, and under `ssh` and `slurm` with `workers_per_node` ≥ 2. The
   watchdog acts there as on every machine, the major alone exempt:
   - at `memory_prover_kill_at`, the listed provers of its places, the
     major's included, largest first;
   - at `memory_restart_at`, the servant using most, one at each reading
     while the use stays at or above it;
   - never the major, nor anything the watchdog did not start (the RPC
     host, the launcher's Isabelle, the client);
   - when the use there is at or above `memory_restart_at` and neither a
     listed prover nor a servant is left, it reports a warning (§10.1
     item 12), once as this begins, and again only after the use has been
     below `memory_prover_kill_at`.

   *The last guard:* the watchdog raises `oom_score_adj` (an unprivileged
   user may raise it): provers 1000, servants 900 (the owner, 2026-12-23),
   the major left at 0, so that a kernel kill taking us
   by surprise falls on a prover, then a servant, never first on the
   major. The value counts as that many thousandths of the memory
   allowed, added to a process's use: at 500 a major using more than a
   servant by half the memory would go first. The price of 900: a large
   servant may go before a small prover.

   *What an Isabelle leaves behind* (the owner, 2026-12-22;
   contrib/isabelle-base-features/ai-artifacts/BASH_PROCESS_LEAK_PLAN.md
   §7, D2): at every end of an Isabelle it started, one it killed
   included, the watchdog kills by SIGKILL every process of this user
   whose environment holds that Isabelle's whole `TAT_WORKER_PLACE`,
   rescanning until none is left, and only then starts it again.

   *Restarts* (the owner, 2026-10-31): the watchdog waits by the
   place's `restart_backoff` and, on every machine, until the use is
   below `memory_prover_kill_at` (the owner, 2026-12-23: a servant
   started on a full machine would be killed at the next reading), and
   never gives up, so T5's `restarting in <n> seconds` is the earliest
   time; the master accepts every
   servant that connects again, dismissing none, and writes T5 with the
   approved tail `; restarting in <n> seconds`, counting the place's
   losses as the watchdog does; past `restarts_per_hour`, a place
   restarted by its watchdog still connects but counts for T2′ as one
   that cannot be started until it stays up, so that every place looping
   still stops TAT with its reason (one held back for memory is not at
   its cap); the master's own starts (`ssh`, a VM,
   a further `sbatch`) keep the cap as before.

   *Reports to the user* (decided by Fable on the owner's word, agreed by
   the owner, 2026-12-23): the RPC host sees only a connection close, so
   the watchdog tells it why, after it has acted; no kill waits for the
   network.
   - One remote procedure of the RPC host's, called at the address the
     watchdog's Isabelles dial (`RPC_Host`): connect, one request, the
     answer, close. Its argument is data — the place, what was done, the
     figures —; the RPC host finds the conversation by the place (§5.3)
     and writes the sentence.
   - T5 stays as it is, `connection closed` included; the report is a
     warning of its own in the conversation's log, echoed as T5 is,
     normally right after it.
   - Two reports: a servant killed for memory (§10.1 item 11), and the
     warning above (item 12). An Isabelle that ended by itself goes
     through the same call into the log alone, with no warning; a
     prover's kill is not reported.
   - A servant killed before it connected has no worker id when its
     watchdog had restarted it: that report goes to the log alone
     (*author's*).
   - A report whose place no conversation awaits is ignored; one not
     delivered within a few seconds stays in the watchdog's own log.

   *Provers.* The prover watch kills
   only processes of a list (the owner, 2026-10-31), matched by the
   executable's base name (`/proc/<pid>/exe`; zombies skipped): by
   default the provers Isabelle2025-2 started on cslh19 on 2026-10-31
   under Sledgehammer's default prover set — the one auto_sledgehammer
   uses (`auto_sledgehammer_params` empty) — and the `smt` method:
   `eprover`, `vampire`, `SPASS`, `zipperposition`, `cvc5-bin`, `z3`,
   `veriT`, each from its Isabelle component under `contrib/`. Measured
   there, per process at most 4 s and up to 2.4 GB (veriT; z3 1.1 GB).
   Isabelle's Naproche component also runs a server under each Isabelle
   for that Isabelle's whole life; it is not on the list. The list is a
   setting, `prover_executables`, with these defaults (the owner,
   2026-10-31). A listed process using more than `prover_memory_limit`,
   8 GiB by default (the owner, 2026-10-31), is killed. The names are the
   same in Isabelle2026's components (checked 2026-12-23).

   *A prover's time* (the owner, 2026-12-23, settled with the session
   "process killer"): a listed process older than `prover_time_limit` ×
   its Isabelle's `timeout_scale` is killed, the setting 600 s by
   default; its age is read from `/proc/<pid>/stat`.
   - It is a second line (the owner, 2026-12-22: 「多重保护不好吗」). The
     first is outside TAT: an SMT solver auto_sledgehammer starts under a
     limit carries its own, 10 s longer, and Isabelle's bash-process
     server ends a process whose caller gave it up
     (BASH_PROCESS_LEAK_PLAN.md §3, §4).
   - 600 s is above every prover's own limit under TAT's defaults, at
     every scale: the longest is the replay of a stored proof, 2 × its
     recorded time + 3 s, that time at most the 180 s of the search's
     last verification, and the solver's own 10 s more: 373 s ×
     `timeout_scale`. A configuration that gives provers more raises
     `prover_time_limit` with it.
   - The price: a `by smt` with no limit of its own, in a theory a
     servant loads, is killed past it, and that load fails.
   - Nothing reports a limit: the hook `set_prover_time_limit_hook`, the
     protocol message `TAT.prover_time_limit` and `env`'s
     `report_prover_time_limit`, approved on 2026-10-31, are not built.

   *The tool.* The watchdog is an Isabelle script tool of TAT's
   component, invoked as `isabelle TAT_watchdog …` (the owner,
   2026-10-31): the same call on every machine, Isabelle's settings set
   (`ISABELLE_TOOL` starts `TAT_servant`), no JVM of its own. Written in
   Python, standard library alone (*author's*, the owner leaving it to the author): it
   multiplexes its servants' JSON lines, exits and timers, parses
   `/proc` and cgroups v1 and v2, and is tested with pytest against
   fabricated `/proc` and cgroup trees. A servant the watchdog started
   again presents its place, `TAT_WORKER_PLACE`, and the master gives it a
   new worker id (§5.3; the owner, 2026-10-31).

   *Settled 2026-12-23:* the tool's usage text (approved by the owner;
   TAT_STARTUP_PLAN.md §12); a cloud driver's `major` entry takes
   `workers_per_node`, so that servants may run on the major's machine
   there too (a Fable agent, on the owner's order).

### 10.1 Texts (each the owner's, line by line)

1. *Approved 2026-10-29:* Q3 — the tool list's line for `TAT_servant`:
   `for TAT's cluster only: serve a TAT conversation's construction jobs
   and evaluation jobs` (the owner's terms, 2026-10-29, for every text
   the launcher and the servant print).
2. *Approved 2026-10-29:* Q3 — `isabelle TAT_servant -?`'s usage text:

   ```
   Usage: isabelle TAT_servant [OPTIONS]

     Options are:
       -l BASE      the base heap (default: ISABELLE_LOGIC="…")
       -d DIR       as Isabelle's -d: a further directory whose ROOT declares
                    Isabelle sessions
       -o OPTION    as Isabelle's -o: override an Isabelle system option
       -P THEORY    a theory declaring TAT plugins, loaded as the master
                    loads it (repeatable)

     For TAT's cluster only: serve a TAT conversation's construction jobs
     and evaluation jobs. TAT starts it on the machines of its cluster; it
     is not run by hand.
   ```

   (*Revised 2026-10-31*, approved by the owner: the environment the
   tool needs is TAT's own convention, not the user's to know, so the
   text no longer names it; §5.3.)

   `-l`, `-d` and `-o` read as `isabelle TAT_mcp`'s do (src/scala/tat.scala).
3. *No longer an approved text (the owner, 2026-10-31):* a servant whose
   place no conversation awaits writes a line to its own log and exits
   2, its watchdog then stopping (§5.3); the line is the author's, being
   read only by whoever reads that machine's logs. (It replaced
   `Launch <id> is not one this conversation started`; `No TAT
   conversation serves <working directory>` stays dropped.)
4. *Approved 2026-10-29:* Q4 — T7 `TAT_servant requires the base heap
   <BASE>, built and up to date on this machine; build it there first`
   (the servant checks its heap, never builds it: the review's A17).
5. *Approved 2026-10-29:* T2′'s third sentence becomes `No servant is
   left to run <what>, and none can be started (<n> failed starts in
   the last hour); TAT stops.`, `<what>` `the construction jobs` or
   `the evaluation jobs`. Its condition (the owner, 2026-10-29): a queued
   job that no worker up or starting can take — the major included,
   "can take" meaning the job's kind is allowed there and its load fits
   the worker empty, not that it has room now — while the driver can
   start none: a fixed preset's servants all at their hourly restart
   cap, an on-demand driver's starts failing up to the same cap. So TAT
   stops only where the major is ruled out (`major_short_only` for
   constructions, `major_cores: 0` for all) and no servant can come;
   otherwise it goes on with the major. (The run-time counterpart of
   item 13.) (A new T2′ for a Slurm time limit
   is approved: §10.3, item 24.)
6. *Approved 2026-10-29:* T4 becomes `Cluster: <cluster>, <summary>
   (<file>)` — `, <summary>` left out when the summary is empty — or, with
   no configuration file, `No cluster configured` (unchanged). `<cluster>`
   is the configuration's `cluster:`, `<summary>` the driver's
   `summary()` (§4.3). The built-in summaries: `single_host` empty;
   `local` `<n> local servants` (`no local servants` for 0); `ssh` `<n>
   servants on <m> hosts`; `slurm` `<n> servants on <m> nodes, asked of
   Slurm`; `ec2` and `azure` `<machine_type>, <min> to <max> machines`.
   E.g. `Cluster: ec2, c8g.8xlarge, 1 to 6 machines (/home/u/.isabelle/etc/TAT_cluster.yaml)`.
7. *Approved 2026-10-29:* T5, warnings in the conversation's log (echoed
   by the launcher without a client). The framework says what happened,
   the preset what follows, then the machines:
   - `Servant <worker id> on machine <machine> was lost: <reason>` —
     `<reason>` `heartbeat missed` or `connection closed` (the owner,
     2026-10-30: `reported gone by the cluster` dropped, §4.5);
   - `Servant <worker id> on machine <machine> did not connect within
     <start_timeout> seconds`;
   - `Servant <worker id> on machine <machine> cannot be started:
     <reason>` — `<reason>` the error `ssh`, `sbatch` or the cloud gave,
     verbatim (the owner's revision, 2026-10-29: "on machine",
     "cannot");
   - the preset's tail: the fixed one `; restarting in <n> seconds` or
     `; not restarted: <restarts_per_hour> restarts in the last hour`;
     the on-demand one, below `min_machines`, `; replacing it in <n>
     seconds` or `; not replaced: <restarts_per_hour> failed starts in
     the last hour`, and otherwise nothing;
   - then ` [machines up: <labels>; starting: <labels>]` (the owner's
     revision, 2026-10-29: in brackets, after a space) — the labels of
     the servant machines with a CONNECTED or DRAINING worker, then of
     those with only STARTING ones, `none` for an empty list, the master
     never counted (the owner: list them, not count them; the author: at
     most 10 each, then `and <n> more`).
   `<worker id>` is the servant's worker id, counted from 1 within the
   process, minted when the `Worker` is made, before its servant runs
   (§5.3). `<machine>`
   is `Machine.label`, a short string the driver sets: an SSH host
   (`cn-05`), `job 4815162` (Slurm), an EC2 instance id (`i-0abc123`), an
   Azure VM's name (`tat-servant-3`), `local` (`Local_Driver`). E.g.
   `Servant 7 on machine cn-05 was lost: heartbeat missed; restarting in
   30 seconds [machines up: cn-06, cn-07; starting: none]`.
   And, from an on-demand driver alone, when the start-up latency
   exceeds a third of the window (§7.4a): `Starting a servant
   (<machine_type>) takes <L> seconds. The cluster may not keep up with
   a backlog` (the owner's wording).
8. *Approved 2026-10-29:* the old T7 `The cluster configuration names
   the kind <kind>, which no module registers` becomes a reason of the
   approved `TAT cannot read the cluster configuration <path>: <reason>`:
   `TAT cannot read the cluster configuration <path>: unknown cluster
   type <cluster> (known: <names>)`, `<names>` the built-in types and
   those a `module:` registered (e.g. `single_host, local, ssh, slurm,
   ec2, azure`). The old T7 `… asks for <n> servants, but the cluster
   runs at most <m>` is dropped: no driver asks for a number of servants.
9. *Approved 2026-10-29:* the reasons, at start step 1, exit 2.
   - After `TAT cannot read the cluster configuration <path>: <reason>`:
     `invalid YAML at line <l>, column <c>: <the YAML parser's message>`;
     `unknown key <location>`; `missing key <location>` (a missing
     `max_machines` or `time_limit` among them); `<location>: <pydantic's
     message>` for a value of the wrong type; `unknown cluster type …`
     (item 8). Locations as `nodes.0.cores_per_node`; several errors
     joined by `; `, all reported at once.
   - After `TAT cannot use the <cluster> cluster: <reason>` (a `check`):
     `No construction job can run: major_short_only is turned on but no
     servant machine can be started` (the owner's wording: "construction
     jobs" is the name, not "proof constructions"); `nothing could ever
     run: major_cores is 0 and no servant can be started`; `host <host>
     is listed twice`; `<location> has more workers_per_node (<w>) than
     cores_per_node (<c>)`; `no isabelle is specified on <location>`;
     `min_machines (<a>) is above max_machines (<b>)`; `cannot reach
     <host> over ssh: <ssh's message>`; `<host> has no executable <path>`;
     `Slurm refuses <location>: <sbatch's message>`; `AWS refuses: <AWS's
     message>` (Azure alike).
   - A cloud VM that `ssh` refuses is the start-failure T5 (item 7) with
     a hint: `Servant 12 on machine i-0abc123 cannot be started: ssh:
     Permission denied (publickey); check ~/.ssh/config against the
     template's user and key [machines up: none; starting: none]`.
10. *Approved 2026-10-30:* the launcher's line while a fixed cluster's
    provisioning waits for its servants, printed whenever the count
    changes: `Waiting for the cluster: <k> of <n> servants connected
    [machines up: <labels>; starting: <labels>]`, the bracket as T5's.
11. *Approved 2026-12-23:* a servant the watchdog killed for memory, a
    warning as T5 is (§10.0 item 7): `Servant <worker id> on machine
    <machine> was killed by TAT's watchdog because memory ran low: <used>
    of <limit> GiB in use, <its use> GiB by this servant. It restarts when
    memory allows. If this recurs, lower workers_per_node for this
    machine.` The figures have one decimal.
12. *Approved 2026-12-23:* nothing left to kill on the major's machine, a
    warning alike: `Memory is running out on machine <machine>: <used> of
    <limit> GiB in use, <the major's use> GiB by TAT's major Isabelle
    process, and no prover or servant is left to kill. If it runs out, the
    system may kill the major, which ends the conversation.`

### 10.2 The framework's design (all decided, 2026-10-28 and 29)

10. *Decided 2026-10-28 (§4.3):* `_spawn`, its implementation the
    author's.
11. *Decided 2026-10-28 (§4.3, §5.1, §7.2):* `Machine`, room per
    machine, the machine's cores the driver's figure; `major`, `machines`,
    `workers` and `Machine.workers` read-only. *Revised by the owner the
    same day (§5.1, §7.2):* a worker's cores are its own, exclusively,
    its Isabelle's `threads`; room per worker, `capacity(worker)`; `fit`
    picks a worker directly; `Machine.cores` derived, the sum of its live
    workers' cores; `Machine_Shape` unchanged; a machine's
    `cores_per_node` split among its `workers_per_node` (SSH per host,
    Slurm per group, EC2 per instance), as evenly as possible, more
    workers than cores refused; `Machine_Shape` lists
    its workers' cores, its `cores` their sum; a job fits a new machine
    by its largest worker and is sized on the mean (the owner).
12. *Decided 2026-10-28 (§7.1):* `shape_of_new_machine` and
    `Machine_Shape`, later the list of its workers' cores (item 11). Its
    first form was
    `new_worker_cores()`, restated for machines: the driver states
    the machine it would start — its cores (M) and the cores of each
    worker on it — so that `CPU_Share` jobs are sized before placement;
    a job larger than that is left out of S (report §4). `EC2_Driver`
    answers its one servant machine shape (§10.3); M is a servant
    machine's cores, never the master's, which may be much smaller.
13. *Decided 2026-10-28 (§8):* the preset's `check` refuses a
    configuration under which a job of some kind could never run.
14. *Decided 2026-10-28 (§7.1, §7.4):* `missing_cores`, and the call at
    every evaluation that finds it above 0.
15. *Decided 2026-10-28 (§7.2):* `fit` in two passes, plain room first;
    no general exception for the major. The owner asked whether the
    major may get a measured priority and accepted the author's rule — a
    short job's first pass also takes the major's overload room when
    every servant with plain room would replay longer than the job runs —
    pending an Opus team's discussion (Workflow `wf_12cabde8-7cb`, report
    ai-artifacts/MAJOR_PRIORITY_TEAM_REPORT_2026-10-28.md, never
    committed); its result goes to the owner before the plan records it.
    The team (2026-10-28) recommends instead: the major takes the short
    job when its expected wait is shorter than the replay of the servant
    the first pass picks — overload room on the major is a queue in
    Isabelle (at most `threads` jobs run; TAT forks each at priority 0,
    served oldest first), not a slowdown — plus six changes (report §3)
    and four questions (report §4), all before the owner. A check's
    expected duration exists (the owner's correction, 2026-10-28): the
    stored proof carries the thread CPU and wall times of its replay,
    which AoA measures when it finds the proof (`_PRODUCT` in
    std/common.py; TAT_Proof_Obligation.ML), stored with it, so proofs
    loaded from the store have them too; §6.1 now says so. Every
    evaluation job now states its expected duration, and the
    team's "never ends" for a job past its expected end becomes "ends by
    2 × expected + 5 s" (§6.1, the owner, 2026-10-28). The rule is
    adopted (§7.2, the owner, 2026-10-28), with the report's §3 items 1–4
    (§7.2, §6.5, §7.4a, §4.3; item 5, a wording, in §6.1), and §6.5's
    design. The report's §4: the rule has no memory, for now (the owner);
    urgency inside Isabelle's queue is not done, for now (the owner; every
    TAT job is forked at priority 0, served oldest first; Isabelle
    priorities below 1000 only reorder its queue, 1000 and above may
    exceed `threads`). The major's thread count: `major_cores` capped at
    it, the cap told in the log alone (§7.2, the owner, 2026-10-28). The
    owner then asked for Isabelle's priorities after all: each job forked
    at its urgency − 10 (§6.2, the owner, 2026-10-28).
16. *Decided 2026-10-28 (§7.4a, "Starting and releasing machines"):* all
    six details, `tightest` the default under the on-demand preset alone.
    New from the owner, decided the same day: `min_machines`, 1 by
    default, with its five rules.
17. *Decided 2026-10-28 (§7.4a, "Cadence and limits"):* a 10 s tick; the
    denominator max(T − L, T/4); a warning when L > T/3 (its text: §10.1);
    `max_machines` required, no default; `max_starts`, 3 scaling starts
    in any 10 minutes by default; `machines_allowed_to_scale_up()`.
18. *Decided 2026-10-28 (§8, "The settings of the two cluster
    presets"):* `Cluster_Settings` and its keys (with `cores_per_node`
    and `workers_per_node`, item 11). Open, found while
    explaining `rpc_host` (the address servants dial, never 0.0.0.0): how
    the master's RPC host listens for servants on other machines — today
    it listens on 127.0.0.1 alone (an attached host, Isabelle_RPC
    Tools/RPC.ML) or where a fixed `RPC_Host` says, and a host on every
    interface answers anyone who reaches the port. `RPC_Host` today is
    read as a connect address by Isabelle (RPC.ML `addr_mode`) and as a
    listen address by an externally launched Python host (launcher.py).
    Discussed 2026-10-28, before the owner: by default the master listens
    for a servant on the local address the kernel routes toward that
    servant's machine (a UDP `connect`, which sends nothing; measured), and
    the servant dials that same address, so listening and dialling
    coincide; `rpc_host`, optional and per machine, only where an address
    translation stands between them. The owner proposes an environment
    variable `RPC_Listen` in Isabelle_RPC, the address an externally
    launched host listens on, falling back to `RPC_Host`. No
    authentication (the owner, 2026-10-28; the "Trust" section). All
    decided 2026-10-28 (§8, "Where the master listens for servants"),
    save the Isabelle_RPC plan it needs.
19. *Decided 2026-10-29 (§4.2):* `Local_Driver` is a built-in driver,
    `cluster: local`, documented for users, besides serving the tests.
20. *Decided 2026-10-29 (§1.8):* the review's A2, replacing the approved
    one replay before `_run` and the task variable.
21. *Decided 2026-10-29 (§1.8):* the review's A20 — `isabelle_driver.call`
    keeps its name, in place of the approved rename to `_call`, which the
    connection-level `_call` already holds.
22. *Decided 2026-10-29 (§4.4):* no heap digest is reported or compared.

### 10.3 The drivers (all decided, 2026-10-28 and 29; the settings tree under item 25)

The owner, 2026-10-28: the configuration of the EC2, SSH and other
drivers states how many workers each machine runs. SSH allows machines
that differ: each host is described, with the workers it runs. EC2
assumes every servant machine is the same, while the master's machine
may be much smaller.

23. `SSH_Driver`. *Decided 2026-10-29 (the owner):*
    - a node's keys: `host`, `cores_per_node`, `workers_per_node`; overriding the top
      level: `isabelle`, `directories`, `options`, `environment`,
      `rpc_host`; and `ssh_options`, extra arguments to `ssh`, at the top
      level or per node;
    - a servant starts as `ssh -o BatchMode=yes <ssh_options> <host> env
      RPC_Host=… TAT_WORKER_PLACE=… <isabelle> TAT_servant …` — the
      variables in the remote command, `ssh` forwarding none by default;
      `BatchMode` makes a host that wants a password or a host-key
      answer fail instead of waiting;
    - a servant lives by its connection to the master, not by the `ssh`
      process: dismissed on release (T6), ended with the conversation; an
      `ssh` failure or no connection within `start_timeout` is a failed
      start, restarted under the backoff and the hourly cap;
    - `check`, at start step 1, runs `ssh <host> test -x <isabelle>` on
      every node at once, 30 s each, and refuses naming the host and the
      path: a node unreachable or misconfigured shows at once;
    - nothing is ever shut down: a node is a `Machine` the driver does
      not own ("千万别关机").
    - before each start, what a previous start or run left on the node
      is killed. Each worker has a **place** (§5.3; formerly "slot name"),
      stable across runs of one working directory — derived from the
      master's host and the working directory, one conversation holding
      a working directory at a time (start step 2) — carried as the
      environment variable `TAT_WORKER_PLACE` every descendant inherits;
      before a start, a script over `ssh` finds this user's processes
      whose environment holds the place (`/proc/<pid>/environ`), sends TERM, then KILL
      to what remains. Process groups and sessions cannot do it:
      Isabelle's `bash_process` calls `setsid` for the processes it
      starts (contrib/bash_process-20240326/bash_process.c, lines 53,
      98), so the Poly/ML process leaves the session `ssh` started.
      Linux nodes only; tested on cslh19 in the implementation phase
      (item 29).
24. `Slurm_Driver`. *Decided 2026-10-30 (the owner), over what follows
    where they differ:* the RPC host runs on the login node, and the
    major never does — no heavy Isabelle on a login node: the major runs
    in a Slurm job too (where the major runs: §10.0 item 7). Having
    submitted, the master waits, with no bound, until every node has
    started and its servants have connected, and only then serves
    (`TAT.serving`, so the client starts then), printing §10.1 item 10's
    line; a start that fails during that wait is a critical failure; a
    resubmission, should one ever be added, releases every node of the
    submission and asks for all of them again. One `sbatch` asks for
    every node at once, the major's included (the owner, 2026-10-30, in
    place of one job per node below; TAT_STARTUP_PLAN.md §9 Q1). The job
    runs with `--no-kill`: a node that fails mid-conversation leaves its
    slot empty and the job, the major's node included, carries on (the
    owner, 2026-10-30); whether a further `sbatch` then asks for a node
    to fill it is the setting `request_replacement_nodes`, at the top
    level, on by default (the owner, 2026-10-31, as 10-29's "a lost one
    asked for again"): one node of the failed node's group, its time
    limit the lower of the group's `time_limit` and what remains of the
    conversation's job, named by the conversation's part of the place so
    that the ending and the leftover cleanup find it, a start of the
    master's own under `restarts_per_hour`, never holding up serving; its
    watchdog's workers have places of their own.
    *Decided 2026-10-29 (the owner):*
    - the fixed preset: `count` nodes per group asked for at
      provisioning and held for the whole conversation, a lost one asked
      for again; Slurm's queue makes on-demand scaling too slow;
    - `groups`, each: `count`, `cores_per_node` (`--cpus-per-task`),
      `workers_per_node` (1 by default), `partition`, `time_limit`,
      `sbatch_arguments`; overriding the top level as an SSH node does:
      `isabelle`, `directories`, `options`, `environment`, `rpc_host`;
    - one `sbatch` job per node, named by its place (item 23),
      whose script runs the servant: the Isabelle process is the
      job, the job ending when its servants do; `sbatch` returns at once
      and the servant connects back;
    - leftovers: `scancel --name=<the conversation's part of the place> --user=$USER` before a start;
    - `check`, at start step 1: `sbatch --test-only` per group, refusing
      with the group named;
    - time limits: no replacement ahead of the limit, since a new
      allocation may wait long; the user sets a limit long enough, and a
      servant ended by its time limit stops TAT with a critical error.
    - `time_limit` is required, `check` refusing a group without it;
    - a lost servant's job is looked up with `sacct -j <job id> -o
      State`: TIMEOUT stops TAT with the critical error; any other end
      (a node failing, preemption) is a loss, asked for again as the
      fixed preset does;
    - `cores_per_node` and `workers_per_node` are the names in every
      driver;
    - the critical error's text, a T2′ (approved 2026-10-29): `The Slurm
      job <job id> of servant <worker id> reached its time limit,
      <time_limit>; TAT stops. Set a longer groups.<i>.time_limit in the
      cluster configuration <path>.` — `<worker id>` as in T5,
      `<time_limit>` as the configuration writes it, `groups.<i>.…` the
      location as configuration errors give it.
25. `EC2_Driver`, and with it `Cloud_Driver` and `Azure_Driver`.
    *Decided 2026-10-29 (the owner):*
    - a layer `Cloud_Driver(On_Demand_Cluster_Driver)` between the
      on-demand preset and each cloud, holding what no cloud changes;
      `EC2_Driver` and `Azure_Driver` under it, both in the first
      version; each cloud implements a small set of hooks (create VMs
      with tags, start, stop, delete, find by tag, a VM's state and
      private address, a machine type's cores, a permission dry run);
      Azure's stop is a deallocation, the only state without compute
      charges;
    - the user names the servants' machine type explicitly (instance
      type, VM size);
    - a servant is started over SSH once its VM is up, as `SSH_Driver`
      starts one (the same code, leftovers found by environment); the
      master can reach the VMs over SSH (the owner guarantees it);
    - every VM is tagged with its workers' place (item 23); at a
      start, stopped ones are reused and running ones (a crashed
      master's) are cleaned and reused; at provisioning, one find by
      tag over the working directory's part of the place stops the
      leftovers still running, which join the stopped ones (the second
      review's A5); the documentation says that a VM whose master died
      stays billed until the next conversation in that working
      directory (its servant has ended itself, §5.4);
    - `check`: the author's (credentials, the template, the machine
      type's cores, a permission dry run).
    - `cores_per_node` asked of the cloud for the machine type, the
      user's value overriding it;
    - a released VM is stopped, not deleted, and stopped ones are reused
      first: its disk stays warm, and a stopped VM costs its disks alone
      (gp3 $0.08 per GB-month, about 1 % of a 32-core instance's price;
      on Azure only "Stopped (deallocated)" ends compute charges);
    - at the conversation's end the stopped VMs are deleted by default;
      `keep_stopped: true` keeps them for the next conversation;
    - TAT's configuration holds what TAT must know and decide (machine
      type, region, the counts), common to the clouds
      where they agree; networking, security, disks and Spot go to the
      cloud's own template (Spot: not considered for now, the owner
      2026-10-29); each driver extends the configuration schema
      with keys of its own, as every driver's settings type does (§4.3);
    - `boto3` and Azure's SDK are optional dependencies.
    What describes an Azure machine (the counterpart of an AWS launch
    template), and from it the keys of both drivers, came from an Opus
    agent's research, ai-artifacts/CLOUD_DRIVER_RESEARCH_2026-10-29.md,
    never committed; its findings (2026-10-29), approved as the owner's
    answers below record: Azure
    has no launch template for single VMs; the closest is a Template Spec
    (an ARM template stored in Azure, versioned, taking per-call
    parameters), a flexible scale set not serving as one; proposed common
    keys `machine_type`, `region`, `template`, `ssh_user`,
    `cores_per_node` (optional); AWS's `template_version` (optional);
    Azure's `subscription_id`, `resource_group`; Azure's template
    parameters `vmName`, `vmSize`, `location`, `tags`, and its OS disk
    and NIC with `deleteOption: Delete`; TAT shipping an example Bicep
    template and the command that publishes it; on Azure, release
    deallocates, deallocated VMs still count against the vCPU quota,
    billing is per minute (a five-minute minimum unverified); AWS bills
    per second with a one-minute minimum per start; a create carries its
    tags and cannot be duplicated by a retry (AWS `ClientToken`, Azure a
    fixed VM name); the private IP is read again after every start; a
    persistent AWS Spot request is cancelled before its instance is
    terminated.
    *The owner, 2026-10-29:* Spot instances are not considered for now;
    the quota a deallocated Azure VM holds is no concern, stopped VMs
    being resumed first; the settings tree is approved, as the decisions
    of 2026-11-01 and 2026-12-23 leave it (§4.2, §10.0 items 6 and 7):
    `Settings` → `Job_Driver_Settings` → `Cluster_Settings` (the
    placement keys of §7.1, `major`, `rpc_listen`, the servant keys with
    `cores_per_node` and `workers_per_node`, the watchdog's keys) →
    `Fixed_Cluster_Settings` (→ `Local_Settings`, `SSH_Settings` with
    `ssh_options` and `nodes`, `Slurm_Settings` with `partition`,
    `count`, `time_limit`, `srun_arguments` and
    `request_replacement_nodes`) | `On_Demand_Cluster_Settings`
    (`min_machines`, `max_machines`, `max_starts`, the scaling keys of
    §7.1) → `Cloud_Settings` (`machine_type`, `region`, `template`,
    `keep_stopped`) → `EC2_Settings` (`template_version`, optional) |
    `Azure_Settings` (`subscription_id`, `resource_group`); the entry
    `SSH_Node`; the keys an entry may override declared once (the
    author's). The SSH user, key and port of cloud VMs are the user's
    `~/.ssh/config`'s, as for `SSH_Driver`, a `Host` pattern covering the
    servants' subnet (no `ssh_user` key; the owner, 2026-10-29). Azure's
    template declares the parameters `vmName`, `vmSize`, `location` and
    `tags`, which TAT fills; the shipped example declares them (the owner,
    2026-10-29). Cloud drivers start servants over `ssh` with
    `-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null` added
    by TAT: every new VM has a new host key, and a deleted VM's address
    returns with another, which `BatchMode` would refuse; the network is
    trusted ("Trust") (the owner, 2026-10-29). The user tells TAT only
    `template` (with `region`, `machine_type`, `isabelle`); the image,
    the login (AWS key pair; Azure admin user and public key), the
    network and the disks are in the template; the documentation walks
    through making the image, the template and the `~/.ssh/config`
    pattern, for each cloud. TAT never touches the master's machine: it
    deletes, at the end, only the servant VMs it made; the master's
    lifetime is the user's, or a wrapper's around TAT later (the owner,
    2026-10-29).
26. *Decided 2026-10-29 (the owner):* `Local_Driver`'s settings —
    `major_cores` (the preset's, capped at the major's threads);
    `workers_per_node`, the local servants besides the major, 0 by
    default (every job on the major, as `single_host`); `cores_per_node`,
    their cores together, split as evenly as possible, by default the
    master's physical cores less the major's; no check that the major's
    cores and `cores_per_node` fit the machine — the user may overload
    it; otherwise the rules settled (`isabelle` and `directories` the
    master's by default, restarts under the backoff and the hourly cap,
    leftovers found by environment in `/proc` without `ssh`, servants as
    local subprocesses ending with their connection).

### 10.4 Other

27. PROOF_TEXT_PLAN.md's go-ahead (the review raised nothing against it).
    The owner, 2026-10-29: its decisions stand as approved, and the
    owner's `stored_proof` replaces its emission of `by <text>`, with a
    refactoring of proof replay (PROOF_TEXT_PLAN.md §5, all decided).
    Its implementation plan follows the refactoring's plan.
28. TAT's dependency `mcp<2` (mcp 2.3.0 removed an interface TAT uses:
    `request_ctx`, imported at mcp_server.py line 39). The owner asked
    (2026-10-29) whether to upgrade TAT and AoA to mcp 2.3.0 instead; an
    Opus agent investigates the effort and the risks
    (ai-artifacts/MCP2_UPGRADE_RESEARCH_2026-10-29.md, never committed).
    Its findings (2026-10-29), before the owner: a fresh install already
    resolves 2.3.0 (TAT then fails at import; AoA at its first session);
    the shared `.venv` holds 1.26.0 only through `claude-agent-sdk`
    0.2.97's cap, and cannot take 2.x until Isabelle-MCP leaves
    `fastmcp<4`; a port is about 80 lines in TAT's mcp_server.py and 45 in
    tests (161 of 165 MCP tests pass on 2.3.0), about 40 in AoA plus
    Semantic_Embedding's MCP server; a per-request `ServerSession` would
    defeat TAT's client check keyed by session (mcp_server.py line 536);
    a cancelled call is answered only when the shielded body ends
    (MODULE_STRUCTURE.md lines 1494–1514 describe 1.26); 1.30.0 and 2.x
    close a session idle for 30 minutes; 2.3.0 also serves the
    session-less 2026-07-28 protocol; 1.x is in maintenance mode.
    Recommended: cap `<2` in every declaration now; a floor of `>=1.26`,
    or `>=1.30` with `session_idle_timeout=None`; 2.x later as one planned
    change, after deciding on the late cancellation answer and the
    2026-07-28 protocol. Still open: §10.0, item 2.
29. *Decided 2026-10-29 (the owner), all in the implementation phase:*
    - the Isabelle side of a servant's start, timed by starting servants
      on this machine (never through `isabelle TAT_mcp`, which would
      build an outdated base heap; an outdated heap is put to the owner
      first): allowed;
    - AoA's real CPU share (45 % until then), sampled over real
      constructions in the REPL, the Poly/ML process and the external
      provers it starts: allowed, 5 to 10 goals of different difficulty,
      one run each (the LLM calls cost money);
    - the leftover cleanup tested on cslh19 (item 23);
    - the cloud measurements of the research report (AWS `DryRun`'s
      coverage; Azure's create time from a Template Spec and start time
      from deallocated; first reads on gallery-image disks; Azure's
      billing minimum): each put to the owner when the cloud drivers are
      built;
    - optional, the owner's own: Azure's first-read penalty on two fresh
      VMs (§11).
30. A memory note proposed on 2026-10-27: add to the memory "TAT plugins
    are trusted" that a plugin able to read or call what a convention
    says it does not use (`Job.worker`, against decision 3) is neither a
    design conflict nor a finding. *Decided 2026-10-29:* in the
    documents, not the memory (§10.0, item 3).

## 11. Start-up latency (research, 2026-10-27)

An Opus agent's research, from the request to start a machine to a
command of ours running there:

| case | time |
| --- | --- |
| EC2, new instance from a custom image: reachable, user data run | about 20–60 s; about 10 % above 50 s; a few 2–3 min |
| EC2, then reading several GB of a disk restored lazily from a snapshot | 2–9 min more (measured 9–45 MB/s on first reads) |
| EC2, starting a stopped, pre-warmed instance | about 35 s |
| Google Compute Engine, new VM | about 2 min; about 50 s when the zone used the image recently; disks need no warm-up |
| Azure, new VM | about 80 s, p95 about 2 min (weak source) |
| Kubernetes, pod on an existing node, image cached | ≤ 5 s; about 10 s more per GB of image to pull |
| Kubernetes, a node added by the cluster autoscaler | about 1.5–5 min |
| Slurm, resources free | seconds, up to its scheduling interval (30 s backfill, 60 s main loop by default) |
| SSH to a running host | 0.03–0.7 s |

Starting many servants from one image does not warm the later ones on
EC2 or, as far as Microsoft documents, on Azure: each new instance gets
a new disk, filled from the image's snapshot in the background, its
first reads slow (on Azure documented for snapshots and disk copies, by
inference for images; one measurement, a cloned disk, read under
5 MB/s against 40–90 MB/s; no figure published; the owner may measure
it). On GCE a new disk needs no warm-up. What stays warm is a machine
kept and restarted: a stopped EC2 instance, a deallocated Azure VM (no
compute charge while deallocated; start time unpublished, one anecdote
of about 2 min), a node whose page cache or container images hold the
files. Azure's own remedies: scale-set standby pools (deallocated VMs
prepared in advance), ephemeral OS disks with full caching (the OS disk
copied to local storage after boot; free; generally available since
September 2026; the default partial caching still reads unchanged files
remotely), and instant-access snapshots (only for Premium SSD v2 and
Ultra Disk, which cannot be OS disks). Azure Linux VM to SSH: about
60 s median in a 3-sample benchmark of 2026.

For an EC2 driver: a warm pool of stopped, pre-warmed instances
(Auto Scaling warm pools), Fast Snapshot Restore (about 540 USD a month
per snapshot and zone) or the provisioned volume-initialisation rate
(2025; several GB in 17–50 s, paid per GB) remove the slow first reads; a
restarted instance does not rerun its user data unless cloud-init is told
to, so the servant's command must run at every boot. Sources: the
agent's report (Hao et al., arXiv 2107.03467; Percival 2021; the AWS EBS
initialisation documentation and blog; the Kubernetes Cluster Autoscaler
FAQ and pod start-up SLO; Slurm's scheduling configuration).
