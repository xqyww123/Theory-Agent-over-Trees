# The `Theorem` node class

Status: decided, last on 2026-10-02, after four design reviews
(ai-artifacts/review/CONSTRUCT_RULING*.md); revised 2026-10-12 with the
node-class rounds (ai-artifacts/review/NODE_CLASS_RULINGS.md), what
every class shares moved to COMMON.md; revised 2026-10-28 with the
unused-variable check (COMMON.md §4); revised 2026-12-14 with the
shared `Statement` (CONCEPT.md): a premise's second form, its optional
name; the AoA round is open. The
machinery this class uses — jobs, agents, messages, the tools — is
CONSTRUCT_INTERACTION.md; this file says only what `Theorem` makes of
it.

A `Theorem` states a fact and never proves it in the tree (ARCHITECTURE
§2.1): every evaluation admits it with `sorry`; its construction job,
the proof construction, finds a proof, which its evaluation job, the
proof check, replays in the current context, and which the compiled
theory names by `stored_proof`, the proof in the theory's store
(COMMON.md §3). It is a `Leaf`, the first node class of the
plugin `Isabelle_Std`, deriving from the plugin's `Proof_Obligation`
(COMMON.md §3), whose job classes `Proof_Job` and
`Proof_Check` are `Proof_Obligation`'s: its Python half is
`isabelle_theory_agent/std/theorem.py`,
its ML half `Isabelle_Std/ML/TAT_Theorem.ML`, loaded by the plugin's
theory `TAT_Isabelle_Std`, which imports AoA's. A working directory has
it when it was made with `-P TAT_Isabelle_Std.TAT_Isabelle_Std` to
`isabelle TAT_new` or `isabelle TAT`. Its agent-facing wording lives here: the
`description` texts of its construct schema (§3), the sentences its
field check and its jobs render (§4, §6), and the words on its line —
pinned by the baseline tests the way SESSION_AND_THEORY.md's are.

Kinds: `lemma`, `theorem`, `corollary`, `proposition` — the Isar
commands Isabelle treats alike (`Pure.thy`, `thy_goal_stmt`). The kind
heads the id component: `lemma_P`.

## 1. Fields

| Field | Type | |
| --- | --- | --- |
| `kind` | one of the four | authored |
| `name` | the fact's name, `str`, in the id grammar without hyphens — a letter, then letters, digits, underscores and primes, not ending in an underscore — since it is the node's id component (MCP_SPECIFICATION §2); a name outside it is refused with the grammar's own sentence, as a `Theory`'s is | authored |
| `statement` | `Statement` (§2) | authored |
| `attributes` | `Attributes` (§2): the agent's marks on the fact, `simp`, `concept_rule` and `cong_rule`; none set when left out | authored |
| `concept_rule_attribute` | the Isabelle attribute `concept_rule` is written as, `concept_intro!`, `rule_format, concept_extraction`: decided once, run again as recorded (§6); None without the mark and until an evaluation decided it | recorded |
| `cong_rule_attribute` | the Isabelle attribute `cong_rule` is written as, `cong "eqm p"`, `simplifier_relation "eqm p"`: computed at every evaluation, recorded for the file (§6); None without the mark and until an evaluation went through | recorded |

What the last evaluation reported is no field of the class: the
messages travel on the status the answer hook returns —
`CannotEvaluate(messages)` when the statement failed, `Ready` when it
went through, with §6's messages where there are any — and the framework stores and prints
them (COMPILATION.md §4, PRINT.md §3).

Three things more are recorded on the node by the framework, not by
the class: the two jobs' outcomes and the construction job's
automatic-construction setting (CONSTRUCT_INTERACTION §3.2). `proof`,
its product, the proof check's outcome, the slot `goal_state` and the
compulsory construction job are `Proof_Obligation`'s (COMMON.md §3).

## 2. The statement

`statement` is the plugin's `Statement`, shared through `STATEMENT_DEFS`
(`Variable`, `Premise` and `Statement`, adapted from AoA's `LongStatement` in
`contrib/Isa-Mini/IsaMini/AoA/tools/cc_edit.jsonc`, with the
descriptions of §3) so that every class
using it merges the same definition (PLUGIN_SYSTEM §5); a concept's
axiom states one too (CONCEPT.md §2), and so does a rule of an
inductive definition (INDUCTIVE.md §2):

```json
{
  "english":    "The length of a reversed list",
  "for_any":    [{"name": "xs", "type": "'a list"}],
  "premises":   [{"name": "ne", "term": "xs ≠ []"}],
  "conclusion": "length (rev xs) = length xs"
}
```

