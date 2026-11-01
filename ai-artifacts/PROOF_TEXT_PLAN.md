# The compiled theory carries its proofs: plan

Status: revision 1 (2026-10-26), the owner's decisions of 2026-10-26.
Not implemented. The first of the three phases of
ai-artifacts/CLUSTER_PLAN.md, which rests on it.

## 0. Today

A construction job's product is the proof as AoA writes it to its proof
store: the method text (`(simp add: …)`, or `aoa_replay "<blob>"`) with
the two times of its replay (node_classes/COMMON.md §3). It is stored in
the node's `job` row; the proof check replays it on the node's goal
(`TAT.Proof_Obligation.check`, `Proof_Store_AoA.replay_record`) under
limits derived from the times. Emission writes `by aoa` for a proof that
is `SUCCEEDED` and `PASSED` (`With_Proof_Obligations.proof_text`,
common.py), so that a build of the file finds the proof in AoA's proof
store, `<short name>.proof-store` beside the file. For that file to exist,
`TAT.Proof_Obligation.construct` runs `hammer_or_AoA'` with `read_store`
and `write_store` on, `Theory`'s beginning makes the `Session`'s folder
before the header runs (`make_session_folder`, model.py), and the compile
hook `remove_proof_stores_of_no_tree` (common.py) removes the stores of
trees that are gone (COMPILATION.md §5). `Define` emits, per obligation,
the recorded method's `by` for one the evaluation closed and
`proof_text()` for an open one (`Define._terminal`, DEFINE.md §5).

## 1. Decisions (the owner, 2026-10-26)

1. TAT uses no proof store. A proof is the product in the store's `job`
   row; the check replays it; the compiled file carries it as text.
2. Emission writes `by <text>`, `text` the product's method text, in
   place of `by aoa`; `sorry` where it wrote `sorry` before.
3. `TAT.Proof_Obligation.construct` calls `hammer_or_AoA'` with
   `read_store = SOME false` and `write_store = SOME false`.
4. `make_session_folder` at evaluation, the compile hook
   `remove_proof_stores_of_no_tree`, and every sentence about proof stores
   go. The compile keeps making each `Session`'s folder when it writes
   (COMPILATION.md §2).
5. This reverses the decision of 2026-10-03 (CONSTRUCT_DECISIONS §15:
   the proof store written and read through AoA's own path, emission
   keeping `by aoa`), recorded there.

## 2. What changes

- `With_Proof_Obligations.proof_text()` (common.py) takes the product and
  answers `by <text>`; a node whose proof does not stand answers `sorry`
  as today. `Define._terminal` is unchanged in shape: the recorded
  method's `by` for a closed obligation, `proof_text()` with that
  obligation's product for an open one — the product is per obligation
  (`Define_Proof_Job._run`).
- The method text is what `eval_prf_str` parses with `Method.parser 0`
  (sledgehammer_solver.ML): the text after `by`, parenthesised when it is
  compound. Emission writes it verbatim; the theory's `print_name` is not
  applied to it, since it is Isabelle text AoA produced in the theory's
  own context.
- In a build the file's `by <text>` runs under Isabelle's own rules, with
  no limit tied to the recorded times; `aoa_replay` runs under its own
  configuration (`MiniLang_Agent.default_cfg`). The times stay in the
  product for the check alone.
