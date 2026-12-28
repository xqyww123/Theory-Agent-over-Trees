# Module structure

Status: design draft; revised 2026-10-25 with the prose translator
(§4's prose.py; COMPILATION.md §3).

## 1. Directories and files

The layout follows the sibling repositories (`contrib/Isa-Mini`,
`contrib/Isabelle_RPC`): an Isabelle component and a Python package in one
repository, one version number for both.

```
Theory_Agent_over_Trees.thy   ML_file "ML/TAT_Framework.ML"; ML_file "ML/TAT_Common_Nodes.ML"
ML/TAT_Framework.ML           structure TAT_Framework (§2)
ML/TAT_Common_Nodes.ML        structure TAT_Common_Nodes (§3)
src/scala/tat.scala           the launcher: the Isabelle tools `TAT`, `TAT_new`, `TAT_mcp` and `TAT_compile`; the tool `TAT_worker`; and the Scala functions `TAT.reserved_name`, `TAT.check_options`, `TAT.check_output` and `TAT.environment` (§5)
lib/tat.jar                   `tat.scala` compiled by `isabelle scala_build`; committed, as Isabelle_RPC's jar is
lib/Tools/TAT_watchdog        the Isabelle tool that runs `isabelle_theory_agent/cluster/watchdog.py` (§4.7)
etc/build.props               what `isabelle scala_build` builds into lib/tat.jar against Isabelle_RPC's jar, and the classes that register the tools and the Scala functions
ROOT                          declares the Isabelle session `Theory_Agent_over_Trees`, by which TAT's theory is loaded (§5), and `directories "test"`; its heap is a compile check nothing runs on
etc/settings                  the Isabelle component: TAT_HOME="$COMPONENT", lib/tat.jar on the classpath, lib/Tools in ISABELLE_TOOLS
Isabelle_Std/                 the plugin of Isabelle's standard commands (§4.5): TAT_Isabelle_Std.thy and ML/ with the plugin's shared ML — TAT_Proof_Obligation.ML, TAT_Mixfix.ML, TAT_Lifting_Closing.ML, TAT_Subscript_Syntax.ML, TAT_Parent.ML — and one file per node class whose evaluation runs a command, LiftDefinition's with TAT_Lift_Definition_Command.ML beside it, the `lift_definition` command with its refusals rendered, the search for the Lifting setups a refused definition needs and the verdict on `(code_dt)`; TAT_Concept_Rules.ML, TAT_Concept_Syntax.ML and TAT_Write_Experience.ML, the callbacks of the plugin's tools `concept_rules` (CONCEPT_RULES.md §5), `concept_syntax` (CONCEPT_SYNTAX.md §5) and `write_experience` (WRITE_EXPERIENCE.md §6); TAT_Std/TAT_Std.thy, the theory every forest theory imports (PLUGIN_SYSTEM §1); TAT's own ROOT declares its sessions `TAT_Std in "Isabelle_Std/TAT_Std"` and `TAT_Isabelle_Std in Isabelle_Std`
isabelle_theory_agent/        the Python package (§4); the pip and conda packages carry the same name
isabelle_theory_agent/tools/  the tools' hand-written JSON schemas (TOOL_SCHEMAS.md)
test/                         test_*.py for the Python side, Test_*.thy for the ML side,
                              and their non-pytest helper modules
docs/                         the design
pyproject.toml, VERSION       the Python package; VERSION is the one number pip and conda read
conda/recipe.yaml             the conda package
COPYING, COPYING.LIB, COPYRIGHT   LGPL-2.1-or-later, as in Isa-Mini
```

The `ROOT` declares one Isabelle session, `Theory_Agent_over_Trees`.
Nothing ever runs on its heap: the entry exists so that
`Theory_Agent_over_Trees.Theory_Agent_over_Trees` can be loaded by that
name (§5), and as a compile check of the sources. A running conversation never sits
on that heap: `Theory_Agent_over_Trees.thy`, and the theory defining each
plugin the working directory records, are loaded from source on the base
heap when the process starts (ARCHITECTURE §8). Its `directories "test"`
puts `test/` among the session's theory search directories, so that a
`.thy` there — `TAT_Lib_Helper`, the test plugin `Test_TAT_Framework` — is
found by its session-qualified name, `Theory_Agent_over_Trees.<name>`,
while declaring no theory there.

One structure per file, and two structures in TAT's own theory. Inside a file the body is
divided by Isabelle's sectioning comments — `(*** section ***)`,
`(** subsection **)`, `(* subsubsection *)` — following
`contrib/Isabelle2026/src/Doc/Implementation/ML.thy:60-97`.

`TAT_Framework` knows no node class. `TAT_Common_Nodes` is its first client and
carries `Theory`'s callbacks and the helper a node class writes its
callbacks with (`operation`, §3); a plugin's node classes — those of
`Isabelle_Std` (§4.5) first — are other clients of the same interface
(ARCHITECTURE §6), free to use `TAT_Common_Nodes` as well. The test for where something belongs: what the conversation itself
needs — its tables, its loader, its callbacks — is in `TAT_Framework`; what
only a node class needs is in `TAT_Common_Nodes`, or in its plugin.

## 2. `TAT_Framework`

### 2.1 State slots

The state slot table (EVALUATOR_DESIGN §1.1): one per conversation, locked,
and reached only through six operations.

| operation | used when |
| --- | --- |
| `put` | a node's commands have run and its resulting state is stored |
| `get` | a node is about to run, from the state its input slot names |
| `copy` | one slot's state stands as another's: a class with no ending command, a failed node passed over (ARCHITECTURE §3.1), a node inserted or deleted (ARCHITECTURE §3.4). Afterwards the target holds what the source holds — nothing, when the source holds nothing; takes a list of such pairs, made in order in one change of the table |
| `delete` | an operation's status goes from written to unwritten — an invalidation, a stop's copied-through input included — or the node is deleted; takes a list of names, so a batch is one round trip |
| `exists` | the Python side asks whether a slot holds a state |
| `clear` | a conversation ends, or a fresh one begins on the same Isabelle process (§2.6): the whole table |

### 2.2 Theory table

The map from qualified theory name (EVALUATOR_DESIGN §7) to `theory` value
(EVALUATOR_DESIGN §3), locked like the state slot table. `put` overwrites,
`lookup` reads, `delete` removes the names an edit made vanish
(`TAT.theory_delete`, §2.6; EVALUATOR_DESIGN §3), a name it does not hold
included, and `clear` empties the table (§2.1). The key of an entry
`end_theory` writes is the theory value's own long name — the same string
§2.3's resolution produces.

### 2.3 Theory loader

Import resolution in the order of EVALUATOR_DESIGN §2, behind one
`Resources.import_name` call (EVALUATOR_DESIGN §7):

- `resolve` — the theory table, then `fetch`, under the name
  `Resources.import_name` produced;
- `fetch` — the base heap, then a load from source of a theory whose file
  the Isabelle session layout knows under the name's session
  (`Resources.find_theory_file`), nothing by path, and nothing under a
  qualified name whose short name the layout declares global
  (EVALUATOR_DESIGN §7); an import found nowhere, or so named, is refused
  under the name Isabelle resolved it to, with RENDER_BASELINES §3's
  sentence. Also how the theories the launcher names are fetched (§5),
  before any conversation exists;
- `load` — the `PIDE_Loader.use_theories` wrapper of EVALUATOR_DESIGN §6,
  under one lock, one theory per call, recording each theory it added;
  handed the name `find_theory_file` answered for, under the empty
  qualifier, which leaves such a name unchanged;
- `check_new_theory_short_name` — one of three answers about a new theory's
  short name — the part after the last dot, which is what Isabelle
  compares (EVALUATOR_DESIGN §7) — in this order: taken by a loaded
  theory, with its long name (`Main` on a HOL heap); reserved, no loaded
  theory bearing it but the Isabelle session layout declaring it global
  (`FOL` on a HOL heap), so that Isabelle would leave a tree so named
  unqualified, or Isabelle refusing it as a file or theory name — the
  Scala function `TAT.reserved_name` of `lib/tat.jar` (§5), asked
  through Isabelle's `\<^scala>` antiquotation, which answers `Path.is_reserved`,
  `Sessions.illegal_theory` and `Sessions.illegal_session`; free. The
  forest side of the check (MCP_SPECIFICATION §2) is Python's, and so is
  every rejection;
- `check_session` — `Session.gen`'s one question
  (node_classes/SESSION_AND_THEORY.md §1), answered with the first defect
  found: the name reserved (`TAT.reserved_name`, above), the name one the
  Isabelle session layout knows (`is_known_session`, below), an option
  Isabelle does not know or whose value is of the wrong type (the Scala
  function `TAT.check_options` of `lib/tat.jar`, §5, which applies the
  options in turn as Isabelle reads a ROOT, so that what passes here the
  compile's final reading accepts), or a `parent_session` the layout
  does not know; the forest half and every rejection are Python's;
- `is_known_session` — whether the Isabelle session layout knows a session
  of the name (`Resources.check_session`); serves `check_session` and
  nothing on the wire.

### 2.4 Running commands

The mechanism of EVALUATOR_DESIGN §1, for any node.

- `begin_theory` — takes, alongside the header, the tree's Isabelle session
  name — its `Session` node's `name` (node_classes/SESSION_AND_THEORY.md
  §1) — and the `master_dir`, which is that session's folder under
  `theories/` in the working directory (ARCHITECTURE §1): the name
  qualifies every import resolution (EVALUATOR_DESIGN §7). The header's text is read with
  `Thy_Header.read` by the caller; `begin_theory` resolves each import
  through §2.3, builds the header's transition in ML (`transition` …
  `|> Toplevel.provide_init`, its init `Resources.begin_theory`) and runs
  it from `Toplevel.make_state NONE`. The init applies to the theory it
  begins the setups plugins register with `register_theory_setup` (§2.5),
  in registration order; a setup may only refuse more, since the file
  carries nothing of it and a build reads the file without it.
- `transition` — an empty transition of the named command, as every
  operation starts the one it builds: its kind marks `theory` and `end`,
  which `Toplevel.make` checks and `provide_init` requires.
- `apply_transition` — one transition, built in ML by its operation,
  applied through `Toplevel.command_exception` in interactive mode
  (`Interactive.setmp true`, which `sorry` needs); the answer is a
  `Toplevel.state answer` — `datatype 'a answer = Accepted of 'a |
  Refused of string list`, a run's answer: `Accepted` with the state, or
  `Refused` with the messages of the command's error, at least one — the
  `exn` inside the `Runtime.EXCURSION_FAIL` it raises, through
  `Runtime.exn_messages`; a transition that ends in a bare breakdown is
  run again, and the last breakdown is the command's refusal (§2.5); a
  proper interrupt propagates, re-raised by `command_exception`
  itself. `messages_of_errors`, exported beside it, reads
  the errors: a `Runtime.error list` to the messages, markup stripped.
  `Theory`'s header goes through
  `apply_transition` (`begin_theory`), its `end` is an ML-built
  `Toplevel.end_context` transition through it, and a proof obligation's evaluation runs every
  transition of the class's two steps and `sorry`'s half through it
  (node_classes/COMMON.md §3) — `Typedef`'s `typedef` and its
  `setup_lifting` among them (node_classes/TYPEDEF.md §6).
  Nothing splits a node's text into
  spans or registers anything in Isabelle's execution table.
  `map_answer`, `bind_answer` and `pack_answer`
  are exported beside the datatype: `map_answer` applies a function to
  what `Accepted` carries, `bind_answer` one that answers an `answer`
  itself, so that steps each of which may be refused chain;
  `pack_answer` is a packer a callback answering an `answer` may use, on
  the wire `[[msgs], nil]` or `[[], x]`.
- `end_theory` — `Toplevel.end_theory`, yielding the value the theory table
  stores.
- `fork_job` — the jobs' one function (CONSTRUCT_INTERACTION §3.5):
  given a run — a run id and a priority —, a work and whether the work may
  be run again after
  a breakdown (§2.5) — a proof check's may, a construction's, which may
  have cost a long AoA session, may not —, forks the work as a Future task
  on Isabelle's worker pool, at that priority, and keeps the future under
  the run id in the framework's table. A priority below 1000 only orders
  the pool's queue; it adds no thread. The task calls Python's remote
  procedure `job_started(id)` as it begins and `job_finished(id, failure)`
  when the work ends; an interrupt reaches these two calls and the work,
  nothing between them;
  `failure` is one value of two shapes: the messages of the exception the
  work raised, `Runtime.exn_messages` through `messages_of_errors` — an
  `ERROR` with no text one empty message, which Isabelle would render
  `Error` —, none
  on success — with the product the work yields, if it yields one,
  packed by the class, a construction's; or, when the work raised a
  `Bug` — found as `operation`
  and `record_callback` (§2.5) find one, by a test the framework
  holds for all three — the `Bug`'s
  message, which the task also logs as the `isabelle` record `bug` and
  which ends the conversation (CONSTRUCT_INTERACTION §3.5); on the wire
  `["ok"]`, `["ok", <product>]`, `["messages", [...]]` or `["bug",
  <message>]`. A work TAT
  cancelled — its future cancelled by `TAT.job_cancel` or `TAT.reset` —
  does not begin when it had not, is not run again, and its end is not
  reported: the Python side cancels only a work it has withdrawn,
  and a reset ends the conversation that would hear. Any other interrupt
  is the work's failure with the message an operation answers it with
  (§2.5). The test for a `Bug` is the
  framework's `bug_message : exn -> string option`, the first `Bug` found
  bare, in a `Par_Exn` or in an `Exn.EXCEPTIONS`, a `Bug` counting before
  an interrupt in an exception that holds both. The two procedures
  answer at once. A call of one that fails, or has no answer within a
  minute, is made again after a second, on another connection, until it is
  answered or the call that serves the conversation, `launch_TAT` or
  `launch_TAT_worker`, has ended, after which nobody waits for it; the
  first failure is logged, the `isabelle` record `report_undelivered`
  (LOGGING.md §4). A
  task's records go to the Isabelle side's log that was current at its
  fork (LOGGING.md §5). Its
  counterpart is the callback `TAT.job_cancel(ids)` (§2.6),
  which looks the ids up and cancels the futures. A job's work applies no
  Toplevel transition and calls nothing that forks a proof.

**Output.** What a command prints goes out through the `Private_Output`
channels (`contrib/Isabelle2026/src/Pure/General/output.ML`). The framework
captures six: `writeln_fn`, `writeln_urgent_fn` — a proof's or definition's
result block prints through this one (`Pure/Isar/proof_display.ML`) —
`tracing_fn`, `warning_fn`, `information_fn` and `legacy_fn`. When a
conversation's callbacks are made (`with_callbacks`, for `start` and
`worker`), it replaces each once with a function that puts the message
into the buffer of the capture running on its thread, and calls the
function it replaced on a thread with none. A message is its kind —
Isabelle's markup name, `writeln` for the urgent channel — and its text,
markup stripped as an error's is (`Protocol_Message.clean_output`: forced
line breaks kept, indentation dropped). The other channels are left
alone: proof states are read off the states, errors travel as refusals,
and the rest is PIDE protocol machinery.

- `capture f x` is `f x` and what its thread printed meanwhile, oldest
  first. Captures nest, a message going to the innermost. When `f` fails
  with an error, what it printed is printed again and the error
  propagates; an interrupt drops it. A run retried after a breakdown
  (`retry_breakdown`, §2.5) leaves only its last run's messages: before
  each rerun, the innermost capture's buffer is set back to what it held
  when the first run began.
- `output_messages` prints messages again, each on its kind's channel, to
  the enclosing capture or the function the channel had before. A class
  drops a capture's messages by ignoring them and keeps them this way.
- A class reports what the capture around its operation collects —
  `capture (TAT_Common_Nodes.operation' slot) run`, where every failure is
  already a refusal — in its answer, as what it reports beside its state
  (ARCHITECTURE §3.2); a step whose messages it keeps or drops only after
  seeing the step's result runs in a capture of its own.
- A capture sees its own thread. Isabelle forks a `Par_List` of two or
  more items when it has more than one thread, and its readers parse
  propositions in groups of ten: a read of more than ten is parsed on
  forks, and its parse-time warnings are not captured. A Future task, a
  job's work among them, starts without a capture. On a Future worker — a
  `start` called from a command — a join runs some forks on the joining
  thread, so what a capture there catches of them depends on scheduling.
- A message printed on a thread without a capture goes where the channel
  sent it before: in `TAT_worker`, to the process's protocol as a PIDE
  message without an exec id, which nothing in TAT reads; under a `start`
  called from a command, into that command's output.

The test library `TAT_Test_Lib` of the test plugin `Test_TAT_Framework`
(§1) runs each command through `apply_transition` inside a capture, on a
thread that is no Future worker, so that the command records `TAT_test.run`
and `TAT_test.run_parallel` return carry what each command printed on its
own thread; `TAT_test.run_parallel` runs its two texts on two threads of
their own.

### 2.5 Node classes

The envelope of ARCHITECTURE §6.2, and the one interface a node class author
sees.

A node class registers a function from the conversation's environment to a
callback record of `Isabelle_RPC` (`Remote_Procedure_Calling.callback`:
the name, the argument's unpacker, the result's packer, the function, the
interrupt policy and the timeout):

```sml
type slot = {
  get : unit -> Toplevel.state,           (*§2.1's get; a Bug when the slot holds nothing*)
  put : Toplevel.state option -> unit     (*§2.1's put; NONE deletes*)
}
type run = {id : int, priority : int}     (*a work's run id and its priority in Isabelle's queue*)
type env = {
  slot_unpacker : slot MessagePackBinIO.Unpack.unpacker,
                    (*reads a slot name off the wire, on this conversation's table*)
  begin_theory  : {session_name : string, master_dir : Path.T} ->
                  Thy_Header.header -> Toplevel.state,
                    (*§2.4's, imports resolved through this conversation's tables*)
  end_theory    : Toplevel.state -> unit,
                    (*§2.4's, the result put into this conversation's theory table*)
  run_unpacker  : run MessagePackBinIO.Unpack.unpacker,
                    (*reads a run off the wire: the second argument of a
                      callback that forks a job's work*)
  fork_job      : {run : run, retry : bool,
                   work : unit -> MessagePackBinIO.Pack.raw_packer option} -> unit
                    (*§2.4's: the work as a Future task, its beginning and its
                      end reported to Python, the end with the
                      product the work yields -- a construction's; an
                      evaluation's yields none; retry: whether the work may be
                      run again after a breakdown*)
}
val register_callback :
  {python_packages : string list} ->    (*the class's Python half; imported at
                                          conversation start, filling the kind
                                          table (§4.4)*)
  (env -> ('a, 'b) Remote_Procedure_Calling.callback) -> theory -> theory
val register_callbacks :                (*callbacks that share a state, as a
                                          plugin's tools' may (PLUGIN_SYSTEM §1)*)
  {python_packages : string list} ->
  (env -> Remote_Procedure_Calling.callback' list) -> theory -> theory
val register_compile_callback :
  {python_packages : string list} ->
  ('a, 'b) Remote_Procedure_Calling.callback -> theory -> theory
                                        (*a callback a compile's command carries
                                          and a conversation's does not; made
                                          without an env, so it reaches no state
                                          slot, theory table or job*)
val register_theory_setup : (theory -> theory) -> theory -> theory
                                        (*a setup §2.4's begin_theory applies to
                                          every theory a conversation begins*)
```

