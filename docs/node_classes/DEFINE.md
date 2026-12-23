# The `Define` node class

Status: proposed 2026-10-14, from the design discussion of 2026-10-10 to
2026-10-14 (the owner's rulings in the session `Define`); the
agent-facing wording below is the owner's, the mark's three states, the
owing line, the failure header and the layout of §8 ruled on 2026-10-17;
implemented on 2026-10-17; revised 2026-10-24 with the `Inductive`
design (INDUCTIVE.md): §2–§4's `Constant` moved to COMMON.md §4, read by
`constants_of`; implemented on 2026-10-28.

A `Define` defines one or more constants by equations, each of which may
hold under conditions, and lets Isabelle
choose how: a plain `definition` when the equations are one non-recursive
equation, `fun` when the equations are a recursive function whose
pattern completeness and termination Isabelle proves by itself, and
`function (sequential, no_partials)` or plain `function` with
`termination` otherwise, where what Isabelle could not prove by itself is
a proof obligation (INDEX.md). It
never proves one in the tree (ARCHITECTURE §2.1): the evaluation admits
each obligation, the construction job, the proof construction, finds the
proofs — one AoA call per obligation, since each is proved at its own
command and replayed at its own `by aoa` —, the evaluation job, the proof
check, replays them in the current context, and the emitted theory
carries each as `by aoa`. It is a `Leaf` of the plugin `Isabelle_Std`
deriving from the plugin's `Defining_Constants` (COMMON.md §4), the
base of the classes whose commands define constants, a
`With_Proof_Obligations` (COMMON.md §3) — `class
Define(Defining_Constants, Leaf)` — and not from `Proof_Obligation`, which serves one command opening one goal: `Define`'s commands
open up to two goals, on two commands, and its common forms open none.
Its jobs, `Define_Proof_Job` and `Define_Proof_Check`, derive from
`Proof_Obligation`'s `Proof_Job` and `Proof_Check` and run their work
once per obligation (§7). Its Python half is
`isabelle_theory_agent/std/define.py`, its ML half
`Isabelle_Std/ML/TAT_Define.ML`; the two AoA tasks it runs its
constructions under are registered in the plugin's theory `TAT_Std`,
which every theory of the forest imports (§7). Its agent-facing wording
lives here — the `description` texts of its construct schema (§3), the
sentences its field check renders (§4), the words on its line and its
owing line (§7), and what its AoA calls tell the proof agent (§7) — pinned by the
baseline tests the way TYPEDEF.md's are.

One kind, `definition`, whatever the form: the three commands are not
the agent's choice but the evaluation's, recorded as `form` (§1, §6),
and the kind heads the id component: `definition_fib`, and for
several constants `definition_even_and_odd` (§9). `abbreviation` is a
class of its own, `Abbreviation`, not a form of `Define`: an
abbreviation defines no constant and opens no obligation (INDEX.md's row
is updated with this document).

## 1. Fields

| Field | Type | |
| --- | --- | --- |
| `english` | what is defined, `str` | authored |
| `constants` | `list[Variable_With_Syntax]` (§2; COMMON.md §4), non-empty: each a `name`, `IsaTerm`, in the id grammar without hyphens — a letter, then letters, digits, underscores and primes, not ending in an underscore (MCP_SPECIFICATION §2); one outside it is refused with the grammar's own sentence, as a `Typedef`'s `type_name` is —, a `type`, `IsaTerm`, and an optional `syntax`, `Mixfix` (COMMON.md §4) | authored |
| `equations` | `list[Equation]` (§2), non-empty: the defining equations, each an `equation`, `IsaTerm`, the `conditions` it holds under, `list[IsaTerm]`, and the variables of both, `for_any`, `list[Variable]` (THEOREM.md §2) | authored |
| `auto_reduction` | `bool`, required, no default: whether to add the defining equations to the system simplification set | authored |
| `form` | `definition` \| `function (sequential, no_partials)` \| `function`, or none until an evaluation has recorded one: the command the definition is made with — decided by the first evaluation that goes through and run again as recorded by every later one (§6); stored, since the commands are written from a loaded forest (COMPILATION.md §3), and read back with `rows.get`, so that a missing row is refused at start (`TAT_StartupError`) as a missing `equations` is. The file writes `fun` for `function (sequential, no_partials)` when no obligation is open (§5) | recorded |
| `completeness_method` | `str \| None`: under `form = function (sequential, no_partials)` or `function`, the method of the evaluation that went through on the pattern-completeness goal (§6): `pat_completeness auto`, which closed it; `pat_completeness`, which split it, what it left standing open; `None` when neither did and the goal stands open as the command opened it. `None` under `definition` | recorded |
| `termination_method` | `str \| None`: the method that closed the termination goal, `None` when it stands open | recorded |
| `subscript_syntaxes` | for each constant the subscript syntax by which a concept's block writes it, or none (COMMON.md §4); none at all before any evaluation | recorded |
| `failed_obligation` | `pattern_completeness` \| `termination` \| `None`: the obligation the last proof construction did not prove, for the construction's sentences (§7); `None` until a run fails, and again when one succeeds; carried by an amend with the outcome (§7); stored | recorded by the construction |

What the last evaluation reported travels on the status the evaluation
hook returns, as for every class (COMPILATION.md §4): `CannotEvaluate
(messages)` when the defining command failed, `Ready` with no messages
when it went through. The two jobs' outcomes and the construction job's
automatic-construction setting are recorded by the framework
(CONSTRUCT_INTERACTION §3.2); `proof`, the construction job's outcome,
and its product — the proofs of the open obligations, one per
obligation (§7) — and the proof check's outcome are the framework's
(CONSTRUCT_INTERACTION §3.1). The two state slots, `completeness_state`
and `termination_state`, are `Define`'s own (§6).

An obligation is **open** when its command opened a goal the evaluation
did not close by itself: under `form = function (sequential,
no_partials)` or `function`, pattern completeness unless
`completeness_method` is `pat_completeness auto`, termination when
`termination_method` is `None`. The open obligations are what the construction job proves,
what the proof check replays, and what the mark counts (§7); under
`definition`, and before any evaluation, there is none.

## 2. The definition

A definition is its constants, each with a name, an optional type and an
optional syntax, its equations, and whether they reduce automatically:

```json
{
  "kind": "definition",
  "english": "The Fibonacci numbers",
  "constants": [{"name": "fib", "type": "nat ⇒ nat"}],
  "equations": [{"equation": "fib 0 = 0"}, {"equation": "fib (Suc 0) = 1"},
                {"for_any": [{"name": "n", "type": "nat"}], "equation": "fib (Suc (Suc n)) = fib n + fib (Suc n)"}],
  "auto_reduction": true
}
```

a pair of mutually recursive functions:

```json
{
  "kind": "definition",
  "english": "Parity of a natural number, by mutual recursion",
  "constants": [{"name": "even", "type": "nat ⇒ bool"}, {"name": "odd", "type": "nat ⇒ bool"}],
  "equations": [{"equation": "even 0 = True"}, {"for_any": [{"name": "n"}], "equation": "even (Suc n) = odd n"},
                {"equation": "odd 0 = False"}, {"for_any": [{"name": "n"}], "equation": "odd (Suc n) = even n"}],
  "auto_reduction": false
}
```

and a function one of whose equations has a condition:

```json
{
  "kind": "definition",
  "english": "The quotient of m by n, unspecified for n = 0",
  "constants": [{"name": "quot", "type": "nat ⇒ nat ⇒ nat"}],
  "equations": [{"for_any": [{"name": "m", "type": "nat"}, {"name": "n", "type": "nat"}],
                 "conditions": ["n ≠ 0"],
                 "equation": "quot m n = (if m < n then 0 else Suc (quot (m - n) n))"},
                {"for_any": [{"name": "m", "type": "nat"}], "equation": "quot m 0 = undefined"}],
  "auto_reduction": true
}
```

`kind`, `english`, `constants`, `equations` and `auto_reduction` are
required, and so is a constant's `type`; its `syntax` is optional and
absent when left out. Each
item of `equations` is one Isabelle equation, the constant applied to its argument
patterns on the left; `conditions`, the propositions under which it
holds; and `for_any`, every variable of the equation and its conditions,
each with its type where it is known. The last two are optional, an
empty list when left out. The equations of several constants may
be given in any order, since Isabelle sorts them by constant. Under
plain `function` (§6) the equations together must cover every argument,
those the conditions leave out included, as `quot m 0 = undefined` does:
Isabelle opens a goal that says so, which is otherwise false. `gen`
normalises every piece of Isabelle text and `english` once, when the
construct is accepted: newlines become spaces and runs of whitespace one
space — in a syntax's `symbol` or `template` newlines and tabs alone,
since runs of spaces there are layout; printing, emission and
evaluation all use the stored text.

`constants[].name`, `constants[].type`, a syntax's `symbol` or
`template`, and every text of an equation are `IsaTerm`s (MODULE_STRUCTURE §4.3);
`english` is `str`. `Mixfix` is shared through `MIXFIX_DEFS`, the plugin's
(COMMON.md §4): a constant's syntax, infix, binder or template, as a
`Datatype`'s constructor's is.

The class's construct schema:

```jsonc
{
  "type": "object",
  "description": "defines constants by (recursive) equations",
  "properties": {
    "kind":           { "const": "definition" },
    "english":        { "type": "string", "description": "what is defined, in English" },
    "constants":      { "type": "array", "minItems": 1, "items": { "$ref": "#/$defs/Constant" },
                        "description": "the constants defined; several for mutually recursive functions" },
    "equations":      { "type": "array", "minItems": 1,
                        "items": {
                          "type": "object",
                          "properties": {
                            "for_any":    { "type": "array", "items": { "$ref": "#/$defs/Variable" },
                                            "description": "all variables in the equation and its conditions" },
                            "conditions": { "type": "array",
                                            "items": { "type": "string", "description": "Isabelle/HOL term with literal numbers annotated with types" },
                                            "description": "conditions under which the equation holds" },
                            "equation":   { "type": "string",
                                            "description": "Isabelle/HOL term with literal numbers annotated. Example: fib (Suc (Suc n)) = fib n + fib (Suc n)" }
                          },
                          "required": ["equation"], "additionalProperties": false },
                        "description": "the defining equations. Except for a single non-recursive equation whose arguments are distinct variables, the equations should specify the whole argument space. Example: [\"quot m n = ...\" if \"n ≠ 0\", \"quot m 0 = undefined\"]" },
    "auto_reduction": { "type": "boolean",
                        "description": "whether to add the defining equations to the system simplification set" }
  },
  "required": ["kind", "english", "constants", "equations", "auto_reduction"],
  "additionalProperties": false,
  "$defs": {
    ...CONSTANT_DEFS,   // Constant
    ...VARIABLE_DEFS,   // Variable
    ...MIXFIX_DEFS      // Mixfix
  }
}
```

`CONSTANT_DEFS`, which `Inductive` shares, and `MIXFIX_DEFS`, with its
writer, are COMMON.md §4's; `VARIABLE_DEFS` is THEOREM.md §2's; what the node keeps of a constant is
`common.py`'s `Variable_With_Syntax`, with its wire and its writer
`fixes_text`.

The class carries a description, its name not saying which commands it
stands for; `constants[].name` carries none (COMMON.md §5). The
schema's examples are Isabelle's own text, never JSON.

What the class does not take: the command — `definition`, `fun` or
`function` — and `termination`, which the evaluation decides and the
class emits (§5, §6); a measure or relation for the termination proof,
which the proof construction finds, TAT keeping proof knowledge out of
the tree (ARCHITECTURE §2.1); `(sequential, no_partials)`, which the
evaluation tries first and drops when the equations refuse it (§6), and
`(domintros)`; `primrec`, `primcorec` and `partial_function`, which are
not in the plugin (INDEX.md §3), the first and the last refusing
conditions besides; an implicit structure: outside a concept's block an
operator of a structure is written with its subscript, `x *⇘G⇙ y`; names for the equations, which are
Isabelle's `fib.simps` and `fib_def`; `abbreviation`, the class
`Abbreviation`'s.

## 3. Descriptions

The class:

```
defines constants by (recursive) equations
```

`english`:

```
what is defined, in English
```

`constants`:

```
the constants defined; several for mutually recursive functions
```

`equations`, its items' `for_any`, `conditions` and `equation`, and
`auto_reduction`:

```
the defining equations. Except for a single non-recursive equation whose arguments are distinct variables, the equations should specify the whole argument space. Example: ["quot m n = ..." if "n ≠ 0", "quot m 0 = undefined"]
all variables in the equation and its conditions
conditions under which the equation holds
Isabelle/HOL term with literal numbers annotated. Example: fib (Suc (Suc n)) = fib n + fib (Suc n)
whether to add the defining equations to the system simplification set
```

The descriptions of `Constant`, of `Mixfix` and of its arms' fields are
COMMON.md §4's, those of `Variable` and of a term, which a condition
bears, THEOREM.md §3's, each pinned there alone.

## 4. `gen` and the field check

Where a `Define` stands is COMMON.md §1's; the framework checks it, not
`gen` (PLUGIN_SYSTEM §2).

`Define.gen` refuses only a constant's `name` outside §1's grammar, by
`constants_of` (COMMON.md §4) (`InvalidName` with `grammar` = `constant
name`, the grammar of the framework's `GRAMMARS` that `LiftDefinition`
checks its name against too (LIFT_DEFINITION.md §4), rendered as
RENDER_BASELINES §2's line), and reads the rest normalised. The field
check (PLUGIN_SYSTEM §2) refuses, before the node's first own operation,
two constants the same, then a constant whose `type` is blank, both by
`check_constants` (COMMON.md §4; `InvalidField` with the plugin's
sentences, §5 there), then, equation by equation, a name of its
`for_any` by `check_variables` (THEOREM.md §4), and a term writing the
structure mark (COMMON.md §4), its conditions before the equation.
`constants` and `equations` non-empty
is the schema's `minItems`, refused before `gen` (MODULE_STRUCTURE
§4.4). A sibling already bearing the node's id component is the
framework's `DuplicateName` (MCP_SPECIFICATION §2); any other clash of a
constant's name is Isabelle's at evaluation. Whether the equations
parse, whether their left sides are the constants applied to patterns,
whether every variable is declared and every declared one used (§6),
whether the patterns are complete and the recursion terminates, and
whether a syntax is well-formed, are Isabelle's business at evaluation
(MODULE_STRUCTURE §4.1); what Isabelle rejects is an evaluation failure,
not an exception.

`Define`'s `goal_structure()` is `constants` — names, types and
syntaxes — and `equations`, each with its conditions and its variables,
each `IsaTerm` as its `ascii`: both goals
are made of them alone, a syntax included since it decides how an
equation is read, and a proof of either names no other field.
`_carries_job_from(old)` is `With_Proof_Obligations`'s,
`old.goal_structure() == self.goal_structure()` (COMMON.md §3): on an
amend, a changed constant, equation, condition or variable discards the stored proofs; a
changed `english` or `auto_reduction` keeps them. `message()` carries
`goal_structure()` as its goal part and `auto_reduction` beside it (§6).

The `InvalidField` sentences, for a constant listed twice, for a
blank type and for a structure mark:

```
The field `constants[1].name` repeats `even`.
The field `constants[0].type` must not be blank.
The field `equations[0].conditions[0]` must not use `⟦structure⟧`: write the subscript, e.g. `x *⇘G⇙ y`.
```

## 5. Emission

The node emits, when its `can_emit` holds — `Define` keeps the
framework's default (COMPILATION.md §3) — the `text` line, then the
commands the recorded `form` names. With `form = definition`:

```
text ‹Definition ‹twice›. Twice a natural number.›
definition twice :: "nat ⇒ nat" where
  "twice n = n + n" for n :: nat
declare twice_def [simp]
```

with `form = function (sequential, no_partials)` and no obligation open,
written `fun`:

```
text ‹Definition ‹fib›. The Fibonacci numbers.›
fun fib :: "nat ⇒ nat" where
  "fib 0 = 0"
| "fib (Suc 0) = 1"
| "fib (Suc (Suc n)) = fib n + fib (Suc n)" for n :: nat
```

with `form = function (sequential, no_partials)` and termination
open — pattern completeness closed by the evaluation, termination proven
by the construction —, the equations not simplification rules:

```
text ‹Definition ‹sum_upto›. The sum of the naturals from i to N.›
function (sequential, no_partials) sum_upto :: "nat ⇒ nat ⇒ nat" where
  "sum_upto i N = (if N < i then 0 else i + sum_upto (Suc i) N)" for i :: nat and N :: nat
  by pat_completeness auto
termination
  by aoa
declare sum_upto.simps [simp del]
```

and with `form = function`, an equation with conditions and pattern
completeness open, the goal split by `pat_completeness`:

```
text ‹Definition ‹common_factor›. Whether m and n have a common factor other than 1.›
function common_factor :: "nat ⇒ nat ⇒ bool" where
  "common_factor 0 n = (n ≠ 1)" for n :: nat
| "common_factor (Suc m) n = False" if "gcd (Suc m) n = 1" for m :: nat and n :: nat
| "common_factor (Suc m) n = True" if "1 < gcd (Suc m) n" for m :: nat and n :: nat
  apply pat_completeness
  by aoa
termination
  by lexicographic_order
```

- The `text` line's lead: `Definition` and the constants' names, each in
  a cartouche, joined by `and`, `Definition ‹even› and ‹odd›.`; the line
  is COMMON.md §2's.
- The command: `definition` and plain `function` as recorded; `function
  (sequential, no_partials)` as recorded while an obligation is open, and
  `fun` when none is — both goals were closed by `fun`'s own methods,
  `pat_completeness auto` and `lexicographic_order`, and `fun` is exactly
  `function (sequential, no_partials)` with those two proofs (`fun.ML`,
  `gen_add_fun`), so it makes the same definition. So the command the
  file carries is the command the evaluation ran, and the file's
  obligations are the ones the evaluation saw (§6). Several constants
  are joined by `and` in the command's head, as Isabelle writes them.
- Each constant, as `fixes_text` writes it (COMMON.md §4): its name;
  `:: "T"` when `type` is given, nothing when
  not; its `syntax`, when given, after the type, in parentheses as
  Isabelle writes it, by the plugin's `mixfix_text` (COMMON.md §4):
  `(infixl "⊕" 65)`.
- `where`, then the equations, each on its own line indented two
  spaces, the second and later led by `| ` — `definition`'s one equation
  without a leader —, then, where there are any, ` if ` and its conditions
  one after another, and ` for ` and its `for_any` as `fixes_text` writes
  them; each piece through the theory's `print_name`, its
  formal comments translated (COMPILATION.md §3).
- Under a function command other than `fun`, after the
  equations, the proof of pattern completeness, indented two
  spaces: `by pat_completeness auto`
  when the evaluation closed it; otherwise, after a line `apply
  pat_completeness` where that method split the goal (§6),
  `Define`'s `proof_text` for the obligation (§7) — `by aoa` when the
  construction's proof of it stands checked, `sorry` otherwise. Then
  `termination` at the left margin and, indented two spaces, the
  terminal proof of termination the same way: `by lexicographic_order`
  when the evaluation closed it, `by aoa` or `sorry` otherwise.
- `declare twice_def [simp]` after a `definition` when `auto_reduction`
  is true, nothing when false; `declare fib.simps [simp del]`, one
  `<name>.simps [simp del]` per constant, after a `fun` or after `termination` when
  `auto_reduction` is false, nothing when true: Isabelle makes a
  function's equations simplification rules and a definition's not, and
  the line is written only where the field says otherwise.
- Every piece of Isabelle text — a name, a type, an equation — is
  written through the theory's `print_name` (SESSION_AND_THEORY §2); an
  equation, never one identifier, is always quoted; a symbol and a
  template as the writer writes them; a fact `<name>.simps`, a long
  identifier, which no keyword is, bare.
- The text in the `unicode` spelling; the file takes the `\<name>` form
  from the compile's conversion (COMPILATION.md §2) and reads as Unicode
  in jEdit all the same.

A build of the file replays each `by aoa` from the theory's proof store,
`<short name>.proof-store` beside the file, where the construction's
AoA call recorded that obligation's proof under its own goal (§7); the
`aoa` method is `Minilang_AoA.Minilang_AoA`'s, which `TAT_Std` imports,
the theory the plugin has every theory of the forest import
(PLUGIN_SYSTEM §1; SESSION_AND_THEORY §2).

## 6. Evaluation

The evaluator makes the definition, closing each obligation Isabelle's
`fun` would close by itself and admitting the rest; it never searches
(ARCHITECTURE §3.6) and never runs the `text` command. It goes through
the ML interfaces: `Define`'s `_eval_opr` sends its callback,
`TAT.Define.evaluate`, the input slot, the two goal slots
`completeness_state` and `termination_state`, the resulting slot, and
its `message()`: the constants — each name, its type or none, its syntax
or none —, the equations — each the equation, its conditions and its
variables, each a name with its type or none —, `auto_reduction`, each
`IsaTerm` as its `ascii`, and the recorded `form`; a test pins the order. The callback's `on_interrupt` is
`Reraise`, its `timeout` `NONE`. The callback's whole run is one
`operation'` into the resulting slot (MODULE_STRUCTURE §2.5). Every
transition runs through `apply_transition` (MODULE_STRUCTURE §2.4); a
proper interrupt, and a Bug raised by the step's own code, propagate.

**The reading.** `TAT_Mixfix.fixes` gives the constants (COMMON.md §4).
`Specification.read_spec_open` checks a `definition` with its `for_any`
variables fixed. To check for undeclared names, the evaluator closes over
those names before type checking can erase their occurrences. For a
`function`, `Specification.read_multi_specs` closes each equation before
checking types. With no recorded form, the evaluator tries the open
reading for a single equation defining one constant. If it fails and the
closed reading has the shape of a `definition`, the open reading's error
stands. Only a function-shaped equation can fall back to `function`.

**The variables.** Isabelle takes an undeclared name on the left side or
in a condition for a variable, a misspelt constructor too. A variable an
equation or its conditions use and its `for_any` does not declare refuses
the definition, one line per equation in the equations' order, the
variables of a line in alphabetical order; a declared one that neither
uses refuses it after them, by COMMON.md §4's one message, the paths
`equations[i].for_any`. They are judged as `Inductive`'s (INDUCTIVE.md
§6), by the same function, `variable_messages` of TAT_Theorem.ML: on the
reading, where a component that a concept's block names is no variable.

