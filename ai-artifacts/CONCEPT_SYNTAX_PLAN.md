# `concept_syntax`: design

Status: rev 8, 2026-12-23. §3.1 to §3.7 are implemented, accepted in code review and pushed
(TAT 5fee375); the owner agreed to that design review's changes (2026-12-18 15:53:56: 「同意」).
`only` (D10, §3.8), marking the list as seen (D11, §3.3) and the guide's line (D12, §4) are
implemented, accepted in code review (`wf_4cb3d831-2c7`) and pushed (TAT 9bc221d). The texts
of D2, D4 and D6 changed 2026-12-23 (TAT 0154fbb). Every text for the agent is approved; no
item is open (§6).
Maintained by the session "notation table", a fork of the session "TAT query" made on
2026-12-13 (the owner then: 「我 fork 了 session，接下来将跟你专心讨论 notation table」).

Marks. **Decided**: the owner's ruling, with their words and the time (UTC, read in the
transcript). **This session's**: a decision of the design made under the owner's delegation
(2026-12-09: 「不需要跟我讨论的话我交给你自决，否则请一条一条讲」) and reported to them. **Open**: waits
for the owner or for a probe. A text for the agent is written only after the owner approved it.

## 1. What it is

`concept_syntax` is a tool of TAT. The agent names a place in a theory, and TAT lists, for each
symbol that an implicit structure provides there, how the symbol written without a subscript is
read: a line for each type it can have and the term it then is. An agent asks when it is not sure
whose `*` or `carrier` a statement at that place would mean, before it writes the statement or
after Isabelle read one in a way it did not expect.

It is one of the tools that ask Isabelle about the state at a place in a theory
(QUERY_TOOLS_PLAN.md §1; `concept_rules` is another, docs/CONCEPT_RULES.md). They name the place in
one way, and the framework's part is one for all of them (QUERY_FRAMEWORK_PLAN.md).

## 2. Decided

- **D1. TAT has this tool.** The owner in the session concept D, 2026-12-04: 「TAT, AoA 那边要给一个
  工具，在 concept 模块被启用时提供一个 tool 以打印一个 node 上的 notation table」; in the session "TAT
  query", 2026-12-12 14:18:47: 「我们还需要查询一个上下文（某个 node 的）的语法（concept notations 分别解析
  为什么）」. AoA's tool is not this plan's.
- **D2. The place is a `location`, and it is required.** 2026-12-13 15:15:44: 「赞同收 location」;
  2026-12-18 10:04:22: 「赞同 location 依旧必填」, after the owner weighed making it optional;
  again 2026-12-23 15:37:24: 「location 保持必填」, after a Fable agent, asked at the owner's
  request to follow their direction of an optional location, advised against it. Without a
  location the tool would read in the plugins' theory, where no concept of the agent's is
  declared: an entry would be refused and the list would be empty.
  - It is the object of QUERY_TOOLS_PLAN.md D5 and D6: `move`'s `position` and `node_id`, and the
    required boolean `evaluate`.
  - Its description, the Fable agent's recasting of the owner's 「give the activated implicit
    structures at the location」 (8 of 10 readers could not tell who gives), approved 2026-12-23
    15:37:24 (「按建议改」):
    `The position at which the symbols are resolved. It gives the implicit structures activated there.`
    It replaces `The position at which the symbols are resolved.` (2026-12-18 08:01:25).
- **D3. The name is `concept_syntax`.** 2026-12-15 11:16:23: 「批准工具名 concept_syntax」.
- **D4. The description**, the owner's own, 2026-12-23 14:35:19: 「改成 “List the
  concept-parameterized syntax resolution of the subscript-free symbols under the given implicit
  structures”」, without a final period (2026-12-17 09:15:29: 「可以，不带句号」):
  `List the concept-parameterized syntax resolution of the subscript-free symbols under the given implicit structures`
  - It replaces the one of 2026-12-18 10:29:23, whose closing "optionally with additional ones"
    two of eight readers took for additional symbols. The location's and the array's
    descriptions say which structures each gives (D2, D6).
  - It answers to the guide's section `#### Concept-parameterized syntax` (F4), as the owner
    required (2026-12-15 11:16:23: 「这个 description 需要对应过去」): the section's title, its verb
    "is resolved", its "without a subscript", its "implicit structures".
- **D5. Short names are listed only when a boolean argument asks for them.** 2026-12-17 09:15:29:
  「好主意」, of this session's proposal to do as the command `print_concept_notations` does, which
  lists symbols and with `!` the names too. So "symbols" in D4 has the sense TAT's schema already
  gives the word (F5).
  - The argument is `show_short_names`. 2026-12-18 10:29:23: 「include_short_names 我是担心跟 Isar
    里的关键字 include 冲突，那我建议 show_short_names」. `names` alone was refused (07:48:53: 「这里的
    names 很奇怪，读者根本看不懂」).
  - Its description: `Whether to also list the subscript-free short names, e.g. `carrier``. The
    sentence is the owner's of 2026-12-18 08:01:25 in the wording they gave as the alternative,
    "subscript-free short names", which this session recommended and the argument's name follows.
  - It is required, with no default, as `evaluate` is. 2026-12-18 10:48:39: 「赞同
    show_short_names 必填」.