`register_callback` makes the wire callback from the record
(`Remote_Procedure_Calling.mk_callback`); `register_callbacks` takes
callbacks already made so, and its function is applied once, as `start`
begins, so what it makes they share until `start` ends, past a
`TAT.reset`. The command of a conversation, and a compile's, runs under an
observer of callbacks (`Remote_Procedure_Calling.observe_callbacks`, §2.6),
`record_callback`: it times a callback's function, records
whether it returned, raised or was interrupted as the `isabelle` log event
`callback`, and writes the event `bug` when a `TAT_Framework.Bug` left it —
found by the test `operation` and `fork_job` use (LOGGING.md §4, §5). It
sees a class's callbacks, the framework's own (§2.6) and the global ones
of `Isabelle_RPC` and its libraries alike, so no callback of that command
goes unrecorded; a command that a job's work calls on a thread of its own,
as AoA's, is not observed. On
the wire a state slot is its name (§4.1), and `slot_unpacker` is how a
callback's `arg_schema` takes one: it reads the name and yields the slot —
read, write and delete all on the handle, so the callback never touches a
name. The duplicate check of §2.6 reads the callbacks' names.
`begin_theory` and `end_theory` are in the environment because the
theory table they use is the conversation's: the table has exactly one writer,
and a `theory` value that is not the yield of `Toplevel.end_theory` cannot
enter it (EVALUATOR_DESIGN §4's one-producer rule).

The environment is bound to one conversation's tables, so it exists only
once the conversation has started; the registered function is called then.
Until then the registration rides on the theory (`Theory_Data`, applied with
`setup`), so a conversation's node classes are exactly the classes registered
in the ancestries of the theories `start` is given (§2.6), and re-evaluating
a registering theory cannot register twice — the fresh theory value carries
the registration once. There is no other table of node classes. A setup
registered with `register_theory_setup` rides on the theory the same way
and is collected at the same start.

What the callback takes and returns is the class's own affair, agreed with its
Python half (ARCHITECTURE §6.2). One thing is not its own affair: a
callback answers every failure of its operation as data, and an exception
it lets escape is a bug (EXCEPTIONS.md §1) — `TAT_Framework.Bug`, the
exception TAT raises where it caught itself out, or something the callback
did not foresee. Isabelle has two kinds of interrupt
(`Pure/General/exn.ML`). A proper interrupt, `Interrupt_Break`, is
another computation's cancellation, reaching the operation through a
lazy value or a future it joins; it is a failure of the operation, whose
one message is `Interrupt`. A breakdown, `Interrupt_Breakdown`, is an
interrupt that does not bear Isabelle's mark: one Poly/ML's runtime
raises by itself — a thread's stack at its limit, the heap exhausted, an
interrupt at the terminal (§4.6) — or a cancellation or a timeout whose
mark was lost, two interrupts having reached the thread at once. A full
stack or an exhausted heap comes again on the same input, the others do
not, and nothing tells them apart; so what ended in a breakdown, bare or
in a `Par_Exn` holding nothing else, is run again, at most three more
times: a transition by `apply_transition`, after a bare one alone, an
operation's run by `operation`, and a job's work by `fork_job`, where its
fork allows it and TAT has not cancelled the job (§2.4). Each breakdown,
a cancelled job's excepted, is an `isabelle` record `breakdown`
(LOGGING.md §4). The last one is the failure of what was run,
with the one message `breakdown_message` gives it:

```
Isabelle stopped in the middle of this, without an error message. It probably ran out of stack space; a looping simp rule is a common cause.
```

A breakdown in a callback outside both an operation and a transition
escapes it like a `Bug`: `isabelle_driver.call` raises
`TAT_IsabelleError`, a `TAT_InternalError` (EXCEPTIONS.md §1), and the
conversation ends. The RPC library answers a bare interrupt escaping a
callback as `IsabelleInterrupt`, and every TAT callback re-raises it
afterwards, unwinding the ML call; one inside a `Par_Exn` or an
`Exn.EXCEPTIONS` it answers as its messages, as it answers a `Bug`.
`TAT_Common_Nodes.operation`
keeps the rule for a callback whose success is a state: the run, which
must be one that can be run again, answers
an `answer` (§2.4) — `Accepted` with the state, or `Refused` with at
least one message; a refusal with no message, an exception rendering to
none among its sources, is a `Bug` — and `operation` writes the state
into the slot, reads any other exception as a refusal of its messages —
`Runtime.exn_messages` through `messages_of_errors` (§2.4), markup
stripped, as a transition's errors are read —, reads a proper interrupt
as the refusal `Interrupt` and a breakdown as said above, lets a `Bug`
through as it arrived, and answers the messages. Its general
form, `operation'`, carries a value beside the state — `slot -> (unit ->
(Toplevel.state * 'a) answer) -> 'a answer`, the value answered in the
`Accepted` — and `operation` is its `unit` case.

### 2.6 Conversation

The Isabelle side of a conversation has two entries (ARCHITECTURE §9). The
protocol command `TAT.worker` makes this process the major of a conversation
the RPC host began. `start` makes it the major of one it begins itself: it
takes the theories whose ancestries name the node classes (§2.5) — TAT's own
and the one defining each plugin — the working directory, the port to serve
on and the agent client's name. Both do the same:

1. replace the six output channels, once per process (§2.4), and create
   the state slot table and the environment of §2.5;
2. collect the registrations in those theories' data — a registration
   carries a serial, so one reached through several ancestries counts
   once — and their `python_packages`, deduplicated;
3. call each registration's function with the environment, collecting
   the node classes' callbacks, and add the framework's own:
   `TAT.state_copy`, `TAT.state_delete` and
   `TAT.state_exists` on state slots (§2.1's `copy`, `delete` and `exists`;
   `get` and `put` ride inside the classes' own callbacks and need no wire
   name), `TAT.plugins_state`, which puts into the slot it is given a state
   whose theory, `TAT_Plugins`, imports the theories `start` was given —
   made at the first such call and kept for the life of the command, past
   a `TAT.reset` —, `TAT.theory_delete` on the theory table (§2.2's `delete`),
   `TAT.check_new_theory_short_name` (§2.3), whose three answers travel as
   `["taken", <long name>]`, `["reserved"]` and `["free"]`,
   `TAT.check_session` (§2.3), whose answers travel as `["ok"]`,
   `["name_reserved"]`, `["name_known"]`, `["option", <index>,
   <Isabelle's message>]` and `["parent_unknown"]`, `TAT.job_cancel`, which
   cancels the futures of the works whose run ids it is given
   (§2.4's `fork_job`), `TAT.log_directory`, which names the directory
   the Isabelle side appends its records to (LOGGING.md §5) and passes
   the name on as the protocol message `TAT.log_directory`, which
   `TAT_compile` reads (LOGGING.md §7), and
   `TAT.reset`, which cancels every job's future, empties both tables
   (§2.1's and §2.2's `clear`) and begins a fresh Isabelle-side log
   (LOGGING.md §5), so that the test harness can give one process to one
   conversation after another;
4. `Remote_Procedure_Calling.load ["isabelle_theory_agent"]`, then, with
   every callback observed (§2.5), call their procedure:
   - `TAT.worker`, `launch_TAT_worker` (§4.7), with the process's place —
     the environment variable `TAT_WORKER_PLACE` — the collected package
     list and the number of threads Isabelle runs (`Multithreading.max_threads`);
     it returns when the conversation has ended;
   - `start`, `launch_TAT` (§4.6), with the collected package list, the
     working directory, the port, the client's name, every variable of the
     environment whose name begins with `TAT_`, as `(name, value)` pairs,
     and the number of threads; it does not return. The variables come
     from `tat_environment`, which asks the Scala function
     `TAT.environment` of `lib/tat.jar` (§5), since Isabelle/ML reads a
     variable only by its name; nothing on this side interprets them
     (CONFIGURATION.md).

   However the call ends, what `TAT.reset` does is then done: a
   conversation's jobs, tables and Isabelle-side log end with its call.

The callbacks go in the `callback` field of that one command, as AoA's
`aoa_cmd` does (`contrib/Isa-Mini/Agent/agent_server.ML`); none enters
`Isabelle_RPC`'s global callback table. Two callbacks under one name would
silently shadow each other in that command's dispatch table, so starting the
conversation rejects a duplicated name instead.

A compile (COMPILATION.md) runs step 2 — one function both entries
call — and, of step 3, makes `TAT.log_directory` and `TAT.check_output`,
which asks the Scala function `TAT.check_output` of `lib/tat.jar` (§5)
for Isabelle's reading of the compile's output and answers none or
Isabelle's message; then `Remote_Procedure_Calling.load` and the
procedure `compile_TAT` (§4.6) with the collected package list, the
working directory and the `TAT_` variables, which returns whether every
tree was written and the report's lines. Its command carries those two
and the compile callbacks the plugins register with
`register_compile_callback` (§2.5), none made from an `env`, so a
compile evaluates nothing by construction; a class's callback is
answered as unknown, and a conversation answers a compile callback so.
The duplicate check covers a compile's command as it covers a
conversation's.

`start` is an ML function, called by whoever wants a conversation on a
running Isabelle, and raises what ended it. The other two are protocol
commands, `TAT.worker` and `TAT.compile`, which `TAT_Framework.ML` defines
as it is loaded (`Protocol_Command.define`, a Pure API) and the Isabelle
tools `TAT_worker` and `TAT_compile` send once TAT's theory is loaded (§5).
`TAT.worker`'s arguments are the plugins' theory names; `TAT.compile`'s the
working directory, then the plugins' theory names. The two share one
handler, one ML function: it forks a plain Isabelle thread — no Future
worker, and inside no theory, and off the protocol thread, which delivers
Scala's answers (to `Scala.function` calls and to PIDE_Loader's loads and
lookups), so nothing that may call Scala runs on it — whose whole body is captured with
`Exn.capture_body` and runs under `Future.interruptible_task`: it fetches
TAT's own theory and each plugin's through `Loader.fetch` (§2.3) and calls
the procedure; then, on every path, it answers the tool
with the protocol message `TAT.finished`, carrying a code and messages
in the shape `build_session_finished` uses, each command supplying its
mapping from a normal result to a code: `TAT.worker` `0` when its call
returned; `TAT.compile` `0` with the
report's lines when every tree was written and `1` with them when one
was not; either, `2` with the exception's messages when an exception
ended it — a plugin that does not load or is not found, whatever a
compile raised, the RPC host going away
before the procedure answered, an interrupt at the terminal or another
breakdown (§2.5), whose message is `Interrupt`; `CRASHED` stands for the
messages when they
could not be rendered. The tool reads the code and never parses
text.

## 3. `TAT_Common_Nodes`

`operation`, the helper a node class writes its callbacks against (§2.5),
then `Theory`'s section, a client of §2.5. The rows after `Theory` are
the plugin `Isabelle_Std`'s, one structure per class whose evaluation
runs a command, in a file of its own under `Isabelle_Std/ML/` (§4.5) —
`Theorem`'s is `TAT_Theorem` —
after the plugin's shared structures, `TAT_Proof_Obligation`
(node_classes/COMMON.md §3), `TAT_Mixfix` (COMMON.md §4), and
`TAT_Lifting_Closing` (COMMON.md §6).

| section | what it runs |
| --- | --- |
| `operation` | not a class: the helper of §2.5 — a run's state into the slot, its failure as messages, an interrupt's among them, a run that ends in a breakdown run again; a `Bug` through; `operation'`, its general form, a value beside the state |
| `Theory` | the header through §2.4's `begin_theory`, writing the first child's slot and answering, beside its messages, the session of each import — `Resources.theory_qualifier` of the resolved name — which the class records as `import_sessions` (COMPILATION.md §2), and the identifier-shaped words of the theory's keyword table, the two lexicons of `Thy_Header.get_keywords`, which it records as `keywords` (node_classes/SESSION_AND_THEORY.md §2); `end` through an ML-built `Toplevel.end_context` transition, writing the tree's resulting slot, and the theory value into the theory table through `end_theory` |
| `Proof_Obligation` | the plugin's shared base, `TAT_Proof_Obligation` (§4.5), for the classes that derive from `Proof_Obligation` (node_classes/COMMON.md §3): it builds a class's evaluation callback from its two steps — `open_goal`, from the input state to the state with the goal open together with what the class records, or to the messages of its failure; `after_admission`, from the admitted state, likewise — and the packer of what they yield: the arguments are the three slots and the class's message; `open_goal` runs under `operation'` into the node's `goal_state` slot, then `sorry`'s half, `Toplevel.end_proof Proof.global_skip_proof`, and `after_admission` as one operation into the resulting slot; the answer is the messages and, when there are none, the goal's hash, `goal_hash`, none for a goal with no subgoal, beside the pair of what the two steps yielded; beside `admit`, the admission a step may try on a state of its own, `decide`, what a command runs with, decided on a probe (node_classes/COMMON.md §3, §5): the command run with the probe's value and the class's `needed` asked of the probe's state, the probe's state kept where it answers that value and the command run again with the answer otherwise, a value given beforehand — a recorded choice — being the probe's; `TAT.Proof_Obligation.construct`: the proof construction — a list of slots, each with its setup (its task, its goal hint, its tactic whitelist and whether its goal is kept as it stands, the three declared on the goal's context for its construction alone; node_classes/DEFINE.md §7), and the conversation's experience switches (node_classes/COMMON.md §3), the construction loop over the slots' goals forked through §2.4's `fork_job`: AoA's `hammer_or_AoA'`, the entry with the replay times beside the text, on each goal in turn, stopping at the first it does not prove, reporting one proof per goal or the failed goal's index with the agent's give-up, its reason and its message, or with an error; `TAT.Proof_Obligation.check`: the proof check — a list of slots, each with its stored proof, the check loop over them forked the same way: each proof replayed in order by auto_sledgehammer's `Phi_Sledgehammer_Solver.replay_record`, no Toplevel transition; the setup unpacked into a built AoA task; the two loops are exported for a class with callbacks of its own; `TAT.Proof_Obligation.append_proof`, a compile callback (§2.5): a tree's records, each a key and a proof, appended to the tree's store in the folder given, through auto_sledgehammer's `Phi_Proof_Store.append_store_file` (node_classes/COMMON.md §3) |
| `Theorem` | `TAT.Theorem.evaluate`: built by `TAT_Proof_Obligation` from the premises' `concept` fields read and told concepts' types or not (`TAT_Theorem.concept_messages`), then the statement's transition with the fact's attributes, decided from the agent's marks through `decide`, and, on the open goal, the undeclared-variable check and the unused-variable check (node_classes/COMMON.md §4), yielding the attributes decided, the notice of a covered rule and the messages on what no structure reads (node_classes/THEOREM.md §6); after the admission, the hint on a lemma that could be marked `concept_rule` (THEOREM.md §6) |
| `Define` | `TAT.Define.evaluate`: the arguments the input slot, the two goal slots, the resulting slot and the definition with its recorded form or none; one `operation'` into the resulting slot — the equations, each with its conditions and its variables, parsed and read as the command parses and reads them, the definition refused when an equation uses a variable its `for_any` does not declare, or declares one it does not use (node_classes/COMMON.md §4); with no recorded form the command decided on that reading, `definition` by the equations' shape, else plain `function` where an equation has conditions, else `function (sequential, no_partials)`, `fun`'s configuration, and, when that command refuses them, plain `function`; with a recorded form that command alone (node_classes/COMMON.md §5) —, then `definition`'s `declare`, or the function command and `termination`, each goal closed by `fun`'s own method as a terminal proof, or put into its slot, the completeness goal split by `pat_completeness` where that applies, and admitted through `TAT_Proof_Obligation.admit`, then the `declare` of the `simps`; answering the command run, the two methods, each with its goal's hash when that goal is open, and each constant's subscript syntax or none (node_classes/COMMON.md §3, §4); a refusal empties both goal slots (node_classes/DEFINE.md §6); its jobs' callbacks are `TAT_Proof_Obligation`'s, over the open obligations' slots |
| `Datatype` | `TAT.Datatype.evaluate`: one transition, `co_datatype_cmd` on the structure built inside the local theory's function, each mixfix annotation read as the plugin wrote it by `Parse.mixfix` through `TAT_Mixfix` (node_classes/COMMON.md §4), under `operation` (DATATYPE.md §6) |
| `Inductive` | `TAT.Inductive.evaluate`: one `operation'` into the resulting slot — each rule parsed where the command parses it, then the rules read as the command reads them, with the constants, for no parameters; the definition refused when a rule uses a variable its `for_any` does not declare, or declares one it does not use (node_classes/COMMON.md §4); the fixed parameters found on that reading at every evaluation (node_classes/COMMON.md §5), then one transition, `gen_add_inductive_abbrevs_cmd` on the constants, the parameters, the rules and the recorded monotonicity facts, the lemmas among them opened and admitted first; with no record, or a record whose run is refused, and the bare transition refused, the missing facts found — definition equations, or lemmas — and the transition run again with them —, answering the parameters run, the notice's variables, the `monos` record, each constant's subscript syntax or none (node_classes/COMMON.md §4; node_classes/INDUCTIVE.md §6) the messages on what no structure reads (node_classes/THEOREM.md §6) and each lemma's goal's hash (node_classes/COMMON.md §3); `TAT.Inductive.construct` and `TAT.Inductive.check`: the lemmas opened from the input slot before the fork, then `TAT_Proof_Obligation`'s construction loop, each lemma under the task `TAT.monotonicity` and the switches, or its check loop, as the job's work (node_classes/INDUCTIVE.md §7) |
| `Typedef` | `TAT.Typedef.evaluate`: built by `TAT_Proof_Obligation` from `open_goal` — the `typedef` transition, its structure built inside the local theory's function and the type's mixfix annotation read as the plugin wrote it by `Parse.mixfix` through `TAT_Mixfix` (node_classes/COMMON.md §4), yielding nothing — and `after_admission` — the `setup_lifting` transition as the recorded `lifting` says: tried once with none, its state kept when Isabelle accepts it and the admitted one otherwise; run with true, a refusal the failure; nothing with false — yielding `lifting` (node_classes/TYPEDEF.md §6); its ending is `Lifting_Closing`'s, which runs nothing while the recorded `lifting` is false (node_classes/COMMON.md §6) |
| `LiftDefinition` | `TAT.LiftDefinition.evaluate`: built by `TAT_Proof_Obligation` from `open_goal` — the `lift_definition` transition through `TAT_Lift_Definition_Command`, its structure built inside the local theory's function, the function's mixfix annotation read as the plugin wrote it through `TAT_Mixfix`, its option `(code_dt)` decided through `decide` under the recorded-choice convention: as recorded, or, with none, without it when `code_dt` is false and otherwise by `TAT_Lift_Definition_Command.code_dt_verdict` on the function with its type and the term — not needed or without effect, without the option; undecided, the probe with the option and the admission tried on its state through `admit`, the probe's state kept when the trial passes and the command run without the option otherwise —; the command's two refusals at the open goal rendered as the class's sentence naming the Lifting setups the definition needs or as Isabelle renders them; yielding `with_code_dt` — and `after_admission`, the identity (node_classes/LIFT_DEFINITION.md §6) |
| `Lifting_Closing` | the plugin's shared base of a block whose ending closes a type's Lifting setup, `TAT_Lifting_Closing` (§4.5; node_classes/COMMON.md §6): `TAT.Lifting_Closing.close`, the two transitions of `lifting_update` and `lifting_forget` on the bundle's pointer, read from the bundle `t.lifting`'s one attribute as the two commands read it, as one `operation` from the slot after the last child into the block's resulting slot, answering its messages |
| `QuotientType` | `TAT.QuotientType.evaluate`: built by `TAT_Proof_Obligation` from `open_goal` — the `quotient_type` transition, its mixfix read through `TAT_Mixfix`, yielding nothing — and `after_admission` — the identity, `Accepted` with the state it was given and `()` (node_classes/QUOTIENT_TYPE.md §6); its ending is `Lifting_Closing`'s |
| `LiftingContext` | `TAT.LiftingContext.open`: each entry's pointer read from the bundle `t.lifting` as `Lifting_Closing`'s is, and its restore data looked up, the class's sentence answered for an entry with none; an entry whose quotient is registered already left out of `opened`, silently; then the `context` transition, `Toplevel.begin_nested_target` of `Target_Context.context_begin_nested_cmd` on every entry's bundle, under `operation'` into the beginning's resulting slot, answering `opened` beside the messages; `TAT.LiftingContext.close`: the `end` transition, `Toplevel.end_context`, then, for each entry of `opened`, the pointer read again and `Lifting_Closing`'s two transitions on it, as one operation into the block's resulting slot (node_classes/LIFTING_CONTEXT.md §6) |
| `Concept` | `TAT.Concept.open`: in one `operation'`, the components' types read and told concepts' types or not, the axioms' premises' `concept` fields too, the declaration through `Concept_Package.declare'` with ATTRIBUTE_PLAN.md's function asked of each axiom, and the block opened in the same transition into the beginning's resulting slot; then the undeclared and unused variables of the axioms, `defining_type`, and the readings of the axioms in the block, answering `parenthesised_conclusions`, `rule_attributes`, the notice of the declaration and the messages on what no structure reads (node_classes/THEOREM.md §6) beside the messages; `TAT.Concept.close`: the `end` transition, `Toplevel.end_context`, under `operation` into the block's resulting slot (node_classes/CONCEPT.md §6) |
| `ConceptContext` | `TAT.ConceptContext.open`: in one `operation'`, the target asked of the hook of Isabelle's `context`, `Named_Target.Other_Target.invoke`, refused with the class's sentence where it answers nothing; then the transition `Toplevel.begin_main_target` of `Named_Target.init_other` on the target it answers, into the beginning's resulting slot, and, in the state it leaves, the place by `Concept_Package.place_of`, refused with the same sentence outside a concept's block and an instance's context, answering whether the target is an instance and the notice's three parts beside the messages; the ending is `Concept`'s `TAT.Concept.close` (node_classes/CONCEPT_CONTEXT.md §6) |
| `ConceptInstance` | `TAT.ConceptInstance.evaluate`: the arguments the input slot, the slots of the two goals, the resulting slot and the message; one `operation'` into the resulting slot — the checks of what only a member of a family may say and of the conditions, the `concept_instance` transition, whose messages give way to the undeclared variables of its conditions, read as a lemma's premises, then the unused-variable check (node_classes/COMMON.md §4), yielding the messages on what no structure reads (node_classes/THEOREM.md §6) and the conditions in which no variable occurs; where that goal states equalities of values, it is put into the first slot and admitted, and `satisfies_concept_axioms` opens the axioms; their goal put into the second slot and admitted —, answering beside those the equalities, each with the component and what assigned its two sides, the instance's name with the constant defined or the member whose constant is used, and the hashes of the goals owed; a refusal empties both slots (node_classes/CONCEPT_INSTANCE.md §6); `TAT.ConceptInstance.construct` and `TAT.ConceptInstance.check`: the goals taken from the two slots, each equality a goal of its own, then `TAT_Proof_Obligation`'s construction loop, under no setup, or its check loop, as the job's work (node_classes/CONCEPT_INSTANCE.md §7) |
| `ConceptFamily` | `TAT.ConceptFamily.evaluate`: one `operation` of one transition, `concept_family` (node_classes/CONCEPT_INSTANCE.md §9) |
| `Context`, … | unspecified (OPEN_QUESTIONS §1) |

`Theory`'s evaluator is registered like every other class's. `Session`
registers no evaluator: it runs no Isabelle commands — its evaluation is
the forest's scheduling (ARCHITECTURE §3.5) — and it emits nothing:
`compile` writes its ROOT entry from its fields (COMPILATION.md §2). The
Python halves of both are framework classes in `model.py` (§4.1). The
plugin's `Section` and `Text` register no evaluator either: neither runs
a command (node_classes/SECTION_AND_TEXT.md §6).

## 4. Python side

TAT is an Isabelle component (§1) and an MCP server for one agent client
process (ARCHITECTURE §9).

```
isabelle_theory_agent/
  exceptions.py        the TAT_Error hierarchy (EXCEPTIONS.md)
  model.py             Node, Forest, Conversation, ids, evaluation and invalidation, persistence; Session and Theory
  jobs.py              Construction_Job, Evaluation_Job, Unfinished, Interactive_Question and Answered, Agent, messages and mailboxes (CONSTRUCT_INTERACTION §3, §4)
  edit.py              building nodes from constructs; the entries behind edit, move and delete
  compile.py           render, compile and report_lines: the forest written as `.thy` files, what their per-tree objects write beside them, and a ROOT, into theories/ (COMPILATION.md §5)
  prose.py             every text the compile puts inside a cartouche: prose through latex_of and document_cartouche, the formal comments inside Isabelle text through _comments_translated, the ROOT's description untranslated through _cartouche (COMPILATION.md §3)
  invariants.py        the store-mirror helper a node class's test suite calls on its forests (COMPILATION.md §3)
  store.py             Forest_Store and Node_Rows: the working directory's database (ARCHITECTURE §4.1)
  log.py               Log: a conversation's or a compile's log (LOGGING.md)
  hook.py              the conversation's hooks' script, copied into the working directory's .tat/ by configure (CLIENT_HOOKS.md §1)
  guard.py             the guard script that keeps Claude Code's agents in the agent directory, copied likewise, and the list of the files of the agent clients the server classes read (CLIENT_HOOKS.md §5)
  isabelle_driver.py   typed calls to the ML side's callbacks; IsaTerm in, IsaTerm out for Isabelle text
  plugin.py            loading node classes and their table, and the imports, guidance and tools the packages register; the input layer's repair of a tool call's strings; the argument schema grammar
  std/                 the Python half of the plugin Isabelle_Std (§4.5): common.py, what its classes share — With_Proof_Obligations with Proof_Job and Proof_Check, and under it Proof_Obligation, text_line (the text line), the shared $defs and their writers, Lifting_Closing (the StdBlock whose ending closes a type's Lifting setup), Proof_Keys, the keys of a tree's proofs and its proof store (node_classes/COMMON.md §3; COMPILATION.md §3) — then one module per node class, named after it, with the class's document under node_classes/ (INDEX.md); concept.py also holds Concept_Block, the base of Concept and ConceptContext (node_classes/CONCEPT.md); concept_instance.py also holds ConceptFamily; statement.py, the statement's schema definitions, Statement, its reader, its check and the lines the agent reads it in (Statement.lines), shared by Theorem, Concept and Inductive, and Attributes with ATTRIBUTES_DEFS, the marks of a lemma or a concept's axiom; concept_rules.py, concept_syntax.py and write_experience.py, the plugin's tools `concept_rules` (CONCEPT_RULES.md §5), `concept_syntax` (CONCEPT_SYNTAX.md §5) and `write_experience` (WRITE_EXPERIENCE.md)
  mcp.py               the tools, recall, and the reading at a location for the plugins' tools
  mcp_server.py        the Streamable HTTP MCP server and its tool boundary, which delivers an agent's mailbox; TAT_Server and its two client subclasses (CONSTRUCT_INTERACTION §8)
  toplevel.py          the start and the end of a conversation and of a compile; the two RPC entry points of an Isabelle that begins one, launch_TAT and compile_TAT (§4.6)
  host.py              the RPC host that isabelle TAT and TAT_mcp start (§4.7)
  launcher.py          Launcher, whom a conversation tells what its user should know, and its two implementations; Launch, how the user started TAT (§4.7)
  cluster/             the conversation's Isabelle processes (§4.7): worker.py (Machine, Worker), job_driver.py, cluster_driver.py, local.py (the drivers), settings.py (the types of the settings), configuration.py (the reading of the configuration's file, CLUSTER.md); watchdog.py, a program of its own
  tools/*.jsonc        the tools' schemas; edit's $defs filled at start (PLUGIN_SYSTEM §4)
```

A leading underscore marks a framework-internal member: the framework's
own modules use it across files; a node class and a plugin never touch it.

### 4.1 `model.py`

`Node` is the Python half of the node class contract (ARCHITECTURE §6): the
authored and recorded fields, the two schemas — the construct schema,
which `check_call` checks a submitted construct against (§4.2, §4.4),
and the argument schema, the TypedDict that types `gen`'s `raw`, which
the loader holds to the construct schema (PLUGIN_SYSTEM §5) — `gen` (below), `can_emit` and `emit` (COMPILATION.md §3), the name it gives the node and its two omissibility
flags (MCP_SPECIFICATION §2.1), `index_of()` — the node's position in its
parent's `sub_nodes`, computed, never stored — the class attributes
`construction_job_class` and `evaluation_job_class`, `None` by default,
with `job()` returning the node's construction job (CONSTRUCT_INTERACTION
§3.1), `to_store` and `from_store` for persistence (ARCHITECTURE §4.1),
`_unfinished()` (ARCHITECTURE §3.2), `_carries_job_from(old)` — the question an amend's commit asks the replacement, whether the replaced node's job outcome still holds for it, false by default (CONSTRUCT_INTERACTION §3.1) —, `_own_statuses()` — the statuses of the node's own
operations, in the order it runs them: `[self._status]` for a `Leaf`, the
beginning's and the ending's for a `StdBlock`, none for an
`Unchained_Node`; the three implementations are `final`, and the loader
refuses an override (PLUGIN_SYSTEM §5) — from which the framework
derives `evaluation_statuses()`, `_operations_ready()`, the operations'
messages and the default `mark` (PRINT.md §1, §3), the stored list
`last_evaluation_statuses()` in the same order, made by
`Node`'s constructor from `_operation_names()`, the operations' names in
that order, which the three base classes answer likewise
(COMPILATION.md §4); `ancestors()`, nearest first, `nearest(cls)`, the
nearest ancestor that is an instance of `cls`, None when there is none,
and `enclosing(cls)`, the same, `TAT_InternalError` when none; and the
event hooks (below).

**The placement check.** Where a node may stand inside its theory is
answered by the classes concerned (PLUGIN_SYSTEM §2): a container's
`cannot_hold(descendant, depth)` and a node's `cannot_stand_under(ancestor,
depth)`, each the remedy or `None`; `depth` is the distance between the
two, 1 between a parent and its child. `Node._refusal()` asks them for
the node and every ancestor in its tree — `_ancestors_in_tree()`, the
ancestors below the first `Unchained_Node`, which `Forest._tree_of`
reads too — outermost first, the ancestor's `cannot_hold` and then the
node's `cannot_stand_under`, and composes the first answer with the head
through `exceptions.compose_refusal(kind, ancestor_id, remedy)`, which
names the kind with its article (`a_kind`) and the ancestor by its full
id (RENDER_BASELINES §3); `None` where no answer refuses. The check runs
where a node's first own operation does, `Leaf._evaluate` and
`StdBlock._evaluate`, through `Node._placed(hook)`: a refusal is the
operation's status, a `CannotEvaluate` carrying the message, the hook
uncalled; otherwise the field check is asked (below), and then the hook
runs and is timed. Neither method is asked
at the edit, nor with a class; the forest's shape is §4.2's. A nesting
node also answers `refuses_children()`: whether it takes no child now by
what its beginning recorded, `False` by default — `Lifting_Closing`'s is
true while `is_lifting_setup_made()` answers false (node_classes/COMMON.md
§6). It is asked without a child, and not by the check: the class's own
`cannot_hold` reads it, and so does `print`, which writes no empty node's
line under a node answering true — and so, where that line would have
stood alone, no children header (PRINT.md §2). All three methods are
synchronous and read only what cannot change without the node being
invalidated: the classes, the kinds, the authored fields, the ancestor's
full id and what its beginning recorded.

**The field check.** Every judgement a class makes of a node's fields
but those its `gen` makes (Construction, below) is its `check_fields()`:
synchronous, reading the node's class, kind and authored fields alone;
it raises `InvalidField` for the first thing wrong, in the class's
order, with the class's sentence under the field's path, or returns;
nothing by default. `Node._placed` asks it after `_refusal()` and before
the hook: its `InvalidField` is the operation's status, a
`CannotEvaluate` whose one message is `str(e)` — the cause sentence
alone, no `raw_ast_path` prefixed and no opening line written
(EXCEPTIONS.md §4, §5) —, the hook uncalled; a node the placement check
refuses is not asked. That `InvalidField` is the one `TAT_Error` the
walk handles; anything else `check_fields` raises is its class's bug
(EXCEPTIONS.md §1). Nothing asks it at the edit.

Four aliases name what an id is made of: `Id = str`, the dotted string the
agent sees; `Id_Component = str`, one `<kind>_<name>`, or
`<id_head>_<name>` (MCP_SPECIFICATION §2); `Id_Components =
list[Id_Component]`, what `id_components(id)` splits an `Id` into; and
`Identity = int`, the stored, opaque number (ARCHITECTURE §4.1).

Every rendering (PRINT.md) is one call of `Forest.render(node: Node,
mode: PrintMode, agent: Agent) -> str`: it builds an index from id
component to the nodes bearing it, holds `agent` — the agent the
rendering is for, whose seen set `mark` and `print_fields` reach through
the forest (CONSTRUCT_INTERACTION §6) — for the call's duration as it holds
the index, calls `node.print(0, out, mode, 0)` into a buffer, discards both
in a `finally`, and returns the text; `id_of` uses the index while one
stands and computes as before otherwise, so `resolve`'s guesses work
outside a rendering. The index goes with the rendering because a move can
change a printed short form (MCP_SPECIFICATION §2.2), and it is sound
because rendering is synchronous throughout — `print`, `print_fields`,
`mark`, `is_finished`, `id_of` — so a rendering sees one forest and needs
no lock. For `Relative_Focus(nodes, depth)` the same
call collects the ancestors of every node of `nodes` — walking up, never
down — into `_above`, which the descent consults for what is on the
path, and refuses an empty `nodes`, a node of `nodes` outside `node`, or
one under another (`TAT_InternalError`); `detailed` is a method of
`Node`, since a focus is the node's own membership of `nodes`. The framework's `print` also holds the lone
session's form (PRINT.md §6): descending from the forest into its only
child, at `depth >= 1`, it writes the child's line without the dash and
the child's body at the same indent. The seen set (PRINT.md §4) is each
agent's, `Agent.seen: set[Key]` with `Key = tuple[int, str | None]`;
`Forest.item_key(name, item)` is the key of an item a plugin tool or a
status message shows (PRINT.md §4);
`Conversation.forget(key)` removes a key from every agent's set, which is
how the status setter discards an operation's message key when a run
left messages to show again, and `Conversation.forget_node(identity)`
every key of a node, which is an amend's and a correcting evaluation's (PRINT.md §4); a compaction clears the compacted agent's set alone (CONSTRUCT_INTERACTION
§6). `Conversation.remember(agent, key)` adds a key to one agent's set
outside a rendering — the edit's commit, the background line — and
`Conversation.seen_added(keys)` records keys just added, `remember`'s
and every rendering's: each one's `agent.seen` record (LOGGING.md §4),
and each kept on the running tool call's list, `call_seen`, which the
tool boundary withdraws when the client gives up (§4.6). `Node.print`
decides where `print_fields` is called (`_shows_fields`, PRINT.md §2)
and after it sets the node's fields' key — under `Recall`, and at a
focus where the class's `shows_every_field` is true — or the
quickview's where it is false (PRINT.md §4).

**Construction.** A node enters the forest from a `RawAST` — the JSON
object the agent submitted, `Mapping[str, Any]` — less `children`, which
no `gen` ever sees (§4.2). Its class's `gen` reads it and builds the
node:

```python
@dataclass(frozen=True)
class Insertion:             # the batch joins `parent`'s children and none of them
    pass                     # leaves: append / insert_before / insert_after, and
                             # every construct's `children`, an amend's included

