# The `Inductive` node class

Status: proposed 2026-10-24, from the design discussion of 2026-10-21 to
2026-10-24 (the owner's rulings in the session `Inductive`,
ai-artifacts/review/inductive/DECISIONS.md); revised the same day after
its review (ai-artifacts/review/inductive/design_review.json) and its
re-review (design_rereview.json); the agent-facing wording below is the
owner's. Implemented on 2026-10-28. Revised 2026-10-28 with the
unused-variable check (COMMON.md §4; ai-artifacts/UNUSED_TERM_VARIABLE_PLAN.md):
§6's parse. Revised 2026-10-31 with `monos` (ai-artifacts/MONOS_PLAN.md):
the monotonicity facts supplied by the evaluation, the lemmas among them
proof obligations.

An `Inductive` defines one or more predicates by rules: under the kind
`inductive` as the least predicates that satisfy the rules, under
`coinductive` as the greatest consistent with them. Isabelle proves the
rules monotone by itself from its own set of monotonicity facts; where a
rule applies a function outside that set to a predicate, the evaluation
supplies the missing facts (§6) — the function's definition equation, or
a lemma `P ≤ Q ⟹ h … P … ≤ h … Q …`, which is a proof obligation
(INDEX.md), proved by the class's proof construction (§7). It is a
`Leaf` of the plugin `Isabelle_Std`, a `With_Proof_Obligations` (COMMON.md
§3): its Python half is `isabelle_theory_agent/std/inductive.py`, its ML
half `Isabelle_Std/ML/TAT_Inductive.ML`. Its agent-facing wording lives
here — the `description` texts of its construct schema (§3), the
sentences of its notice (§6), the words on its line, the failure and
refutation sentences, the owing line and the task's text (§7) — pinned
by the baseline tests the way DEFINE.md's are.

Kinds: `inductive` and `coinductive`, the two commands sharing one
syntax and one implementation (`Inductive.gen_add_inductive_cmd`),
differing in the fixed point taken. The kind heads the id component:
`inductive_star`, and for several predicates `inductive_even_and_odd`
(§9).

The `for` clause, which fixes the leading arguments that are unchanged
throughout the rules, is not the agent's to write: the evaluation finds
those arguments and records them as `fixed_parameters` (§1, §6).

## 1. Fields

| Field | Type | |
| --- | --- | --- |
| `kind` | `inductive` or `coinductive` | authored |
| `english` | what is defined, `str` | authored |
| `constants` | `list[Variable_With_Syntax]` (COMMON.md §4), non-empty: the predicates defined, each a `name`, `IsaTerm`, in the id grammar without hyphens, a `type` and an optional `syntax`, as `Define`'s constants (DEFINE.md §1) | authored |
| `inductive_rules` | `list[Inductive_Rule]` (§2), non-empty: each a `name`, `IsaTerm`; an `english`, `str`; its `for_any`, `list[Variable]` (THEOREM.md §2), empty when left out; its `premises`, `list[IsaTerm]`, empty when left out; its `conclusion`, `IsaTerm` | authored |
| `fixed_parameters` | `list[IsaTerm] \| None`: the names of the arguments the command fixes with `for`, in order, empty when it fixes none; `None` until an evaluation has recorded them — decided by the first evaluation that goes through and run as recorded by every later one (§6, COMMON.md §5); stored, since the command is written from a loaded forest (COMPILATION.md §3), and read back with `rows.get`, so that a missing row is refused at start (`TAT_StartupError`) | recorded |
| `monos` | `Monos \| None`: the monotonicity facts the evaluation supplied (§6) — the equations' names, `list[IsaTerm]`, and the lemmas, `list[Mono_Lemma]`, the empty set when the definition needed none; `None` until an evaluation has recorded them — recorded with `fixed_parameters` by the first evaluation that goes through and run as recorded by every later one while it works, decided again when it no longer does (§6); carried with the outcome by an amend (§4); stored, read back with `rows.get` | recorded |
| `failed_obligation` | `str \| None`: the goal of the lemma the construction's last run did not prove — its variables with their types and its statement, `Mono_Lemma.goal()` —, set by every run from its report (§7); stored, read back with `rows.get` | recorded |

A `Mono_Lemma` is a lemma's `name`, its `statement` and its `variables`
(`list[Variable]`, each typed) as the evaluation printed them, and what
the texts of §7 name: the `head`, the `positions` (`list[int]`, from 0)
and the head's `type`, or none; every piece of Isabelle text an
`IsaTerm`. `Monos` gives the fact names for the command's `monos`
clause, in record order, the equations first. Nodes stored before
`monos` existed do not load.

