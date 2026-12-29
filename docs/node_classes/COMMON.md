# What the classes of `Isabelle_Std` share

Status: proposed 2026-10-10, revised after the first review, committed
2026-10-13 (e3eadf3); revised 2026-10-14 with the `Typedef` design
(TYPEDEF.md; ai-artifacts/review/TYPEDEF_REVIEW.md); revised 2026-10-16
with the `LiftDefinition` design (LIFT_DEFINITION.md): §3's rule for a
goal with no subgoal; revised 2026-10-17 with the `QuotientType` design
(QUOTIENT_TYPE.md; ai-artifacts/review/quotient_type/QUOTIENT_TYPE_REVIEW.md):
§6, and §4's helpers for type parameters without a sort, a pair of
function names and a type's head, implemented 2026-10-18 with that
class, and §4's check of a type parameter declared and not used;
revised 2026-10-21 with the `Locale` design (LOCALE.md): §1's `Locale`
entries, §2's writer of an `english` in a cartouche, §4's statement
reader, `LOCALE_INSTANCE_DEFS` with `check_dotted_name`,
`VARIABLE_WITH_SYNTAX_DEFS` with `TAT_Mixfix.arm_of`, the arm
`NoSyntax`, §5's clauses on
the dotted names and `Define`'s constants' names and its one-home
sentence; not implemented; revised 2026-10-24 with the `Inductive`
design (INDUCTIVE.md): §1's `Inductive` entry; §4's `CONSTANT_DEFS`
moved from `Define`, with `constants_of`, `VARIABLE_DEFS`,
`variables_of` and `check_variables` taken out of statement.py's
statement, and the
`VariableWithSyntax` paragraph's sharers; §5's constants' names and its
recorded-choice bullet; `variables_of` and `check_variables`
implemented 2026-10-25 with the field check
(ai-artifacts/PLACEMENT_RULES_PLAN.md §5), the rest implemented
2026-10-28 with that class;
revised 2026-10-25 with the prose translator (COMPILATION.md §3): §2's
`english` written through `latex_of`, §4's writers taking `write`, §5's
text the file carries; revised 2026-10-28 with the unused-variable check
(ai-artifacts/UNUSED_TERM_VARIABLE_PLAN.md): §3's `open_goal`, §4's check
and its sentence, and the type-parameter sentence ending "but it is not
used"; implemented the same day for `Theorem` and `Inductive`, `Locale`'s
part not implemented; revised 2026-10-31 with `Inductive`'s `monos`
(INDUCTIVE.md §6, §7; ai-artifacts/MONOS_PLAN.md): §3's `Inductive` among
the classes that define, `_check()` and `_unfinished` by `owes_proof()`,
the construction and check loops `TAT_Proof_Obligation` exports, the
setup holding a built task; §5's reserved trailing underscore and
`monos` among the recorded choices, decided again when it no longer
works; implemented the same day, `Locale`'s part not implemented;
revised 2026-12-14 with the `Concept` design (CONCEPT.md), which takes
`Locale`'s place: §1's entries, §2's formal comment of an axiom, §4's
`LocaleInstance`, `VariableWithSyntax`, the arm `NoSyntax` and
`TAT_Mixfix.arm_of` gone.

The plugin `Isabelle_Std` (MODULE_STRUCTURE §4.5) carries the node
classes of Isabelle's standard commands (INDEX.md). What they share is
this document's: where each class stands, with `Type_Definition`, the
marker of the four type-defining classes (§1), the `english` field and
its `text` line (§2), the base of the classes whose command opens a
proof obligation (§3), the `$defs` several classes merge, the
configuration option `typedef_overloaded`, which `TAT_Std.TAT_Std` sets
for every theory of a forest, and `Defining_Constants`, the base of the
classes whose command defines constants, which shows their subscript
syntax (§4), the conventions their schemas and
sentences follow (§5), and `Lifting_Block`, the base of the blocks
inside which a Lifting setup is open, with `Lifting_Closing` on it, the
block whose ending closes the setup, its hook and its sentences (§6). Its Python half is
`isabelle_theory_agent/std/common.py`, its ML halves
`Isabelle_Std/ML/TAT_Proof_Obligation.ML` (§3), `TAT_Mixfix.ML`,
`TAT_Subscript_Syntax.ML` and `TAT_Parent.ML` (§4), and `TAT_Lifting_Closing.ML` (§6). What
a class makes of it is that class's own document's.

## 1. Where a class stands

Every class of the plugin stands inside a theory, which it reads as
`enclosing(Theory)`. Between a node and its theory may lie only nodes of
the classes in its row's second cell — each name standing for that class
and every class deriving from it:

| class | may stand under, inside its theory |
| --- | --- |
| `Theorem`, `Define`, `Inductive` | `Section`, `Typedef`, `QuotientType`, `LiftingContext`, `Concept_Block` |
| `LiftDefinition`, `LiftingContext` | `Section`, `Typedef`, `QuotientType`, `LiftingContext` |
| `Datatype`, `Record` | `Section`, `Concept_Block` |
| `Typedef`, `QuotientType` | `Section` |
| `Concept`, `ConceptContext`, `ConceptFamily` | `Section` |
| `ConceptInstance` | `Section`, `Typedef`, `QuotientType`, `Concept_Block` |
| `Section`, `Text` | `StdBlock` |

`Concept_Block` is the base of `Concept` and `ConceptContext`, the
blocks of a concept or a concept instance (CONCEPT.md).

Any other place is refused by the placement check, at evaluation
(PLUGIN_SYSTEM §2): the framework asks, for the node and each ancestor
in its tree, outermost first, the ancestor's `cannot_hold` and the
node's `cannot_stand_under`, and the first remedy answered follows the
head. The answers, each in the class that gives it, with its remedy's
home:

- `Lifting_Block`'s `cannot_hold` (§6) refuses a `Type_Definition` at
  any depth with `Move it out.`. `Type_Definition` is a class with no
  members marking the four type-defining classes: `Datatype` and `Record`
  list it among their bases, and `Lifting_Closing` does (§6), so `Typedef`
  and `QuotientType` inherit it.
- `Lifting_Closing`'s `cannot_hold` (§6), after `Lifting_Block`'s answer,
  refuses every descendant with §6's sentence while its
  `refuses_children()` is true.
- `Concept_Block`'s `cannot_stand_under` (CONCEPT.md §6) refuses every
  ancestor but the theory and a `Section` with `Move it out.`;
  `ConceptFamily`'s answers the same (CONCEPT_INSTANCE.md §9).
- `ConceptInstance`'s `cannot_stand_under` (CONCEPT_INSTANCE.md §6)
  refuses a `LiftingContext` at any depth with `Move it out.`.
- `Concept_Block`'s `cannot_hold` (CONCEPT.md §6) refuses a `Typedef`, a
  `QuotientType`, a `LiftingContext` and a `LiftDefinition` at any depth
  with `Move it out.`.
- `ConceptContext`'s `cannot_hold` (CONCEPT_CONTEXT.md §6), after
  `Concept_Block`'s answer, refuses a `ConceptInstance` at any depth in
  an instance's context, with CONCEPT_CONTEXT.md §6's remedy.
- `Section`'s `cannot_hold` (SECTION_AND_TEXT.md §6) refuses a heading of
  the same or a higher level than its own at any depth, with
  SECTION_AND_TEXT.md §6's remedy.

`Move it out.` is one constant of common.py, `MOVE_IT_OUT`, whose home
is here, pinned by the plugin's test (§5):

```
Move it out.
```

The plugin's test holds the classes' answers to the table.

## 2. `english` and the `text` line

