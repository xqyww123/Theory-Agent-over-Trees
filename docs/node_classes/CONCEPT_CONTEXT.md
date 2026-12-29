# The `ConceptContext` node class

Status: designed in ai-artifacts/CONCEPT_CONTEXT_NODE_PLAN.md (reviewed,
ai-artifacts/review/concept_context_rev1.json); the agent-facing
sentences below are the owner's. Implemented 2026-12-22.

A `ConceptContext` reopens the context of a concept or a concept
instance that already exists — `context group.sub begin … end` — so that
declarations can be added to it. It declares nothing itself. Inside
`context group begin … end` the structure `𝒮 :: 'a group` is fixed and
`group 𝒮` assumed, as in the block of a `Concept` (CONCEPT.md); inside
the context of an instance its variables are fixed, `𝒮` and `H` for
`group.sub`, its structure term `group.sub 𝒮 H` comes before `𝒮` for the
symbols written without a subscript, and its local axiom is
`sub_axiom`. All of this is the concept package's (contrib/concept);
TAT opens the named target, as Isabelle's `context` does.

The class opens no proof obligation and has no jobs (INDEX.md). It is a
`StdBlock` of the plugin `Isabelle_Std` on `Concept_Block`, the base of
the blocks of a concept or an instance (CONCEPT.md) — `class
ConceptContext(Concept_Block)` —, from which it takes its place rules,
its children header and its ending; it adds one refusal to the place
rules (§6) and defines its beginning's two hooks (PLUGIN_SYSTEM §5).
Its Python half is
`isabelle_theory_agent/std/concept_context.py`, its ML half
`Isabelle_Std/ML/TAT_Concept_Context.ML`. Its agent-facing wording lives
here, pinned by test/test_concept_context.py.

One kind, `concept_context`, which heads the id component:
`concept_context_group_sub` (§4, §9).

## 1. Fields

| Field | Type | |
| --- | --- | --- |
| `kind` | `concept_context` | authored |
| `target` | an `IsaTerm`, the name of a concept or a concept instance as Isabelle's `context` takes it: `group`, `group.sub`, `X.group.sub`, the name of a family member, `z.comm_group` | authored |
| `name` | `str`, the node's name, derived from `target` by `gen` (§4); stored | derived |
| `target_is_instance` | `bool`, whether the target is an instance, recorded by every evaluation of the beginning that goes through (§6); not stored, None until a beginning has gone through | recorded |
| `children` | the nodes inside the block, the framework's row (PLUGIN_SYSTEM §3) | — |

The class carries no `english` and writes no `text` line (COMMON.md §2):
the block declares nothing of its own, and each child carries its own.
`name` and `target` are stored, each read with `rows.get`, so that a
missing one is refused at start. `target_is_instance` is not stored: a
loaded forest runs every beginning before any child (COMPILATION.md).