- (§5 supersedes this section's emission of `by <text>`, and records
  the goal's hash on the node.)
- `TAT_Proof_Obligation.ML`: `read_store = SOME false, write_store = SOME
  false`.
- model.py: `Theory._eval_beginning_opr` no longer calls
  `make_session_folder`; `CannotUseWorkingDirectory` from there goes with
  it. compile.py keeps its own call.
- common.py: `_PROOF_STORE`, `remove_proof_stores_of_no_tree` and the
  `TAT_compile_hook` registration go. The package then registers no
  compile hook; PLUGIN_SYSTEM's description of compile hooks stands.

## 3. Documents

Every sentence that says the file carries `by aoa`, that a build finds
the proof in a proof store, that the store is written at construction, or
that the folder is made for it: ARCHITECTURE §2.1 (the `Theorem`
paragraph and the emission rule), §3.6, §4, §9 (the tools a proof search
reaches); COMPILATION.md §2 (the store beside the `.thy`), §5 (the hook);
CONSTRUCT_INTERACTION §10; OPEN_QUESTIONS §2; MODULE_STRUCTURE §4.1
(`Theory`'s bullet), §4.5; node_classes/COMMON.md §3 (the `aoa` method
paragraph, the emission paragraph, the hook sentence), THEOREM.md §1, §5,
DEFINE.md §1, §5, §7, LIFT_DEFINITION.md, TYPEDEF.md, QUOTIENT_TYPE.md,
LIFTING_CONTEXT.md, LOCALE.md, SECTION_AND_TEXT.md, INDEX.md (the
examples' `by aoa` lines become the proof texts the examples would carry,
or `sorry` where the example's proof is not constructed);
RENDER_BASELINES where it quotes emitted text. CONSTRUCT_DECISIONS §15
gains the reversal; LOGGING.md is unchanged.

## 4. Tests

- Emission tests (test_compile, test_theorem, test_define and the
  classes with obligations): the written file carries `by <text>` for a
  proven node, `sorry` otherwise; a `Define` with one closed and one open
  obligation carries both forms.
- An Isabelle-backed case: a proven `Theorem` emitted with `by <text>`,
  the written text evaluated through the harness's Isabelle as the
  compile's own check evaluates what it wrote (COMPILATION.md §2) — no
  `isabelle build` in a test (CLAUDE.md).
- No test reads or writes a `.proof-store`; the fixtures that made one
  are removed.

## 5. The owner's proposal of 2026-10-29: `stored_proof` (decided)

This section supersedes decision 2, the parts of decisions 1 and 4 and
of §2–§4 that make the file carry the proof's text or remove every proof
store: the emission writes `by stored_proof` or `by (stored_proof
ID<N>)` and a `.proof-store` beside the `.thy`; its tests check both
forms and the store written. The node records its goal's hash, the
field `goal_hash` (decision 2); the product stays (`text`,
`thread_cpu`, `wall`).

The decisions of §1 stand as approved (the owner, 2026-10-29: "按我之前
批准的来"); the proof's one home is TAT's database. The owner then
proposed, in place of decision 2's `by <text>`:

- a proof method `stored_proof`, optionally given a key (a string):
  it reads the proof stored under that key, or, with no key, under the
  hash of the goal, from a store beside the theory, and replays it; a
  proof not found fails at once. Uses: `by stored_proof`,
  `by (stored_proof ID1)`;
- emission writes, besides the `.thy`, that store, from the database,
  and every proof as `by stored_proof` instead of `by aoa`;
- goals whose hashes collide get keys `ID<N>`, N counted from 1, and
  are written `by (stored_proof ID<N>)`.

It replaces decision 2 and narrows 1 and 4: the file no longer carries
the text; a store is written, at emission, from the database, never by a
construction.

*The owner's decisions, 2026-10-29:*

1. The store is auto_sledgehammer's `.proof-store`, its format and its
   infrastructure (auto_sledgehammer/library/cache_file.ML); no format of
   TAT's own. `stored_proof` is defined in auto_sledgehammer.
2. The hash is AoA's, computed as AoA computes it today: a record TAT
   writes is one `aoa` reads, so with the proof in the store
   `by stored_proof` and `by aoa` replace each other; with a key given,
   `stored_proof` reads that key. The emission evaluates nothing, so the
   hash is computed by that function at each evaluation that opens the
   goal (`TAT_Proof_Obligation.evaluate`; `TAT.Define` per open
   obligation; one helper for both) and recorded on the node as the
   field `goal_hash`, written by `to_store` as `form` is; the emission
   keys each proof by it (the second review's A1, the owner,
   2026-10-30: a proof carried across a theory rename or an upstream
   change still passes its check, which yields no product, while its
   goal's hash changes). A row stored before the field existed takes an
   `ID<N>` key. That the goal TAT opens hashes as the emitted lemma's
   goal does is the refactoring plan's to confirm (item 5).
3. `ID<N>` keys: counted from 1 within each theory's store, for goals
   whose hashes collide with different proofs, and for rows without a
   `goal_hash`; renumbered at each emission, the `.thy` and its store
   written together. The counter starts again at each `.thy` and
   numbers in the order the proofs stand in the file, so one forest
   compiles to the same keys every time (the owner, 2026-10-30).
4. The replay in a build keeps AoA's time limits (`replay_limits`, from
   the stored times, scaled by `timeout_scale`).
5. A refactoring: one proof-replay mechanism, extracted from AoA's
   (`Proof_Store_AoA.replay_record`, `store_hit_replay`) and unified with
   auto_sledgehammer's own (`try_cached_proof_by_hash_with_key`,
   cache_file.ML; `replay_store` and `record_store`,
   sledgehammer_solver.ML), is `stored_proof`'s back end; AoA calls it and runs
   its search only as the fallback when the replay fails, and
   auto_sledgehammer likewise. A plan of its own, across
   auto_sledgehammer and Isa-Mini, for the owner.

6. The compile writes the store by calling one framework ML function,
   in the Isabelle process it already starts, through auto_sledgehammer's
   own writer given a path (the compile has no theory value). The rule
   "the compile runs nothing in Isabelle" (COMPILATION.md) is revoked
   (the owner, 2026-10-29); it still evaluates nothing.

7. The unified mechanism's interface (approved 2026-10-29): no new
   structure — the existing ones are improved. `cache_file.ML` loads
   before `sledgehammer_solver.ML` (Auto_Sledgehammer.thy, lines 23, 45),
   so the store takes the replay as a parameter, as
   `try_cached_proof_by_hash` does today.
   - `Phi_Proof_Store` (cache_file.ML) gains
     `lookup_cached_proof : {id: proof_id option, hash: Hasher.digest
     option, access: store_access} -> (context_state -> times * proof ->
     context_state option) -> context_state -> ((times * proof) *
     context_state) option` — the replay given the record itself, its
     limits its own to derive, `replay_record`'s type (the second
     review's A3; *author's*, 2026-10-30), and wrapped in
     `handle Timeout.TIMEOUT _ => NONE`; by the id, else by the goal's hash
     (its hex as the id, then the hash index) — with `datatype
     store_access = Read_Only | Maintain | Maintain_And_Promote` (the
     second review's A2, the owner, 2026-10-30): under `Read_Only` a
     failing record is passed over for this lookup alone and nothing is
     written; under `Maintain` it is set aside as AoA's `store_hit_replay`
     does today (an id tombstoned on disk, a hash entry forgotten in
     memory); `Maintain_And_Promote` also writes a hash hit under the id.
     A replay that times out fails like any other, so only `Read_Only`
     keeps a build on a loaded machine from deleting what the compile
     wrote — and `write_store_file : Path.T -> proof_record Symtab.table -> unit`,
     the existing `write_state_new` exported for the compile.
     `try_cached_proof_by_hash` and `_at` keep their signatures, built on
     `lookup_cached_proof` with their fallback;
     `try_cached_proof_by_hash_with_key`, whose evaluator takes limits,
     passes `fn cs => fn (time, prf) => evaluator (replay_limits time) prf
     cs`.
   - `Phi_Sledgehammer_Solver` (sledgehammer_solver.ML) gains
     `replay_record : context_state -> Phi_Proof_Store.times * proof ->
     context_state option`, moved from `Proof_Store_AoA`: the text as a
     method under the record's `replay_limits`, NONE on `Auto_Fail`.
   - The method `stored_proof [<id>]`, in Auto_Sledgehammer.thy after
     sledgehammer_solver.ML: `lookup_cached_proof` with the id, or the
     hex of `Hasher.all_goals`, the hash, `Read_Only`, and
     `replay_record`; it fails when nothing replays, never searches, and
     never writes the store.
   - `Phi_Sledgehammer_Solver` also gains `set_prover_time_limit_hook :
     (Time.time option -> unit) -> unit`, called at every Sledgehammer
     start and every replay with the wall limit given the provers
     (CLUSTER_PLAN_2.md §10.0 item 7; the owner, 2026-10-31): part of
     this refactoring's plan.
   - Users: AoA calls `lookup_cached_proof` for the two L2 levels of
     `store_hit_replay`, under `Maintain`, or `Maintain_And_Promote` when
     `write_store` is on (cleanup stays ungated, as today), then its own
     L1, then searches; auto_sledgehammer through
     `try_cached_proof_by_hash(_at)`, under `Read_Only`, as today it
     tombstones nothing (its fallback's write by hash unchanged);
     auto_sledgehammer's `replay_store` and `record_store`
     (sledgehammer_solver.ML, behind `auto` and `all_auto`), a third copy
     of the same two-key lookup, under `Maintain`, or
     `Maintain_And_Promote` when `do_write` is on, as they behave today;
     TAT's proof check calls `replay_record`; TAT's compile
     `write_store_file`.
   The refactoring's own plan (auto_sledgehammer and Isa-Mini) checks
   today's semantics against this one by one.

8. Who writes the store at compile (the second review's A4; the owner,
   2026-10-30, in part). The framework's session stands on Pure alone
   (`Theory_Agent_over_Trees = Isabelle_RPC`, on `Performant_Isabelle_ML`,
   on `Pure`) and auto_sledgehammer on HOL, so the ML writer is the std
   plugin's, a callback in `TAT_Proof_Obligation.ML` calling
   `Phi_Proof_Store.write_store_file`; the compile's ML command carries
   every plugin's callbacks, collected as `start'` collects them (one
   function both call; COMPILATION.md §1's "no class's callback" goes
   with item 6's revoked rule). The store is an append log of frames
   (cache_file.ML, `append_record`), so each proof is appended on its
   own: `append_record` refactored into a variant by path, the compile's
   writer in place of `write_store_file`, taking no file lock (the
   compile, holding the working directory, is the one writer, and leaves
   no `.lock` in `theories/`). On the Python side, in place of compile
   hooks (the owner, 2026-10-30):

   ```python
   P = TypeVar("P")

   class Tree_Output(io.StringIO):     # framework: one per written tree, made fresh for each
       """A tree's .thy text, as `emit` writes it, and what its emission shares."""
       def __init__(self, tree: Theory, folder: Path) -> None: ...
       tree: Theory
       folder: Path                    # the tree's folder in theories/'s temporary sibling (§6)
       def data(self, cls: type[P]) -> P: ...   # this tree's one instance of `cls`, made as
                                                # `cls(self)` on first use

   class Node:
       def emit(self, indent: int, out: Tree_Output) -> int: ...   # only the type changes
       async def emit_auxiliary(self, out: Tree_Output) -> None:
           """Compile only, after the tree's .thy is written into out.folder: what this
           node writes beside it. By default its construction job's, then its
           evaluation job class's."""

   class Construction_Job:
       async def emit_auxiliary(self, out: Tree_Output) -> None: ...            # nothing by default

   class Evaluation_Job:
       @classmethod
       async def emit_auxiliary(cls, node: Node, out: Tree_Output) -> None: ... # nothing by default
   ```

   `Tree_Output` is the text stream `emit` writes to, so every existing
   `emit` stays as it is (the owner); `data` keeps a plugin's own
   per-tree object, keyed by its class, as `Theory_Data` does, the
   framework knowing nothing of it (the owner named it `data`). The
   evaluation job's method is a class method: no evaluation job exists
   at compile (model.py, `_evaluation_job`). The compile runs
   `emit_auxiliary` on each node of a written tree, in order, after the
   tree's `.thy` is written. std's keys are `out.data(Proof_Keys)`: it
   holds the hashes taken (hex to the proof text stored under it), the
   counter of `ID<N>`, and the key given to each (node, obligation);
   `emit` assigns each proof's key as it writes the proof — a free hash,
   or the same proof under a taken one, keeps the hash; a collision or
   no `goal_hash` takes the next `ID<N>` — so the keys follow the file's
   order by construction (decision 3), and `Proof_Job.emit_auxiliary`
   reads the same key and appends its proof, one per obligation for
   `Define` (the owner, 2026-10-30, in place of a separate pure
   function). ML is sent the key and keeps no state. The compile hook
   mechanism goes, std being its one user: `compile_hooks`,
   `TAT_compile_hook`, and the loader's check and sweep.

## 6. The compile's output directory (the owner, 2026-10-30)

Supersedes COMPILATION.md §2's writing into the working directory
itself, and FIRST_END_TO_END_RUN_PLAN.md §1's layout for the ROOT and the
`Session` folders.

- A compile writes everything — the ROOT, one folder per `Session`,
  each tree's `.thy`, and what is written beside a tree's file (its
  `.proof-store`) — under `<working directory>/theories/`, a directory
  TAT owns whole. `Theory.file_path` and the `master_dir` a header is
  evaluated under are relative to it.
- The compile writes into a temporary sibling, runs its Isabelle check
  there, then puts it in the place of `theories/`; temporary siblings a
  killed compile left are removed at the next compile's start. A reader
  finds the previous output or the new one, never a mixture, and an
  output Isabelle refuses replaces nothing (exit 2 as before; exit 0
  and 1 put the new output in place).
- `theories` being a symbolic link, or anything but a directory, refuses
  the compile before anything is removed, as a `Session` folder's path
  does today; otherwise it is replaced whole.
- Nothing outside `theories/` is touched: a `.thy` elsewhere under the
  working directory is no longer removed. The path listing, the `.thy`
  removal, the removal of empty folders, the ROOT written last as the
  mark of a finished compile, and the report's `removed …` lines go.
- The host's pipeline builds with `isabelle build -D <working
  directory>/theories`. The documents follow (*author's*): COMPILATION.md
  §2, §5, §7; FIRST_END_TO_END_RUN_PLAN.md §1; MODULE_STRUCTURE where it
  names the layout.

## 7. Open

1. *A `Define` whose termination fails after its pattern completeness was
   proved* (raised 2026-10-30, the owner's answer 2026-11-01). DEFINE.md
   §7 keeps no proof of a run that fails, "since AoA's store serves them
   back"; decision 3 turns that store off at construction, so the next
   run would have the language model prove pattern completeness again.
   The direction (the owner, 2026-11-01): a failing run's report also
   carries the proofs of the items before the failed one, Python records
   them, and the next run constructs only the obligations still open.
   Its details — COMMON.md §3's rule that a failed job leaves no product,
   shared by every class with proof obligations (`Inductive`'s `monos`
   among them) — are settled in this plan's implementation plan.
