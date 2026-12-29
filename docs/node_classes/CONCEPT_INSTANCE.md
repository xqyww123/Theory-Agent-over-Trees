# The `ConceptInstance` and `ConceptFamily` node classes

Status: designed in ai-artifacts/CONCEPT_INSTANCE_NODE_PLAN.md
(reviewed); the agent-facing sentences below are the owner's.
Implemented 2026-12-23.

A `ConceptInstance` defines an instance of a concept as a constant or a
function — the group of the integers, `zmod p` for an `int` `p` — and
leaves to be proved that it satisfies the concept: the command
`concept_instance` of the concept mechanism (contrib/concept). Where a
component is assigned several values that Isabelle cannot show equal, it
leaves their equality to be proved first, and the command
`satisfies_concept_axioms` then states what the concept demands (§6). A
`ConceptFamily` declares a name under which instances are defined along
the lattice of concepts, from general to specific, `int.monoid`,
`int.group`: the command `concept_family` (§9).

Where the instance stands decides what it is:

| place | the instance | its name in Isabelle |
| --- | --- | --- |
| the theory, `name` no family | a global one | `zmod` |
| the theory, `name` a family | a member of the family, which takes over the components of the earlier members | `int.group` |
| the context of a concept, opened by `Concept` or `ConceptContext` | a nested one, which takes the context's structure `𝒮` as its first argument | `group.sub` |

`ConceptInstance` is a `Leaf` with proof obligations, on the plugin's
`With_Proof_Obligations` (COMMON.md §3) — `class
ConceptInstance(With_Proof_Obligations, Leaf)` —, from which it derives
its jobs and the two slots of its mark; its evaluation is its own (§6).
`ConceptFamily` is a `Leaf` with no obligation and no jobs. The Python
half of both is `isabelle_theory_agent/std/concept_instance.py`, the ML
half `Isabelle_Std/ML/TAT_Concept_Instance.ML`. Their agent-facing
wording lives here, pinned by test/test_concept_instance.py.

Two kinds, `concept_instance` and `concept_family`. Their id components
are headed by `instance` and `family` (`id_head`, PLUGIN_SYSTEM §2):
`instance_int_group` (§4), `family_int`.

## 1. Fields

| Field | Type | |
| --- | --- | --- |
| `kind` | `concept_instance` | authored |
| `english` | what is defined, `str` | authored |
| `name` | `str`, the constant's name or a family's, or a member's full name, `int.group` (§4) | authored |
| `concept` | an `IsaTerm`, the concept with its type arguments, `int group` | authored |
| `parameters` | the parameters of the instance, each a `Variable` (THEOREM.md §2); empty when there are none | authored |
| `conditions` | what the parameters must satisfy, each a `Premise` of either form (THEOREM.md §2); empty when there are none | authored |
| `where` | the values of the components, each a `ComponentSpec` (CONCEPT.md §2), or `inherit from family`; an empty list when the agent leaves it out | authored |
| `full_name` | `str`, the instance's name in Isabelle, recorded by every evaluation that goes through (§6); None until one has | recorded |
| `equalities` | the equations the instance leaves to be proved, each an `Equality` (§6), recorded with `full_name`; None until then | recorded |
| `failed_obligation` | the key of the obligation the last construction did not prove (§7), or None | recorded |

Every field is stored, `name` as authored, and read with `rows.get`, so
that a missing row is refused at start. The node keeps `name` as
`written_name` and computes two names from it (§4).

## 2. The construct

The subgroup of a group on a normal set, in the context of `group`:

```json
{
  "kind": "concept_instance",
  "english": "The subgroup N of a group, given that N is normal",
  "name": "normal",
  "concept": "'a group",
  "parameters": [{"name": "N", "type": "'a set"}],
  "conditions": [
    {"name": "subgroup", "structure": "sub N", "concept": "'a group", "use_syntax": false},
    {"name": "conj", "term": "⋀g n. g ∈ carrier ⟹ n ∈ N ⟹ g * n * inv g ∈ N"}
  ],
  "where": [{"component": "others", "term": "sub N"}]
}
```