What the last evaluation reported travels on the status the evaluation
hook returns, as for every class (COMPILATION.md §4): `CannotEvaluate
(messages)` when the definition failed, `Ready` with the notice of §6
or no messages when it went through.

The class owns no slot beyond the resulting one: a lemma's goal is
opened again from the input slot in each job's callback (§7). Its jobs
are `Inductive_Proof_Job` and `Inductive_Proof_Check` (§7); its
`_unfinished` is `With_Proof_Obligations`'s (COMMON.md §3), so a node
whose `monos` records no lemma is finished when its one operation is
`ready`.

## 2. The definition

The reflexive transitive closure of a relation:

```json
{
  "kind": "inductive",
  "english": "The reflexive transitive closure of a relation r",
  "constants": [{"name": "star", "type": "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool"}],
  "inductive_rules": [
    {"name": "refl", "english": "Every element reaches itself", "conclusion": "star r x x"},
    {"name": "step", "english": "A step of r followed by a path is a path",
     "premises": ["r x y", "star r y z"], "conclusion": "star r x z"}
  ]
}
```

A rule is structured as a `LongStatement` is (THEOREM.md §2): its
variables, its premises and its conclusion, never `⟹` or `⋀` written by
the agent; its premises carry no names, since Isabelle's rule syntax
names none. The conclusion applies one of the predicates. `kind`,
`english`, `constants` and `inductive_rules` are required, and in a rule
`name`, `english` and `conclusion`. `gen` normalises every piece of
Isabelle text once, when the construct is accepted, as `Define`'s `gen`
does (DEFINE.md §2), and the node's `english` and every rule's through
`normalised` (COMMON.md §2).

The class's construct schema:

```jsonc
{
  "type": "object",
  "description": "inductive/coinductive predicate definition: defining the predicate as the least one that satisfies the provided inductive rules, or the greatest one consistent with the provided coinductive rules. Example: inductive star :: \"('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool\" where refl: \"star r x x\" | step: \"star r x z\" if \"r x y\" \"star r y z\"",
  "properties": {
    "kind":            { "type": "string", "enum": ["inductive", "coinductive"] },
    "english":         { "type": "string", "description": "what is defined, in English" },
    "constants":       { "type": "array", "minItems": 1, "items": { "$ref": "#/$defs/Constant" },
                         "description": "the predicates defined; several for mutually inductive predicates" },
    "inductive_rules": { "type": "array", "minItems": 1, "items": { "$ref": "#/$defs/InductiveRule" },
                         "description": "the inductive/coinductive rules. An optimization: when an argument of the predicates is unchanged throughout the rules, such as the `r` in `star r x y`, make it the first argument and give it the same variable name in every rule." }
  },
  "required": ["kind", "english", "constants", "inductive_rules"],
  "additionalProperties": false,
  "$defs": {
    "InductiveRule": {
      "type": "object",
      "properties": {
        "name":       { "type": "string", "description": "the rule's name. Example: refl, which a later proof cites as star.refl" },
        "english":    { "type": "string", "description": "the rule in English" },
        "for_any":    { "type": "array", "items": { "$ref": "#/$defs/Variable" },
                        "description": "universally quantified variables to fix" },
        "premises":   { "type": "array", "items": { "type": "string", "description": "Isabelle/HOL term with literal numbers annotated with types" },
                        "description": "premises to assume" },
        "conclusion": { "type": "string", "description": "an Isabelle/HOL term, which must be an application of one of the predicates. Example: star r x z" }
      },
      "required": ["name", "english", "conclusion"],
      "additionalProperties": false
    },
    ...CONSTANT_DEFS,   // Constant
    ...VARIABLE_DEFS,   // Variable
    ...MIXFIX_DEFS      // Mixfix
  }
}
```

`InductiveRule` is `Inductive`'s own definition; `CONSTANT_DEFS`,
`VARIABLE_DEFS` and `MIXFIX_DEFS` are COMMON.md §4's. A premise's
description is `common.py`'s `TERM_DESCRIPTION`, the one
`Statement`'s terms carry. What the node keeps of a rule is
`Inductive_Rule`, its `for_any` read by statement.py's `variables_of`
(COMMON.md §4).