- **D6. A call may give implicit structures of its own, in `additional_structures`.** 2026-12-18
  09:15:08: 「implicit_structures 赞同有，但改名为 additional_structures」.
  - An entry is the pair a statement's premise of the form `{structure, concept}` holds, with
    that form's two descriptions (CONCEPT_NODE_PLAN.md D27).
  - The array's description, a Fable agent's, approved 2026-12-23 15:37:24 (「按建议改」):
    `additional implicit structures, with priority over later ones and those activated at the location`
    It mirrors `use_syntax`'s "with priority over later premises and outer contexts"; with
    `the additional implicit structures` (2026-12-18), 9 of 10 readers asked "additional to
    what?" and every reader found the priority unstated.
  - The name stays (2026-12-23 15:37:24: 「数组不改名」); the owner had raised renaming it
    (14:58:29: 「additional_structures 可能也要重命名」) for an optional location.
- **D7. Where nothing is listed**, 2026-12-18 10:04:22 (「批准没有可列的时印的那句」), by
  `show_short_names`: `No concept-parameterized symbol at this location.` with it false,
  `No concept-parameterized symbol or short name at this location.` with it true.
- **D8. An entry that Isabelle does not read refuses the call**, 2026-12-18 10:29:23 (「4. 按你
  建议来」): ``The argument `additional_structures[0]` cannot be read here:``, then Isabelle's
  message. "read" and "here" as `concept_rules`' `The proposition cannot be read here:`.
- **D9. Every text of this tool uses the guide's words.** 2026-12-13 15:42:39: 「与 concept 相关的
  我们都必须很小心，因为这不是 Isabelle 标准概念，LLM 并没有接触过」.
- **D10. The agent may name symbols and short names and get only their resolution.** The
  owner in the session "ConceptContext", 2026-12-21, relayed by it: 「提醒一下语法工具那边要允许
  agent 给一些 symbol/short name 然后单独它们的解析」; confirmed here 2026-12-23 06:30:13:
  「确认要做。先跟我讨论 JSON schema 如何改」.
  - The argument is `only`, optional, an array of strings. 2026-12-23 08:12:33: 「赞同命名为 only」.
  - Its description, 2026-12-23 10:32:08 (「1. 批准」, with the text):
    `if provided, list only the syntax of the provided symbols (like `*`) and short names (like `carrier`), regardless of `show_short_names`; otherwise, list all`
  - "Short names", not "identifiers", and `show_short_names` and D7 unchanged: decided by a
    Fable agent at the owner's request (08:31:55: 「run a Fable agent 讨论一下」), approved with the
    description. Its reader test: both words were read alike; "identifier" already names
    Isabelle's lexical class in TAT's texts; mixing the two words in one schema was flagged.
  - Which strings select what, how several selections and an unmatched string are printed, and
    in what order: §3.8, designed by a Fable agent (09:20:05: 「赞同合在一起交给一个新的 Fable agent
    去设计，但之后需要我批准」), approved 10:32:08 (「3. 批准」).
  - The line for an entry that selects nothing, the Fable agent's first choice of two drafts,
    approved 2026-12-23 (「用写法 1」):
    `` `+` is not a concept-parameterized symbol or short name at this location. ``
- **D11. Every call answers in full; a list without `only` is marked as seen.** With `only`,
  2026-12-23 09:21:10: 「only 这边肯定是要全部打印的，即便之前打印过现在也要打印的」. Without
  it, a Fable agent's recommendation at the owner's request (「至于 only=nil 的情况，run a Fable
  agent 讨论一下」), approved 10:32:08: 「2. 照建议做」. The rule is in §3.3.
- **D12. The guide names the tool** (§4), 2026-12-23 09:20:05: 「你是只加了 “Call `concept_syntax` to
  check how operators are resolved at a location.” 是吗？若是 批准」.

## 3. The design

### 3.1 The schema

```jsonc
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
            "concept":   { "type": "string", "description": "with its type arguments, e.g. `'a group`" }
          },
          "required": ["structure", "concept"],
          "additionalProperties": false } },
    "location": {
      "type": "object",
      "description": "The position at which the symbols are resolved. It gives the implicit structures activated there.",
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
  "required": ["show_short_names", "location"],
  "additionalProperties": false
}
```

- `location` is the framework's, added last to the schema the tool registers, under the tool's
  sentence (QUERY_FRAMEWORK_PLAN.md §2.1). With `evaluate` true the call first evaluates up to
  the location, so the tool is not advertised read-only.
- `show_short_names` is required, as `evaluate` is (D5): no description says a default, and an
  agent sees at every call that the short names are a choice.
- Leaving out `additional_structures` or `only` is the same as passing `[]` (§3.8).

A call, at the level of a theory, after the concept `group`:

```json
{ "show_short_names": false,
  "additional_structures": [ { "structure": "G", "concept": "'a group" },
                             { "structure": "H", "concept": "'b group" } ],
  "location": { "position": "after", "node_id": "theory_Group.concept_group", "evaluate": false } }