@dataclass(frozen=True)
class Amendment:             # amend: `old`, one of `parent`'s children, leaves the
    old: Node                # forest with the call — every construct of the batch
                             # leaves it out of whatever it looks up among the
                             # forest's nodes, uniqueness and existence alike;
                             # never mutate it. The batch's first construct takes
                             # its place, the rest follow it

Role = Insertion | Amendment

class NodeConfig(NamedTuple):
    state: Isar_State_Slot   # the state before the node. A name: the slot may
                             # hold nothing, and gen neither reads nor writes
                             # through it — only an operation's run may assume
                             # a slot holds a state (see Events)
    parent: NonLeaf_Node     # never None: the forest root is not made this way.
                             # Its sub_nodes are the children before the call;
                             # during an edit the parent may itself be a node not
                             # yet in the forest (a nesting node under construction)
    batch_before: tuple[Node, ...]
                             # the batch's constructs built before this one, in
                             # submission order — the ones after it are not built
                             # yet. Built, not placed: fields, kind and identity
                             # set, `parent` the one their gen was given, but not
                             # among its children and not in the forest; read
                             # their fields, never resolve, print or walk up from
                             # them
    role: Role               # what the call does to `parent`'s children

    def replaces(self) -> Node | None
                             # the node this construct takes the place of: an
                             # amendment's `old` for the batch's first construct,
                             # else None. Read it to carry over recorded fields the
                             # class judges still valid; the job outcome is not one
                             # of them — the commit asks `_carries_job_from`
                             # (CONSTRUCT_INTERACTION §3.1)

    def siblings(self) -> tuple[Node, ...]
                             # the nodes this construct will stand among, as far
                             # as they are built: `parent`'s children the call
                             # keeps, then `batch_before`; the framework refuses
                             # an id component one of them holds (`DuplicateName`)

