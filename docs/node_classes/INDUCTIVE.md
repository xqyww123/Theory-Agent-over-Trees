# The `Inductive` node class

Status: implemented. The agent-facing wording below is the owner's.

An `Inductive` defines one or more predicates by rules: under the kind
`inductive` as the least predicates that satisfy the rules, under
`coinductive` as the greatest consistent with them. Isabelle proves the
rules monotone by itself from its own set of monotonicity facts; where a
rule applies a function outside that set to a predicate, the evaluation
supplies the missing facts (§6) — the function's definition equation, or
a lemma `P ≤ Q ⟹ h … P … ≤ h … Q …`, which is a proof obligation
(INDEX.md), proved by the class's proof construction (§7). It is a
`Leaf` of the plugin `Isabelle_Std`, a `Defining_Constants` (COMMON.md
§4) and so a `With_Proof_Obligations` (COMMON.md §3): its Python half is `isabelle_theory_agent/std/inductive.py`, its ML
half `Isabelle_Std/ML/TAT_Inductive.ML`. Its agent-facing wording lives
here — the `description` texts of its construct schema (§3), the
sentences of its field check (§4) and of its notice (§6), the words on its line, the failure and
refutation sentences, the owing line and the task's text (§7) — pinned
by the baseline tests the way DEFINE.md's are.

Kinds: `inductive` and `coinductive`, the two commands sharing one
syntax and one implementation (`Inductive.gen_add_inductive_abbrevs_cmd`),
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
| `inductive_rules` | `list[Inductive_Rule]` (§2), non-empty: each a `name`, `IsaTerm`, and a `statement`, statement.py's `Statement` (THEOREM.md §2), its premises without names | authored |
| `fixed_parameters` | `list[IsaTerm] \| None`: the names of the arguments the command fixes with `for`, in order, empty when it fixes none; `None` until an evaluation has recorded them — found by every evaluation that goes through and recorded for the file alone (§6, COMMON.md §5); stored, since the command is written from a loaded forest (COMPILATION.md §3), and read back with `rows.get`, so that a missing row is refused at start (`TAT_StartupError`) | recorded |
| `monos` | `Monos \| None`: the monotonicity facts the evaluation supplied (§6) — the equations' names, `list[IsaTerm]`, and the lemmas, `list[Mono_Lemma]`, the empty set when the definition needed none; `None` until an evaluation has recorded them — recorded by the first evaluation that goes through and run as recorded by every later one while it works, decided again when it no longer does (§6); carried with the outcome by an amend (§4); stored, read back with `rows.get` | recorded |
| `goal_hashes` | the hash of each lemma's goal, in record order, recorded with `monos` (§6); none before any evaluation; `With_Proof_Obligations`'s, stored by it (COMMON.md §3) | recorded |
| `failed_obligation` | `str \| None`: the goal of the lemma the construction's last run did not prove — its variables with their types and its statement, `Mono_Lemma.goal()` —, set by every run from its report (§7); stored, read back with `rows.get` | recorded |
| `subscript_syntaxes` | `list[IsaTerm \| None] \| None`: for each constant, how it is written with the structure of the concept's block that defines it, or none (COMMON.md §4); `None` until an evaluation has recorded them, set by every evaluation that goes through (§6); stored, read back with `rows.get` | recorded |

A `Mono_Lemma` is a lemma's `name`, its `statement` and its `variables`
(`list[Variable]`, each typed) as the evaluation printed them, and what
the texts of §7 name: the `head`, the `positions` (`list[int]`, from 0)
and the head's `type`, or none; every piece of Isabelle text an
`IsaTerm`. `Monos` gives the facts as the command's `monos` clause
cites them (§5), in record order, the equations first.

What the last evaluation reported travels on the status the evaluation
hook returns, as for every class (COMPILATION.md §4): `CannotEvaluate
(messages)` when the definition failed, `Ready` when it went through,
with §6's messages when there are any.

