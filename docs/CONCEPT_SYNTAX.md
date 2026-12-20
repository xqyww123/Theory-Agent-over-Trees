# `concept_syntax`

## 1. Which syntax is in force

`concept_syntax` lists what a symbol written without its subscript denotes at each
possible type. For example, to check both occurrences of `*` in `f (x * y) = f x * f y`
where `f :: 'a ⇒ 'b`, look up `*` at `'a ⇒ 'a ⇒ 'a` and at `'b ⇒ 'b ⇒ 'b` (§3).

An *implicit structure* supplies the operations and components whose subscripts may be
left out. Inside a `concept` block the block's structure `𝒮` is implicit. At theory level
there is none. Neither side of a lemma includes the structures its premises introduce
for that lemma. To ask about its statement, pass those premises as `additional_structures`,
without their names, in statement order.

Entries are read together like a lemma's [structure premises](node_classes/THEOREM.md).
A later entry can constrain a variable's type in an earlier one. Earlier entries supply
syntax to later ones: after `R :: 'a ring`, `add` can denote `ring.add R`.
A compound term such as `ring.add R` can also be given directly. A free variable such as
`G` needs no declaration. For a symbol at a given type, the first entry supplying it wins,
ahead of the block. Repeating an entry does not repeat its candidates.

## 2. The call

Tool description: `List the concept-parameterized syntax resolution of the subscript-free symbols under the implicit structures at a location, optionally with additional ones`

```json
{
  "type": "object",
  "properties": {
    "show_short_names": { "type": "boolean",
        "description": "Whether to also list the subscript-free short names, e.g. `carrier`" },
    "additional_structures": { "type": "array",
        "description": "the additional implicit structures",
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
      "description": "The position at which the symbols are resolved.",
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

Omitting `additional_structures` is the same as passing `[]`. The call below asks at
theory level, after the declaration of `group`:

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
‹𝟭›
  'a  ↝  monoid.one G
  'b  ↝  monoid.one H
```

Each symbol's mixfix annotation heads its list of `type  ↝  term` candidates. A single
candidate goes on the same line as the annotation. Isabelle's ordinary operation comes
last; a symbol with only that operation is omitted. With `show_short_names` true, short
names such as `carrier` follow the symbols, in alphabetical order. The tool returns the
whole list on every call.

When the list is empty, with `show_short_names` false and true respectively:

```
No concept-parameterized symbol at this location.
```

```
No concept-parameterized symbol or short name at this location.
```

## 4. Refusals

The first unreadable entry refuses the whole call. Its zero-based index precedes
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
call. `Isabelle_Std/ML/TAT_Concept_Syntax.ML` groups the results of `TAT_Theorem.premise`
in one `Element.Assumes` and calls `Expression.read_statement` in an invisible, temporary
context. Only if that fails does it try successively shorter prefixes. It reports the
entry immediately after the longest readable prefix. The reply pairs an optional index
with the lines of the error message or, without an index, those of
`Concept_Notation.notation_lines` stripped of markup. The slot is unchanged.
`test/test_concept_syntax.py` checks the call, the rendering of `Entry_Not_Read` (§4),
and the readings against an actual lemma.

The tool sees neither marks inside a term nor a lemma's `for_any` declarations. If a
lemma fixes `add` as a variable, it can shadow the component that the tool reads in §1.
