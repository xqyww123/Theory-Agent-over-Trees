# The `Concept` node class

Status: designed in ai-artifacts/CONCEPT_NODE_PLAN.md (reviewed twice,
ai-artifacts/review/concept_node_plan_2026-12-14/ and its re-review);
the agent-facing sentences below are the owner's. Implemented, the
Python half 2026-12-14 and the ML half, `TAT_Concept.ML`, 2026-12-18 on
the concept tree of Isabelle2026, where the concept mechanism lives
(contrib/concept); an axiom's marks, the shared `Attributes` (THEOREM.md
§2), with them.

A `Concept` declares a concept — the command `concept` of the concept
mechanism (contrib/concept; its design in the main repository's
ai-artifacts/, entry `CONCEPT_DESIGN_INDEX.md`) — from the concept it
extends, its components and the axioms on them, and holds, inside its
block, the declarations developed under the concept's structure. A
concept is a type of structures, `'a ordered_group`, with a predicate,
`ordered_group :: 'a ordered_group ⇒ bool`, that holds of a structure
exactly when the axioms do; each component is a constant over the
structure, `ordered_group.ord`. Inside the block the structure `𝒮` is
fixed and the predicate of it assumed, and a component is written
without its structure: `x * y` for `x *⇘𝒮⇙ y`.

The declaration runs only at the top level of a theory: the node stands
in its `Theory`, directly or under a `Section`, and its
`cannot_stand_under` refuses every other place; its `cannot_hold`
refuses a `Typedef`, a `QuotientType`, a `LiftingContext` and a
`LiftDefinition` at any depth (§6; COMMON.md §1). A fact a child declares
is stored in its global form, `ordered_group ?𝒮 ⟹ …`, under the name
`ordered_group.<name>`. The class opens no proof obligation and has no
jobs (INDEX.md). It is a `StdBlock` of the plugin `Isabelle_Std` on
`Concept_Block` — `class Concept(Concept_Block)` — and defines its
beginning's two hooks (PLUGIN_SYSTEM §5). `Concept_Block` is the base of
the blocks of a concept or a concept instance, `Concept`'s and
`ConceptContext`'s (CONCEPT_CONTEXT.md): it sets `cannot_stand_under`
and `cannot_hold` (§6), the children header `concept context` (§8), and
the ending's two hooks, `TAT.Concept.close` and one empty line and `end`
(§5, §6). The concept package's `Concept_Package.block_of` answers only
inside a concept's block, not inside an instance's context. `Concept`'s Python half is
`isabelle_theory_agent/std/concept.py`, its ML half
`Isabelle_Std/ML/TAT_Concept.ML`. Its agent-facing wording lives here,
pinned by test/test_concept.py.

One kind, `concept`, which heads the id component:
`concept_ordered_group`; a child's id carries it,
`concept_ordered_group.lemma_mono_left` (§9).

## 1. Fields

| Field | Type | |
| --- | --- | --- |
| `kind` | `concept` | authored |
| `english` | what is defined, `str` | authored |
| `name` | `str`, the concept's name and the node's, in the id grammar without hyphens (MCP_SPECIFICATION §2); one outside it is refused with the grammar's own sentence | authored |
| `type_parameters` | the shared `TypeParameter`s (COMMON.md §4), each a type variable and an optional sort; empty when there are none | authored |
| `parent` | an `IsaTerm`, the concept this one extends, written as a type, `'a group`; none when left out; an evaluation corrects one held bare to the applied form it ran (§6) | authored |
| `defining_type` | `bool`, whether the concept has a type of its own (§2) | authored |
| `components` | what the concept adds, in the order written, each a `Constant` (COMMON.md §4) or a structure of another concept (§2); empty when there are none | authored |
| `abbrevs` | the concept's own term abbreviations, each a schematic variable and a term, as a statement's (THEOREM.md §2), holding in the axioms and in the block (§2); empty when there are none | authored |
| `assumes` | the axioms, each a name, a `Statement` and its marks, the `Attributes` a lemma carries (THEOREM.md §2), of which `simp` and `cong_rule` act on an axiom and `concept_rule` is ignored; empty when there are none | authored |
| `parenthesised_conclusions` | one `bool` per axiom: whether the file writes the axiom's conclusion in parentheses (§5), which the evaluation finds (§6) | recorded |
| `rule_attributes` | one entry per axiom: the attribute text the declaration added to an axiom marked `cong_rule`, `simplifier_relation "R"` or `cong "R"` with `rule_format` before it where ATTRIBUTE_PLAN.md D15 asks it, or none (§6) | recorded |
| `children` | the nodes inside the block, the framework's row (PLUGIN_SYSTEM §3) | — |

The node keeps `parent` as `parent_concept`, `parent` being its place in
the tree. The recorded fields are recorded anew by every evaluation of
the beginning that goes through, and stored; until a beginning has gone
through they are None-valued, and every row of the class but `abbrevs`
is read with `rows.get`, so that such a row missing is refused at start;
a store written before `abbrevs` existed has no row for it, read as none. Each is what
the beginning found, no choice the evaluation keeps to (COMMON.md §5):
the emission reads them behind `can_emit` (§5); `recall` reads neither
(§8).
An axiom is called an axiom in every text for the agent; its key stays
`assumes`.

The node has two operations, the beginning and the ending
(MODULE_STRUCTURE §4.1). What the beginning's last evaluation reported
travels on its status (COMPILATION.md §4): `CannotEvaluate (messages)`
when the declaration was refused, `Ready` with the messages of §6 when it
went through; the ending's likewise.

## 2. The declaration

A concept is a name, its type parameters, the concept it extends, its
components, its axioms, and its block:

```json
{
  "kind": "concept",
  "english": "A group with an order that its multiplication respects",
  "name": "ordered_group",
  "type_parameters": [{"name": "'a"}],
  "parent": "'a group",
  "defining_type": true,
  "components": [
    {"name": "ord", "concept": "'a order", "where": [{"component": "carrier", "term": "carrier⇘𝒮⇙"}]},
    {"name": "norm", "type": "'a ⇒ real"}
  ],
  "assumes": [
    {"name": "mono",
     "statement": {"english": "Multiplying on the right keeps the order",
                   "for_any": [{"name": "x"}, {"name": "y"}, {"name": "z"}],
                   "premises": [{"term": "x ⊑⇘ord⇙ y"}],
                   "conclusion": "x * z ⊑⇘ord⇙ y * z"}}
  ]
}
```

`kind`, `english`, `name` and `defining_type` are required;
`type_parameters`, `parent`, `components`, `abbrevs` and `assumes` are optional,
the lists empty when left out, and an empty `parent` no parent, as in
`Record` (RECORD.md §2). A bare name as `parent` — a concept's name
without arguments, `group` or `l.group` — is read by what the parent
concept takes: applied to the concept's type parameters in their order,
`'a group`, when it takes as many; as written otherwise. The evaluation finds which, and one that goes through with
the applied form corrects `parent` to it (§6); the schema says nothing
of it. `children` is optional, as for every nesting
class (PLUGIN_SYSTEM §3). `gen` normalises every piece of
Isabelle text and `english` once, when the construct is accepted:
newlines become spaces and runs of whitespace one space; printing,
emission and evaluation all use the stored text.

**The components.** The two arms of `components` are told apart by
their fields (MODULE_STRUCTURE §4.4): `concept` is required in one and
not declared in the other, `type` the other way round. A `Constant` is
a constant over the structure, with a mixfix annotation in `syntax`; the
other arm is a structure of another concept, with `where` entries, each
a `ComponentSpec`. An entry's `transparent` is for an instance
(CONCEPT_INSTANCE.md §2): a concept's header has no such option, and the
field is dropped when the construct is read. A `where` entry's path starts at the root of the component's
structure and does not carry the component's own name, `ord :: "'a
order" where carrier = "carrier⇘𝒮⇙"`; a segment is a component's name, or the
name of a concept on the structure's chain of parents, for that whole
part: `cm: 'a comm_monoid where monoid = \<S>`. The term is over the
concept's components, the inherited ones too, the components written
before it, and `𝒮`. `others` and `𝒮` are reserved and name no
component; a component may carry neither the name of its concept nor of
a concept that one descends from, nor a concept the name of a component
it inherits — the command refuses these.

**The type.** `defining_type` stands for the command's option
`(no_type_reuse)` (§5). A concept that adds a component not wholly given
by `where`, or has no parent, has a type of its own whatever is written;
one whose added components are all structures wholly given by `where`
may reuse its parent's type, its own type name abbreviating the
parent's.

**The abbreviations.** `abbrevs` are the concept's own term
abbreviations, each a schematic variable, `?Q`, and a term over the
components and `𝒮`, as a statement's are (THEOREM.md §2). They are the
package's `abbrevs` element, one before every axiom (§5): each holds in
every axiom and in the block, at every reopening too. They are parallel,
none seeing another. An axiom's own abbreviation of the same name holds
in that axiom instead. The components' `where` terms do not see them. The
package also hands them to a concept whose major parent this one is and
to an instance's context; the description promises neither.

**The axioms.** Each is one proposition of a `Statement`: its
`for_any` variables, its abbreviations, its premises and its
conclusion. Every variable an axiom uses is a component, an inherited
one included, or declared in its `for_any`; a `for_any` variable is
never the name of a component in `components`, which the field check refuses (§4), and one named after an
inherited component hides it in its axiom, as the command's `for` does. A premise of the second form,
`{structure, concept, use_syntax}`, is written into the axiom's proposition, with
its mark where `use_syntax` is true, and governs that axiom alone; on `𝒮` it is dropped where the
concept is the one being declared, and an ordinary premise without the
mark otherwise, `𝒮` being an implicit structure already. A premise's
`name` is checked by the field check and stored; nothing else uses it.

`name` and `english` are `str`; `parent`, every piece of a component,
every piece of `abbrevs`, `assumes[].name` and every piece of an axiom's
statement are `IsaTerm`s
(MODULE_STRUCTURE §4.3).

`TypeParameter` is shared through `TYPE_PARAMETER_DEFS`, `Constant`
through `CONSTANT_DEFS`, `Mixfix`, which `Constant` reaches, through
`MIXFIX_DEFS`, `Statement` and `Variable` through `STATEMENT_DEFS`,
`Attributes`, a lemma's marks, through `ATTRIBUTES_DEFS`, all the
plugin's (COMMON.md §4); `ComponentSpec`, `COMPONENT_SPEC_DEFS` of
concept.py, is shared with `ConceptInstance`; a component that is a
structure and an axiom are inline objects of this class.

The class's construct schema:

```jsonc
{
  "type": "object",
  "description": "Defines a concept. Examples:\n`concept 'a group = 'a monoid + inv :: \"'a ⇒ 'a\" (\"_\\<inverse>\" [1000] 999) + assumes l_inv: \"x ∈ carrier ⟹ x\\<inverse> * x = one\" and ...`\n`concept 'a ring = 'a monoid + add: 'a comm_group where carrier = carrier⇘\\<S>⇙ + assumes distrib: \"...\"`\n`concept ('a,'b) group_hom = ('a,'b) monoid_hom + GA: 'a group where monoid = MA⇘\\<S>⇙ + GB: 'b group where monoid = MB⇘\\<S>⇙ + assumes ...`",
  "properties": {
    "kind":            { "const": "concept" },
    "english":         { "type": "string", "description": "what is defined, in English" },
    "name":            { "type": "string", "description": "Example: group or group_hom" },
    "type_parameters": { "type": "array", "items": { "$ref": "#/$defs/TypeParameter" },
                         "description": "the concept's type parameters. Example: 'a in the group example; 'a and 'b in the group_hom example" },
    "parent":          { "type": "string",
                         "description": "the parent concept this one extends. The parent is also a component of the concept. Examples: 'a monoid in the group example, and the first item after = in the other examples; the type arguments are required" },
    "defining_type":   { "type": "boolean",
                         "description": "whether to define a new type to represent the instances. Must be true if the concept introduces its own component" },
    "components":      { "type": "array",
                         "items": { "anyOf": [
                           { "$ref": "#/$defs/Constant" },
                           { "type": "object",
                             "description": "an instance of another concept",
                             "properties": {
                               "name":    { "type": "string" },
                               "concept": { "type": "string", "description": "with its type arguments, e.g. `'a comm_group`" },
                               "where":   { "type": "array", "items": { "$ref": "#/$defs/ComponentSpec" },
                                            "description": "defines all or some of its components and leaves the rest free. Example: `concept 'a ring = 'a monoid + add: 'a comm_group where carrier = carrier⇘\\<S>⇙` defines the carrier of the group `add` to be the carrier of the ring (inherited from the monoid). As usual, `⇘\\<S>⇙` can be left out here. Always prefer `where` to an equivalent assumption such as `assumes add_carrier: \"carrier⇘add⇙ = carrier⇘\\<S>⇙\"`: TAT's automation works better with it." } },
                             "required": ["name", "concept"], "additionalProperties": false } ] },
                         "description": "the concept's components besides its parent. Each component is either a constant (e.g. the group multiplication operator and the carrier set) or an instance of another concept (e.g. the commutative group of a ring)" },
    "abbrevs":         { "type": "array",
                         "items": { "type": "object",
                                    "properties": { "name": { "type": "string", "description": "must start with a question mark, as a schematic variable such as `?X`" },
                                                    "term": { "type": "string", "description": "Isabelle/HOL term with literal numbers annotated with types" } },
                                    "required": ["name", "term"], "additionalProperties": false },
                         "description": "introducing term abbreviations, effective in the axioms and throughout the concept's context, including when it is reopened with a `concept_context` node; multiple abbrevs are parallel and cannot depend on each other" },
    "assumes":         { "type": "array",
                         "items": { "type": "object",
                                    "properties": { "name": { "type": "string" },
                                                    "statement": { "$ref": "#/$defs/Statement" },
                                                    "attributes": { "$ref": "#/$defs/Attributes" } },
                                    "required": ["name", "statement"], "additionalProperties": false },
                         "description": "the axioms of the structure" },
    "children":        { "type": "array", "items": { "$ref": "#/$defs/Construct" },
                         "description": "declarations in the concept's context, under the axioms. Reopen it later with a `concept_context` node to add more" }
  },
  "required": ["kind", "english", "name", "defining_type"],
  "additionalProperties": false,
  "$defs": { ...TYPE_PARAMETER_DEFS, ...CONSTANT_DEFS, ...COMPONENT_SPEC_DEFS, ...STATEMENT_DEFS, ...ATTRIBUTES_DEFS, ...MIXFIX_DEFS }
}
```

`COMPONENT_SPEC_DEFS`:

```jsonc
{
  "ComponentSpec": {
    "type": "object",
    "properties": {
      "component":   { "type": "string", "description": "a path to the component specified, not a term: e.g. `carrier`; `add.mult` in `R: 'a ring where add.mult = ...`; or the name of a parent concept for that whole part, as `monoid` in `cm: 'a comm_monoid where monoid = group.monoid \\<S>`" },
      "term":        { "type": "string", "description": "the right-hand side: an Isabelle/HOL term with all literal numbers annotated with types. For a parent part, the whole structure may be given: `cm: 'a comm_monoid where monoid = \\<S>` takes the monoid part of `\\<S>`." },
      "transparent": { "type": "boolean", "description": "false to keep the components abstract (opaque), hiding their concrete constructions" }
    },
    "required": ["component", "term"],
    "additionalProperties": false
  }
}
```

`#/$defs/Construct` is the framework's (PLUGIN_SYSTEM §4). No
description stands beside a `$ref`: on Codex it would be lost, the
definition's own standing in its place. Every description is written in
characters NFKC leaves alone. `kind`, an axiom's `name` and the `name`
of a component that is a structure carry none.

What the class does not take: `implicit_structure` — the block's own
structure is always one, and an assumption `C K` gives notation by
itself; an `(is …)` pattern on an axiom; an axiom with several
propositions under one name; the option `(no_type_reuse)` as a field,
`defining_type` standing for it.

## 3. Descriptions

The class:

```
Defines a concept. Examples:
`concept 'a group = 'a monoid + inv :: "'a ⇒ 'a" ("_\<inverse>" [1000] 999) + assumes l_inv: "x ∈ carrier ⟹ x\<inverse> * x = one" and ...`
`concept 'a ring = 'a monoid + add: 'a comm_group where carrier = carrier⇘\<S>⇙ + assumes distrib: "..."`
`concept ('a,'b) group_hom = ('a,'b) monoid_hom + GA: 'a group where monoid = MA⇘\<S>⇙ + GB: 'b group where monoid = MB⇘\<S>⇙ + assumes ...`
```

`english`:

```
what is defined, in English
```

`name`:

```
Example: group or group_hom
```

`type_parameters`:

```
the concept's type parameters. Example: 'a in the group example; 'a and 'b in the group_hom example
```

`defining_type`:

```
whether to define a new type to represent the instances. Must be true if the concept introduces its own component
```

`parent`:

```
the parent concept this one extends. The parent is also a component of the concept. Examples: 'a monoid in the group example, and the first item after = in the other examples; the type arguments are required
```

`components`:

```
the concept's components besides its parent. Each component is either a constant (e.g. the group multiplication operator and the carrier set) or an instance of another concept (e.g. the commutative group of a ring)
```

The second arm of `components`, a structure:

```
an instance of another concept
```

its `concept`:

```
with its type arguments, e.g. `'a comm_group`
```

its `where`:

```
defines all or some of its components and leaves the rest free. Example: `concept 'a ring = 'a monoid + add: 'a comm_group where carrier = carrier⇘\<S>⇙` defines the carrier of the group `add` to be the carrier of the ring (inherited from the monoid). As usual, `⇘\<S>⇙` can be left out here. Always prefer `where` to an equivalent assumption such as `assumes add_carrier: "carrier⇘add⇙ = carrier⇘\<S>⇙"`: TAT's automation works better with it.
```

`ComponentSpec`'s `component`:

```
a path to the component specified, not a term: e.g. `carrier`; `add.mult` in `R: 'a ring where add.mult = ...`; or the name of a parent concept for that whole part, as `monoid` in `cm: 'a comm_monoid where monoid = group.monoid \<S>`
```

`ComponentSpec`'s `term`:

```
the right-hand side: an Isabelle/HOL term with all literal numbers annotated with types. For a parent part, the whole structure may be given: `cm: 'a comm_monoid where monoid = \<S>` takes the monoid part of `\<S>`.
```

`ComponentSpec`'s `transparent`:

```
false to keep the components abstract (opaque), hiding their concrete constructions
```

`abbrevs`:

```
introducing term abbreviations, effective in the axioms and throughout the concept's context, including when it is reopened with a `concept_context` node; multiple abbrevs are parallel and cannot depend on each other
```

`assumes`:

```
the axioms of the structure
```

`children`:

```
declarations in the concept's context, under the axioms. Reopen it later with a `concept_context` node to add more
```

The descriptions of `TypeParameter`, `Constant`, `Mixfix` are COMMON.md
§4's, and those of `Statement`, `Variable` and `Attributes` THEOREM.md
§3's, pinned there alone; an `abbrevs` item is a statement's, written in
place from statement.py's `ABBREVIATION_SCHEMA`, its descriptions those. The children header, which stands over the children where
the declaration is printed, is `concept context` (§8).

## 4. `gen` and the field check

`Concept.gen` refuses only `name` outside §1's grammar (`InvalidName`
with `grammar` = `concept name`, RENDER_BASELINES §2, the first sentence
below),
and reads the rest normalised (§2). The field check (PLUGIN_SYSTEM §2) refuses, before
the node's first own operation, in this order: the type parameters by
the shared check; `parent`, then each component's `type` or `concept`,
holding `_` (`check_no_dummy_type`, COMMON.md §4); each type parameter
used in `parent` or in a component's `type` or
`concept` (COMMON.md §4), the evaluation's to judge while `parent` is
bare (§6); each component's `name` an Isabelle
identifier not ending with an underscore, no two the same; a
`Constant`'s `type` not blank; a structure's `concept` not blank,
each `where` path identifiers joined by dots (`check_dotted_name` under
the noun `component`), no two the same in one component, each term not
blank; each of `abbrevs`' names a schematic variable, no two the same,
as a statement's abbreviations are checked (THEOREM.md §4), under
`abbrevs[j].name`; each axiom's `name` an Isabelle identifier, no two the same, and
its statement by the shared check under `assumes[i].statement`
(THEOREM.md §4); a `for_any` name that is a component's name; neither
`parent` nor a component; then `defining_type` false where it is certainly wrong, a `Constant` among
the components or no parent. A sibling already bearing the node's id
component is the framework's `DuplicateName`. Whether the parent and a
component's concept are concepts' types, whether the terms and types
read, whether an axiom's variables are declared, and whether a concept
whose components are all structures may reuse its parent's type, are
judged at evaluation (§6).

The class has no jobs, so an amend carries nothing over: the
replacement is a fresh node with the children it inherits
(MODULE_STRUCTURE §4.2).

The class's own sentence:

```
The field `assumes[0].statement.for_any[0].name` declares `n`, which is already declared in `components`: a variable declared in `components` must not be declared again in `for_any`.
```

And the sentences of the name, of a concept with nothing to extend, of
`defining_type`, of a blank field and of a `where` path:

```
`ordered-group` is not a valid concept name: a concept name starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
The concept needs a `parent` or at least one component in `components`.
The field `defining_type` must be true: the concept introduces the component `inv`.
The field `defining_type` must be true: the concept introduces the components `inv` and `norm`.
The field `defining_type` must be true: the concept has no parent.
The field `components[0].type` must not be blank.
The field `components[1].where[0].component` must be a component's name: an Isabelle identifier, or identifiers joined by dots, each of which starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
```

The sentences of the identifier and the repeat checks are COMMON.md
§4's and §5's under this class's paths, those of the statement check
THEOREM.md §4's.

## 5. Emission

The node emits, when its `can_emit` holds — the framework's default,
both stored statuses `Ready` (COMPILATION.md §3), under which the
recorded fields are recorded — the beginning: the `text` line, the
command and `begin`; then one empty line when the block has children;
the children in order at the block's own indent, the framework's; the
ending: one empty line and `end`:

```
text ‹A group with an order that its multiplication respects.›
concept 'a ordered_group = "'a group"
  + ord :: "'a order" where carrier = "carrier⇘𝒮⇙"
  + norm :: "'a ⇒ real"
  + assumes mono: "⟦x ⊑⇘ord⇙ y⟧ ⟹ x * z ⊑⇘ord⇙ y * z" for x y z
      ―‹Multiplying on the right keeps the order.›
begin