The class owns no slot beyond the resulting one: a lemma's goal is
opened again from the input slot in each job's callback (§7). Its jobs
and its `_unfinished` are `With_Proof_Obligations`'s (COMMON.md §3), so a node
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
    {"name": "refl", "statement": {"english": "Every element reaches itself",
     "for_any": [{"name": "r"}, {"name": "x"}], "conclusion": "star r x x"}},
    {"name": "step", "statement": {"english": "A step of r followed by a path is a path",
     "for_any": [{"name": "r"}, {"name": "x"}, {"name": "y"}, {"name": "z"}],
     "premises": [{"term": "r x y"}, {"term": "star r y z"}], "conclusion": "star r x z"}}
  ]
}
```

A rule is its name and the plugin's `Statement` (THEOREM.md §2): its
variables, its premises and its conclusion, never `⟹` or `⋀` written by
the agent. Isabelle's rule syntax names no premise, so a rule's premises
are kept without the names the agent may give them. Every variable a
rule uses, a fixed parameter such as `r` included, is declared in its
own `for_any` (§6). The conclusion
applies one of the predicates; Isabelle refuses a rule whose conclusion
does not (§6, §8).

A premise of the second form, `{structure, concept, use_syntax}`
(THEOREM.md §2), is a premise of its rule, the concept's predicate of
the structure. Where `use_syntax` is true it marks the structure, an
implicit structure of that rule alone, so that a bare symbol or name the
concept provides is read as the structure's there
(CONCEPT_DESIGN_D_NOTATION.md 4.8). Each rule marks its own. The subset
of a group generated by a set:

```json
{
  "kind": "inductive",
  "english": "The subset of a group generated by A",
  "constants": [{"name": "gen", "type": "'a group ⇒ 'a set ⇒ 'a ⇒ bool"}],
  "inductive_rules": [
    {"name": "base", "statement": {"english": "Every element of A is generated",
     "for_any": [{"name": "G"}, {"name": "A"}, {"name": "x"}],
     "premises": [{"structure": "G", "concept": "'a group", "use_syntax": true}, {"term": "x ∈ A"}],
     "conclusion": "gen G A x"}},
    {"name": "mult", "statement": {"english": "The product of two generated elements is generated",
     "for_any": [{"name": "G"}, {"name": "A"}, {"name": "x"}, {"name": "y"}],
     "premises": [{"structure": "G", "concept": "'a group", "use_syntax": true}, {"term": "gen G A x"},
                  {"term": "gen G A y"}],
     "conclusion": "gen G A (x * y)"}}
  ]
}
```

`kind`, `english`, `constants` and `inductive_rules` are required, in a
rule `name` and `statement`, and in a statement `english` and
`conclusion`. `gen` reads the constants as `Define`'s `gen` does
(DEFINE.md §2), each rule's statement by statement.py's `statement_of`
(THEOREM.md §2), its premises' names then dropped, and the node's
`english` through `normalised` (COMMON.md §2): every piece of Isabelle
text is normalised once, when the construct is accepted.

The class's construct schema:

```jsonc
{
  "type": "object",
  "description": "inductive/coinductive predicate definition: defining the predicate as the least one that satisfies the provided inductive rules, or the greatest one consistent with the provided coinductive rules. Example: inductive star :: \"('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool\" where refl: \"star r x x\" for r x | step: \"star r x z\" if \"r x y\" \"star r y z\" for r x y z",
  "properties": {
    "kind":            { "type": "string", "enum": ["inductive", "coinductive"] },
    "english":         { "type": "string", "description": "what is defined, in English" },
    "constants":       { "type": "array", "minItems": 1, "items": { "$ref": "#/$defs/Constant" },
                         "description": "the predicates defined; several for mutually inductive predicates" },
    "inductive_rules": { "type": "array", "minItems": 1,
                         "items": { "type": "object",
                                    "properties": {
                                      "name":      { "type": "string", "description": "the rule's name. Example: step" },
                                      "statement": { "$ref": "#/$defs/Statement" } },
                                    "required": ["name", "statement"], "additionalProperties": false },
                         "description": "Example: the above \"step\". An optimization: when an argument of the predicates is unchanged throughout the rules, such as the `r` in `star r x y`, make it the first argument under the same name in every rule." }
  },
  "required": ["kind", "english", "constants", "inductive_rules"],
  "additionalProperties": false,
  "$defs": {
    ...CONSTANT_DEFS,    // Constant
    ...STATEMENT_DEFS,   // Variable, Statement
    ...MIXFIX_DEFS       // Mixfix
  }
}
```

A rule is written in place in `inductive_rules`, not defined in
`$defs`. `CONSTANT_DEFS` and `MIXFIX_DEFS` are COMMON.md §4's,
`STATEMENT_DEFS` THEOREM.md §2's. What the node keeps of a rule is
`Inductive_Rule`, its name and its `Statement`.

What the class does not take: the `for` clause, which the evaluation
decides (§6); `inductive_set` and `coinductive_set`, a set being the
predicate's `{x. P x}` (INDEX.md §3); `monos`, which the evaluation
supplies (§6); attributes on a rule, such as `[intro]`; and an
abbreviation among the rules, which Isabelle's command accepts as an
`≡` clause and which `Abbreviation` makes instead.

## 3. Descriptions

The class:

```
inductive/coinductive predicate definition: defining the predicate as the least one that satisfies the provided inductive rules, or the greatest one consistent with the provided coinductive rules. Example: inductive star :: "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool" where refl: "star r x x" for r x | step: "star r x z" if "r x y" "star r y z" for r x y z
```

`english`, `constants`, `inductive_rules` and a rule's `name`:

```
what is defined, in English
the predicates defined; several for mutually inductive predicates
Example: the above "step". An optimization: when an argument of the predicates is unchanged throughout the rules, such as the `r` in `star r x y`, make it the first argument under the same name in every rule.
the rule's name. Example: step
```

`the above "step"` points to the rule `step` in the class's example.
A rule's `statement` carries none. The descriptions of `Constant` and
`Mixfix` are COMMON.md §4's, those of `Statement` and `Variable`
THEOREM.md §3's, pinned there alone.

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
checks and with their sentences (COMMON.md §5): two constants the same
name, or a constant whose `type` is blank or holds `_`, by
`check_constants` (COMMON.md §4); a rule's `name` not an Isabelle
identifier, or two rules the same name, by `check_identifier` with
`in_term` false over the rule names — a fact's name, which may end with
an underscore —; each rule's statement, by statement.py's
`check_statement` under `inductive_rules[i].statement` — a `for_any`
variable's name or a repeat, then its type holding `_`; an
abbreviation's name not a schematic variable or a repeat; a premise's
`concept` holding `_`, the premises having no names to check. With every constant's type
written in full, no rule gives another a type, so each rule read alone in
its clause's context reads as it does in the command (§6). A rule's name is
a binding the evaluation passes unparsed, so the check is the class's,
never left to Isabelle. Whether the rules parse and type, whether each conclusion
applies a predicate, and whether the rules are monotone are Isabelle's
business at evaluation (MODULE_STRUCTURE §4.1).

The sentences, the plugin's shared ones:

```
The field `constants[1].name` repeats `even`.
The field `constants[0].type` must not be blank.
The field `inductive_rules[1].name` must be an Isabelle identifier: it starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
The field `inductive_rules[1].name` repeats `refl`.
```

THEOREM.md §4's for a `for_any` variable, under
`inductive_rules[i].statement.for_any[j].name`, and for an abbreviation's
name, under `inductive_rules[i].statement.abbrevs[j].name`.

`Inductive`'s `goal_structure()` is `constants` — names, types and
syntaxes, each as `Variable_With_Syntax`'s wire — and each rule's
conclusion, its premises, each its proposition and whether it is marked
(THEOREM.md §2), its `for_any`, and its abbreviations, each its name
and its term, by `Statement.structure()`, each
`IsaTerm` as its `ascii`: what Isabelle receives, and so
what decides the lemmas of §6. Not the rules' names: the lemmas stand before
the command, so no proof of one can cite a rule. `_carries_job_from(old)`
is `With_Proof_Obligations`'s, `old.goal_structure() ==
self.goal_structure()` (COMMON.md §3): on an amend, a changed constant
or a rule's changed `for_any`, premises, conclusion or abbreviations
discards the stored proofs and starts the node with `monos` `None`; a renamed rule,
a changed `kind` or a changed `english`, the node's or a rule's, keeps
the proofs, `monos` and `failed_obligation`. `fixed_parameters` and
`subscript_syntaxes` are `None` on every amend's node.

## 5. Emission

The node emits, when its `can_emit` holds — `Inductive` keeps the
framework's default (COMPILATION.md §3) — the `text` line, the lemmas
`monos` records, then the command; a node needing no fact:

```
text ‹Inductive ‹star›. The reflexive transitive closure of a relation r.›
inductive star :: "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool" for r where
  refl: "star r x x" for x
    ―‹Every element reaches itself.›
