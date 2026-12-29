# `concept_syntax`

## 1. Which syntax is in force

`concept_syntax` lists what a symbol written without its subscript denotes at each
possible type. For example, to check both occurrences of `*` in `f (x * y) = f x * f y`
where `f :: 'a ⇒ 'b`, look up `*` at `'a ⇒ 'a ⇒ 'a` and at `'b ⇒ 'b ⇒ 'b` (§3).

An *implicit structure* supplies the operations and components whose subscripts may be
left out. Inside a `concept` block, or a [`ConceptContext`](node_classes/CONCEPT_CONTEXT.md)
reopening a concept, the block's structure `𝒮` is implicit. Inside a `ConceptContext`
reopening an instance, the instance's term is implicit, followed by `𝒮` for an instance in
a concept. At theory level there is none. Neither side of a lemma includes the structures
its premises introduce for that lemma. To ask about its statement, pass its premises whose
`use_syntax` is true as `additional_structures`, without their names and `use_syntax`, in
statement order.

Entries are read together like a lemma's [structure premises](node_classes/THEOREM.md).
A later entry can constrain a variable's type in an earlier one. Earlier entries supply
syntax to later ones: after `R :: 'a ring`, `add` can denote `ring.add R`.
A compound term such as `ring.add R` can also be given directly. A free variable such as
`G` needs no declaration. For a symbol at a given type, the first entry supplying it wins,
ahead of the block. Repeating an entry does not repeat its candidates.

## 2. The call

Tool description: `List the concept-parameterized syntax resolution of the subscript-free symbols under the given implicit structures`

```json
{
  "type": "object",
  "properties": {
    "show_short_names": { "type": "boolean",
        "description": "Whether to also list the subscript-free short names, e.g. `carrier`" },
    "only": { "type": "array",
        "description": "if provided, list only the syntax of the provided symbols (like `*`) and short names (like `carrier`), regardless of `show_short_names`; otherwise, list all",
        "items": { "type": "string" } },
    "additional_structures": { "type": "array",
        "description": "additional implicit structures, with priority over later ones and those activated at the location",
        "items": {
          "type": "object",
          "properties": {
            "structure": { "type": "string", "description": "an Isabelle/HOL term" },
            "concept": { "type": "string", "description": "with its type arguments, e.g. `'a group`" }
          },
          "required": ["structure", "concept"],
          "additionalProperties": false } },
    "location": {
      "type": "object",
      "description": "The position at which the symbols are resolved. It gives the implicit structures activated there.",
      "properties": {
        "position": { "type": "string", "enum": ["before", "after", "into"],
                      "description": "before or after the node, as its sibling; into: at the end of the node's children." },
        "node_id": { "type": "string", "description": "The node the position is relative to." },
        "evaluate": { "type": "boolean",
                      "description": "Whether to evaluate up to the location if it is not evaluated yet" }
      },
      "required": ["position", "node_id", "evaluate"],
      "additionalProperties": false
    }
  },
  "required": ["show_short_names", "location"],
  "additionalProperties": false
}
```

Omitting `additional_structures` or `only` is the same as passing `[]`. The call below asks
at theory level, after the declaration of `group`:

```json
{ "show_short_names": false,
  "additional_structures": [ { "structure": "G", "concept": "'a group" },
                             { "structure": "H", "concept": "'b group" } ],
  "location": { "position": "after", "node_id": "theory_Group.concept_group", "evaluate": false } }
```

## 3. The answer

For a `group` inheriting `*` and `𝟭` from `monoid`, the call in §2 gives:

```
infixl ‹*› 70
  'a ⇒ 'a ⇒ 'a     ↝  monoid.mult G
  'b ⇒ 'b ⇒ 'b     ↝  monoid.mult H
  ?'a ⇒ ?'a ⇒ ?'a  ↝  times
infixl ‹*⇩∅› 70    ?'a ⇒ ?'a ⇒ ?'a  ↝  times
‹𝟭›
  'a  ↝  monoid.one G
  'b  ↝  monoid.one H