`use_syntax` true on `subgroup` would make `carrier` and `*` in `conj`
those of `sub N` (THEOREM.md §2), and the condition would hold of every
subgroup.

`gen` normalises every piece of Isabelle text and `english`: newlines
become spaces and runs of whitespace one space. An entry of `where`
gives one component, by the path `Concept`'s entries take, or, by
`others`, all those not listed. `transparent`, true when left out, is the
command's `(transparent)`, which lets simp unfold the components the entry
gives to their values.

The class's construct schema:

```jsonc
{
  "type": "object",
  "description": "Defines an instance of a concept as a constant/function",
  "properties": {
    "kind":       { "const": "concept_instance" },
    "english":    { "type": "string", "description": "what is defined, in English" },
    "name":       { "type": "string", "description": "name of the constant (example: `zmod`). Or the name of a family, if you mean to extend the family to the concept" },
    "concept":    { "type": "string", "description": "with its type arguments, example: `int field`" },
    "parameters": { "type": "array", "items": { "$ref": "#/$defs/Variable" },
                    "description": "parameters of the instance function. Example: `p :: int` in `zmod p`" },
    "conditions": { "type": "array", "items": { "$ref": "#/$defs/Premise" },
                    "description": "what the parameters must satisfy. Example: `prime p` for `zmod p` to be a field. Each needs a name. Consider whether to assume that the structures used in `where` satisfy their concepts" },
    "where":      { "anyOf": [ { "type": "array", "items": { "$ref": "#/$defs/ComponentSpec" } },
                               { "type": "string", "enum": ["inherit from family"] } ],
                    "description": "Specify all components except those inherited from the family. In field `component`, you can use keyword `others` to denote all those not listed",
                    "default": [] }
  },
  "required": ["kind", "english", "name", "concept", "where"],
  "additionalProperties": false,
  "$defs": { ...VARIABLE_DEFS, ...PREMISE_DEFS, ...COMPONENT_SPEC_DEFS }
}
```

`Variable` and `Premise` are THEOREM.md's, `ComponentSpec` CONCEPT.md's.

What the class does not take: the command's clause `rewrites`; its short
form `x: D = t`, which is one entry `others`; a condition written as a
concept's type, which would declare a parameter (§6); `attributes`, since
the command takes none on a condition and the concept package gives the
instance's facts theirs; `children`: `ConceptContext` opens the context
of an instance.

## 3. Descriptions

The class:

```
Defines an instance of a concept as a constant/function
```

`english`:

```
what is defined, in English
```

`name`:

```
name of the constant (example: `zmod`). Or the name of a family, if you mean to extend the family to the concept
```

`concept`:

```
with its type arguments, example: `int field`
```

`parameters`:

```
parameters of the instance function. Example: `p :: int` in `zmod p`
```

`conditions`:

```
what the parameters must satisfy. Example: `prime p` for `zmod p` to be a field. Each needs a name. Consider whether to assume that the structures used in `where` satisfy their concepts
```

`where`:

```
Specify all components except those inherited from the family. In field `component`, you can use keyword `others` to denote all those not listed
```

Those of `Variable` and `Premise` are THEOREM.md §3's, those of
`ComponentSpec` CONCEPT.md §3's.

## 4. `gen`, the names and the amend

**The names.** The id shows the constant or the family and the concept,
`instance_int_group`, since the members of a family share its name. The
node holds three spellings, the last two computed from the first and
`concept`:

| attribute | `int.group`, or `int`, with `int group` | read by |
| --- | --- | --- |
| `written_name` | the authored `name` | the print, the store, the refusals of a name |
| `declared_name` | `int` | the command and the goal structure |
| `name` | `int_group` | the framework, for the id |