What the class does not take: the `for` clause, which the evaluation
decides (§6); `inductive_set` and `coinductive_set`, a set being the
predicate's `{x. P x}` (INDEX.md §3); `monos`, which the evaluation
supplies (§6); attributes on a rule, such as `[intro]`; and an
abbreviation among the rules, which Isabelle's command accepts as an
`≡` clause and which `Abbreviation` makes instead.

## 3. Descriptions

The class:

```
inductive/coinductive predicate definition: defining the predicate as the least one that satisfies the provided inductive rules, or the greatest one consistent with the provided coinductive rules. Example: inductive star :: "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool" where refl: "star r x x" | step: "star r x z" if "r x y" "star r y z"
```

`english`, `constants` and `inductive_rules`:

```
what is defined, in English
the predicates defined; several for mutually inductive predicates
the inductive/coinductive rules. An optimization: when an argument of the predicates is unchanged throughout the rules, such as the `r` in `star r x y`, make it the first argument and give it the same variable name in every rule.
```

`InductiveRule`'s `name`, `english`, `for_any`, `premises` and
`conclusion`:

```
the rule's name. Example: refl, which a later proof cites as star.refl
the rule in English
universally quantified variables to fix
premises to assume
an Isabelle/HOL term, which must be an application of one of the predicates. Example: star r x z
```

The descriptions of `Constant` and `Mixfix` are COMMON.md §4's, those of
`Variable` and of a premise THEOREM.md §3's, pinned there alone.

## 4. `gen` and the field check

Where an `Inductive` stands is COMMON.md §1's; the framework checks it
before the node's operation runs (PLUGIN_SYSTEM §2).

`Inductive.gen` refuses only what keeps the node from being built: a
constant's name outside the id grammar without hyphens, since the
node's name is computed from the constants' (`InvalidName` with
`grammar` = `constant name`, by `constants_of`, COMMON.md §4).
`constants` and `inductive_rules` non-empty is the schema's `minItems`,
refused before `gen` (MODULE_STRUCTURE §4.4). A sibling already bearing
the node's id component is the framework's `DuplicateName`
(MCP_SPECIFICATION §2).

The field check (PLUGIN_SYSTEM §2), `check_fields`, refuses, before the
node's first own operation, in this order, by the plugin's shared
checks and with their sentences (COMMON.md §5): two constants the same name, by `check_not_bound_twice`
over the stored constants' names; a constant whose `type` is blank; a rule's `name` not an Isabelle
identifier, or two rules the same name, by `check_identifier` with
`in_term` false over the rule names — a fact's name, which may end with
an underscore —; a `for_any` variable's name or a repeat in one rule's
`for_any`, by statement.py's `check_variables` under
`inductive_rules[i]`. A rule's name is a binding the
evaluation passes unparsed, so the check is the class's, never left to
Isabelle. Whether the rules parse and type, whether each conclusion
applies a predicate, and whether the rules are monotone are Isabelle's
business at evaluation (MODULE_STRUCTURE §4.1).

The sentences, all the plugin's shared ones:

```
The field `constants[1].name` repeats `even`.
The field `constants[0].type` must not be blank.
The field `inductive_rules[1].name` must be an Isabelle identifier: it starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
The field `inductive_rules[1].name` repeats `refl`.
```

and THEOREM.md §4's for a `for_any` variable, under
`inductive_rules[i].for_any[j].name`.

`Inductive`'s `goal_structure()` is `constants` — names, types and
syntaxes, each as `Variable_With_Syntax`'s wire — and each rule's
conclusion, premises and `for_any`, each `IsaTerm` as its `ascii`: what
decides the lemmas of §6. Not the rules' names: the lemmas stand before
the command, so no proof of one can cite a rule. `_carries_job_from(old)`
is `With_Proof_Obligations`'s, `old.goal_structure() ==
self.goal_structure()` (COMMON.md §3): on an amend, a changed constant
or a rule's changed conclusion, premises or `for_any` discards the
stored proofs and starts the node with `monos` `None`; a renamed rule,
a changed `kind` or a changed `english` keeps the proofs, `monos` and
`failed_obligation`. `fixed_parameters` is `None` on every amend's node.

## 5. Emission

The node emits, when its `can_emit` holds — `Inductive` keeps the
framework's default (COMPILATION.md §3) — the `text` line, the lemmas
`monos` records, then the command; a node needing no fact:

```
text ‹Inductive ‹star›. The reflexive transitive closure of a relation r.›
inductive star :: "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool" for r where
  refl: "star r x x"
    ―‹Every element reaches itself.›