`english` and `conclusion` are required, `for_any`, `abbrevs` and
`premises` optional. A premise, `Premise`, has one of two forms, told apart by
their fields (MODULE_STRUCTURE §4.4): `{name, term}`, `term` required;
or `{name, structure, concept, use_syntax}`, `structure`, `concept` and
`use_syntax` required, which assumes that the structure belongs to the
concept. Where `use_syntax` is true the premise also marks the
structure: it becomes an implicit structure of the statement and of its
proof, so that a bare symbol or name the concept provides is read as the
structure's, before the implicit structures of later premises and of the
context the node stands in, a concept's `𝒮` included. The framework
reads a `use_syntax` the agent leaves out as false; a stored premise
from before the field, every one of which was marked, reads as true:

```json
{
  "english":    "Multiplication in a commutative group commutes",
  "for_any":    [{"name": "G"}, {"name": "x"}, {"name": "y"}],
  "premises":   [{"structure": "G", "concept": "'a comm_group", "use_syntax": true},
                 {"name": "hx", "term": "x ∈ carrier"}, {"term": "y ∈ carrier"}],
  "conclusion": "x * y = y * x"
}
```

What a premise of the second form states is the concept's predicate of
the structure, the structure held to the type written in `concept`:
`comm_group (G :: 'a comm_group)`, the predicate the name of the type
constructor written last in `concept` (`Structure_Premise.predicate`). A
premise's `name` is optional in both forms. An ordinary premise without
one is assumed without one, and a proof cites it among Isabelle's
`assms`. A premise of the second form without one is given one, its base
the predicate's last part, then `_` and the structure where the
structure is one identifier, `comm_group_G`, else the predicate's last
part alone; the name is the first of the base, the base with `1`, with
`2`, … that no other premise of the statement holds, a written name or
one made before it (`Statement.premise_names`): beside the agent's own
`{"name": "group_G", …}` it is `group_G1`. With `use_syntax` false a
premise of the second form is, to Isabelle, the ordinary premise of its
name and its proposition; only the check of `concept` (§6) is the second
form's own. Among the implicit structures
of one statement the one written first wins where types do not tell.
A premise whose `term` is `C (K :: T) ⟦structure⟧`, in either spelling
of the mark, `C` the predicate `T` names and the parentheses holding one
`::` outside inner parentheses — the line `recall` prints for
a premise of the second form setting `use_syntax` (§8) — is read as that
premise, `use_syntax` true, its `name` kept (`premises_of`). Any other
term writing the mark is read by Isabelle as written.

Every variable the premises and the conclusion use is declared
in `for_any`, unless the context the node stands in fixes it — a
concept's structure `𝒮` inside its block (CONCEPT.md §6): one Isabelle
fixed by itself is refused at evaluation (§6). Every variable `for_any`
declares is used, free in a premise or the conclusion: one that is not
is refused at evaluation too (§6; COMMON.md §4).

`abbrevs` binds schematic variables to terms, `{"name": "?Q", "term":
"quotient G N"}`, as Isabelle's `abbrevs` element does: the premises,
the conclusion and a lemma's proof may write `?Q` for the term, and
nothing else sees it. A term may use the `for_any`
variables; one abbreviation does not see another.

`gen` normalises every piece of Isabelle text — the names, the types,
the terms — and `english` once, when the construct is accepted:
newlines become spaces and runs of whitespace one space; printing,
emission and evaluation all use the stored text.

Every piece of Isabelle text is an `IsaTerm` (MODULE_STRUCTURE §4.3):
`for_any[].name`, `for_any[].type`, `abbrevs[].name`,
`abbrevs[].term`, `premises[].name`, `premises[].term`,
`premises[].structure`, `premises[].concept` and `conclusion` are
`IsaTerm`s; `english` and `name` are `str`.

The class's construct schema:

```jsonc
{
  "type": "object",
  "properties": {
    "kind":       { "type": "string", "enum": ["lemma", "theorem", "corollary", "proposition"] },
    "name":       { "type": "string" },
    "statement":  { "$ref": "#/$defs/Statement" },
    "attributes": { "$ref": "#/$defs/Attributes" }
  },
  "required": ["kind", "name", "statement"],
  "additionalProperties": false,
  "$defs": { ...STATEMENT_DEFS, ...ATTRIBUTES_DEFS }
}
```

Neither the class nor `kind` carries a description: the class name says
what it is, and the four kinds need no telling apart.