| step: "star r x z" if "r x y" "star r y z" for x and y and z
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
| suc: "ev (Suc n)" if "myorf (ev n) (ev n)" "myor (ev n) False" for n
    ―‹The successor of an even number is even.›
monos myor_def ev_mono_
```

A node whose rules have a marked premise (§2):

```
text ‹Inductive ‹gen›. The subset of a group generated by A.›
inductive gen :: "'a group ⇒ 'a set ⇒ 'a ⇒ bool" for G and A where
  base: "gen G A x" if "group (G :: 'a group)" (structure) "x ∈ A" for x
    ―‹Every element of A is generated.›
| mult: "gen G A (x * y)" if "group (G :: 'a group)" (structure) "gen G A x" "gen G A y" for x and y
    ―‹The product of two generated elements is generated.›
```

A node whose rule has an abbreviation:

```
text ‹Inductive ‹path›. The non-empty paths along the edges E.›
inductive path :: "('a × 'a) set ⇒ 'a list ⇒ bool" for E where
  single: "path E [x]" for x
    ―‹A single vertex is a path.›
| cons: "path E (x # ?p)" if "(x, hd ?p) ∈ E" "path E ?p" for x and y and ys abbrevs ?p = "y # ys"
    ―‹An edge followed by a path is a path.›