| step: "star r x z" if "r x y" "star r y z"
    ―‹A step of r followed by a path is a path.›
```

A node whose rule needs a lemma about `myorf`, defined by `fun`, and the
equation of `myor`, defined by `definition`:

```
text ‹Inductive ‹ev›. The even numbers.›
lemma ev_mono_:
  fixes P1 :: bool and Q1 :: bool and P2 :: bool and Q2 :: bool
  shows "⟦P1 ≤ Q1; P2 ≤ Q2⟧ ⟹ myorf P1 P2 ≤ myorf Q1 Q2"
  sorry
inductive ev :: "nat ⇒ bool" where
  zero: "ev 0"
    ―‹Zero is even.›
| suc: "ev (Suc n)" if "myorf (ev n) (ev n)" "myor (ev n) False"
    ―‹The successor of an even number is even.›
monos myor_def ev_mono_
```

- The `text` line's lead: the kind capitalised and the predicates'
  names, each in a cartouche, joined by `and`, `Inductive ‹star›.`,
  `Coinductive ‹bisim›.`, `Inductive ‹even› and ‹odd›.`; the line is
  COMMON.md §2's.
- Between the `text` line and the command, each lemma `monos` records,
  in record order, in `Theorem`'s long form (THEOREM.md §5) — `lemma`,
  its name, `fixes` and its variables each with its type, `shows` and
  its statement — and the terminal proof `proof_text()`: `by aoa` for
  every lemma when the proof stands, `sorry` for every one otherwise
  (COMMON.md §3).
- The command: the kind, then the constants as `fixes_text` writes them
  (COMMON.md §4); then, when `fixed_parameters` is non-empty, `for` and
  the fixed parameters as `fixes_text` writes them, each with the first
  type a rule's `for_any` gives it, or none; then `where`.
- The rules, each on its own line indented two spaces, the second and
  later led by `| `: the rule's name and `:`, the conclusion; `if` and
  the premises when there are premises; `for`
  and the rule's `for_any` less the fixed parameters as `fixes_text`
  writes them, when any remain — `for x :: "'a" and y :: "'a"`. A
  `Variable` reaches `fixes_text` as a `Variable_With_Syntax` without
  an annotation, built where the class calls it.
- Under each rule, indented four spaces, its `english` as a formal
  comment: `―` before `english_cartouche`'s text (COMMON.md §2), as a
  concept's axiom carries its statement's. After the rule, so that no
  comment stands between `|` and a rule's name.
- After the rules, `monos` and `Monos`'s fact names, the equations'
  first, when there are any; under the empty set no `monos` line, which
  Isabelle would refuse bare.
- Every piece of Isabelle text — a name, a rule's name, a type, a
  conclusion, a premise — is written through the theory's `print_name`
  (SESSION_AND_THEORY §2), `fixes_text`'s `write` included: bare when
  its `ascii` is an Isabelle identifier that is not a keyword of the
  theory, as Isabelle's string token otherwise, the formal comments
  inside it translated (COMPILATION.md §3).
- The text in the `unicode` spelling; the file takes the `\<name>` form
  from the compile's conversion (COMPILATION.md §2) and reads as Unicode
  in jEdit all the same.

## 6. Evaluation

The evaluator makes the definition and never runs the `text` command.
It goes through the ML interfaces, never a command string:
`Inductive._eval_opr` sends the class's callback `TAT.Inductive.evaluate`
the input slot, the resulting slot, and its `message()`: `kind`, the
rule names, `goal_structure()` (§4), the fixed parameters and `monos` —
each `IsaTerm` as its `ascii`, a rule's `for_any` as names with types or
none; the recorded `fixed_parameters` and `monos` each `None` before any
evaluation, and `fixed_parameters` `None` on the node an amend makes.
`monos` is `None` only while `fixed_parameters` is: the first evaluation
that goes through records both. A test pins the message's order. The callback's
whole run is one `operation'` into the resulting slot (MODULE_STRUCTURE
§2.5).

**The command's arguments**, for a list of parameters, built from the
message: `cnames_syn`, the constants as `TAT_Mixfix.fixes` reads them;
`pnames_syn`, the parameters, each with the first type a rule's
`for_any` gives it, or none, and `NoSyn`; `specs`, each rule's name, its
conclusion's and premises' text, and its `for_any` less the parameters.