`attributes` is the plugin's `Attributes`, defined in `ATTRIBUTES_DEFS`
(COMMON.md §4) and shared through it with a concept's axiom (CONCEPT.md
§1): the agent's marks on the fact, each optional, one left out
declaring nothing. On an axiom `concept_rule` is ignored, the package
using an axiom that is a concept fact already. The agent never names an
Isabelle attribute; §6 says what each mark is written as.

```json
{ "simp": true, "concept_rule": { "safe": true }, "cong_rule": "eqm p" }
```

- `simp` declares the fact a simplification rule.
- `concept_rule` hands a rule about concepts to Isabelle's automation;
  `safe` is the `!` of `concept_intro`.
- `cong_rule` declares a congruence rule or an entailment between
  relations; on a fact `equivp t` it registers the relation `t` for the
  simplifier. Its value is the relation, an `IsaTerm`, normalised as the
  statement's terms.

```jsonc
"Attributes": {
  "type": "object",
  "properties": {
    "simp":         { "type": "boolean", "description": "…" },
    "concept_rule": { "type": "object", "description": "…",
                      "properties": { "safe": { "type": "boolean", "description": "…" } },
                      "required": ["safe"], "additionalProperties": false },
    "cong_rule":    { "type": "string", "description": "…" }
  },
  "additionalProperties": false
}
```

Whether the proof is constructed automatically is not a field of the
construct: it is `edit`'s `auto_construct` (TOOL_SCHEMAS.md §1), the
framework's setting on the construction job (CONSTRUCT_INTERACTION
§3.2), and the class declares nothing for it.

## 3. Descriptions

`Statement` and `Premise`, in the order `english`, `for_any`,
`for_any[].type`, `abbrevs`, `abbrevs[].name`, the premise of the second
form, its `structure`, its `concept` and its `use_syntax`, and
`premises[].term` with `abbrevs[].term` and `conclusion`:

```
the statement in English
universally quantified variables to fix
An Isabelle/HOL type. Leave empty ("") if unsure
introducing term abbreviations, effective only within this statement; multiple abbrevs are parallel and cannot depend on each other
must start with a question mark, as a schematic variable such as `?X`
assumes that a structure belongs to a concept
an Isabelle/HOL term
with its type arguments, e.g. `'a group`
set it as an implicit structure in parsing subscript-free notations, with priority over later premises and outer contexts
Isabelle/HOL term with literal numbers annotated with types
```

(`for_any[].type` is `Variable.type`; the last line is an ordinary
premise's `term`, an abbreviation's `term` and `conclusion`.) `premises`
and a premise's `name` carry none. An empty `type` is no type.

`Attributes`, in the order `simp`, `concept_rule`, its `safe`,
`cong_rule`:

```
declares a simplification rule
use this rule to augment Isabelle's automated reasoning about concepts. Effective only on lemmas, theorems, corollaries and propositions; ignored elsewhere.
whether applying the rule loses no information, as with `intro!`
declares a congruence rule or an entailment between relations. Argument: the relation as an Isabelle/HOL term, e.g. `λx y. [x = y] (mod p)`
```

`attributes` itself carries none: no description stands beside a
`$ref`.

## 4. `gen` and the field check

Where a `Theorem` stands is COMMON.md §1's; the framework checks it, not
`gen` (PLUGIN_SYSTEM §2).

`Theorem.gen` refuses only `name` outside §1's grammar (`InvalidName`
with `grammar` = `fact name`, rendered as RENDER_BASELINES §2's fourth
form with that grammar), and reads the statement normalised (§2). The
field check (PLUGIN_SYSTEM §2) refuses, before the node's first own
operation, by the shared statement check (COMMON.md §4): every
`for_any` variable's `name` an Isabelle identifier (COMMON.md §5), not
ending with an underscore (COMMON.md §5's clause on internal names), no
two the same (`InvalidField`), then no `for_any` type holding `_`; each
abbreviation's `name` a schematic
variable, `?` and an identifier, optionally `.` and an index, no two the
same; every written premise's `name` an Isabelle identifier, no two the
same, then no premise's `concept` holding `_` (the two `_` checks are
COMMON.md §4's `check_no_dummy_type`, its sentence pinned there).
Whether the terms parse is Isabelle's
business at evaluation (MODULE_STRUCTURE §4.1); a term Isabelle rejects
is an evaluation failure, not an exception. `Theorem`'s
`goal_structure()` (COMMON.md §3) is the `for_any`, `premises`,
`conclusion` and `abbrevs`, names included — each premise's binds a fact
a stored proof may cite —, a premise as its name
(`Statement.premise_names`) or none, its proposition and whether it is
marked (§2), an abbreviation as its name and its term, each `IsaTerm` as
its `ascii`; `message()` carries it as its goal
part (§6; COMMON.md §3). `english`, `kind`, `name` and `attributes` are
not in it, since Isabelle opens the same goal for the four kinds, for
any name and under any attribute, an attribute acting on the fact after
its proof: on an amend a rename, a change of kind or of the marks, or a
reworded `english` keeps the proof, and a change to any other part of
the statement does not. `gen` has no part in it, and checks nothing of
`attributes`: a relation Isabelle rejects is an evaluation failure.

The `InvalidField` sentences:

```
The field `statement.for_any[0].name` must be an Isabelle identifier: it starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
The field `statement.premises[1].name` repeats `ne`.
```

and for an abbreviation's name that is not a schematic variable:

```
The field `statement.abbrevs[0].name` must be a schematic variable, such as `?X`.
```

The grammar text after the colon is the framework's, the one
`InvalidName` renders for the grammar `fact name` (RENDER_BASELINES
§2), written once and used by both.

## 5. Emission

The node emits, when its `can_emit` holds — `Theorem` keeps the
framework's default (COMPILATION.md §3) — two commands:

```
text ‹Lemma ‹rev_length›. The length of a reversed list.›
lemma rev_length:
  fixes xs :: "'a list"
  assumes ne: "xs ≠ []"
  shows "length (rev xs) = length xs"
  by stored_proof