The concept's part is the type constructor written last in `concept`,
without its qualifier, in the letters of an id as `ConceptContext`
derives them from a target (CONCEPT_CONTEXT.md §4):

| `concept` | the concept's part |
| --- | --- |
| `int group` | `group` |
| `('a, 'b) group_hom` | `group_hom` |
| `int Group.group` | `group` |

`gen` refuses, first, a blank `concept` and one that does not end with a
name; then a `name` outside the id grammar without hyphens. A `name`
with a dot whose last part is the concept's is read as the member of the
family before the dot; every other name with a dot is outside the
grammar:

```
The field `concept` must not be blank.
`int group)` is not a known concept.
`int.monoid` is not a valid constant name: a constant name starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
```

**The conditions' names.** A condition written without a name gets one,
as a lemma's premise of the second form does (THEOREM.md §5):
`group_K` for the structure `K` of the concept `group`, `group` where the
structure is no identifier, and `cond` for an ordinary condition; a taken
name gets `1`, `2`, …. The name is computed, not stored, and the node
prints it.

**The field check** (PLUGIN_SYSTEM §2) refuses, in this order, with the
shared sentences: `concept` holding `_` (`check_no_dummy_type`,
COMMON.md §4); `parameters` by `check_variables`, a type holding `_`
included (COMMON.md §4); `conditions` by `check_premises`, their written
names and a `concept` holding `_` (THEOREM.md §4);
of each entry of `where`, a `component` that is not identifiers joined
by dots, and a blank `term`. A component given twice is Isabelle's to
judge (§6).

**The amend.** `goal_structure()` is every field but `english`: the
declared name, the concept, the parameters, the conditions with the names
they have, and the entries of `where` with `transparent` after its
default. A proof can cite the constant and the conditions by name, and
`transparent` and the order of the entries can change the subgoals. An
amend that changes none of them carries the outcome of the proof
construction over (COMMON.md §3), and with it, under the same question,
`full_name`, `equalities` and `failed_obligation`, from which the failure
block is written (§7).

An edit of a family or of an earlier member needs nothing here: every
later node is evaluated again, and the stored proof is checked on the new
goal.

## 5. Emission

The `text` line without a lead (COMMON.md §2); then the command, the
clauses `where`, `if` and `for` each when there are any, one entry and
one condition a line, and the proof:

```
text ‹The subgroup N of a group, given that N is normal.›
concept_instance normal: "'a group"
  where others = "sub N" (transparent)
  if subgroup: "group (sub N :: 'a group)"
    and conj: "⋀g n. g ∈ carrier ⟹ n ∈ N ⟹ g * n * inv g ∈ N"
  for N :: "'a set"
  by stored_proof
```

- An entry is written `(transparent)` unless its `transparent` is false.
  `inherit from family` and an empty list write no `where`.
- A condition stands after the name it has (§4), a premise of the second
  form as its proposition, then `(structure)` where it sets `use_syntax`.
- Every piece of Isabelle text but an entry's path goes through the
  theory's `print_name`.
- The proof is `proof_text`'s (COMMON.md §3), `.` where the concept
  demands nothing that Isabelle does not see by itself.

Where there are equalities, their proofs come first, each under `subgoal`
when there are several, and `satisfies_concept_axioms` states the rest:

```
text ‹The integers from n on, under addition.›
concept_instance above: "int monoid"
  where carrier = "{x. n ≤ x}" (transparent)
    mult = "(+)" (transparent)
    one = n (transparent)
    carrier = "{n..}" (transparent)
    one = "n + 0" (transparent)
  if nonneg: "0 ≤ n"
  for n :: int
  subgoal by stored_proof
  subgoal by stored_proof
  done
satisfies_concept_axioms
  by stored_proof
```

```
text ‹The naturals among the integers, ordered.›
concept_instance nats: "int ordered_set"
  where carrier = "{0..}" (transparent)
    ord = "int.order" (transparent)
  by stored_proof
satisfies_concept_axioms
  .
```

## 6. Evaluation