```

Each symbol's mixfix annotation heads its list of `type  ↝  term` candidates. A single
candidate goes on the same line as the annotation. Isabelle's ordinary operation comes
last; a symbol with only that operation is omitted. A symbol that has one is followed by
its `⇩∅` form, which writes Isabelle's ordinary operations alone, with those candidates; a
short name has no such line. With `show_short_names` true, short
names such as `carrier` follow the symbols, in alphabetical order. Every call answers in
full, whether or not the same lines were shown before. A non-empty list, asked without `only`, is recorded as shown to
the agent under `Forest.item_key("concept_syntax", text)`: the notice of a `ConceptContext`
node then leaves out the same lines (node_classes/CONCEPT_CONTEXT.md §6).

When the list is empty, with `show_short_names` false and true respectively:

```
No concept-parameterized symbol at this location.
```

```
No concept-parameterized symbol or short name at this location.
```

With `only`, the answer is the part of the list that the entries select, in the list's
order, each item once. An entry selects a symbol when the symbol's first delimiter, the
one its subscript follows, occurs in it; and a short name when the name occurs in it as
a whole identifier. So `*`, `a * b`, `_ * _`, `(*)`, `x *⇘G⇙ y` and the heading
`infixl ‹*› 70` all select `*`; `carrier⇘G⇙` and `monoid.carrier` select `carrier`;
`mult` selects the short name `mult`, not `*`; `⨆x. f x` selects the binder `⨆`. The
entry and the name are both cut into identifiers, numerals and single other symbols,
ignoring blanks, so `carriers` does not select `carrier`. One entry can select several items, such as a
symbol's infix and prefix forms.

After the selected items comes one line for each entry that selects nothing, in the
order of `only`, each text once:

```
`+` is not a concept-parameterized symbol or short name at this location.
```

These lines take the place of the empty-list sentence. The answer to `only` is not
recorded as shown.

## 4. Refusals

Before the round trip, an entry whose `concept` holds `_` refuses the call with COMMON.md §4's
sentence (`check_no_dummy_type`), "The argument `additional_structures[0].concept` must not contain
`_`: write the type in full."

The first unreadable entry of `additional_structures` refuses the whole call. Its zero-based index precedes
Isabelle's message. For example, for an unknown type in the second entry:

```
The argument `additional_structures[1]` cannot be read here:
Undefined type name: "grp"
```

The same refusal covers a syntax error, a type mismatch and a proposition that is not a
concept fact. The premise uses the last type constructor written as its predicate. A
user-defined type synonym alone does not introduce that predicate.

The framework checks the call and the location. With `evaluate` true it evaluates up
to the location if necessary. If evaluation stops short, only its report is returned.
After evaluation the [evaluation trailer](CONSTRUCT_INTERACTION.md) follows either the
answer or the refusal.

## 5. Implementation and limits

`std/concept_syntax.py` takes a state slot and the arguments other than `location`.
It sends the propositions made by `Structure_Premise` in one `TAT.Concept_Syntax.list`
call, with the entries of `only` in ASCII. `Isabelle_Std/ML/TAT_Concept_Syntax.ML` groups
the results of `TAT_Theorem.premise`
in one `Element.Assumes` and calls `Expression.read_statement` in an invisible, temporary
context. Only if that fails does it try successively shorter prefixes. It reports the
entry immediately after the longest readable prefix. The reply is an optional index, lines
and indexes into `only`. With an index, the lines are the error message's. Without one,
they are `Concept_Notation.notation_lines` stripped of markup, or with `only` the
`key_lines` of the selected items of `Concept_Notation.notations` with short names, and the
indexes are the entries that select nothing. The cutting takes identifiers with
`Symbol_Pos.scan_ident`, numerals with `scan_nat` and any other symbol alone, so it accepts
any text, where `Syntax.tokenize` raises a lexical error on an unknown symbol such as `⊗`.
The slot is unchanged.
`test/test_concept_syntax.py` checks the call, the rendering of `Entry_Not_Read` (§4),
and the readings against an actual lemma.

The tool sees neither marks inside a term nor a lemma's `for_any` declarations. If a
lemma fixes `add` as a variable, it can shadow the component that the tool reads in §1.