```

- The `text` line's lead: the kind capitalised and the predicates'
  names, each in a cartouche, joined by `and`, `Inductive ‹star›.`,
  `Coinductive ‹bisim›.`, `Inductive ‹even› and ‹odd›.`; the line is
  COMMON.md §2's.
- Between the `text` line and the command, each lemma `monos` records,
  in record order, in `Theorem`'s long form (THEOREM.md §5) — `lemma`,
  its name, `fixes` and its variables each with its type, `shows` and
  its statement — and the terminal proof `proof_text(out, goal)`: for
  every lemma when the proof stands, its proof by `stored_proof` under
  the lemma's goal's hash or its `ID<N>`, `sorry` for every one
  otherwise (COMMON.md §3).
- The command: the kind, then the constants as `fixes_text` writes them
  (COMMON.md §4); then, when `fixed_parameters` is non-empty, `for` and
  the fixed parameters as `fixes_text` writes them, each with the first
  type a rule's `for_any` gives it, or none; then `where`.
- The rules, each on its own line indented two spaces, the second and
  later led by `| `: the rule's name and `:`, the conclusion; `if` and
  the premises when there are premises, a premise of the second form as
  its proposition, then `(structure)` where it sets `use_syntax`, as in a
  lemma (THEOREM.md §5); `for`
  and the rule's `for_any` less the fixed parameters as `fixes_text`
  writes them, when any remain — `for x :: "'a" and y :: "'a"`; then
  `abbrevs` and the rule's abbreviations as `abbrevs_text` writes them,
  when it has any (THEOREM.md §5).
- Under each rule, indented four spaces, its statement's `english` as a formal
  comment: `―` before `english_cartouche`'s text (COMMON.md §2), as a
  concept's axiom carries its statement's. After the rule, so that no
  comment stands between `|` and a rule's name.
- After the rules, `monos` and `Monos`'s fact names, the equations'
  first, when there are any; under the empty set no `monos` line, which
  Isabelle would refuse bare. Inside a `Concept_Block` — a concept's
  block, a concept's or an instance's context reopened by a
  `ConceptContext` — each lemma is cited in its local form,
  `ev_mono_[of_concept]` (§6, step 2).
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
`Inductive._opr_call` sends the class's callback `TAT.Inductive.evaluate`
the input slot, the resulting slot, and its `message()`: `kind`, the
rule names, `goal_structure()` (§4), the recorded `monos`, then the
`concept` of each premise of the second form, its path and its text, by
statement.py's `concept_fields` — each `IsaTerm` as its `ascii`, a
rule's `for_any` as names with types or none; `monos` `None` before any
evaluation. The recorded `fixed_parameters` are not sent. A test pins
the message's order. The callback's
whole run is one `operation'` into the resulting slot (MODULE_STRUCTURE
§2.5).

**The command's arguments**, for a list of parameters, built from the
message: `cnames_syn`, the constants as `TAT_Mixfix.fixes` reads them;
`pnames_syn`, the parameters, each with the first type a rule's
`for_any` gives it, or none, and `NoSyn`; `specs`, each rule's name, its
conclusion's and premises' text, and its `for_any` less the parameters;
`abbrevss`, each rule's abbreviations by `TAT_Theorem.abbrevs_of`, none
for a rule without. A marked premise carries the structure mark in its
input, as `(structure)` after it in the file does and as `Theorem`'s
does (THEOREM.md §6, `TAT_Theorem.marked`): step 1 and the command read
it alike, and it governs its rule alone, a structure that is a
parameter included (CONCEPT_DESIGN_D_NOTATION.md 4.8).