@classmethod
async def gen(cls, config: NodeConfig, raw: RawAST) -> Self
```

`gen` reads and constructs; the framework sets the node's `parent`. It
refuses only what keeps the node from being built: the node's own name,
and the names that name is computed from, outside the id grammar
without hyphens (`InvalidName`, node_classes/COMMON.md §5), or a field
that yields no name (a refusal of the class's own) — `Session.gen`
and `Theory.gen` judge all their fields (PLUGIN_SYSTEM §2). Every other
judgement the class makes of the fields is the field check's, and
where a node may stand inside its theory the placement check's, both
at evaluation (above); `Session` and `Theory` judge their own parent,
in `gen` and in `on_moving`, each with its `Bad<Class>NodeParent`
(EXCEPTIONS.md §3). `gen`
has no part in the replaced node's job outcome: the amend's commit asks
the replacement `_carries_job_from(old)` (CONSTRUCT_INTERACTION §3.1).
It may read
over the wire through the framework's query functions (§4.3) — `Theory.gen`
checks its short name against the base heap — and those functions answer
data or raise `TAT_IsabelleError`, a bug (EXCEPTIONS.md §1), so a failure
on the Isabelle side is never blamed on the class. It must not write:
an aborted edit undoes nothing remotely. It raises `TAT_Error`s bare; the
framework prefixes the `raw_ast_path` (EXCEPTIONS.md §5).

**Events.** Eleven hooks, empty by default, driven by the framework — a
class only ever speaks for its own node. The tense is the contract:

- **A progressive hook is a gate.** It fires before the commit, while
  nothing has changed, and must be free of side effects. Raising `BadEdit`
  vetoes the whole call; raising anything else is the class's bug.
  The inserted node's own gate is `gen`, so there is no `on_inserting`.
- **A completed hook is for effect.** It fires inside the commit's one
  synchronous block, after the pointer surgery and the in-memory
  invalidation and before the store write (§4.2), so what it changes on
  a node is stored with the edit; it is synchronous — the loader refuses
  an `async` override. Raising anything, `BadEdit` included, is the
  class's bug (EXCEPTIONS.md §1). The framework itself cancels a deleted
  or amended node's construction job and drops its evaluation job in the
  completed events, never at the gates; no class writes that
  (CONSTRUCT_INTERACTION §9).

| hook | tense | fires |
| --- | --- | --- |
| `on_invalidated(operation)` | completed | an operation's status truly left `ready` — not on the walk re-marking a `not_evaluated` node (ARCHITECTURE §3.5). `operation` says which, an `Operation_Name`. For a class that keeps something derived from its evaluation and must discard it then. No shipped class overrides it |
| `on_deleting(reason)` | gate | the node is to leave for good; `reason` is `delete` (whole subtree, children first) or `amend` (the replaced node alone) |
| `on_deleted(reason)` | completed | it left; the Python object is still whole — cancel running work here |
| `on_inserted()` | completed | linked in, children and all |
| `on_removing_child(child, mode)` | gate | `child` is to leave this node's `sub_nodes` |
| `on_adding_child(child, mode)` | gate | `child` is to enter this node's `sub_nodes`: it fires before the commit wherever `on_added_child` fires after it, with the same `child` and `mode` |
| `on_added_child(child, mode)` | completed | `child` entered this node's `sub_nodes` |
| `on_inheriting(new_parent)` | gate | on each direct child of a replaced node; never recursive — grandchildren see nothing |
| `on_inherited(old_parent)` | completed | the reparenting happened |
| `on_moving(new_location)` | gate | the node is to move; `new_location` is the resolved Location — the new parent and the index within its `sub_nodes`, counted after the node's removal, so within one parent it is the index the node will have |
| `on_moved(old_location)` | completed | it moved; `old_location` is the resolved Location it left |

The pairs that carry a place follow one rule: the gate is handed where the
node is going, the completed hook where it came from. `mode`
says why a membership changed: `insert_or_delete`, `move`, `inheritance` —
children passing to a replacement — or `amend`, the replacement exchange
itself.

Completed order after one commit: what left fires `on_deleted`, children
before parents; inherited children fire `on_inherited`; then, in tree
order over what entered or moved, the parent's `on_added_child` and then
the node's own `on_inserted` or `on_moved`. `on_invalidated` fires in the
status setter, so before all of these: in an edit, during the commit's
in-memory invalidation (§4.2 step 3); in an evaluation, during its walk.

No hook fires on an aborted call. In any hook, as in `gen`, a state slot
may hold nothing; only the ML call of an operation may assume that its
input slot holds a state, because the recursion runs a node only from the
input its predecessor wrote (ARCHITECTURE §3.4, §3.5). The one exception is
a `Theory` root's own `state`, which nothing ever writes
(ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6).
Everything that needs the prover — fetching facts, checking terms,
recording results — therefore belongs in an operation's call and answer
hooks, not in `gen` and not in events.

**States.** `Isar_State_Slot` is a name in the ML side's state slot table
(§2.1) together with the `Conversation`, which holds the connection and
the log its round trips are recorded in; on the wire it is the name
(`to_msgpack`, `from_msgpack`). It offers `copy_to`, `delete` and
`is_initialized` — §2.1's `copy`, `delete` and `exists`, seen from Python —
each a round trip; nothing about the table is mirrored on
the Python side. Persistence keeps neither the name nor the connection: a
loaded forest is reassigned its slots.

Every node holds one, `state`, the state before it, which the framework
assigns (§4.2). Every base a class derives from — `Leaf`, `StdBlock`,
`Unchained_Node`, and a plugin's own, such as `Proof_Obligation` —
constructs from the parent and `state` alone, so a class's constructor
takes the two and the class's own fields and passes the two on. A class
may own further slots — the plugin's `goal_state` (node_classes/COMMON.md
§3) — and does so itself: it mints each on `state.conversation` in its
constructor, which `gen` and `from_store` both reach, as
`Proof_Obligation` does; appends it in `_states_inside()`, so that it is
deleted with the node; and names it in `_slots_written_by(operation)`,
empty by default, which answers the further slots an operation writes
besides its resulting state — `operation` as `on_invalidated` is told it.
The framework releases them with the operation's resulting state, in the
setter that takes the operation from written to unwritten; only the
class's evaluation callback writes them. `operation_slots(operation)`,
public, answers an operation's input slot and resulting slot — a
`Leaf`'s `state` and `resulting_state()`; a `StdBlock`'s beginning's
`state` and the first child's `state`, or the slot after all children
when there is none, its ending's that slot and `resulting_state()`; an
`Unchained_Node` runs none —: what the operation runs from and into, and
what a class's call hook reads for its own operation
(node_classes/COMMON.md §3); the framework releases the resulting slot
with the operation, and on a `CannotEvaluate` of a `Leaf`'s operation
or a `StdBlock`'s ending copies the input slot into the resulting slot
(a failed beginning's copy is below). The
state after a node,
`resulting_state()`, is computed, as in AoA
(`contrib/Isa-Mini/IsaMini/AoA/model.py`'s `Node.resulting_state`): under a chaining parent it
asks the parent, which answers with the next sibling's `state`, or with the
one it keeps for the position after all its children — so one node's result
and the next node's input are one slot, and inserting or deleting a node
moves a value between slots by one copy (`edit.insert`, `edit.delete`,
`edit.move`; ARCHITECTURE §3.4); under an `Unchained_Node`, which chains
nothing, a node that has a result owns the slot for it, as `Theory` does
with `_state_after_ending` (ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6).

**Status.** A status value is `NOT_EVALUATED`, the one `NotEvaluated`,
a `Ready(messages)` or a `CannotEvaluate(messages)` — the Python classes
of ARCHITECTURE §3.2's `not_evaluated`, `ready` and `cannot_evaluate`;
the last two are frozen dataclasses with one field, `messages:
tuple[IsaTerm | Status_Message, ...]` (a `Status_Message` with a header
of its own or none and a seen key, PRINT.md §3–§4), the output of the run that left the status, or the
placement check's or the field check's refusal (§4.1), so a
kind is tested with `isinstance` and `==` compares the messages too;
`Ready()` is a clean run, and `READY_CLEAN` a module-level instance of
it, a value and never a kind (COMPILATION.md §4). A `Leaf`
has one, a `StdBlock` two — `evaluation_status_beginning` and
`evaluation_status_ending` — and no node reads another's: the one question
asked of a node from outside is `is_finished()`, which the framework
answers — every operation of the node and of its subtree `Ready`, and
`_unfinished()` `None` on it and on every node of its subtree
(ARCHITECTURE §3.2, CONSTRUCT_INTERACTION §3.1); a class may override
`_unfinished()` and never `is_finished()`, and the loader refuses one
that does (PLUGIN_SYSTEM §5). Every status write goes through one setter per
operation, which releases the operation's resulting state, and the
further slots the class says the operation writes (above), when the
status goes from written to
unwritten — never on a rewrite; a loaded forest's
instant statuses are all `NOT_EVALUATED`, its stored ones what the last
run left. Each setter writes the instant status
and its stored status, and is a plain method (COMPILATION.md §4); it also
discards the seen set's key for the operation's messages when they are
to show again (PRINT.md §4), which it judges by `_last_run_statuses`,
what each operation's last run, or its refusal, left, which no other
write changes and which is never stored; it adds the
node to the walk's `stored` (below), and writes the `evaluation` log
event `operation` (LOGGING.md §4) — for which it takes one argument
besides the status: how long the operation ran, or `None` when it did
not run, so that every write says whether a run produced it. It also keeps
two values per operation, in memory only: `versions`, one more at every
write, and `longest_run_times`, the longest run in seconds — the longest,
because a `Theory`'s beginning may load its imports the first time and find
them loaded afterwards. Given
`not_evaluated` for an operation whose stored status is already
`not_evaluated`, the setter does nothing, so a repeated marking stores
and logs nothing again. When the operation is one the node's jobs
depend on (CONSTRUCT_INTERACTION §3.1) — every operation of a `Leaf`,
and of a `StdBlock` unless its class names its beginning — the setter
also, at every write by the walk, a rerun's rewrite of `ready`
included, cancels a running construction job, drops the node's
evaluation job, and clears the node's stored check when the stored
status leaves `Ready` (CONSTRUCT_INTERACTION §3.2, §3.3); a write of
any other operation leaves the jobs and the check alone. Beside the instant statuses, which
a class reads through `evaluation_statuses()`, a tuple, a node holds
`_last_evaluation_statuses`, one list in `_own_statuses()`'s order,
read through `last_evaluation_statuses()` and stored as the
reserved row `last_evaluation_statuses`, and the stored check,
`_check_outcome`, read through `check_outcome()` (ARCHITECTURE §4.1);
`_resulting_status()` is the status of the operation that writes
`resulting_state()`. The guards that decide to invalidate or keep a
stored status read the stored field; everything about slots and
running reads the instant one (COMPILATION.md §4).
`Theory`'s ending setter also carries ARCHITECTURE §3.4's rule: when the
stored ending, a `Ready`, is replaced by a value that is not a `Ready`,
each direct importer is invalidated whole, `_invalidate(ev)`, under
the same `Evaluation` (the invalidation functions, below).

**Hierarchy**, following AoA's (`class Leaf` :5333, `class NonLeaf_Node`
:5449, `class StdBlock` :5836):

- `Leaf(Node)` — one operation, from `state` into `resulting_state()`,
  named `Operation_Name.THE_OPERATION`, which is its `job_operation`
  (CONSTRUCT_INTERACTION §3.1). A class overrides its call hook `_opr_call`,
  its answer hook `_opr_answer` where it records something, and `emit`
  (COMPILATION.md §3).
- `NonLeaf_Node(Node)` — `sub_nodes`, which its constructor starts empty —
  the framework places every child (§4.2) —, `_resulting_state_of_child`,
  and the children loop of the recursion.
- `StdBlock(NonLeaf_Node)` — keeps `_state_before_ending`, the slot after all
  its children, which its constructor mints; a class overrides
  `_beginning_opr_call` (from `state` into the first child's `state`) and,
  if it has an ending command, `_ending_opr_call` (from
  `_state_before_ending` into `resulting_state()`), each with its answer
  hook, `_beginning_opr_answer` and `_ending_opr_answer`, where it records
  something; the default ending copies. Its `emit` is the framework's,
  `final`; a class overrides `emit_beginning` and, exactly when
  `_ending_opr_call`, `emit_ending` (COMPILATION.md §3). Its
  `job_operation` is `Operation_Name.ENDING`, so the jobs depend on both
  operations, unless the class declares `Operation_Name.BEGINNING`
  (CONSTRUCT_INTERACTION §3.1); the walk passes it at that
  operation: at its ending, or right after its beginning, before its
  children, when that is its `job_operation`.
- `Unchained_Node(NonLeaf_Node)` — a container whose children are not
  chained: no child's result is the next child's input, it mints no slot
  and runs no operation of its own; a child that has a result owns the
  slot for it (ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6).
- `Session(Unchained_Node)` — groups trees and carries the ROOT entry's
  fields (node_classes/SESSION_AND_THEORY.md §1); not on the evaluation
  path — the forest works on the theories directly (ARCHITECTURE §3.5),
  and a walk reaching a `Session` is a framework bug; emits nothing,
  `compile` writing its entry (COMPILATION.md §2).
- `Theory(StdBlock)` — the root of a tree (node_classes/SESSION_AND_THEORY.md
  §2); owns its resulting slot, `_state_after_ending`, which its
  constructor mints and nothing reads; `file_path()`,
  `<Session name>/<short name>.thy`, relative to `theories/`
  (`THEORIES`, model.py), which the header's `master_dir`, its folder,
  and the compile share — evaluation makes no folder;
  `import_sessions` and `keywords`, recorded when the header runs
  (COMPILATION.md §2; node_classes/SESSION_AND_THEORY.md §2); and
  `print_name(text)`, which writes a piece of Isabelle text — a name, a
  term, a type, a sort, a proposition — into the tree's file against
  `keywords`, quoting through the always-quoted writer, model.py's
  private `_always_quoted`, which applies the comment translation
  (SESSION_AND_THEORY §2; COMPILATION.md §3).
- `Forest(Unchained_Node)` — the root above every `Session`. Holds the
  lock, the store (ARCHITECTURE §4.1), the `Conversation` and the
  conversation's kind table (§4.4) — what `edit` dispatches on and what
  loading the forest from the store rebuilds nodes with; answers
  `cannot_place(cls, parent)`, the forest's shape at the edit (§4.2);
  resolves ids
  and prints their shortest form; and, in the walk, keeps the import graph
  (recomputed whenever needed, never stored), routes a walk to the tree it
  concerns, invalidates every tree that imports a changed one, and runs a
  tree's imports to their `end`; `_order_violation(node)` answers the
  `imports` item that violates the order constraint (ARCHITECTURE §3.3)
  with the tree it names, and None off a violating `Theory`, so the tool
  may ask it of any node a result names.

`Conversation` is what one conversation, or one compile, is given and
the forest does not store — this list and no other: the working directory
(ARCHITECTURE §4), the log (LOGGING.md §2), the ending object (§4.6), the
configuration, a compile's too (CONFIGURATION.md), the agents of the client
process by the
identity the client gives them (CONSTRUCT_INTERACTION §4), which the
server creates and whose seen sets `forget` and `forget_node` reach (§4.1),
the driver, which holds the major and which a compile has not (§4.7), and,
from `connect` on, the connection to the Isabelle side (§4.3). A node
reaches it through `forest().conversation` (PLUGIN_SYSTEM §2).

**An operation is one ML call.** Its call hook answers an
`Operation_Call(callback, arguments)`, the class's own ML callback (§2.5)
and what it is given, or `None` when the operation is only the copy of its
input slot into its resulting slot (`Text`, `Section`'s beginning, a block
without an ending command). The framework makes the call, through
`isabelle_driver.call` (§4.3), so that one operation is one round trip and
the ML side completes the whole operation inside it; or it makes the copy,
and the status is `Ready`. The answer hook reads the callback's answer into
the status and records on the node what the class keeps of it. Both hooks
are plain methods, reached through the final dispatchers
`operation_call(name)` and `operation_answer(name, answer)`; what a call
hook may read is PLUGIN_SYSTEM §2's.

The framework reads only the status,
copying the operation's input into its resulting state itself on a
`CannotEvaluate` — for a beginning, the node's input into the node's
resulting slot, as the ending's write and only when the walk goes on
after the block (below; ARCHITECTURE §6.2). The answer of a callback
that gives its operation's messages alone, by `operation`'s rule (§2.5),
becomes that status through model.py's `status_of_errors`, which is what
an answer hook does by default:
`CannotEvaluate` with the messages, a clean `Ready` with none. The jobs
are exempt from the cadence: their work goes to a worker of the driver's
choice (CONSTRUCT_INTERACTION §3.5), and a construction's `_run` may
use the wire besides, through `isabelle_driver.call`. `gen` and the event
hooks never call a class's own callback;
`gen` reads only through the framework's query functions (§4.3).
`Theory` and `Section` are `StdBlock`s, `Theorem` and `Define` `Leaf`s.

**The recursion** (ARCHITECTURE §3.5), entered through
`Node.evaluate_to(agent, ignore_error, checks)` — `agent` is the
caller, the starter of the jobs the walk starts; `checks` says whether
the walk starts evaluation jobs on the nodes it passes, and `"blocking"`
keeps the lock after the walk until every evaluation job running on a
passed node has ended (CONSTRUCT_INTERACTION §3.3, §5) — and, for an
edit's unconditional invalidation, `Forest._invalidate_from(position,
ev)`, a plain function run inside the edit's commit block (§4.2 step
3), which runs nothing and awaits nothing — both under the forest's lock
(above), starting from the forest. An
evaluating walk has a destination node; an edit's invalidation starts at
a `Location`. A walk's constants, what it releases, drops and stores,
and the nodes it passed travel in one `Evaluation`; where the walk is
travels in an `Evaluating`:

```python
class Evaluation:                    # one walk: made by the walk's entry for `Forest._run`, and
    destination: Node | None         # by an edit for its commit; its released slots, `dropped` and
                                     # `stored` emptied at each tree's end, `passed` kept
                                     # — `destination`: the node an evaluating walk runs up to and
                                     # including; none for an edit's invalidation
    beginning_only: bool             # the walk ends after the destination's beginning (ARCHITECTURE §3.5)
                                     # — set when the constructor is given a Location with index 0, whose
                                     # parent is then the destination; with any other Location, the sibling
                                     # before it is
    ignore_error: bool
    starter: Agent | None            # the caller, starter of the jobs the walk starts; None starts none
    checks: str                      # "no" | "quick" | "blocking" (CONSTRUCT_INTERACTION §5)
    passed: list[Node]               # the nodes the walk passed, each at its `job_operation`
                                     # (CONSTRUCT_INTERACTION §3.3), for `blocking` to wait on
    stopped_at: Node | None          # where the walk stopped, written by `_run` when it ends
    started: list[Construction_Job]  # the constructions the walk started automatically, for the
                                     # result's `Automatically started …` line (CONSTRUCT_INTERACTION §5)
    was_not_ready: set[Node]         # the stored status of an operation these nodes' jobs depend on was not
                                     # `ready` before the walk wrote it: the invalidation since a failure
                                     # that automatic construction asks for
    withdrawn: list[tuple[Worker, int]]      # the works withdrawn, by worker and run id, cancelled at flush
                                     # (CONSTRUCT_INTERACTION §3.5)
    stored: set[Node]                # the nodes whose status the walk wrote — a setter adds each —
                                     # stored whole at each tree's end and when the walk ends
    def ends_under(self, node)       # whether the walk's end lies under `node`: the destination does, or is
                                     # `node` itself with `beginning_only`
    def release(self, slot)          # deleted together when the Evaluation is flushed

class Evaluating                            # before the destination: run what is not_evaluated

@dataclass(frozen=True)
class EvaluationResult:
    stopped_at: Node | None          # the node evaluation stopped at, if it stopped
    mode: Evaluating | None          # the mode the node after this one runs under; None past
                                     # the destination, past a stop when `ignore_error` is
                                     # unset, or at a failed beginning the destination lies
                                     # under: nothing more runs

async def _evaluate(self, ev: Evaluation, mode: Evaluating) -> EvaluationResult
def _invalidate(self, ev: Evaluation) -> None            # Leaf, StdBlock, Unchained_Node: the node whole,
                                                         # NotEvaluated through its setters; plain, awaits nothing
def _invalidate_from(self, position: Location, ev: Evaluation) -> None   # Forest: from the position
                                                         # to the tree's end and up the ancestors