**The place.** The node may stand in the theory, under any `Section`, in
the context of a concept, and in the block of a `Typedef` or a
`QuotientType`, whose Lifting setup lets the proof of an instance on the
new type use `transfer`. A `LiftingContext` is an unnamed context, where
the command is refused: `cannot_stand_under` answers `Move it out.` for
one at any depth (COMMON.md §1). In the context of an instance, opened by
`ConceptContext`, the command is refused too; that class's `cannot_hold`
answers (CONCEPT_CONTEXT.md §6).

The callback, `TAT.ConceptInstance.evaluate`, is one operation, from the
input slot into the resulting slot, with the slots of the two goals (below)
and the message as its further arguments.

**The message**: the goal structure
(§4); the name as written where it is a member's full name; and the
conditions' `concept` fields, each its path and its text, which step 2
below judges.

**The first command**, `open_goal` in the ML, from the input state. The
instance is a member of a family where it stands in no concept's context and its
declared name is a family, the command's own test
(`Concept_Instance.is_family`).

1. What only a member may say is refused elsewhere: `inherit from
   family`, and a member's full name as `name`.

   ```
   `zmod` is not a family, so you cannot say "inherit from family".
   An instance in a concept's context is not a member of a family, so you cannot say "inherit from family".
   `int` is not a family, so you cannot name the instance `int.group`.
   Bad name `int.group`. If you meant `int` as a family, you cannot extend a family in a concept's context.
   ```