```
Undeclared variable `Gren` in `equations[1]`: if it is a variable, declare it in that equation's `for_any`.
Undeclared variables `x` and `y` in `equations[1]`: declare each one that is a variable in that equation's `for_any`.
```

**The form.** The message carries the recorded `form`: `None` before
any evaluation, and on the node an amend makes — so the command is
decided once per set of equations, at the first evaluation that goes
through, and a
re-evaluation under a changed context never switches it. With `None`
the callback decides on the reading: it
takes `definition` when there is one constant and one
equation, the equation is an equality whose left side is
the constant applied to distinct variables or to nothing, and neither its
right side nor a condition mentions the constant; otherwise plain
`function` when an equation has conditions, which `sequential` refuses;
otherwise `function (sequential,
no_partials)`, and when that command refuses the equations — a pattern
that is no constructor, which `sequential` cannot order or complete —,
`function` on the same equations, whose refusal
is the definition's failure with its messages. With a recorded `form`
the callback runs that command alone; its refusal is the definition's
failure. The two methods below are proof attempts, whose success depends
on the context: they run at every evaluation, whatever the mode.

**`definition`.** One transition, `Toplevel.local_theory NONE NONE` of
`Specification.definition_cmd` on the constant — its binding, its type
or none, its mixfix, `NoSyn` without `syntax`, otherwise the constructor
of Isabelle's `mixfix` datatype the form names, read by the plugin's
`TAT_Mixfix.fixes` (COMMON.md §4) — and the equation with its conditions
and its variables: the constant is defined whatever the conditions, the
fact `<name>_def` holds under them; then, when
`auto_reduction` is true, the `declare` transition on `<name>_def` with
`simp`, `Specification.theorems_cmd` as `Pure.thy` builds `declare`.
The transition refused — a right side that does not type — is the
definition's failure. Both slots stay empty;
`completeness_method` and `termination_method` are `None`.