**The concept check**, before anything else: each premise's `concept`
that is not a concept's type, by `TAT_Theorem.concept_messages`
(THEOREM.md §6), refuses the definition with THEOREM.md §6's sentence,
its path `inductive_rules[i].statement.premises[k].concept`.

**The parse.** On the command's arguments for no parameters, each rule's
conclusion and premises are parsed, never checked, as the command
parses them, by Isabelle's own step,
`Specification.parse_multi_specs_abbrevs (cnames_syn @ pnames_syn)
specs abbrevss`: each rule in its own context, its abbreviations
substituted. A parse that fails is the definition's failure, with
Isabelle's messages.

**Step 1, the rules read.** In the input state's local theory,
`Specification.read_multi_specs_abbrevs (cnames_syn @ pnames_syn) specs
abbrevss`, on the command's arguments for no parameters — the command's
own reading (`inductive.ML`,
`gen_add_inductive_abbrevs_cmd`) in the default mode, the mode
`gen_add_inductive` checks the rules in before judging them — reads
every rule, each closed over its own variables (`specification.ML`,
`close_form`). A read that fails is the definition's failure, with
Isabelle's messages; it fails exactly where the file's command fails.
THEOREM.md §6's messages on what no structure reads follow them
(`TAT_Theorem.refusal_messages`), for each rule they concern, in the
rules' order, the path `inductive_rules[i].statement`, each rule's
parses in the context of its clause, which
`Specification.parse_multi_specs_abbrevs` returns beside them; the
second form comes only when the node names a concept's type in a
premise's `concept`, a constant's `type` or a `for_any` variable's
`type`:

```
In the field `inductive_rules[1].statement`, `*` is not read as a structure's: the statement has no premise with `use_syntax` true. If you mean a structure's, give it such a premise, or write the subscript, e.g. `*⇘...⇙`.
```

**The variable checks**, before the detection, refuse the definition
with the messages of both, the undeclared variables' first, followed by
THEOREM.md §6's first form (`TAT_Theorem.structure_messages`).

Isabelle closes every free name of a rule, so a misspelt name, or a
concept's name without its structure premise, would become a universally
quantified variable without a word. A variable a rule uses and its
`for_any` does not declare is refused, one line per rule in the rules'
order, the variables of a line in alphabetical order:

```
Undeclared variable `is_evn` in `inductive_rules[1]`: if it is a variable, declare it in that rule's `for_any`.
Undeclared variables `x` and `y` in `inductive_rules[1]`: declare each one that is a variable in that rule's `for_any`.
```

It is judged on step 1's reading, since the parse still shows a name the
structure provides as a free variable: undeclared in a rule are the
names of the binders its closing added that are free in its parse — a
`_` is not —, less its `for_any`, by `TAT_Theorem.closed_variables`. The
detection below finds a rule's variables by the same function. The sentences' head and list are
TAT_Theorem.ML's (THEOREM.md §6).

A variable of a rule's `for_any` that is not a free variable of that
rule's parse is refused with COMMON.md §4's one message, its paths
`inductive_rules[i].statement.for_any`.

The parse has the rule's abbreviations substituted, so both checks count
a variable that an abbreviation the rule uses writes as the rule's, and
one that only an unused abbreviation writes as nowhere.

**The fixed parameters and the notice**, on that reading. An
*occurrence* is one of the constants together with all the arguments it
is applied to, none included, in a conclusion or a premise. A position's
*common variable* is the variable every occurrence of every predicate
carries at that position, the same by name and by its read `typ`,
compared with `=`; a position has none when some predicate has no
occurrence, some occurrence has fewer arguments, or two occurrences
differ there. The *run* is the longest
run of leading positions whose common variables are all different,
each a rule's variable — one the rule's closing binds that is free in
its parse: not one its conclusion's own `⋀` binds, nor a `_`'s, nor one
the context fixes, such as a concept's structure `𝒮` in its block. The
run's variables are the parameters: the criterion Isabelle's own check
applies to them (`inductive.ML`, `dest_predicate`), so Isabelle accepts
them: they are the same variables at the same positions. They are found
at every evaluation, so they follow the reading: under an input
abbreviation `same r ≡ r`, a premise `star (same r) y z` leaves `r` a
parameter, and under a definition of `same` it does not; the record is
for the file alone (COMMON.md §5).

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
  (snd o Inductive.gen_add_inductive_abbrevs_cmd Inductive.add_ind_def true coind
    cnames_syn pnames_syn specs abbrevss monos)