2. The conditions are refused where a `concept` names no concept
   (`TAT_Theorem.concept_messages`, THEOREM.md §6) and where a `term`
   reads as a type with the parameters fixed, as the command reads a
   condition: of a concept's type it would make a parameter that
   `parameters` does not declare. One refusal carries the messages of
   all.

   ```
   The field `conditions[0].term` must be a proposition: `'a group` is a type.
   ```

3. The command, `Concept_Instance.instance_cmd` through
   `Toplevel.local_theory_to_proof`. Where it refuses, the conditions are
   opened as the premises of a lemma that fixes the parameters, and a
   variable left free there is told in place of the command's messages,
   which name internal constants:

   ```
   Undeclared variable `p`: declare it in `parameters`.
   Undeclared variables `p` and `q`: declare them in `parameters`.
   ```

   Every other refusal is Isabelle's text: a concept that is none, a path
   that names no component, components not specified, a reserved name of a
   condition, and all that concerns the earlier members of the family.

4. On the open goal, whose context assumes the conditions first, in the
   order written, a parameter that occurs in no condition and in no term
   of `where` is refused with the shared sentence (COMMON.md §4) under
   `parameters`; an occurrence in a type does not count. A member of a
   family is not checked: a member and those that continue it have the
   same parameters, and one of them may use what another does not.
   `open_goal` yields the names of the conditions in which neither a
   variable nor a type variable occurs, and the sentences below that name
   a structure.

**The equalities and the axioms.** The goal states what the concept
demands of the instance, its axioms: one subgoal, several or none. Or it
states, in their place, that the values assigned to one component are
equal, one equation a subgoal, where Isabelle cannot show it by itself. A
component is assigned two values

- by two entries of `where`: `carrier = {0..}`, and `ord = int.order`,
  whose own `carrier` the concept makes the instance's;
- by an entry and an earlier member of the family;
- by one entry, a structure two components of which the concept makes the
  same.

`Concept_Instance.equalities_of`, asked of the goal's context, tells the
two kinds of goal apart, and of each equation the component and what
assigned its two sides. A goal of equations goes into the slot
`equalities_state` and is admitted, which defines the constant; then
`satisfies_concept_axioms` (`Concept_Instance.axioms_cmd`) states the
axioms. Their goal goes into the slot `axioms_state` and is admitted. A
refusal anywhere empties both slots, and `equalities_state` is empty where
there are no equations.

`equalities` records each equation, in the order of the subgoals; one that
stands for several components or assignments is told by the first:

| `Equality` | |
| --- | --- |
| `component` | the component's path, `ops.add.carrier` |
| `stored` | what assigned the left side: the index of an entry of `where`, or the full name of the earlier member |
| `given` | the index of the entry that assigned the right side |
| `routes` | the two paths by which one entry assigned both sides; None otherwise |
| `equation` | its text |

`goal_hashes` (COMMON.md §3) holds the hash of each equation, taken as a
goal of its own, then that of the axioms where they have a subgoal.

**What no structure reads.** An instance is one statement for the
sentences of THEOREM.md §6, its fields the conditions and the terms of
`where`: a structure mark on one condition is read in all of them, one
written in a term of `where` in that term alone. The term is read at the
type of the component it gives, as the command reads it: for an `int
group`, the `*` of `λx y. x * y` cannot be `G`'s where `G` is an `'a
group`. A term given for a component that is a structure is read without
that type. Where one of the fields does not parse, there is no sentence.
A structure that a condition or a term names without a mark, `group G`,
gets one sentence for the symbols and names of its concept that no
structure reads and that a mark would make `G`'s:

```
In the field `conditions[1]`, `*` is not read as `G`'s. If you mean `G`'s, give `group G` as the condition `{"name": "...", "structure": "G", "concept": "'a group", "use_syntax": true}`.
In the fields `conditions[1]` and `where[0]`, `*` and `carrier` are not read as `G`'s. If you mean `G`'s, give `group G` as the condition `{"name": "...", "structure": "G", "concept": "'a group", "use_syntax": true}`.
```

For a structure bound inside a term, the sentence says to write the
subscript (THEOREM.md §6). These sentences follow the messages of a
refusal by step 3 or 4, and stand first among the messages of a `Ready`.
Where there is none and the command refuses, the sentence that names no
structure follows Isabelle's text, if a condition's `concept` or a
parameter's `type` names a concept's type:

```
In the fields `conditions[1]` and `where[0]`, `*` is not read as a structure's: the instance has no condition with `use_syntax` true. If you mean a structure's, give it such a condition, or write the subscript, e.g. `*⇘...⇙`.
```

**The notices.** After the last admission the callback yields the
instance's name in Isabelle, which the node records as `full_name`, and
what was defined. The `Ready` carries a message on it, the constant as `Concept`'s notice
writes one (CONCEPT.md §6), with the short way of writing it in a
concept's context (`TAT_Subscript_Syntax`, COMMON.md §4):

```
Defined constant:
  group.sub :: "'a group ⇒ 'a set ⇒ 'a group" ("sub⇘𝒮⇙")