**`function (sequential, no_partials)` and `function`.** The transition
`Toplevel.local_theory_to_proof NONE NONE` of `Function.function_cmd` on
the constants and the equations, each with its conditions and its
variables — with `Function_Fun.fun_config`, the
configuration `fun` runs under, which the options `(sequential,
no_partials)` spell, or with `Function_Common.default_config` for plain
`function` —, whose state holds the goal of
pattern completeness and compatibility open; under
`sequential` Isabelle
has ordered the equations and completed the missing cases first, so that
`pat_completeness auto` closes the goal, under plain `function` the
equations stand as written and the goal is theirs to prove. The
transition refused — a type
error — is the definition's failure, the node an obstacle (ARCHITECTURE
§3.3): no constant exists, so every later node naming it would fail
about it.
Then, on the open goal, the method `fun` runs, `pat_completeness auto`
(`fun.ML`, `gen_add_fun`: `Pat_Completeness.pat_completeness_tac` then
`auto_tac`), as a terminal proof. Closing the goal records
`completeness_method = "pat_completeness auto"`, the slot empty. It
failing, `pat_completeness` alone is applied, as `apply` does: it splits
the arguments on the constructors of the patterns and leaves, for each
constructor case that only equations with conditions match, the goal that
one of their conditions holds. It going through records
`completeness_method = "pat_completeness"`, the goals it left and the
compatibility goals in the slot; it failing too, on a pattern that is no
constructor or a case that no equation matches, the goal stays in the slot as
the command opened it, `completeness_method` `None`. In either case the
goal in the slot is admitted — the half
of `sorry` that ends a toplevel goal, `Toplevel.end_proof
Proof.global_skip_proof`, as `Proof_Obligation` admits its goal
(COMMON.md §3). Either way the function is now defined, with its
recursion relation and `<name>_dom`. Then `termination`,
`Function.termination_cmd NONE`, which opens the goal
`All <name>_dom`, that is `∀x. accp <name>_rel x`; on it the termination prover `fun` runs, `lexicographic_order`
(`Function_Common.termination_prover_tac`), as a terminal proof. Closing
the goal records `termination_method = "lexicographic_order"`,
`termination_state` empty; the method failing puts the goal there,
`termination_method` `None`, and admits it. Last, when `auto_reduction`
is false, the `declare` transition on every `<name>.simps` with `simp
del`.