```

— the call the command's parser makes (`inductive.ML`,
`gen_ind_decl`), so the evaluation runs what the file runs. `coind` is
true under `coinductive`; `monos` is the recorded facts, by name, under
a record, and none under `None`. In a concept's block a fact is bound in
its global form, `ev_mono_` as `monoid ?𝒮 ⟹ P ≤ Q ⟹ …`
(CONCEPT_DESIGN_A_DECLARATION.md 7.3), whose concept premise Isabelle's
monotonicity proof leaves open; in an instance's context likewise, with
the proposition the instance's header assumes as a premise where it
assumes one (CONCEPT_CONTEXT.md §6), `concept (capped ?n) ⟹ P ≤ Q ⟹ …`,
left open too. Either way the definition is refused. In either place
(`Concept_Package.place_of` is not `Outside`) a lemma is cited in its local
form, by the attribute `of_concept` beside its name,
`ev_mono_[of_concept]`, in the file too (§5). The record holds the plain
name. An equation needs no attribute. The transition refused — a conclusion
that applies no predicate, rules that are not monotone — is the
definition's failure, with Isabelle's messages, unless steps 3 to 6
follow. Isabelle's progress lines, `Proofs for inductive predicate(s)
…`, are `writeln`s, which `apply_transition` does not collect. The
monotonicity proof (`Goal.prove_future`) runs inside the transition,
since no goal of a node's commands forks (EVALUATOR_DESIGN §6), so its
failure is the definition's.

Steps 3 to 6 run only when step 2 is refused, with no record or a
record that no longer works (below); a refusal before step 2 — the
concept check, the parse, step 1, the variable checks — is the definition's failure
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
`for` parameter of the command is a variable of the
reading, not one the context fixes, so it is never a head, and a rule
applying it to a predicate stays refused, as Isabelle refuses it.

**Step 4, Isabelle's own set.** A candidate whose head is a constant
heading a rule `A ⟶ B` of `Inductive.get_monos`, `A` and `B` headed by
that constant, is dropped, compared by name: `¬`, `=`, `⟶`, `∧`, `If`
and the rest get nothing.

**Step 5, the facts.** An argument is *kept* when it has variables and
the input context fixes them all: `𝒮` in a concept's block, or
`group.monoid 𝒮`, the structure a function of `monoid` takes in `group`'s
block. The remaining candidates are grouped by head — the constant at its
application's type, or the fixed variable — and by the kept arguments of
the application: one group per head, type instance and kept arguments, in
the order of first application, its positions the union over all rules.
A group whose head is a constant takes its *equations*:
every equational and named entry of `Spec_Rules` whose term is the
constant, alone or applied to what its definition depends on — the
structure of a concept's block, a variable a context fixes —, at a type
of which the application's type is an instance; whose name reads back
theorems of which the entry's own are instances (`Pattern.matches`); and
on each of whose theorems Isabelle's `mono` attribute raises nothing. The
names that read back go into `monos`, each once. A name is tried as the
context externs it, then without the qualifier `local`: in a concept's
block Isabelle enters a definition as `local.both_def`, for the term
`both 𝒮`, and binds its fact as `both_def`, for every structure. A group
with no equation gets a lemma:

- the statement `P ≤ Q ⟹ h … P … ≤ h … Q …`, the head at its
  application's type applied to as many arguments as it takes at that
  type, so that the conclusion's `≤` is at `bool`; one position gives
  `P` and `Q`, several give `P1`/`Q1`, `P2`/`Q2`, … in position order,
  one premise each, all in one statement;
- a kept argument as it is, so that what the concept's block assumes of
  `𝒮` can prove the lemma; every other argument a fresh variable `c<k>`,
  `k` its position, from 1;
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
input context's abbreviations, as the printer contracts it, so that they
name what the goal shows: with `orf' a b` an abbreviation of `myorf b a`,
the first argument of `orf'`, not the second of `myorf`. They name the
head as the context externs it, the positions among the contracted
arguments, in their order, and the head's type only when two lemmas of
the record have the same contracted head at different types. A
function that a concept's block defines and that uses `𝒮` is no
abbreviation: the texts name it in full and count `𝒮` as its first
argument, so that `inside P x` in the block reads `monoid.inside`,
monotone in its second argument.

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
  in a kept argument no abbreviation absorbs read the same texts in §7.

