# The `Record` node class

Status: proposed 2026-10-13; committed b34cf79; revised and its Python
half implemented, 689a2c2; revised 2026-10-19 after an adversarial
review and the owner's rulings (ai-artifacts/RECORD_HANDOFF.md names
the review's run); revised 2026-12-23 on the owner's rulings on a bare
`parent`; the ML half loaded since 2026-12-24, on the concept tree that
carries the localized record port (concept c33cafb).

A `Record` defines a record type — a type whose values are tuples of
named fields — by its name, its type parameters, its fields and, when
it extends one, its parent record. It opens no proof obligation
(INDEX.md): its evaluation runs the command and nothing more, and the
node is finished when it is `ready`. It is a `Leaf` of the plugin
`Isabelle_Std` and a `Type_Definition` (COMMON.md §1) — `class
Record(Leaf, Type_Definition)`. Its Python half is
`isabelle_theory_agent/std/record.py`, its ML half
`Isabelle_Std/ML/TAT_Record.ML`. Its agent-facing wording lives here —
the `description` texts of its construct schema (§3), the sentences its
field check renders (§4), and the words on its line — pinned by the
baseline tests the way DATATYPE.md's are.

One kind, `record`, which heads the id component: `record_point`.

## 1. Fields

| Field | Type | |
| --- | --- | --- |
| `kind` | `record` | authored |
| `english` | what is defined, `str` | authored |
| `type_parameters` | `list[TypeParameter]` (COMMON.md §4), empty when there are none | authored |
| `type_name` | `str`, the node's name, in the id grammar without hyphens — a letter, then letters, digits, underscores and primes, not ending in an underscore (MCP_SPECIFICATION §2); one outside it is refused with the grammar's own sentence, as a `Datatype`'s is | authored |
| `parent` | `IsaTerm`, the record this one extends, an Isabelle type; optional (§2); an evaluation corrects one held bare to the applied form it ran (§6) | authored |
| `fields` | the fields added, at least one (§2), each its `name` and its `type`, `IsaTerm`s | authored |

`parent` left out is stored as a None-valued row, so that every row of
the class is read with `rows.get` and any row missing is refused at
start.

What the last evaluation reported travels on the status the evaluation
hook returns, as for every class (COMPILATION.md §4): `CannotEvaluate
(messages)` when the definition failed, `Ready` with no messages when
it went through.

The class has no job and owns no slot: its `_unfinished` is the
framework's default, so the node is finished when its one operation is
`ready`.

## 2. The definition

A record is a name, its type parameters — each a type variable with an
optional sort —, its fields, each a name with an Isabelle type, and,
when it extends one, its parent record, an Isabelle type:

```json
{
  "kind": "record",
  "english": "A point in the plane",
  "type_parameters": [{"name": "'a"}],
  "type_name": "point",
  "fields": [
    {"name": "xcoord", "type": "'a"},
    {"name": "ycoord", "type": "'a"}]
}
```

A record extending it names it as `parent` — `"parent": "'a point"` —,
its `fields` the ones added. A bare name as `parent` — a type
constructor's name without arguments, `point` or `l.point` — is read by
what the parent record takes: as written when it takes no type
parameters; applied to the record's type parameters in their order,
`('a, 'b) point`, when it takes as many; refused otherwise. The
evaluation finds which, and one that goes through with the applied form
corrects `parent` to it (§6); the schema says nothing of it.
`kind`, `english`, `type_name` and
`fields` are required, and in a field `name` and `type`;
`type_parameters` is optional and empty when left out, `parent` and a
parameter's `sort` optional and absent when left out; an empty
`parent` is no parent and an empty `sort` no sort. An empty `fields` is refused by the framework's check of
the construct, `must not be empty` (MODULE_STRUCTURE §4.4). `gen`
normalises every piece of Isabelle text and `english` once, when the
construct is accepted: newlines become spaces and runs of whitespace
one space; printing, emission and evaluation all use the stored text.

`type_parameters[].name`, `type_parameters[].sort`, `parent`,
`fields[].name` and `fields[].type` are `IsaTerm`s (MODULE_STRUCTURE
§4.3); `type_name` and `english` are `str`.

`TypeParameter` is shared through `TYPE_PARAMETER_DEFS`, the plugin's
(COMMON.md §4); a field is an inline object, used nowhere else.

The class's construct schema:

```jsonc
{
  "type": "object",
  "properties": {
    "kind":            { "const": "record" },
    "english":         { "type": "string", "description": "what is defined, in English" },
    "type_parameters": { "type": "array", "items": { "$ref": "#/$defs/TypeParameter" },
                         "description": "the type's parameters; sorts are usually not specified" },
    "type_name":       { "type": "string" },
    "parent":          { "type": "string",
                         "description": "the parent record this one extends. The resulting record includes the parent's fields and the ones added here. Example: 'a point; the type arguments are required" },
    "fields":          { "type": "array", "minItems": 1,
      "items": {
        "type": "object",
        "properties": {
          "name": { "type": "string" },
          "type": { "type": "string", "description": "An Isabelle type expression" }
        },
        "required": ["name", "type"],
        "additionalProperties": false } }
  },
  "required": ["kind", "english", "type_name", "fields"],
  "additionalProperties": false,
  "$defs": { ...TYPE_PARAMETER_DEFS }   // TypeParameter
}
```