```

- The `text` line's lead: the kind capitalised and the name in a
  cartouche, `Lemma ‹rev_length›.`; the line is COMMON.md §2's.
- The attributes in brackets after the name, where there are any:
  `simp` where the mark is set, then the recorded
  `concept_rule_attribute` and `cong_rule_attribute` (§6), each where
  there is one, `lemma center_comm [simp, concept_intro!]:`, `lemma
  eqm_add [cong "eqm p"]:`. Without one, no brackets. The relation of
  `cong_rule` goes to the evaluation with its formal comments translated
  (COMPILATION.md §3), so the attribute recorded from it is what the file
  carries.
- A variable without `type` is fixed bare (`fixes xs`); an empty
  `for_any`, `abbrevs` or `premises` omits its clause.
- The abbreviations under `abbrevs`, between `fixes` and `assumes`,
  joined by ` and `, each its name, ` = ` and its term:
  `abbrevs ?Q = "quotient G N"`.
- Each premise under `assumes`, joined by ` and `: its name and a colon
  when it has one (§2), then its term; a premise of the second form its
  proposition, then `(structure)` where it sets `use_syntax`, which makes
  the structure an implicit structure of the statement and of its proof:

```
lemma comm:
  fixes G and x and y
  assumes comm_group_G: "comm_group (G :: 'a comm_group)" (structure) and hx: "x ∈ carrier" and "y ∈ carrier"
  shows "x * y = y * x"
  by stored_proof
```

- Every piece of Isabelle text — a name, a variable's type, a term —
  but an abbreviation's name, which Isabelle takes only bare, is written
  through the theory's `print_name` (SESSION_AND_THEORY §2): `lemma "open":`, `fixes "for"`, `assumes "if":`; `fixes xs :: "'a"`
  quoted, a conclusion `True` bare, `"P x"` quoted.
- The terminal proof, `by stored_proof`, `by (stored_proof ID<N>)` or
  `sorry`, is `Proof_Obligation`'s `proof_text()` (COMMON.md §3); the
  `stored_proof` method's import is the plugin's (PLUGIN_SYSTEM §1;
  SESSION_AND_THEORY §2).
- The text in the `unicode` spelling; the file takes the `\<name>` form
  from the compile's conversion (COMPILATION.md §2) and reads as Unicode
  in jEdit all the same.

## 6. Evaluation

The evaluator runs the statement and admits it, never a proof
(ARCHITECTURE §3.6), and never runs the `text` command. It goes through
the ML interfaces. `Proof_Obligation`'s `_opr_call` (COMMON.md §3)
sends the class's callback — `evaluation_callback`,
`TAT.Theorem.evaluate` — the input slot, `goal_state`, the resulting
slot, and its `message()`: `kind`, `name` and `goal_structure()` — the
`for_any` variables with their types, the premises, each its name or
none, its proposition and whether it is marked, the
conclusion, the abbreviations, each its name and its term —; then the marks — `simp`, `concept_rule`'s `safe` or none,
`cong_rule`'s relation or none — and the two recorded attributes, each
or none; then the `concept` of each premise of the second form, its path
and its text (`concept_fields`); each `IsaTerm` as its `ascii` (§2, §4). A marked premise is
assumed with the structure mark in its input
(`Syntax.add_structure_mark`), as `(structure)` after it gives it; a
premise without a name with the empty binding; the abbreviations are
the `abbrevs` element, empty where there are none. The callback is built by
`TAT_Proof_Obligation` (COMMON.md §3) from `Theorem`'s two steps:
`open_goal`, the `lemma` command's transition with the fact's
attributes and, on the open goal, the two checks below, the attributes
decided as the last part of this section says, yielding the two
attributes, the notice of a covered rule and the messages on what no
structure reads; `after_admission`, the
hint of that part.
Between the two the callback applies the half of `sorry` that ends a
toplevel goal (`Isar_Cmd.global_skip_proof`):

```
Toplevel.local_theory_to_proof NONE NONE
  (Specification.theorem_cmd … Element.Fixes / Element.Abbrevs / Element.Assumes / Element.Shows …)