The slots are read only under `form = function (sequential,
no_partials)` and `function`, for an open obligation (§1).

`pat_completeness` takes equations with conditions on an Isabelle with
the feature `conditional_pat_completeness`
(contrib/isabelle-base-features); without it the method raises on them
and the goal stays as the command opened it.

**What the slots hold.** `completeness_state` and `termination_state`
are state slots beside the node's own (ARCHITECTURE §3.1,
MODULE_STRUCTURE §4.1), minted in its constructor as `Proof_Obligation`
mints `goal_state`
(COMMON.md §3), appended in `_states_inside()` and named in
`_slots_written_by`, so that they are deleted with the node and released
with its resulting state when the status goes to `not_evaluated`. Each
holds a `Toplevel.state` in which its goal stands open, no proof step
taken but the split of the completeness goal, exactly while the node's instant status is `ready` and
the obligation is open; the evaluation alone writes them, and empties
both when a rerun of a `ready` node fails, a rewrite that releases
nothing. The termination goal is the one the emitted `termination`
command opens: the function data the `relation` method reads are in its
context, as in a hand-written theory.

**The answer.** A failure anywhere empties both slots and writes no
state into the resulting slot; the callback answers the messages and
nothing to record, and `_eval_opr` returns `CannotEvaluate` with them:
the node is an obstacle, and its records stay what
the last successful evaluation recorded, which `can_emit` keeps out of a
file (ARCHITECTURE §6.1). Otherwise the callback answers no messages
and the four records — the form, the two methods, and each constant's
subscript syntax or none (COMMON.md §4) —, `_eval_opr` stores them and
returns `Ready` with no messages: an open obligation is no notice; the
mark and the owing line under it say what the node owes (§7). Methods
other than the stored ones clear the stored check, which answered for
other obligations (COMMON.md §3). At theory level these are the steps
the hand-written text takes; inside a `Context` or a concept's block the definition is
made in that context, as ARCHITECTURE §2 promises.