Every class carries an authored `english`, `str`, required — what it
declares, in a sentence — except `Section` and `Text`, whose own
command is already the document's text; any other class that carries
none says so in its own document, with the reason. `Theorem`'s is
inside its `Statement` (THEOREM.md §2); every other class's is a
field of its construct, its description in the class's own document
(`Datatype`'s, DATATYPE.md §3), saying it is in English as every prose
field's does (PLUGIN_SYSTEM §2).

`gen` normalises it as it does Isabelle text: newlines become spaces
and runs of whitespace one space. Emission writes it as a `text`
command before the class's own command, through `text_line(english,
lead=None)` of `common.py`: `text` before the `english` written by
`english_cartouche(english, lead=None)` of `common.py` — the lead
before it when there is one, a word and the names it names, each in a
cartouche, and the `english` through `latex_of`, a period after the
translation when the authored text ends without `.`, `!` or `?`
(COMPILATION.md §3). A class may put a lead before it: `Theorem` writes
the kind capitalised and the name, `Lemma ‹rev_length›.` (THEOREM.md
§5); `Datatype` writes none (DATATYPE.md §5).
A concept's axiom carries its statement's `english` as a formal
comment, `―` before `english_cartouche`'s text (CONCEPT.md §5).
Evaluation never runs the `text` command. Under
`recall` a class prints `english` at the depths its own table names
(PRINT.md §3).

## 3. `Proof_Obligation`

`Proof_Obligation` serves a class one command of which opens exactly one
goal, which is admitted, the class's `after_admission` step following
the admission in the same operation into the resulting slot (`Typedef`'s
runs `setup_lifting` as its recorded `lifting` says, TYPEDEF.md §6;
`Theorem`'s gives the hint of THEOREM.md §6; `LiftDefinition`'s is the
identity). That operation is
the class's `job_operation`, the operation that writes what the node's
jobs read (CONSTRUCT_INTERACTION §3.1), in two shapes: a `Leaf`'s one
operation, which `Proof_Obligation` itself sets, and
a `StdBlock`'s beginning, through the subclass
`Beginning_Proof_Obligation`, which sets it, so that the
node's jobs depend on the beginning alone. A class of either shape whose
command opens a proof obligation (INDEX.md) derives from the class that
sets its `job_operation`, before its framework base — `class
Theorem(Proof_Obligation, Leaf)`, `class
QuotientType(Beginning_Proof_Obligation, Lifting_Closing)`,
`Lifting_Closing` being the plugin's `StdBlock` (§6) — and takes its
goal's two hooks from that class: `_opr_call` and `_opr_answer` from
`Proof_Obligation`, `_beginning_opr_call` and `_beginning_opr_answer`
from `Beginning_Proof_Obligation`, each `final`, the calls answering
`_goal_call` and the answers `_goal_answer` (the evaluation, below); the plugin's test over every registered class
pins the rule, and the loader refuses `Proof_Obligation` bare on a
block, `None` being no operation of a block, as it refuses
`Beginning_Proof_Obligation` on a leaf (PLUGIN_SYSTEM §5).
`Proof_Obligation` derives from `With_Proof_Obligations`, the base of
every class whose commands open proof obligations — `Define`'s open up
to two, on two commands (DEFINE.md); `Inductive`'s one per lemma among
the monotonicity facts its evaluation supplies (INDUCTIVE.md);
`ConceptInstance`'s the equalities of the values assigned to one component
and the axioms, on two commands (CONCEPT_INSTANCE.md) —, which
holds the two job classes (the jobs, below) and what the
proofs' standing decides for every such class: the mark's three words
and `mark` (the mark, below), `proof_text()` (the emission, below),
`_carries_job_from` (the amend, below), `owes_proof()` — whether an
obligation is open — and `_unfinished`, the
framework's (CONSTRUCT_INTERACTION §3.1) when the node owes a proof and
`None` otherwise; it derives from `Node`, so that its abstract methods,
`goal_structure()`, `message()`, `open_obligations()`,
`construct_call()` and `check_call()`, are enforced. `Theorem` and
`LiftDefinition` derive from `Proof_Obligation`
(THEOREM.md, LIFT_DEFINITION.md), `Typedef` and
`QuotientType` from `Beginning_Proof_Obligation` (TYPEDEF.md,
QUOTIENT_TYPE.md); `Instantiation`, whose goal
opens on a `StdBlock`'s ending, decides in its own document how it
discharges its own, and extends `Proof_Obligation` then, if it uses it,
with a subclass whose goal opens on the ending.

**A goal with no subgoal.** A command may open its goal with no subgoal
— `lift_definition`'s when Isabelle proves the respectfulness by itself
(LIFT_DEFINITION.md §6), the axioms of a concept instance when Isabelle
sees by itself that they hold (CONCEPT_INSTANCE.md §6),
`interpretation`'s, `global_interpretation`'s and `sublocale`'s of a
locale with no assumption. Such a goal is owed no proof, in every class.
The evaluation admits it like any other, the half of `sorry` passing on
it and leaving no `skip_proof` oracle, and answers no hash for it;
`open_obligations()` leaves it out. A node with no other obligation owes
nothing: `construct` skips it, its line is that of a node whose proofs
stand (the mark, below), and its file closes the goal with `.`, which
needs no record in the theory's store.

The tree holds no proof (ARCHITECTURE §2.1): every evaluation admits
the goal; the construction job, the proof construction, finds the
proof, which the evaluation job, the proof check, replays in the
current context, and which a compile writes into the theory's store,
the file naming it by `stored_proof` (the emission, below). What
`Proof_Obligation` holds, and a class leaves to it:

**The product.** `proof` is the construction job's outcome
(CONSTRUCT_INTERACTION §3.1): `NOT_STARTED`, `RUNNING`,
`SUCCEEDED(product)` or `FAILED(message, kind)`, `product` being the proof:
the method text AoA answers, such as `(simp add: …)` or
`aoa_replay "…"`, with the two times of its
replay — the thread's
CPU time and the wall time, in milliseconds, as AoA records them beside
a proof, in the standard-machine form its store holds — which the proof
check derives its limits from; it is stored. The proof check's outcome
— `RUNNING`, `PASSED`, `FAILED` — is read through the framework's
`check_outcome()`: `RUNNING` while a running proof check is on the
node, the stored check otherwise, which is cleared when the stored
status of an operation the node's jobs depend on leaves `ready`, when a
proof construction starts, when another check takes its place, or when
the class's evaluation records obligations other than the stored ones,
and by nothing else (CONSTRUCT_INTERACTION §3.3, ARCHITECTURE §4.1).
The last is `With_Proof_Obligations`'s, for every class: the open
obligations an evaluation leaves — their keys and their goals' hashes,
in command order — are compared with the stored ones, and a check made
for other obligations answers for none of them. Within one conversation
the first cause has already cleared the check before an evaluation
runs, so the last acts only on a loaded node's first evaluation: after a
change outside the forest, or on a node stored with no hashes. The
mark, `_check()`, `proof_text()` and the failure block read it there.

**The goals' hashes.** `goal_hashes` holds the hash of each open
obligation's goal, in `open_obligations()` order, recorded by the
evaluation that records the obligations: empty where no proof is owed,
None before any evaluation.
The hash is the one the method `stored_proof` computes in a build, the
hex of `Hasher.all_goals` (`TAT_Proof_Obligation.goal_hash`), taken of
the goal where the evaluation admits it: `Proof_Obligation`'s
evaluation answers it beside what the two steps yielded (below), `Define`'s,
`Inductive`'s and `ConceptInstance`'s with their records (DEFINE.md §6,
INDUCTIVE.md §6, CONCEPT_INSTANCE.md §6). Each
records it through `_record_goal_hashes`, which makes the comparison
above. `With_Proof_Obligations` stores it around the class's own
fields, its `to_store` and `from_store` final and wrapping the class's
`_fields_to_store` and `_fields_from_store`; a node stored before the
field reads None.

**The slot.** `goal_state`, a state slot beside the node's own
(ARCHITECTURE §3.1, MODULE_STRUCTURE §4.1), holds the `Toplevel.state`
in which the goal stands open and no proof step has been taken. It
holds a state exactly while `job_operation_status()` is `ready`.
`Proof_Obligation` mints it in its constructor, so a loaded node's is
empty, like its `state`; appends it in `_states_inside()`, so that it is
deleted with the node; and names it in `_slots_written_by` for
`job_operation`, so that the framework releases it with that
operation's resulting slot when the operation goes from written to
unwritten (MODULE_STRUCTURE §4.1). Only the evaluation writes it, and
empties it itself when a run fails: the framework releases it only when
the operation goes from written to unwritten, which a failed run, a
leaf's or a beginning's, is not.

**The evaluation.** `Proof_Obligation`'s `_goal_call`, `final`, which the
call hook of the class that sets `job_operation` answers, is a call of
the class's own callback, named
by its class attribute `evaluation_callback` — `TAT.Theorem.evaluate`
for `Theorem` — with `job_operation`'s input slot, `goal_state`, its
resulting slot (`operation_slots`, MODULE_STRUCTURE §4.1) and the
class's message, the result of
its `message()`: a public, synchronous hook returning its fields as
structure, each `IsaTerm` as its `ascii`, with `goal_structure()` as
its goal part (the amend, below). On the ML side the class gives two
steps, each a function of the message:

- `open_goal : Toplevel.state -> (Toplevel.state * 'a) answer`
  (`TAT_Framework.answer`, MODULE_STRUCTURE §2.4), from the input state
  to the state with the goal open together with what the class records,
  or to the refusal with at least one message when the command, or a
  check the class makes on the open goal, refuses the input;
- `after_admission : Toplevel.state -> (Toplevel.state * 'b) answer`,
  from the state with the goal admitted to the state after the class's
  commands that follow the admission, together with what it records, or
  to the refusal with at least one message when one of those commands
  refuses; the identity, `Accepted` with the state it was given and
  `()`, for a class with nothing to do after the admission.

Every transition of a step runs through `apply_transition`
(MODULE_STRUCTURE §2.4), which answers `Refused` with Isabelle's
messages when it refuses; a proper interrupt, and a `Bug` from the step's own code,
propagate — the interrupt as far as the operation, which answers it
as the refusal `Interrupt` (MODULE_STRUCTURE §2.5). `TAT_Proof_Obligation` builds the class's evaluation
callback from the callback's name, the message's unpacker, the two
steps and the packer of what they yield, and the class registers
through the builder, `register`. Beside it the structure exports the
admission, `admit : Toplevel.state -> Toplevel.state answer`,
`apply_transition` of the half of `sorry` below, which the callback
applies and a step may try on a state of its own (`LiftDefinition`'s
trial, LIFT_DEFINITION.md §6), and `decide`, what a command runs with,
decided on a probe: the command run with the probe's value, `needed` — a
question of the probe's state, the class's — asked of it; where it
answers the probe's value the probe's state is kept, otherwise the
command runs again with the answer; it yields the state and the value, a
refusal anywhere the answer. A value given beforehand, as §5's recorded
choice, is the probe's. `LiftDefinition` decides its `(code_dt)` through it
(LIFT_DEFINITION.md §6), `Theorem` its attributes (THEOREM.md §6). The body,
`evaluate`, is private to it,
so the steps cannot touch a slot and every class answers one shape. The
callback's arguments are the input slot and the resulting slot of the
operation the goal opens on, with `goal_state` between them, and the
message; its `on_interrupt` is `Reraise`, its `timeout`
`NONE`. It runs `open_goal` under `operation'` (MODULE_STRUCTURE §2.5)
into `goal_state`; then, as one operation into the resulting slot, the
half of `sorry` that ends a toplevel goal — `Toplevel.end_proof
Proof.global_skip_proof` — and `after_admission`; a failure anywhere
empties `goal_state`, and the resulting slot is written only when
everything passed. The answer is `Refused` with the messages or
`Accepted (hash, (a, b))`, packed by `TAT_Framework.pack_answer` — on
the wire `[[msgs], nil]` or `[[], [hash, [a, b]]]`: the messages, and
when there are none the goal's hash, taken once `open_goal` has opened
it, nil for a goal with no subgoal, and the pair of what the two steps yielded. `_goal_answer` returns
`CannotEvaluate(messages)` when there are messages — the operation is
an obstacle — and otherwise records the hash and returns
`Ready(self.record_from_evaluation(what))`.
`record_from_evaluation(what)`, a member beside `evaluation_callback`
and `message()`, records what the two steps yielded and answers the
tuple of `IsaTerm` messages the `Ready` carries; the default records
nothing and answers `()`; `Typedef`'s sets `lifting` and answers its
notice exactly when it sets it to false (TYPEDEF.md §6). `Theorem`'s
`open_goal` is the `lemma` transition with the fact's attributes, the
undeclared-variable check and the unused-variable check (§4), yielding
the attributes decided, a notice and the messages on what no structure
reads; its `after_admission` a hint, and its `record_from_evaluation`
records the attributes and answers those messages, the notice and the
hint (THEOREM.md §6).

**The jobs.** `Proof_Job` and `Proof_Check` are
`With_Proof_Obligations`'s `construction_job_class` and
`evaluation_job_class`, and every such class uses them. A job is one
callback call for all the goals the node owes. The class says what they
are:

- `open_obligations()` — the obligations the last evaluation left open,
  in command order, each its key, by which the product holds its proof
  and `failed_obligation` names it; `None` while no evaluation has gone
  through. `Proof_Obligation` answers its one goal, which has no key,
  until an evaluation finds it without a subgoal.
- `construct_call()` — the construction callback and its arguments, to
  which the job adds the experience switches. `Proof_Obligation` and
  `Define` name `TAT.Proof_Obligation.construct`, whose argument is a list,
  each goal's slot with its setup: the task, the goal hint, the tactic
  whitelist and whether the goal is kept as it stands, empty for a
  `Proof_Obligation` (DEFINE.md §7).
- `check_call(proofs)` — the check callback and its arguments, the goals'
  stored proofs among them; `Proof_Obligation` and `Define` name
  `TAT.Proof_Obligation.check`.

`Inductive` names callbacks of its own, which open its goals from the
input slot before the fork (INDUCTIVE.md §7), and `ConceptInstance`
callbacks of its own, which take its goals from its two slots
(CONCEPT_INSTANCE.md §7). All six callbacks fork one
of the two loops of `TAT_Proof_Obligation`: the construction
loop, each goal's construction in turn under its setup, stopping at the
first goal it does not prove, its report one proof per goal in order or
the failed goal's index with the give-up or the error, which
`constructions_from_wire` reads;
and the check loop, every goal's stored proof replayed in order, a goal
without one failing it. The ML setup holds a built AoA task: the
Python side sends a task's name and payload, or none for AoA's `usual`,
and `TAT_Proof_Obligation` builds it as it unpacks the setup. Every
construction also takes the conversation's experience switches, reading
and saving formalization experiences (CONFIGURATION.md), a required
argument of `construction` and of the construction loop apart from the
setup: every construct callback receives the pair, which `Proof_Job`'s
`_switches` reads from the configuration, and a switch off puts AoA's
`AoA_enable_read_memory` or `AoA_enable_write_memory` off for the call,
one on leaving the option as the theory declares it.

`Proof_Job`: `title()` is `proof construction`, `title(plural=True)`
`proof constructions`; `compulsory` is true, so the node is finished
only when `proof` is `SUCCEEDED` and the proof check `PASSED`
(ARCHITECTURE §3.2, the framework's `_unfinished`). Its `_run` makes the
construction call, with the switches and the id of the run's fork
(CONSTRUCT_INTERACTION §3.2), and waits for the report. The
callback takes each slot's `Proof.state` (`Toplevel.proof_of`), its
context and goal (`Proof.goal`), and forks the loop through the
framework's `fork_job` (MODULE_STRUCTURE §2.4). A goal's construction is
one call of AoA's `hammer_or_AoA'`
(`contrib/Isa-Mini/Agent/agent_server.ML`) on them, Sledgehammer and
then the AoA agent, with `read_store` and `write_store` off: it looks the
goal up in no proof store and writes the proof it finds into none, nor
does anything inside the call, AoA running its agent with
auto_sledgehammer's `enable_proof_store` off; the
driver and the budget are what Isabelle's configuration gives AoA (`AoA_driver`,
Minilang's default budget), TAT setting neither. The report brings the
construction: the proof — the method text and its two times in the
store's standard-machine form (the product above), which
`hammer_or_AoA'`, the entry beside `hammer_or_AoA`, returns beside the
text —, or the agent's give-up: AoA's reason, `refute`, `surrender`,
`resource_exhausted`, `resource_unavailable` or `technical_failure`,
and the message the failure block prints under its header — for a
refutation or a surrender the agent's own words, AoA's `detail`; for
the other three the `aoa` method's rendering, AoA's `give_up_message`:
the banner over the `detail`, the banner alone when the `detail` is
empty. A give-up
settles the run `FAILED` with the message and the reason as the
failure's kind (CONSTRUCT_INTERACTION §3.1); the engine's own failure
settles it `FAILED` with no kind, its message the error the `aoa` method
renders it as. Either way the node records the key of the goal the run
failed on, `failed_obligation`, for the sentences below. An interrupt and
a breakdown are the report's errors, which name no goal: `FAILED` with no
kind, and `failed_obligation` is `None`, as it is after a success. The
proofs found before the failure are not kept: the next run proves them
again. A run waiting
for its turn under the framework's bound on runs (CONSTRUCT_INTERACTION
§3.2) is `RUNNING`, and shows as any running one, `proving`. AoA's Python half, the remote
procedure `IsaMini.AoA`, is served by TAT's own process — the plugin's
package imports it —, so a question the search asks reaches the job
through the process's job table (CONSTRUCT_INTERACTION §3.3); the
questions themselves — AoA's `request` as a question to the owner, what
it asks and what the answer does, and AoA being told it runs under TAT
— are the AoA round's remainder (CONSTRUCT_INTERACTION §10). On success
the run attaches `Proof_Check.passed(node)` to the node and returns
`SUCCEEDED` with the product — the proof of a `Proof_Obligation`'s one
goal, else each obligation's proof under its key —: a run that reaches its end saw no context
change (the default `_on_context_change` below), so the proof AoA
verified holds in the current context and the node is `proven` from
the run's settlement on. `_check()` answers whether a proof can be
constructed on the node as it stands — the framework's `can_start()`
having answered false while `job_operation_status()` is not `ready`
(CONSTRUCT_INTERACTION §3.2); a node
answered false for is skipped by `construct` and by automatic
construction, with no sentence of its own:

| the node | `_check()` |
| --- | --- |
| owes no proof — `owes_proof()` false | false: nothing to prove |
| no proof — `NOT_STARTED` or `FAILED` | true |
| `SUCCEEDED`, the proof check `PASSED` | false: it is proven |
| `SUCCEEDED`, no proof check yet or one `RUNNING` | false: the proof is checked first |
| `SUCCEEDED`, the proof check `FAILED` | true |

`_on_context_change` is the default: the job is cancelled with
`CONTEXT_CHANGED` whenever the walk writes the status of an operation
the node's jobs depend on while it runs — leaving `ready`, or rewriting
it on a rerun; a block's ending, written after a child edit, is no such
operation when the goal opens on the beginning. Overriding it to
continue on the new context and repair the stored proof is the AoA
round's (OPEN_QUESTIONS §2). Its sentences read the same for every
class (the rest are the framework's defaults from `title`):

| situation | |
| --- | --- |
| `finished_notification`, success | `` `theory_X.lemma_P` is proven. `` |
| `finished_notification`, failure | `` No proof of `theory_X.lemma_P` was found: `` + the message; with an assertion, `Failed to prove that <assertion>:` + the message; a refutation, with a refutation sentence, `<refutation sentence>:` + the message |
| `failure_header` | `No proof was found:`; with an assertion, `Failed to prove that <assertion>:`; a refutation, with a refutation sentence, `<refutation sentence>:` |
| `short_construct_line` | ``Call `construct` to prove.`` — the line telling the agent to call `construct` once it has seen the framework's full sentence for the node's class (PRINT.md §2) |

The failure block stands only while the failure is still owed:
`failure_header` is `None`, and nothing is printed, once an evaluation has
gone through under which the obligation the block names is not open — or,
for a failure naming none, under which none is. The line's mark still
reads `failed to prove` while an obligation is open, and the block returns
with the next failed run.

The assertion is the hook `failed_assertion(shown_id)` of
`With_Proof_Obligations` — what the construction was to prove, the node
named by its shown id —, `None` by default, which leaves the two failure
sentences in their first form. The refutation sentence is the hook
`refutation_sentence(shown_id)` — what may fail, read when the
failure's kind is `refute` —, `None` by default, which leaves a
refutation's sentences those of any failure. `Theorem` names no
assertion, and its refutation sentence is `` `theory_X.lemma_P` may
not hold `` (THEOREM.md §7); the classes that define name both, but for
`ConceptInstance`: `Define`
for the failed obligation (DEFINE.md §7), `Inductive` for the failed
lemma's monotonicity (INDUCTIVE.md §7), `Typedef` for its set
(TYPEDEF.md §7), `QuotientType` for its relation (QUOTIENT_TYPE.md §7),
`LiftDefinition` for its term (LIFT_DEFINITION.md §7).
`ConceptInstance` names no assertion, has a refutation sentence, and
writes a `failure_header` of its own: of an equality, what assigned the
two values; otherwise the instance's name in place of the node's
(CONCEPT_INSTANCE.md §7).

`Proof_Check`: `title()` is `proof check`, `title(plural=True)` `proof
checks`. `make` is the default; `_start` makes the check call, with the
proof the product holds for each open obligation, or none where it lacks
one, and the job's `id`, once the framework has put the job
on the node (CONSTRUCT_INTERACTION §3.3). Its work, the Future task the
callback forks, is the check loop: each goal is `Proof.goal` of the
`Proof.state` its slot holds
— the goal the construction worked on; no Toplevel transition — and its
proof, the text with its times, is replayed on it by
auto_sledgehammer's `Phi_Sledgehammer_Solver.replay_record`, the replay
AoA and the method `stored_proof` use: it derives the replay limits
from the times (`Phi_Proof_Store.replay_limits`) and evaluates the text
as a method on every subgoal (`Phi_Sledgehammer_Solver.eval_prf_str`),
in a concept cache table of its own. TAT writes no limit
of its own, and the check reads no proof store. A
proof of the form `aoa_replay "<b64>"` is itself a method that
re-runs the recorded Minilang commands; one Sledgehammer found is a
plain method text such as `metis …`. A theorem out of every goal is
`PASSED`, the theorems discarded. A goal without one — no proof stored for
it, the method failing, subgoals
left, a limit exceeded — is `FAILED` with an empty message: the replay
reports a class of failure and no text, and the agent can only have
the proof constructed again; the callback reports it as one empty
error. A check that breaks down in every run is `FAILED` with the
breakdown's message (MODULE_STRUCTURE §2.5). Nothing in the work applies a Toplevel transition or forks a
proof, so it never enters Isabelle's execution table
(CONSTRUCT_INTERACTION §3.3). `_finished` is the default. The class
method `passed(node)` builds an instance with `outcome = PASSED` without
running, for `Proof_Job`. Its sentences: with an empty message the
failure block is the header alone, its colon a period; the
notification tells what to do next, and names several nodes in one
sentence or one list (CONSTRUCT_INTERACTION §3.4, §6):

```
The proof no longer holds.
The proof of `theory_X.lemma_P` no longer holds. Call `construct` to prove it again.
The proof of `theory_X.lemma_P`, of `theory_X.lemma_Q` and of `theory_X.lemma_R` no longer holds. Call `construct` to prove them again.
The following proofs no longer hold; call `construct` to prove them again:
  - theory_X.lemma_P
  - theory_X.lemma_Q
  - theory_X.lemma_R
  - theory_Y.lemma_S
```

For the nodes under automatic construction the failure starts the
proof construction at once (CONSTRUCT_INTERACTION §3.3), and the
notification says so in place of the instruction:

```
The proof of `theory_X.lemma_C` no longer holds, so its proof construction was started automatically; call `check_construct` before you exit.
The proof of `theory_X.lemma_C`, of `theory_X.lemma_G` and of `theory_X.lemma_K` no longer holds, so their proof constructions were started automatically; call `check_construct` before you exit.
The following proofs no longer hold, so their proof constructions were started automatically; call `check_construct` before you exit:
  - theory_X.lemma_C
  - theory_X.lemma_G
  - theory_X.lemma_K
  - theory_X.lemma_M
```

**The amend.** `goal_structure()`, abstract on `Proof_Obligation` —
which derives from `Node`, so that the abstraction is enforced and a
class that leaves it out fails at its first instantiation — is the
class's: the fields that decide the goal — its term, the assumptions
of the context it stands in, and the names that bind a fact a stored
proof may cite (THEOREM.md §4's criterion) — `english` aside, as the
structure sent to Isabelle —
`message()` carries it as its goal part, so what an amend compares is
what Isabelle receives —, a value compared with `==`, read from the
node's own authored fields alone. It holds every field that determines the
goal and no other: one more costs a proof construction whenever that
field changes; one less carries a proof onto a goal it was not found
for, which the proof check refuses unless its replay happens to pass.
The framework's question
`_carries_job_from(old)` — asked by an amend's commit of a replacement
of the replaced node's own class, before anything moves, and answered
true to have the old job's image copied, the replay times with it
(CONSTRUCT_INTERACTION §3.1; MODULE_STRUCTURE §4.1, §4.2) —
`With_Proof_Obligations` answers with `old.goal_structure() ==
self.goal_structure()`; a class may override the answer, saying in its
own document why its goal is not decided by those fields alone. No
class's `gen` reads the replaced node for it; `Define`'s reads it for
`failed_obligation`, which goes with the outcome, under the same
question (DEFINE.md §7), `Inductive`'s for `failed_obligation` and
`monos` (INDUCTIVE.md §4), `ConceptInstance`'s for `full_name`,
`equalities` and `failed_obligation` (CONCEPT_INSTANCE.md §4). `Theorem`'s is its
statement, names included (THEOREM.md §4); `Typedef`'s is
`type_parameters` and `set` (TYPEDEF.md §4); `LiftDefinition`'s is
`type` and `is` (LIFT_DEFINITION.md §4).

**The mark.** `With_Proof_Obligations` overrides `mark` with two slots,
`(<status>, <proof>)`; the framework's `complete` never appears on the
line. The first slot is the class's word for `job_operation_status()`
(CONSTRUCT_INTERACTION §3.1), its class attributes `valid_word` and
`invalid_word` — `valid statement` and `invalid statement` for
`Theorem`, `valid definition` and `invalid definition` for a class that
defines (below), `valid instance` and `invalid instance` for
`ConceptInstance` — and `not evaluated`. The second, from `proof` and
the proof check:

| `proof` | proof check | word |
| --- | --- | --- |
| `NOT_STARTED` | | `proof not started` |
| `RUNNING` | | `proving` |
| `FAILED` | | `failed to prove` |
| `SUCCEEDED` | none | `unchecked proof` |
| `SUCCEEDED` | `RUNNING` | `proof checking` |
| `SUCCEEDED` | `PASSED` | `proven` |
| `SUCCEEDED` | `FAILED` | `bad proof` |

Under the invalid word the proof slot is left out. Under `not
evaluated` a stored proof is left out and the other two words written.
A running proof check exists only under `ready` — a stored check
survives under `not evaluated`, where the proof slot is left out — and a
running proof construction only there too, so `Theorem`'s line reads
one of eleven ways, plus the tags of CONSTRUCT_INTERACTION §6
(THEOREM.md §7).

A class that defines — `Typedef`, `LiftDefinition`, `QuotientType`,
`Define`, `Inductive`, `ConceptInstance` — sets a third word,
`unverified_word`, `unverified definition`, or `unverified instance`:
its definition is valid only once its obligation is discharged, so under
`ready` the first slot is `valid_word` alone, the proof slot left out,
when the node owes no proof — its `owes_proof()` false, `Define`'s with
no open obligation (DEFINE.md §7), `Inductive`'s with no lemma in its
`monos` (INDUCTIVE.md §7), any class's whose goal has no subgoal, or `proof` `SUCCEEDED` and the proof check
`PASSED` — and `unverified_word` with the proof slot's word while it
does; `proven` never stands on such a line, `valid definition` saying
it. Such a line reads one of eleven ways too, listed in the class's
document. While it reads `unverified_word`, the class's `owing_line()` —
the framework's hook, `None` on `Node` and so on `Theorem`; printed
under the line after the fields and the messages, before the jobs'
blocks, wherever the node is detailed (PRINT.md §2) — names what the
node owes, in the sentence the class's document gives: `Define`'s `The
definition is unverified until termination is proven.` (DEFINE.md §7).

**The emission.** `proof_text(out, obligation)` is the terminal proof
the class writes after its command for an obligation, `out` the
tree's `Tree_Output` (COMPILATION.md §3): `.` for one that is not open,
its goal having no subgoal; while `proof` is `SUCCEEDED`
and the proof check's stored outcome is `PASSED`, the obligation's
proof named by its key, `sorry` otherwise — an unchecked proof is
written as `sorry`. The keys are the tree's, `out.data(Proof_Keys)`,
each given as the file's text reaches its proof: a proof under its
goal's hash that no other proof of the file took, or that the same
proof text took, is written `by stored_proof`, its key the hash; a
proof whose hash another proof took, or whose node records no hash, is
written `by (stored_proof ID<N>)`, N counted from 1 in the file's
order, so a forest compiles to the same keys every time. `Proof_Keys`
records each key once, with its proof, the text and its two times, and
its `emit_auxiliary` appends the records, in the file's order, to the
theory's store, `<short name>.proof-store` beside the file, through the
compile callback `TAT.Proof_Obligation.append_proof` — auto_sledgehammer's
`Phi_Proof_Store.append_store_file`, the key as the record's id; a
failed write ends the compile (COMPILATION.md §3, §5). So the file and
its store come from one object. A build of the file runs
`stored_proof`, auto_sledgehammer's method, which finds the record by
the key given, or with none by the hash of the goal it is run on, and
replays it as the proof check does, under the limits the times give,
without searching; a proof not found or not replaying fails. The method
is `Auto_Sledgehammer`'s, which `TAT_Std.TAT_Std` reaches through
`Minilang_AoA.Minilang_AoA`, the theory the plugin has every theory of
the forest import — it also registers the AoA tasks `Define`'s and
`Inductive`'s constructions run under (PLUGIN_SYSTEM §1;
SESSION_AND_THEORY §2; DEFINE.md §7; INDUCTIVE.md §7).

**The blocks.** The jobs' blocks — the framework prints them after
`print_fields`, when detailed, while the outcome is `FAILED`, unless an
operation the node's jobs depend on is an obstacle
(CONSTRUCT_INTERACTION §6) — are the failure blocks alone: the header
above and the message one level deeper (for example THEOREM.md §8).

What stays the class's: its two steps, `open_goal` and
`after_admission`; `record_from_evaluation` and the recorded fields it
sets; what the agent authors; `evaluation_callback`, the name of its
callback; `message()`; `goal_structure()`; `valid_word` and
`invalid_word`, and for a class that defines `unverified_word` and
`owing_line()`; its own `print_fields`; and, on a block, its other
operation, unless a base of the plugin gives it — `Typedef`'s and
`QuotientType`'s `print_fields` and beginning's emission, and
`QuotientType`'s ending, are `Lifting_Closing`'s (§6). `Proof_Obligation`
stores no row of its own: `proof` and the check are the framework's
(CONSTRUCT_INTERACTION §3.1, ARCHITECTURE §4.1).

## 4. Shared `$defs`

A structure several classes use is defined once and merged by name
(PLUGIN_SYSTEM §4–§5): `VARIABLE_DEFS`, `PREMISE_DEFS` and `STATEMENT_DEFS` in
`std/statement.py`, which also holds `Statement`, what a node keeps of a
statement, shared by `Theorem`, `Concept` and `Inductive`: its reader
`Statement.of_image`, of the construct and the stored image alike, which
judges nothing — `statement_of(raw)` normalises a construct's `english`
on top of it —; its check `check_statement(statement, path)` under the
field's path, `statement` for a `Theorem`, `assumes[i].statement` for a
concept's axiom, `inductive_rules[i].statement` for an inductive rule;
and the lines the agent reads a statement in (`Statement.lines`).
Beside it, `variables_of(raw)` reads a `for_any` list into `Variable`s,
each name and type normalised, and judges nothing, and
`check_variables(variables, path)` judges the `Variable`s — each name by
`check_identifier` with `in_term` true, a repeat included — with
THEOREM.md §4's sentences under `<path>[j].name`, then each type holding
`_` by `check_no_dummy_type` (below) under `<path>[j].type`, `path` the
list's, `statement.for_any`, `equations[i].for_any` or `parameters`. `Statement`'s
reader uses the one and its check the other; the other four here, in
`common.py`. A class's `$defs`
spreads only the definitions its schema reaches (PLUGIN_SYSTEM §5).

| definition | holds | used by |
| --- | --- | --- |
| `VARIABLE_DEFS` | `Variable` (THEOREM.md §2) | `STATEMENT_DEFS`; `Define` for its equations; `ConceptInstance` for its parameters |
| `PREMISE_DEFS` | `Premise` (THEOREM.md §2) | `STATEMENT_DEFS`; `ConceptInstance` for its conditions |
| `STATEMENT_DEFS` | `VARIABLE_DEFS`'s `Variable`, `PREMISE_DEFS`'s `Premise`, `Statement` (THEOREM.md §2) | `Theorem`; `Concept` for its axioms; `Inductive` for its rules |
| `ATTRIBUTES_DEFS` | `Attributes`, the marks on a fact (THEOREM.md §2); `std/statement.py` holds it, with `Attributes`, what a node keeps of the marks | `Theorem`, `Concept` for its axioms |
| `TYPE_PARAMETER_DEFS` | `TypeParameter` | `Datatype`, `Record`, `Typedef`, `Concept` |
| `TYPE_MIXFIX_DEFS` | `TypeMixfix` | `Typedef`, `QuotientType`, and `Datatype` for a type's syntax |
| `MIXFIX_DEFS` | `Mixfix` | `Datatype` for a constructor's syntax, `Define`, `Inductive`, `LiftDefinition`, `Concept` and `Notation` for a constant's |
| `CONSTANT_DEFS` | `Constant` | `Define`, `Inductive`, `Concept` |
| `COMPONENT_SPEC_DEFS` | `ComponentSpec`, an entry of `where` (CONCEPT.md §2); `std/concept.py` holds it, with `Component_Spec`, what a node keeps of one | `Concept` for a component that is a structure, `ConceptInstance` |

`QuotientType`'s parameters take no sort (`Parse.type_args`): type
variables written bare, read by `type_variables_of`, judged by the
check below under the path `type_parameters[i]` (QUOTIENT_TYPE.md §4);
`TypeSynonym`'s, which `type_synonym` reads the same way, take the same
shape. The descriptions
the definitions below carry and the shared refusal sentences have
their one home here (§5): a test of the plugin pins the schema text
below against `common.py`'s constants, and the sentences against its
check.

`TYPE_PARAMETER_DEFS` — a type parameter, a type variable with an
optional sort:

```jsonc
{
  "TypeParameter": {
    "type": "object",
    "properties": {
      "name": { "type": "string" },
      "sort": { "type": "string", "description": "an Isabelle sort, such as linorder" }
    },
    "required": ["name"],
    "additionalProperties": false
  }
}
```

`common.py` holds its reader, `type_parameters_of(raw)`, which reads the
construct's parameters or a stored image normalised, an empty `sort` no
sort, and judges nothing, and its check, `check_type_parameters(parameters,
last)`, which the field check of every class taking the definition runs
— on the `ascii` form, a prime, then an Isabelle identifier (§5), and no
two the same —, whose two `InvalidField` sentences, pinned here, every
such class renders:

```
The field `type_parameters[0].name` must be a type variable, such as 'a.
The field `type_parameters[1].name` repeats `'a`.
```

and its writer, `type_parameters_text(parameters, write)`, which every
class taking the definition uses. This writer and every later one take
`write`, the writer of each piece of Isabelle text, with no default: the
file passes the theory's `print_name`, which writes against the
theory's `keywords` and translates the formal comments inside the text
(SESSION_AND_THEORY §2; COMPILATION.md §3), and `recall` passes the
module-level `print_name`, against no keyword. No parameter writes
nothing; one without a sort writes it bare, `'a`; otherwise they are
parenthesised and comma-separated, a sort after `::` through `write`:
`('a :: linorder, 'b)`, `('a :: "{zero, linorder}")`. An
empty `sort` is no sort.

`MIXFIX_DEFS` — Isabelle's mixfix annotation (`Parse.mixfix`) less the
`structure` form and a binder's own body priority:

```jsonc
{
  "Mixfix": {
    "description": "Isabelle's mixfix annotation",
    "anyOf": [
      { "type": "object", "description": "an infix operator, as in (infixr \"#\" 65)",
        "properties": {
          "form":     { "type": "string", "enum": ["infix", "infixl", "infixr"] },
          "symbol":   { "type": "string" },
          "priority": { "type": "integer" } },
        "required": ["form", "symbol", "priority"], "additionalProperties": false },
      { "type": "object", "description": "a binder, as in (binder \"∀\" 10)",
        "properties": {
          "form":     { "type": "string", "enum": ["binder"] },
          "symbol":   { "type": "string" },
          "priority": { "type": "integer" } },
        "required": ["form", "symbol", "priority"], "additionalProperties": false },
      { "type": "object", "description": "a template with one _ per argument, as in (\"⟨_, _⟩\") or (\"_ ! _\" [100, 101] 100)",
        "properties": {
          "form":                { "type": "string", "enum": ["mixfix"] },
          "template":            { "type": "string" },
          "argument_priorities": { "type": "array", "items": { "type": "integer" }, "description": "one per _; 0 when left out" },
          "priority":            { "type": "integer", "description": "the result's; 1000 when left out" } },
        "required": ["form", "template"], "additionalProperties": false }
    ]
  }
}
```

`TYPE_MIXFIX_DEFS` — a type's mixfix annotation: `Mixfix`'s infix and
general arms and no binder, which a type's mixfix refuses (`Bad mixfix
declaration`, mixfix.ML `syn_ext_types`):

```jsonc
{
  "TypeMixfix": {
    "description": "Isabelle's mixfix annotation for a type",
    "anyOf": [
      { "type": "object", "description": "an infix type constructor. Example: (infixr \"+\" 10)",
        "properties": {
          "form":     { "type": "string", "enum": ["infix", "infixl", "infixr"] },
          "symbol":   { "type": "string" },
          "priority": { "type": "integer" } },
        "required": ["form", "symbol", "priority"], "additionalProperties": false },
      { "type": "object", "description": "a template with one _ per type parameter. Example: (\"_⇩⊥\" [21] 21)",
        "properties": {
          "form":                { "type": "string", "enum": ["mixfix"] },
          "template":            { "type": "string" },
          "argument_priorities": { "type": "array", "items": { "type": "integer" }, "description": "one per _; 0 when left out" },
          "priority":            { "type": "integer", "description": "the result's; 1000 when left out" } },
        "required": ["form", "template"], "additionalProperties": false }
    ]
  }
}
```

`Mixfix` and `TypeMixfix` are unions told apart by `form`, which
`check_call` judges against the construct schema (MODULE_STRUCTURE
§4.4). No annotation is the field left out; `mixfix_of` reads a stored
`{"form": "NoSyntax"}`, a form the unions no longer have, as none.
`symbol` and `template` are `IsaTerm`s, normalised at `gen` for
newlines and tabs alone, since runs of spaces in a template are layout;
no `gen` refuses one. Whether a priority lies within 0 and 1000,
whether there are more argument priorities than the template has
arguments, and whether a type's template has one `_` per parameter, is
Isabelle's business at evaluation; fewer priorities are padded with 0.
Their writer, `mixfix_text(syntax)`, writes either annotation as
Isabelle does, the symbol or template as a string token
(COMPILATION.md §3): `(infixr "#" 65)`, `(binder "∀" 10)`, `("⟨_,
_⟩")`, a template's argument priorities in brackets and its result
priority after them, each when given, `("_ ! _" [100, 101] 100)`. The
ML receives that text, in `ascii` (`mixfix_wire`), and reads it with
Isabelle's own parser of the annotation, `Parse.mixfix`, under the
local theory's keywords — `Isabelle_Std/ML/TAT_Mixfix.ML`, structure
`TAT_Mixfix`, `read`, loaded by `TAT_Isabelle_Std.thy` before the
class files — so the command receives what the file carries; a text it
does not read whole is the operation's messages, and so is a text with a
malformed symbol in any token, refused with Isabelle's own message
(`Symbol.malformed_msg`), as the build's token check refuses it.
`mixfix_text` takes no `write`: Isabelle's mixfix reader refuses `―`
with its cartouche, the one comment whose body a build evaluates, and
reads the other comment symbols, each with its cartouche, as delimiters,
whose bodies a build writes without evaluating them; a translation would
change the declared syntax. `type_parameters_text` writes a type
variable bare and a sort through `write`.

No type definition of a forest carries `(overloaded)`:
`TAT_Std.TAT_Std`, which every theory of a forest imports
(PLUGIN_SYSTEM.md §1), sets the configuration option
`typedef_overloaded`, which a theory inherits from its imports. Under
it Isabelle waives the one check that demands `(overloaded)`
(typedef.ML, `primitive_typedef`: a type with open dependencies on
overloaded definitions), for `typedef`, `quotient_type`, `record`,
`datatype` and `codatatype` alike; the dependencies are registered all
the same.
`Typedef`, `QuotientType` and `Record` run their commands with
`{overloaded = false}`; a type with open dependencies on overloaded
definitions is defined and emitted as any other, which the
Isabelle-backed tests of `Typedef` (`'a poly` on `zero`) and
`QuotientType` (`'a fract` on `idom`) pin.

Helpers of `common.py` with no definition of their own
(QUOTIENT_TYPE.md §4–§5; LIFTING_CONTEXT.md §4). `check_dotted_name(name, field,
earlier, noun)`, in `check_identifier`'s shape, judges one name the node
holds that is an Isabelle identifier or identifiers joined by dots —
each part on its `ascii` an identifier (§5) not ending with an
underscore —, not among the `earlier` ones; the
noun is what the name names, `type` for a `LiftingContext`'s `types` entry
(LIFTING_CONTEXT.md §4), `component` for the `component` of a `where`
entry (CONCEPT.md §4, where its sentence is pinned); its one
`InvalidField` sentence, pinned here under the noun `type`:

```
The field `types[0]` must be a type's name: an Isabelle identifier, or identifiers joined by dots, each of which starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
```

The
type-parameter check above takes the field's path: `last` is `.name` for
the `TypeParameter` shape, under `type_parameters[i].name`, and empty
over type variables written bare, under `type_parameters[i]`, which
`type_variables_of(raw)` reads as `Type_Parameter`s without a sort, from
the construct or a stored image, judging nothing. The reader, the
check, the defaults and the `morphisms` writer of a pair of function
names — `function_names_of`, which reads each given name normalised, a
blank one the empty term, and judges nothing; `check_function_names`;
`function_names` and `morphisms_clause` —,
the last two parameterised by the class's two default prefixes (`Rep_`
and `Abs_`, `rep_` and `abs_`): each given name an Isabelle identifier
(§5) not ending with an underscore, the two given names, as given,
different — a name equal to its default is a given name like any other
— its two `InvalidField` sentences, pinned here, the second naming the
later of two given names that are the same:

```
The field `rep_function_name` must be an Isabelle identifier: it starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
The field `abs_function_name` repeats `list_of_fset`.
```

— the names with the defaults filled in, for the class's `message()`;
and the `morphisms` clause, `morphisms_clause(rep, abs, type_name,
prefixes, write)`, each name through `write`, none when neither name was
given. And `type_head_text(parameters, name, syntax, write)`, a type's
head as the commands write it: `type_parameters_text` over the
parameters, the name through `write`, and `mixfix_text`'s
annotation in parentheses when a syntax is given — `'a fset`, `('a, 'b)
t (infixr "+" 10)`. And, for a `parent` written bare (RECORD.md §2),
`is_bare_parent(parent)`, a name without arguments, `point` or
`l.point`, `applied_parent(parent, parameters)`, that name applied
to the parameters in their order, `('a, 'b) point`, and
`parent_wire(parent, parameters, texts)`, `parent` as the ML half takes
it — its text and, when it is bare, its applied form with the sentence
for the first parameter `texts` leave unused, or none; their ML half,
`TAT_Parent.reading` (`Isabelle_Std/ML/TAT_Parent.ML`), reads such a
parent at evaluation (RECORD.md §6, CONCEPT.md §6). And the check that every declared type parameter is
used, for every class that declares type parameters (`Datatype`,
`Record`, `Typedef`, `QuotientType`, `Concept`): a lexical scan of the class's
Isabelle text in `ascii` — a datatype's constructor argument types, a
record's field types and its `parent`, a concept's `parent` and its
components' types and concepts (for both, the whole check, while
`parent` is bare, the evaluation's: RECORD.md §6, CONCEPT.md §6), a
typedef's set, a quotient type's `representation_type` — for type-variable tokens, the first parameter
not found refused on its path with the one `InvalidField` sentence,
pinned here:

```
The field `type_parameters[1]` declares `'b`, but it is not used.
```

The check that a type the agent gives holds no dummy type `_`, for
every field whose text Isabelle reads as a type:
`check_no_dummy_type(type_, field)` refuses a type one of whose maximal
runs of identifier symbols — letters and letter symbols, digits, `_`,
`'` and `\<^sub>` (§5), taken outside cartouches — starts with `_`, so `_ list`, `'a ⇒ _` and
`(_ :: linorder) ⇒ nat` are refused and `my_type` or `'a_b` are not;
none passes. A type whose part is left to Isabelle could take that part
from another statement of the same command. It runs in the field check:
`check_constants` (below) on each constant's `type`; `check_variables`
and `check_premises` (THEOREM.md §4) on each `for_any` variable's `type`
and each premise's `concept`; each class on its own type fields, before
the unused-type-parameter check where it has one (CONCEPT.md,
CONCEPT_INSTANCE.md, DATATYPE.md, RECORD.md, QUOTIENT_TYPE.md,
LIFT_DEFINITION.md §4, and the tool, CONCEPT_SYNTAX.md §4). Terms are
not scanned: `_` there is also a pattern or an argument's place. One
`InvalidField` sentence, pinned here:

```
The field `constants[0].type` must not contain `_`: write the type in full.
```

The unused-variable check, its term-variable twin: a variable a
`for_any` list declares must occur free in its own proposition — a
`Theorem`'s `statement.for_any` in the statement, a concept's axiom's
`assumes[i].statement.for_any` in that axiom, an `Inductive` rule's
`inductive_rules[i].statement.for_any` in that rule, a `Define`'s
`equations[i].for_any` in that equation or its conditions —, in a
premise or the conclusion; an occurrence only under the agent's own
`⋀x.` or `λx.` binds another variable and does not count. Isabelle reads
such a variable and drops it silently. A `ConceptInstance`'s
`parameters` are checked alike, in its conditions and the terms of its
`where`; an unused one Isabelle does not drop but makes an argument of
the constant. A member of a family is not checked (CONCEPT_INSTANCE.md
§6). The check needs Isabelle's parse of the
proposition, so it runs at evaluation, in each class's ML (THEOREM.md §6,
CONCEPT.md §6, INDUCTIVE.md §6, DEFINE.md §6, CONCEPT_INSTANCE.md §6),
and refuses the run: one message for the node, written by
`unused_sentence` of TAT_Theorem.ML — one group per list holding an
unused variable, in field order, each "the field `<path>`
declares" and the list's unused names in its order, separated by
spaces; the groups separated by `, `, with `, and` before the last; the
ending `it is` for one variable in all, `they are` for more. Where the
class also has the undeclared-variable check, that check's messages come
first. Pinned here:

```
The field `statement.for_any` declares `y`, but it is not used.
The field `statement.for_any` declares `y` `z`, but they are not used.
The field `inductive_rules[0].statement.for_any` declares `x` `y`, and the field `inductive_rules[2].statement.for_any` declares `z`, but they are not used.
The field `assumes[1].statement.for_any` declares `z`, and the field `assumes[3].statement.for_any` declares `z`, but they are not used.
```

No check reads the structure mark `⟦structure⟧` in a term the agent
submits: Isabelle reads the term as written, or refuses it at
evaluation. A premise's `term` that is the line `recall` prints for a
premise of the second form setting `use_syntax` is read as that premise
(THEOREM.md §2).

The **subscript syntax** of a constant that a command defined in a
concept's block and that takes the block's structure `𝒮` as its
argument: how the constant is written with the structure, its symbol or
its name with the subscript, `≼⇘𝒮⇙` or `gen⇘𝒮⇙`. Any other constant has
none. The base `Defining_Constants` of `common.py`, a
`With_Proof_Obligations`, which `Inductive` and `Define` derive from, keeps them as
`subscript_syntaxes`, one per constant or none, recorded by every
evaluation that goes through, and shows them while the definition
stands, its operation `Ready`, in one of two places:

- in the constants' line, `constants_recall()`, after the type, beside
  the mixfix annotation where the agent gave one; the line is otherwise
  `fixes_text`'s on the stored text, each type through `print_name`:

  ```
  gen :: "'a set ⇒ 'a ⇒ bool" (subscript syntax "gen⇘𝒮⇙")
  dvd :: "'a ⇒ 'a ⇒ bool" (infix "≼" 50, subscript syntax "≼⇘𝒮⇙")
  even :: "'a ⇒ bool" (subscript syntax "even⇘𝒮⇙") and odd :: "'a ⇒ bool" (subscript syntax "odd⇘𝒮⇙")
  ```

- at the end of the mark, in a quickview, focus or not, where the
  constants' line is not about to be written under it
  (`_shows_fields`, PRINT.md §4), and never in the briefing:

  ```
  valid definition, subscript syntax "≼⇘𝒮⇙"
  valid definition, subscript syntax "even⇘𝒮⇙" and "odd⇘𝒮⇙"
  ```

The mark tells them once for each agent until its context is replaced or
the node is amended: a key of the class's in the seen set (PRINT.md §4) holds the text, so a
changed one is told again, and either place sets it.

The ML half is `TAT_Subscript_Syntax.of_state`
(`Isabelle_Std/ML/TAT_Subscript_Syntax.ML`), from the constants' names
and the state after the command. It reads the concept's own table,
`Concept_Notation.own_entries`, where the block's definition entered the
constant under its name, and under its symbol when it has one, as a
term over `𝒮`: the constant applied to `𝒮`, or the constant alone, which
has no subscript syntax. `Concept_Notation.key_text` writes the symbol,
or the name where there is none, with the subscript.

`CONSTANT_DEFS` — a constant a class defines, with its type and an
optional mixfix annotation (DEFINE.md §2, INDUCTIVE.md §2,
CONCEPT.md §2):

```jsonc
{
  "Constant": {
    "type": "object",
    "properties": {
      "name":   { "type": "string" },
      "type":   { "type": "string", "description": "An Isabelle/HOL type" },
      "syntax": { "$ref": "#/$defs/Mixfix" }
    },
    "required": ["name", "type"],
    "additionalProperties": false
  }
}
```

`common.py` holds `Variable_With_Syntax`, what the node keeps of a
`Constant` — its name an `IsaTerm`, its type an `IsaTerm`, or none where
the agent left it blank, which each class's field check refuses
(DEFINE.md §4, INDUCTIVE.md §4, CONCEPT.md §4), and its
annotation a `Mixfix`, or none when `syntax` is left out. Its reader
takes an absent key to none and an arm through `mixfix_of`; its store
image has no key for none. Its wire is the name and type in `ascii` and
the annotation as `mixfix_wire` sends it. Its writer,
`fixes_text(variables, write)`: the variables joined by ` and `, each
its name, its type after `::` and its annotation through `mixfix_text`,
each piece of Isabelle text through `write` — `f :: "'a ⇒ 'a ⇒ 'a"
(infixl "⊗" 70)` with the module-level `print_name`, which `recall`
passes for a concept's components, a `for` line and a lifted constant;
the file passes the theory's `print_name`. The constants' line of
`recall` is not this writer's but `constants_recall_text`'s (DEFINE.md
§5, §8; INDUCTIVE.md §5, §8). The ML half reads the wire with
`TAT_Mixfix.fixes` (`Isabelle_Std/ML/TAT_Mixfix.ML`), which every class
keeping `Variable_With_Syntax` shares. The term and the type
descriptions are constants of `common.py` that `STATEMENT_DEFS` takes,
THEOREM.md §3 their home; `statement.py` builds on `common.py`, never
the reverse.
`common.py`'s `constants_of(raw)` reads the construct's list and judges
only each name's grammar, the id grammar without hyphens (`InvalidName`
with `grammar` = `constant name`, §5), since the node's name is computed
from them. `check_constants(constants)` refuses two constants the same,
by `check_not_bound_twice` under `constants[i].name`, then a constant
whose type is blank or holds `_` (`check_no_dummy_type`), under
`constants[i].type`: the field check of
`Define` (DEFINE.md §4) and of `Inductive` (INDUCTIVE.md §4) begins with
it.