The node has two operations, the beginning and the ending
(MODULE_STRUCTURE §4.1). The beginning's status is `CannotEvaluate
(messages)` when the opening was refused, `Ready` with the notice of §6
when it went through; the ending's is `Ready` with no messages or
`CannotEvaluate (messages)` (§6).

## 2. The block

A concept context is a target and its children:

```json
{
  "kind": "concept_context",
  "target": "group.sub",
  "children": [
    {"kind": "lemma", "name": "closed",
     "statement": {"english": "The subgroup is closed under multiplication",
                   "for_any": [{"name": "x"}, {"name": "y"}],
                   "premises": [{"term": "x ∈ H"}, {"term": "y ∈ H"}], "conclusion": "x * y ∈ H"}}
  ]
}
```

`kind` and `target` are required; `children` is optional, as for every
nesting class (PLUGIN_SYSTEM §3). `gen` normalises `target` once, when
the construct is accepted: newlines become spaces and runs of
whitespace one space; printing, emission and evaluation use the stored
text.

The class's construct schema:

```jsonc
{
  "type": "object",
  "description": "Opens the context of an existing concept or concept instance so you can add declarations to it. In Isabelle code: `context group.sub begin ... end`",
  "properties": {
    "kind":     { "const": "concept_context" },
    "target":   { "type": "string", "description": "the name of the concept or concept instance. Example: group or group.sub" },
    "children": { "type": "array", "items": { "$ref": "#/$defs/Construct" },
                  "description": "declarations in the context" }
  },
  "required": ["kind", "target"],
  "additionalProperties": false
}
```

What the class does not take: an `english`; a name, which `gen` derives
(§4); bundles, which a named `context` may open (`opening`); `includes`,
`fixes` and `assumes`, which are not syntax of a named `context`; a
structure term, a locale or a type class as the target.

## 3. Descriptions

The class:

```
Opens the context of an existing concept or concept instance so you can add declarations to it. In Isabelle code: `context group.sub begin ... end`
```

`target`:

```
the name of the concept or concept instance. Example: group or group.sub
```

`children`:

```
declarations in the context
```

## 4. `gen` and the name

`ConceptContext.gen` reads `target` normalised and derives the node's
name from it:

1. the target's `ascii` spelling, so that a symbol gives its name;
2. its maximal runs of letters, digits and primes (`[A-Za-z0-9']`),
   joined by `_` — dots, underscores and symbol brackets separate;
3. from the first ASCII letter on;
4. where a sibling holds the component `concept_context_<base>`, the
   smallest n ≥ 2 such that no sibling holds `concept_context_<base>_<n>`.

| `target` | name |
| --- | --- |
| `group` | `group` |
| `group.sub` | `group_sub` |
| `Group.group.sub` | `Group_group_sub` |
| `group'.sub'` | `group'_sub'` |
| `\<alpha>.sub` | `alpha_sub` |

The siblings are those the framework names (`NodeConfig.siblings`): the
parent's children the call keeps and the batch's constructs built before
this one. An amend whose target equals the replaced node's keeps that
node's name; otherwise the name is derived again. The name is stored, so
later inserts and deletes renumber nothing. The result always lies in
the framework's name grammar (MCP_SPECIFICATION §2).

A target with no ASCII letter, a blank one included, yields no name and
is no Isabelle name either: `gen` refuses it with the sentence the
beginning answers for an unknown target (§6), an `InvalidField` on
`target`:

```
The target `+` is neither a concept nor a concept instance.
```

The class has no field check: whether the target names a concept or an
instance is judged at evaluation (§6).

## 5. Emission

The node emits, when its `can_emit` holds — the framework's default,
both stored statuses `Ready` (COMPILATION.md §3) — the beginning:
`context`, the target and `begin` on one line, then one empty line when
the block has children; the children in order at the block's own
indent, the framework's; the ending, `Concept_Block`'s: one empty line
and `end`:

```
context group.sub begin

text ‹Lemma ‹closed›. The subgroup is closed under multiplication.›
lemma closed:
  fixes x and y
  assumes "x ∈ H" and "y ∈ H"
  shows "x * y ∈ H"
  by stored_proof

end
```

A target with a dot is written bare, one long identifier to Isabelle's
outer lexer; a single identifier goes through the theory's `print_name`
(SESSION_AND_THEORY §2), which quotes a keyword of the theory. No `text`
line (§1).

## 6. Evaluation

**The place.** Before the beginning runs, the placement check
(PLUGIN_SYSTEM §2) asks `Concept_Block`'s `cannot_stand_under`, which
admits the theory and a `Section` and answers `Move it out.` for any
other ancestor: the node stands at theory level, under any number of
`Section`s, never inside an open concept or instance context. The
node's `cannot_hold` asks `Concept_Block`'s first, which answers `Move
it out.` for a `Typedef`, a `QuotientType`, a `LiftingContext` or a
`LiftDefinition` at any depth (COMMON.md §1); then, in an instance's
context, it refuses a `ConceptInstance` at any depth, once a beginning
has recorded that the target is an instance (§1). With nothing recorded
it admits; the `ConceptInstance`'s own `cannot_stand_under` admits the
node (CONCEPT_INSTANCE.md §6). A `Concept` refuses to stand under it by
its own `cannot_stand_under` (CONCEPT.md §6). The agent reads the
framework's sentence with these remedies:

```
A `typedef` cannot stand under `session_S.theory_T.concept_context_group_sub`. Move it out.
A `concept_context` cannot stand under `session_S.theory_T.concept_group`. Move it out.
A `concept_instance` cannot stand under `session_S.theory_T.concept_context_group_sub`. `group.sub` is a concept instance. Move it to theory level or into the context of a concept.
```

**The beginning.** `_beginning_opr_call` sends the callback
`TAT.ConceptContext.open` the beginning's two slots and `target` in its
`ascii`. In the input state's theory the callback asks the hook that
Isabelle's `context` asks before a locale or a class,
`Named_Target.Other_Target.invoke` (named_target.ML). Only the concept
package adds to it, for its concepts and for its instances — nested and
global ones, family members, a member that defines no constant by its
own name `z.comm_group` —, and it answers any text. Where it answers
nothing the target is unknown; else the callback runs the transition
`Toplevel.begin_main_target true` of `Named_Target.init_other` on the
target the hook answers, as `TAT_Concept.ML` opens a concept's block, and reads where the context
lies (`Concept_Package.place_of`): in a concept's block, in an
instance's context, or neither, which is answered as unknown too. A
locale or a class of the target's name is never opened. An unknown
target makes the beginning an obstacle with the sentence, the target in
its `unicode` spelling:

```
The target `foo` is neither a concept nor a concept instance.
```

What Isabelle refuses in the transition is the beginning's failure with
its messages. Otherwise the callback answers whether the target is an
instance, which the class records as `target_is_instance`, and the
notice's three parts; the status is `Ready` with the notice.

**The notice.** Three `Status_Message`s whose `header` is None (PRINT.md
§3):

- the header: the target's own printing, which `print_context` shows
  (`Local_Theory.pretty`), less the lines of concept syntax it adds
  where the context is visible; for an instance, then its local axiom,
  `Concept_Instance.instance_elements`'s, as `<name>: "<proposition>"`
  at the header's indent; then, where the block binds term
  abbreviations, all of them as an `abbrevs` element laid out as the
  header's `fixes`: the target's own, its parents', and for an instance
  its concept's. Isabelle lays the header out; TAT takes its text
  without markup (`Pretty.pure_string_of`);
- `activating the following structures in order:`, or `activating the
  following structure:` over one, and the block's structures, one per
  line (`Concept_Notation.block_structures`): an instance's
  structure term first, then, for an instance in a concept, `𝒮`;
- the lines of concept syntax, as the tool `concept_syntax` lists them
  with `show_short_names` false (CONCEPT_SYNTAX.md §3), from the
  function the tool calls; none where the list is empty.

The header is keyed by its text under the class's name,
`Forest.item_key("ConceptContext", text)`; the syntax lines under the
tool's, `Forest.item_key("concept_syntax", text)`, the key under which
the tool marks the same listing as shown (CONCEPT_SYNTAX.md §3); the
structures have no key (§8).

The axiom and the structures are printed in the context the header is
printed in, the theory's, so that the notice writes a term one way,
`sub⇘𝒮⇙ H`. A predicate whose short name another constant shares —
HOL's locale `group` — is printed with its theory's name. The syntax
lines print their terms in the stock form, `monoid.mult (group.sub 𝒮 H)`,
since a folded term would print back as the symbol it explains. The
abbreviations are printed in the block's own context, as the agent
writes them there, in Isabelle's order: by the length of the name, then
by the alphabet.

The notice of `context group.sub`, an empty line between two messages
as §8 writes them:

```
instance group.sub :: 'a group
  fixes 𝒮 :: "'a group"
    and H :: "'a set"
  assumes "concept (sub⇘𝒮⇙ H)"
  sub_axiom: "X.group (sub⇘𝒮⇙ H)"

activating the following structures in order:
  sub⇘𝒮⇙ H
  𝒮

infixl ‹*› 70
  'a ⇒ 'a ⇒ 'a     ↝  monoid.mult (group.sub 𝒮 H)
  ?'a ⇒ ?'a ⇒ ?'a  ↝  times
infixl ‹*⇩∅› 70    ?'a ⇒ ?'a ⇒ ?'a  ↝  times
‹𝟭›    'a  ↝  monoid.one (group.sub 𝒮 H)
```

of `context group`:

```
concept group
  fixes 𝒮 :: "'a group"
  assumes "group_axiom": "X.group 𝒮"

activating the following structure:
  𝒮

infixl ‹*› 70
  'a ⇒ 'a ⇒ 'a     ↝  monoid.mult 𝒮
  ?'a ⇒ ?'a ⇒ ?'a  ↝  times
infixl ‹*⇩∅› 70    ?'a ⇒ ?'a ⇒ ?'a  ↝  times
‹𝟭›    'a  ↝  monoid.one 𝒮
```

and the headers of a global instance with a parameter, of one with
neither a parameter nor a condition, and of one with a condition:

```
instance shifted :: int monoid
  fixes k :: "nat"
  shifted_axiom: "X.monoid (shifted k)"
```

```
instance zg :: int group
  zg_axiom: "X.group zg"
```

```
instance capped :: int monoid
  fixes n :: "int"
  assumes "concept (capped n)"
  capped_axiom: "X.monoid (capped n)"
```

and of a concept with the abbreviations `?N` and `?C`, and of an
instance of it:

```
concept monoid_zero
  fixes 𝒮 :: "'a monoid_zero"
  assumes "monoid_zero_axiom": "monoid_zero 𝒮"
  abbrevs ?C = "carrier"
    and ?N = "{x ∈ carrier. x ≠ 𝟬}"
```

```
instance nats :: nat monoid_zero
  nats_axiom: "monoid_zero nats"
  abbrevs ?C = "carrier"
    and ?N = "{x ∈ carrier. x ≠ 𝟬}"
```

**Inside the block.** The children run in order from the beginning's
resulting slot (ARCHITECTURE §3.5). A fact a child states is stored in
its global form under the target's name, `group.sub.closed`, with the
proposition the header assumes as a premise where it assumes one,
`concept (sub⇘𝒮⇙ H)`.

**The ending.** `Concept_Block`'s: `TAT.Concept.close` with the ending's
two slots, the `end` transition (CONCEPT.md §6); its messages make the
ending an obstacle, none is `Ready`.

## 7. The mark

The class has no jobs and no proof obligation; its mark is the
framework's default (PRINT.md §1), read from its two operations:
`complete`, `failed` when either is an obstacle, `not evaluated` when
its beginning is `not_evaluated`, `incomplete` while something inside
it is unfinished. It answers no owing line.

## 8. What it prints

The node's line is its id and its mark, with no caption.
`print_fields` (PRINT.md §3) writes `target:` and the target, as
`print_name` writes it, where the node is detailed — under `Recall` at
depths 0 and 1, and at a quickview's focus the agent has not read
(PRINT.md §4) — and answers that it wrote a keyed line. The id does not
give the target back, and an amend must resend it: `shows_every_field`
is true. The framework writes the operations' messages after it — the
notice's at the fields' indent, an empty line between two (PRINT.md
§3) —, then the children, under `concept context:`, `Concept_Block`'s
children header (PRINT.md §2). Under `recall` where the node is
detailed, all three messages are written; elsewhere, like any
operation's messages, only while the agent has not seen the beginning's
(PRINT.md §3), and the header and the syntax lines only while it has not
seen that text either (PRINT.md §4): the header from this class, the
syntax lines from this class or from the tool `concept_syntax`. So the
first rendering of a second context of the same target, with the same
syntax, shows its structures alone. A node under `recall`, with one
child:

```
- concept_context_group_sub (complete)
  target: group.sub
  instance group.sub :: 'a group
    fixes 𝒮 :: "'a group"
      and H :: "'a set"
    assumes "concept (sub⇘𝒮⇙ H)"
    sub_axiom: "X.group (sub⇘𝒮⇙ H)"

  activating the following structures in order:
    sub⇘𝒮⇙ H
    𝒮

  infixl ‹*› 70
    'a ⇒ 'a ⇒ 'a     ↝  monoid.mult (group.sub 𝒮 H)
    ?'a ⇒ ?'a ⇒ ?'a  ↝  times
  infixl ‹*⇩∅› 70    ?'a ⇒ ?'a ⇒ ?'a  ↝  times
  ‹𝟭›    'a  ↝  monoid.one (group.sub 𝒮 H)
  concept context:
    - lemma_closed (valid statement, proven)
      x * y ∈ H
      if "x ∈ H"
         "y ∈ H"
      for x and y
      The subgroup is closed under multiplication
```

## 9. Id properties

Omissible in both directions, with drop priority 2, as `Theory`'s
(MCP_SPECIFICATION §2.1). A child's id prints as short as the forest
allows, `lemma_closed`, and is accepted with or without the component;
the node's own component ends its own id and is never dropped from it.
Where the theory's and the node's components can each go but not both,
the theory's goes, the outer on the tie, and the target's stays, as
Isabelle's fact name `group.sub.closed` keeps it.

A theory-level `lemma_closed` beside a `lemma_closed` inside the block
makes the short id `lemma_closed` ambiguous; each is then named by an id
that keeps a component of its own, the theory-level one by its full id.
