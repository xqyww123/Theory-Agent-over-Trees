# Plan: a union of objects told apart by their fields

Rev 3, 2026-12-03 (UTC), the session "TAT framework". Reviewed twice; the second review ruled it ready to implement.
Implemented and committed on 2026-12-03, after a review of the code.

## 0. What this plan does

Today a construct schema may hold a union of two or more objects only when
one required `enum` field, the choosing field, tells them apart by its
value, as `form` does for `Mixfix`. This plan adds a second way: objects
with no choosing field are told apart by which fields they declare and
require.

The first class to need it is `Concept`, whose field lists two kinds of
component:

```jsonc
"components": { "type": "array",
                "items": { "anyOf": [ { "$ref": "#/$defs/VariableWithSyntax" },
                                      { "$ref": "#/$defs/ConceptStructure" } ] } }

"VariableWithSyntax": { "type": "object",
  "properties": { "name": {"type": "string"}, "type": {"type": "string"},
                  "syntax": {"$ref": "#/$defs/Mixfix"} },
  "required": ["name"], "additionalProperties": false }

"ConceptStructure": { "type": "object",
  "properties": { "name": {"type": "string"}, "concept": {"type": "string"},
                  "where": {"type": "array", "items": { /* {field, term} */ }} },
  "required": ["name", "concept"], "additionalProperties": false }
```

```python
components: list[VariableWithSyntax_RawAST | ConceptStructure_RawAST]
```

Whether `VariableWithSyntax` comes to require `type` is the `Concept`
design's question and open; the rule below admits the union either way, and
§3 shows both.

Words used below. An arm *declares* the fields of its `properties` and
*requires* those of its `required`; on the Python side these are the
TypedDict's keys and its required keys. An object *carries* the fields it
was submitted with.

## 1. Decided by the owner

- D1 (2026-12-03) The framework must admit a union of object arms that have
  no choosing field: 「这是很基础的功能，必须被支持的！」. `Concept`'s
  `components` is `list[Variable|ConceptStructure]`, the plain arm the
  existing `VariableWithSyntax`.
- D2 (2026-12-03) The session "TAT framework" does the framework's side;
  the plan is written and reviewed before anything changes.
- D3 (2026-12-03) The sentence for an object mixing fields of different
  arms: `` `components[0]` cannot have fields `type` and `concept` together.``
  It opens with the object's path and no article (2026-12-04), as
  `UnexpectedField`'s sentence for a nested object does.
- D4 (2026-12-03) Everything else in this plan is the session's to decide.

## 2. The rule at registration

A field *could choose* among the TypedDict arms of a union when every arm
requires it as a `Literal` and its values in each arm are disjoint from its
values in every other arm. Two or more TypedDict arms of one union must be
told apart, in one of two ways:

1. **By a choosing field**: exactly one field could choose. Its value
   chooses the arm.
2. **By their fields**: no field could choose, and for every two arms
   - one of the two requires a field the other does not declare, and
   - a field both declare has the same annotation in both.

A union with two or more fields that could choose, and one whose arms are
told apart in neither way, are refused at registration
(`TAT_InternalError`, §4).

"One of the two requires a field the other does not declare" is exactly
"no object can be two arms' at once", judged on field names alone. Say an
object's fields *are an arm's* when the arm declares every field the object
carries and the object carries every field the arm requires.

- If arm A requires a field `f` that arm B does not declare, an object whose
  fields are A's carries `f`, so they are not B's.
- If neither of A and B requires a field the other does not declare, the
  object carrying exactly the fields A requires and the fields B requires
  has fields that are both arms'.

"A field both declare has the same annotation in both" keeps the check's
sentences true. The check chooses the arm from the field names (§3); an
object carrying only fields that several arms declare is checked against
the one of them whose required fields it carries. What that arm says of
such a field — its type, its `enum`, what it holds inside — is then what
every one of those arms says. Without this condition `Infix | Unrequired`
of `test_edit.py`,

```python
class Infix(TypedDict):
    form: Literal["infix", "infixl"]
    symbol: str
class Unrequired(TypedDict):
    form: NotRequired[Literal["binder"]]
```

would be admitted, since `Infix` requires `symbol`, and `{"form":
"infix"}`, an infix whose `symbol` was forgotten, would be told ``must be
one of `binder` ``. This is the ground on which a `Literal` and a non-empty
list are never arms (MODULE_STRUCTURE §4.4): a refusal must not be false
where another arm accepts what it refuses.