## 5. Conventions

- Whether a field carries a description is decided field by field, by
  whether its key and its place already say what it holds, and whether
  the class carries one by whether its name says what it defines:
  `kind` never does; `Datatype`'s class carries none and `Typedef`'s
  one (TYPEDEF.md §3); `Theorem`'s `name` and a constructor's `name`
  carry none, `selector` says what it extracts (DATATYPE.md §3).
  An example in a description is Isabelle's own text, never JSON, and
  stands only where the shape does not show the meaning.
- Every piece of Isabelle text is an `IsaTerm` (MODULE_STRUCTURE §4.3).
  The node's own name, and each authored field a class computes it from
  — `Datatype`'s `type_name`s — is `str` in the id grammar without
  hyphens — a letter, then letters, digits, underscores and primes, not
  ending in an underscore (MCP_SPECIFICATION §2), except
  `LiftingContext`'s, `Section`'s and `Text`'s `name`, written into no
  command, which is in the framework's name grammar and judged by the
  framework (LIFTING_CONTEXT.md §4, SECTION_AND_TEXT.md §4);
  `ConceptContext`'s `name` is derived from its `target` and lies in the
  framework's name grammar by construction, a target from which no name
  results being refused by `gen` with the class's own sentence
  (CONCEPT_CONTEXT.md §4); `ConceptInstance`'s joins its constant's or
  family's name, in the id grammar, to its concept's, derived likewise
  (CONCEPT_INSTANCE.md §4); a type
  parameter's name is a type variable,
  shown in its refusal by Isabelle's own example, `such as 'a`, since
  it has no grammar text of its own; a `LiftingContext`'s `types` entry
  and the `component` of a `where` entry are an Isabelle identifier or
  identifiers joined by dots, each part judged as one, by
  `check_dotted_name` (§4); `Define`'s and `Inductive`'s constants' names,
  from which each node's name is computed, are in the id grammar too, as `IsaTerm`s, since
  `Variable_With_Syntax` keeps them (§4); every other name is an
  Isabelle identifier: on the `ascii` form of its
  normalised text, a letter or
  one of Isabelle's letter symbols, then letters, digits, underscores,
  primes, and `\<^sub>` before one of those — `Symbol_Pos.scan_ident`'s
  grammar over Isabelle's own letter list (`Symbol.is_letter_symbol`'s),
  judged in Python beside `IsaTerm` (`is_identifier` of
  `Isabelle_RPC_Host.unicode`), so `ε` and `x⇩1` pass and `h\<nat>`
  does not. A name Isabelle reads in a term — a variable's, a
  constructor's, a selector's — does not end with an underscore, since
  Isabelle marks internal names that way (`Name.is_internal`) and
  refuses one in a term (`Name.reject_internal`); a fact's name may. A
  name the agent gives a fact of the target does not end with an
  underscore either: such names are reserved for the facts the plugin
  generates, `Inductive`'s lemmas (INDUCTIVE.md §6). Two authored names
  stay free to: an `Inductive` rule's name, which the command binds
  under the predicate's name (`ev.zero_`), and a premise's name, bound
  inside the proof alone.
- A refused name's sentence carries the framework's grammar text
  (`GRAMMARS`, RENDER_BASELINES §2): `InvalidName` renders it after the
  noun of its grammar, `InvalidField` after `must be`, the noun of what
  the field must be and a colon (THEOREM.md §4, DATATYPE.md §4).
- A shared structure's reader (§4) builds what the node holds from the
  construct or from the stored image, normalised, and judges nothing,
  for `gen` and `from_store`; its check, where it has one, judges what
  the node holds and raises its sentence under the field's path, for
  the class's field check (PLUGIN_SYSTEM §2).
- A class's own sentences — its descriptions, its `gen`'s and its field
  check's refusals, the remedies its `cannot_hold` and
  `cannot_stand_under` answer, the words of its mark — are in its own
  document, pinned by the baseline tests. Every shared sentence — a
  shared `$defs` description, a shared refusal sentence, a shared
  remedy — has one home, and one test pin there: §4; for the descriptions
  of a definition whose row in §4's table names a class document, that
  document's §3; THEOREM.md §4 for the sentences of `Statement`'s check
  and of the `for_any` check; §1 for `Move it out.`; or §6 for the
  sentences of a `Lifting_Closing` block. A class document lists its own
  sentences alone and names that home for the rest.
  A framework exception's whole rendering is RENDER_BASELINES §2's own.
- A choice the evaluation makes between commands, or between a
  command's options — `Define`'s `definition`, `function (sequential,
  no_partials)` or `function` (DEFINE.md §6), `Typedef`'s
  `setup_lifting` (TYPEDEF.md §6), `LiftDefinition`'s `(code_dt)`
  (LIFT_DEFINITION.md §6), `Inductive`'s `monos` (INDUCTIVE.md §6), the attribute `Theorem` writes for `concept_rule`
  (THEOREM.md §6) — is decided once per set of the
  authored fields it depends on, `monos` and `Theorem`'s `concept_rule`
  attribute aside (below), and recorded:
  the class's message carries the recorded choice, `None` until an
  evaluation has recorded one — on a fresh node, on the one an amend
  makes, after evaluations that all failed; `Inductive`'s `monos` alone
  goes with the outcome an amend carries (INDUCTIVE.md §4), since its
  lemmas are the goals the carried proofs prove —; under `None` the
  evaluation decides — a first form tried and a second on its refusal;
  a command tried once and kept exactly when accepted; a heuristic on
  the authored fields that decides where it can and, where it cannot, a
  probe run whose result decides — and records the choice;
  under a
  recorded choice it runs that alone, and a refusal is the operation's
  failure, never a switch — but for `Inductive`'s `monos`, which names
  facts of other nodes an upstream change can remove: a refusal under it
  has the evaluation decide again, as under `None`, and the new record
  replaces it (INDUCTIVE.md §6); and so for `Theorem`'s attribute, which
  the evaluation tries at the admission of a probe. A text computed from
  the authored fields as Isabelle reads them, at every evaluation, is no
  choice: `Theorem`'s attribute for `cong_rule` is recorded for the file
  alone, and the probe runs with it (THEOREM.md §6); so is `Inductive`'s
  `for` clause, whose parameters every evaluation finds and runs with
  (INDUCTIVE.md §6). So the text the evaluation ran is the
  text the file carries, but for the bodies of the formal comments
  inside its Isabelle text, which the file carries translated
  (COMPILATION.md §3) and Isabelle's term reader skips; `monos` and
  `Theorem`'s `concept_rule` attribute aside, a
  re-evaluation under a changed context never changes a recorded choice, and a decision
  that costs failed trials or a probe costs them once. A proof attempt whose success depends on the context —
  `Define`'s `pat_completeness auto` and `lexicographic_order` — is no
  such choice: it runs at every evaluation.

## 6. `Lifting_Block` and `Lifting_Closing`

`Lifting_Block` is the plugin's `StdBlock` inside which a Lifting setup
is open: `Lifting_Closing`, below, and `LiftingContext`
(LIFTING_CONTEXT.md) derive from it. It sets the children header
below, and its `cannot_hold` refuses a `Type_Definition` (§1) at any
depth with `Move it out.` (§1); the classes that refuse to stand in it
are in §1.

`Lifting_Closing` is the plugin's `StdBlock` whose ending closes the
Lifting setup its beginning made: the base of a block whose beginning,
whenever it is `Ready`, has defined a type and, as a rule, made its
Lifting setup, the bundle `t.lifting` with it — `QuotientType`, always
(QUOTIENT_TYPE.md); `Typedef`, when `setup_lifting` was accepted
(TYPEDEF.md §6). It derives from `Lifting_Block` and `Type_Definition`
(§1): a class on it is a type definition. `t` is the node's `name`, the
type's name. The ending
is the two commands `lifting_update t.lifting` and `lifting_forget
t.lifting`, Isabelle's own discipline for a type whose construction is
finished (HOL's `Multiset.thy`, `FSet.thy` and `Dlist.thy` do so):
`lifting_update` stores
into the type's lifting bundle every transfer rule of the context whose
relation mentions the type's, the setup's own and those `lift_definition`
declared inside the block, so that `context includes t.lifting`, which
`LiftingContext` is for (LIFTING_CONTEXT.md), restores them all; `lifting_forget` deletes
those rules from the context and the type's Quotient registration,
after which a `lift_definition` on the type is refused
(LIFT_DEFINITION.md §6) and `transfer` leaves the type alone. A class
takes it as its framework base, after the class that sets its
`job_operation`: `class QuotientType(Beginning_Proof_Obligation,
Lifting_Closing)`; listed before that
class, it puts `StdBlock`'s abstract `_beginning_opr_call` first, and
the class cannot be instantiated.

Whether the beginning made the setup is the base's hook
`is_lifting_setup_made()`: true, the base's own answer; `Typedef`
answers false exactly when its recorded `lifting` is false (TYPEDEF.md
§6). While `is_lifting_setup_made()` answers false the block refuses
children, and its ending runs nothing and writes nothing (the
evaluation and the emission, below). It refuses them through the
placement check (MODULE_STRUCTURE §4.1): its `refuses_children()`
answers true then, and its `cannot_hold`, after `Lifting_Block`'s
answer, refuses every descendant with the sentence below, so a child the
block holds is refused at its first own operation, its `CannotEvaluate`
the head with the sentence (PLUGIN_SYSTEM §2; RENDER_BASELINES §3), and
no empty node's line is printed under the block (PRINT.md §2). The
sentence, a constant of common.py pinned by the plugin's test (§5):

```
For technical reasons, this subtype does not support lifting; you cannot use the transfer tactic or lift_definitions on this type.
```

The `children` field of a block on the base carries one description,
a constant of common.py which both classes' schemas
take and the plugin's test pins once (§5):

```
lift_definitions and lemmas whose proofs transfer the defined type to its representation type. Outside this block the defined type is opaque — its representation is closed to lift_definition and the transfer tactic — unless a lifting_context opens it again
```

A block on the base writes no keyed field (TYPEDEF.md §8,
QUOTIENT_TYPE.md §8), so its children follow its line directly unless a
message block or a failure block with its colon stands above them, when
the framework writes them one level deeper under the children header
`Lifting_Block` sets (PRINT.md §2), `lifting context`, a constant of
common.py (LIFTING_CONTEXT.md §8):

```
lifting context:
```

A class on the base answers `_definition(write)`: the type's head, what
follows `=`, and the `morphisms` clause, None when neither function
name was given, each piece of text through `write`. From it the base
writes `print_fields` (TYPEDEF.md §8, QUOTIENT_TYPE.md §8) through the
module-level `print_name`, and the beginning, its `emit_beginning`
final: the `text` line, then `_command_lines` through the theory's
`print_name` — the command, the `morphisms` line when given, and
`proof_text()`, which the class has from `Proof_Obligation` (§3) —, and
one empty line when the block has children. `Typedef` extends
`_command_lines` with `setup_lifting` (TYPEDEF.md §5). A class on the
base writes neither `print_fields` nor `emit_beginning`.

`Lifting_Closing` defines the ending's call and its text together, as
PLUGIN_SYSTEM §5 requires: `_ending_opr_call` and `emit_ending`; a
class on it writes neither. The two commands' transitions and their two lines are one
function each of its two halves, which `LiftingContext`'s ending — `end`,
then the two commands for each type it opened — runs and writes too
(LIFTING_CONTEXT.md §5, §6).

**The evaluation.** While `is_lifting_setup_made()` answers false,
the ending has no call: the slot after the last child is copied
into the block's resulting slot and the ending is `Ready` with no
messages, `StdBlock`'s default (MODULE_STRUCTURE §4.1). Otherwise it
calls the callback `TAT.Lifting_Closing.close` with the ending's two slots —
its `operation_slots`, the slot after the last child and the
block's resulting slot (MODULE_STRUCTURE §4.1) — and the type's name.
The callback runs, as one operation into the resulting slot
(`TAT_Common_Nodes.operation`, MODULE_STRUCTURE §2.5), the two
transitions the commands make, each `Toplevel.local_theory NONE NONE`:
`Lifting_Setup.update_transfer_rules` then `Lifting_Setup.lifting_forget`
on the bundle's pointer — the key of the setup's restore data, which
the bundle's one attribute holds (lifting_setup.ML, `lifting_bundle`)
— read as the two commands read it (`pointer_of_bundle_name`, which
Isabelle does not export): the bundle `t.lifting` by its name in the
context, its attribute's argument read back; one function of
TAT_Lifting_Closing.ML answers the pointer, or none for a name no
bundle bears or a bundle that is no Lifting bundle, and
`LiftingContext`'s beginning asks it too (LIFTING_CONTEXT.md §6). It
answers the operation's messages: none, and the ending is `Ready`;
some, and it is `CannotEvaluate` with them, the framework copying the
ending's input through — in practice an interrupt's message
(MODULE_STRUCTURE §2.5), the bundle being the one the block's beginning
made. Inside a `Context` the two commands name the bundle as
the hand-written text does, `t.lifting`.

**The emission.** While `is_lifting_setup_made()` answers false,
`emit_ending` writes nothing and returns the block's indent, `StdBlock`'s
default. Otherwise it writes one empty line, then
`lifting_update t.lifting` and `lifting_forget t.lifting`, each on its
own line at the block's indent, the bundle's name bare: `t`, in the id
grammar, is an identifier, so `t.lifting` is a long identifier, which
Isabelle's outer lexer reads as one token even where `t` alone is a
keyword of the theory (token.ML, `scan_token`, the longest match) —
after `quotient_type "term"`, `lifting_update term.lifting`; it returns
the block's indent.

Its Python half is `common.py`'s, its ML half
`Isabelle_Std/ML/TAT_Lifting_Closing.ML`, loaded by
`TAT_Isabelle_Std.thy` before the class files; the callback takes the
ending's two slots and `t` and answers the operation's messages, a list
of strings, as `TAT.Theory.end` answers its own (MODULE_STRUCTURE §3).