```

or, for a member of a family that defines none, the concept whose type it
shares and the member whose constant is used:

```
Defined no constant: `comm_group` shares the type of `group`, so `int.group` is used.
```

and one more where `open_goal` yielded a condition:

```
No parameter occurs in the condition `p`.
No parameter occurs in the conditions `p` and `q`.
```

## 7. The jobs and the mark

**The obligations** (COMMON.md §3) are the equalities, each under its
component and its equation, `carrier: {0..} = UNIV`, then the axioms, under
the key `axioms`, unless they have no subgoal. An equality is known by what
it states, so that its proof stands wherever a later evaluation states it
again; the axioms' proof is checked on whatever goal a later evaluation
leaves. Each is proved by an AoA call of its own, one after another, under
AoA's usual task. The class's callbacks `TAT.ConceptInstance.construct` and
`TAT.ConceptInstance.check` take the goals from `equalities_state` and
`axioms_state` and run `TAT_Proof_Obligation`'s two loops on them. A
construction stops at the first goal it does not prove, and
`failed_obligation` names it.

The mark's words are `valid instance`, `unverified instance` and `invalid
instance`, the class being one that defines (COMMON.md §3): under `ready`
the line is `valid instance` alone once the proofs stand, or where none is
owed, and until then `unverified instance` with the proof's word. The line reads one of
`LiftDefinition`'s eleven ways (LIFT_DEFINITION.md §7), with `instance`
for `definition`. While it reads `unverified instance`, the node says what
it owes:

```
The instance is unverified until it is proven to satisfy the concept.
```

`construction_job_class` is `ConceptInstance_Proof_Job`, a `Proof_Job`
with a `failure_header` of its own. Of an equality, refuted or not proven,
it names what assigned the two values — two entries of `where` as written,
an entry and the earlier member, or one entry with the concept and the two
paths — and the equation:

```
The assignments `carrier = {0..}` and `ord = int.order` may disagree on the component `carrier`. Cannot prove `{0..} = UNIV`:
The assignment `add = int_add.group` may disagree with `int.monoid` on the component `carrier`. Cannot prove `{0..} = UNIV`:
The assignment `ops = G1` may violate the concept `rng`, which requires `ops.add.carrier` and `ops.mul.carrier` to be the same. Cannot prove `{0..} = UNIV`:
```

Of the axioms, and where the failure names no obligation, it names the
instance, `full_name`, in place of the node; the header of a failure, and
of a refutation —

```
Failed to prove that `int.group` satisfies the concept:
`int.group` may not satisfy the concept:
```

The notification names the node, whichever obligation failed; without an
assertion a failure's is the shared sentence, and the class gives the
refutation's:

```
No proof of `theory_X.instance_int_group` was found:
`theory_X.instance_int_group` may not satisfy the concept:
```

## 8. What it prints

`print_fields` writes the same lines under `Recall` at depths 0 and 1 and
at a quickview's focus the agent has not read (PRINT.md §4), and
`shows_every_field` is true: `english`, then one keyed line per authored
field in the schema's order, none for `parameters` and `conditions` that
hold nothing. A condition stands after the name it has, `⟦structure⟧`
after one that sets `use_syntax`; after an entry of `where` stands
`(transparent)` or `(opaque)`, what an amend must resend. The node of §2,
evaluated, under `recall`:

```
- instance_normal_group (unverified instance, proof not started)
  The subgroup N of a group, given that N is normal
  name: normal
  concept: "'a group"
  parameters: N :: "'a set"
  conditions:
    subgroup: "group (sub N :: 'a group)"
    conj: "⋀g n. g ∈ carrier ⟹ n ∈ N ⟹ g * n * inv g ∈ N"
  where:
    others = "sub N" (transparent)
  Notice:
    Defined constant:
      group.normal :: "'a group ⇒ 'a set ⇒ 'a group" ("normal⇘𝒮⇙")
  The instance is unverified until it is proven to satisfy the concept.
  Call the `construct` tool to run the proof construction.
```

The string and an empty list are one line each:

```
where: inherit from family
where: []
```

## 9. `ConceptFamily`

| Field | Type | |
| --- | --- | --- |
| `kind` | `concept_family` | authored |
| `english` | what the family stands for, `str` | authored |
| `name` | `str`, in the id grammar without hyphens, refused by `gen` with the grammar's sentence | authored |

The class's construct schema:

```jsonc
{
  "type": "object",
  "description": "Declares a concept family",
  "properties": {
    "kind":    { "const": "concept_family" },
    "english": { "type": "string", "description": "what the family stands for in English" },
    "name":    { "type": "string", "description": "Example: int" }
  },
  "required": ["kind", "english", "name"],
  "additionalProperties": false
}
```

The command is a theory's: `cannot_stand_under` admits the theory and a
`Section` and answers `Move it out.` for any other ancestor. The
evaluation is one transition, `TAT.ConceptFamily.evaluate`; a name that a
concept or an instance has is refused with Isabelle's text, and declaring
a family that exists, here or in an imported theory, changes nothing. The
node prints `english` alone, its id giving the name back
(`shows_every_field` is true), and its mark is the framework's default. It
emits

```
text ‹The structures on the integers.›
concept_family int
```