```

### 3.2 Which implicit structures (D6)

The entries of `additional_structures` are read together as a lemma's `{structure, concept}`
premises, in their written order, without `for_any` or a conclusion (§3.5). Earlier entries
supply syntax to later ones. Type inference works across all entries: given `F G :: nat group`
then `G :: nat group`, the second entry constrains the argument of `F` in the first.

- The location gives the implicit structures of the block it is in
  (`Concept_Notation.block_structures`): in a `concept` node's block, or a `ConceptContext`
  reopening a concept, `𝒮`; in a `ConceptContext` reopening an instance, the instance's term,
  then, for an instance in a concept, `𝒮`; at the level of a theory none. A location carries no
  statement, so no mark that a lemma makes for itself (F3).
- An entry is assumed, as the premise is, in a context the call throws away; the list looks at
  no fact.
- A name in a `structure` that the location does not fix is a variable, and the agent declares
  nothing; except a short name that the location or an earlier entry provides, which is read as
  that component: after `{"structure": "R", "concept": "'a ring"}`, the `structure` `add` is
  `ring.add R`. `structure` may be a compound term (`ring.add R`).
- An earlier entry comes before a later one, and every entry before the block's structure: the
  order in which the premises of one statement count (concept D's 4.7). So where two structures
  have one type, the first alone is listed for a symbol both provide, an entry before the block's
  `𝒮`; the other's is written with its subscript, as the guide says of such a statement.
- Two entries of one structure and one concept are one, as two such marks are.

### 3.3 The answer

A successful call answers the list alone: no `Done` line and no quickview, as `recall` and
`concept_rules`; after a call that evaluated, the framework's trailer follows
(CONSTRUCT_INTERACTION.md §5). The list is what concept D's function gives for that context
(F1), in the layout the owner ruled there (`MLML/ai-artifacts/CONCEPT_DESIGN_D_NOTATION.md` 8.7),
unchanged:

- no header; one group a key, not a concept;
- a symbol's key is its template's annotation (`infixl ‹*› 70`, `‹𝟭›`, `binder ‹⨆› 10`), a short
  name's the name; symbols first, by their delimiters, then short names in alphabetical order;
- a key with one line is `key`, four spaces, `type  ↝  term`; a key with several stands on a line
  of its own and each of its lines is indented by two spaces, the `↝` aligned within the key;
- the lines of a key are the candidates that reading the key there finds, in their order, what
  the type has of its own last, with its schematic type variables; a key whose only candidate is
  that one is not listed;
- a term is printed in Isabelle's own form, without the notation it is listed under.

The call of §3.1:

```
infixl ‹*› 70
  'a ⇒ 'a ⇒ 'a     ↝  monoid.mult G
  'b ⇒ 'b ⇒ 'b     ↝  monoid.mult H
  ?'a ⇒ ?'a ⇒ ?'a  ↝  times
‹𝟭›
  'a  ↝  monoid.one G
  'b  ↝  monoid.one H
