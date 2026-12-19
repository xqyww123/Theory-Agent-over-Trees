# The concept rules that apply to a proposition: `concept_rules`

Status: decided (2026-12-12 to 2026-12-17). In code: what the tool is
registered with, the layout and the callback (§5). Not built: the body,
which waits for the framework's registration of a plugin's tool and its
reading at a location (ai-artifacts/QUERY_FRAMEWORK_PLAN.md).

`concept_rules` lists, for each proposition of a call, the concept rules
that Isabelle would use on it at a place in a theory: the backward rules
that apply to it as a goal, and the forward rules that act on it as a
fact. An agent asks before it marks a lemma `concept_rule`, to see what
is there, and when a proof construction fails on a concept fact, to see
by which rules Isabelle could have it.

## 1. Which rules a proposition lists

- A proposition is read in the context of the location (§2), as a
  pattern: `?x` and `_` stand for any term, every other name for what it
  denotes there, a variable the context does not fix for itself. A
  concept notation is read as a statement at that place reads it.
- A proposition without premises is one statement, asked two things: the
  backward rules the concept package would use on it as a goal, and the
  forward rules that act on it as a fact, the items of a concept's
  activation list among them.
- A proposition with premises (Pure's `⟹`) is read as a rule: the
  backward rules are those of its conclusion, the forward rules those of
  its first premise. Its other premises are read but not asked about,
  and it is answered under a warning (§3). A `⋀` in front is taken off,
  with or without premises, the variables it binds fixed for that
  proposition.
  HOL's `⟶` and `∀` are part of a statement and are not opened.
- A rule is listed when the package would use it on some instance of the
  pattern: the rule's own variables, the pattern's `?x` and `_`, and the
  types the text leaves open may all be given values; every other name
  stays as it is. So `group G` lists a rule concluding `group X` and not
  one concluding `group (center H)`; `group ?G` lists both. For a
  proposition without `?x` and `_`, the backward rules are those the
  package's search tries on that goal, then the entailments between two
  concepts that a user declared and by which the search gets the goal's
  concept from another.
- The package judges whether a rule applies; TAT compares nothing. A
  rule concluding `comm_group X` is listed for the goal `group X`,
  `comm_group` entailing `group` on one structure.
- A forward rule is never found by its conclusion. An extraction rule
  is found by its first premise. A rule that concludes a concept fact
  about a bare variable is found under the concept the package files it
  under when it is registered: mostly the concept of its first top-level
  concept premise on the variable itself that is not of the predicate
  `concept` (one of `concept` only where every premise on the variable
  is), which a fact of that concept or of a concept below it meets. So
  `p_group G` lists `finite ?G ⟹ p_group ?G ⟹ nilpotent ?G`. The other
  cases, among them a rule whose concept premises are all on parts of
  the variable, filed under the concept that owns the variable's type and
  met by none of its premises: MLML
  `ai-artifacts/CONCEPT_DESIGN_B_REASONING.md` 31.3. Every rule is printed
  as it was declared, its premises in their order.
- The items of an activation list are all listed. Of the other forward
  rules, one that concludes, of the fact's own structure (views of major
  parents aside), the fact's concept or one of its ancestors is not
  listed: the package never uses it there. One that the package can
  withhold on its way, for a loop, its limit or a fact it has already, is
  listed.
- The head of a statement asked about must be a constant (§4): a misspelt
  predicate would be a variable and fit nothing, and a pattern variable at
  the head would fit every rule.
- A rule is a theorem a user declared or the package made, registered in
  the theory. What a block holds because a fact was activated or taken
  apart there, its own assumption among it, is a fact at hand and is not
  listed. A rule that an earlier node of a block declared is listed at a
  later place of that block, except in the block of a locale or a class,
  where the rule takes no effect.
- The rules of a relation (transitivity, reflexivity, congruence,
  entailment between relations) are not listed.

## 2. The call

Tool description: `List the concept rules that apply to a proposition.`

```jsonc
{
  "type": "object",
  "properties": {
    "propositions": { "type": "array", "minItems": 1,
                      "items": { "type": "string",
                                 "description": "An Isabelle proposition. Use `_` or `?variable` for patterns." } },
    "location": {
      "type": "object",
      "description": "The position at which the rules are looked up.",
      "properties": {
        "position": { "type": "string", "enum": ["before", "after", "into"],
                      "description": "before or after the node, as its sibling; into: at the end of the node's children." },
        "node_id":  { "type": "string", "description": "The node the position is relative to." },
        "evaluate": { "type": "boolean",
                      "description": "Whether to evaluate up to the location if it is not evaluated yet" }
      },
      "required": ["position", "node_id", "evaluate"],
      "additionalProperties": false
    }
  },
  "required": ["propositions", "location"],
  "additionalProperties": false
}
```

- `location` is the framework's, the same for every tool that reads at a
  location: `move`'s Location (TOOL_SCHEMAS.md §2) with a required
  `evaluate`, added last to the schema the tool registers, under the
  tool's own description. It stands for the state a node placed there
  would be evaluated from: `before N`, the state `N` is read in; `after
  N`, the state after `N`, for a block after its `end`; `into C`, the
  state inside `C`'s block after its last child.