Toplevel.end_proof Proof.global_skip_proof
```

— the shape of `begin_theory`, through `apply_transition`, no proof step.
The first's result, the goal open and no step taken, goes into
`goal_state`, where the proof construction and the proof check find
their goal; the second's into the resulting slot (COMMON.md §3): at
theory level the same four steps as a hand-written `theory_init …
exit_global`, and inside a `Context` or a concept's block the statement
is checked in that context, as ARCHITECTURE §2 promises. A failure is
`Proof_Obligation`'s (COMMON.md §3). Before the statement runs, `open_goal`
reads the `concept` of each premise of the second form as a type in the
input state's context, type abbreviations kept as a concept's header
reads its types, and refuses each that `Concept_Package.dest_written`
does not tell a concept's type, a message for each, by
`TAT_Theorem.concept_messages`, which a concept's axioms share; its
components share the sentence (CONCEPT.md §6):

```
The field `statement.premises[0].concept` must be a concept with its type arguments, such as `'a group`: `'a list` is not one.
```

On the open goal, `Theorem`'s
`open_goal` refuses the statement whose
free variables — in the goal, or in the premises assumed beside it —
`for_any` does not declare and the input state's context does not fix
— a concept's structure `𝒮` inside its block (CONCEPT.md §6) —, which
Isabelle fixed by itself (§2): the
same failure, one message naming them in alphabetical order,

```
Undeclared variable `x`: declare it in `for_any`.
Undeclared variables `x` and `y`: declare them in `for_any`.
```

Its head, `Undeclared variable(s) …`, is written by one writer of
TAT_Theorem.ML, which the axioms' sentences of CONCEPT.md §6 share with
the axioms named after the variables; the lists are joined by its
`series`, the twin of the framework's `exceptions.series`.

On the same free variables, `open_goal` runs the unused-variable check
(COMMON.md §4): the `for_any` variables that are none of them — an
occurrence only under the agent's own `⋀x.` binds another `x` — refuse
the statement with COMMON.md §4's one message, its path
`statement.for_any`, after the undeclared-variable message when there
is one.

Otherwise `_opr_answer` returns `Ready`: `Theorem`'s
`record_from_evaluation` records the two attributes `open_goal`
yielded, and answers the messages on what no structure reads (below),
the notice and the hint, where there are any, as
the `Ready`'s messages, which the framework prints as a `Notice:`
block (PRINT.md §3). The proof check
and the proof construction, with their callbacks
`TAT.Proof_Obligation.check` and `TAT.Proof_Obligation.construct`, are
`Proof_Obligation`'s (COMMON.md §3).

**What no structure reads.** A symbol or a name that a concept provides
is read as a structure's only where the structure is an implicit
structure: beside a plain `group G`, a bare `*` is Isabelle's own
multiplication and a bare `carrier` a constant or a free variable, with
no word from Isabelle. TAT tells the agent in one of two forms, at most
one for a statement.

The first names the structure. `TAT_Theorem.structure_messages` hands
each statement — its fields, each its path and its parses, in the
context its clause was parsed in — to the concept package's
`Concept_Notation.unmarked_structures`. That finds each concept fact
`C K` the statement writes without a structure mark — a premise of the
second form with `use_syntax` false carries none — together with the
places, written without a subscript and without `⇩∅`, whose symbols or
names `C` provides, that no structure reads as the statement stands and
that read as `K`'s, well typed. A message for each such `K` names the
fields that write them and their keys, each once, joined by `series`:

```
In the field `statement`, `*` is not read as `G`'s. If you mean `G`'s, give `group G` as the premise `{"structure": "G", "concept": "'a group", "use_syntax": true}`.
In the field `statement`, `*` and `carrier` are not read as `G`'s. If you mean `G`'s, give `group G` as the premise `{"structure": "G", "concept": "'a group", "use_syntax": true}`.
```

The object's `concept` is `C` at the type arguments under which its type
is `K`'s, `...` where they are not determined. Where a binder of the
statement binds a variable of `K`, or the statement takes no premise, as
a concept's `where` term (CONCEPT.md §6), the remedy is the subscript
holding the concept fact `C K` as Isabelle prints it, the reading the
package tried:

```
In the field `components[1].where[0].term`, `*` is not read as `G`'s. If you mean `G`'s, write `*⇘group G⇙`.
In the field `components[1].where[0].term`, `*` and `carrier` are not read as `G`'s. If you mean `G`'s, write `*⇘group G⇙` and `carrier⇘group G⇙`.
```

These messages come first in the `Ready`, and the framework shows such a
notice once until the node changes (PRINT.md §4). They also follow the
messages of the undeclared-variable and the unused-variable check, where
a name read as a free variable shows.

The second form follows a refused reading where the first has nothing
for the statement: `TAT_Theorem.refusal_messages` gives, statement by
statement, the first form's messages or else this sentence. A refusal
after the statement step, of an attribute or of the covering check,
carries neither. When Isabelle refuses to read a
statement — `Theorem`'s `lemma` transition, `Inductive`'s rules
(INDUCTIVE.md §6) —, or refuses the command of a `ConceptInstance` for
any reason, a sentence follows its messages for each statement whose
parse carries no structure mark, of either kind and anywhere, and writes
symbols without a subscript that no implicit structure of the input
context provides. A premise that sets `use_syntax` is sent with the mark
(§2), so a statement with one gets none. The symbols are the concept's
symbols the parse writes (`Concept_Notation.dest_trigger` with no
index), less those `Concept_Notation.notations` lists in the context,
what `concept_syntax` lists (CONCEPT_SYNTAX.md); names are left to the
undeclared-variable check. The sentence comes only when the
node names a concept's type in a field — a premise's `concept`, a
`for_any` variable's `type`, for `Inductive` a constant's `type`, for a
`ConceptInstance` a condition's `concept` or a parameter's `type`, its
own `concept` not counting —, each read as the concept check reads it,
so a refused statement of plain HOL gets none. One writer,
`TAT_Theorem.symbol_messages`, with one template:

```
In the field `statement`, `*` is not read as a structure's: the statement has no premise with `use_syntax` true. If you mean a structure's, give it such a premise, or write the subscript, e.g. `*⇘...⇙`.
```

The symbols, each as the concept package writes it
(`Concept_Notation.key_text`), are listed once, premises first and an
outer symbol before an inner one, joined by `series`, with `are` for
more than one: `*` and `𝟭` are not read …, `*`, `𝟭` and `≤` are not
read …. The example is the first symbol, its structure written `...`.
The conditions of a `ConceptInstance` and the terms of its `where` are
several fields of one statement (CONCEPT_INSTANCE.md §6): a mark on one
condition is read in all of them. In both forms one sentence names the
fields that write such keys, with `instance` and `condition` for
`statement` and `premise`; the first form's object starts with
`"name": "..."`, since a condition needs a name.

**The attributes.** The command runs with them in its binding, read
by `TAT_Mixfix.read_attribs` as the file writes them (§5); no
`declare` follows. Each attribute acts on the fact when the goal is
admitted. What the command runs with, `TAT_Proof_Obligation.decide`
decides (COMMON.md §3): the command runs as a probe, `needed` answers on
the probe's state, and only where the answer differs does the command
run again with it.

- `simp` is written `simp`.
- `cong_rule: R` is written, at every evaluation, from the open goal's
  statement — the premises assumed past the input state's context, then
  the conclusion, in the normal form the stored fact has
  (`Drule.norm_hhf`) — by `TAT_Theorem.cong_rule_text`, which a
  concept's axiom uses too (CONCEPT.md §6):
  `simplifier_relation "R"` where the conclusion of its
  rule form under `⋀` and `⟹` is `equivp t`, `cong "R"` otherwise, `R`
  the agent's text as Isabelle's string token. `[simplifier_relation]`
  registers `t` and checks that `R` is `t`.
- `concept_rule` is decided once: the probe runs without any attribute
  and its goal is admitted, so that the fact is registered nowhere. On
  the fact's rule form, where its conclusion is a concept fact
  (`Concept_Package.dest_fact`), the package's
  `Concept_Reasoner.rule_attribute` answers `concept_intro`, written
  `concept_intro!` where `safe` is true, or `concept_extraction`; then
  the covering check below. A conclusion that is no concept fact, or a
  rule the package takes as neither, is refused.
- The rule form is `Object_Logic.rulify`'s: in HOL `∀` becomes `⋀`, `⟶`
  becomes `⟹`. Where it differs from the statement, either rule
  attribute has `rule_format, ` at its head, and the fact is stored in
  rule form.
- The probe runs with what is recorded. Under a recorded
  `concept_rule_attribute` the admission is tried on the probe's state;
  where Isabelle refuses it there, the evaluation decides again, as with
  nothing recorded. A lemma whose recorded attributes stand opens its
  goal once.

An attribute Isabelle refuses when the goal is admitted — a relation it
cannot register, a congruence rule of another relation — refuses the
node with Isabelle's messages, as any refusal (COMMON.md §3).

The covering check (`Concept_Fact.covering`) asks the context of the
admitted probe for the rule's conclusion, its premises assumed as they
are where the rule is used. Proved with no rule, or with one, the node
is refused; with two to ten, the notice lists them; with more, or not
proved, nothing is said. The node is named by its kind; a rule is
printed as `name: statement` (`Proof_Context.pretty_thm_name`, the
statement of `Variable.import_vars`), or by its statement alone where
the package recorded no name. The refusals, the second two where the
mark fits no kind, the last of those on a lemma that carries `simp`:

```
The lemma as a concept rule is redundant: Isabelle derives its conclusion from its premises without any rule. Remove the attribute `concept_rule`.
The lemma as a concept rule is covered by the rule `center_comm: grp G ⟹ cgrp (center G)`. Remove the attribute `concept_rule`.
The lemma is not recognized as any concept rule that Isabelle can utilize. Replace the attribute `concept_rule` with `simp`, or remove it.
The lemma is not recognized as any concept rule that Isabelle can utilize. Remove the attribute `concept_rule`.
```

The notice, given by the evaluation that decides and by no later one:

```
The lemma as a concept rule is redundant and covered by the composition of the following rules:
  tw_grp: grp G ⟹ grp (tw G)
  center_comm: grp G ⟹ cgrp (center G)