## 7. The jobs and the mark

**One proof per obligation.** An obligation is proved at its own
command and replayed, in a build, by its own `by aoa`, which looks the
proof up in AoA's proof store by a hash of its own goal; so the proofs
of the two obligations are two records in the store, and the
construction makes one AoA call per open obligation, pattern
completeness first.

**The construction.** `Define_Proof_Job` derives from
`Proof_Obligation`'s `Proof_Job` (COMMON.md §3): its title, its
sentences and its `_check()` are `Proof_Job`'s — the sentences naming
the failed obligation through `Proof_Job`'s hook (below) —, and
`Proof_Job`'s `_check()` answers false when the node owes no proof
(COMMON.md §3), so when no obligation is open — the common `Define` has
nothing to prove, and `construct` and automatic construction skip it
with no sentence of their own (CONSTRUCT_INTERACTION §3.2). `compulsory`
is `Proof_Job`'s, true; `With_Proof_Obligations`'s `_unfinished` answers
`None` when the last evaluation recorded no open obligation, and the
framework's table otherwise (CONSTRUCT_INTERACTION §3.1). Its `_run` calls
`TAT.Proof_Obligation.construct` once per open obligation, in command
order, with the obligation's slot, the call's setup (below), the
experience switches (COMMON.md §3) and the id of the run's fork; each call is what `Proof_Job`'s one call is — AoA's
`hammer_or_AoA'` on the slot's goal, the proof store read and written on
AoA's own path, the driver and the budget Isabelle's configuration —
under the setup's task, with its declarations added to the goal's proof
context before the call. A call that fails ends the run: the outcome is
the call's failure, its message and kind (COMMON.md §3), the node recording which obligation failed,
`failed_obligation` (§1), for the job's sentences (below), and the
proofs of the obligations before it are not kept, which costs nothing
on the next run, since AoA's store serves them back without a search.
All calls passing, the run clears `failed_obligation`, attaches
`Define_Proof_Check.passed(node)` and returns `SUCCEEDED` with the
product: one proof per open obligation, under the obligation's name,
each the method text with its two times in the store's standard-machine
form, the proof `Proof_Job` returns for its one goal (COMMON.md §3).

