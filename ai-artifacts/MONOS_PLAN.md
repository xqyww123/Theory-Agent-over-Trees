# `monos` for `Inductive`: the plan

Rev 3.1, 2026-10-30: the re-review (`wf_2bc976a7-c29`,
review/monos_plan/rereview_verdict.md) ruled the start condition met
once its author items A1–A8 were applied, which they are, with no further
round. Rev 3, after the plan review (Workflow run `wf_af47f6cd-91a`,
ai-artifacts/review/monos_plan/verdict.md): the judge's author items
A1–A13 applied, the owner's answers to O1 and O2 written in. The design
is the owner's, approved point by point: ai-artifacts/review/inductive/
DECISIONS.md, "`monos` (2026-10-29), revising item 14's steps" to its
end. This plan says how it is built; §10 lists the choices it makes on
its own.

## 1. What changes

Today a rule that needs a monotonicity fact outside Isabelle's own set
fails the definition with Isabelle's message (INDUCTIVE.md §6). After
this change the evaluation supplies the missing facts itself, where it
can (the gaps are in §2.5):

- a function's definition equation, when Isabelle's `mono` attribute
  takes it;
- otherwise a lemma `P ≤ Q ⟹ M … P … ≤ M … Q …`, which the node owes a
  proof of. The node becomes `class Inductive(With_Proof_Obligations,
  Leaf)`; its proof construction is one callback call that calls AoA
  once per lemma, in order.

`inductive` and `coinductive` take the same path: Isabelle proves the
same monotonicity goal for both.

The running example:

```
fun myorf :: "bool ⇒ bool ⇒ bool" where "myorf a b = (a ∨ b)"

inductive ev :: "nat ⇒ bool" where
  zero: "ev 0"
| suc:  "ev (Suc n)" if "myorf (ev n) (ev n)"
```

`fun` leaves no named definition equation for `myorf` (its `Spec_Rules`
entry has no name), so the evaluation makes the lemma
`ev_mono_: P1 ≤ Q1 ⟹ P2 ≤ Q2 ⟹ myorf P1 P2 ≤ myorf Q1 Q2`, and the node
reads `(unverified definition, proof not started)` until AoA proves it.

## 2. The evaluation (ML, `TAT_Inductive.ML`)

### 2.1 The steps