**The parse and the unused-variable check.** On the command's arguments
for the recorded fixed parameters, none under `None`, each rule's
conclusion and premises are parsed, never checked, where the command
parses them (`specification.ML`, `prep_specs`): in the context
`Specification.read_multi_specs (cnames_syn @ pnames_syn) []` leaves,
with the rule's own `for_any` fixed. A parse that fails is the
definition's failure, with Isabelle's messages. A variable of a rule's
`for_any`, as the agent wrote it, that is not a free variable of that
rule's parse refuses the definition before step 1, with COMMON.md §4's
one message, its paths `inductive_rules[i].for_any`.

**Step 1, the rules read.** In the input state's local theory,
`Specification.read_multi_specs (cnames_syn @ pnames_syn) specs`, on the
command's arguments for the recorded fixed parameters, none under
`None` — the command's own reading (`inductive.ML`,
`gen_add_inductive_cmd`) in the default mode, the mode
`gen_add_inductive` checks the rules in before judging them — reads
every rule, each closed over its own variables (`specification.ML`,
`close_form`). A read that fails is the definition's failure, with
Isabelle's messages; it fails exactly where the file's command fails.

**The fixed parameters and the notice**, on that reading. An
*occurrence* is one of the constants together with all the arguments it
is applied to, none included, in a conclusion or a premise. A position's
*common variable* is the variable every occurrence of every predicate
carries at that position, the same by name and by its read `typ`,
compared with `=`; a position has none when some predicate has no
occurrence, some occurrence has fewer arguments, or two occurrences
differ there. The *run* is the longest
run of leading positions whose common variables are all different,
each a rule's variable — one the rule's closing binds, not one its
conclusion's own `⋀` binds (counted on the rule's parse) nor one the
context fixes, such as a concept's structure `𝒮` in its block — or a parameter step 1
fixed. With `fixed_parameters` `None`, the run's variables are the
parameters: the criterion Isabelle's own check applies to them
(`inductive.ML`, `dest_predicate`), so Isabelle accepts them on the
reading they were found on. With `fixed_parameters` recorded, the
recorded names are the parameters, and a refusal is the definition's
failure, never a switch (COMMON.md §5).

The notice, at every evaluation that goes through, while some rule's
premise mentions a predicate: each rule's variable not among the run's
that is a later position's common variable, in position order, and
the constants, in their order; names joined by the framework's
`series` with `and`. The definition goes through all the same:

```
An optimization is possible: `r` is unchanged throughout the rules but is not the first argument of `star`; make it the first argument.
```

```
An optimization is possible: `r` and `s` are unchanged throughout the rules but are not the first arguments of `star`; make them the first arguments.
```

```
An optimization is possible: `r` is unchanged throughout the rules but is not the first argument of `even` and `odd`; make it the first argument.
```

**Step 2, the definition.** One transition on the input slot's state,
through `apply_transition` (MODULE_STRUCTURE §2.4), on the command's
arguments for the parameters, with the monotonicity facts `monos`:

```
Toplevel.local_theory NONE NONE
  (snd o Inductive.add_inductive_cmd true coind cnames_syn pnames_syn specs monos)
```