The setup — the call's task with its payload, its goal hint, its
tactic whitelist, and whether its goal is kept as it stands — is
`TAT.Proof_Obligation.construct`'s argument beside the slot, the
experience switches (COMMON.md §3) and the fork id, empty for
`Theorem` and `Typedef`, whose call stays `task = usual` with no
declaration (COMMON.md §3); the body makes the declarations on the goal's
proof context through the three ML entries AoA exports for it,
`Agent_Hint.add_goal_hint` (GOAL_HINTS.md §1), `MiniLang_Agent_AoA.add_tactics`
(TACTIC_DESIGN.md §5.1) and `Auto_Intro.add_hook` (AUTO_INTRO_DECISION.md
§2), for this call alone, so that none reaches the theory, its file, or
any other call. The setup's four parts, a call carrying up to four:

- *The task*, what the proof agent is told it is doing
  (contrib/Isa-Mini/IsaMini/AoA/docs/USER_OPERATIONS.md §4.2): one of
  two, `TAT.pattern_completeness` and `TAT.termination`, each a Python
  class of `define.py` registered with `@aoa_task`, both deriving from
  one base, a subclass of `StdTask` that overrides `task_initial` alone:
  for the major it returns the task's text given below, ending in a
  blank line; for a worker, `""`; the system prompt gets no text from
  the task. The payload is the constants' names
  and the equations, each as `recall` writes it (§8). Both are registered on
  the ML side in `TAT_Std` — `register_task {python_packages =
  ["isabelle_theory_agent.std.define"]} {name = …}` —, the theory every
  theory of the forest imports, since AoA resolves a task's name in the
  goal's theory and refuses a second registration of a name
  (`agent_plugin.ML`): the registration cannot be overwritten by a later
  theory, and a library registering the same name fails loudly at
  load, which the `TAT.` prefix makes unlikely.
- *The goal hint* (GOAL_HINTS.md), for the termination call only, its
  one pattern `whole_prop "Wellfounded.accp _ _"`, the shape of the goal
  `All <name>_dom` — that is `∀x. accp <name>_rel x` —, whose `∀` the
  hint's walk opens; declared in the call's context alone, it can fire
  on no other goal. The pattern completeness call declares no hint: its
  goals share no shape. The text is below.
- *The tactic whitelist* (TACTIC_DESIGN.md), for the termination call
  only: `relation` and
  `size_change`, each with its interpretation below, both
  shown in the prompt. The `Tactic` operation exists in the call because
  the whitelist is non-empty, and in no other call of the conversation;
  what `pat_completeness` can do on the completeness goal the evaluation
  has done (§6).
- *The goal kept as it stands* (AUTO_INTRO_DECISION.md), for the
  termination call only.
  Before the agent sees a goal that opens with a binder or a premise, AoA
  inserts an `Intro` step of its own, and on this goal that step
  breaks the methods of the whitelist, which resolve the
  goal against the termination rule, whose conclusion is `All <name>_dom`.
  The call declares an auto-Intro hook that answers `No_Intro` on exactly
  the termination goal, compared with `aconv`, so
  that every other goal keeps its automatic Intro:
  the goals a method derives, such as the recursive-call subgoal of
  `relation`. Nothing is shown for it: the agent sees the goal with its
  binders in place. A call that keeps its goal also runs without AoA's
  split segment, the preprocessing that rewrites every goal of a call
  whose largest goal is large (AUTO_INTRO_DECISION.md §8): the setup puts
  AoA's configuration option `AoA_auto_split` to false on the call's
  context, so that the goal the hook keeps is the goal the agent sees.