INDUCTIVE.md §6 has two steps: step 1 reads the rules and finds the
fixed parameters, step 2 runs the command. The new steps follow them in
the same numbering (DECISIONS.md's "step 1" is step 2 here, its "steps
2–5" are steps 3–6). INDUCTIVE.md §6 calls a predicate together with its
arguments an *occurrence*; a function the rules apply to an argument
mentioning a predicate is met in an *application*, and an argument's
index in it is *a position of* that function.

1. **Step 1, the rules read**: unchanged.
2. **Step 2, the definition**: the command, under a recorded choice with
   the recorded facts in `monos` (§2.3), with none under `None`.
   Accepted: done.
3. **Step 3, the candidates.** Refused under `None`: on step 1's reading
   — the rules `Specification.read_multi_specs` returns in `detect`, the
   recorded parameters being none under `None` — take each rule's
   premises, every binder replaced by a fresh free variable named apart
   from the input context (`Variable.variant_names`), so that every
   subterm has a type. A *candidate* is a pair `(h, i)` from an
   application `h t1 … tn` in them, partial applications included,
   where:
   - the head `h` is a constant, or a variable the input context fixes
     (`Variable.is_fixed`; a `Locale`'s parameter), and not one of the
     predicates being defined;
   - the application's type ends in `bool` (`body_type T = bool`);
   - the argument `ti` mentions a predicate being defined, and its type
     ends in `bool`.

   `h` is taken at its type at that application. On this reading a
   `for` parameter of the command is a variable its rule's closing
   binds; the input context does not fix it, so it is never a head: it
   can be any function, and the definition stays refused, as Isabelle
   refuses it (case O).
4. **Step 4, Isabelle's own set.** Drop a candidate whose head is a
   constant heading a rule of `Inductive.get_monos`, compared by name: a
   rule `A ⟶ B` whose `A` and `B` have that constant as head. So `¬`,
   `=`, `⟶`, `∧`, `If` and the rest get nothing.
5. **Step 5, the facts.** Group the remaining candidates by head — the
   constant at its application's type, or the fixed variable — and by
   the variables the input context fixes that the application carries
   at its other positions: one group per head, type instance and such
   variables (the owner, 2026-10-30, "问题 2 赞同"), in the order of first
   application, its positions the union over all rules. For each group:
   - **its equations**: when the head is a constant, every entry of
     `Spec_Rules.retrieve` on the bare constant (at its declared type; a
     lookup through its definition would ask for lemmas about the
     constants in its body, measured, case P) that is equational and
     named, whose name, as the context externs it, reads back the
     entry's own theorems (`Proof_Context.get_fact`), one of whose terms
     is this constant at a type of which the application's type is an
     instance (`Sign.typ_instance`; the declared type would keep
     `sup_bool_def` for `sup` at `nat ⇒ bool`, measured, case X13), and
     on each of whose theorems the `mono` attribute (`Inductive.mono_add`,
     by `Thm.attribute_declaration`) raises nothing. Their names go into
     `monos`, each once;
   - **otherwise a lemma**, §2.2.
6. **Step 6, the definition again**: the lemmas opened and admitted
   (§2.3's opening function), then the command with the facts in
   `monos`, the equations' names first, then the lemmas'. Refused, or
   nothing to add at step 5: the definition's failure with step 2's
   messages.

Steps 3–6 decide; the result is recorded (§3.1), and every later
evaluation runs step 2 under the record. A record that works is never
decided again; a record that no longer works — the run under it refused,
say after an upstream change removed a recorded equation — is decided
again by steps 2–6, as under `None` (the owner, 2026-10-31, "确认"; §2.3).

### 2.2 A lemma

One lemma per group of step 5:

- **The statement**, built as a term: `P ≤ Q ⟹ h … P … ≤ h … Q …`, the
  head at its application's type (at the declared type the `mono`
  attribute's `mk_mono` loops forever, measured: `pick`, `case_list`),
  applied to as many arguments as it takes at that type (`binder_types`),
  so that the conclusion's `≤` is at `bool`. One position gives `P`,
  `Q`; several give `P1`/`Q1`, `P2`/`Q2`, … in position order, one
  premise each, all in one statement (separate lemmas are refused for
  `myorf (ev n) (ev n)`, measured, case L').
- **The other arguments**: an argument that is a variable the input
  context fixes is kept as it is — every application in the group
  carries the same there, by step 5's grouping (measured with
  isabelle-mcp, probes/monos/q2/Monos_Q2.thy: under `a: L2 g1 + b: L2
  g2`, the rule `a.mgf (ev n) False ∧ b.mgf (ev n) False` is refused with
  one lemma keeping `g1`, accepted with a fresh variable for the
  parameter but on a lemma `auto` cannot prove, and accepted with one
  lemma for `g1` and one for `g2`, each proved by `auto` from the
  locale's assumption); every other argument is a fresh variable
  `c<k>`, `k` its position among the contracted arguments below, from 1.
- **Clashes**: the lemma's variables are renamed apart, by
  `Variable.variant_names`, from the context and from the base names of
  the constants in the statement, so that no variable reads back as a
  constant.
- **The text**: the statement printed on one line by `term_text`, and
  each variable's type by `typ_text`, its sortless counterpart, called on
  `Config.put show_sorts true ctxt`, so that a sorted type variable
  (`'a::linorder`) reads back at its sort (a type variable of the
  default sort then prints `'a::type`); the statement itself is printed
  without `show_sorts`, which on a term also forces `show_types`. Both
  printers are defined in `TAT_Theorem.ML`, beside `series` and
  `quoted`, `term_text` as TAT_Locale.ML:59 defines it; the locale
  session replaces its own definition by an alias in its own commit.
  The text is what is recorded, run and emitted: every evaluation, the deciding one
  included, reads the lemma from it, and step 6 — the real command on
  that text — is the only judge, as in the verified algorithm
  (fixed_lib.ML). That the printed text reads back to the built
  statement is checked once, in the probe (§8), not at run time.
- **The name** (the owner, 2026-10-30, "O1 赞同 (a)"): a node's lemmas
  are `<first predicate>_mono_`, `<first predicate>_mono_2_`,
  `<first predicate>_mono_3_`, … in record order — `ev_mono_`,
  `ev_mono_2_`. A predicate's name is unique in its context and the
  plain and numbered forms never meet, so two nodes never make one name.
- **The premises carry no names**: AoA's automatic Intro names them
  `assm1`, `assm2` (Isa-Mini library/proof.ML, `assm_name`, `INTRO'`).

A lemma's transition is `TAT_Theorem.statement_transition` with kind
`lemma`, the name, the variables as its fixes, no premise and the
statement as its conclusion: `Theorem`'s own `lemma` transition, so no
command string, and the file's `fixes … shows …` form (§5) is the same
command.

**What the texts name** (§4.3), all from one term: the lemma's left side,
built with fresh free variables, contracted by
`Proof_Context.contract_abbrevs` in the input context — the printer's
own step, which turns `L.myg g P` into `myg P`. Its head, as the
context externs it (a fixed variable by `Variable.revert_fixed`), is the
head the texts write: `myorf`, `myg`, `a.mgf`; `comp` and `case_list`
stay as they are (the owner's answer 8). The positions, and the `k` of
`c<k>`, are indices among the contracted arguments. The type the texts
write, `choose :: <type>`, is the contracted head's type at the
application, printed by `typ_text` plain (no sorts), kept only when two
lemmas of the record have the same contracted head at different types.

### 2.3 One callback, no slot per lemma

The evaluation is one call of `TAT.Inductive.evaluate` (the owner,
2026-10-30: "不能接受。你完全可以封装到一个 callbacks 里啊"). The node owns no
slot beyond its own: a lemma's open goal is not kept between the
evaluation and the jobs; each job opens it again from the node's input
state (§4.1; "同意").

**The opening function**, one in `TAT_Inductive.ML`: from a state and
the recorded lemmas, each lemma's `TAT_Theorem.statement_transition`,
then `TAT_Proof_Obligation.admit`, in order; it returns each lemma's open
goal — its context and goal — and the state after the last admission.
The evaluation under a recorded choice, step 6, and the two jobs'
callbacks use it.

`evaluate` takes the input slot, the resulting slot and `message()`
(§3.3), which now also carries the recorded `monos`: `None`, or the
equations' names and the lemmas, each its name, its statement, its
variables with their types, and what the texts name. Inside the one
`operation'` into the resulting slot:

- **under a record**: the opening function, then the command with the
  recorded facts in `monos`; accepted, the answer records the same
  record. Refused — the opening or the command — the record no longer
  works, and the evaluation goes on as under `None` (the owner,
  2026-10-31, "确认": `monos` alone is the exception to COMMON.md §5's
  "never a switch");
- **under `None`**: step 2; accepted, the answer records the empty set.
  Refused: steps 3 to 6; accepted, step 6's state is the resulting state
  and the answer records the facts; refused, or nothing to add, step 2's
  messages — the messages of *the command run as written* (DECISIONS.md
  step 5), the ones the agent can act on.

Either way, what precedes step 2 is today's (INDUCTIVE.md §6): the
parse, the unused-variable check and step 1's reading; a refusal there
is the definition's failure with its own messages. Step 3 takes step 1's
reading itself, read once: under the recorded fixed parameters, none
under `None`; a recorded parameter is a free variable of the reading,
not one the input context fixes, so it is never a head.

The answer: the messages, or the fixed parameters, the notice's
variables and the record. `_eval_opr` stores the record with the fixed
parameters at every evaluation that goes through. The cost: an
evaluation that goes through at step 2, or under a working record, costs
what it costs today; one refused there also reads the candidates and,
when there are any, runs step 6; under a record that no longer works,
the record's refused run comes first.

### 2.4 Termination

The callbacks have no timeout (`timeout = NONE`). The only recursion in
`mk_mono` is on `≤` theorems; the two ways the steps were measured to run
forever — the lemma at the declared type, positions not ending in `bool`
— are closed by the decided fixes, and the conclusion's `≤` is at `bool`
(§2.2). The judge's rerun under the fixes covered the second attacker's
cases and its own; the cases never rerun under them (F2, H', S2, S3–S7,
and the first attacker's Y2 and Y3, which ran for 120 s and 640 s before
the fixes) are rerun in the probe (§8).

### 2.5 The gaps, written into INDUCTIVE.md §6

Accepted with the design (DECISIONS.md) and measured:

- a definition whose body hides a constant needing help (`wrap a = myorf
  a False`, cases E, F1, F2) is refused;
- a head that is not monotone and has no usable equation gets a false
  lemma, which AoA fails to prove or refutes (M2); so does a monotone
  application whose other argument is a constant generalised to a fresh
  variable (`sel True (ev n)`, X10);
- a head dropped by name at step 4 whose rule in Isabelle's set does not
  fit the application (`If` at `nat ⇒ bool`, `pred_fun`, `Bex` over a
  comprehension, `reflp_on`, `case_prod`, `list_all`) is refused, with
  Isabelle's message;
- a position whose type does not end in `bool` (a set) gets nothing: the
  definition is refused (S1);
- two lemmas whose heads print alike at one type and that differ only
  in a kept variable no abbreviation absorbs (`h f1 (ev n) ∧ h f2 (ev
  n)` in a locale fixing `f1` and `f2`) read the same texts 2, 3 and 5
  (the owner, 2026-10-30, "O2 赞同").

## 3. What the node records and holds (Python, `inductive.py`)

### 3.1 Fields

| Field | Type | |
| --- | --- | --- |
| `monos` | `Monos \| None` | recorded: the equations' names (`tuple[IsaTerm, ...]`) and the lemmas (`tuple[Mono_Lemma, ...]`); `None` until an evaluation has gone through; carried with the outcome by an amend (below) |
| `failed_obligation` | `str \| None` | recorded by the construction: the goal of the lemma its last run did not prove (`Mono_Lemma.goal()`, §4.1); set by every run from its own report |

`Mono_Lemma` is frozen: `name`, `statement`, `variables` (each a name
and a type), `head`, `positions` (`tuple[int, ...]`, from 0, among the
contracted arguments), `type` (`IsaTerm | None`); every piece of
Isabelle text an `IsaTerm`, in the `unicode` spelling. `Monos` gives the
fact names for the `monos` clause, in record order, equations first.

- **Recorded**: by the first evaluation that goes through, under COMMON.md
  §5's convention (the owner, 2026-10-30: "问题 1 可以记录，这不与我的决策冲突"):
  accepted at step 2, the empty set; accepted at step 6, its facts. From
  then on every evaluation runs step 2 under the record; a record that
  no longer works is decided again (§2.1), and the evaluation that goes
  through records the new one — `_eval_opr` stores every answer's record.
- **Carried by an amend** (the owner: "只有 agent 修改了规则才重算"): an amend
  whose node keeps the replaced node's `goal_structure()` — the
  question the job's carry asks (COMMON.md §3) — takes `monos` with it,
  as it takes `failed_obligation`; any other amend's node starts with
  `None`.
- **Stored**: both fields are rows, read with `rows.get`, so a missing
  row is refused at start; nodes stored before this change do not load
  (the owner, 2026-10-30: "不兼容").

### 3.2 No slot per lemma

The node keeps its one slot, the resulting state. `Theorem`'s
`goal_state` and `Define`'s two goal slots keep an open goal between the
evaluation and the jobs; `Inductive`'s lemmas, whose number the first
evaluation decides, are opened again in each job's callback, before the
fork, from the input slot, which holds the state the evaluation started
from while the node is `ready` (§4.1).

### 3.3 The proof obligations and the message

- `owes_proof()`: whether `monos` records a lemma.
- `_unfinished`: no override. It moves into the base, once: on
  `With_Proof_Obligations`, `super()._unfinished() if self.owes_proof()
  else None`; `Define`'s override (define.py:334-335) is deleted —
  equivalent, as for `_check` (§4.1).
- `goal_structure()`: the constants' wire and each rule's conclusion,
  premises and `for_any` — what decides the lemmas. Not the rules'
  names: the lemmas stand before the command, so no proof can cite
  `ev.zero` (COMMON.md §3's criterion). So a renamed rule, a changed
  `kind` or a reworded `english` keeps the record and the proofs.
- `message()`: `(kind, rule names, *goal_structure(), fixed parameters,
  monos)`, as `Theorem`'s `(kind, name, *goal_structure())`, so the goal
  part stays `message()`'s; `unpack_definition` joins the names back to
  the rules.
- On an amend that carries the outcome, `gen` carries `failed_obligation`
  and `monos`, as `Define`'s `gen` carries `failed_obligation`.

## 4. The jobs, the mark and the texts

### 4.1 The jobs: one callback each

The owner's design: one construction job is one callback call ("我最初的设计了
construction job 就是一个 callback"). In ML:

- **`TAT_Proof_Obligation` exports the list work**: the construction
  loop — today's per-goal body, unchanged, on each open goal in turn
  under its AoA task, stopping at the first give-up — with the one
  packer of its report (one proof per item in order, or the failed
  item's index with its message and kind); and the check loop, `forall
  replays` over the goals with their proofs. Today's
  `TAT.Proof_Obligation.construct` and `check` keep their wire.
- **`TAT.Inductive.construct`**: the input slot, the record, the run's
  id. In the callback, before `#fork_job`, the opening function on `#get
  input ()` (as TAT_Proof_Obligation.ML opens `goal_of` before its
  fork); the fork's work is the exported construction loop over the open
  goals, each under its lemma's task (§4.2). No transition runs inside
  the work (CONSTRUCT_INTERACTION.md, EVALUATOR_DESIGN.md §6).
- **`TAT.Inductive.check`**: the input slot, the record and the stored
  proofs in record order — none for a lemma the product lacks, which
  fails the check, as `Define`'s does —, the run's id; the goals opened
  the same way before the fork, the work the exported check loop.

In Python, until the cluster agent's generalisation lands (§8a):

- **`Inductive_Proof_Job(Proof_Job)`** overrides `_run` only: one
  `TAT.Inductive.construct` call; the report read by
  `constructions_from_wire`, beside `construction_from_wire`; the proofs
  keyed by the lemma's goal — its variables with their types and its
  statement, not its name, its place in a record that may be decided
  again (§2.1; the owner, 2026-10-31); `failed_obligation` set from the
  report — an indexed failure (the agent's give-up), that lemma's goal; success,
  `None`; a failure that reaches Python as `forked`'s errors with no
  index (the engine's error, a proper interrupt), `None`, which reads
  "No proof was found:" as DEFINE.md §7 defines —; on success the passed
  check attached.
- **`Inductive_Proof_Check(Proof_Check)`** overrides `_start` only.
- **`failure_header` as `Define`'s**: a record decided again may lack
  the lemma `failed_obligation` names; the block is then stale and the
  header None, as `Define`'s is for an obligation no longer open; a
  failure naming no lemma keeps `Proof_Job`'s header while a lemma is
  owed. Stored proofs of lemmas the new record changed fail their check
  (a lemma without a proof fails it), which tells the agent to construct
  again. Once CLUSTER_PLAN_2 §1.8 lands, the base's hook "has an
  evaluation gone through" is `monos is not None`.
- **A node owing nothing is skipped**: `Proof_Job._check` becomes
  `self.node.owes_proof() and (…today's…)`, and `Define_Proof_Job._check`
  (define.py:138-141) is deleted — equivalent, since `Define.owes_proof()`
  is `bool(open_obligations())` and the other classes answer `True`. So
  `construct` and automatic construction start nothing on an `Inductive`
  with no lemma. COMMON.md §3's `_check()` table gains its first row.
  `_unfinished` moves into `With_Proof_Obligations` the same way (§3.3).
  The cluster agent is told of both: they touch `common.py`.

### 4.2 The construction's task

`Inductive` sends no setup: `TAT.Inductive.construct` builds each
lemma's AoA task in ML, `{name = "TAT.monotonicity", payload = (head,
positions, type option)}`, with no goal hint, no tactic whitelist, and
the goal not kept, so AoA's automatic Intro names the premises `assm1`,
`assm2`. `TAT_Proof_Obligation`'s ML `setup` holds a built task — today's
`task_of` moves into `unpack_setup` —, so `Define`'s wire, DEFINE.md and
`Construction_Setup` are unchanged. A lemma has one wire, used by
`message()`, `construct` and `check` alike, every piece of Isabelle text
on it in its `ascii` spelling, so the payload's head and type are ASCII:
`Monotonicity_Task` reads them with `IsaTerm.from_isabelle`, and the one
clause function takes `IsaTerm`s for texts 2, 3 and 5.

The task's Python half is `Monotonicity_Task`, a `StdTask` subclass in
`inductive.py` registered with `@aoa_task("TAT.monotonicity")`, whose
`task_initial` gives the major agent text 5 and a worker nothing;
`TAT_Std.thy` registers the name beside `Define`'s two.

### 4.3 The texts (DECISIONS.md, items 1–6)

1. **The mark**: `valid_word = "valid definition"`, `invalid_word =
   "invalid definition"`, `unverified_word = "unverified definition"`.
   The line reads one of `Define`'s eleven ways (DEFINE.md §7); an
   `Inductive` not yet evaluated reads `(not evaluated, proof not
   started)`, as a `Define` does.
2. **`failed_assertion(shown_id)`**, so the header reads `Failed to
   prove that …:` (approved):

   ```
   `myorf` is monotone in its first argument, as `theory_X.inductive_ev` requires
   `myorf` is monotone in its first and second arguments, as `theory_X.inductive_ev` requires
   ```

   Positions as ordinals, several joined by `series` with `and`. When
   two lemmas of the record have the same head at different types, the
   head is written with its type (the owner, 2026-10-30: "你要不 Failed to
   prove that `choose :: <type>` is monotone in its second argument..."; "问题 4
   批准"):

   ```
   `choose :: bool ⇒ bool ⇒ bool ⇒ bool` is monotone in its second argument, as `theory_X.inductive_ev` requires
   ```

   Under a locale's abbreviation the head is the contracted one (§2.2):
   `` `myg` is monotone in its first argument ``, `` `a.mgf` is
   monotone in its first argument ``.
3. **`refutation_sentence(shown_id)`** (approved):

   ```
   `myorf` may not be monotone in its first argument, which `theory_X.inductive_ev` requires
   `choose :: bool ⇒ bool ⇒ bool ⇒ bool` may not be monotone in its second argument, which `theory_X.inductive_ev` requires
   ```

4. **`owing_line()`**, while the line reads `unverified definition`
   (approved):

   ```
   The definition is unverified until the monotonicity is proven.
   ```

5. **The task's text**, the major agent's alone, a section ending in a
   blank line as `Define`'s (approved):

   ```
   Your proof goal (given in `proof.yaml`) is to show `myorf` is monotone in its first argument.
   Here `≤` on `bool` is implication (`le_bool_def`), and on functions it holds at every argument (`le_fun_def`):
     le_bool_def: P ≤ Q ⟷ P ⟶ Q    for any P Q
     le_fun_def: f ≤ g ⟷ (∀x. f x ≤ g x)    for any f g
   ```

   With the type: ``Your proof goal (given in `proof.yaml`) is to show
   `choose :: bool ⇒ bool ⇒ bool ⇒ bool` is monotone in its second
   argument.``
6. **The lemmas are never printed**: not under `Recall`, a quickview or
   any other mode. `print_fields` is unchanged.

One function writes the clause "`` `myorf` is monotone in its first
argument ``" for texts 2, 3 and 5; the ordinals come from one function
beside `series` in `exceptions.py`, since none exists.

The line telling the agent to call `construct` (a90c3eb) needs nothing
here: it follows `_unfinished` and the job's state.

## 5. Emission

```
text ‹Inductive ‹ev›. The even numbers.›
lemma ev_mono_:
  fixes P1 :: bool and Q1 :: bool and P2 :: bool and Q2 :: bool
  shows "P1 ≤ Q1 ⟹ P2 ≤ Q2 ⟹ myorf P1 P2 ≤ myorf Q1 Q2"
  by aoa
inductive ev :: "nat ⇒ bool" where
  zero: "ev 0"
    ―‹Zero is even.›
| suc: "ev (Suc n)" if "myorf (ev n) (ev n)"
    ―‹…›
monos ev_mono_
```

- The `text` line, the lemmas, the command (the owner, 2026-10-30, "问题 5
  按你建议来").
- Each lemma in `Theorem`'s long form (THEOREM.md §5), the form its
  evaluation runs; its terminal proof `proof_text()`, `by aoa` for all
  when the proof stands, `sorry` for all otherwise (one check per node,
  as `Define`'s).
- After the rules, the `monos` line with `Monos`'s fact names, exactly
  when there are any; under the empty set, none — a bare `monos` is a
  parse error (inductive.ML:1302, `Parse.!!! Parse.thms1`).
- `emit` asserts `self.monos is not None` beside its `fixed_parameters`
  assertion: a node written is one an evaluation recorded.
- Every piece of Isabelle text through the theory's `print_name`.

## 6. Names: the reserved trailing underscore

Approved (DECISIONS.md, "Names"; the exceptions confirmed 2026-10-30,
"确认"): a fact name ending with an underscore is reserved for the facts
the plugin generates.

- **COMMON.md §5**, beside the clause on internal names, which today
  ends "a fact's name may": a name the agent gives a fact of the target
  does not end with an underscore either: such names are reserved for
  the facts the plugin generates, `Inductive`'s lemmas (INDUCTIVE.md §6).
  Two authored names stay free to: an `Inductive` rule's name, which the
  command binds under the predicate's name (`ev.zero_`), and a premise's
  name, bound inside the proof alone.
- **Who changes** (second commit, §9): `Theorem`'s name is in the id
  grammar, which already refuses it. The one authored name that becomes
  a fact of the target and may end with an underscore today is
  `Locale`'s `assumes[].name` (`locale.py:170`, `in_term=False`). It is
  refused from then on, with the existing sentence, which already ends
  "and does not end with an underscore".
- **The keyword** (second commit): `check_identifier`'s `in_term` then no
  longer says what it decides. It is renamed `trailing_underscore`
  (true: allowed), true for the rule names, the premise names and an
  interpretation's qualifier.
- **Other sessions' files**: the rename touches `statement.py`,
  `record.py`, `datatype.py` and `locale.py`, and the tightening
  `locale.py`, `LOCALE.md`, `test_locale.py`, which hold the locale
  session's uncommitted work. The peers are told before the first edit.

## 7. Documents

Each edited by hand:

- **INDUCTIVE.md**:
  - the status line, and the opening: it opens proof obligations; the
    list of its agent-facing wording;
  - §1: the two fields — `monos` carried with the outcome —; no slot
    beyond the resulting one; "no job … `_unfinished` the framework's
    default" replaced by the two jobs and `_unfinished` the base's;
  - §2: `monos` out of "What the class does not take";
  - §4: `goal_structure()` and what an amend keeps, as DEFINE.md:227,
    THEOREM.md:144 and TYPEDEF.md:248 state theirs; the rule names'
    `in_term`, now `trailing_underscore` (second commit);
  - §5: the lemmas and the `monos` line;
  - §6: steps 3–6 in the one callback; `message()` as "`kind`, the rule
    names, `goal_structure()`, the fixed parameters and `monos`"
    (replacing INDUCTIVE.md:251-254's "each its name, …"); the messages;
    the gaps (§2.5);
  - §7: "The jobs and the mark": the two callbacks opening the lemmas
    before the fork; the carry sentence in DEFINE.md §7's words; texts
    1–5 as fences the tests pin;
  - §8: the samples' marks (`complete` becomes `valid definition`), new
    samples — the owing line, the line telling the agent to call
    `construct`, a failure block, a refutation block —, as DEFINE.md §8
    has; a sentence that the lemmas are never printed.
- **DEFINE.md §7**: `_check`'s and `_unfinished`'s rules now the base's.
- **COMMON.md**: the status line; §3: `Inductive` among the classes that
  define; its jobs opening their goals before the fork; the list work
  `TAT_Proof_Obligation` exports; `setup` holding a built task; the
  tasks `TAT_Std` registers; the `_check()` table's first row;
  `_unfinished` on `With_Proof_Obligations` by `owes_proof()`; "`Define`'s
  reads it for `failed_obligation`, `Inductive`'s for `failed_obligation`
  and `monos`"; §4: `check_identifier`'s keyword (second commit); §5: the
  reserved underscore (§6), `Inductive`'s `monos` among the recorded
  choices, and the amend clause naming `monos`, which goes with the
  outcome the amend carries, as its one exception.
- **MODULE_STRUCTURE.md**: the evaluator row (`Inductive`'s construct
  and check callbacks); the `Proof_Obligation` row (MODULE_STRUCTURE.md:427):
  the exported construction and check loops over a list of goals, and
  `setup` holding a built task; the ML load order.
- **PLUGIN_SYSTEM.md**: the AoA tasks `TAT_Std` registers.
- **PRINT.md §8**: `Inductive` among the classes with marks of their own.
- **INDEX.md §1**: the status line, and `Inductive`'s obligation column:
  the monotonicity of a function its rules' premises apply to the
  predicates, when Isabelle's own set does not cover it.
- **LOCALE.md §4**: the assumption's name (second commit).
- **NODE_CLASS_IMPLEMENTATION_PLAN.md**: the status.

## 8. Tests

**Before the implementation**, a probe — DONE 2026-10-30,
ai-artifacts/probes/monos/rev3/ (`rev3_lib.ML`, `out/cases_*.out`), all
through `isabelle ML_process -l HOL`, no build. Every expectation below
held and nothing contradicted §2: no verdict of the 51 earlier cases
changed; C1 (sorted) and the Q2 shape newly accepted, as intended; all 34
lemma texts read back equal to the built statement (five up to eta, the
`case` ones), and without sorts C1's text is refused and C2's reads back
more general; every run under 0.07 s (Y2, Y3 included); the contraction
gives `myg`, `mgf`, `a.mgf`/`b.mgf`, `comp`, `case_list`, and `c2` for
Q's other argument; the candidates from step 1's reading equal
fixed_lib's on all 63 runs, O included; two `coinductive` cases accepted,
and again under the recorded choice; under a recorded choice whose
equation the context no longer has, the run with `monos` reads
`Undefined fact: "myor_def"`, and the command run as written reads
Isabelle's `Proof failed. … mono (…)`, which is what §2.3 shows. One visible effect: with
`show_sorts`, a type variable of the default sort prints `'a::type` in
the lemma's `fixes` (J2a, J2b), which reads back correctly. Limits: the
TAT functions were copies; no rule had a `for_any`; no lemma was proved.
The items, on the algorithm as §2 states it (fixed_lib.ML's group fold
changed to full arity):
- the cases never rerun under the fixes (§2.4);
- every probed lemma at full arity, X1's `comp` and J2a's `wrq` named:
  no verdict changes; the case `list_all (h (ev n)) xs` with `h :: bool
  ⇒ 'b ⇒ bool` used at `nat`, accepted;
- on every probed case, the printed text reads back to the built
  statement, up to eta; two sorted cases, both accepted at step 6:
  `fun le_or :: "'a::linorder ⇒ 'a ⇒ bool ⇒ bool"` with the premise
  `le_or x y (sorted_p (y # ys))`, and J2b over `'a::order list`;
- the contraction: case P under `L` (`myg`, first), the Q2 case
  (`a.mgf` and `b.mgf`, first, `c2`), `comp` unchanged; `extern_const` on
  the contracted abbreviation's constant measured;
- on every probed case, case O included, the candidates from step 1's
  reading equal the verified algorithm's;
- a `coinductive` definition that needs a lemma;
- a refusal under a recorded choice: an upstream change that removes a
  recorded equation's name;
- (done 2026-10-30, isabelle-mcp) the Q2 shape.

**Unit tests**, no Isabelle:
- texts 2–5 against INDUCTIVE.md's fences, and the ordinals;
- the store round trip with a record;
- the emission with equations and lemmas, `sorry` and `by aoa`, and under
  the empty set (no `monos` line);
- the mark's eleven ways;
- `failed_obligation` from the report, with `forked` stubbed: a run that
  fails on lemma 1, then a run whose report is errors only; the header
  does not name lemma 1;
- the carry of `monos` and `failed_obligation` across an amend: the
  failure block still names the same lemma on a carried node not yet
  evaluated; an amend renaming a rule, or changing only `kind` or
  `english`, carries the record and the proof.

**Isabelle-backed** (`@pytest.mark.isabelle`), from the probed cases,
in commit 1:
- `myor` by `definition`: its equation in `monos`, no lemma, `valid
  definition` (today's `TAT_Std_K` case goes from refused to accepted);
- `myorf` by `fun`: one lemma `ev_mono_` over two positions,
  `unverified definition, proof not started`;
- two lemmas: `ev_mono_` and `ev_mono_2_`;
- the shapes that ran forever before the fixes, under a pytest timeout:
  `case xs of …` (X6), `pick` (X7), `case n of …` (Y2);
- an overloaded constant: `sup` at a function type (X13) gets a lemma;
  `sup_bool_def` alone kept among `sup`'s 13 entries (T);
- a lambda-form definition refused by the `mono` attribute gets a lemma
  (I); `comp_def` refused, mutual predicates, `case_sum` with two
  positions (X1);
- the two sorted cases; `list_all (h (ev n)) xs`;
- a `for` parameter as head refused (O); a set position refused (S1); an
  equation added and the definition still refused, with step 2's
  messages (C); a head dropped by name (H);
- a polymorphic predicate (J2a): a type variable in the variables'
  types, a partial application;
- a head at two type instances: two lemmas, the texts with
  `` `choose :: <type>` ``;
- a record that no longer works, decided again: an upstream change
  removing a recorded equation's name (`myor` from `definition` to
  `fun`) gives a lemma about `myor`; a lemma whose constant an upstream
  change renamed gives the new record; a failure block naming a lemma
  the new record lacks is not printed;
- text 5 from an ASCII payload (`Monotonicity_Task` reads it with
  `IsaTerm.from_isabelle`);
- the construction opens each lemma before the fork: a scripted run
  over two lemmas, the second seeing the first admitted; a failure on the
  second records its name;
- `construct` on a theory holding only `star` answers "No construction
  job was started."; an `Inductive` with no lemma under `auto_construct:
  true` starts nothing; `Define`'s skip tests still pass;
- a `coinductive` definition that needs a lemma;
- a later evaluation runs the record; an amend changing a rule resets it;
- a scripted AoA agent proves a lemma: `valid definition`, the proof
  check, `by aoa` in the file, following `Define`'s scripted test; a
  refutation, text 3 (M2's false lemma).

**After the locale session's wiring commit** (second commit): a locale
definition gets `myg P ≤ myg Q`, not `myg_def` (P); a constant applied
to a parameter (Q); a parameter as head (R); the Q2 grouping — two
lemmas with different texts 2, 3 and 5; a locale fixing a type variable
at a sort; `Locale`'s `assumes[].name` ending with an underscore refused.
Mutants surviving on the fixed-variable-head branch in commit 1 are
reported as not covered until then.

**Existing tests that change**: `test_define.py` (the pin that
`TAT_Std.thy` registers exactly `Define`'s two tasks; `_check` now the
base's), `test_inductive.py` (the callback's arguments, the calls
counted, the marks, the §8 pins, the §5 pins at 366-402 carrying the
empty set, the `TAT_Std_K` case).

**Mutation checks**, in memory through the pytest plugin, on the new
Python and the new ML logic, failed mutants counted only from the summary
line, mutants that do not load reported apart.

**`TAT_Std.thy`**: if the tests need the session's heap rebuilt for the
new task's registration, I ask the owner for the build command first.

## 8a. The cluster plan (ai-artifacts/CLUSTER_PLAN_2.md, another session)

- **One callback per job** (CLUSTER_PLAN_2.md §1.8, the owner's design):
  a construction list of items in order, stopping at the first failure;
  the report one proof per item or the failed item's index.
  `Inductive`'s construction and check are one call each (§4.1), with
  that report; the list work, its report packer and its Python parser
  exist after `monos`, for the cluster agent's generalisation to take
  over.
- **The generalisation**, approved by the owner on the cluster side
  (2026-10-30, recorded in CLUSTER_PLAN_2.md §1.8): a hook of
  `With_Proof_Obligations` answering the open obligations in order and
  whether an evaluation has gone through; the list, the failed index
  and the stale block in the base; `Define`'s two subclasses gone; a
  class may name its own callback and arguments, as `Inductive` does.
  Told to the cluster agent besides, and agreed by it: the base `_check`
  now asks `owes_proof()` (§4.1), `_unfinished` moves into
  `With_Proof_Obligations` (§3.3), and the no-index rule for
  `failed_obligation` (§4.1). Further base changes of that kind — an
  equivalent one that deletes a `Define`-only override — need no
  confirmation from it, only a record here.
- **The replay** (§1.2–§1.4): every `ready` `Inductive` has `monos`
  recorded (§3.1), so its call is `TAT.Inductive.evaluate` under the
  recorded choice; the decision under `None` is never replayed. A job's
  callback on a servant opens the lemmas from the input slot, which the
  servant holds replayed. `Inductive` joins §1.4's table beside `Define`.
- **To allow for** (PROOF_TEXT_PLAN.md §5): each obligation's goal hash
  recorded at evaluation, per obligation; proofs' store keys by (node,
  obligation). A lemma's stable key is its goal (§4.1), the text its
  goal hash will be taken of when those plans land.
- **Order**: `monos` does not wait (the cluster agent: nothing there is
  scheduled soon). Its jobs subclass today's `Proof_Job`/`Proof_Check`
  and fold into the generalisation when it lands.

## 9. Order and commits

1. The probe (§8): done 2026-10-30, all expectations held.
2. Commit 1: Python, ML, documents, tests, after the code review, on the
   owner's "提交". It touches neither `locale.py`, `TAT_Locale.ML` nor
   `check_identifier`'s keyword.
3. Commit 2, after the locale session's wiring commit: the
   `trailing_underscore` rename, the `assumes[].name` tightening, the
   Locale-context tests (§8), LOCALE.md §4.
4. New files needing the owner's approval to commit: this plan.

## 10. My implementation choices

Choices that keep the design (the owner: "与实现相关的，在不改动设计的前提，你可以
自决"), each reviewed:

1. **No slot per lemma** (§2.3, §3.2; approved, "同意"): the lemmas opened
   again in each job's callback, before the fork, by the function the
   evaluation uses.
2. **The construction's and the check's work over open goals, and its
   report, exported** from `TAT_Proof_Obligation` (§4.1); the AoA task
   built in ML, `Define`'s setup wire unchanged (§4.2).
3. **The lemma at the head's full arity** (§2.2).
4. **What the texts name taken from one contracted term** (§2.2).
5. **`term_text` and `typ_text` in `TAT_Theorem.ML`**, sorts on the
   variables' types (§2.2).
6. **`goal_structure()` without the rules' names** (§3.3).
7. **`Proof_Job._check` asking `owes_proof()`, and `_unfinished` moved
   into `With_Proof_Obligations`** (§3.3, §4.1).
8. **The keyword renamed** `trailing_underscore` (§6, second commit),
   across other sessions' files.
9. **No command string anywhere**: the lemma by
   `TAT_Theorem.statement_transition` (`Specification.theorem_cmd` on its
   parts), the definition by `Inductive.add_inductive_cmd`; Isabelle
   reads the statement's and the rules' term text, as `Theorem` and
   `Inductive` do today; never `run_commands` or outer-syntax parsing.

## 11. The owner's answers

All questions are answered (DECISIONS.md, end of "`monos`"): the empty
set recorded at the first evaluation that goes through; one lemma per
head, type instance and kept variables (measured); lemmas named
`<first predicate>_mono_`, `_mono_2_`, … (O1 (a)); the head with its type
in texts 2, 3 and 5 when two type instances meet; the lemmas between the
`text` line and the command; no compatibility for old stores; the two
exceptions to the reserved underscore; `comp`, `case_list` named as
Isabelle names them; identical texts for lemmas differing only in an
unabsorbed kept variable, a gap (O2); one callback each for the
evaluation, the construction and the check, no slot per lemma; no
command strings.

## 12. Commit 1 as implemented (2026-10-31)

Written in the working tree, not committed; the code review
(`wf_e65a64db-cf4`, review/monos_code/verdict.md) met the acceptance
condition after its author items. What the implementation found that the
plan above did not say, each now settled by the owner (DECISIONS.md, end
of "`monos`"):

1. **The end-to-end refutation (§8) cannot be scripted.** AoA's test
   driver settles a scripted run by what it left unproved and discards
   the session's quit verdict (toplevel.py: `quit_obj = None` on the
   `test` branch), so no scripted case reports `refute`. The test runs a
   false lemma (`myimpf`) under a scripted agent that sees the task and
   proves nothing: the run fails, `failed_obligation` names the lemma,
   the header is text 2. Text 3 is pinned by the unit tests only.
2. **A record that no longer works** — found by the owner's question
   on a run under a record refused while the command as written is
   accepted — is decided again (the owner, 2026-10-31, "确认"; §2.1, §2.3);
   the case then needs no message of its own: step 2 goes through.
3. **Ordinals past the tenth** (§4.3 shows `first`, `second`): `11th`,
   `12th`, `21st`, ….
4. **`Theorem`'s long form shared**: `theorem.py`'s `long_form`, which
   `Theorem.emit` and `Inductive.emit` both call (the rule "reuse, never
   copy").
5. **A new test theory**, `test/TAT_Inductive_Helper.thy`, declaring
   AoA's test driver for the scripted case, as `TAT_Define_Helper.thy`
   does for `Define`'s: a new file, approved for the commit.
6. **The texts follow the session's notation**: in the plugin's session
   `sup P c2 c3` prints `(P ⊔ c2) c3` (the probe on `Main` printed
   `sup`); the text reads back all the same.
7. **The test data**: `Define` makes `myorf a b = (a ∨ b)` by
   `definition` (its shape), so the harness tests write `myorf` and
   `myimpf` by patterns to get `fun`'s unnamed entry and a lemma.
8. **INDEX.md's obligation cell** says "when neither Isabelle's own set
   nor the function's definition equation covers it" (§7 above omitted
   the equation, which opens no obligation; the code review).
9. **A recorded lemma whose constant an upstream change removed** reads
   back with that name as a free variable the context does not fix; the
   admission makes it schematic, so the mono rule's head matches every
   goal and Isabelle's monotonicity proof runs forever (measured: the
   test row hung). The opening function opens a lemma as `Theorem`
   opens its statement (`TAT_Theorem.open_goal`), whose
   undeclared-variable check refuses it, so the record no longer works
   and is decided again.
10. **A lemma known by its goal** (the re-review `wf_ce3b017c-9b3`): a
   record decided again renumbers the lemmas, so a name may then belong
   to another lemma. `failed_obligation`, the product's keys and the
   check's lookup go by `Mono_Lemma.goal()` — its variables with their
   types and its statement —, so a renumbered lemma keeps its failure
   block and its proof, and a changed or new one has neither (the owner:
   "具体实现上的，在不改变设计的前提下，你可以自决").

Mutation checks: ai-artifacts/probes/monos/mutations/ (not committed).