— the call the command's parser makes (`inductive.ML`,
`gen_ind_decl`), so the evaluation runs what the file runs. `coind` is
true under `coinductive`; `monos` is the recorded facts, by name, under
a record, and none under `None`. The transition refused — a conclusion
that applies no predicate, rules that are not monotone — is the
definition's failure, with Isabelle's messages, unless steps 3 to 6
follow. Isabelle's progress lines, `Proofs for inductive predicate(s)
…`, are `writeln`s, which `apply_transition` does not collect. The
monotonicity proof (`Goal.prove_future`) runs inside the transition,
since no goal of a node's commands forks (EVALUATOR_DESIGN §6), so its
failure is the definition's.

Steps 3 to 6 run only when step 2 is refused, with no record or a
record that no longer works (below); a refusal before step 2 — the
parse, the unused-variable check, step 1 — is the definition's failure
with its own messages. Their decision is recorded: every later
evaluation runs step 2 under the record.

**Step 3, the candidates.** On step 1's reading itself, each rule's
premises, every binder replaced by a fresh variable named apart from the
input context, so that every subterm has a type. A *candidate* is a pair of a function and a position from an
application `h t1 … tn` in them, partial applications included, where
the head `h` is a constant, or a variable the input context fixes, and
not one of the predicates; the application's
type ends in `bool`; and the argument `ti` mentions a predicate and its
type ends in `bool`. `h` is taken at its type at that application. A
`for` parameter of the command, recorded or not, is a variable of the
reading, not one the context fixes, so it is never a head, and a rule
applying it to a predicate stays refused, as Isabelle refuses it.

**Step 4, Isabelle's own set.** A candidate whose head is a constant
heading a rule `A ⟶ B` of `Inductive.get_monos`, `A` and `B` headed by
that constant, is dropped, compared by name: `¬`, `=`, `⟶`, `∧`, `If`
and the rest get nothing.

**Step 5, the facts.** The remaining candidates are grouped by head —
the constant at its application's type, or the fixed variable — and by
the variables the input context fixes that the application carries at
its other positions: one group per head, type instance and such
variables, in the order of first application, its positions the union
over all rules. A group whose head is a constant takes its *equations*:
every entry of `Spec_Rules.retrieve` on the bare constant that is
equational and named, whose name, as the context externs it, reads back
the entry's own theorems, one of whose terms is the constant at a type
of which the application's type is an instance, and on each of whose
theorems Isabelle's `mono` attribute raises nothing; their names go into
`monos`, each once. A group with no equation gets a lemma:

- the statement `P ≤ Q ⟹ h … P … ≤ h … Q …`, the head at its
  application's type applied to as many arguments as it takes at that
  type, so that the conclusion's `≤` is at `bool`; one position gives
  `P` and `Q`, several give `P1`/`Q1`, `P2`/`Q2`, … in position order,
  one premise each, all in one statement;
- an argument that is a variable the input context fixes kept as it is;
  every other argument a fresh variable `c<k>`, `k` its position among
  the contracted arguments below, from 1;
- the variables renamed apart from the context and from the base names
  of the statement's constants;
- the text the statement printed on one line, each variable's type
  printed with its sorts, so that a sorted type variable reads back at
  its sort; the text is what is recorded, run and emitted;
- the name `<first predicate>_mono_`, `<first predicate>_mono_2_`, … in
  record order (COMMON.md §5 reserves the trailing underscore);
- the premises unnamed: AoA's automatic Intro names them `assm1`,
  `assm2`.

What §7's texts name comes from the lemma's left side contracted by the
input context's abbreviations, as the printer contracts it (`L.myg g P`
reads `myg P`): the head as the context externs it — `myorf`, `myg`,
`a.mgf`; `comp` and `case_list` as Isabelle names them —, the positions
among the contracted arguments, and the head's type, kept only when two
lemmas of the record have the same contracted head at different types.

**Step 6, the definition again.** Each lemma's `lemma` transition —
`TAT_Theorem.statement_transition`, `Theorem`'s own, the variables its
fixes and the statement its conclusion, opened as `Theorem` opens its
statement (THEOREM.md §6) — then the admission, in record order: the
*opening function*, one in `TAT_Inductive.ML`, which the evaluation
under a record and both jobs' callbacks use too. `Theorem`'s
undeclared-variable check refuses a recorded lemma whose constant an
upstream change removed: read as a free variable the context does not
fix, the admission would make it schematic, heading a mono rule that
matches every goal, on which Isabelle's monotonicity proof runs
forever. Then step 2's transition with the
facts, the equations' names first. Accepted, its state is the resulting
state; refused, or nothing to add at step 5, the definition fails with
step 2's messages, those of the command as written, which the agent can
act on.

**Under a record.** The opening function, then step 2 with the recorded
facts; accepted, the record stands. A record that works is never decided
again. Refused — the opening or the command, say after an upstream
change removed a recorded equation (`myor` now by `fun`, `myor_def`
gone) — the record no longer works, and the evaluation decides again
from step 2, as with no record; the new record replaces the old one.
Under the empty set the record's run is step 2 itself. This is the one
exception to COMMON.md §5's "never a switch".

**The gaps.** Measured, and left as they are:

- a function whose definition hides a constant needing help (`wrap a =
  myorf a False`) is refused;
- a head that is not monotone and has no usable equation gets a false
  lemma, which the proof construction fails to prove or refutes; so does
  a monotone application whose other argument is a constant made a
  fresh variable (`sel True (ev n)`);
- a head dropped at step 4 whose rule in Isabelle's set does not fit the
  application (`If` at `nat ⇒ bool`, `pred_fun`, `Bex` over a
  comprehension) is refused, with Isabelle's message;
- a position whose type does not end in `bool`, a set, gets nothing: the
  definition is refused;
- two lemmas whose heads print alike at one type and that differ only
  in a kept variable no abbreviation absorbs read the same texts in §7.

**The answer.** A failure writes no state into the resulting slot; the
callback answers the messages, and `_eval_opr` returns `CannotEvaluate`
with them: the node is an obstacle, and its `fixed_parameters` and
`monos` stay what the last evaluation that went through recorded.
Otherwise the callback answers no messages, the parameters it ran, the
notice's variables and the `monos` record, the same or one decided
again; `_eval_opr` stores the parameters and the record and returns `Ready` with the notice, or with
no messages. At theory level these are the steps the hand-written text
takes; inside a `Context` or a concept's block the definition is made in
that context.

## 7. The jobs and the mark

**The jobs**, one callback call each, both opening the lemmas from the
input slot with the opening function before the fork, so that no
transition runs inside the work (EVALUATOR_DESIGN §6):

- `Inductive_Proof_Job` calls `TAT.Inductive.construct` with the input
  slot and `monos`; the work is `TAT_Proof_Obligation`'s construction
  loop over the lemmas' goals, each under its task (below), stopping at
  the first give-up. A lemma is known by its goal, its variables with
  their types and its statement, not by its name, its place in a record
  that may be decided again. The product is one proof per lemma, by its
  goal; `failed_obligation` is the goal of the lemma the run gave up on,
  `None` when the
  run succeeded or failed on no lemma (an error of the engine, an
  interrupt), the header then `No proof was found:`. On success the
  passed check is attached.
- `Inductive_Proof_Check` calls `TAT.Inductive.check` with the input
  slot, `monos` and each lemma's stored proof by its goal, or none; the
  work is the check loop, a lemma without a proof failing it.
- A node whose `monos` records no lemma owes nothing: `construct` and
  automatic construction start nothing on it (COMMON.md §3's `_check()`).
- On an amend that carries the outcome, `failed_obligation` and `monos`
  come from the replaced node.
- A record decided again (§6) may renumber, change or add lemmas: the
  failure block then stands only while the record holds a lemma of the
  goal `failed_obligation` names, under whatever name — or, for a
  failure naming none, while a lemma is owed —, its header None
  otherwise, as `Define`'s is for an obligation no longer open (DEFINE.md
  §7); a lemma that changed or is new has no stored proof, and fails the
  check, which tells the agent to call `construct` again.

**The task.** Each lemma's construction runs under the AoA task
`TAT.monotonicity`, built in ML, its payload the head, the positions and
the head's type or none, in `ascii`; no goal hint, no tactic whitelist,
and AoA's automatic Intro on the goal. Its Python half,
`Monotonicity_Task`, gives the major agent the text below and a worker
nothing; `TAT_Std` registers the name.

**The mark** is `With_Proof_Obligations`'s (COMMON.md §3) with
`Define`'s words: `valid definition`, `invalid definition` and
`unverified definition`, the line reading one of `Define`'s eleven ways
(DEFINE.md §7); a node owing nothing reads `valid definition` once
evaluated.

The texts, the head written as §6 names it. The failed assertion, after
`Failed to prove that ` in the failure block's header; the positions as
ordinals, several joined by `and`; the head with its type when two
lemmas of the record have the same head at different types:

```
`myorf` is monotone in its first argument, as `theory_X.inductive_ev` requires
`myorf` is monotone in its first and second arguments, as `theory_X.inductive_ev` requires
`choose :: bool ⇒ bool ⇒ bool ⇒ bool` is monotone in its second argument, as `theory_X.inductive_ev` requires
```

The refutation sentence:

```
`myorf` may not be monotone in its first argument, which `theory_X.inductive_ev` requires
`choose :: bool ⇒ bool ⇒ bool ⇒ bool` may not be monotone in its second argument, which `theory_X.inductive_ev` requires
```

The owing line, while the line reads `unverified definition`:

```
The definition is unverified until the monotonicity is proven.
```

The task's text, the major agent's, a section ending in a blank line:

```
Your proof goal (given in `proof.yaml`) is to show `myorf` is monotone in its first argument.
Here `≤` on `bool` is implication (`le_bool_def`), and on functions it holds at every argument (`le_fun_def`):
  le_bool_def: P ≤ Q ⟷ P ⟶ Q    for any P Q
  le_fun_def: f ≤ g ⟷ (∀x. f x ≤ g x)    for any f g