**The answer.** A failure writes no state into the resulting slot; the
callback answers the messages, and `_opr_answer` returns `CannotEvaluate`
with them: the node is an obstacle, and its `fixed_parameters` and
`monos` stay what the last evaluation that went through recorded.
Otherwise the callback answers no messages, the parameters it ran, the
notice's variables, the `monos` record, the same or one
decided again, each constant's subscript syntax or none, read from
the state after the definition (COMMON.md §4), THEOREM.md §6's
messages on what no structure reads, and the hashes of the record's
lemmas' goals in record order, each goal as the opening function opens
it; `_opr_answer` stores the parameters, the
record, the syntaxes and the hashes, in `goal_hashes`, and returns
`Ready` with those messages, then the notice when there are variables
for it, `READY_CLEAN` when there is neither. Whether the stored check
still answers is COMMON.md §3's comparison of the open obligations —
the lemmas' goals — and their goals' hashes. At theory level these
are the steps the hand-written text takes; inside a `Context` or a concept's block the definition is made in
that context. When a rule of a definition in a concept's block uses `𝒮`,
every predicate of the definition takes `𝒮` as its first argument,
Isabelle making them all from one fixed point, and so has a subscript
syntax, `even` and `odd` both where only one of them mentions `𝒮`; when
no rule uses it, none has one.

## 7. The jobs and the mark

**The jobs** are `Proof_Job` and `Proof_Check` (COMMON.md §3), over
callbacks of the class's own, which open the lemmas from the
input slot with the opening function before the fork, so that no
transition runs inside the work (EVALUATOR_DESIGN §6):

- `open_obligations()` answers the recorded lemmas, each by its goal. A
  lemma is known by its goal, its variables with
  their types and its statement, not by its name, its place in a record
  that may be decided again.
- `construct_call()` gives `TAT.Inductive.construct` the input
  slot and `monos`; the work is the construction loop over the lemmas'
  goals, each under its task (below).
- `check_call()` gives `TAT.Inductive.check` the input
  slot, `monos` and each lemma's stored proof, or none.