end
```

- The `text` line: `english` alone, no lead (COMMON.md §2).
- The head: `concept`, `(no_type_reuse)` where `defining_type` is true,
  the concept has a parent and no component is a `Constant` — where the
  option can decide; elsewhere the concept has its type anyway, and the
  command would take the option in silence —, the type parameters
  (`type_parameters_text`, COMMON.md §4), the name, `=` and the parent.
- Each component on a line of its own after `+`, the first without it
  where there is no parent: its name, `::` and its type or concept; a
  constant's annotation by `mixfix_text` (COMMON.md §4); a structure's
  `where` entries, each its path, `=` and its term. The path is written
  bare, as the evaluation read it with the command's own parser (§6):
  `print_name` would quote a dotted path, which the parser does not take.
- The concept's own abbreviations, where it has any, on one line after
  `+` and before every axiom: `abbrevs` and the bindings as THEOREM.md
  §5 writes them, `+ abbrevs ?C = "carrier⇘𝒮⇙" and ?N = norm`.
- Each axiom on a line of its own after `+`: `assumes`, its name, its
  attributes in brackets where it has any — `simp` where the mark is
  set, then the text `rule_attributes` records, in the order the
  evaluation took them (§6), `assumes l_one [simp]: "…"`, `assumes
  eqm_equiv [rule_format, simplifier_relation "eqm p"]: "∀p. equivp (eqm p)"`
  —, a colon, its proposition, and its `for_any` variables as the
  clause's `for` — Isabelle's `Parse.for_fixes`, the variables in their
  order, a typed one `x :: "T"` with `and` on either side, `for x y z`,
  `for x and y :: "'a" and z` —, then its abbreviations as the clause's
  `where`, written as THEOREM.md §5 writes `abbrevs`, `where ?Q =
  "quotient 𝒮 N"`. Under the line, indented six spaces, the
  axiom's `english` as a formal comment, `―` before
  `english_cartouche`'s text (COMMON.md §2).
- An axiom's proposition, the text inside the string token, is
  `proposition_text`'s: the premises, their names left out, inside `⟦`
  and `⟧` separated by `; ` and followed by ` ⟹ `, none when there is
  none; a premise of the second form as `C (K :: T)`, followed by
  ` ⟦structure⟧` where it sets `use_syntax`, on
  `𝒮` as §2 says; then the conclusion, in parentheses where the recorded
  `parenthesised_conclusions` says so (§6). No `⋀` binds the `for_any`
  variables in it: the `for` carries them.
- Every piece of Isabelle text but a `where` path, an abbreviation's
  name and an axiom's attributes, written as recorded, goes through the
  theory's `print_name` (SESSION_AND_THEORY §2), in the `unicode`
  spelling; the file takes the `\<name>` form from the compile's
  conversion (COMPILATION.md §2).

## 6. Evaluation

Before the beginning runs, the placement check asks the node's
`cannot_stand_under` (PLUGIN_SYSTEM §2): it admits the theory and a
`Section` and answers `Move it out.` for any other ancestor, the command
running at theory level alone. The node's `cannot_hold` answers `Move it
out.` for a `Typedef`, a `QuotientType`, a `LiftingContext` or a
`LiftDefinition` at any depth: a type defined in the block can depend
neither on the structure nor on the block's type variables, and the
mechanism does not support a nested unnamed `context` in the block. The
agent reads the framework's one sentence with that remedy and nothing
after it (RENDER_BASELINES §2):

```
A `typedef` cannot stand under `concept_ordered_group`. Move it out.
```

The beginning declares the concept and opens its block; the ending
closes the block; neither runs a proof (ARCHITECTURE §3.6). Both go
through the ML interfaces, each as one operation (MODULE_STRUCTURE
§2.5).

**The beginning.** `_beginning_opr_call` sends the callback
`TAT.Concept.open` the beginning's two slots and the header as data
(`declaration_wire`): whether the command carries `(no_type_reuse)`
(§5); the type parameters, each its name and its sort or none; the
name; the parent or none, as held and, when it is bare (§2), with its
applied form and COMMON.md §4's sentence for the first type parameter no
component's `type` or `concept` uses, or none; the components, each its
name, whether it is a structure — what step 1 judges against —, its type or concept, a
constant's annotation as `mixfix_wire` sends it or none, and its `where`
entries, each its path and its term; the concept's own abbreviations,
each its name and its term; the axioms, each its
name, its proposition as the file writes it (§5), its `for_any`
variables with their types, the proposition with the conclusion
bare, its marks, whether `simp` and `cong_rule`'s relation or none,
`concept_rule` left out, the relation with its formal comments
translated (`Attributes.wire`), since the text `rule_attributes` records
from it is what the file carries, its abbreviations, each its name and
its term, and the `concept` of each premise of the second form, its path
and its text (`concept_fields`), one naming the concept being declared
left out, and the `structure` and `concept` of each premise of the second
form written without the mark, `use_syntax` false and the structure not
`𝒮` (`unmarked_premises`, step 7); and whether `defining_type` is false
— every text in `ascii`. The ML writes no text of the declaration. The
callback runs one operation:

0. A `parent` held bare is read by the plugin's shared reading
   (`TAT_Parent.reading`, COMMON.md §4; RECORD.md §6), the concept
   under its head found by `Concept_Type.get_info`: the applied form
   when that concept takes as many type parameters as the concept
   declares; otherwise as written, refused first with the sentence the
   header carries, if any, and else left to Isabelle, which refuses a
   concept given the wrong number of arguments (step 1). Unlike
   `Record`'s, the reading has no sentence of its own. The steps below
   read the text it chose.
1. Each component's type is read as the command reads a `+` item, with
   `Type.mode_abbrev`, and told a concept's type or not by
   `Concept_Package.dest_written`, the command's own test: a
   `type_synonym` of a concept's type is an ordinary type to both. A
   `Constant` whose type is a concept's type, and a `concept` that is not
   one, are refused, each with the other key named. Then the `concept` of
   each axiom's premise of the second form is told so too
   (`TAT_Theorem.concept_messages`, THEOREM.md §6), but one naming the
   concept being declared, which does not exist yet: a premise on `𝒮` §5
   drops, on another structure written as it is.
2. The declaration, by the concept package's entry point for TAT,
   `Concept_Package.declare'`, on the package's `header`: the type
   parameters, the parent, the components with their annotations and
   `where` clauses, the concept's own abbreviations as one `abbrevs`
   element before every axiom, none where there are none, the axioms. A
   `where` path is read from the agent's
   text by the package's own parser, `TAT_Mixfix.read_text
   Concept_Package.path`. Each axiom is an `assumes` clause of its own:
   its proposition, its `for_any` variables as the clause's `for`, its
   abbreviations as the term bindings of the clause's `where`, the
   conclusion in parentheses, `simp` in its binding where it carries the
   mark.
3. The block, in the same transition (`Toplevel.begin_main_target`): the
   concept's target, opened as the command's `begin` opens it,
   `Named_Target.init_other` on `Concept_Package.target` of the concept's
   block (`Concept_Package.concept_block`).
4. The variables of each axiom, from what the entry point handed back:
   a variable the command closed by itself (`undeclared`) is refused as
   undeclared — left alone it gives a concept that reports `Ready` and
   means something else —; a `for_any` variable that occurs in no part of
   its axiom (`unused_for`) is refused as unused (COMMON.md §4). The
   undeclared ones are told first. A `_` is no undeclared variable: the
   command reads it as a variable without a name, for every value. THEOREM.md
   §6's messages on what no structure reads follow, from
   `TAT_Concept.structure_messages`: each axiom parsed in the block as the
   package parses its clause, under `assumes[i].statement`, then each
   component's `where` term on its own, under
   `components[i].where[j].term`, held to the type
   `Concept_Type.clause_type` gives its path unless that is a concept's
   type, a statement that takes no premise, then each of the concept's own
   abbreviations' terms on its own, under `abbrevs[j].term`, likewise.
5. `defining_type: false` where the concept the command declared has a
   type of its own, `#owner (Concept_Type.the_info thy name) = name`:
   refused by the last of the evaluation's sentences below, once for each
   structure whose `where` leaves a component of it unspecified
   (`Concept_Type.views_with_anonymous_leaves`); its messages join step
   4's in one refusal, after them.