- With `evaluate` true the call first evaluates up to the location and no
  further, so the tool is not advertised read-only.
- Each proposition is answered in a section of its own (§3).

A call:

```json
{ "propositions": ["comm_group (center G)"],
  "location": { "position": "into", "node_id": "theory_Group.concept_group", "evaluate": false } }
```

## 3. The answer

A successful call answers the sections alone — no `Done` line, no
quickview, as `recall`; after a call that evaluated, the framework's
trailer follows (CONSTRUCT_INTERACTION.md §5). Each example below has
rules of its own, invented to show the layout.

One proposition, `comm_group (center G)`:

```
Backward rule:
  center_comm: group G ⟹ comm_group (center G)
```

Two propositions in one call, `comm_group ?G` and `comm_group (center
G)`, for an agent that was shown none of the rules:

```
proposition: comm_group ?G
Backward rules:
  center_comm: group G ⟹ comm_group (center G)
  quot_comm: comm_group G ⟹ normal N G ⟹ comm_group (quot G N)
  group K ⟹ abelian K ⟹ comm_group K

proposition: comm_group (center G)
Backward rules:
  group K ⟹ abelian K ⟹ comm_group K
  shown earlier: center_comm
```

A proposition with premises, `subgroup H G ⟹ group H`:

```
You should provide a proposition but provided a rule.
Backward rule:
  comm_group_group: comm_group G ⟹ group G
Forward rule:
  subgroup_carrier: subgroup H G ⟹ carrier H ⊆ carrier G
```

The lines not shown above:

```
  shown earlier: center_comm, quot_comm
  and 12 more
No concept rule applies.
```

- With several propositions each section opens with `proposition: ` and
  the proposition as TAT keeps an authored term — runs of white space one
  space, in the `unicode` spelling —, and an empty line parts two
  sections. With one proposition that line is not printed.
- Where the proposition has a premise, the warning is the section's next
  line.
- A section has up to two groups, backward then forward. A group's
  header is `Backward rule:` or `Forward rule:` when exactly one rule of
  that direction applies, `Backward rules:` or `Forward rules:` when
  more do. A group without a rule is not printed; a section without a
  rule is the line `No concept rule applies.`, after the warning where
  there is one.
- A rule's line is `name: statement`, or the statement alone for a rule
  without a name, indented by one level.
  - The name is the one the concept package recorded when the rule was
    registered, written as Isabelle writes that fact's name at the
    location, with its index (`C.item_rules(2)`): a declared fact's; for
    a rule a concept's declaration registers, a view rule or an item, the
    name of the declared fact that states it (`C.<parent>`, `C.q`,
    `C.item_rules(i)`), the same in both groups. What the package makes
    has none: completions, the companion strengthening puts in an item
    rule's place, the base `concept u`, simplified shapes, facts taken
    apart, what an activation stores, the copies of an import.
  - The statement is printed in the context of the location, on one
    line, its variables without `?`, as a lemma's statement is written,
    and so that it reads back as the rule: a variable whose name the
    location already uses is renamed as Isabelle renames it. In a
    concept's block a rule's `?𝒮` prints as `𝒮'`; where `G` is fixed,
    `?G` prints as `Ga`. What a rule prints as depends on the rule and
    the location alone, not on the proposition asked.
- The rules of a group come in the order the package uses them, and the
  first 40 are taken. Of these, the rules not yet shown to this agent and
  the rules without a name are printed in full; the others are named in
  one line, `shown earlier:`; the rules beyond the 40 are counted in a
  last line. A group's lines come in that order.
- A rule is shown once this tool has printed it in full to this agent,
  until that agent's context is replaced: the lifetime of the seen set
  (PRINT.md §4). The key is the rule's line, so a rule whose name or
  printed statement changed is not shown. Within one call the
  propositions are answered in their order, and a later section abridges
  what an earlier one printed.

## 4. Refusals

A fault of the call refuses the whole call, which renders the cause
alone (TOOL_SCHEMAS.md §4):

- a malformed call, an empty `propositions` among them;
- an id no node bears or several do (`NodeNotFound`, `AmbiguousId`);
  `into` a node that holds no children (`HoldsNoChildren`);
- a location outside every theory: `The location must be inside a
  theory.`;
- a location whose state is not written, `evaluate` false: `The location
  is not evaluated yet.`

The last two are the framework's, for every tool that reads at a
location. So is the result of a call with `evaluate` true whose
evaluation leaves the location's state unwritten: the framework reports
where the evaluation stopped, as a successful result, and the tool gives
no answer.

A fault of one proposition is printed in that proposition's section, the
others are answered, and the call succeeds.

A proposition that Isabelle does not read, the first line TAT's and the
rest Isabelle's message:

```
The proposition cannot be read here:
Undefined type name: "grp"
```

A head that is no constant, the conclusion's or the first premise's of a
proposition with premises too, then under the warning:

```
The proposition's head `comm_grp` is not a constant here.
```

Beside an answered proposition:

```
proposition: comm_grp G
The proposition's head `comm_grp` is not a constant here.

proposition: comm_group (center G)
Backward rule:
  center_comm: group G ⟹ comm_group (center G)
```

## 5. How it is built

The tool is the plugin `Isabelle_Std`'s (MODULE_STRUCTURE §4.5), offered
in every conversation that loads the plugin.

| File | Holds |
| --- | --- |
| `isabelle_theory_agent/std/concept_rules.py` | what the tool is registered with, the body, the layout |
| `Isabelle_Std/ML/TAT_Concept_Rules.ML`, loaded by `TAT_Isabelle_Std.thy` | the callback `TAT.Concept_Rules.lookup` |

**The registration.** The tool registers its name, its description, the
schema without `location`, and the description of `location`; the
framework adds the property (§2).

**The body** holds no rule of its own. The framework reads the location
before it runs — resolves, refuses or evaluates — and gives it a state
slot that is the call's own, so the body holds the forest's lock for no
round trip. The body then:

1. makes one round trip for all the propositions,
   `isabelle_driver.call(call.conversation, "TAT.Concept_Rules.lookup",
   (call.slot, propositions, 40))`, each proposition in its `ascii`, as a
   node class sends a term;
2. lays the answer out (§3), reading and writing the seen set through
   the call, and returns the text.

**The callback** unpacks the state slot as a node class's does and
answers one value a proposition:

```sml
type group = (string * string) list * int        (*the first rules, each its name, empty for none,
                                                   and its statement; the number of all*)
datatype reading =
    No_Constant of string                        (*the head, printed*)
  | Rules of group * group                       (*backward; forward*)
datatype answer =
    Unreadable of string list                    (*Isabelle's message, its lines*)
  | Read of bool * reading                       (*whether it has a premise*)
```

For a proposition, the location's context being that of the slot's
state:

1. Read it as a pattern in the location's context: `Syntax.read_prop`
   under `Proof_Context.mode_pattern`, which keeps `?x`, makes `_` a
   variable and leaves open a type the text does not fix. A failure there
   is `Unreadable`, with Isabelle's messages (`Exn.result`, which lets an
   interrupt through; Isabelle raises a reading error inside `Par_Exn`).
2. Take a `⋀` in front off with `Variable.focus`, which fixes its
   variables in a context of this proposition's; steps 3 and 4 run in
   that context. Isabelle applies the variable a `_` became to every
   variable bound above it; the arguments that `Variable.focus` just
   fixed are dropped, so that the `_` stays a pattern variable. A `?x`
   the agent wrote is left as written. The goal is then the conclusion,
   and the fact the first premise; both are the proposition where it has
   no premise.
3. A goal or a fact that is not the object logic's judgment of a term
   (`Object_Logic.is_judgment`), such as a premise that is itself a rule,
   is not asked about, and its group is empty. Of the others, take the
   head under the judgment; where one is no `Const`, the answer is
   `No_Constant`, the goal's first, its head printed as written: a `_`
   as `_` (`Term.show_dummy_patterns`, as find_theorems prints a
   pattern).
4. Ask the concept package for the backward rules of the goal and the
   forward rules of the fact, and take of each list the first 40 and the
   count.
5. Print each rule in the location's context, not in step 2's. Its name:
   `Proof_Context.pretty_thm_name`, the empty name as no text. Its
   statement: that of `Variable.import_vars ctxt thm`, the function of
   the attribute `no_vars`. Both become text as `TAT_Theorem.term_text`
   makes a term. One function, of a context and a rule as the package
   gives it (its theorem and its recorded name), prints its name and its
   statement; the duplicate check of a lemma marked `concept_rule`
   prints rules with it (ai-artifacts/ATTRIBUTE_PLAN.md O10).

**The layout**, `concept_rules.layout`, is a function of the
propositions, the answers and the seen set's two operations, with no
Isabelle in it. The propositions are those `propositions_of` makes of the
call's, each an `IsaTerm`: the body sends its `ascii` and the layout
writes its `unicode`. In Python an answer is `Read` or `Unreadable`, a
reading `Rules` or `No_Constant`, a group `Group` of `Rule`s, and every
text Isabelle gave is an `IsaTerm` (MODULE_STRUCTURE §4.3).

**Limits.**

- Where a term of a pattern or of a rule is no higher-order pattern, the
  package falls back to its search's own matching, the pattern's
  variables fixed; the answer may then miss a rule that an instance of
  the pattern would meet.
- The package also tries a statement as the definitions of its instances
  rewrite it. It rewrites a pattern with the variables fixed, so a rule
  that fits only what some instance of the pattern is rewritten to may be
  missed.
- The tool sets no bound on the number of propositions. A section is at
  most 84 rule lines, and a call with many propositions and long lists
  can pass the client's limit on a result (CLIENT_HOOKS.md §2, §3).
- A pattern with a variable in the place of the structure (`group ?G`)
  reads every key of the package's table.
- The call waits for the forest's lock before the location is read, so
  behind another agent's call that holds the lock it answers only once
  that call has ended.