```

`Leaf`, `StdBlock` and `Forest` each write `_evaluate`; `StdBlock`'s runs
the beginning, the children, then the ending, and nothing is skipped up
to the destination: a written operation is not rerun — what stands after
one that ran is `not_evaluated` already, every invalidation running
forward to the tree's end (ARCHITECTURE §3.4) — but every node up
to the destination, or up to the first stop when `ignore_error` is
unset, or, whatever the flag, up to a nesting node above the
destination whose beginning failed, is visited. `Forest`'s handles each tree of the
closure of the trees the destination stands for, in tree order, by the
first of three cases that applies — the order constraint's stop, the
stop crossing an import dependency, the run (ARCHITECTURE §3.3) — all
under the walk's one `Evaluation`, which `_handle_tree` stores and
flushes at each tree's end — the nodes in `stored` written, the released
slots deleted, the works in `withdrawn` cancelled, each then emptied,
`passed` kept — so a walk over several trees deletes what it released at
each tree's end and `blocking` waits on every tree's passed nodes; a tree
reaching the second case has every resolved import earlier in tree order
and already handled, so its statuses are current. The mode changes in
`_mode_after`, which answers `None` at the destination and at a stop
when `ignore_error` is unset, and otherwise `Evaluating`, and at a
nesting node whose beginning failed, which answers `None` when the
destination lies under it (below).
An evaluating walk's destination is a node, reached at its ending, or,
with `beginning_only`, once its beginning has run;
there, as at a stop when `ignore_error` is unset, `_evaluate` returns,
and `_handle_tree` hands what follows to `_invalidate_from` (below). In
the rest of this section the destination of a walk with `beginning_only`
is that place: it lies under the node, and the position after it is the
node's first place.

Invalidation is the two plain functions, which run nothing and await
nothing, so the edit's commit block can hold them (§4.2 step 3), and
whose setters release, drop and store onto the `ev` they are given.
`_invalidate(ev)` on a `Leaf` writes its operation `not_evaluated`; on a
`StdBlock` its beginning, each child through the child's own
`_invalidate`, then its ending; on an `Unchained_Node`, which has no
operation, each child through the child's own `_invalidate`. The
setter's guard (above) makes a repeated invalidation store nothing
again. `Forest._invalidate_from(position, ev)` writes
`not_evaluated` from `position` to the end of its tree: the siblings
from that index, each whole, then the parent's ending, then the parent's
later siblings, and so on up to the tree's `end`; a position at the
index after the last child is the parent's ending; a position whose
parent is a `Session` or the root marks nothing, sibling trees being
independent. `Theory`'s ending setter, finding a stored `Ready` ending
replaced by a value that is not a `Ready`, calls `_invalidate(ev)` on
each direct importer (ARCHITECTURE §3.4), so the cascade runs,
synchronously, inside whatever wrote the ending; the assignment comes
first, so within one cascade no stored ending leaves `Ready` twice, and
a cycle of imports ends at a tree whose ending is already
`not_evaluated`. Their callers, all under the forest's lock: the edit's
commit (`_invalidate_from` at each position whose input the edit
changed — one for an insert, an amend or a delete, two for a `move`
(§4.2); `_invalidate` on each tree whose record changed,
`_invalidate_changed_trees`); `Theory`'s ending setter, on each direct
importer; and the evaluating walk — `_handle_tree` calls `_invalidate`
on a tree it stops at, one breaking the order constraint or one whose
import has no theory value (ARCHITECTURE §3.3); a nesting node whose
beginning failed calls `_invalidate` on each child; and `_handle_tree`
calls `_invalidate_from` once, under the walk's `Evaluation`, after the
tree's `_evaluate` returns and before the tree's store and flush: with
the position after `stopped_at` when the tree's `_evaluate` stopped
there — after the destination instead when the stop is a nesting node
above it whose beginning failed; otherwise, when the destination lies
in the tree, with the position after the destination, whether the walk
reached it or a nesting node above it whose beginning failed answered
`None` under `ignore_error`; and not at all for a tree run to its own
`end`. The
walk's result tells it: the destination, or the stop when
`ignore_error` is unset, answers `mode` `None` (`_mode_after`, or the
nesting node itself, below), and
every enclosing node up to the tree's `Theory`, seeing `None` from a
child, runs nothing more and answers `None` itself, with the child's
`stopped_at`; the forest then goes on to the next tree it schedules. A nesting node
whose beginning failed invalidates each child whole, `_invalidate(ev)`,
answers `None` when the destination lies under it — with itself as
`stopped_at` when `ignore_error` is unset — and otherwise copies
its input to its ending and carries on. A resulting state
is released only when the status of the operation that writes it goes from
written to unwritten; a rewrite releases nothing. A nesting node is reached
at its ending.

### 4.2 `edit.py`

Changing the forest: how a submitted construct becomes a node, and the
four entries behind the `edit`, `move` and `delete` tools — `insert`,
`amend`, `delete`, `move`. Each returns what the tool's quickview focuses
on (PRINT.md §5): `insert` and `amend` the batch, its last element the
natural destination (MCP_SPECIFICATION §3.2); `delete` the parent it
left; `move` nothing, the caller holding the moved node.

Two fields of a construct belong to the framework: `kind` selects the
node class (§4.4), and `children` — which no `gen` ever sees — holds a
nesting node's contents, for a class whose construct schema declares
it: a Leaf's is `UnexpectedChildren`, and a nesting class's that
declares none is a field the class does not declare, `UnexpectedField`.
The framework checks the construct's mechanical
shape — no field the class does not declare, required fields present,
types right — against the class's construct schema, by the
tool-argument checker (`check_call`, §4.4), raising `UnexpectedField` / `MissingField` /
`IncompatibleFields` / `InvalidField` before the class is consulted. The JSON tool schemas are
hand-written, as AoA's (`contrib/Isa-Mini/IsaMini/AoA/tools/`).

An `edit` takes the trees' record first — per tree, its qualified name
and its resolved imports, the `Theory` nodes themselves
(`Forest._record`) — and builds everything before it touches the forest:

1. **Construct, detached.** Every construct, in submission order: one
   written as a JSON string read as the object it holds, within the
   levels the call has left, a null `kind` taken as a missing one
   (§4.4); a `children` of `GivenLater`, or null, dropped where the class
   declares `children` (MCP_SPECIFICATION §3.1); the
   `children`-legality checks (`UnexpectedChildren`,
   `ChildrenNotInheritable` — decidable from the RawAST and the `kind`
   table alone, so they run before any `gen`), the class lookup, the
   schema check (§4.4; a `children` that is not a list meets it there,
   `must be a list`), the forest's shape — the edit asks the forest's
   `cannot_place` for the class and its parent, which answers a remedy
   for a class other than `Session` and `Theory` under the root or a
   `Session`, where no evaluation reaches the node, raised as
   `BadNodeParent` (EXCEPTIONS.md §3); a session's and a theory's `gen`
   check their own parent —, `gen` on the construct as the check read it,
   then — for a nesting class — its `children`, built
   by the framework onto the fresh, still-detached node the same way. The
   framework assigns each new node a fresh state slot and reads the name
   off the finished node: a name outside the grammar of
   MCP_SPECIFICATION §2 (`InvalidName`), or an id component
   that collides with a surviving sibling's or with the
   batch's (`DuplicateName`), is refused; a
   class may also declare that its names live in a forest-wide namespace
   — `Theory`'s short names — and the framework then refuses a name a
   node of the forest (less the node the amend replaces, which is
   leaving) or an earlier construct of the call already bears there,
   compared without regard to case, since Isabelle refuses two theory
   files whose names differ only in case (`DuplicateTheoryShortName`,
   naming the holder), finding the forest's by walking it.
   Each construct is built with the batch's earlier constructs and its
   batch's role in its `NodeConfig` (§4.1): an amend's batch under
   `Amendment(old)`, its first element the replacement; a construct's
   `children` are a batch of their own, inserted. The amend loop walks
   the whole submitted list, so every `raw_ast_path` indexes the agent's
   own list. On every node built that has a construction job the
   framework then writes the call's `auto_construct` on the job
   (CONSTRUCT_INTERACTION §3.2); the value does not travel in
   `NodeConfig`, and no class sees it, as none sees `evaluate`.
2. **Gates.** The hooks that may still veto (§4.1's events), `BadEdit`
   their only voice.
3. **Commit** — first the copies of ARCHITECTURE §3.4, one round trip
   made before the synchronous block (`move` has two copies to make,
   below; the others one): the predecessor's resulting state is copied into the first
   new node's slot, and only when the predecessor operation has written
   it: `ready`, or a stop whose copy-through counts — not a failed
   beginning, which writes nothing: the block's result, when the walk
   goes on, is its ending's write (§4.1) — judged from
   the instant status (`evaluation_status`); every other new slot stays empty, as befits
   `not_evaluated` nodes. Then one synchronous block, nothing awaited
   inside it, so a call holding no lock never sees a part-changed forest
   (MCP_SPECIFICATION §5): on amend first the carry — the replacement's
   `_copy_carried_job(old)`, which, for a replacement of the replaced
   node's own class, asks `_carries_job_from(old)` and copies the old
   job's image (CONSTRUCT_INTERACTION §3.1); what the
   question raises is the class's bug, raised while the forest is
   untouched —; then the pointer surgery, which cannot fail — the
   batch is linked in; on amend the replacement takes `old`'s position,
   state slot, identity number and children, and with the identity every
   agent's keys for the node are removed (PRINT.md §4) —; then
   the seen set's marking: `insert` and `amend` take the calling agent,
   `agent: Agent | None`, None for a caller outside the tools, and every
   node the commit created — the batch with its descendants, on amend the
   replacement and those after it, never an inherited child — gets the
   fields' key in that agent's set (`Conversation.remember`); then the in-memory
   invalidation, `Forest._invalidate_from(position, ev)` (§4.1; `move`
   calls it at two positions, below), a plain
   function on the edit's `Evaluation` — the statuses written
   `not_evaluated` through the setters, which release the slots, drop a
   node's evaluation job when the operation written is one the node's
   jobs depend on (§4.1, "Status") and mark the nodes for the store onto
   it, and fire `on_invalidated`; the cascade to the importers through
   `Theory`'s
   ending setter, and through the comparison of the record with the
   trees as they now are (`Forest._invalidate_changed_trees`, plain: a
   tree present in both whose record changed is invalidated whole,
   `_invalidate(ev)`; the names that vanished are returned for step 4's
   `theory_delete`); then the other completed
   events, in which the framework cancels a deleted or amended node's
   construction job and drops its evaluation job (CONSTRUCT_INTERACTION
   §9); then one store transaction writing every node changed — the new
   rows, the `children` row, every node whose status the commit wrote and
   every node still in the forest that a completed hook fired on — and
   deleting the rows of a deleted subtree (ARCHITECTURE §4.1); an amend
   deletes nothing, its identity passing to the replacement, whose rows
   replace `old`'s; `_store_node` refuses, with `TAT_InternalError`, a
   node whose parent chain does not reach the forest. A transaction that fails
   raises `TAT_DisasterError` (EXCEPTIONS.md §1): memory and the database
   have parted, and the conversation ends.
4. **The round trips**, after the block: every qualified name that
   vanished is removed from the ML theory table (ARCHITECTURE §3.4;
   §4.3's `theory_delete`), the released slots are deleted
   (`state_delete`), and the works that the block withdrew are cancelled
   (CONSTRUCT_INTERACTION §3.5); then
   the caller evaluates when the call's
   `evaluate` says so (MCP_SPECIFICATION §3.2), with `checks` `"quick"`.

A failure anywhere before the commit aborts the call with the forest
untouched: there is no rollback, because nothing happened to roll back.

**Entry points and the lock.** The tool entries that hold the forest's
lock — `edit`, `move`, `delete`, `evaluate_to` — hold it across the whole
call; `recall` and the four construct tools —
`construct`, `cancel_construct`, `check_construct`, `answer`, each
synchronous from its checks to its change — take none, and a plugin's tool
at most until it has copied the state it reads (§4.6) (MCP_SPECIFICATION
§5, CONSTRUCT_INTERACTION §9). A call is cancelled only by the
conversation's ending (ARCHITECTURE §9). `evaluate_to`'s tool entry
takes it and drives the walk through `Forest._run`, holding it through
`blocking`'s wait and the quickview — `Node.evaluate_to` takes it itself
for a caller outside the tools; an edit's tool entry takes it
and calls `insert`, `amend`, `delete` or `move`, which assume it held, as
does the walk each ends with — `insert` and `amend` with the calling
agent. One ordering fact: `gen` awaits the ML
side's loader lock (§2.3) while the forest lock is held; nothing on the
ML side ever waits for the forest lock, and that order must stay one-way —
it holds by construction, since a job's report is settled in one
synchronous step under no lock (CONSTRUCT_INTERACTION §3.3) and no lock
holder awaits a job's task.

`move` re-homes a node with its subtree — a copy on the source side and a
copy on the destination side (ARCHITECTURE §3.4), in this order in one
round trip before the commit's synchronous block (step 3). It asks the forest's
`cannot_place` for the node's class and the new parent first, as step 1
does, and a session's and a theory's `on_moving` check their own parent. Its invalidation runs
from two positions, each whose input the move changed: the source
successor's, taken after the pointer surgery — the parent's ending when
the moved node was last — where the successor now reads the
predecessor's result, so that tree's ending and through it that tree's
importers are invalidated too; and the moved node's new position, which
takes its whole subtree. The setter's guard makes the overlap of the two
harmless. The subtree's slots
travel with their nodes, whose names they remain (ARCHITECTURE §3.1); no
slot is deleted. One value may be released: the moved node's old input,
when nothing wrote a value at the destination — its writer is still
current, so no release would otherwise clear it.

### 4.3 `isabelle_driver.py`

`round_trip`, the one door to the wire: it makes the bare round trip,
`Connection.raw_callback`, on a connection, records it in the log
(LOGGING.md §5), and holds the shield and the classification below.
`call` is a conversation's: it takes the `Conversation` and goes to the
major (§4.7), or in a compile to the Isabelle that called. A job's work
alone goes elsewhere, to the worker the driver chose (`Job._send`,
CONSTRUCT_INTERACTION §3.5). `Conversation.connect` makes `call` the
`callback_handler` of the major's connection, or of a compile's, so what a
library asks through
`Connection.callback` goes through `call` too. Then one function per callback the
framework's ML side offers (§2.6): each knows the callback's name and the
MessagePack shape of its arguments and result, and nothing else does; the
framework's modules, and a `gen` reading over the wire, call these
functions. `plugins_state` fills the slot of the tools without a
`location` (§2.6, §4.6); `theory_delete` removes vanished qualified names from the
theory table in one round trip; `check_new_theory_short_name` answers one
of `Taken(holder)`, `Reserved()` and `Free()` (§2.3), the wire's tagged
list read here and nowhere else; `check_session` answers the first
defect `Session.gen` must report, or none (§2.3), the wire's tagged list
read here likewise; `log_directory` names the log directory to an Isabelle
(§2.6), through `round_trip`, since its
connection need not be the conversation's; `reset` cancels every job's future, empties
the state slot table and the theory table and begins a fresh Isabelle-side
log (§2.6, LOGGING.md §5) — a fresh conversation begins on the same
Isabelle process (ARCHITECTURE §9) — through `round_trip`,
since it runs before any `Conversation` exists and the
Python side records it nowhere; it is the first act of every conversation
the test harness hands out, and called by nothing else: no case receives
a conversation once the Isabelle-backed part of the run has ended, and a
case that ends while a task it started is still inside a shielded round
trip is harmless, because the ML side's dispatch serves one callback at a
time. A node class's own callback (§2.5) is not here: the class's call
hook names it and the framework calls it, through `call` (§4.1), the shape
being between the class and its own ML half (ARCHITECTURE §6.2). `call`
raises `TAT_IsabelleError` from an exception the callback let escape, or
from a failure of the wire contract such as no callback registered under
the name — a bug either way (EXCEPTIONS.md §1), a library's callback
included: a library function that reads an answer out of an
`IsabelleError`, as `Isabelle_RPC_Host`'s `universal_key_of` reads an
undefined name, ends the conversation instead. When the major is gone,
before the call or under it, the RPC library raises a connection error:
`call` reports the loss (§4.7), waits for the conversation's ending and
raises what ended the conversation, so that every such call ends as the
conversation does; in a compile, which has no `Job_Driver`, the connection error
is what ends it. A tool body's cancellation path starts no round trip,
nor does the `try/finally` of a construction job's `_run`
(CONSTRUCT_INTERACTION §3.2): the ending cancels them and waits for them
(§4.6), and the ML side may be long in a callback. `call` shields the round
trip: a callback is a two-phase exchange on the RPC connection that must
not be interrupted, so a cancellation of the caller unwinds it at once
while the round trip in flight completes on its own and its result is
dropped. Every piece of Isabelle text is an `IsaTerm`
(`Isabelle_RPC_Host.unicode`, shared with AoA): one value holding the
text in both spellings, `unicode` as the agent writes and reads it and
`ascii` in Isabelle's `\<name>` form, the only form Isabelle/ML reads;
built by `IsaTerm.from_agent` at `gen` and by `IsaTerm.from_isabelle`
where Isabelle's text comes back, `str()` refused, two equal when their
`ascii` is. Printing and emission write `.unicode`, a compile
converting each file whole (COMPILATION.md §2); every ML call sends
`.ascii`; the store holds `.unicode`. A function here takes it and
sends `.ascii`, and wraps the text Isabelle returns with
`IsaTerm.from_isabelle`, so no caller converts.

### 4.4 `plugin.py`

Imports every package in the list the ML side collected
(§2.6) — the `python_packages` the node class theories registered.
`@TAT_node` fills a process-wide registry as classes register;
`TAT_import`,
`TAT_instructions`, `TAT_skill` and `TAT_tool` fill four more, `imports`,
`instructions`, `skills` and `tools`, each entry with the module that registered
it; the sweep at the start of `load` clears every registry of entries
whose module is gone, and `load` returns, in `Loaded`, this
conversation's kind table — the framework's two classes and the listed
packages' — the assembled `edit` schema from it (PLUGIN_SYSTEM §1), the
imports and the tools the listed packages define
(`Loaded.tools`, each a `Plugin_Tool`), and
`Loaded.guidance`, a `Guidance`: the instructions and the skills of the
modules `FRAMEWORK_GUIDANCE_MODULES` names, a module under one counting,
then the listed packages', a text, a skill or a tool registered with
`when` only when its `when` holds of the conversation's `Configuration`,
which `load` takes (PLUGIN_SYSTEM §1). Each theory and each text is selected once,
at its first registration. The forest keeps
the table (§4.1). What the loader
checks at registration and at assembly, and how it completes the `edit`
schema, is PLUGIN_SYSTEM.md. `check_call` — given a schema, the holder,
and whether it checks a construct — is the one checker: of a tool
call's own arguments against the tool's schema, the one object the
agent is told, less its defaults, and held to; and, handed one by one by
`edit.py`, of each submitted construct against its class's construct
schema, the holder the kind, `kind` passed over unread — the kind table
chose the class from it, and it may be a bare `const`. Shared by both:
a field the schema does not name, a required one missing, a type, an
integer outside the signed 64-bit range — which MessagePack holds on
the wire and in the store — whatever the schema's number type, `must be
a 64-bit integer`, a string holding U+0005 or U+0006, `cannot hold
Isabelle's internal markup (U+0005 or U+0006)`, an `enum` by membership, an empty list under
`minItems: 1`, an object's
fields by their names and a typed `items`' elements by their index, a
`$ref` followed into the class's `$defs`, an `anyOf` in this order — a
value of no arm's JSON type, `must be` the arms' distinct JSON types,
each once, in the order the schema first names them, joined by `or`,
`null` the phrase of a null arm; a
value of one arm's type, against that arm; an object among objects, a
field none of them declares, `UnexpectedField`, whose `it takes` lists
their fields in the order they first appear; then, the objects told
apart by a choosing field, that field missing, `MissingField`, then its
value not a string or outside every arm, `must be one of …`, then the
chosen arm; the objects told apart by their fields, no arm declaring
every field the object carries, `IncompatibleFields`, naming fields of
the object, in its order, that no arm declares together and none of
which can be left out, then, of the arms declaring them all, the one
whose required fields the object carries all, and where there is none,
`MissingField` for the first required field each of those arms lacks,
the arms in the schema's order, each field once — the innermost at
fault reported, so a typo in a field's name is told before the hole it
leaves; and an `items` that
names `Construct` or a node class — `edit`'s `constructs`, a class's
`children` — checked to be an array, with `minItems` where declared,
its elements left to `edit.py`, which checks each against its own
class's construct schema (§4.2) — where a node may stand is not the
schema check's: the edit checks the forest's shape (§4.2), and the
placement check runs at evaluation (§4.1).
The tool call's entry point alone, before the check, refuses an
argument nested deeper than 100 levels, each object or array a level,
`must not be nested deeper than 100 levels`, and marks every refusal as
the call's on its way out (`RawASTError.of_tool`), which `MissingField`,
`UnexpectedField` and `InvalidField` render as tool and argument
(RENDER_BASELINES §2); `_plugin_tool` marks the same way what a plugin's
tool's function raises (§4.6); a construct's
refusal is never so marked, renders with the word `field`, and its `it
takes` lists the top-level fields less `kind` and `children`. The
vocabulary is one, the JSON types' phrases, held once.
The check answers the arguments as read, each object and array it
checked a new one, its input unchanged; a value it accepts as written is read as written, and only
what it would refuse is recovered (MCP_SPECIFICATION §1). An object is
read in this order: a name the schema does not declare refused,
whatever its value; a field written `null` whose property admits no
null taken as not written — absent if optional, its default if required
and declaring one, `MissingField` otherwise; a required field not
written given a fresh copy of its `default`, else `MissingField`; each
value read against its property, the fields in the order written, the
defaulted ones after. In a union of objects the fields written `null`
that some arm declares and none admits as null are set aside before the
arm is chosen, and a required field with a default is never one an arm
lacks. A string that no arm takes as a string — an arm of type
`string` without an `enum`, or whose `enum` holds it — is read as JSON
text (`decoded`): JSON's own spellings alone, no `NaN` or `Infinity`;
where the value is a boolean, a number, an array or an object and an
arm is of that type, the value replaces the string, its strings
repaired by `agent_string` and read on as if written there, so that
every recovery applies inside it; otherwise the string stays and is
refused. A string is read only if what it holds nests no deeper than
the levels left where it stands — 100 for a tool's argument, 99 for a
construct, 98 for its fields, 97 for an element of its `children` — so
that no tree of constructs passes 100 levels however it is written.
An element of an array is never "not written". Each recovery is
recorded by its path and how it was read, `default`, `null` or `string`;
the callers log it (LOGGING.md §4).
Before the check, the input layer repairs every string of a tool call
(MCP_SPECIFICATION §1): `agent_arguments(arguments)` hands back the
arguments in new containers, every string through `agent_string`, an
argument nested deeper than 100 levels as it is, for the check to
refuse. `agent_string` makes a lone UTF-16 surrogate U+FFFD, and reads
a string holding U+0005 or U+0006 with a port of Isabelle's
`YXML.parse_body` and `XML.content_of` (yxml.ML, xml0.ML), which walks
the body with a stack of its own, the agent setting its depth: where
Isabelle's `Syntax.parse_input` (syntax.ML) reads source text — a body
of one text node, or of one `input` element whose position properties,
where present, are integers — it returns that text, and the string
unchanged otherwise, for the check to refuse.
`validate_call_schema(schema, where)` refuses, as the tools are built
(§4.6), a schema saying anything the check does not enforce or its
sentences cannot say, and one saying too little for the check to read —
an object without its `properties`, an array without its `items` — so
that the two cannot drift apart. A tool's schema comes from a closed
grammar of its own: a well-formed JSON schema that is an object carrying
`properties`, `additionalProperties: false` and a `required` within
them; a `string`, an `integer` or a `number`, each optionally with an
`enum` of one or more values of its type; a `boolean`; an `array` with
`items`, a schema of this grammar — or, for `edit`'s `constructs` alone,
the `$ref` to `Construct`,
whose elements the check leaves to `edit.py` (above) —, and
optionally `minItems: 1`, the only count its sentence can say;
`description` anywhere, `$defs` at the top alone; and one property
declared as a bare `object`, `answer`'s `answer`, which the check reads
as "an object" until the pending question's own schema — itself within
this grammar — takes its place at call time (CONSTRUCT_INTERACTION §5).
A required property may carry a `default` in its entry, a value the
property accepts as written (PLUGIN_SYSTEM §5); `as_shown(schema)` is
the schema less every `default`, which is what the agent is shown.

