# `write_experience`

## 1. What it saves

`write_experience` saves a formalization experience: a lesson on formalizing in Isabelle
that holds for a class of problems, such as how a notion is best represented or how a
statement must be written to be true. It is stored in the semantic database of
`Semantic_Embedding`, apart from the proof experiences of AoA, and is not tied to a theory
or a project.

TAT offers the tool, and the guidance of §5, when `TAT_WRITE_EXPERIENCE` is true
(CONFIGURATION.md). An agent sees stored experiences only in a refusal of a write (§3).

## 2. The call

Tool description: `Save an experience of formalizing in Isabelle so that later work can reuse it. When you hit a pitfall and find the way around it, save the lesson. Note: what you save must generalize to a class of formalization problems. Do not save a trick for proof steps or a fact that holds for this project only.`

```json
{
  "type": "object",
  "properties": {
    "name": { "type": "string",
        "description": "A short, stable, descriptive identifier for this experience; reuse the same name to update it." },
    "when_to_use": { "type": "string",
        "description": "English description of WHEN to use this experience: the kind of notion or statement being formalized. Wrap Isabelle constants and formulas in backticks. E.g. \"Stating a property of the cardinality `card A` of a set that may be infinite.\"" },
    "experience": { "type": "string",
        "description": "What to do and what to avoid, and why. E.g. \"`card A` is 0 for an infinite set `A`; add the premise `finite A` to a statement about `card A`.\"" }
  },
  "required": ["name", "when_to_use", "experience"],
  "additionalProperties": false
}
```

The call has no location. It neither reads nor changes the forest.

## 3. The answer

A write of name `n` is decided by the first of these that holds:

1. The agent created an experience named `n`, or its pending refusal (below) showed one that
   is not declared, and that experience is still stored: the new one replaces it.
2. `n` is the name its pending refusal refused: the agent confirms that its experience is
   new, and it is saved without a second check.
3. Otherwise the write is checked against the stored experiences and the experiences declared
   in the plugins' theories and their ancestors (Isabelle_RPC's attribute
   `formalization_experience`): those among the five nearest by the embedding of
   `when_to_use` with cosine above 0.7. With such an overlap the write is refused; with none
   it is saved.

The answer to 1 and to 2 or 3 respectively:

```
Updated experience `card_of_infinite_set`.
```

```
Saved experience `card_of_infinite_set`.
```

The refusal, with two overlapping experiences:

```
**The experience was NOT written.** 2 existing experiences may overlap with yours (semantic relevance > 0.7):

- experience `card_of_infinite_set`:
    - When to use: Stating a property of the cardinality `card A` of a set that may be infinite.
    - Experience: `card A` is 0 for an infinite set `A`; add the premise `finite A` to a statement about `card A`.

- experience `finite_sums`:
    - When to use: Summing over a set with `sum f A`.
    - Experience: `sum f A` is 0 for an infinite `A`; state the finiteness of `A`.

- If you are confident yours is genuinely **new** (not covered above), call `write_experience` again with the same name (`card_lemmas`) to save it.
- If one of the above **is** the right experience but is not comprehensive enough, call `write_experience` again using **that experience's exact `name`** to overwrite and improve it.
- Otherwise, don't save this one.
```

With one, the first line reads `1 existing experience may overlap`.

A declared experience cannot be overwritten. Its first line says so, and the line that offers
overwriting names only the shown experiences that can be. With declared and other
experiences shown, that line reads:

```
- If one of the above that can be overwritten **is** the right experience but is not comprehensive enough, call `write_experience` again using **that experience's exact `name`** to overwrite and improve it.
```

With declared experiences only, it is left out:

```
**The experience was NOT written.** 1 existing experience may overlap with yours (semantic relevance > 0.7):

- experience `card_of_infinite_set` (declared in a theory; it cannot be overwritten):
    - When to use: Stating a property of the cardinality `card A` of a set that may be infinite.
    - Experience: `card A` is 0 for an infinite set `A`; add the premise `finite A` to a statement about `card A`.

- If you are confident yours is genuinely **new** (not covered above), call `write_experience` again with the same name (`card_lemmas`) to save it.
- Otherwise, don't save this one.
```

A text of more than one line is printed under its label, one level deeper:

```
- experience `quotient_zero` (declared in a theory; it cannot be overwritten):
    - When to use: Stating a property of the zero of a quotient structure.
    - Experience:
        The quotient keeps the element type; its carrier is the set of representatives.
        So its zero is `𝔯 0`, not `0`: state facts about `𝔯 0`.
```

For each agent the tool keeps the experiences it created and its pending refusal: the
refusal of its last write refused for an overlap, until one of its writes is saved or
updated. Both are cleared when its context is replaced (PRINT.md §4). A pending refusal
counts only if its answer reached the agent: the tool marks each refusal as shown in the
agent's seen set under a string of its own, and the mark is lost when the client gives up
on the call. After a lost refusal, no refusal is pending.

When the embedding service fails after its retries during the check of 3, nothing is
written, and the answer is:

```
**The experience was NOT written.** The embedding service failed; try again later.
```

A failure at any other point does not change the answer: the experience is stored, and a
later search embeds it.

With no embedding service configured, the experience is stored without the check of 3, which
needs the embedding, and without its embedding; a later search with a configured service embeds
it.

## 4. Refusals

An argument that is empty or holds only white space refuses the call, for example:

```
The argument `name` must not be empty.
```

## 5. Guidance

While the tool is offered, every agent has this text in its context (PLUGIN_SYSTEM §1):

```
### Formalization experiences

When you hit a pitfall and find the way around it, save the lesson with `write_experience`.
```

## 6. Implementation

`isabelle_theory_agent/std/write_experience.py` calls `write_experience` of
`Isabelle_Semantic_Embedding.experience_store` with the category `formalization`, the
conversation's connection, and the slot of the plugins' theories as the context. The
engine decides the outcome; the tool keeps the agent's state in `agent_state` and words the
answer. The engine reads its embedding configuration through Isabelle_RPC's callback
`Config.lookup`, and the declared experiences through `Experience.declared_digest`,
`Experience.declared_keys` and `Experience.declared_records`.
`Isabelle_Std/ML/TAT_Write_Experience.ML` registers the four over a slot: the context is that
of the state the slot holds.