`TYPE_PARAMETER_DEFS`, the definition the schema refers to, with its
check and writer, is COMMON.md §4's.

The class, `kind`, `type_name`, a field's `name` and a type parameter's
`name` carry no description: the class name says what it is, the kind
is Isabelle's own word, and those keys say what they hold (COMMON.md
§5). The schema carries no example: no field's shape hides its meaning.

What the class does not take: mixfix syntax on a field, and
`(overloaded)` — the forest's theories have `typedef_overloaded` set
once, in TAT_Std.thy (COMMON.md §4), so no record carries the option.

## 3. Descriptions

`english`:

```
what is defined, in English
```

`type_parameters`:

```
the type's parameters; sorts are usually not specified
```

`parent`:

```
the parent record this one extends. The resulting record includes the parent's fields and the ones added here. Example: 'a point; the type arguments are required
```

`fields[].type`:

```
An Isabelle type expression
```

The description of `TypeParameter.sort` is COMMON.md §4's, pinned there
alone.

## 4. `gen` and the field check

Where a `Record` stands is COMMON.md §1's; the framework checks it, not
`gen` (PLUGIN_SYSTEM §2).

`Record.gen` refuses only `type_name` outside §1's grammar, the node's
name (`InvalidName` with `grammar` = `type name`, RENDER_BASELINES §2's
fifth form), and reads the rest normalised (§2). The field check
(PLUGIN_SYSTEM §2) refuses, before the node's first own operation, in
this order: the type parameters by the shared check (COMMON.md §4):
each `name` a type variable, no two the same; every field's `name` an
Isabelle identifier (COMMON.md §5) not ending with an underscore
(COMMON.md §5's clause on internal names), and no two fields the same
name (`InvalidField`); then a field's `type`, then `parent`, holding
`_` (`check_no_dummy_type`, COMMON.md §4); then each type parameter
used, in a field's `type` or in `parent`, the plugin's shared check
(COMMON.md §4) — while
`parent` is bare, the evaluation's to judge (§6). A sibling already bearing the node's id component
is the framework's `DuplicateName` (MCP_SPECIFICATION §2); any other
clash of the name in the theory is Isabelle's at evaluation. Whether the
types parse, whether `parent` is a record type, whether every type
variable of the fields and of `parent` is a type parameter, and whether
a field's name is the one Isabelle reserves, `more`, are Isabelle's
business at evaluation (MODULE_STRUCTURE §4.1); what Isabelle rejects is
an evaluation failure, not an exception.

The `InvalidField` sentences:

```
The field `fields[1].name` must be an Isabelle identifier: it starts with a letter and continues with letters, digits, underscores and primes ('), and does not end with an underscore.
The field `fields[1].name` repeats `xcoord`.
```

The type parameters' sentences and the unused parameter's are
COMMON.md §4's, pinned there alone (COMMON.md §5).

The grammar text after the colon is the framework's, the one
`InvalidName` renders for the grammar `type name` (RENDER_BASELINES
§2), written once and used by both (COMMON.md §5).

## 5. Emission

The node emits, when its `can_emit` holds — `Record` keeps the
framework's default (COMPILATION.md §3) — two commands:

```
text ‹A point in the plane.›
record 'a point =
  xcoord :: "'a"
  ycoord :: "'a"
```

and, extending it:

```
text ‹A point with a colour.›
record 'a cpoint = "'a point" +
  colour :: colour
```

- The `text` line: `english` alone, no lead (COMMON.md §2).
- The head — the type parameters and the name — is the plugin's
  `type_head_text` (COMMON.md §4) with no syntax, which the command
  does not take: the parameters before the name, none writing the name
  alone, `record point =`, one without a sort bare, `record 'a point
  =`, otherwise parenthesised and comma-separated, a sort after `::` as
  `print_name` writes it (below): `record ('a :: linorder, 'b) entry
  =`.
- `parent`, when given, as the node holds it — the text the definition
  ran, a bare one corrected (§6) — after `=` as `print_name` writes it
  (below), then `+`: `record 'a cpoint = "'a point" +`.
- Each field on its own line indented two spaces, its type after `::`
  as `print_name` writes it: `xcoord :: "'a"`, `colour :: colour`.
- Every piece of Isabelle text — the type's name, a field's name, a
  sort, a type — is written through the theory's `print_name`
  (SESSION_AND_THEORY §2): `colour` and `linorder` bare, `"'a"`, `"'a
  point"` and a keyword quoted; a type variable as the writer writes it.
- The text in the `unicode` spelling; the file takes the `\<name>` form
  from the compile's conversion (COMPILATION.md §2) and reads as Unicode
  in jEdit all the same.

## 6. Evaluation

The evaluator runs the definition and never the `text` command. It goes
through the ML interfaces. `Record._opr_call` sends the class's
callback `TAT.Record.evaluate` the input slot, the resulting slot, and
the definition as structure — the type parameters with their sorts,
the type's name, `parent` as the node holds it and, when it is bare
(§2), its applied form with COMMON.md §4's sentence for the first type
parameter no field's type uses, if any, and the fields with their
types — each piece of Isabelle text in its `ascii`. The ML side runs,
under `TAT_Common_Nodes.operation'` (MODULE_STRUCTURE §2.5), one
transition on the input slot's state — the shape of `begin_theory`,
through `apply_transition` (MODULE_STRUCTURE §2.4):

```
Toplevel.local_theory NONE NONE
  (Local_Theory.global_form
    (Record.add_record_cmd {overloaded = false} (parameters, name) parent fields))
```

`Record.add_record_cmd` is the function the command's parser hands its
result to in the localized record port (contrib/localized_record), the
Isabelle TAT runs on, where `record` is a local theory command, and
`Local_Theory.global_form` the wrapper the command puts around it;
`parameters` the type parameters as that parser hands them,
each `(name, sort option)`; `name` the type's name as a binding;
`parent` the parent type's text the command reads, or `NONE`; `fields`
each field as `(binding, type, NoSyn)`; the option off, as in the file
(§2).

A `parent` held bare is read before the command runs, by the plugin's
shared reading (`TAT_Parent.reading`, COMMON.md §4). The ML side
parses the name in the local theory (`Syntax.parse_typ`, arities
unchecked) and reads the record under its head (`Record.get_info`):
- when that record takes no type parameters, or the name reads as no
  record, the command takes the name as written — refused first with
  the sentence the definition carries, if any, as the field check
  refuses a parameter left unused (§4);
- when it takes as many as the record declares, the command takes the
  applied form;
- otherwise the run is refused with one message, the definition's
  failure — the parent's name in it as the context prints it:

```
The parent record `point` takes 1 type argument; `cpoint` declares 2: you must specify `parent` with its type arguments.
```

A `parent` that names no record is Isabelle's to refuse (`Unknown
parent record`), as is a `parent` held with its arguments.

The result is written into the resulting slot: at theory level the
same steps as a hand-written definition, and inside a `Context` or a
concept's block the definition is made in that context. An error is the
definition's: no state is written, the callback answers the messages,
and `_opr_answer` returns `CannotEvaluate` with them — the node is an
obstacle. Otherwise the callback answers whether the command took the
applied form, and `_opr_answer` returns `Ready` with no messages. When it
took the applied form, `_opr_answer` first corrects `parent` to it and
removes every key of the node from every agent's seen set
(`Conversation.forget_node`; ARCHITECTURE §6.1, PRINT.md §4): the node
is stored with the corrected text, and its fields are shown again to
every agent — in the result of the call that evaluated it, where the
node is a focus, and by every `recall`. A failure corrects nothing. A
corrected `parent` is held with its arguments, and later evaluations
take it as written.

## 7. The mark

`Record` keeps the framework's default (PRINT.md §1): `complete` when
the definition went through, `failed` when it is an obstacle, `not
evaluated` otherwise; it owes nothing after its evaluation, so
`incomplete` never appears on its line.

## 8. What it prints

`print_fields` (PRINT.md §3) writes the definition and `english`, under
`Recall` at depths 0 and 1 and at a quickview's focus, once (PRINT.md
§4); in every mode but the briefing the framework writes the
evaluation's messages after it:

| mode | `print_fields` writes |
| --- | --- |
| `Out_Focus` | not called |
| `Briefing` | not called |
| `Relative_Focus`, a focus | the definition, `english` |
| `Recall`, depth 0 and 1 | the definition, `english` |
| `Recall`, depth 2 and 3 | not called |

Wherever it writes, the node's line and what it writes hold every
authored field: its `shows_every_field` is true.

The definition is one line: the type with its parameters as emitted
(§5), `=`, `parent` as the node holds it — as authored, or as an
evaluation corrected it (§6) — and `+` when given, the fields as emitted, joined
by one space — assembled from the stored text in the `unicode`
spelling, every piece as the module-level `print_name` writes it
(SESSION_AND_THEORY §2), every name bare, without a round trip to
Isabelle; `english` follows; no line carries a key. One private helper writes the
type's head, its parent record and its fields, given the writer of each
piece: the theory's `print_name` for emission, the module-level
`print_name` here; emission and `print_fields` lay its lines out
differently.

```
'a point = xcoord :: 'a ycoord :: 'a
A point in the plane
```

```
'a cpoint = "'a point" + colour :: colour
A point with a colour
```

The evaluation's messages are the framework's to print (PRINT.md
§3–§4). A node under `recall` whose definition Isabelle refused — a
field whose type variable is no parameter of the record:

```
- record_pair (failed)
  'a pair = fst :: 'a snd :: 'b
  A pair of values
  Error:
    Extra free type variable(s) 'b
    Failed to define record "pair"
```

The first example's node as a quickview's focus, for an agent whose
context lacks its fields:

```
- record_point (complete)
  'a point = xcoord :: 'a ycoord :: 'a
  A point in the plane
```

## 9. Id properties

None declared: a leaf's component is the last of every id, and the
framework's defaults stand (MCP_SPECIFICATION §2.1).