Consider removing the attribute `concept_rule`.
```

The hint: `after_admission`, on a lemma not marked `concept_rule`, asks
the same of its rule form in the admitted state — a concept attribute
for it, and the covering check not proving its conclusion — and gives, at every
evaluation where both hold:

```
It seems a rule that can augment Isabelle's automated reasoning about concept facts. Consider attributing it with `concept_rule`.
```

## 7. The jobs and the mark

The proof construction, `Proof_Job`, the proof check, `Proof_Check`,
their callbacks `TAT.Proof_Obligation.construct` and
`TAT.Proof_Obligation.check`, their sentences, and the two-slot mark
`(<status>, <proof>)` are `Proof_Obligation`'s (COMMON.md §3);
`Theorem` names no assertion, and its refutation sentence
(`refutation_sentence`, COMMON.md §3) is `` `lemma_rev_length` may not
hold ``. `Theorem`'s own words are `valid_word` and `invalid_word`:
`valid statement` (`ready`) and `invalid statement`
(`cannot_evaluate`). Its line reads
one of eleven ways, plus the tags of CONSTRUCT_INTERACTION §6:
`automatic construction` for every agent, `needs your answer …` for the
owner:

```
(valid statement, proof not started)  (valid statement, proving)         (valid statement, failed to prove)
(valid statement, unchecked proof)    (valid statement, proof checking)  (valid statement, proven)
(valid statement, bad proof)
(invalid statement)
(not evaluated)                       (not evaluated, proof not started) (not evaluated, failed to prove)
```

## 8. What it prints

`print_fields` (PRINT.md §3) writes the statement and `english`, under
`Recall` at depths 0 and 1 and at a quickview's focus, once (PRINT.md
§4); in every mode but the briefing the framework writes the
evaluation's messages after it (a leaf is never on a focus's path):

| mode | `print_fields` writes |
| --- | --- |
| `Out_Focus` | not called |
| `Briefing` | not called |
| `Relative_Focus`, a focus | the statement, `english` |
| `Recall`, depth 0 and 1 | the statement, `english` |
| `Recall`, depth 2 and 3 | not called |

Wherever it writes, the node's line and what it writes hold every
authored field: its `shows_every_field` is true. The marks are
on the line there, as its caption after the id and a space
(`caption_joiner`; PRINT.md §1), answered where the node is detailed
and `_shows_fields` holds (PRINT.md §4): in the schema's order, `simp`,
`safe concept_rule` or `unsafe concept_rule`, `cong_rule` and the
relation as Isabelle's string token, `- lemma_eqm_add [simp, cong_rule
"eqm p"] (valid statement, proven)`. A lemma without a mark has no
brackets. What `concept_rule` became is not printed.

The statement is written from the stored text, without a round trip to
Isabelle: the conclusion alone on the first line, as written; `if` and
the premises, one a line, aligned, each after the name the lemma writes
it with (§2, `Statement.premise_names`), a generated one included, and a
colon, a premise of the second form as its proposition, then
`⟦structure⟧` where it sets `use_syntax`; one `for` line, the variables
joined by `and`, each with `:: <type>` where it has one; one `abbrevs`
line, written as the file writes the clause (§5). Every premise, name,
type and term but an abbreviation's name is written through `print_name`
(SESSION_AND_THEORY §2).
No `if` without premises, no `for` without variables, no `abbrevs`
without abbreviations. `english` follows; no line carries a key.

An amend is written from what `recall` shows. A premise with the mark is
of the second form with `use_syntax` true, and its fields are read back
from the line. One without the mark reads back as the ordinary premise of
that name and term, or as the second form with `use_syntax` false: the
lemma writes both alike and the goal structure (§4) is the same, so the
stored proof stands.

```
length (rev xs) = length xs
if ne: "xs ≠ []"
for xs :: "'a list"
The length of a reversed list
```

```
x * y = y * x
if comm_group_G: "comm_group (G :: 'a comm_group)" ⟦structure⟧
   hx: "x ∈ carrier"
   "y ∈ carrier"
