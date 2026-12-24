# TAT's evaluator

Paths are relative to `contrib/Isabelle2026/src/` unless prefixed; Isa-REPL
paths and lines are those of Isa-REPL d12051f, relative to
`contrib/Isa-REPL/library/`, except `IsaREPL.py`
(`contrib/Isa-REPL/IsaREPL/`) and `repl_server.sh` (`contrib/Isa-REPL/`).

TAT drives Isabelle itself, command by command. Isa-REPL (`contrib/Isa-REPL`)
has done this for years and is the reference: its shape is evidence, and §4
lists the hazards its review exposed.

## 1. The mechanism

The mechanism uses only functions that stock Isabelle2026 exports.

Every `Toplevel.state` lives in a state slot (§1.1), and a node's evaluator is
handed the slot it starts from and the slot it writes (ARCHITECTURE §3.1). No
file is read, and every operation builds its transition in ML and applies
it through `Toplevel.command_exception` in interactive mode, threading the
state from the input slot to the resulting slot.

For the `Theory` root node's header:

- read its text with `Thy_Header.read` — one of the two texts parsed at
  run time, the other a mixfix annotation as the plugin writes it
  (ARCHITECTURE §7)
- resolve each import to a `theory` value (§2)
- do not pre-create the theory: build the transition the `theory` span
  would parse to, a `theory` transition of kind `thy_begin` with
  `Toplevel.provide_init`, its init performing `Resources.begin_theory` on
  the header's name, position and keywords with the resolved parents, and run
  it from `Toplevel.make_state NONE`. The header carries no options: TAT's
  headers name the theory and its imports alone

For the root node's `end`: the ML-built transition the `end` span parses to,
`Toplevel.end_context`, then `Toplevel.end_theory`, which yields the `theory`
value that goes into the theory table (§3). On a state still inside a context,
`end_context` ends that context and `end_theory` refuses the state with
`Malformed theory`. A `Theorem` builds one transition from its statement's
structure (THEOREM.md §6). Nothing splits a node's text with
`Outer_Syntax.parse_spans` and runs the spans: every operation applies
the one transition it built (MODULE_STRUCTURE §2.4, §6 below).

`Toplevel.command_exception` answers the state the command leaves; it
re-raises a proper interrupt and raises every other failure as
`Runtime.EXCURSION_FAIL (exn, _)`, `exn` the command's error, whose messages
are `Runtime.exn_messages exn`. Batch loading lets the exception stop the
theory; `apply_transition` catches it (MODULE_STRUCTURE §2.4).

Interactive mode is required: `sorry` is `Method.cheating`, which raises
`Cheating requires interactive or quick_and_dirty mode!` unless `Interactive.enabled ()` or
`quick_and_dirty` is on (`Pure/Isar/method.ML:155-158`). `apply_transition`
sets it for the one command, `Interactive.setmp true`
(`Pure/PIDE/interactive.ML`), as PIDE runs every command; batch loading runs
without it, so a batch build admits `sorry` only under `quick_and_dirty`.

`Resources.begin_theory` does not touch the filesystem. It stores `master_dir`
as data, which matters only for body commands like `ML_file` that resolve
against it.

### 1.1 The state slot table

The evaluator holds `Toplevel.state` values in one table keyed by a name, and
the Python side holds only names (ARCHITECTURE §3.1). Running a node is
"from the state under this name, run these commands, put the result under that
name". Re-evaluating a node writes the same name again; a name's value is
removed when its node is invalidated or deleted (ARCHITECTURE §3.4).

Each conversation has its own state slot table, empty when the conversation
begins and gone when it ends — with the Isabelle process, or emptied by
`TAT.reset` when a fresh conversation begins on the same process
(ARCHITECTURE §9). Nothing outlives the conversation.

A node class's asynchronous work can reach this table while evaluation runs
(ARCHITECTURE §9), so it is locked: a pure table under one
`Synchronized.var`, every compound operation one atomic change over it
(`contrib/Isabelle_RPC/Tools/RPC.ML`'s global callback registry is the
mutable-hash-table variant of the same shape).

## 2. One prover, and what resolution becomes

The prover runs on one base heap (ARCHITECTURE §8). The forest's `Session`s are Isabelle
sessions under construction: every tree is authored, none is in a heap, and a
tree's qualified name is its `Session`'s `name` joined to its own (§7). When
the forest is finished they are ordinary Isabelle sessions someone else builds
(ARCHITECTURE §4).

Import resolution, in order:

```
resolve name =
    our own table            (* trees this conversation evaluated to their end *)
  | PIDE_Loader.lookup_theory   (* the base heap, and what a load from source added *)
  | load from source (§6)        (* a theory whose file the Isabelle session layout knows *)
```