The texts the proof agent reads. The task's part of the initial
message, written for the major agent only — a worker's is the
framework's —, for a termination call on `sum_upto`, §5's example, whose
recursion `lexicographic_order` cannot see decreasing:

```
Your proof goal (given in `proof.yaml`) is to show the function `sum_upto` terminates
  sum_upto i N = (if N < i then 0 else i + sum_upto (Suc i) N)
    for i :: nat and N :: nat
Typically you should first try applying the `Tactic` operation with `relation` or `size_change`.
```

and for a pattern completeness call, on §2's `quot` without its second
equation:

```
Your proof goal (given in `proof.yaml`) is to show the equations of the function `quot` cover the whole argument space and agree where they overlap
  quot m n = (if m < n then 0 else Suc (quot (m - n) n))
    if "n ≠ 0"
    for m :: nat and n :: nat
This may not be true: if an argument is covered by no equation, or two equations disagree on one, refute the goal, giving that argument, e.g. "No equation covers f 0 n."
```

Several constants read `the functions `even` and `odd` terminate`.

The goal hint of the termination call:

```
The goal asserts the termination of `sum_upto`. You may try `Tactic` with `relation` or `size_change`.
```

The interpretations:

```
relation            `relation R` proves termination with a well-founded relation `R` that the recursive calls decrease. Typically `relation "measure f"` where `f :: arguments ⇒ nat` maps the tuple of the arguments to a number that every recursive call makes smaller, e.g. `measure (λ(xs, ys). length xs + length ys)` for `merge xs ys`. When one measure function is not enough, `relation "measures [f1, f2]"` compares by `f1` first and by `f2` on a tie, e.g. `measures [λ(m, n). m, λ(m, n). n]` for the Ackermann function `ack m n`. After applying the tactic, it leaves you to prove, for each recursive call, that the call's argument is below the left-hand side's argument in `R`, and that `R` is well-founded.
size_change         `size_change` proves termination by analyzing how the sizes of the arguments change in each recursive call. It either closes the goal or fails, leaving nothing to prove; on a large function it can take a while.
```

**The check.** `Define_Proof_Check` derives from `Proof_Check`: its
title, its sentences and `passed` are `Proof_Check`'s; its `_start`
calls `TAT.Proof_Obligation.check` once, with every open obligation's
slot and the proof the product holds for it — none when the product
lacks one — and the job's id; the callback replays them in order, each
what `Proof_Check`'s one goal gets: the proof replayed on the slot's
goal under limits derived from its times, no Toplevel transition
(COMMON.md §3). The outcome is `PASSED` when every replay yields its
theorem, `FAILED` with an empty message at the first that does not, a
missing proof among them; the failure block and the notification are
`Proof_Check`'s.

**Its sentences.** `Define` names what was not proved through the hook
`failed_assertion(shown_id)` (COMMON.md §3), so that the construction's
failure header and its failure notification both read `Failed to prove
that <assertion>:` with AoA's message after it; the assertion is
`failed_obligation`'s, the node by its id: `` function
`definition_sum_upto` terminates `` or `` `definition_quot`'s
definitional equations cover the whole argument space and agree where
they overlap ``. When the agent refuted
the obligation both read its refutation sentence,
`refutation_sentence(shown_id)`, with the agent's own words after it: ``
Function `definition_sum_upto` may not terminate: `` or ``
`definition_quot`'s definitional equations may not cover the whole
argument space or agree where they overlap: ``. An amend whose commit carries the outcome carries
`failed_obligation` with it: `gen` reads the replaced node for it under
the commit's own question, `_carries_job_from` (COMMON.md §3). A
`FAILED` outcome on a node that records no `failed_obligation` — stored
before the carry — reads `Proof_Job`'s sentences. The
success notification and the titles are `Proof_Job`'s. The failure
block stands only while the failure is still owed: `failure_header` is
`None`, and nothing is printed, once an evaluation has recorded a `form`
under which the obligation the block names is closed — or, for a carried
failure naming none, under which no obligation is open —; the line's
mark still reads `failed to prove` while an obligation is open, and the
block returns with the next failed run.

**The mark.** `Define`'s `mark` is `Defining_Constants`'s (COMMON.md
§4), `With_Proof_Obligations`'s two slots,
`(<status>, <proof>)`, and in a quickview the subscript syntaxes the
agent has not seen, under the rule for a class that defines
(COMMON.md §3), its `owes_proof()` answering whether an obligation is
open: `valid definition` alone when the node owes no proof — no open
obligation, or `proof` `SUCCEEDED` and the proof check `PASSED` —;
`unverified definition` with the proof slot's word while it does;
`invalid definition` under `cannot_evaluate`. Its line reads one of
eleven ways, plus the subscript syntaxes and the tags of CONSTRUCT_INTERACTION §6:

```
(valid definition)
(unverified definition, proof not started)  (unverified definition, proving)         (unverified definition, failed to prove)
(unverified definition, unchecked proof)    (unverified definition, proof checking)  (unverified definition, bad proof)
(invalid definition)
(not evaluated)                             (not evaluated, proof not started)       (not evaluated, failed to prove)
```

**The owing line.** While the line reads `unverified definition`, the
node's owing line (PRINT.md §2) names what it owes, the open
obligations in command order: `The definition is unverified until
pattern completeness is proven.`, `The definition is unverified until
termination is proven.`, `The definition is unverified until pattern
completeness and termination are proven.`; under the other words there
is none.