```

## 8. What it prints

`print_fields` (PRINT.md §3) writes the definition, and only under
`Recall`; it writes no keyed line, and answers so (PRINT.md §2);
wherever it is called the framework writes the evaluation's messages
after it:

| mode | `print_fields` writes |
| --- | --- |
| `Out_Focus` | nothing |
| `Briefing` | not called |
| `Relative_Focus`, a focus | nothing |
| `Recall`, depth 0 | the constants, the rules each with its `english`, `english` |
| `Recall`, depth 1 and 2 | the constants, the rules |
| `Recall`, depth 3 | nothing |

The constants are one line, as `fixes_text` writes them with the stored
text bare, then ` for ` and the recorded fixed parameters, names alone
— a parameter's type stands first in each predicate's —, when there are
any; each rule one line: its name, `: `, the conclusion,
` if ` and the premises joined by ` and ` when there are premises,
` for ` and its `for_any` less the fixed parameters as `fixes_text`
writes them, bare, when any remain — no quotes. The constants and the
rules stand one level deeper than `english`, a rule's `english` one
level deeper than its rule; all in the `unicode` spelling, assembled
from the stored text without a round trip to Isabelle. The lemmas
`monos` records are never printed, in any mode.

```
- inductive_star (valid definition)
    star :: ('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool for r
    refl: star r x x
      Every element reaches itself
    step: star r x z if r x y and star r y z
      A step of r followed by a path is a path
  The reflexive transitive closure of a relation r
```

A node that draws §6's notice, at depth 1, and one whose rules Isabelle
refused:

```
- inductive_star (valid definition)
    star :: 'a ⇒ 'a ⇒ ('a ⇒ 'a ⇒ bool) ⇒ bool
    refl: star x x r
    step: star x z r if r x y and star y z r
  Notice:
    An optimization is possible: `r` is unchanged throughout the rules but is not the first argument of `star`; make it the first argument.
```

```
- inductive_star (invalid definition)
    star :: ('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool
    refl: star r x x
      Every element reaches itself
    step: r x z if r x y and star r y z
      A step of r followed by a path is a path
  The reflexive transitive closure of a relation r
  Error:
    Ill-formed introduction rule "step"
    ⟦r x y; star r y z⟧ ⟹ r x z
    Conclusion of introduction rule must be an inductive predicate
```

(Isabelle's own message, measured in Isabelle2025-2.)

After the fields the framework writes the evaluation's messages, while
the node is unverified its owing line (§7), and, while its construction
is not started, the line telling the agent to call `construct` (PRINT.md
§2), wherever the node is detailed. A focus in a quickview writes no
field, so there the two lines stand under the mark alone — the first
time the agent sees an `Inductive` owing a proof:

```
- inductive_ev (unverified definition, proof not started)
  The definition is unverified until the monotonicity is proven.
  Call the `construct` tool to run the proof construction.
```

The jobs' blocks have `Proof_Obligation`'s shape (COMMON.md §3), the
construction's header naming the lemma `failed_obligation` names (§7);
a node under `recall` whose lemma about `myorf` the construction did not
prove, and one whose lemma the agent refuted:

```
- inductive_ev (unverified definition, failed to prove)
    ev :: nat ⇒ bool
    zero: ev 0
      Zero is even
    suc: ev (Suc n) if myorf (ev n) (ev n)
      The successor of an even number is even
  The even numbers
  The definition is unverified until the monotonicity is proven.
  Failed to prove that `myorf` is monotone in its first and second arguments, as `inductive_ev` requires:
    The proof agent ran out of its budget before closing the goal.
```

```
- inductive_ev (unverified definition, failed to prove)
    ev :: nat ⇒ bool
    zero: ev 0
      Zero is even
    suc: ev (Suc n) if myimpf (ev n) False
      The successor of an even number is even
  The even numbers
  The definition is unverified until the monotonicity is proven.
  `myimpf` may not be monotone in its first argument, which `inductive_ev` requires:
    myimpf True False is False while myimpf False False is True, so the function is antitone in its first argument.
```

## 9. Id properties

None declared: a leaf's component is the last of every id, and the
framework's defaults stand (MCP_SPECIFICATION §2.1). The component is
the kind and the predicates' names joined by `_and_`,
`inductive_even_and_odd`; a lone predicate named `even_and_odd` bears
the same component as the pair and is refused beside it as a
`DuplicateName`.