Two annotations are the same when they are equal by `==` once a `Required`
or `NotRequired` wrapper is set aside. The order of a `Literal`'s values
and of a union's arms does not matter to it; `list[X]` against
`typing.List[X]`, and two TypedDicts with the same fields that are not one
class, are different.

The two ways exclude each other: a choosing field is a field the arms
declare differently.

`ConceptStructure` requires `concept`, which `VariableWithSyntax` does not
declare, and the one field both declare, `name`, is a `str` in both: the
two are told apart, whether or not `type` is required.

Every union admitted today is admitted as before and checked as before: it
has exactly one field every arm requires as a `Literal`, with disjoint
values, which is its choosing field. Newly admitted are two kinds of
union:

- A union with a choosing field beside further fields that every arm
  requires as a `Literal` with values that are not disjoint, as
  `A{form: Literal["a"], mode: Literal["x", "y"]} | B{form: Literal["b"],
  mode: Literal["y", "z"]}`. Today it is refused, since two fields are
  required `Literal`s in every arm; `form` tells the arms apart, and
  `mode` is read once `form` has chosen the arm.
- A union whose arms are told apart by their fields. Arms that all
  require one `Literal` field with the same values in each are among
  them; arms whose values for it overlap without being the same stay
  refused, since they declare it differently.

## 3. The check of a submitted object

`_Check.arm` chooses the arm a value is checked against. A value of no
arm's JSON type, and a value of exactly one arm's JSON type, are handled as
today. For an object where the `anyOf` has two or more object arms:

1. **A field no arm declares** — `UnexpectedField`, `it takes` listing all
   the arms' fields in the order they first appear. As today, now for both
   ways of telling arms apart.
2. **Arms told apart by a choosing field** — as today: the field missing,
   `MissingField`; its value in no arm's `enum`, `must be one of …`; else
   that arm.
3. **Arms told apart by their fields:**
   1. Take the arms that declare every field the object carries. If there
      is none, the object mixes fields of different arms:
      `IncompatibleFields` on the object's path (sentence S1, §4). The
      fields named are fields of the object that no arm declares together,
      none of which can be left out: starting from all the fields the
      object carries, in its order, each is dropped, from the last
      backwards, when the rest still has no arm declaring them all. With
      two object arms this is always two fields.
   2. Of the arms taken, the one whose required fields the object carries
      all — at most one, since of every two arms one requires a field the
      other does not declare — is the arm; the object is checked against
      it.
   3. Otherwise every arm taken lacks a required field: `MissingField`
      naming the first required field each of them lacks, in the arm's
      declaration order, the arms in the schema's order, each field once.
      One field gives today's sentence; several are joined with `or`
      (sentence S2, §4).

So a typo in a field's name is still told before anything else, and the
arm is chosen from the field names before any value is read. What steps 1
and 3.1 say is true of every arm of the union. What step 3.3 and the
chosen arm's own refusals say is true of every arm that declares all the
fields the object carries: step 3.3 by what it names, the chosen arm's
refusals because a field two arms both declare has the same annotation in
both.

On `components`, with `VariableWithSyntax` as it is today (`type`
optional):

| submitted | outcome |
| --- | --- |
| `{"name": "inv", "type": "'a ⇒ 'a"}` | `VariableWithSyntax` |
| `{"name": "x"}` | `VariableWithSyntax` |
| `{"name": "x", "syntax": {"form": "NoSyntax"}}` | `VariableWithSyntax` |
| `{"name": "add", "concept": "'a comm_group"}` | `ConceptStructure` |
| `{"name": "x", "typ": "nat"}` | `` `components[0]` has no field `typ`; it takes `name`, `type`, `syntax`, `concept`, `where`. `` |
| `{"nmae": "x", "concept": "'a monoid"}` | `` `components[0]` has no field `nmae`; it takes `name`, `type`, `syntax`, `concept`, `where`. `` |
| `{"name": "x", "type": "nat", "concept": "'a monoid"}` | `` `components[0]` cannot have fields `type` and `concept` together. `` |
| `{"name": "x", "where": []}` | `` A `concept` needs the field `components[0].concept`. `` |
| `{}` | `` A `concept` needs the field `components[0].name`. `` |
| `"x"` | `` The field `components[0]` must be an object. `` |