**The emission.** `proof_text()` is the terminal proof the node writes
for an open obligation (§5): `by aoa` when `proof` is `SUCCEEDED` and
the proof check's stored outcome is `PASSED`, `sorry` otherwise —
`With_Proof_Obligations`'s rule, asked for each open obligation; the
check being one outcome for the node, both obligations are written `by
aoa` or neither.

## 8. What it prints

`print_fields` (PRINT.md §3) writes the definition; in every mode but the
briefing the framework writes the evaluation's messages after it:

| mode | `print_fields` writes |
| --- | --- |
| `Out_Focus` | not called |
| `Briefing` | not called |
| `Relative_Focus`, a focus the agent has not read | the constants, `english` |
| `Recall`, depth 0 and 1 | the constants, the equations, `english`, `auto_reduction` |
| `Recall`, depth 2 and 3 | not called |

The constants are one line, `constants_recall()` (COMMON.md §4): each
name, `::` and its type through `print_name`, then its syntax and its
subscript syntax where it has them, joined by `and`. Each equation is written in `Theorem`'s form (THEOREM.md
§8): the equation bare on its first line; one level deeper `if` and its
conditions, one a line, aligned, when it has any; then a line `for` and
its `for_any` as `fixes_text` writes them, when it has any; every
condition and type through `print_name` (SESSION_AND_THEORY §2).
The task's text shows an equation the same way (§7).
Both stand one level deeper than everything else under the node's line;
`english` follows at that level, then `auto_reduction: ` and `true` or
`false` — all assembled from the stored text in
the `unicode` spelling, names bare, without a round trip to Isabelle.

```
  sum_upto :: "nat ⇒ nat ⇒ nat"
  sum_upto i N = (if N < i then 0 else i + sum_upto (Suc i) N)
    for i :: nat and N :: nat
The sum of the naturals from i to N
auto_reduction: false
```

An amend is written from what `recall` shows, which at depths 0 and 1 is
every field. A focus shows the constants and `english` alone, once, so
its `shows_every_field` is false: an amend is refused until the agent
has called `recall` on the node. Here `double` is defined by `double x = x * x` in the
block of a concept:

```
- definition_double (valid definition)
    double :: "'a ⇒ 'a" (subscript syntax "double⇘𝒮⇙")
  The product of x with itself
```

After the fields the framework writes the evaluation's messages
(PRINT.md §3–§4), while the node is unverified its owing line (§7), and,
while its construction is not started, the line telling the agent to
call `construct` (PRINT.md §2), wherever the node is detailed. Under a
focus whose node the agent wrote or has read the two lines stand under the
mark alone — the first time the agent sees a `Define` owing a proof:

```
- definition_sum_upto (unverified definition, proof not started)
  The definition is unverified until termination is proven.
  Call the `construct` tool to run the proof construction.
```

A node under `recall` that owes nothing — a `fun` —, and one whose
definition Isabelle refused, its right side naming a constant that does
not exist, with the framework's `Error:` block:

```
- definition_fib (valid definition)
    fib :: "nat ⇒ nat"
    fib 0 = 0
    fib (Suc 0) = 1
    fib (Suc (Suc n)) = fib n + fib (Suc n)
      for n :: nat
  The Fibonacci numbers
  auto_reduction: true
```

```
- definition_sum_upto (invalid definition)
    sum_upto :: "nat ⇒ nat ⇒ nat"
    sum_upto i N = (if N < i then 0 else i + suma (Suc i) N)
      for i :: nat and N :: nat
  The sum of the naturals from i to N
  auto_reduction: false
  Error:
    Undeclared variable `suma` in `equations[0]`: if it is a variable, declare it in that equation's `for_any`.
```

The jobs' blocks have `Proof_Obligation`'s shape (COMMON.md §3), the
construction's header `Define_Proof_Job`'s (§7); a node under `recall`
whose termination proof the construction did not find, one whose
termination the agent refuted, and one whose stored proofs failed their
check:

```
- definition_sum_upto (unverified definition, failed to prove)
    sum_upto :: "nat ⇒ nat ⇒ nat"
    sum_upto i N = (if N < i then 0 else i + sum_upto (Suc i) N)
      for i :: nat and N :: nat
  The sum of the naturals from i to N
  auto_reduction: false
  The definition is unverified until termination is proven.
  Failed to prove that function `definition_sum_upto` terminates:
    Sledgehammer timed out on every prover; the relation the search tried does not decrease on the recursive call.
```

```
- definition_sum_upto (unverified definition, failed to prove)
    sum_upto :: "nat ⇒ nat ⇒ nat"
    sum_upto i N = (if N < i then 0 else i + sum_upto (Suc i) N)
      for i :: nat and N :: nat
  The sum of the naturals from i to N
  auto_reduction: false
  The definition is unverified until termination is proven.
  Function `definition_sum_upto` may not terminate:
    The first argument grows on every recursive call, and no bound on it follows from the equations.
```

```
- definition_sum_upto (unverified definition, bad proof)
    sum_upto :: "nat ⇒ nat ⇒ nat"
    sum_upto i N = (if N < i then 0 else i + sum_upto (Suc i) N)
      for i :: nat and N :: nat
  The sum of the naturals from i to N
  auto_reduction: false
  The definition is unverified until termination is proven.
  The proof no longer holds.
```

## 9. Id properties

None declared: a leaf's component is the last of every id, and the
framework's defaults stand (MCP_SPECIFICATION §2.1). The component is
`definition` and the constants' names joined by `_and_`,
`definition_even_and_odd`; a lone constant named `even_and_odd` bears
the same component as the pair and is refused beside it as a
`DuplicateName`.