The argument schema grammar lives here too. A declaration's annotations
come from a closed grammar — `str`, `bool`, `int`, `float`,
`Literal[...]` of strings, `list[X]`, a non-empty list
`Annotated[list[X], NON_EMPTY]` (the marker is `model.py`'s), a
TypedDict, and unions — each field
optionally wrapped in `NotRequired[X]` or `Required[X]`, which the
loader reads off the annotation itself — which, through the agreement
check (PLUGIN_SYSTEM §5), keeps every construct schema within what
`check_call` enforces and its sentences can say, RENDER_BASELINES §2's
vocabulary. A union's arms are `str`, `bool`, `int`, `float`,
`Literal[...]` of strings, `list[X]`, TypedDicts and `None` — JSON null, the arm
`{"type": "null"}` of the construct schema's `anyOf`, admitted as an
arm of a union and nowhere else —, no two of one JSON type —
`int` and `float` are both numbers — except TypedDicts that are told
apart, in one of two ways. A field could choose among them when every
arm requires it as a `Literal` and its values in each arm are disjoint
from its values in every other. By a choosing field: exactly one field
could choose, and its value chooses the arm. By their fields: no field
could choose, and of every two arms one requires a field the other does
not declare — so that no object carries every field one arm requires
and only fields it declares, for two arms at once — and a field both
declare has the same annotation in both, a `Required` or `NotRequired`
wrapper set aside — so that what the arm an object is checked against
says of a field, every arm declaring that field says. The value's JSON
type chooses the arm, and among TypedDicts the choosing field's value
or the fields the object carries. A non-empty list is never an arm: its
refusal, `must not be empty`, speaks for the whole field, and would be
false where another arm accepts what it refuses. A `Literal` is, beside
arms of other JSON types: a value of no arm's JSON type, and a string
outside its values, are told every arm, the `Literal`'s by its values
(RENDER_BASELINES §2). There is
no `Any`: a field the construct schema structures is checked as deep as
the value goes, and the grammar offers no field left opaque. No
TypedDict nests itself: recursion happens only at `children`
(PLUGIN_SYSTEM §3). `@TAT_node` refuses anything else when the
class is registered, as it refuses an annotation Python cannot resolve.
A submitted construct is checked against its construct schema, not the
declaration, by `check_call` (above), which `edit.py` runs before the
class's `gen` (§4.2); the declaration types `gen`'s `raw`, and the
agreement check (PLUGIN_SYSTEM §5) — comparing values, fields and arms
as sets, since an annotation does not reliably keep its order: typing's
cache hands one union's arms, or one `Literal`'s values, to an equal
one written in another order — is what makes the two one object.

### 4.5 The plugin `Isabelle_Std`

The node classes of Isabelle's standard commands (ARCHITECTURE §2.2)
are one plugin, `Isabelle_Std`; `Session` and `Theory`, which carry the
forest's structure, are the framework's and live in `model.py`
(ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6). The plugin's theories
and ML live under `Isabelle_Std/`. TAT's own `ROOT` declares two
sessions whose parent is `Minilang_AoA`: `TAT_Std in
"Isabelle_Std/TAT_Std"`, one theory importing `Minilang_AoA.Minilang_AoA` and
`Concept.Concept`,
registering the AoA tasks `Define`'s and
`Inductive`'s constructions run under and setting the configuration option
`typedef_overloaded` (node_classes/COMMON.md §4), nothing of the
framework; and `TAT_Isabelle_Std
in Isabelle_Std`, which imports the sessions `Theory_Agent_over_Trees`
and `TAT_Std`. The parent being `Minilang_AoA`, TAT's whole session
structure requires `Minilang_AoA` to resolve — so TAT requires Isa-Mini
present, which is no loss, since the AoA search the plugin's
constructions run and the `stored_proof` proof method its files name
are reached through it, and TAT without them does nothing
(EVALUATOR_DESIGN §5); and
TAT requires the concept component (contrib/concept), whose session
`Concept` `TAT_Std` imports, on the concept feature's Isabelle2026 tree. Its
theory `TAT_Isabelle_Std` imports
`Theory_Agent_over_Trees.Theory_Agent_over_Trees` and `TAT_Std.TAT_Std`
and loads from `Isabelle_Std/ML/` the plugin's shared ML —
`TAT_Proof_Obligation.ML`, `TAT_Mixfix.ML`, `TAT_Lifting_Closing.ML`,
`TAT_Subscript_Syntax.ML`, `TAT_Parent.ML` —
then one ML file per node class whose evaluation runs a command,
`TAT_Lift_Definition.ML` after `TAT_Lift_Definition_Command.ML`, which
runs the `lift_definition` command with its refusals rendered
(node_classes/LIFT_DEFINITION.md §6), and `TAT_Inductive.ML` after
`TAT_Theorem.ML`, whose unused-variable check and the writer of its
sentence (node_classes/COMMON.md §4), whose `lemma` transition and whose
printers of a term and a type it calls; and, also after `TAT_Theorem.ML`,
the callbacks of the plugin's tools: `TAT_Concept_Rules.ML`, of
`concept_rules` (CONCEPT_RULES.md §5), which calls its printers of a rule
and a term, `TAT_Concept_Syntax.ML`, of `concept_syntax`
(CONCEPT_SYNTAX.md §5), which calls its `premise`, and
`TAT_Write_Experience.ML`, of `write_experience` (WRITE_EXPERIENCE.md §6).
The Python half is the subpackage `isabelle_theory_agent.std`, which the theory's
registrations name (§2.5), `common.py`, one module per class
(node_classes/COMMON.md), and `concept_rules.py`, `concept_syntax.py` and
`write_experience.py`, the tools'. A working directory takes the plugin with `-P
TAT_Isabelle_Std.TAT_Isabelle_Std` to `isabelle TAT_new` or `isabelle
TAT` (§5) and is launched on the base heap `TAT_Std` (`-l`), so
that neither AoA's theory nor `TAT_Std` is loaded from source at every launch;
`TAT_Isabelle_Std` being on the session search path, no `-d` is needed.
The plugin declares the import `TAT_Std.TAT_Std` for the forest's
theories (PLUGIN_SYSTEM §1; node_classes/SESSION_AND_THEORY.md §2), so a
forest's ROOT names the session `TAT_Std` and a finished forest builds on
it. Its package registers three instructions (PLUGIN_SYSTEM §1): beside the
term fields' description, which says the same (`common.TERM_DESCRIPTION`),
``In every Isabelle/HOL term, annotate each literal number with its
type, e.g. `n + (1::nat)`.``; the concept guide
(node_classes/CONCEPT.md §10); and, while the tool `write_experience` is
offered, its guidance (WRITE_EXPERIENCE.md §5).

`Theorem` is its first class. The two job classes are
`With_Proof_Obligations`'s (node_classes/COMMON.md §3): `Proof_Job`, the
construction job, whose `_run` drives the AoA search and returns the
proofs as the job's product, which
the framework stores on the node; and `Proof_Check`, the evaluation job,
whose work is the replay of those proofs. The framework, not the class, posts the jobs' notifications
to the owner's or starter's mailbox (CONSTRUCT_INTERACTION §3.4) and
cancels or drops the jobs when the node is deleted or amended (§4.2).
`common.py`'s `Proof_Keys`, a tree's per-tree object, gives each proof
its key as the file names it and writes the tree's proof store through
the plugin's one compile callback, `TAT.Proof_Obligation.append_proof`
(node_classes/COMMON.md §3; COMPILATION.md §3, §5).

### 4.6 `mcp.py`, `mcp_server.py`, `toplevel.py`

`mcp.py` implements the tools of MCP_SPECIFICATION §1. A tool's body
returns its text, alone or with the trailer it asks for (`With_Trailer`),
and the tool boundary in `mcp_server.py` (below) makes the result: the
body's text, then the caller's undelivered messages — `jobs.deliver`
takes the mailbox — then the trailer, made once the messages are taken
(CONSTRUCT_INTERACTION §5). `tools(forest, loaded, client)` answers
the conversation's list: `framework_tools`, then the plugins' (below).
`framework_tools(forest, loaded, shown)`
builds all nine of TAT's own — `edit`, `move`, `delete` (TOOL_SCHEMAS.md), `recall`
(RECALL.md §3), `evaluate_to`, and `construct`, `cancel_construct`,
`check_construct` and `answer` (CONSTRUCT_INTERACTION §5), the last four
only when a loaded class names the job class each needs
(CONSTRUCT_INTERACTION §3.1) — through one
builder, `_tool(name, description, schema, run, read_only, log)`, which
validates the schema as the tool is built (`plugin.validate_call_schema`),
shows it less every `default` (`plugin.as_shown`) and, inside the tool's
body and so after the tool log's `call` record, repairs every string of
a call (`plugin.agent_arguments`, the input layer, §4.4), then checks
the call against the schema before the entry runs (`plugin.check_call`,
§4.4), enums and `minItems` included, and hands the entry the arguments
as the check read them, writing the `recovered` record when it recovered
something (LOGGING.md §4) — so no entry can skip the check, and none
retypes anything off the schema; `edit`'s dispatches on an `action` the
check let through; `answer`'s entry checks the call once more, against
the schema with the pending question's in the bare `answer` property's
place, and hands `receive` the answer as that check read it
(CONSTRUCT_INTERACTION §5);
`read_only` is MCP's `readOnlyHint`, true for `recall` and
`check_construct`, which change no node and no job; the schemas
come from `tools/*.jsonc`, `edit`'s `shown(Loaded.edit_schema)`, `shown`
being the client's `advertised_schema` (PLUGIN_SYSTEM §4), the identity
by default, and the descriptions of `construct`, of `check_construct` and of
`evaluate_to`'s `checks` are completed at start from the loaded job
classes' titles. A forest-changing
tool's entry then holds the forest's lock across the change, the
evaluation the call asks for and the quickview, naming the refused
operation on a `TAT_Error` raised by the change (EXCEPTIONS.md §4)
through one context manager, which also yields the phrase the `Done`
line carries; the walk raises none
(ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6). The change is `edit.py`'s
entry with its Location (ARCHITECTURE §1) resolved here, once for both
tools: `edit`'s `append`, `insert_before` and `insert_after` are `move`'s
`into`, `before` and `after`, the end of the anchor's children or the
anchor's index, one past it for `after`; for a move the index is counted
after the node's removal, so a sibling before which the node stood
loses one. Refused before the model: a leaf as an `into` anchor
(`HoldsNoChildren`), `Sessions` anywhere but as one (`ProtectedNode`,
raised by the one id resolution every forest-changing entry goes
through, which `_location` does for its anchor), and a `before`/`after`
relative to the moved node itself (`MoveBesideItself`), and an `amend`
whose caller's seen set lacks its target's fields' key, right after the
target is resolved (`FieldsNotSeen`, PRINT.md §4).
`evaluate` runs the walk through `Forest._run` under the lock already
held (§4.1). The result is the `Done` line over `Forest.render(forest,
Relative_Focus(…))` with PRINT.md §5's nodes and depth. `recall`'s entry
resolves its id through `Forest.resolve`, `Sessions` included, and
answers `Forest.render(node, Recall)` alone; with no id it answers
`Forest.render(forest, Briefing)` alone, the briefing (RECALL.md §2).

A plugin's tool (PLUGIN_SYSTEM §1) is built from its `Plugin_Tool` through
`_tool` too, so its calls are repaired and checked as any other's. When
there is one, `tools` first fills one slot of the conversation's with the
state of the plugins' theories (`isabelle_driver.plugins_state`), which every
schema function and every tool without `location` is given. A tool with
`location` goes through `_read`. Under the forest's lock it resolves the
location as `move`'s is, through `_location`, and refuses one outside every
theory; when the state there (`_source_before`) is not written, it refuses
the call or, with `evaluate`, runs a walk up to the location, its starter
the caller and its `checks` `quick`; and it copies the state into a
slot of the call's own. The tool's function then runs on the copy, the lock
released; a `RawASTError` it raises is marked the call's as it leaves
the function, with `location` or without (§4.4). The slot is deleted when the function returns or raises a
`TAT_Error`, and on no other path, where the conversation is ending and no
round trip may start (§4.3). A call that ran a walk has `evaluate_to`'s
trailer: with the function's text, with the stop line when the walk did
not reach the location, or set on the `TAT_Error` the function raised
(`_set_trailer`), from which the tool boundary takes it.

`mcp_server.py` builds the server: one Streamable HTTP server on
`127.0.0.1:<port>`, one endpoint `/mcp`, a low-level `mcp.server.Server`
from the Python `mcp` SDK, listing each tool with its description, its
schema, its `readOnlyHint` (MCP_SPECIFICATION §5) and the client's
`_meta`, its class's `tool_meta` (CLIENT_HOOKS.md §2) — TAT's own
transport code, with no dependency on Isa-Mini; two lessons from AoA's
(`contrib/Isa-Mini/IsaMini/AoA/mcp_http_server.py`): the session manager's
lifetime stays inside one asyncio task, and — unlike that file, which
sleeps — the port is bound before anything is announced, never waited
for. It serves both MCP eras, the handshake era and 2026-07-28
(CONSTRUCT_INTERACTION §2); its session manager keeps a handshake-era
session for as long as its client holds it. The server answers the SDK's
check of a 2026-07-28 call's `Mcp-Param` headers from its own table of
the advertised schemas, so `tools/list` runs for the client's own
listings alone. The server is given the
SDK's transport security settings — the allowed host is `127.0.0.1` with
the bound port, the spelling the printed URL uses too — so a request whose `Host` or `Origin`
header is not TAT's own is refused before dispatch; without them the SDK
checks nothing.

The tool handler TAT registers is the tool boundary of EXCEPTIONS.md §1.
Three things about it hold the design's invariants.

- The SDK checks no call's arguments: the framework checks a
  submitted construct against its class's construct schema itself, by
  `check_call`, and answers `UnknownKind`, `MissingField`,
  `UnexpectedField`, `IncompatibleFields` and `InvalidField`
  (EXCEPTIONS.md §3); no message of
  the SDK's reaches the agent.
- It renders a `TAT_Error` into the result and renders nothing else. Any
  other exception enters the conversation's ending (below) as its cause, and
  reaches the user as EXCEPTIONS.md §1 says. The handler does not raise it,
  because the SDK answers the client whatever a handler does: any value it
  returns is a result, and any ordinary exception it lets escape a JSON-RPC
  error, which the agent would retry against.
- It runs the call's body as a task outside the request's cancel scope and
  waits for that task shielded, so neither a client's cancellation — its
  per-tool timeout expiring; `notifications/cancelled` in the handshake
  era, the call's stream closed on 2026-07-28 — nor the SDK's unwind
  reaches a body mid-edit: the client loses its answer, and the body
  finishes and releases what it holds. After the body the handler takes a
  checkpoint, letting a pending cancellation through instead of
  answering: in the handshake era the SDK answers the client itself once
  the handler returns, and on 2026-07-28 nothing is answered; only past
  the checkpoint does it take the caller's messages from its mailbox and
  attach them (CONSTRUCT_INTERACTION §3.4), so a call nobody receives
  leaves them for the next. Before the body starts it sets `call_seen`
  to a fresh list, which every key the call adds to the caller's seen
  set joins (§4.1); a call nobody receives has those keys removed from
  the set, and its `given_up` record lists them (PRINT.md §4).

**The conversation's ending** is the server's one state besides serving.
It is one object, the ending object, which `toplevel.conversation()`
enters as a context right after the `Log` (below) and hands to the
`Conversation` and to the server: it holds the `Log`, the ending's
future, the `Forest` once that is built, the tasks it will cancel and
wait for, `end(exn)`, `spawn(coroutine)` and `run(coroutine)`; the server
registers its tool bodies through `spawn`, and a construction job's run is
spawned through it (CONSTRUCT_INTERACTION §9). `run` is `spawn` for the
long waits of the start: it returns the work's result, a failure of the
work enters the ending, and once the ending is entered, by whatever door,
it raises what ended the conversation. The ending is entered when a
handler catches anything that is not a `TAT_Error` — a bug or a
`TAT_DisasterError` — when the major is lost (`TAT_MajorError`) or the
user ends the conversation (`TAT_Interrupt`), when no worker can ever run
a job (`TAT_ClusterError`; all three §4.7), when a job's
settlement, a `make` or `work_call`, or the
`/hook` path's judgement raises anything at all, when a construction run's
`_run` raises while its run is still its job's, when a tool call arrives
that no `PreToolUse` announced (CONSTRUCT_INTERACTION §8), when the
subclass refuses a client or an agent with a `TAT_StartupError` — the
client's version or name, a client that states no name and version,
Codex's sandbox, the main conversation with no transcript (below) — when
the RPC library cancels `launch_TAT` because the Isabelle that called is
gone, at the server's exit, for whatever escapes the
third layer, so that the server stops only after the ending's calls are
answered, or at the exit of the second layer or of the context, for
whatever else escapes the start
or a compile once the log exists, a `TAT_StartupError` included;
whichever door is reached first enters it, and `end` writes the `ending`
record there (LOGGING.md §4); a cause reaching `end` after that, whenever
it arose — for example a tool body's failure read only after another door
entered the ending, the unwinding's own work failing, the major
going — is written `while_ending` there, once each, and changes nothing;
the first cause reaching `end` again by a later door is not written
again.
In it `end`, in one synchronous stretch, cancels every running
construction job — the jobs found by walking the forest, no registry;
none when the `Forest` is not yet built — through its own `cancel(None)`,
drops every evaluation job without a round trip, and cancels every
working call's body and every other spawned task; each handler answers
its own call — the one that ended the conversation included — with the
line of RENDER_BASELINES §4 for what ended it, taking no lock and
touching no forest. The line is chosen by the exception's class: a
`TAT_DisasterError`, Isabelle gone and the user's end have their own
lines; a refusal raised while serving — the `TAT_StartupError` subclass of
EXCEPTIONS.md §3, whose constructor requires its line — carries its line
itself; everything else is the internal error's line, which no refusal
can reach. The ending's
cancellation reaches a working call's handler as its own wait failing,
which the handler answers rather than passes on — a handler that passes it
on answers nobody; a call whose client has already given up stays on the
handler's checkpoint path and is answered by nobody; a tool call whose
body completed — before the ending reached it, or after ignoring its
cancellation — is answered what it did. A tool call that arrives while
the conversation is ending is answered the same message, until the server
stops accepting, which it does once the ending is entered; one arriving
after that is refused at the transport. The server then waits for every
request still in flight — the standalone stream, which a client holds
open in the handshake era for as long as it likes, excepted — and for
every task it cancelled, the
bodies and the construction runs, to unwind (§4.3). A round
trip a cancelled body was in finishes on its own, or fails with the
connection; either way nothing reads its result (§4.3). The forest in
memory goes with the conversation, and the database holds its last commit
(ARCHITECTURE §4.1). Then the server stops; the launcher is told of the
end, and the driver ends its workers (§4.7); the store closes; the ending
object's context exits, writing the `ended` record, so that no caller
orders it; and the lock is released.

`mcp_server.py` is also where
the assembled `edit` schema reaches the client (PLUGIN_SYSTEM §4): each
server subclass's static `advertised_schema` gives the form its client is
shown — Codex's each class's `children` offering `GivenLater` alone — and
`toplevel.served` builds `edit` with it; `tools/list` shows every client
each tool's schema as the tool was built, the one a call is held to,
`$ref`s intact (CLIENT_HOOKS.md §3).

Each server subclass also defines `over_limit`, the client's own measure
of a result and its limit (CLIENT_HOOKS.md §2, §3): after the `result`
record, the text about to be sent — the body's, the messages and the
trailer composed — is measured, and when the client would not pass it
to the model whole a `result_over_limit` warning is written (LOGGING.md
§4); the text is sent as it is. A plugin's tool is told beforehand how long
its text may be, the subclass's `result_bound` in bytes of UTF-8: that
limit less 4,096 bytes for the messages and the trailer.

The server has one path beside `/mcp`: `POST /hook`, to which the
conversation's hooks post their payloads (CLIENT_HOOKS.md §1). `TAT_Server` has
one subclass per client, `claude-code` and `codex` (CONSTRUCT_INTERACTION
§8), which implements `configure` (the client's files, the guidance among them), `launch_arguments`
(what the launcher gives the client before the user's arguments,
CLIENT_HOOKS.md §3), `agent_of_call`
(the calling `Agent` of a tool call, from the `PreToolUse` announcement
that preceded it; the handler raises that agent's working-call count
in a `try/finally` around the body as soon as it is named, before any
lock is awaited, and lowers it when the body ends, CONSTRUCT_INTERACTION
§4), `event_of_hook` (the client's JSON into a `stop` or `compaction`
event on an `Agent`, an `interrupt` event on the set of agents the call
may stop, or nothing) and the answer's
envelope — the hook output JSON
each client documents: the announcement's `permissionDecision: allow`
on Claude Code and an empty answer on Codex, a stop's `decision: block`
with the reason, an interruption's `permissionDecision: deny` with the
reason when refused and an empty answer otherwise (`TaskStop` needs no
grant; Codex rejects a bare `allow`), a compaction's empty answer. The
hooks that keep the agents in the agent directory do not come here: a
script `configure` writes answers them without TAT (CLIENT_HOOKS.md §5).
At
every request that reaches TAT, the subclass checks the request's
`clientInfo` — the `name` against the one the subclass expects of the
client `-c` chose, `claude-code` or `codex-mcp-client`, the `version`
against the one its facts were measured on — and refuses a client that
fails, or a request that states no `clientInfo`, with a `ClientRefused`
(EXCEPTIONS.md §3), which ends the conversation (CONSTRUCT_INTERACTION
§8); the launcher prints `TAT cannot serve this client: it is <name>
<version>; TAT requires <client> <version> or newer.` for the first and
`TAT cannot serve this client: it did not state its name and version;
TAT requires <client> <version> or newer.` for the second, `<client>
<version>` being the client `-c` chose and the version its facts were
measured on. The Codex subclass also declares, through the SDK's
`get_capabilities` — so in the `initialize` result and in the
`server/discover` answer alike — the capability under which Codex sends
the sandbox policy in force with every tool call, and refuses a client
whose policy is not TAT's profile (CLIENT_HOOKS.md §5,
CONSTRUCT_INTERACTION §8). The path reads
the payload, then, in one synchronous step under no lock, tests for the
ending and judges the event: a stop or an interruption by
CONSTRUCT_INTERACTION §7's rule, the interruption reading the agents'
working-call counts in that same step, a compaction by clearing that agent's seen
set and what the plugins' tools keep for it (PRINT.md §4), and nothing
more — the agent reads the briefing itself,
`recall` with no id (PRINT.md §5). On Claude Code the announcement of a call is
also where a compaction is detected. The subclass keeps, for each
transcript file it reads, how far it has read it and the
`compact_boundary` lines recorded from it; for each agent, the
`transcript_path` of its last announcement and the agent's own file
under it — the file that path and the payload's `agent_id` name; and
for each session, the `PostCompact` hooks and the boundaries not yet
matched, the second check's account (CLIENT_HOOKS.md §2). At an
announcement it reads the lines the agent's file has gained, and a
boundary not yet recorded, a `transcript_path` other than the one kept,
or the part of the file TAT had read no longer there, is the agent's
compaction event; while a `PostCompact` waits for its boundary, a task
of the ending's reads every transcript of its session. An internal
agent's announcement (CONSTRUCT_INTERACTION §8) — the Claude Code
subclass's `event_of_hook` makes it an `Internal_Announcement` — is
answered the grant, and nothing else is done. A main conversation whose
transcript is not found at an announcement ends the conversation with a
`TAT_StartupError`; a subagent whose transcript has not yet been found
is served, and its transcript is read from the first announcement at
which it exists (CLIENT_HOOKS.md §2, CONSTRUCT_INTERACTION §8).
While the conversation is ending the path answers
status 503 with an empty body, touching no forest. The request is counted
among those in flight, so the conversation's ending waits for it. The
judgement runs under the tool body's rule: anything it
raises enters the conversation's ending, a `TAT_Error` included, since
this path answers no agent and has nothing to render for one; the branch
then answers status 500 with an empty body, so the hook script exits with
a code that is not a block and nothing half-rendered reaches the agent.
The path checks the request the way `/mcp` does — `Host` TAT's own,
`Origin`, when present, TAT's own — with a `TransportSecurityMiddleware`
built on the same settings object the session manager is given. Like
`recall`, it takes no lock and reads the forest as it stands
(MCP_SPECIFICATION §5).

`toplevel.py` holds the start of a conversation and of a compile, and the
two procedures of an Isabelle that begins one: `launch_TAT`
(`@isabelle_remote_procedure("launch_TAT")`), which does not return, and
`compile_TAT`, which returns whether every tree was written and the
report's lines (COMPILATION.md §5); §2.6 lists their arguments. The first
act of every start is `configuration.read` on the `TAT_` variables, before
anything is touched — every fault, an unknown name, a bad value or a
forbidden combination, a line of one `TAT_StartupError` (CONFIGURATION.md
§2). A conversation then reads its cluster's configuration, has the driver
check it (`Job_Driver.check`, §4.7) and tells the user which cluster it is
(CLUSTER.md §4). The rest is three layers of context managers. `host.py` (§4.7) and
`launch_TAT` enter the third, a compile the first alone:

1. **`toplevel.conversation()`**:
   - the working directory's lock, `tat.lock` (below), a working
     directory whose lock file TAT cannot open refused with a
     `TAT_StartupError`, `TAT cannot use <working directory> as its
     working directory: <strerror>`, and one another conversation or a
     compile holds with `<working directory> is held by another TAT
     conversation or compile (its Python process is pid <n>)`;
   - the log directory and its `Log` (LOGGING.md §2, §5), a directory
     that cannot be made being a `TAT_StartupError`, `TAT cannot write
     its log under <working directory>: <strerror>`; the directory is told
     to the launcher at once, and to a compile's Isabelle by the callback
     `TAT.log_directory` (§2.6);
   - the ending object (above), given the `Log`, entered as a context:
     whatever escapes from here on enters the ending at the context's
     exit before it leaves the procedure, and the exit writes `ended`
     once the ending was entered;
   - the `Forest_Store` on `<working directory>/TAT.sqlite`, given the
     `Log` — a compile's read-only, a database without the store's tables
     read as the empty forest (COMPILATION.md §5);
   - the `Conversation` (§4.1), from the working directory, the `Log`, the
     ending object and the configuration.

   A compile then makes its Isabelle's connection the `Conversation`'s
   (`Conversation.connect`, §4.3), loads the plugins (§4.4) and builds the
   `Forest`, handed to the ending object, awaits `compile` and returns.
2. **`toplevel.with_major()`**: the driver, which adopts the Isabelle that
   called or starts one (§4.7); once the major has connected, the plugins,
   loaded in a thread so that the RPC host goes on answering, and the
   `Forest`. Its exit is the part of the ending after the server's: the
   launcher told, the workers ended.
3. **`toplevel.served()`**, which enters the other two. Between them it
   binds the socket, listening on the port
   asked for — 0 for one the system assigns — a port that cannot be
   bound being a `TAT_StartupError`, `TAT cannot serve on
   127.0.0.1:<port>: <strerror>`: so every refusal that needs no Isabelle
   comes before one is started. Then come the tools (`mcp.tools`, above), for the
   `TAT_Server` subclass the client's
   name selects; that subclass, constructed on the socket, from which its port and URL
   derive; its `configure`, given `Loaded.guidance`, which makes the
   agent directory, `TAT.agents/`, when it is absent, and writes the
   client's files into it, the guidance among them, and the two scripts
   into `.tat/` (CLIENT_HOOKS.md: the MCP entry with that URL, the
   settings, the hooks, the instructions and the skills; the Codex
   subclass also looks up the real path of `/etc/resolv.conf` for its
   profile), a file of a skill it cannot read being a
   `TAT_StartupError`, `TAT cannot read <path>: <strerror>`, and a path
   it cannot write or remove one with `TAT cannot write <path>:
   <strerror>`; the server accepting; the port line of `tat.lock`; the
   launcher told (`Launcher.serving`, §4.7) the URL, the agent directory's
   canonical path and the client's launch arguments (`launch_arguments`,
   CLIENT_HOOKS.md §3), before which no client can exist; then serving
   until the conversation's ending (above), after which the layers exit in
   reverse.

`configure` works in four steps. It reads every file of the skills,
before anything has changed; it removes what a launch writes whole — on
Claude Code `.claude/rules/TAT.md` and `.claude/skills`, on Codex
`.codex/skills`; it writes its files, each replacing what stands at its
name; and at each name of the files of the agent clients it unlinks a
symbolic link and makes the name when missing, an empty `.mcp.json` or
an empty folder, leaving anything else there as it is (CLIENT_HOOKS.md
§5). Every name it writes or removes below
the agent directory is reached through real folders only: whatever is
not a folder on the way is unlinked, never followed; at the name a
removal unlinks a link or a file and removes a folder whole, following
no link inside it, and a write replaces a link or a file and fails on a
folder.

Every JSON and TOML file `configure` writes is written from a Python
value through its format's one encoder — JSON through `json.dumps`, TOML
strings through one function of TAT's that escapes `"`, `\` and every
control character, DEL included — and every hook command is built by one
function of the `TAT_Server` base class, which quotes each path with
`shlex.quote`; no value reaches such a file by string concatenation.
`.claude/rules/TAT.md` holds an empty frontmatter block and the
registered texts as given, joined by a blank line; the skills' files and
the two scripts are copies, a skill's file executable when its source
is.

**`tat.lock`** is a non-blocking exclusive `flock` on a descriptor the
procedure keeps open for its whole life, so that the kernel releases it
when the process dies and the `finally` of the first layer releases it
otherwise; `flock`, not a POSIX record lock, because only `flock`
conflicts between two open descriptors in one process, which refuses a
second conversation in this host as well as in another. The holder writes
its pid into the file when it takes the lock and, a conversation only, its
port once the server accepts, one line each, and clears the file on
release; each reader takes the line it needs and no more — the refusal
above the first, the hook script of CLIENT_HOOKS.md §1 the second and the
first, to see the holder is alive — so the refusal's parenthesis is
missing, or still names a holder that died, only between taking the lock
and writing it, and between clearing it on release and closing the
descriptor.

### 4.7 `host.py`, `launcher.py`, `cluster/`

How a conversation's processes (ARCHITECTURE §9) start, learn of each
other's end, and end.

| who ends | who learns | how |
| --- | --- | --- |
| the launcher | the RPC host | end of file on its standard input |
| the RPC host | the launcher | end of file on the host's standard output |
| the RPC host | the watchdog, the major | their connections close |
| the major | the watchdog; the RPC host | its child exits; the connection closes, or the watchdog's report |
| the watchdog | the RPC host | its connection closes |

**`host.py`**, `python -m isabelle_theory_agent.host`, is the RPC host that
`isabelle TAT` and `isabelle TAT_mcp` start. Once TAT is imported, it leaves
the terminal's process group; until then an interrupt at the terminal ends it
at once, nothing being started yet. It then takes its two pipes to the
launcher away from its standard input and
output, so that no stray print enters them and no child holds them; opens the
RPC library's `Server` on 127.0.0.1 at a port the system assigns; and enters
`toplevel.served()` (§4.6). When the conversation's ending is complete it
lets the requests that the server is still answering end — a proof agent's
is one, cancelled when its connection is gone — for at most 30 s, sends
SIGTERM to its process group, so that no child outlives it, and exits 0,
whatever ended the conversation. Its log, which its argument names, is
`$ISABELLE_HOME_USER/log/TAT_host_<the launcher's pid>_<time>.log`: the RPC
library's, with whatever the host, its plugins and their children print.

It starts with one JSON object in `TAT_LAUNCH`, read as `launcher.Launch`:
`working_directory`, `port`, `client`, `cores` (the machine's physical ones,
as Isabelle counts them), `logic` (the base heap), `directories`
(`-d`, absolute), `options` (`-o`, as given) and `plugins`.

**`launcher.py`**: `Launcher`, through which a conversation tells its user
what they should know, has two implementations. A message to a launcher that
is gone is dropped.

- `Channel`, the two pipes. From the host comes one JSON object a line, of
  one key:

  | message | what the launcher does (§5) |
  | --- | --- |
  | `log_directory`: the path | prints it and follows the log |
  | `build_base_heap`: true | builds the base heap when needed, then writes one line to the host's standard input |
  | `line`: a text | prints it |
  | `machines`: names | keeps the last list: what would stay running if the RPC host died now |
  | `serving`: `url`, `agent_directory`, `launch_arguments` | prints the URL; under `TAT` starts the client |
  | `ending`: `code`, `messages` | the conversation's end: the message of a `TAT_StartupError`, a `TAT_MajorError` or a `TAT_ClusterError`, `Interrupt` for a `TAT_Interrupt`, a traceback for anything else |
  | `cleaning_up`: true | prints that the cluster is being cleaned up |

  End of file on the host's standard input, SIGTERM and SIGHUP end the
  conversation, as a `TAT_Interrupt`; once the launcher was told of an end
  they do nothing.
- `Isabelle_Launcher`, the connection of an Isabelle that called
  `TAT_Framework.start`: the log directory and the URL are ordinary output of
  the command that called, and the end is the call's own.

**`cluster/`** holds the conversation's **cluster**, the machines its Isabelle
processes run on, and its **driver**, which starts and ends those processes
and says which of them does a job's work. The configuration selects the
driver by its `cluster` name (CLUSTER.md). `Job_Driver` is what the framework
asks of a driver, its hooks, and what it offers one, the services, whose names
begin with `_`; `Cluster_Driver`, what every driver needs, the queue and the
placement of jobs among it; `Local_Driver`, `local`, the one there is, which
runs the major alone, on the RPC host's machine. A `Machine` is a
computer that **workers** run on, and a `Worker` one Isabelle process. Its id
counts the conversation's workers from 0: 0 is the major, which runs every
operation, and every other
worker is a **servant**, of which `Local_Driver` starts none; no job can run
on one yet, since nothing puts the nodes' states there. A worker is
STARTING, then CONNECTED, then RELEASED — no longer needed — or LOST.

- A worker's **place** is `<conversation>/<machine>/<n>`, e.g.
  `tat-3f2a9c81d04b/local/1` for the major. The first part is derived from the
  host name and the working directory, so it is the same at the next start;
  the last counts the machine's workers from 1 and is not the worker's id. The
  worker and every process it starts carry the place in their environment as
  `TAT_WORKER_PLACE`, and the watchdog carries its machine's, without the last
  part.
- An Isabelle that called `launch_TAT` is **adopted** as the major when it
  runs on the RPC host's machine, that is, when a socket can be bound to the
  address its connection comes from. One that runs elsewhere cannot be the
  major, and TAT can start another only from `TAT_LAUNCH`. When that is not
  among the caller's `TAT_` variables, the call is refused before anything is
  touched, with a `TAT_StartupError`: `TAT was started the wrong way for the
  local cluster: it must be started with isabelle TAT or isabelle TAT_mcp`.
- A major that is not adopted is started by the driver: it has the launcher
  build the base heap, then starts the watchdog of its machine in a session
  of its own.
- A worker's **cores** are the `threads` its Isabelle runs with. The driver
  gives them as the last option of the worker's command: `major.cores`, or
  all the machine's. An adopted major keeps the ones it has. The options
  before it are the ones TAT was started with, then the configuration's.

**A job's worker** (CONSTRUCT_INTERACTION §3.5) is chosen by the driver's
`schedule(job)`, which answers it at once, or keeps the job in the driver's
queue until `_assign` gives it one. CLUSTER.md §2 tells the user the rule;
`Cluster_Driver` implements it in methods that another driver may override:

| method | answers |
| --- | --- |
| `capacity(worker)` | the cores that jobs may fill: the worker's, 0 for the major under `major.jobs: none` |
| `fit(job)` | the worker the job runs on now, or `None` |
| `priority_of(job)` | the job's place in the queue, the largest first: its urgency, then the time it has waited divided by the time it is expected to take plus 1 s |

- `fit` first looks for a worker with room: its capacity less the loads on
  it. Only when there is none it looks for one with room within `overload`,
  or `short_overload` for a job whose duration is known, a **short** one; it
  sends a short job to where it is expected to start soonest. For a long job
  only the long ones on a worker count, since a short one gives its core back
  within seconds.
- The time until a worker has room for a job is worked out from the jobs on
  it. A running one gives its cores back at its expected end; when that is
  past, at twice the expected time and 5 s, by when an evaluation job has
  ended itself; after that, and for a long job, never. The jobs that wait in
  the worker's Isabelle and that its queue puts first take the room first.
- The queue is worked, in `priority_of`'s order, when a job leaves its worker
  and when a worker connects: in a task of its own, never at once, since a job
  may leave in the middle of an edit's commit block. A job that comes while
  such a task is pending goes to the queue too.
- When no worker that is up or starting could run the job even with nothing
  else on it, the conversation ends with a `TAT_ClusterError`. Once the major
  is lost a job is only kept, since that loss ends the conversation, with its
  own line.
- `schedule` and the hooks of events do not wait. What must wait goes to
  `_spawn`, a task that ends with the conversation and whose exception ends
  it.

**The watchdog**, `isabelle TAT_watchdog`, runs `cluster/watchdog.py` as a
program of its own, with Python's standard library alone. It finds the RPC
host by `RPC_Host` and calls the remote procedure `launch_TAT_watchdog` with
its machine's place and host name. The call stays open for the
conversation's life, and carries JSON texts:

- first, from the RPC host, the launch: the keepalive's times, the
  restarts' waits, the limits on provers and memory below, and each worker's
  place, command and environment. The RPC host accepts one watchdog per
  launch, at the place it awaits; until then a watchdog touches nothing;
- from the watchdog, `{"ended": {"place", "return_code", "failed",
  "killed_for_memory"}}` at every end of a worker: what the worker said of its
  failure, and, when the watchdog killed it to free memory, the GiB in use,
  the limit, and the GiB the worker used;
- from the watchdog, `{"memory_running_out": …}`, the same figures for the
  major, when nothing is left to kill (below);
- from the RPC host, the order `{"end": <place>}`, and at last the call's
  answer: the machine is no longer needed. The procedure writes the answer
  itself and goes on reading, since a report that crossed the RPC library's
  answer would be taken for the next request.

Once accepted, the watchdog kills whatever an earlier run left at its
machine's place, then starts the workers, each in a session of its own. When
one ends, it kills every process that carries the worker's place and reports.
A servant that was not dismissed it starts again, after the next wait of
`restart_backoff` — 10 s, 60 s, then 300 s each time — and
once memory is not low (below). It ends when its call is answered, when its
connection is gone, or when no worker runs and none waits to be started
again. Workers that still run have 5 s to end by themselves, then it kills
what is left; it reports these ends too, as long as the connection is there.
Its connection closes only when it exits, so the close says that the machine
is clean. It kills by SIGKILL, and finds the processes of a place by reading
the initial environments under `/proc`; where there is no `/proc` it kills
the worker's process group. Its log is
`$ISABELLE_HOME_USER/log/TAT_watchdog_<pid>_<time>.log`, which takes its
workers' standard error too. A later start removes such a log, or an RPC
host's, once its process is gone and nothing was written to it for 7 days.

Every 0.5 s the watchdog looks at its workers' external provers and at the
machine's memory. Its limits are keys of the configuration (CLUSTER.md §2),
named here with their defaults.

- **A prover** is a process at a worker's place whose executable is named in
  `prover_executables`: `eprover`, `vampire`, `SPASS`, `zipperposition`,
  `cvc5-bin`, `z3`, `veriT`. It is killed when it uses more than
  `prover_memory_limit`, 8 GiB, or has run for longer than
  `prover_time_limit`, 600 s, times the `timeout_scale` of its worker's
  Isabelle, which the worker prints (§5). This is the second guard: Isabelle
  and the tools that call provers have time limits of their own, and a prover
  they lose track of ends here.
- **The memory** is that of the nearest cgroup, from the watchdog's own up,
  that sets a limit, such as a Slurm job's: its use, less what the kernel can
  take back (the file cache and, on cgroup v2, reclaimable slab), against
  that limit, on v2 the lower of `memory.high` and `memory.max`. With no such
  limit it is the whole machine's, other users' use included: `MemTotal` less
  `MemAvailable`, against `MemTotal`.
- **Memory is low** when `memory_prover_kill_at`, 0.90 of the limit, is in
  use, or all but 2 GiB where that is less. The watchdog then kills provers,
  the largest first, until less is in use. When all of them are not enough to
  bring it below `memory_restart_at`, 0.95 or again all but 2 GiB, it also
  kills one servant, the one that uses most with the processes it started.
- After a kill it kills nothing more until the processes killed are gone:
  the kernel takes seconds to free the memory of a large one. A prover's kill
  is written in the watchdog's log, with the reason, and nowhere else.
- To free memory it never kills the major, nor any process outside its
  workers' places, such as the RPC host. On the major's machine, with memory
  still at `memory_restart_at` and neither a prover nor a servant left, it
  tells the RPC host, which writes a `memory_running_out` warning (LOGGING.md
  §4). It does so again only after the use has been 2 GiB below what counts
  as low.
- When memory runs out before the watchdog acts, the kernel chooses whom to
  kill: `oom_score_adj` is 1000 for a prover and 900 for a servant, so that
  they go first, and left as it is for the major. In a systemd scope whose
  `OOMPolicy` is `stop`, as a terminal window's or a tmux pane's usually is,
  systemd answers such a kill by ending the whole scope, the major included.

Where there is no `/proc` it watches neither.

**The major** is `isabelle TAT_worker` (§5), which calls the remote procedure
`launch_TAT_worker` with its place, its plugins' Python packages and its
number of threads. The RPC host tells it the log directory, makes its
connection the conversation's, and answers the call when the major is
released.

**A lost major** ends the conversation. The connection's end, the watchdog's
report, the watchdog's own end and a failed call all go through
`Job_Driver._lost`, which acts once; the ending's cause is a
`TAT_MajorError`, whose line is one of

```
TAT's major Isabelle process on machine <machine> was lost: connection closed; TAT stops
TAT's major Isabelle process on machine <machine> cannot be started: <reason>; TAT stops
TAT's major Isabelle process on machine <machine> did not connect within <n> seconds; TAT stops
```

How a major lost by `connection closed` ended is in the log's record
`worker_ended` (LOGGING.md §4). The second line is a failed start, and its
`<reason>` tells which:

- the major ended before it connected: what it said of its failure, or
  `Isabelle process terminated: <return code>` when it said nothing;
- the watchdog ended before it was accepted, so that no major ran: the last 20
  lines of its standard error, or the same line with the watchdog's return
  code when it wrote nothing;
- the watchdog's connection closed before the major connected: `connection
  closed`.

The third line is a watchdog not accepted within `start_timeout`, 300 s. A plugin may take as
long as it needs to load.

**The ending's last part** (`toplevel.with_major()`'s exit, §4.6): the
launcher is told `ending`; the major's call is answered, or its end is
ordered when it has not connected yet, then the watchdog's call is
answered; the RPC host waits for the watchdog's connection to close, and
kills the watchdog when it was never accepted. There is no bound on the
wait under `isabelle TAT` and `TAT_mcp`, and 30 s for a conversation that an
Isabelle began, whose RPC host outlives it by no more.

## 5. The launcher

`src/scala/tat.scala` defines the Isabelle tools `TAT`, `TAT_new`,
`TAT_mcp` and `TAT_compile` (ARCHITECTURE §9), the tool `TAT_worker`, which
the watchdog runs (§4.7), and the Scala functions
`TAT.reserved_name` and `TAT.check_options` (§2.3), `TAT.check_output`
and `TAT.environment` (§2.6), registered through
`etc/build.props` the way `contrib/Isabelle_RPC` registers its Scala
functions — the tools through `Isabelle_Scala_Tools`, the functions
through a `Scala.Functions` service. TAT's ML names the functions through
Isabelle's `\<^scala>` antiquotation, so the session
`Theory_Agent_over_Trees` builds only against a jar that registers them.
`lib/tat.jar` is
committed, and `etc/build.props` sets `no_build`, so no `isabelle`
invocation on a user's machine rebuilds it; after a change the jar is
rebuilt by removing that line, running `isabelle scala_build`, and
restoring it — only while no TAT tool runs, which
`pgrep -af 'Isabelle_Tool [T]AT'` tells: any Isabelle Scala tool started
while the line is out builds the jar itself, since `bin/isabelle` runs
`scala_build` before each one, and a running TAT tool shows a test run
in progress. The
tools run in the JVM that `isabelle` starts, like every Isabelle/Scala
tool. Every end of `TAT_mcp` and `TAT_compile` that is not a normal return
exits `2`, and so does every end of `TAT` but the client's exit, whose
code is `TAT`'s normal return: `Getopts` in its `internal` mode raises
instead of exiting, and `Command_Line.tool` turns that into `2`; the one
exception is an interrupt before the RPC host, or a compile's Isabelle
process, starts and outside the base heap's build, Isabelle's own `130`.

`TAT_new [-P PLUGIN]... WORKING_DIRECTORY` takes a directory
that does not exist, is empty, or already holds a `TAT.sqlite`; any other
is refused with `<path> is not empty and is not a TAT working directory`,
a path that is a file with `<path> is not a directory`, and one whose
absolute path contains `[` or `]` with `<path> contains [ or ], which
TAT cannot use in a working directory path` — both clients read those
characters as pattern syntax in the entries that hide the directory from
the agents (CLIENT_HOOKS.md §5); `*` and `?`, which they read so too,
Isabelle's own path syntax refuses before the tool runs — each exiting
`2`. It creates the directory if it does
not exist, creates `TAT.sqlite` in it if absent, and adds one row per `-P`
to the table `plugins`, each the session-qualified name of the theory
defining the plugin; the table is always created, empty when no `-P` is
given, and a name already in it is not added twice. It writes no client
files: those are the server's `configure` at every launch (§4.6,
CLIENT_HOOKS.md), whose hook script reads the port of the running
conversation from `tat.lock`, so no file carries a port. On a directory
that already holds a `TAT.sqlite` it adds the given plugins and changes
nothing else; nothing removes a row, since the stored nodes name the
kinds a plugin owns. It records nothing else — no paths, so the directory
opens on another host. `Forest_Store` (§4.1) creates its own tables in
the same file and never reads `plugins`; the launcher never reads the
store's, and reads a file without `plugins` as no plugins.

`TAT_mcp [-c CLIENT] [-l BASE] [-p PORT] [-d DIR]... [-o OPTION]...
WORKING_DIRECTORY`, `CLIENT` one of `claude-code` (the default) and
`codex`, any other refused with `TAT doesn't know the agent client <name>`,
exiting `2` — the lookup `TAT_mcp` and `TAT` share — in order:

1. resolves `WORKING_DIRECTORY` to an absolute path and refuses one that is
   not a directory, with `<path> is not a directory`, or holds no `TAT.sqlite`,
   with `<path> holds no TAT.sqlite; run isabelle TAT_new first`, or
   contains `[` or `]`, with `TAT_new`'s sentence for it; each
   refusal exits `2`, as an Isabelle tool's own errors do; then reads
   `plugins`;
2. builds the Isabelle options: the defaults, the `-o` arguments in order,
   and last the two TAT sets itself, which therefore win —
   `isabelle_rpc_dialogue=absent` and `editor_tracing_messages=0`, since
   no dialogue can be answered in a headless process, and the second is
   Isabelle's own tracing limiter, which asks one;
3. the `Sessions.Background` for `BASE` over the `-d` directories, checked
   for errors — the Isabelle session layout (ARCHITECTURE §1) — and,
   before anything is built or started, the refusal of a launch whose
   layout has a session directory equal to or under the working
   directory, both as canonical paths and compared on path elements
   (`File.get_relative_path`), with `Isabelle session <name> is declared under
   the working directory <path>; TAT never loads theories from there`,
   exiting `2`: no theory is ever loaded from under the working directory
   (EVALUATOR_DESIGN §2), and the layout is fixed for the life of the
   process;
4. starts the RPC host (§4.7) under the Python that Isabelle_RPC chooses —
   `ISABELLE_RPC_PYTHON`, else `python3`, else `python` on the path — as a
   plain process, which nothing kills with the JVM, its standard error
   appended to its log, a new file for every start;
5. waits for the end, meanwhile doing what the channel's messages ask
   (§4.7): it prints where the conversation's log is and each `warning`
   record written to it (LOGGING.md §7); builds the base heap `BASE` —
   default `ISABELLE_LOGIC` — by `Build.build_logic` with the `-d`
   directories, `build_heap` and `strict = true`, which builds and stores a
   missing or outdated one; and prints `TAT is serving on
   http://127.0.0.1:<port>/mcp`. The end is the first of these, read once:
   - the message `ending`, with its messages and its code, `2`;
   - under `TAT`, the client's exit (below);
   - an interrupt at the terminal: `Interrupt` and `2`;
   - a base heap that does not build, or an interrupt during its build:
     Isabelle's `Failed to build Isabelle/<BASE>` and `2`;
   - a message that cannot be decoded: `A message of TAT's RPC host could
     not be decoded:`, the failure and the message, and `2`;
   - the RPC host ending without `ending`, or not starting: `TAT's RPC host
     terminated: <return code>`, then the last 20 lines of its log, and `2`.
6. ends the client under `TAT` (below), prints the messages of the end,
   closes the RPC host's standard input, which ends the conversation if it
   has not ended, and waits without a bound until the RPC host is gone. It
   prints `TAT's RPC host terminated: …` then too when the host exits
   non-zero. An interrupt during this wait kills the RPC host with its
   process group, and the watchdog cleans up without it (§4.7); the tool then
   exits `2`.

For a cluster with machines besides this one, which `Local_Driver` (§4.7)
never has, step 6 also prints:

- when the RPC host says `cleaning_up`, `Cleaning up the cluster (stopping
  its servants, releasing its machines). Press Ctrl-C to exit now.`, which
  ends in `…; machines may then be left running.` when the last `machines`
  is not empty at that moment;
- once the RPC host is gone, `Exiting without cleaning up; these machines may
  be left running: <names>` when the last `machines` is not empty then;
  otherwise, after `cleaning_up` and when the host exited 0, `The cluster is
  cleaned up.`

`TAT [-P PLUGIN]... [-c CLIENT] [-l BASE] [-p PORT] [-d DIR]... [-o OPTION]...
WORKING_DIRECTORY [CLIENT_ARGS ...]` reads its options up to
`WORKING_DIRECTORY`; the rest is `CLIENT_ARGS`, untouched. No
`WORKING_DIRECTORY`, or a bad option, is a usage error, the usage text on
stderr and exit `2`. It then, before anything is created, refuses an
unknown `CLIENT` through the lookup above and finds the client's command
— `claude` for `claude-code`, `codex` for `codex` — on `PATH` as the
shell does: the entries split at `:`, an empty one the current
directory, the first regular executable file taken and made absolute, no
symbolic link followed and no `..` rewritten, none refused with
`TAT cannot find <command> on the path`, exit `2`; creates the working
directory as `TAT_new` does, with its refusals and its `-P` plugins;
prints `Starting TAT... It may take a while`; and runs `TAT_mcp`'s
steps, with these differences:
- its own output goes to stderr, stdout being the client's: the waiting
  line, the base heap's build, the `Log:` line, the URL line, usage
  errors, refusals, and the messages of the end;
- it echoes no `warning` record, which stays in the log (LOGGING.md §7);
- on `serving` it also starts the client, in the agent directory the
  message carries, with the launch arguments the message carries
  followed by `CLIENT_ARGS` (§4.6, CLIENT_HOOKS.md §3), the terminal
  inherited; a client that cannot be started is the end
  `TAT cannot start <command>: <message>`;
- when the client's exit is the end, the end has no messages and the tool
  exits with the client's code. When the conversation's end came first, the
  launcher ends the client, when it still runs — SIGTERM; a wait bounded by
  `CLIENT_BOUND`, 10 s; then SIGKILL to it and to every process that
  was its descendant just before the SIGTERM or, when it still runs at
  the bound, at the bound, exactly those: a process that is a descendant
  at neither moment is not reached — one already orphaned when the end
  begins, one born after the first snapshot whose parent exits before
  the second — though a signal to the tool's process group reaches it
  unless it left the group; then the wait for the client; the whole run
  once, every caller waiting for it, and nothing in it can fail — then
  prints the messages and exits `2`. A client that exits on
  its own in the short interval between the conversation's beginning to
  end and `ending` reaching the JVM counts as the client's exit;
  the log's `ending` record still names the cause;
- while a client runs, an interrupt at the terminal belongs to the
  client and the launcher does nothing with it;
- the terminal's mode (the line settings, as `stty -g` prints them) is
  saved just before the client starts when the tool's stdin is a
  terminal, its stdout that same terminal, and its process group the
  terminal's foreground group, and is restored once the client has been
  reaped, whichever event came first, when the process group is still
  the foreground group then; otherwise the shell has already taken the
  terminal back and restores its own mode. A process sharing the job
  through a pipe, such as a pager, sets the terminal's mode itself,
  which is why both streams must be the terminal; a job member reached
  through stderr alone is the limit that remains. Under the same
  condition, right after that restore and before the messages of the
  end, the launcher writes to its stdout one fixed sequence that
  switches off, on the screen shown, the modes Claude Code and Codex set
  with escape sequences: the kitty keyboard protocol, modifyOtherKeys,
  mouse tracking, bracketed paste, focus events and colour-scheme
  notifications, and shows the cursor. Each part changes nothing where
  its mode is already off. The launcher never switches screens: a client
  killed on the alternate screen leaves the terminal there, the messages
  of the end are shown there, and the main screen keeps the kitty
  keyboard protocol flags the client pushed on it, since the protocol
  keeps one stack per screen.

The client inherits Isabelle's settings environment, like every
program an Isabelle tool starts (CLIENT_HOOKS.md §5's entry on
`LD_LIBRARY_PATH`).

**Ended from outside.** A terminal hangup, or a SIGTERM or a hangup to the
JVM or to the tool's process group, ends `TAT` and `TAT_mcp` through a JVM
shutdown hook: the client ended, the RPC host's standard input closed, and
the RPC host waited for. A supervisor that ends the tool so signals
its process group, then waits until no process of the group runs, not
for the pid: for every Scala tool of Isabelle, `TAT` included,
`lib/Tools/java` keeps a bash without signal handlers between the
command's pid and the JVM, and that bash dies of the signal at once — a
shell reports 128 plus the signal's number, 143 for SIGTERM, 129 for a
hangup — so a signal to the pid alone reaches nothing else. Once the group
is gone the conversation has ended and the lock is free. When the JVM is
killed outright, the RPC host ends the conversation by itself (§4.7).

**An Isabelle process** is started by `TAT_compile` and `TAT_worker` alike,
on a base heap that is built: `Isabelle_Process.start` on its
`Store.session_heaps`, with a `PIDE_Loader.Session` of Isabelle_RPC — its own
Resources, non-interactive, its theory loader loading every theory not
in the base heap through the session's PIDE document — that echoes
nothing the process prints, with Isabelle's own
`Command_Line.ML_tool(List("Isabelle_Process.init_build ()"))` as
`eval_main`. Then comes the boot, on an Isabelle thread of its own, since the
loader's wait does not end when the process dies: it waits for the process
to be ready, loads
`Theory_Agent_over_Trees.Theory_Agent_over_Trees` through the session's
loader (found by its session name wherever a registered component or a
ROOT under a `-d` directory declares that session; nothing to load when
the base heap holds it), and sends the tool's protocol command (§2.6). The
tool's end is the first of these:
- `TAT.finished` (§2.6), with its code and messages, or
  `TAT.finished could not be decoded:` and the failure, `2`;
- a failed start, with the process's own syslog, `2`;
- a load that fails, with the loader's messages, `Failed to load theories
  "Theory_Agent_over_Trees.Theory_Agent_over_Trees"` and the errors, `2`;
- the process's termination, with `Isabelle process terminated:` and
  Isabelle's own wording of the return code, `2`;
- an interrupt at the terminal, `Interrupt` and `2`.

`TAT_worker [-l BASE] [-d DIR]... [-n] [-o OPTION]... [-P THEORY]...`
(§4.7) never builds the base heap, and refuses one that is not up to date
with `TAT_worker requires the base heap <BASE>, built and up to date on
this machine; build it there first`. The option `-n` leaves this check
out, which takes over a second; the RPC host gives it on its own machine,
where the launcher has just built the base heap or found it up to date.
`TAT_worker` sends `TAT.worker` with the `-P` names,
and exits `0` when the RPC host dismissed it, else `2`. Its standard output
is the watchdog's, one JSON object a line: `{"timeout_scale": <n>}`, the
Isabelle option's value, before the Isabelle process starts, and
`{"failed": [<messages>]}` on any failure.

`TAT_compile [-l BASE] [-d DIR]... [-o OPTION]... WORKING_DIRECTORY`
(COMPILATION.md) does `TAT_mcp`'s steps 1 to 3, builds the base heap as step
5 does, and sends `TAT.compile` with the working directory and
the plugins' theory names; it waits for the end, meanwhile printing the log's path once
`TAT.log_directory` names it, and each `warning` record (LOGGING.md §7),
and prints the lines the end carried — with
`progress.echo` on `0` and `1`, as errors otherwise — and exits with
the code: `0` when every tree was written, `1` when the compile
completed and some tree was not, `2` when it did not complete
(COMPILATION.md §2). Meanwhile its process answers the Scala function
`TAT.check_output` (`Scala.Fun`, on a thread of its own), which the
compile asks before its output takes `theories/`'s place: on the
directory it is given, `Sessions.load_structure` under the session's
options and the tool's `-d` directories, that directory selected, then
`Sessions.deps` and `check_errors`, the steps `isabelle build` takes
before building, answering none or Isabelle's message (COMPILATION.md
§2, §5). The session keeps the `-d` directories for it, through a trait
declared outside `TAT_Process`.

Nothing the JVM loads when Isabelle constructs `TAT_Tools` or
`TAT_Functions` names an Isabelle_RPC type: only `object TAT_Process`, which
starts the Isabelle process of a compile or a worker, does, and `object TAT`
reaches it through two functions whose signatures name none. Isabelle constructs
every tool service at startup, so a missing or outdated Isabelle_RPC jar
breaks TAT's own tools and no other Isabelle tool.