If `type` becomes required, two of these rows change:

| submitted | outcome |
| --- | --- |
| `{"name": "x"}` | `` A `concept` needs the field `components[0].type` or `components[0].concept`. `` |
| `{"name": "x", "syntax": {"form": "NoSyntax"}}` | `` A `concept` needs the field `components[0].type`. `` |

## 4. Sentences

Agent-visible and new. Every other refusal above is an existing sentence
of RENDER_BASELINES §2. Neither arises for a tool call's own arguments,
since a tool's schema admits no `anyOf`; neither has a form for one.

- **S1**, the owner's (D3), of a new exception `IncompatibleFields(holder,
  fields)`, the holder the object's path, one form for any number of
  fields:
  - two fields: `` `components[0]` cannot have fields `type` and `concept` together.``
  - three or more (possible only with three or more object arms):
    `` `x` cannot have fields `a`, `b` and `c` together.``
- **S2**, `MissingField` naming several fields:
  - two: ``A `concept` needs the field `components[0].type` or `components[0].concept`.``
  - three or more: ``A `concept` needs the field `x.a`, `x.b` or `x.c`.``

For a class's author, not the agent — the loader's refusals:

- `_validate_union`, replacing "TypedDict arms are told apart by one and
  the same required `Literal` field" and "the arms' `<field>` values are
  not disjoint":
  - two or more fields could choose:
    ``<where>: TypedDict arms are told apart by one required `Literal` field of disjoint values, not by several: `form`, `mode` ``
  - no field could choose, and neither of two arms requires a field the
    other does not declare:
    ``<where>: `A` and `B` cannot be told apart: no required `Literal` field of disjoint values chooses among the arms, and neither of the two requires a field the other does not declare``
  - no field could choose, and two arms declare a field differently:
    ``<where>: `A` and `B` cannot be told apart: no required `Literal` field of disjoint values chooses among the arms, and they declare `f` differently``

  With no field that could choose, the refusal is of the first two arms,
  in the order typing hands the union's arms, that break either
  condition, and for those two of the first text before the second.
- the agreement, where the fields that could choose differ between the two
  sides, today's text: ``the `anyOf`'s objects are told apart by ['form', 'mode'], the union's TypedDicts by `form` ``,
  the list empty where no field of the `anyOf`'s arms could choose, and
  ending ``the union's TypedDicts by their fields`` where the TypedDicts
  have no choosing field;
- the agreement, where arms told apart by their fields do not pair:
  ``the `anyOf` arms' fields [[…], […]] against the union's [[…], […]]``.

## 5. The agreement check

`_Agreement.union` pairs arms by JSON type as today. For two or more
objects, `told_apart`:

- computes on each side the fields that could choose, with the same
  function on both (§7), and refuses when the two differ — the one place
  that holds the check's reading of the schema to the TypedDicts';
- by a choosing field: pairs by its value sets, as today;
- by their fields: pairs each `anyOf` arm with the TypedDict declaring the
  same set of fields — the sets are distinct, since of every two arms one
  requires, and so declares, a field the other does not declare — and
  refuses when the sets do not match one for one;
- then holds each pair to each other with `object`, as today, which
  compares the required fields and each field's type. A disagreement
  inside a pair told apart by their fields is reported at the path
  `<where><name,concept,where>`, the arm's fields in the schema's order,
  as one inside a pair told apart by a choosing field is at
  `<where><form=binder>`. So the `anyOf`'s arms are told apart by their
  fields because the TypedDicts' arms are, and the schema needs no check
  of its own.

## 6. What does not change

- Unions over other JSON types, the null arm, and every union admitted
  today, with their sentences.
- The construct schema's own rules (`_validate_construct_schema`): an
  `anyOf` of object arms is already within them.
- The view served to Codex (`given_later_inlined`): it inlines each `$ref`
  and reads no choosing field; `components` becomes an `anyOf` of two
  inlined objects, the form `Mixfix` already has. Codex 0.163.0 renders
  it to its model with both arms and all their fields, each field's
  `description` above it; a `description` on an arm's object is not
  rendered, as none of `Mixfix`'s arms' is (measured 2026-12-03 on a
  stand-in class, with the fake model of
  `ai-artifacts/probes/codex_schema`).
- Tool schemas: they admit no `anyOf`.
- A class's `gen` tells the arms apart by a key test,
  `if "concept" in item:`, which pyright 1.1.409 narrows in both branches
  (measured on a stand-in).

## 7. Code (`isabelle_theory_agent/plugin.py`, `exceptions.py`)

- One reading of "the fields that could choose", used by registration, the
  agreement and the check, so that the three cannot differ: each arm, from
  a TypedDict or from an object schema, is reduced to its required fields
  and, for each field, its `Literal` or `enum` values where it has them;
  one function answers the fields every arm requires with values disjoint
  from every other arm's. `_choosing_field` and `_required_enum_fields`
  become this. On the schema's side a property's `enum` is read as
  written, a `$ref` not followed, as today: a choosing field written as a
  `$ref` stays refused by the agreement's comparison.
- `_validate_union`: more than one TypedDict arm — told apart by a
  choosing field or by their fields (§2), or refused.
- `_Agreement.told_apart`: §5.
- `_Check.arm`: §3, its step 3 in a function of its own.
- `exceptions.py`: `MissingField(holder, field, alternatives=())`,
  `alternatives` the further fields of S2, its sentence joining them with
  the existing `series(…, "or")`; a new `IncompatibleFields(holder,
  fields)` beside `UnexpectedField`, its sentence S1 built with
  `series(…, "and")`; the comment on `RawASTError.of_tool`, which names
  the classes the mark is inert on, gains `IncompatibleFields`.
- Comments and docstrings: the grammar comment at plugin.py:496;
  `_Agreement.union`'s docstring, whose "objects by the values of the
  choosing field" must cover both ways; those of the functions above.

## 8. Documents

Edited by hand, to say what §2–§5 say:

- `docs/PLUGIN_SYSTEM.md` §5, the agreement's `anyOf` clause: objects pair
  by the choosing field's values, or, told apart by their fields, by the
  fields they declare; the fields that could choose are the same on both
  sides, a field's `enum` read where the arm writes it and not behind a
  `$ref`.
- `docs/MODULE_STRUCTURE.md` §4.4: the check's order for an `anyOf` (§3),
  and the argument schema grammar's sentence on a union's arms (§2).
- `docs/RENDER_BASELINES.md` §2: `MissingField`'s form S2, with the
  example ``A `concept` needs the field `components[0].type` or `components[0].concept`.``;
  `IncompatibleFields` and S1, with the owner's line as the example,
  `` `components[0]` cannot have fields `type` and `concept` together.``;
  `UnexpectedField`'s clause "for a union told apart by a `Literal`
  field, before that field has chosen an arm" becomes "for a union of
  objects, before an arm is chosen".
- `docs/EXCEPTIONS.md` §3, the tree of exceptions: the row of
  `MissingField` gains `alternatives`; a row for `IncompatibleFields`.
- The three sentences that list what the check of a construct raises
  each gain `IncompatibleFields`: `docs/MODULE_STRUCTURE.md` §4.2
  ("raising `UnexpectedField` / `MissingField` / `InvalidField`") and
  §4.6 ("answers `UnknownKind`, `MissingField`, `UnexpectedField` and
  `InvalidField`"), and `docs/TOOL_SCHEMAS.md` §1 ("every construct's
  fields against its class's construct schema"). `docs/TOOL_SCHEMAS.md`
  §4 lists the forms for a tool call and stays.
- "The three shape errors", of the classes whose sentences have a form
  for a tool call, becomes their names, `MissingField`, `UnexpectedField`
  and `InvalidField`: `docs/MODULE_STRUCTURE.md` §4.4, `docs/EXCEPTIONS.md`
  §3, and the comment on `RawASTError.of_tool`.

## 9. Tests

All pure Python (`pytest -m 'not isabelle'`).

- `test/test_edit.py`
  - a new test of §3's order on unions told apart by their fields: every
    row of §3's two tables with holder, field, `takes`, `alternatives` or
    fields asserted; a three-arm union for the three-field forms of S1
    and S2; a union whose arms all require one `Literal` field with the
    same values, a value of each arm accepted and one refusal of §3
    asserted;
  - a check of `A{form: Literal["a"], mode: Literal["x", "y"]} |
    B{form: Literal["b"], mode: Literal["y", "z"]}`: a value of each arm
    accepted; a `mode` outside the chosen arm's values told that arm's
    `must be one of`; an object without `form`, `MissingField` naming
    `form`;
  - an exhaustive test: every union of two and of three object arms over
    three field names, each field absent, optional or required in each
    arm; "of every two arms, one requires a field the other does not
    declare" holds exactly when no set of fields is two arms'; for every
    union keeping it and every sequence of fields, the arm chosen is the
    one whose fields the object's are, and each refusal says something
    true — the field `UnexpectedField` names is declared by no arm, the
    fields S1 names are declared together by no arm and none can be left
    out, and every way of completing the object adds a field S2 names. A
    prototype of §3 passes it already, and over four field names (91,881
    unions of three arms, 8,037,856 objects);
  - `test_schema_grammar_is_closed_at_registration`: `Fact | Fine` is now
    admitted, told apart by their fields, and so is the union of `form`
    and `mode` above, told apart by `form`; `Infix | Overlapping` and
    `Infix | Unrequired` stay refused, as declaring `form` differently,
    and `Infix_Mode | Binder_Mode` as having two fields that could choose,
    each with the new text; new cases: two TypedDicts neither of which
    requires a field the other does not declare, refused; a shared field
    of two different types, refused; arms that all require one `Literal`
    field of the same values, admitted; two arms only one of which
    requires a field the other does not declare, the shape of
    `components`, admitted; a shared field of two types that neither arm
    requires, and one between arms each requiring a field of its own,
    refused; three arms whose first two break the first condition and a
    later two the second, refused with the first two's text.
- `test/test_plugin.py`, `test_the_agreement_holds_at_every_depth`: arms
  told apart by their fields pair by their fields whatever the order; a
  class whose arms all require one `Literal` field of the same values
  registers; a field set on one side only, a doubled arm, a required
  field on one side only, a disagreement inside a pair with its path of
  §5, and the two sides differing in the fields that could choose are
  each refused; the expected text of D14b, the union with one arm written
  twice, follows §4; a choosing field written as a `$ref` is refused.
- `test/test_exceptions.py`, beside the existing sentences of the shape
  errors: the two-field forms of S1 and S2 as baselines, their
  three-field forms by a plain comparison of the text.
- Mutation checks, each mutant installed in memory by a pytest plugin and
  the count taken from the FAILED lines, a mutant that fails to install
  reported apart:
  - registration: accepting every pair of arms; asking both arms of a pair
    to require a field of their own; dropping the same-annotation
    condition; taking as the fields that could choose every field all
    arms require as a `Literal`, disjoint or not;
  - the check: reading the fields that could choose without disjointness;
    taking the first arm that declares the object's fields instead of the
    one whose required fields are carried; skipping step 3.1; S1 naming
    all the carried fields; S2 naming one arm's field only;
  - the agreement: its schema side reading the fields that could choose
    without disjointness; pairing arms by position.

## 10. Choices this plan makes

The session's (D4).

- C1 A field could choose only with disjoint values, so both kinds of
  union of §2's last list are admitted. The alternative — every union
  whose arms share a required `Literal` field must be told apart by it —
  would keep today's two refusals word for word and refuse both kinds;
  it makes admission turn on whether a shared `Literal` field is required
  in every arm, which has no bearing on whether two arms can be confused.
- C2 "A field both declare has the same annotation in both" is asked of
  every two arms. The check needs it only between arms one of which
  requires no field the other does not declare; asked of those alone it
  would admit more (96 more of 3,182 two-arm unions over a small model,
  each refusal still true), and let one field name stand for two types in
  `UnexpectedField`'s one list of what the object takes.
- C3 Step 3.3 names the first lacking field of each arm that declares
  every field the object carries. It does not look first for a field all
  of them require.
- C4 Step 3.1's refusal is a sentence of its own (S1) rather than an
  `UnexpectedField` against whichever arm the earlier fields point to:
  that would tell the agent a field another arm declares does not exist.
- C5 `MissingField` gains `alternatives` rather than a sibling class; S1,
  whose subject is the object and not a field of it, is a class of its
  own.

## 11. For the `Concept` design

Not the framework's to decide. With `type` optional, a component written
with `name` alone, `{"name": "add"}`, is a `VariableWithSyntax`: a
structure whose `concept` was forgotten is not refused by the schema
check. With `type` required it is refused with S2.