One producer means one slot per name, so two distinct `theory` values with one
name — which raise `Duplicate theory name` (`Pure/context.ML:383`) or `Cannot
join theories` (`:521`) — cannot be constructed. The invariant holds by shape.

Everything the forest imports from outside itself is expected to be in the base
heap. An import that is not there is loaded from source rather than refused, so
that an agent which discovers a dependency mid-work is not stopped to wait for a
heap rebuild — from the file the Isabelle session layout knows under the
name's session (`Resources.find_theory_file`), never by path, never under
a qualified name whose short name the layout declares global (§7), and
never from under the working directory, which the launcher keeps out of
the layout (MODULE_STRUCTURE §5). An import found nowhere — no forest tree, no
base-heap theory, no known file — fails the header with RENDER_BASELINES
§3's sentence, under the name Isabelle resolved it to.

## 3. The theory table

A table from qualified theory name (§7) to `theory` value, written by the
`Theory` root node's ending command — its `end` (§1). A second write
overwrites: TAT re-evaluates on every edit.

The table keeps no import dependencies: invalidation is the Python side's,
which marks every tree that imports a changed tree `not_evaluated`
(ARCHITECTURE §3.4) and never requests a theory whose tree is not evaluated
to its end (ARCHITECTURE §3.5), so an entry that is merely out of date is
never read and is overwritten when the tree is evaluated again. An entry
whose qualified name has vanished — its tree deleted, renamed, or moved
into another `Session`, or its `Session` renamed — is deleted in the same
operation, through
`TAT.theory_delete` (`Theories.delete`), so that `resolve` (§2) can never
hand an importer the theory of a tree that no longer exists
(ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6). Like the state slots
(§1.1), the table is locked, since a node class's asynchronous work can
reach it while evaluation runs.

## 4. What to avoid, and why

Each of these is a defect found in Isa-REPL by review, and a hazard of this
design.

**One flag must not gate several effects.** `register_theory'`
(`REPL.ML:521`, `:679-686`) gates the theory-table insertion, the
registration with Isabelle's theory loader and the writing of `.thy` files
together. Nobody can have one
without the others.

**Per-connection state must not live in `Thread_Data`.** `Future.fork`
propagates `Position.thread_data`, the options update and the generic context,
nothing else (`Pure/Concurrent/future.ML:442-459`). Isa-REPL keeps its session
id and its theory table in `Thread_Data` (`REPL.ML:243`, `:315`), so any message
produced on a forked worker cannot find its session and falls through to the
global output function instead of reaching its client (`REPL.ML:268-273`).
Route by `Position.id` as PIDE does, or pass the identity explicitly. The test
plugin's output capture (`test/Test_TAT_Framework.thy`) is the one exception:
a buffer of one call on one thread, it captures only what that thread prints.

**Do not let one name have two producers.** Isa-REPL evaluates some theories
itself into its own table and loads others through Isabelle's theory loader,
with nothing keeping a name out of both. TAT also has two
tables (§6), and what makes that safe is §2's resolution order: our table is
consulted first, so a name that we produced is never requested from the
other one.

**Do not `chDir`.** `REPL.ML:353-395` changes the working directory of the whole
process under a lock that covers only other loaders. It has forced defensive
absolutisation of client paths at `Server.ML:256-268` and `:384-389`, and one
site was missed (`Server.ML:640,643`).

**Do not discard per-command output on failure.** `IsaREPL.py:249-254` drops the
per-command results whenever the error slot is set, which is when they matter.

**Output capture must actually be switched on.** Isa-REPL's `init_printers`
(`REPL.ML:265`) has no callers, and the `isabelle REPL` tool's `Isa_REPL.startup`
handler runs `REPL.disable_output ()`, so its `output` field is always empty.

**The evaluator must not own the files.** Isa-REPL deletes and rewrites the
`.thy` (`REPL.ML:472-485`, `:521-528`). TAT is the compiler; two writers is one
too many.

## 5. The `aoa` proof method

The `aoa` proof method is defined in `Minilang_AoA.Minilang_AoA`, which
the plugin's `TAT_Std.TAT_Std` imports (PLUGIN_SYSTEM §1). §2 holds only
if that theory is in the base heap, so a working directory that uses the
plugin `Isabelle_Std` is launched on the base heap `TAT_Std`
(MODULE_STRUCTURE §4.5), which holds it.

## 6. Loading a library theory that is not in the base heap