for G and x and y
Multiplication in a commutative group commutes
```

```
x *⇘G⇙ y = y *⇘G⇙ x
if comm_group_G: "comm_group (G :: 'a comm_group)"
   hx: "x ∈ carrier⇘G⇙"
   "y ∈ carrier⇘G⇙"
for G and x and y
Multiplication in a commutative group commutes
```

The evaluation's messages are the framework's to print (PRINT.md
§3–§4): after the statement, as an `Error:` block while the node is an
obstacle and as a `Notice:` block when a `Ready` carries messages;
whole under `Recall` at depth 0 and 1, elsewhere while the agent has
not seen them.

The jobs' blocks are `Proof_Obligation`'s (COMMON.md §3). A pending
question is never printed here; the tag on the line sends the agent to `check_construct`, after
the tag `automatic construction` when that setting is on
(CONSTRUCT_INTERACTION §6). The line
with a question waiting; a focus in a quickview after a failed proof
construction, and after the agent refuted the statement, for an agent
whose context holds the node's fields (PRINT.md §4); a node under
`recall` whose stored proof failed its check:

```
- lemma_rev_length (valid statement, proving, needs your answer, call `check_construct` to see it)
```

```
- lemma_rev_length (valid statement, failed to prove)
  No proof was found:
    Sledgehammer timed out on every prover; the goal needs an induction the search did not attempt.
```

```
- lemma_rev_length (valid statement, failed to prove)
  `lemma_rev_length` may not hold:
    For xs = [a, b], rev xs = [b, a] differs from xs while the premise xs ≠ [] holds: the statement fails as stated.
```

```
- lemma_rev_length (valid statement, bad proof)
  length (rev xs) = length xs
  if ne: "xs ≠ []"
  for xs :: "'a list"
  The length of a reversed list
  The proof no longer holds.
```

The focus after the failed proof construction, for an agent whose
context lacks the node's fields:

```
- lemma_rev_length (valid statement, failed to prove)
  length (rev xs) = length xs
  if ne: "xs ≠ []"
  for xs :: "'a list"
  The length of a reversed list
  No proof was found:
    Sledgehammer timed out on every prover; the goal needs an induction the search did not attempt.
```

## 9. Id properties

None declared: a leaf's component is the last of every id, and the
framework's defaults stand (MCP_SPECIFICATION §2.1).