6. Whether each conclusion needs its parentheses, recorded as
   `parenthesised_conclusions`: in the block, with the axiom's `for_any`
   variables fixed and its abbreviations bound as the clause's `where`
   binds them, the proposition with the bare conclusion is read
   beside the one declared, and the file writes the bare one where both
   read to one term. A form that does not read there keeps the
   parentheses, so does an axiom holding `_`.
7. What Isabelle refuses — a parent that is no concept's type, an axiom
   naming the concept itself, a type error, a reserved or clashing name,
   an attribute refused, a `cong_rule` relation that is not the axiom's
   among them — is the beginning's failure with Isabelle's messages.
   The declaration alone runs with the concept package's text on a refused
   statement's error on (`Concept_Notation.unmarked_structure_hint`, which
   TAT's theories put off, PLUGIN_SYSTEM §1), the theory's value restored
   before the block opens: two lines per structure a refused term uses
   without its concept fact marked, the concept package's fixed form
   (CONCEPT_DESIGN_D_NOTATION.md 12.2). Each such pair is taken out of
   Isabelle's message, and THEOREM.md §6's sentence follows it as a message
   of its own, by the first rule that applies, the structure and the keys
   as the first line quotes them:
   - premises of the second form written without the mark whose `structure`
     is, textually, the structure: the premise sentence, the field the
     statement of the axiom holding them, which need not be the axiom
     refused, as the package stops at the first clause it refuses and does
     not say which, `assumes` where they stand in several axioms; their
     `concept`, `...` where they give different ones;
   - a `for_any` variable of some axiom with that name, whichever term was
     refused: the premise sentence, the field `assumes`, the concept `...`;
   - otherwise — a structure bound in a term, one in a `where` term or in
     `abbrevs`, one no axiom declares — the subscript sentence with no
     field, the subscripted keys as the second line quotes them.

   The fact is as the package quotes it (below).

The entry point: `declare' ask header thy` declares the concept once,
and asks `ask`, for each assumption after the assumptions are read and
before any attribute is evaluated, the attributes to add, given the
context the assumptions were checked in, where `𝒮` is fixed, the
assumption's name and its propositions closed with `⋀`. What it returns is appended
after the written attributes, and from there on is a written attribute,
so the file carries it as text and means what was evaluated. It hands
back, per assumption, `undeclared` and `unused_for`, per proposition,
and `added`. TAT's `ask` answers nothing for an axiom without the mark
`cong_rule`; for one with it, what `TAT_Theorem.cong_rule_text` answers
of the proposition `ask` is given and the relation the agent wrote, as
for a lemma (THEOREM.md §6). That text is not written in the axiom's
binding; `ask` tells the axioms apart by name. It is asked at every
evaluation, and `rule_attributes` records what was added, in the
`unicode` spelling, for the file to be written from.

The sentences of the variables, one message for the beginning:

```
Undeclared variable `m` in the axiom `pos`. If it is a component of the concept, declare it in `components`; if the axiom is to hold for every value of it, declare it in `for_any`.
Undeclared variable `m` in the axioms `pos` and `comm`. If it is a component of the concept, declare it in `components`; if the axioms are to hold for every value of it, declare it in `for_any`.
Undeclared variables `m`, `x` and `y` in the axioms `pos` and `comm`. Declare each one that is a component of the concept in `components`, and each one an axiom is to hold for every value of in `for_any`.
```

A `for_any` variable that is not used is told by COMMON.md §4's
sentence, ``The field `assumes[1].statement.for_any` declares `z`, but
it is not used.`` A `where` path the package's parser does not take, a
segment being a keyword of the theory, fails with the reader's own
message, `Malformed where path: "…"` (TAT_Mixfix.ML, `read_text`).

The evaluation's own sentences:

```
The field `components[0].type` is a concept's type, `'a order`: give it as `concept` instead of `type`.
The field `components[1].concept` must be a concept with its type arguments, such as `'a group`: `'a set` is not one.
The field `defining_type` must be true: `where` does not specify every component of `add`.
The field `assumes[0].statement.premises[0].concept` must be a concept with its type arguments, such as `'a group`: `'a list` is not one.
```

Step 7's sentences, THEOREM.md §6's: on the field of one axiom or on
`assumes`, the concept known or not; the subscript with no field:

```
In the field `assumes[0].statement`, `*` is not read as `H`'s. If you mean `H`'s, give `emon H` as the premise `{"structure": "H", "concept": "'b emon", "use_syntax": true}`.
In the field `assumes`, `*` is not read as `H`'s. If you mean `H`'s, give `emon H` as the premise `{"structure": "H", "concept": "'b emon", "use_syntax": true}`.
In the field `assumes`, `*` is not read as `H`'s. If you mean `H`'s, give `emon H` as the premise `{"structure": "H", "concept": ..., "use_syntax": true}`.
`*` is not read as `H`'s. If you mean `H`'s, write `*⇘emon H⇙`.
`*` and `carrier` are not read as `H`'s. If you mean `H`'s, write `*⇘emon H⇙` and `carrier⇘emon H⇙`.
```

When the beginning went through with a bare `parent` applied (step 0),
the callback says so, and `_beginning_opr_answer` corrects `parent` to the
applied form and removes every key of the node from every agent's seen
set, as `Record` does (RECORD.md §6).

**The notice of a declaration.** When the beginning went through, its
`Ready` carries THEOREM.md §6's messages on what no structure reads,
from `TAT_Concept.structure_messages` as in step 4, then the notice of
what the concept defined,
which `notice_lines` writes from the callback's answer: whether the
concept has a type of its own; its type, and the type it reuses; the
predicate's name and type; the constants the command lists after the
predicate (`Concept_Package.pretty_constants`) — for a concept with a
type of its own the projection to its parent and the abbreviations for
parents further up, then the components in the header's order —, each
its full name, its type, and the short way of writing the component of
the structure `𝒮`: its symbols where it has any, as a mixfix annotation
with the subscript after the first delimiter, its name with the
subscript where it has none; the projection and the abbreviations have
none. `Defined constant:` stands over one constant; a concept that
defines none has the first line alone:

```
Defined type `'a ordered_group` and predicate `ordered_group :: 'a ordered_group ⇒ bool`.
Defined constants:
  ordered_group.group :: "'a ordered_group ⇒ 'a group"
  ordered_group.monoid :: "'a ordered_group ⇒ 'a monoid"
  ordered_group.ord :: "'a ordered_group ⇒ 'a order" ("ord⇘𝒮⇙")
  ordered_group.norm :: "'a ordered_group ⇒ 'a ⇒ real" ("norm⇘𝒮⇙")
```

```
Reused type `'a group`, abbreviated as `'a comm_group`, and defined predicate `comm_group :: 'a group ⇒ bool`.
```

The symbols are the concept package's to give, the parts of its
`print_concept`: `Concept_Print.print_of thy C`, of its `components`
those whose `concept` is `C`, each by its full constant name `const`
and its `symbols`. TAT writes each line unbroken and without markup
(`Pretty.unformatted_string_of`).

**The ending.** `_ending_opr_call` sends `TAT.Concept.close` the
ending's two slots: the `end` transition, back at the theory's top
level; its messages make the ending an obstacle, none is `Ready`.

## 7. The mark

The class has no jobs and no proof obligation; its mark is the
framework's default (PRINT.md §1), read from its two operations:
`complete`, `failed` when either is an obstacle, `not evaluated` when
its beginning is `not_evaluated`, `incomplete` while something inside
it is unfinished. It answers no owing line. An `Error:` block stands
under a `failed` line, a `Notice:` block beside a line whose beginning
reported the notice of §6 (PRINT.md §1, §3).

## 8. What it prints

`print_fields` (PRINT.md §3) writes `english` and the declaration with
each axiom's `english`, under `Recall` at depths 0 and 1 and at a
quickview's focus the agent has not read (PRINT.md §4); in every mode
but the briefing the framework writes the two operations' messages
after it, then the children (PRINT.md §2):

| mode | `print_fields` writes |
| --- | --- |
| `Out_Focus` | not called |
| `Briefing` | not called |
| `Relative_Focus`, a focus the agent has not read | `english`, the declaration with each axiom's `english` |
| `Recall`, depth 0 and 1 | `english`, the declaration with each axiom's `english` |
| `Recall`, depth 2 and 3 | not called: the node's line alone |

The declaration is one keyed line per authored field in the schema's
order, the field's name the key: `type_parameters:` by
`type_parameters_text`, `parent:`, `defining_type:` where the concept
may reuse its parent's type (it has a parent and no `Constant` among its
components, as for `(no_type_reuse)`, §5), `true` or `false` as the
agent wrote it, then `components:`, `abbrevs:` on one line with the
bindings as the file writes them (§5), `abbrevs: ?C = "carrier⇘𝒮⇙"`, and
`assumes:`, the first and the last each
heading its elements one level deeper — a component on one line as the
file writes it; an axiom as an inductive rule is written (INDUCTIVE.md
§8): its name, its marks after a space where it has any, in the words a
lemma's are shown in (THEOREM.md §8), `[simp, cong_rule "eq"]`, a colon
and its statement's first line, then the rest of
its statement as a lemma's is written (THEOREM.md §8) and its `english`,
one level deeper again —; a field holding nothing has no line. An amend replaces every field, so what is
printed holds every field an amend must resend: `defining_type` where it
has no line can only be `true`, the field check refusing `false` (§4).
Its `shows_every_field` is therefore true. Every piece is assembled from
the stored text as `print_name` writes it against no keyword. An axiom's
premises are printed as written, their written names with them and no
generated one, a premise of the second form on `𝒮` too, which the file
leaves out or writes unmarked (§5). A premise printed without the mark
reads back as the ordinary premise of that term or as the second form
with `use_syntax` false, which the file writes alike but on `𝒮`. A
`concept_rule` on an axiom is
printed though it is ignored, so that an amend written from what is
shown keeps it. Neither recorded field is printed.

Its children header is `concept context`, and `print_fields`
answers that it wrote keyed lines wherever it wrote the declaration
(PRINT.md §2). A node under `recall`, with one child:

```
- concept_ordered_group (incomplete)
  A group with an order that its multiplication respects
  type_parameters: 'a
  parent: "'a group"
  components:
    ord :: "'a order" where carrier = "carrier⇘𝒮⇙"
    norm :: "'a ⇒ real"
  assumes:
    mono: x * z ⊑⇘ord⇙ y * z
      if "x ⊑⇘ord⇙ y"
      for x and y and z
      Multiplying on the right keeps the order
  concept context:
    - concept_ordered_group.lemma_mono_left (valid statement, proving)
      z * x ⊑⇘ord⇙ z * y
      if "x ⊑⇘ord⇙ y"
      for x and y and z
      Multiplying on the left keeps the order