```

Where nothing is listed, the one line of D7. With `show_short_names` false that line is printed
whether or not a short name would be listed.

The list is printed whole at every call; the tool never reads the seen set (D11). Without
`only`, a non-empty answer is marked as seen, `call.mark_seen(text)` with the returned text, so
the framework records `Forest.item_key("concept_syntax", text)`. `ConceptContext`'s notice keys
its syntax lines the same way (§5), so a list the agent got from either is not repeated by the
notice. With `only` nothing is marked: a selection is not the list of the place. D7's line and
a refusal are not marked.

- The key is the whole text: a list that changed is a new key, and equal text is equal content
  wherever it was asked.
- A mark is withdrawn when the client gives up on the call and cleared by compaction
  (`Tool_Call`), so the notice shows the lines again exactly when the agent may not hold them.
- A list with short names never equals the notice's, which has none; no special case.

### 3.4 Refusals

A fault refuses the whole call, which renders the cause alone (TOOL_SCHEMAS.md §4); after a call
that evaluated, the framework's trailer follows a refusal too.

- The shared forms: a malformed call; an id no node bears or several do; `into` a node that
  holds no children.
- The framework's, for every tool that reads at a location: `The location must be inside a
  theory.`, which `before` and `after` the root get too; `The location is not evaluated yet.`;
  and, with `evaluate` true, the report of an evaluation that left the location's state
  unwritten, where the tool gives no answer.
- If Isabelle cannot read the entries together (D8), report the entry immediately after the
  longest readable prefix. Its zero-based index is the length of that prefix. The first line
  is TAT's and the rest is Isabelle's message for the prefix extended by that entry:

  ```
  The argument `additional_structures[1]` cannot be read here:
  Undefined type name: "grp"
  ```

  Every way an entry fails is this one refusal: a `structure` or a `concept` that does not
  parse, a type name unknown at the location, a `concept` that is no concept's type, a
  `structure` that has not the type `concept` writes. The message is the one a lemma with that
  premise gives (§3.2; the messages probed are in F9). The entries make one context, so one
  failing entry leaves no list to print.

### 3.5 How it is built

The tool is the plugin `Isabelle_Std`'s, beside `concept_rules`, offered in every conversation
that loads the plugin.

| File | Holds |
| --- | --- |
| `isabelle_theory_agent/std/concept_syntax.py` | what the tool is registered with, the body, the layout, the refusal's class |
| `Isabelle_Std/ML/TAT_Concept_Syntax.ML`, loaded by `TAT_Isabelle_Std.thy` | the function `TAT_Concept_Syntax.list` and the callback `TAT.Concept_Syntax.list` |
| `docs/CONCEPT_SYNTAX.md` | the tool's document, as CONCEPT_RULES.md is `concept_rules`'; the refusal's render baseline |

**The registration.** `std/__init__.py` imports `concept_syntax`. Its `@TAT_tool` supplies the
name, description, schema without `location`, and `location`'s sentence; the framework adds the
property. `STRUCTURE_FIELDS` in `std/statement.py` gives both the tool and the premise form
the entry's two keys and their descriptions.

**The body** holds no rule of its own. The framework reads the location before it runs and
gives it a state slot that is the call's own. The body then:

1. reads each entry with `Structure_Premise.of_image`, the same reader as `Statement`, and
   takes its `proposition().ascii`: `group (G :: 'a group)`;
2. makes one round trip, `isabelle_driver.call(slot.conversation, "TAT.Concept_Syntax.list",
   (slot.to_msgpack(), props, show_short_names))`;
3. lays the answer out and returns the text, or raises the refusal of D8.

**The refusal** is a class of the plugin's own in `std/concept_syntax.py`, `Entry_Not_Read`,
derived from `InvalidField` as `inductive.Rules_Begin_Differently` is: its field
`additional_structures[i]`, and a `_cause` of its own that writes D8's line and then Isabelle's
lines unchanged, with no period added. Its render baseline is in `docs/CONCEPT_SYNTAX.md`, pinned
by `test/test_concept_syntax.py` (EXCEPTIONS.md, "a plugin's own exception class"); nothing is
added to the framework's exceptions or baselines.

**The callback** unpacks the state slot as a node class's does, `fn (slot, props, names) =>
TAT_Concept_Syntax.list (#get slot ()) (props, names)`, and answers

```sml
datatype answer =
    Unreadable of int * string list     (*the entry's index, from 0; Isabelle's message, its lines*)
  | Listed of string list               (*the lines of the list; none where nothing is listed*)
```

1. The context is that of the slot's state, made invisible:
   `Context_Position.set_visible false (Toplevel.context_of st)`. Reading the entries is a trial
   reading and no command's marks taking effect, and concept D's design asks that of code that
   builds such a context (F2). Every context derived from it is invisible, and the list is made
   in the last of them. Nothing is written to the slot's state.
2. With no entries, list the syntax of that context directly. Otherwise map each proposition
   to `TAT_Theorem.premise (NONE, prop, true)` and pass all the premises to one
   `Expression.read_statement [Element.Assumes prems] (Element.Shows []) ctxt` (F2).
   As in a lemma, Isabelle infers types and sorts across the premises before activating the
   assumptions. No `Element.Fixes` is supplied: a name such as `add` can denote a component
   supplied by an earlier entry (§3.2).
3. Only on failure, retry successively shorter prefixes from the original invisible context.
   The empty prefix always reads. At the longest readable prefix of length `i`, return
   `Unreadable (i, lines)` with the preceding attempt's error, for the first `i + 1` entries.
   An even shorter prefix might lack a type constraint that resolves an ambiguity. Each read
   uses `Exn.result`, which lets an interrupt through. The lines come from `Runtime.exn_messages`
   via `TAT_Framework.messages_of_errors` and `split_lines`, including errors inside `Par_Exn` (F9).
4. The lines are `TAT_Concept_Syntax.lines ctxt {names = show_short_names}`:
   `Concept_Notation.notation_lines` (F1), each line through `Protocol_Message.clean_output`, as
   `TAT_Theorem.term_text` cleans a term's text: under the print mode of a PIDE process a line
   carries markup, which concept D's own alignment does not count. Not `notations_text`, whose
   sentences for an empty list are a command's (D7). `ConceptContext`'s notice calls `lines` too,
   and `concept_syntax.unicode_text` on the Python side (TAT 5f9b673, 7680ef6).

On the wire the answer is `[index, lines]`: `nil` for the index means `Listed`; any integer,
including zero, means `Unreadable`.

**The layout**, `concept_syntax.layout`, is a function of the answer and `show_short_names`, with
no Isabelle in it: the lines joined, each written in its `unicode` as every text Isabelle gave
(MODULE_STRUCTURE §4.3), or the line of D7.

**Limits.**

- The list of a place holds what the place and the entries give, not what a statement's own
  terms add: a mark written inside a term (`C K ⟦structure⟧` under a binder) is no entry.
- A lemma that declares in `for_any` a variable named as a short name the place or an earlier
  premise provides reads its own variable, where the list reads the component (§3.2). The list
  prints the component by its long name (`ring.add R`), so the reading shows in the answer.
- An entry whose `concept` is a type synonym the user declared for a concept's type is refused,
  as a lemma's premise of that form is: the premise form states the predicate named as the type
  constructor written last, and a synonym names no predicate (F9). A concept that reuses its
  parent's type (`'a comm_group`) is no such case; its name is a predicate.
- The tool sets no bound on the list. With `show_short_names` a concept with many ancestors
  lists every short name of all of them.
- The call waits for the forest's lock before the location is read, as every tool that reads at
  a location.

### 3.6 Tests

Without Isabelle, on the fake wire of the plugin's tests, in `test/test_concept_syntax.py`:

- the name, the description and the schema equal the document's; an entry's keys and sentences
  are the premise form's;
- the layout: several lines joined and in `unicode`; no line, with `show_short_names` false and
  true;
- the refusal of D8, with its index and Isabelle's lines, rendering the cause alone and equal to
  the document's baseline;
- the message of the round trip: the slot, each entry as the premise form's proposition in
  `ascii`, the boolean; no entry sent as an empty list.

With Isabelle, test the ML function directly, as
`test_concept_rules.py` tests its callback (`ml_process` over `std_harness`, the states made with
`state_after`, one line a case, compared with a table). A helper text declares `monoid`, `group`,
`comm_group`, a `ring` with `add: 'a comm_group`, and a type synonym of a concept's type. The
cases call `TAT_Concept_Syntax.list st (props, names)`:

- in `group`'s block with no entry: the lines of concept D's own test of the command there;
- at the level of a theory with no entry: no line;
- one entry `G :: 'a group` at the level of a theory: `G`'s lines, with `G` nowhere declared;
- two entries of different types: both structures' lines under each symbol, in the entries'
  order; two entries of one type: the first alone for a symbol both provide; one entry twice;
- an entry inside a block: its lines before the block's own; an entry at `𝒮`'s type there;
- a compound `structure`; an entry whose `structure` is read with the help of an earlier entry;
- an entry whose predicate is also a short name there (`monoid` in `group`'s block);
- `names` true: the short names after the symbols, `carrier` among them;
- each failure of §3.4's last item, with the index of the entry; a later entry failing after an
  earlier one that reads; an entry whose `concept` is the type synonym, answered as `Theorem`
  answers that premise;
- a later premise constrains a shared variable or strengthens a shared type variable's sort;
  after a valid shared-variable pair, a non-concept followed by an unknown type reports the
  non-concept at index 2;
- agreement with lemmas read through `TAT_Theorem.statement_transition`: inspect the actual goal
  for `*` at two distinct types, and for `*` on `F G` where the second premise fixes `G`'s type.

For `only` and D11: the body through `run` marks the list it returns; an answer with `only`,
D7's line and a refusal mark nothing; the entries go in ASCII and the unmatched lines come back
in `unicode`, an identical one once. The ML table has six rows of `only`: the ways of writing
`*`, a short name written with its subscript or its long name, unmatched entries (a blank one
among them), a theory without structures, a short name in a block, and a binder, a template of
two delimiters and a symbol with infix and prefix forms (a concept `clat` in the helper text).

With Isabelle through the registered tool (`std_conversation`): one list
`into` a `concept` node, and the same with `only` and an unmatched entry; the line of D7; one
refusal of D8 as rendered. The positions and the
refusals of the location are the framework's own tests (QUERY_FRAMEWORK_PLAN.md §5).

### 3.7 Integration dependency

The standard plugin imports the decorated body at startup. Its revision must include the
framework's `TAT_tool` and `Tool_Call`, the location reader in `mcp.py`, and the ML callback
`TAT.plugins_state`. Verify the registered tool against those changes together (§3.6).

### 3.8 `only` (D10)

Designed by a Fable agent and approved by the owner (D10). Terms here: an
*item* is one heading of the list with its candidate lines, one symbol or one short name; a
symbol's *first delimiter* is the first literal piece of its template, the one its subscript
follows (`*` in `x * y`, `⨆` in `⨆x. f x`, `⟨` in `⟨a, b⟩`).

**Selection.** Every string is accepted; nothing in `only` refuses the call. An entry selects
each listed symbol whose first delimiter occurs in it, and each listed short name that occurs in
it as a whole identifier. An entry is converted with `IsaTerm` as every agent text, so `𝟭` and
`\<one>` are one.

- "Occurs": the entry and the name are both cut into identifiers, numerals and single other
  symbols, blanks dropped, and the name's pieces must appear as a contiguous run. `carriers`
  does not select `carrier`; `70` does not select a symbol `0`.
- The first delimiter is in every way of writing the symbol in a term. All delimiters would
  refuse `⨆` alone; any delimiter would let `.` select every binder.
- `Syntax.tokenize` is not used: it raises `Inner lexical error` on a symbol it does not know
  (`x ⊗ y`), and takes `‹*›` and `monoid.carrier` as one token each. The cutting takes
  identifiers with `Symbol_Pos.scan_ident`, numerals with `scan_nat`, and any other symbol
  alone, so it accepts any text.

| Entry | Selects |
| --- | --- |
| `*`, `a * b`, `_ * _`, `(*)`, `‹*›`, `infixl ‹*› 70`, `x *⇘G⇙ y`, `f (x * y) = f x * f y` | the symbol `*` |
| `𝟭`, `\<one>`, `‹𝟭›` | the symbol `𝟭` |
| `carrier`, `carrier⇘G⇙`, `monoid.carrier` | the short name `carrier` |
| `mult`, `monoid.mult` | the short name `mult`, not the symbol `*` |
| `⨆`, `⨆x. f x`, `binder ‹⨆› 10` | the binder `⨆` |
| `⟨`, `⟨a, b⟩`, `‹⟨_, _⟩›` | the symbol `⟨_, _⟩` |
| `⟩`, `,`, `.`, `[`, `carriers`, `times` | nothing |

Over-selection is harmless: `a ** b` also selects `*`; a copied heading of a general mixfix
template can select a symbol such as `/` through its layout characters. A template without a
delimiter cannot be named; none was seen.

**Several items** selected by one entry are all listed (`⊖` selects the infix `⊖` and the
prefix `⊖ _`); each stands under its own heading.

**Order.** `only` filters the full list, whose order stays (§3.3): the answer does not change
with the order, spelling or repetition of the entries. An item selected twice is listed once.

**An entry that selects nothing** does not refuse the call: whether a symbol is the
structure's here is what the tool answers, and it cannot tell that case from a typo. After the
selected items, one line for each such entry, in `only`'s order, echoed as written, an identical
line once (D10). When nothing is selected, the answer is those lines alone; D7's line is
not printed while `only` is non-empty. `concept_rules` too reports a proposition's fault inside
its answer and answers the rest.

**Cases.**
- `only: []` is as if left out, as `additional_structures: []` is, so the property has no
  `minItems`.
- A blank entry `""` selects nothing and gets the line of an unmatched entry.
- An unreadable entry of `additional_structures` refuses the call first, as now (§3.4).
- Without `only` the matching does not run.

**Build.** On the ML side in `TAT_Concept_Syntax.ML`, since the matching needs the scanners and
the keys' slots and filters before printing: the items from `Concept_Notation.notations ctxt
{names = true}` (already in list order); a symbol's first delimiter from
`Concept_Notation.registration`'s template key; `key_lines` for the selected items only.
`Listed` gains the indexes of the unmatched entries, and the callback a fourth argument. On the
Python side: the property, each entry through `IsaTerm` (sent in `ascii`, echoed in `unicode`),
and `layout` appending the lines. With `only` the whole list with short names is computed and
then filtered; the cost is not measured on a large hierarchy.

The Fable agent ran the selection against `Concept_Notation.notations` in the blocks of two
concepts, 51 entries, on another session's `TAT_Std` heap without a build; not through `list`,
`additional_structures` or the tool.

## 4. Guidance

The guide (`concept.GUIDE`, mirrored in `docs/node_classes/CONCEPT.md` §10) ends its section
`#### Concept-parameterized syntax` with `Call `concept_syntax` to check how operators are
resolved at a location.` (D12; TAT 9bc221d). On Claude Code
the model reads a tool's name alone until it loads the tool (QUERY_TOOLS_PLAN.md F3), so the
description alone may not bring an agent to it.

## 5. Other sessions

- **"TAT framework"**: the tool registration and the reading at a location are in code
  (TAT dcfcb26, c9ba0b2). `Tool_Body` returns a `Coroutine`, and PLUGIN_SYSTEM.md quotes D2's
  sentence (TAT 0154fbb).
- **"ConceptContext"**: its notice shares `lines` and `unicode_text` (§3.5) and keys its syntax
  lines `Forest.item_key("concept_syntax", text)` (§3.3; TAT ef97069, ee0e73a, which cites
  CONCEPT_SYNTAX.md §3).
- **"TAT concept"**: the guide stays stricter than `use_syntax`'s priority on purpose (the
  owner, 2026-12-23, relayed by it): its "you must write the subscript explicitly" is no
  contradiction to report.
- **Concept D**: nothing. Its function is exported (F1). Its output change in
  `contrib/concept` 5e3168c (open types in a structure written out) leaves the 24 cases of §3.6
  unchanged, run on its heap without a build (2026-12-20).

## 6. Open

Nothing.

## 7. Facts the design rests on

- **F1. Concept D's list** (`contrib/concept`, concept_notation.ML as of ce27b71, read, and run
  in the probe of F8). Exported: `notations: Proof.context -> {names: bool} -> (string *
  candidate list) list`; `key_lines`; `notation_lines: Proof.context -> {names: bool} -> string
  list`; `notations_text`, which answers concept D's two sentences where there is nothing to
  list and is what the command `print_concept_notations` prints.
  - The list depends on the context alone: the block's structure, the marks in the context, the
    notation tables. It looks at no fact and never asks whether the context is visible.
  - A line's term is `Pretty.unformatted_string_of (Syntax.pretty_term …)`; the alignment counts
    the visible symbols (`width`).
- **F2. How a premise with a mark is read** (the concept's Isabelle tree 098c10b, src/Pure/Isar;
  TAT 2daa2ec; read).
  - `TAT_Theorem.premise (name, prop, is_structure)` makes the element `Theorem` gives the
    `lemma` command for a premise: for the second form the proposition's input carries the
    structure mark (`Syntax.add_structure_mark`), as `(structure)` after it does. The
    proposition is `Structure_Premise.proposition()` of `std/statement.py`, the concept's
    predicate, the type constructor written last in `concept`, of the structure held to that
    type.
  - `Expression.read_statement elems stmt ctxt` is what `Specification.theorem` reads a lemma's
    statement by: it reads the elements in order, activates each, and returns the context with
    the statement's marks appended to those of the current block (`Proof_Context.add_marks`).
  - Activating `Element.Assumes` runs `Proof_Context.augment` on each proposition, which is
    `Variable.add_fixes_implicit` and `Variable.declare_term` (element.ML, `init`;
    proof_context.ML).
  - Where a mark takes effect, concept D's hook (its 9.1; `Proof_Context.New_Marks`,
    `contrib/concept` 5e3168c) prints the list by itself in interactive use (its 8.7), in a
    visible context only. ML code that reads marks on trial makes the context invisible first.
    Reading an entry in a visible context was seen to print the list, and the tool to print
    nothing.
  - `Element.Structures`, Pure's statement element for a mark without an assumption, is not
    used: its type changed on 2026-12-18 (098c10b), and it reads a mark by a path of its own
    (the concept from the written type), which accepts a type synonym that a lemma's premise
    does not.
- **F3. Where an implicit structure comes from in TAT** (CONCEPT_NODE_PLAN.md D22, D26, §12). An
  agent writes no mark. A bare symbol gets its structure from the block of the `concept` node it
  stands in, and from a statement's premises of the form `{structure, concept}`, which TAT writes
  as `assumes "group (G :: 'a group)" (structure)`. A lemma's `for_any` is fixed before its
  premises are read, and a free name it does not declare is refused.
- **F4. The guide's section** (`isabelle_theory_agent/std/concept.py`, `GUIDE`, every agent's
  from its first request). Its words: "The operators and components of a concept take the
  structure they belong to as a subscript"; "You can leave the subscript out by declaring
  *implicit structures*"; "An operator without a subscript is resolved by the types of its
  operands"; in a `concept` node's block "`𝒮` is an implicit structure". "implicit structure"
  stands three times in the texts an agent is given, "concept structure" nowhere; the schema says
  "a structure of a concept".
- **F5. Two words an agent already reads.** "symbol" in TAT's schema (`std/common.py`, `Mixfix`)
  is the field of an infix or a binder, `{"form": "infixl", "symbol": "*", "priority": 70}`.
  "short name" stands in concept D's approved errors (`… takes over the parsing of the short
  name "inv"`).
- **F6. The booleans of the existing tools** (`tools/*.jsonc`): `evaluate` of `edit` and `move`,
  required, `Whether to evaluate … right away.`; `ignore_error` and `auto_construct`, optional,
  their descriptions ending `Default: false.` The grammar has no `default`.
- **F7. The standard plugin.** `TAT_Std` imports `Concept.Concept`. `TAT_Isabelle_Std.thy`
  loads `TAT_Theorem.ML` before the tools that use it. A plugin's refusal with a sentence of
  its own derives from `InvalidField` and overrides `_cause` (`inductive.Rules_Begin_Differently`,
  `concept.Nothing_To_Extend`).
- **F8. The first probe** (2026-12-18; a subagent's, its outputs spot-checked by this session;
  `isabelle console -n -l Concept` of the concept's tree, on a heap whose sources equalled
  `contrib/concept` 2368d68 and a tree before 098c10b; `ai-artifacts/probes/concept_syntax/`,
  never committed). It read an entry through `Element.Structures`, which is no longer the
  design's way; what it shows of the rest, with the concepts `monoid`, `group`, `comm_group` and
  `ring` (`add: 'a comm_group`):
  - A lemma `assumes "group (G :: 'a group)" (structure) and "group (H :: 'b group)"
    (structure)` reads `f (x * y) = f x * f y`, `f :: 'a ⇒ 'b`, as `f (monoid.mult G x y) =
    monoid.mult H (f x) (f y)`; with both at `'a group`, `x * y` is the first's.
  - A list made in a context where `G` is fixed prints `monoid.mult G`; where it is neither
    fixed nor declared, the same term prints with its view, `monoid.mult (group.monoid G)`.
  - With the first entry `R :: 'a ring` read and `R` fixed, a later bare `add` at `'a
    comm_group` is still read as `ring.add R`; a name fixed before it is read is a variable.
  - In `group`'s block an entry's lines come before `𝒮`'s, and an entry at `𝒮`'s type alone is
    listed for their common symbols.
  - `Expression.read_declaration` with `Proof_Context.merge_marks` (what `context fixes G
    structure … begin` does) lists entries read one by one in the reverse of their order, so it
    is not the tool's way either.
  - Every failure was an `ERROR`; an unknown type name gave `Undefined type name: "grp"` /
    `Failed to parse type`.
  - A line carries YXML markup under the print mode of PIDE and none in the console's;
    `Protocol_Message.clean_output` gives the plain line and the arrows stay aligned.
  - With `{names = true}` the short names follow the symbols in alphabetical order, `carrier`,
    `inv` (its last line Isabelle's `Hilbert_Choice.inv`), `mult`, `one`.
  - The ML toplevel of the console does not see the session's structures: a probe of the
    package's functions runs in a theory's `ML` commands.
- **F9. The second probe, with one statement per entry** (2026-12-18 16:00 UTC; the same subagent and
  directory, outputs `concept_syntax_assumes.*`, spot-checked by this session; a `Concept` heap
  whose recorded sources equal `contrib/concept` 5e18241, on Pure and HOL of the tree at
  098c10b). An entry is `Expression.read_statement [Element.Assumes [premise prop]]
  (Element.Shows [])`, `premise` a copy of `TAT_Theorem.premise` for the second form, folded
  from `Context_Position.set_visible false (Toplevel.context_of st)`.
  - It succeeds at the level of a theory, which is no local theory. `group (G :: 'a group)`
    leaves `G` fixed at `'a group` and the assumption `group G`, and the list prints
    `monoid.mult G` and `monoid.one G` with nothing else declared.
  - `G :: 'a group` then `H :: 'b group`: the seven lines of §3.3's example, in that order. Both
    at `'a group`: the first alone. One entry twice: one source, the same list.
  - `ring (R :: 'a ring)` then `comm_group (add :: 'a comm_group)`: `R` is fixed, `add` is not,
    and the second mark is `comm_group (ring.add R)`. The compound `comm_group (ring.add R :: 'a
    comm_group)` alone lists `monoid.mult (ring.add R)`.
  - In `group`'s block: `H :: 'b group` lists `H`'s lines before `𝒮`'s; `G :: 'a group` lists
    `G`'s alone; `monoid (M :: 'b monoid)`, whose predicate is also a short name there, is read
    as the concept fact of `M` and lists `M`'s lines before `𝒮`'s.
  - Against `Element.Structures` on one heap, every list has the same lines in the same order;
    the only difference is that a structure's view (`group.monoid G`) is no longer printed.
  - The lemmas of F8 read as before on these trees, and agree with the lists.
  - With and without `set_visible false` the lists are equal and nothing is printed.
  - The failures, through `Exn.result` and `Runtime.exn_messages`: `Undefined type name: "grp"`,
    one line, raised as `EXCEPTIONS` and not as `ERROR`; `The marked term "list (G::'a list)"
    must be a concept fact`; `Inner syntax error` / `at "…"` / `Failed to parse prop`; the type
    clash of a structure fixed at another type; a later entry failing after one that reads.
  - With `type_synonym 'a grp2 = "'a group"`: `grp2 (G :: 'a grp2)` gives `The marked term
    "grp2 (G::'a grp2)" must be a concept fact`; `group (G :: 'a grp2)` reads as `G :: 'a group`.
  - With `{names = true}` and `G :: 'a group`: after the symbols `carrier`, `inv` (its last line
    `Hilbert_Choice.inv`), `mult`, `one`, each term on `G`.