Through `PIDE_Loader` of Isabelle_RPC (`Tools/pide_loader.ML`,
`src/scala/pide_loader.scala`): the theory loader of the session that the
tool which started this Isabelle process holds (MODULE_STRUCTURE §5),
which loads theories through that session's PIDE document. It answers only when
every command of every requested node has terminated, forks included; a node
counts as loaded only if it and every import of it is clean, and a request
with an unclean node raises `Failed to load theories ...` with the nodes'
errors, those nodes leaving the document. A clean node is pinned: its text is
read from disk once, and its theory value never changes for the rest of the
process. TAT calls it behind one wrapper, the only entry point
(MODULE_STRUCTURE §2.3); that tool's load of TAT's own theory, before the
wrapper exists, is the one call outside it (MODULE_STRUCTURE §5).

```ml
fun load name =
  Synchronized.change_result lock (fn () =>
    let
      val loaded_before = PIDE_Loader.all_theories ()
      val start = Time.now ()
      val result = Exn.capture_body (fn () => PIDE_Loader.use_theories "" Path.current [name])
      val _ = (*uninterruptibly: a `theory_loaded` record per theory the load added*)
    in (the_single (Exn.release result), ()) end)
```

- **One theory per call, under one lock**, so that a `theory_loaded`
  record (LOGGING.md §4) names the load that added the theory. The records
  are written whether the load succeeds or not: the clean nodes of a failing
  request stay loaded. Those of an interrupted request, which PIDE_Loader
  pins after the interrupt has returned, a later load records, or none does.
- **A failing proof is never loaded, whatever `parallel_proofs` says.**
  Measured on Isabelle2026 at `parallel_proofs` 0, 1 and 3: a theory whose
  proof fails, terminal or structured, is refused and not loaded, and so is a
  theory importing it.
- **No goal of a node's commands forks on the conversation's thread.**
  Isabelle forks a proof only on a Future worker
  (`Pure/Concurrent/future.ML`, `proofs_enabled`), and the conversation's
  thread is none (MODULE_STRUCTURE §2.6), so a failing proof there is the
  command's error. A proof Isabelle proves inside a `Par_List` body of a
  command runs on a worker, where `apply_transition`'s interactive mode makes
  `parallel_proofs` read 3 whenever the option is above 0
  (`Pure/PIDE/interactive.ML`): it forks, and its failure is not the
  command's — measured with `Goal.prove_sorry` on `False` in `Par_List.map`,
  an error at `parallel_proofs` 0, none at 1 and 3. A job's work runs on a
  worker too (CONSTRUCT_INTERACTION §3.3) and forks no proof: it applies no
  Toplevel transition and calls no `Goal.prove_future` or `Goal.prove_sorry`.
- **A job's work runs beside a load.** A load changes only the session's
  PIDE document: its update discontinues and purges that document's
  executions (`Pure/PIDE/protocol.ML`), and TAT registers nothing in
  Isabelle's execution table; a pinned node is never re-read.

`load` is handed the one name the Isabelle session layout gives the
file: `<session>.<short name>`, or the short name alone when the layout
declares it global — never a path, never a bare non-global name, and
never a qualified name whose short name is global (§7) — under the empty
qualifier, so that `use_theories`'s own resolution leaves it unchanged and
the theory loads under exactly that name.

Library theories live in the loader's table and forest theories in ours. Two
tables are safe only under §7.

## 7. One name-resolution rule

Isabelle compares theory identities by **short name** — the part after the
last dot; Isabelle's own sources call it the base name (`theory_base_name`,
`Pure/context.ML:380-383`). Two theories sharing a short name and differing
in identity raise `Duplicate theory name` from the first theory that imports
either, one level downstream of the mistake.

Importing in one direction only does not prevent it. It arises from loading
one file under two names and from a forest theory taking a short name the heap
already uses.

So: every import, forest or library, resolves through one
`Resources.import_name` call, with the importing tree's `Session` `name` as
the qualifier; the qualified name it returns (`#theory_name`,
such as `HOL-Library.Multiset`) is the only key for the theory table (§3); no
file is ever loaded under two name forms; and a forest theory whose short name
is already taken is rejected when it is created, not when something imports
it. So is a name the Isabelle session layout declares global (`Main`,
`FOL`, …): `Resources.theory_name` leaves such a name unqualified, and a
tree so named would be keyed without its `Session` (`ReservedTheoryName`,
answered by `Resources.global_theory`); and so is a name Isabelle
reserves as a file or theory name — `Path.is_reserved`,
`Sessions.illegal_theory`, asked through the Scala function
`TAT.reserved_name` (COMPILATION.md §2) — which the same
`ReservedTheoryName` refuses. The same names are refused as
the short name of a qualified import: Isabelle answers `imports HOL.Main`
by loading `Main.thy` a second time as a theory named `HOL.Main`, and a
later theory importing both fails with `Duplicate theory name`; `fetch`
refuses the name instead, with RENDER_BASELINES §3's sentence, so the
error stands at the import that wrote it.