```

A concept that may reuse its parent's type, with its `defining_type:`:

```
- concept_comm_group (complete)
  A group whose multiplication commutes
  type_parameters: 'a
  parent: "'a group"
  defining_type: false
  assumes:
    comm: x * y = y * x
      if "x ∈ carrier"
         "y ∈ carrier"
      for x and y
      Multiplication commutes
```

## 9. Id properties

None declared: the framework's defaults stand, the component compulsory
in both directions with drop priority 0 (MCP_SPECIFICATION §2.1) — the
block is a scope to Isabelle, which qualifies a child's name by it,
`ordered_group.mono_left`, and the id follows,
`concept_ordered_group.lemma_mono_left`.

## 10. Guidance

What explains concepts and their syntax is not in the schema but in a
guide every agent has in its context from its first request on: the
package registers it with `TAT_instructions` (PLUGIN_SYSTEM §1), the
text `concept.GUIDE`. Its two examples are the class description's
first two, one text in code for both (`concept.EXAMPLES`):

```
### Concept

TAT uses Gottlob Frege's **concept** to formalize abstract structures such as groups and lattices.
Examples:
`concept 'a group = 'a monoid + inv :: "'a ⇒ 'a" ("_\<inverse>" [1000] 999) + assumes l_inv: "x ∈ carrier ⟹ x\<inverse> * x = one" and ...`
`concept 'a ring = 'a monoid + add: 'a comm_group where carrier = carrier⇘\<S>⇙ + assumes distrib: "..."`

A concept definition usually introduces an HOL type (e.g. `'a group`, `('a,'b) group_hom`) for the instances of the concept. Example: a group structure is a term of type `'a group`, where the type parameter `'a` is the type used to represent the group's elements, like `int_add.group :: int group`.
For a concept that extends its parent without adding a component, you can decide whether to define a new type or to reuse its parent's. Example: `concept 'a comm_group = 'a group + assumes ...` is better reusing the type `'a group`, while `concept 'a topology = 'a set carrier_struct + assumes ...` is better with a new type `'a topology`.

Every concept definition introduces a predicate (`group :: 'a group ⇒ bool`, `comm_group :: 'a group ⇒ bool`) that tells which terms of that type are valid instances.
Convention: any lemma about an instance G should assume the predicate of G. Example: `lemma "x *⇘G⇙ y = y *⇘G⇙ x" if "comm_group G" and "x ∈ carrier⇘G⇙" and "y ∈ carrier⇘G⇙"`

Every concept has one or more components. For each of them a projection function `{concept}.{name}` is provided as an HOL constant. Example: `semigroup.mult :: 'a semigroup ⇒ 'a ⇒ 'a ⇒ 'a` and `ring.add :: 'a ring ⇒ 'a comm_group`.
A concept with a type of its own also has the projection to its parent, e.g. `group.monoid :: 'a group ⇒ 'a monoid`, and abbreviations for parents further up: `group.semigroup G` stands for `monoid.semigroup (group.monoid G)`.

#### Concept-parameterized syntax

The operators and components of a concept, and constants defined in its context, take the structure they belong to as a subscript: in `x *⇘G⇙ y` and `carrier⇘G⇙`, the subscript `⇘G⇙` says that `*` and `carrier` are those of G.
The subscript can be a compound term, like `x *⇘ring.add R⇙ y`, the operation of the additive group of the ring R.

You can leave the subscript out by declaring *implicit structures*. Example: `lemma "x * y = y * x" if "comm_group G" (structure) and ...`
An operator without a subscript is resolved by the types of its operands. Example: `lemma "f (x * y) = f x * f y" if "group G" (structure) and "group H" (structure) for G :: "'a group" and H :: "'b group" and f :: "'a ⇒ 'b"` abbreviates `f (x *⇘G⇙ y) = f x *⇘H⇙ f y`.
When the types alone cannot tell which operator is meant (e.g. several implicit structures have the same type), you must write the subscript explicitly: `x *⇘G⇙ y` for the structure G, and `m *⇩∅ n` for Isabelle's ordinary operator `(*) :: 'a::times ⇒ 'a ⇒ 'a`.
Call `concept_syntax` to check how operators are resolved at a location.

#### Block

In the block of a `concept` node, a special variable `𝒮` is fixed (also written `\<S>`), representing an arbitrary instance of the concept. The axiom `concept_predicate 𝒮` is assumed, and `𝒮` is an implicit structure. So `⇘𝒮⇙` can be left out, as above.

#### Inference

Isabelle can reason incompletely about whether a given structure belongs to a given concept. Mark rules with attribute `concept_rule` to strengthen this automation, e.g. `group G ⟹ comm_group (center G)` or `subgroup H G ⟹ group H`.

#### Instances and Families

You can only define an instance of a concept by `concept_instance`.

Instances can form a family along the lattice of concepts, defined from general to specific. Example: `int.semigroup`, `int.monoid`, `int.group`. Name convention: `{family name}.{concept name}`.

### Simplify by relations

Isabelle's simplifier is extended to support an arbitrary equivalence relation `R` other than HOL.eq, if you first prove `equivp R` and then provide congruence rules `R' x x' ⟹ R'' y y' ⟹ R (f x y) (f x' y')`, to simplify the arguments of `f` by potentially different relations `R'`, `R''`. To provide the rules, mark `equivp R` and each congruence rule with attribute `cong_rule`.
```

`#### Inference`, on the mark `concept_rule`, and `### Simplify by
relations`, which stands after the whole of `### Concept`, being about
any relation, are ATTRIBUTE_PLAN.md's (its D13).