- A node whose `monos` records no lemma owes nothing: `construct` and
  automatic construction start nothing on it (COMMON.md §3's `_check()`).
- On an amend that carries the outcome, `failed_obligation` and `monos`
  come from the replaced node.
- A record decided again (§6) may renumber, change or add lemmas: the
  failure block then stands only while the record holds a lemma of the
  goal `failed_obligation` names, under whatever name, or, for a
  failure naming none, while a lemma is owed (COMMON.md §3); a lemma that changed or is new has no stored proof, and fails the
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
evaluated. In a quickview the subscript syntaxes the agent has not seen
follow the words (COMMON.md §4).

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
Your proof goal is to show `myorf` is monotone in its first argument.
Here `≤` on `bool` is implication (`le_bool_def`), and on functions it holds at every argument (`le_fun_def`):
  le_bool_def: P ≤ Q ⟷ P ⟶ Q    for any P Q
  le_fun_def: f ≤ g ⟷ (∀x. f x ≤ g x)    for any f g
```

## 8. What it prints

`print_fields` (PRINT.md §3) writes the definition; it writes no keyed
line, and answers so (PRINT.md §2); in every mode but the briefing the
framework writes the evaluation's messages after it:

| mode | `print_fields` writes |
| --- | --- |
| `Out_Focus` | not called |
| `Briefing` | not called |
| `Relative_Focus`, a focus | the constants, `english`; called only while the agent has seen neither the fields nor this print (PRINT.md §4) |
| `Recall`, depth 0 and 1 | the constants, the rules each with its `english`, `english` |
| `Recall`, depth 2 and 3 | not called |

A focus leaves out the rules, so its `shows_every_field` is false: only
`recall` counts as reading the node.

The constants are one line, as COMMON.md §4 writes them with their
subscript syntaxes. Each rule is its name, `: ` and its statement as
`Statement.lines` writes a lemma's (THEOREM.md §8): the conclusion on the
rule's line; under it `if` and the premises, one a line and with no
name, a premise of the second form its proposition, then the mark where
it sets `use_syntax`; then
one `for` line, the rule's whole `for_any` joined by `and`; then one
`abbrevs` line where the rule has abbreviations, as THEOREM.md §8 writes
it; every premise, type and term but an abbreviation's name through
`print_name` (SESSION_AND_THEORY §2). A fixed parameter
stands in a rule's `for` like every variable, since an amend must resend
it; which parameters the evaluation fixed is not shown. The constants
and the rules stand one level deeper than `english`, a rule's `if`,
`for` and `abbrevs` lines and its statement's `english` one level deeper than its
rule; all in the `unicode` spelling, assembled from the stored text
without a round trip to Isabelle. An amend is written from what `recall`
shows, and from a premise of the second form its fields are read back,
`use_syntax` from the mark. A premise printed without the mark reads
back as the ordinary premise of that term, which the rule sends and
writes as it does the second form with `use_syntax` false, so the goal
structure is the same. The lemmas `monos` records are never printed, in
any mode.

```
- inductive_star (valid definition)
    star :: "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool"
    refl: star r x x
      for r and x
      Every element reaches itself
    step: star r x z
      if "r x y"
         "star r y z"
      for r and x and y and z
      A step of r followed by a path is a path
  The reflexive transitive closure of a relation r
```

```
- inductive_gen (valid definition)
    gen :: "'a group ⇒ 'a set ⇒ 'a ⇒ bool"
    base: gen G A x
      if "group (G :: 'a group)" ⟦structure⟧
         "x ∈ A"
      for G and A and x
      Every element of A is generated
    mult: gen G A (x * y)
      if "group (G :: 'a group)" ⟦structure⟧
         "gen G A x"
         "gen G A y"
      for G and A and x and y
      The product of two generated elements is generated
  The subset of a group generated by A
```

A node in the block of a concept `monoid`, its predicate written with an
infix:

```
- concept_monoid.inductive_dvd (valid definition)
    dvd :: "'a ⇒ 'a ⇒ bool" (infix "≼" 50, subscript syntax "≼⇘𝒮⇙")
    refl: x ≼ x
      if "x ∈ carrier"
      for x
      Every element divides itself
    step: x ≼ y * z
      if "x ≼ y"
         "z ∈ carrier"
      for x and y and z
      A divisor of y divides a multiple of y
  Divisibility in a monoid
```

The same node in a quickview, the first time the agent sees it after its
evaluation, and every later time:

```
- concept_monoid.inductive_dvd (valid definition, subscript syntax "≼⇘𝒮⇙")
```

```
- concept_monoid.inductive_dvd (valid definition)
```

At a quickview's focus once the agent's context was replaced, one time:

```
- concept_monoid.inductive_dvd (valid definition)
    dvd :: "'a ⇒ 'a ⇒ bool" (infix "≼" 50, subscript syntax "≼⇘𝒮⇙")
  Divisibility in a monoid
```

A node that draws §6's notice, at depth 1, and one whose rules Isabelle
refused:

```
- inductive_star (valid definition)
    star :: "'a ⇒ 'a ⇒ ('a ⇒ 'a ⇒ bool) ⇒ bool"
    refl: star x x r
      for r and x
      Every element reaches itself
    step: star x z r
      if "r x y"
         "star y z r"
      for r and x and y and z
      A step of r followed by a path is a path
  The reflexive transitive closure of a relation r
  Notice:
    An optimization is possible: `r` is unchanged throughout the rules but is not the first argument of `star`; make it the first argument.
```

```
- inductive_star (invalid definition)
    star :: "('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool"
    refl: star r x x
      for r and x
      Every element reaches itself
    step: r x z
      if "r x y"
         "star r y z"
      for r and x and y and z
      A step of r followed by a path is a path
  The reflexive transitive closure of a relation r
  Error:
    Ill-formed introduction rule "step"
    ⟦r x y; star r y z⟧ ⟹ r x z
    Conclusion of introduction rule must be an inductive predicate
```

(Isabelle's own message, measured in Isabelle2026.)

After the fields the framework writes the evaluation's messages, while
the node is unverified its owing line (§7), and, while its construction
is not started, the line telling the agent to call `construct` (PRINT.md
§2), wherever the node is detailed. At a focus in a quickview the
messages stand while the agent has not seen them (PRINT.md §4). The
quickview of a node the agent has just written, owing a proof, the first
the agent sees of the class:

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
    ev :: "nat ⇒ bool"
    zero: ev 0
      Zero is even
    suc: ev (Suc n)
      if "myorf (ev n) (ev n)"
      for n
      The successor of an even number is even
  The even numbers
  The definition is unverified until the monotonicity is proven.
  Failed to prove that `myorf` is monotone in its first and second arguments, as `inductive_ev` requires:
    The proof agent ran out of its budget before closing the goal.
```

```
- inductive_ev (unverified definition, failed to prove)
    ev :: "nat ⇒ bool"
    zero: ev 0
      Zero is even
    suc: ev (Suc n)
      if "myimpf (ev n) False"
      for n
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
