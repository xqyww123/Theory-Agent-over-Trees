# `concept_rules`, and the tools that ask Isabelle about a location: design

Status: designed with the owner; rev 11, 2026-12-19.
Reviewed three times on 2026-12-13 (ai-artifacts/review/concept_rules_design_2026-12-13/, never
committed): rev 2 whole, where no ruling of §2 was found broken and whose findings are answered in
D15 to D17, §3.2, §3.3, §3.5, §3.6, §6, F5, F6 and F12; then D15 and D17 at rev 3, whose findings are
answered in the callback's steps of §3.5, in §3.6 and in F12; then those answers at rev 4, where no
concern was raised. The third judge: the design is ready to be implemented once the four things of
§3.8 exist, and no further review of it is required.
Not seen by that review: `location` last in the schema and the body's names, both following the
framework's plan (O4), F3's limits, the wording of D19, and what §3.2 and §6 say of the package's
functions as they were written.
Written ahead (D18) and committed in TAT 08f4477 on the owner's word of 2026-12-14
(「批准提交」): `docs/CONCEPT_RULES.md`, `isabelle_theory_agent/std/concept_rules.py` (what the tool
is registered with, the answer's types, the layout; the plugin does not import it),
`test/test_concept_rules.py` (17 cases without Isabelle). These three files were reviewed on
2026-12-13 (ai-artifacts/review/concept_rules_code_2026-12-13/, never committed): every
agent-visible text found as approved; six concerns, all fixed, none the owner's; no re-review
required.
The callback `Isabelle_Std/ML/TAT_Concept_Rules.ML` is loaded by
`TAT_Isabelle_Std.thy`; the printer of a rule is `TAT_Theorem.rule_texts` (TAT 64c726b), written by
the session "TAT attribute" at this session's request. Reviewed on 2026-12-18 with its test and the
documents (ai-artifacts/review/concept_rules_callback_2026-12-18/, never committed): seven concerns,
all fixed, none the owner's; no re-review required. Its test, `test_the_callback_answers_the_table`
(§3.6), and the 17 cases without Isabelle pass on cslh19 (D20) in the copy `/var/tmp/tat_query`, on
`contrib/concept` 4be24ce and its Isabelle tree 098c10b (2026-12-19); TAT's whole suite passed there
with the callback loaded on the trees of 2026-12-18 (1141 passed, 1 skipped for want of LaTeX).
What comes next: the body and the tests through the tool, which wait for the framework's code
(§3.8); then their code review (D14).
Maintained by the session "TAT query", a fork of the session "TAT attribute" made on 2026-12-11.

Marks. **Decided**: the owner's ruling, with their words and the time (UTC, read in the transcript,
queued messages included). **This session's**: a decision of the design made under the owner's
delegation of 2026-12-09 (「不需要跟我讨论的话我交给你自决，否则请一条一条讲」) and reported to them.
**Open**: waits for the owner or for another session. A text for the agent is written only after the
owner approved it.

## 1. What it is

`concept_rules` is a tool of TAT: the agent names a place in a theory and one or more propositions,
and for each proposition TAT lists the concept rules that Isabelle would use on it,
the backward rules that apply to it as a goal and the forward rules that act on it as a fact. An agent
asks before it marks a lemma `concept_rule` (ATTRIBUTE_PLAN.md), to see what is there, and when a
proof construction fails on a concept fact, to see by which rules Isabelle could have it.

It is one of three tools that ask Isabelle about the state at a place in a theory. They name the place
in one way (D5, D6) and share what §5 asks of the framework.

| Tool | Answers | Designed in |
| --- | --- | --- |
| `query` | a semantic search over what is visible there, with the lookup of an entity by its exact name | `contrib/Semantic_Embedding/ai-artifacts/CONCEPT_SEARCH_PLAN.md` §8, the session "semantic concept" |
| `concept_rules` | the concept rules that apply to a proposition | this document, §3 |
| the notation table | what each concept notation stands for there | another session, to be named by the owner (§4) |

## 2. Decided

- **D1. The search is a tool of its own, with the lookup by exact name in it; it is not this plan's.**
  - 2026-12-11 08:04:24: 「AoA 的 query 走的就是 semantic search 这个我会之后交给别的 agent 去做，我们此处就聚焦
    讨论 TAT 的 query」.
  - 2026-12-12 14:18:47: 「至少我们需要有 semantic search engine 的接口，这会是一个单独的工具；可以类似 AoA 把
    “按名字查”集成进去」.
  - The owner's rulings in the session "semantic concept", as that session relayed them on 2026-12-12:
    it designs TAT's `query` (「对，TAT 的 query 工具也由你设计」); the location is required and must be
    evaluated, with a flag (「TAT 的检索要给 location，只能在已经 evaluated 的地方，否则报错。但也可以在 tool
    schema 中给一个 bool flag 表示"自动 evaluate" 到那里」); nothing from a theory the location does not
    import (「TAT 的检索不要搜那个位置尚未 import 的 theory」).
- **D2. A tool prints the concept notations of a location; it is another session's.** 2026-12-12
  14:18:47: 「除此外，我们还需要查询一个上下文（某个 node 的）的语法（concept notations 分别解析为什么）」;
  2026-12-13 09:15:22: 「notation table 我会交给另一个 agent 去做」. What this session leaves for it: §4.
- **D3. The first version has no function that reads a term back.** 2026-12-12 14:23:50: 「赞同第一版
  不做」. What an agent has in its place: the echo of a `lemma` node after it is read, which the owner
  asked for on 2026-11-22 (`MLML/ai-artifacts/CONCEPT_TAT_NOTES.md` item 15) and nobody has designed;
  and the notation table.
- **D4. `concept_rules` is a tool of its own, under that name.** 2026-12-12 15:32:19: 「批准 工具名
  concept_rules」.
- **D5. The place is `move`'s `location` object, reused.** 2026-12-12 15:29:40: 「赞同 location 重用」.
  - On the wire: `{"position": "before" | "after" | "into", "node_id": …}` with `move`'s two inner
    descriptions as they stand (TOOL_SCHEMAS.md §2). Only the object's own description is each tool's.
  - It stands for the state a node placed there would be evaluated from: `before N`, the state `N` is
    read in; `after N`, the state after `N`, for a block after its `end`; `into C`, the state inside
    `C`'s block after its last child (F1).
  - In the code the keys and the two sentences exist once, taken at start by `move` and by these
    tools, whose object has one property more (D6) (this session's; the framework's to build, §5).
- **D6. The `location` of the three tools carries a required boolean `evaluate`; `move`'s does not.**
  A location whose state is not written is refused when it is false; when it is true the call first
  evaluates up to the location and no further.
  - Ruled in the session "semantic concept" on 2026-12-13, as it relayed. 08:47, the owner's proposal:
    「我建议是在 the location structure 中加入一个 evaluation: bool, with description: "automatically
    evaluate to the location, if not evaluated"」. 08:50, the final text, after that session proposed
    the name `evaluate`, the word of `edit` and `move`: 「Whether to evaluate up to the location if it
    is not evaluated yet」「末尾没有句号」「没有 default，为必要值」.
  - For `concept_rules`, 08:52:15 in this session: 「要，刚刚我跟 semantic concept agent 已经定下来了」.
  - The refusal, 09:15:22, to this session's draft that named the flag: 「建议直接 “The location is not
    evaluated yet.”」.
- **D7. A proposition is written as Isabelle reads it; `_` and `?x` make a pattern.** 2026-12-12
  15:29:40, the description: 「An Isabelle proposition. Use `_` or `?variable` for patterns」. So a name
  without `?` stands for itself: `group G` asks about one structure of which nothing is known, `group
  ?G` about every structure. What a pattern lists: §3.2.
- **D8. A call takes several propositions and answers each in a section of its own.** 2026-12-12
  15:32:19: 「要允许多个命题，分别打印，但不重复 propositions 除非是无名」. The line that opens a section,
  2026-12-13 07:53:02: 「建议改为“proposition: <the expression>” 这样就不需要反引号了」.
- **D9. Which rules: each rule is found where it acts, and the package judges.**
  - The owner's definition, 2026-12-10 11:02:20 (ATTRIBUTE_PLAN.md D14): 「查询绑定在一个 proposition
    pattern 上的有哪些 concept_intro rules (显示为后向作用的 rules) 与 concept extraction rules（显示为前向
    作用的 rules）」.
  - A forward rule is not looked up by its conclusion. 2026-12-13 07:53:02: 「我以为用户的意图主要是“查这个
    proposition 会提取出什么”，是顺着规则作用的方向来的」. Isabelle's `find_theorems` does the same (F7).
  - The activation list of a concept counts as forward rules. 2026-12-13 07:53:02: 「激活列表也应该算前向
    规则对吗」; the owner's words of 2026-12-01 06:57:10 in the concept plans: 「激活列表就是"定义给出的那些
    向前规则，预先算到头的结果"」 (F6).
  - The design counts, not today's code. 2026-12-13 08:52:15: 「按设计上的来，别看今天的」. So a
    forward-use rule, whose first premise is a concept fact (`group (prod G H) ⟹ group G`), is a
    forward rule here, though the package does not take one yet (F6).
  - The package judges whether a rule applies; TAT compares nothing. 2026-12-13 09:15:22: 「赞同你的
    建议」, of this session's proposal that the tool ask the package which rules it would use on the
    proposition as a goal and which act on it as a fact. So a rule concluding `comm_group X` is listed
    for the goal `group X`, `comm_group` entailing `group` on one structure (F6).
- **D10. What is printed.** 2026-12-12 15:30:56: 「批准上面的输出文案」, of the two headers, the form of a
  rule's line, the line counting the rest and the answer with no rule (§3.3).
  - 「输出上限到 40 条，已经显示过的跟 AoA 一样，只显示 name 不重复显示」「这里的“显示过”的有效期在 compact 前」.
  - A rule with a name that was shown is listed by its name alone; a rule without a name is always
    printed in full, in a later section and in a later call alike (15:34:33: 「1. 对」). This replaces
    「没有 name 的就直接不说了」 of 15:30:56.
  - Which rules have a name is D16. The owner was told on 2026-12-13 that rules without one are not
    few, the package's own among them, and did not change the rule.
  - The line of names, `shown earlier: center_comm, quot_comm`: 15:34:33 「可以」.
- **D11. The refusals.** 2026-12-12 15:32:19: 「批准」, of four sentences; one of them, for a state not
  written, was replaced on 2026-12-13 (D6). The sentences: §3.4.
- **D12. Two descriptions.** The object `location` in `concept_rules`, 15:34:33 「可以」:
  `The position at which the rules are looked up.` The tool's: `List the concept rules that apply to a
  proposition.` (D19); the owner refused a rewording for several propositions (15:34:33:
  「纯粹多余，the agent 自己看到了输出就明白了」), and this session keeps the sentence and told them so.
- **D13. The framework's part goes to the session "TAT framework".** 2026-12-13 08:52:15: 「交给 TAT
  framework agent 吧」. What it is: §5.
- **D14. The order of work.** 2026-12-13 09:15:22: 「先把 concept_rules 的设计文档写了，进行评审，然后开工，
  然后代码评审」; and, of the request to the session concept B1 for the package's function (§6):
  「可以」.
- **D15. A proposition with premises is answered as a rule, under a warning.** The review found that
  such a proposition (`group G ⟹ group (center G)`, as `recall`, the guide and this tool print a rule)
  drew `No concept rule applies.` without a reason.
  - 2026-12-13 09:55:58: 「我建议是 warning + 把它当作一个子目标来读」.
  - Backward rules are looked up for its conclusion, forward rules for its first premise alone; the
    other premises are not asked about. 10:55:18, to that question: 「1. 是」.
  - The warning, 10:55:18: 「建议 “You should provide a proposition but provided a rule”」; with nothing
    added on how it was read, 11:40:59: 「我觉得不需要补，agents 应该一看就明白？」. Its final period is
    this session's, as the other lines of an answer end.
- **D16. A rule's name is the name the package recorded when the rule was registered.** Ruled in the
  session concept B1, relayed on 2026-12-13 09:37:45: 「同意，记名字」, of what that session put to the
  owner:
  - an entry of the intro table records the name of the fact declared with it, empty where there is
    none; nothing is looked up by a statement at use;
  - the items of an activation list that the concept's own rule states get that rule's name
    (`C.<parent>`, `C.q`, `C.a`, `C.item_rules(i)`), the other items none;
  - what the package makes stays without a name: completions, strengthened rules, facts taken apart,
    what an activation stores, the copies of an import.
  - The entries a concept's declaration registers, its view rules and its items, record the name of
    the declared fact that states them (`C.<parent>`, `C.q`, `C.q.concept`, `C.a`, `C.item_rules(i)`),
    the same backward and forward. Decided in the session concept B1 on 2026-12-18 by a Fable agent
    under the owner's standing order (MLML `ai-artifacts/concept_entry_names_2026-12-18/decision.md`),
    where the owner's 「条目不存名字」 (2026-11-26) and 「同意，记名字」 differed. Nameless stay the
    companion strengthening puts in an item rule's place, the base `concept u`, completions,
    simplified shapes, what is taken apart, what an activation stores, the copies of an import.
- **D17. A rule is printed so that it reads back as the rule.** A variable of a rule whose name the
  location already uses is renamed. 2026-12-13 10:55:18: 「3. 好」, of this session's question after the
  review found that a rule printed in a concept's block as a statement about the block's own
  structure.
  - The renamed variable is spelt as Isabelle spells it: a prime after a name that ends in a symbol,
    so a rule's `?𝒮` prints as `𝒮'` in a block, and a letter after any other name, so `?G` prints as
    `Ga` where `G` is fixed (F12). 2026-12-13 15:17:06: 「改名后的变量印成 𝒮'，可以」, of this
    session's correction of the `𝒮a` its question had shown.
- **D18. What is written before the four things of §3.8 exist.** 2026-12-13 15:17:06: 「现在可以先写
  不依赖别人的三样」: the specification `docs/CONCEPT_RULES.md`; the schema and the layout; their tests
  without Isabelle. The module is one the plugin does not load yet.
- **D19. The tool's texts say "concept rule", as the mark `concept_rule` does.** 2026-12-14 10:05:39:
  「可以」, of this session's proposal after the mark was renamed (ATTRIBUTE_PLAN.md D21): the
  description `List the concept rules that apply to a proposition.` and the line
  `No concept rule applies.`
- **D20. Isabelle runs on cslh19, where this session may build anything.** 2026-12-17 11:02:14:
  「建议在 cslh19 上跑／授权你在 cslh19 上进行任意的构建」. The rule against `-c` and `-f` stands.

## 3. `concept_rules`

### 3.1 The schema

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

The item's description ends with a period, this session's, told to the owner on 2026-12-12 at
15:30:53 (D7); `evaluate`'s ends without one, as the owner wrote it (D6). The array has no description
of its own. An empty array is refused by the shared sentence
``The argument `propositions` must not be empty.`` The tool is not advertised read-only: with
`evaluate` it evaluates nodes (F2).

`location` stands last among the properties and in `required`: the framework adds it there for
every tool that reads at a location (QUERY_FRAMEWORK_PLAN.md §2.1). The order is this session's,
taken from that rule; the owner ruled on the descriptions, not on the order.

A call:

```json
{ "propositions": ["comm_group (center G)"],
  "location": { "position": "into", "node_id": "theory_Group.concept_group", "evaluate": false } }
```

### 3.2 Which rules a proposition lists (D7, D9, D15)

- A proposition is read in the context of the location, as a pattern: `?x` and `_` stand for any
  term, every other name for what it denotes there, a variable the context does not fix for itself.
  A concept notation is read as a statement at that place reads it.
- A proposition without premises is one statement, and the package is asked two things about it: the
  backward rules it would use on it as a goal, and the forward rules that act on it as a fact, the
  items of a concept's activation list among them.
- A proposition with premises (Pure's `⟹`) is read as a rule (D15): the backward rules are asked for
  its conclusion, the forward rules for its first premise, and its answer opens with the warning. A
  `⋀` in front is taken off, with or without premises, and the variables it binds are names fixed for
  that proposition. HOL's `⟶` and `∀` are part of a statement and are not opened.
- What a pattern lists (this session's; decided on 2026-12-13 09:23:48 with the session concept B1
  and reported to the owner at 09:24:02): a rule is listed when the package would use it on some
  instance of the pattern. The rule's own variables and the pattern's `?x`, `_` and the types the text
  leaves open may all be given values; every other name stays as it is. For a proposition without
  `?x` and `_` the backward list is what the package's search tries on that goal (D9), then the
  entailments that a user registered by which the search gets the goal's concept. So `group G`
  lists a rule concluding `group X` and not one concluding `group (center H)`; `group ?G` lists both.
- The head of a statement that is asked about must be a constant. A misspelt predicate would be a
  variable, fit nothing and answer `No concept rule applies.` without a reason; a pattern variable
  at the head would fit every rule.
- A rule is a theorem a user declared or the package made, registered in the theory. What a block
  holds because a fact was activated or taken apart there, its own assumption `group 𝒮` among it, is
  a fact at hand and is not listed (this session's, as ATTRIBUTE_PLAN.md D14 counts "a rule used"). A
  rule that an earlier node of a block declared is listed at a later place of that block, except in the
  block of a locale or a class, where the rule takes no effect (§6).
- A forward rule is never found by its conclusion. An extraction rule is found by its first premise.
  A rule that concludes a concept fact about a bare variable is found under the concept the package
  files it under at its registration: mostly the concept of its first top-level concept premise on the
  variable itself that is not of the predicate `concept` (one of `concept` only where every premise on
  the variable is), which a fact of that concept or of a concept below it meets. So `p_group G` lists
  `finite ?G ⟹ p_group ?G ⟹ nilpotent ?G`. The other cases, among them a rule whose concept premises
  are all on parts of the variable, filed under the concept that owns the variable's type and met by
  none of its premises: MLML `ai-artifacts/CONCEPT_DESIGN_B_REASONING.md` 31.3. Every rule is printed
  as it was declared, so that a name has one statement in both lists and can stand for it alone later
  (D10). The session concept B1 checked these sentences against its code on 2026-12-18.
- The items of an activation list are all listed. Of the other forward rules, one that concludes, of
  the fact's own structure (views of major parents aside), the fact's concept or one of its ancestors
  is not listed, the package never using it there; one that the package can withhold on its way, for
  a loop, its limit or a fact it has already, is listed.
- A relation's rules (transitivity, reflexivity, congruence, entailment between relations) are not in
  it: the owner's request names the rules of concepts alone.

### 3.3 The answer

A successful call answers the sections alone: no `Done` line and no quickview, as `recall`. After a
call that evaluated, the framework's trailer follows them (§5). Each example below has rules of its
own, invented to show the layout.

One proposition, `comm_group (center G)`:

```
Backward rule:
  center_comm: group G ⟹ comm_group (center G)
```

Two propositions:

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

A proposition with premises, `subgroup H G ⟹ group H`, the rules invented for the layout:

```
You should provide a proposition but provided a rule.
Backward rule:
  comm_group_group: comm_group G ⟹ group G
Forward rule:
  subgroup_carrier: subgroup H G ⟹ carrier H ⊆ carrier G
```

- With several propositions each section opens with `proposition: ` and the proposition as the agent
  wrote it, and an empty line parts two sections. With one proposition that line is not printed.
  The proposition is written as TAT keeps every authored term, runs of white space one space, in
  the `unicode` spelling (this session's).
- The warning of D15 is the section's next line, printed where the proposition has a premise.
- A section has up to two groups, `Backward rule:` or `Backward rules:`, then `Forward rule:` or
  `Forward rules:`, the number computed from the rules of the group that apply. A group without a rule
  is not printed. A section without a rule is the line `No concept rule applies.`, after the warning
  where there is one.
- A rule's line is `name: statement`, or the statement alone for a rule without a name (D16), indented
  by two spaces. The name is written as Isabelle writes that fact's name at the location.
- The statement is printed in the context of the location, its variables without `?`, as a lemma's
  statement is written, and so that it reads back as the rule (D17): a variable whose name the
  location already uses is renamed. At the level of a theory `center_comm` prints as above; in a
  concept's block a rule's `?𝒮` prints as `𝒮'`. What a rule prints as depends on the rule and the
  location alone, not on the proposition asked. The refusals of the duplicate check print a rule by
  the same function (ATTRIBUTE_PLAN.md O10).
- The rules of a group come in the order the package uses them. Of each group the first 40 are
  taken. Those not yet shown to this agent are printed in full; those shown and named are listed in
  one line, `shown earlier: center_comm, quot_comm`; a rule without a name is printed in full every
  time. The rest is counted in a last line, `and 12 more`. A group's lines come in that order.
- A rule is shown once this tool has printed it in full to this agent, until that agent's context is
  replaced: the lifetime of the seen set (F4). A rule whose printed statement changed is not shown.
  Within one call the propositions are answered in their order, so a later section abridges what an
  earlier one printed.

### 3.4 Refusals

A fault of the call refuses the whole call, which then renders the cause alone, as every tool does. A
fault of one proposition is printed in that proposition's section, and the others are answered (this
session's; told to the owner on 2026-12-12, who did not object).

The shared forms, unchanged: a malformed call; an id no node bears or several do; `into` a node that
holds no children (RENDER_BASELINES.md §2, `HoldsNoChildren`).

Approved (D6, D11), the first two the whole call's, the last two a proposition's:

- A location outside every theory: `The location must be inside a theory.`
- A state not written, `evaluate` false: `The location is not evaluated yet.`
- A proposition that Isabelle does not read: `The proposition cannot be read here:`, then Isabelle's
  message.
- A head that is no constant: ``The proposition's head `comm_grp` is not a constant here.``, for the
  conclusion or the first premise of a proposition with premises too.

With `evaluate` true, an evaluation that leaves the location's state unwritten is no refusal: the
framework answers, as a successful result, `Evaluation stopped at <id>.` and the trailer, and the tool
gives no answer (§5; QUERY_FRAMEWORK_PLAN.md §1, §2.2).

### 3.5 How it is built

**Where.** The tool is the plugin `Isabelle_Std`'s, with the `Concept` node class: both need a
`TAT_Std` that imports `Concept.Concept` (CONCEPT_NODE_PLAN.md D10), and with it every conversation of
the plugin has the tool.

| File | Holds |
| --- | --- |
| `isabelle_theory_agent/std/concept_rules.py` | the schema, the body, the layout |
| `Isabelle_Std/ML/TAT_Concept_Rules.ML`, loaded by `TAT_Isabelle_Std.thy` | the callback `TAT.Concept_Rules.lookup` |
| `docs/CONCEPT_RULES.md` | the tool's document, as RECALL.md is `recall`'s |

**The body** (Python) is registered with the framework's decorator, which is given the schema
without `location` and the sentence of D12 as the object's description (QUERY_FRAMEWORK_PLAN.md
§2.1). Before the body runs, the framework reads the location (§5 item 2): it resolves, refuses or
evaluates, and gives the body a `Tool_Call` whose `slot` is a state slot of the call's own. The body
holds no rule of its own:

1. It makes one round trip for all the propositions,
   `isabelle_driver.call(call.conversation, "TAT.Concept_Rules.lookup", (call.slot, propositions, 40))`,
   each proposition in its ascii through `IsaTerm`, as a node class sends a term.
2. It lays the answer out (§3.3), reading what was shown through `call.seen` and recording what it
   prints in full through `call.mark_seen`, and returns the text.

**The callback** (ML) takes the state slot through `env.slot_unpacker`, as a node class's does, and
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

Whether a proposition has a premise is told of every proposition that was read, so the layout prints
the warning in one place, above whatever the reading is.

For a proposition, the location's context being that of the slot's state:

1. Read it as a pattern in the location's context: `Syntax.read_prop` under
   `Proof_Context.mode_pattern`, the mode of `Proof_Context.read_term_pattern`, which keeps `?x`,
   makes `_` a variable and leaves a type the text does not fix open. A failure there is
   `Unreadable`, with Isabelle's messages (`Exn.result`, which lets an interrupt through). Isabelle2026
   raises a reading error inside `Par_Exn`, so a handler of `ERROR` alone would miss it (measured).
2. Take a `⋀` in front off with `Variable.focus`, which fixes its variables in a context of this
   proposition's; steps 3 and 4 run in that context. A variable that a `_` became is applied to
   every variable bound above it (F12), the ones just fixed its last arguments: those arguments are
   dropped, so that the `_` stays a pattern variable; a `?x` the agent wrote is left as written. Then
   the goal is the conclusion, and the fact is the first premise where there is one; both are the
   proposition where there is none.
3. A goal or a fact that is not the object logic's judgment of a term (`Object_Logic.is_judgment`),
   such as a premise that is itself a rule, is not asked about, and its group is empty. Of the
   others take the head under the judgment; where one is no `Const`, `No_Constant`, the goal's
   first, the head printed as written, a `_` as `_` (`Term.show_dummy_patterns`, as find_theorems
   prints a pattern).
4. Ask the package (§6) for the backward rules of the goal and the forward rules of the fact, and
   take of each list the first 40 and the count.
5. Print each rule in the location's context, not in step 2's, so that a rule's text depends on the
   rule and the location alone, as the seen set's key needs. Its name is
   `Proof_Context.pretty_thm_name`, which writes a fact's name as it is written at that place, with
   its index (`C.item_rules(2)`), and the empty name as no text. Its statement is that of
   `Variable.import_vars ctxt thm`, the function of the attribute `no_vars`, which makes the rule's
   variables free and renames one only where the context uses its name (F12). Both are made into
   text as `TAT_Theorem.term_text` makes a term. The function that prints a rule is one, of a
   context and a rule as the package gives it (§6: its theorem and its recorded name, which no
   theorem carries, D16), giving its name and its statement; it is shared with the duplicate check
   of ATTRIBUTE_PLAN.md.

**The layout** (Python) is a function from the propositions, the answers and the seen set to the text,
with no Isabelle in it. A named rule's key in the seen set is its line, its name with its printed
statement. The propositions and every text Isabelle gave are `IsaTerm`s (MODULE_STRUCTURE.md §4.3):
`propositions_of` makes the call's propositions, white space normalised, the body sends their
`ascii`, and the layout writes `unicode`.

**Known limits.**
- Where a term of a pattern or of a rule is no higher-order pattern, the package falls back to its
  search's own matching, the pattern's variables fixed (§6); the answer may then miss a rule that an
  instance of the pattern would meet.
- The package also tries a statement in its form, as the definitions of its instances rewrite it. The
  form of a pattern is taken with its variables fixed, so a rule that fits only the form of some
  instance of the pattern may be missed (the session concept B1, 2026-12-15).
- A client does not give the model a result whole past its limit (F3). A section is at most 84 rule
  lines; a call with many propositions and long lists can pass the limit. The tool sets no bound of
  its own on the number of propositions.
- A pattern with a variable in the place of the structure (`group ?G`) reads every key of the
  package's table: a few to some tens of milliseconds on the tables measured (§6). It runs at a call
  of the tool and in no proof.
- The call waits for the forest's lock before it reads the location (§5 item 2), so behind another
  agent's call that holds the lock, a walk with `blocking` checks included, it answers only once that
  call has ended (F5).

### 3.6 Tests

Without Isabelle, on the fake wire of the plugin's tests (`test_session_theory.table`), in
`test/test_concept_rules.py`:

- the description and the schema equal the document's;
- the layout: one proposition and several; each header in the singular and the plural; a group left
  out; `No concept rule applies.`; exactly 40 and more than 40; a rule with and without a name;
- the warning: with rules under it, with none, above a head that is no constant, in a section of
  several, and absent for a proposition without premises;
- the seen set: a named rule abridged in a later section and in a later call; a rule without a name
  printed again; the three kinds of line in their order; a changed statement; another agent's set
  untouched; a compaction clearing it;
- a proposition's fault in its section beside an answered one; each fault of the call rendering the
  cause alone;
- the message of the round trip: the slot, the propositions in ascii, 40.

The callback alone, on a raw process of the base heap `TAT_Std` (this session's, written before the
framework): `test_the_callback_answers_the_table`, a table of 27 propositions covering the cases of the
list below that need no tool call, the answers checked one by one against this design. Of fourteen
mutants of the callback each that changes an answer is caught; two change none (the package's context
in step 4, the context the head is printed in).

With Isabelle (`std_conversation`), on a helper theory `test/TAT_Concept_Rules_Helper.thy` that
declares a few concepts and rules with the package's own attributes, so that the cases do not wait for
the `concept_rule` mark:

- a backward rule by its conclusion, and one through an entailment between two concepts of one type;
- a forward rule by its first premise on a relation fact; the items of an activation list on a concept
  fact; no forward rule listed by its conclusion;
- the pattern: with a rule concluding `comm_group (center H)` in the helper, `comm_group ?G` and
  `comm_group _` list it and `comm_group G` does not;
- in a concept's block: a proposition with `𝒮` and a notation without a subscript; asked about
  `group 𝒮` in `group`'s block, the block's own fact is not listed; a rule declared by an earlier node
  of the block is listed at a later place of it;
- a proposition with premises: the warning, the backward rules of its conclusion and the forward
  rules of its first premise, a rule that only its second premise would meet not listed;
- a `⋀` in front: `⋀G. group G ⟹ comm_group _` gives the warning and lists the helper's rule
  concluding `comm_group (center H)`, as `comm_group _` does; at the level of a theory, one call with
  `comm_group (center G)` and then `⋀G. comm_group (center G)` answers the second with
  `shown earlier: center_comm` and no warning;
- a first premise that is itself a rule, in parentheses with `⋀`: the warning, the backward rules of
  the conclusion, no forward group;
- a proposition Isabelle does not read; a head that is a misspelt name; a head that is `?P`; a rule
  whose first premise has a variable at its head, which answers the warning and then the sentence
  naming that head;
- each `position`; a location outside every theory; a state not written with `evaluate` false, and
  with `evaluate` true;
- printing: at the level of a theory `center_comm: group G ⟹ comm_group (center G)` prints so; in a
  concept's block a rule declared in a block prints with `𝒮'`, and that statement, put into a `lemma`
  node there with `𝒮'` in `for_any`, is read as the rule;
- names: a user's rule prints with its name and a rule the package made without one; in a concept
  with two items its own rule states, each prints with its index (`C.item_rules(1)`), and both,
  shown before, are two different names in the line `shown earlier:`.

### 3.7 Documents

- New: `docs/CONCEPT_RULES.md`, the content of §3.1 to §3.5 of this document as a specification.
- `docs/MODULE_STRUCTURE.md` §1 and §4.5 name the two files, `concept_rules.py` and
  `TAT_Concept_Rules.ML`, the second loaded after `TAT_Theorem.ML`, whose printers it calls.
- The framework's documents that list the tools and speak of reads are the session "TAT framework"'s
  (§5).
- The agent's guide: O2.

### 3.8 Order of work

The owner's order is the design, its review, the code, the code's review (D14). Of the four
requirements below, only the framework's part remains.

| What | Whose | State |
| --- | --- | --- |
| TAT's ML on Isabelle2026: no evaluation and no Isabelle-backed test runs before it | the session "TAT 2026", ISABELLE2026_PORT_PLAN.md | committed (TAT 7db4dea) |
| The `Concept` class's base: `TAT_Std` imports `Concept.Concept` | the session "TAT concept" | committed (TAT 7db4dea) |
| The framework's part (§5) | the session "TAT framework" | waiting for plugin tool registration and reading at a location |
| The package's functions (§6) | the session concept B1 | committed in `contrib/concept` f8d89b2, with the names of D16 in 4be24ce |

Written before the framework (D18 and the status above): the specification, the schema, the layout,
the callback, and their tests. The body and the tests through the tool wait for the framework.

## 4. The notation table (another session's, D2)

What was settled before it left this session, all of it the owner's in the session concept D
(`MLML/ai-artifacts/CONCEPT_D_NOTATION_PLAN.md` 6.4 "打印符号列表", 6.8 P2):

- It prints what the command `print_concept_notations` prints, in the context of the location: for
  each symbol in force, a line for each type it can have there and the term it then stands for, the
  type's own operation last. The command lists symbols; with `!` the names of components,
  definitions and instances too.
- The text comes from one ML function of concept D's, shared with AoA; it was not in
  `contrib/concept` on 2026-12-12 (F8).
- It takes the `location` of D5 and D6 and the framework's part of §5.

What this session saw and did not settle: its name; whether it lists names; its answer where nothing
is in force, concept D's approved line naming a command an agent cannot run; and that the state at a
location has the block's structure and no mark a statement makes for itself, so the table of a
lemma's own statement is not answered by a location.

## 5. What the framework needs (the session "TAT framework", D13)

That session designs it in `ai-artifacts/QUERY_FRAMEWORK_PLAN.md`; `query` waits for the same. §3.5
assumes this much, under whatever names that design gives:

1. **A tool that a plugin registers**: a name, a description, a schema, a body, not read-only.
   `mcp.tools` builds a fixed list of nine, and a plugin registers node classes, compile hooks, imports
   and guidance, no tool (PLUGIN_SYSTEM.md §1). The framework imports nothing of the semantic engine or
   of AoA today.
2. **Reading at a location**, one piece for the three tools, which gives a body a state slot or
   refuses: resolve `location` (`mcp._location`, with its refusals); refuse a location outside every
   theory; take the state (`_state_at`), written or not (`_predecessor_wrote`); where it is not
   written, refuse, or with `evaluate` true evaluate up to the location, the calling agent the starter
   (F1).
   - It holds the forest's lock while it resolves the location, evaluates where asked and copies the
     location's state into a slot of the call's own; then it releases the lock and the body runs on
     that slot. So a body holds the lock for no round trip of its own, one call reads one state
     throughout, and no edit of another agent takes the state away under it (the second review of
     the search plan, 2026-12-13; that plan's §8.2).
   - The slot is deleted when the body returns or raises a `TAT_Error`. On any other exit the
     conversation is ending, the deletion being a round trip, which TAT forbids on a cancellation
     path (MODULE_STRUCTURE.md §4.3); the slot then goes with the conversation's table (the fourth
     review of the search plan, 2026-12-13).
   - An `Evaluation`'s destination is a node with its subtree; none is "up to a position". For
     `before N` the node `N` is not evaluated; before a block's first child, or into an empty block,
     the block's beginning alone runs.
   - What a call prints when it evaluated, with the trailer CONSTRUCT_INTERACTION.md §5 requires of a
     call that ran an evaluation, and when the walk stopped before the location, where it gives no
     answer.
   - `before` and `after` the root are refused as a location outside every theory, before
     `_location`, whose own refusal there speaks of editing.
   - A tool with the flag is not advertised read-only: `read_only` is one value for a tool (F2).
   - The two forms of the `location` object, `move`'s and the reading tools' with `evaluate`, their
     shared keys and sentences written once.
3. **The seen set for what is no node.** A key is a node's identity with a string; the keys under the
   root's identity are the framework's, and only a compaction clears them (PRINT.md §4). A rule and an
   entity of a library have no node.

With them: TOOL_SCHEMAS.md §4 says "a failed call renders the cause alone", and a tool whose items
are separate questions prints an item's fault in its section (§3.4); a body needs a `TAT_Error`'s
sentence as text for that. And the documents: MCP_SPECIFICATION.md §1, §1.1 and §5 and RECALL.md's
opening describe `query` as a search of material TAT did not write and say that a read never
evaluates and takes no lock (MCP_SPECIFICATION.md §5, MODULE_STRUCTURE.md §4.2); MODULE_STRUCTURE.md
§4.6 counts nine tools.

## 6. What is asked of other sessions

- **The concept package** (the session concept B1; asked on 2026-12-13 on the owner's order, D14;
  committed in `contrib/concept` f8d89b2, tested in `tests/Search/Rules_Of_Test.thy`). Two exported
  functions in `Concept_Search`:

  ```sml
  type rule = {thm: thm, name: Thm_Name.T}                     (*the empty name for none*)
  val backward_rules: Proof.context -> term -> rule list       (*of a goal*)
  val forward_rules: Proof.context -> term -> rule list        (*of a fact*)
  ```

  Two functions and not one giving both lists, since D15 asks them of different terms. Neither is
  ever given a term with `⟹` or `⋀`.
  - The term is a pattern: its schematic term and type variables stand for anything, everything else
    for itself. The rule's variables and the pattern's are both instantiated: `Pattern.unify` where
    the terms are higher-order patterns, the search's own matching, the pattern's variables fixed,
    where they are not.
  - Backward, each rule once: the entries at the goal's key in rule order, then the rules about an
    arbitrary structure, then the user-registered entailments on the search's way to the goal's
    concept; then the same for the form of the goal, where it differs. The search and this function
    read the first two through one function, so that the two cannot drift. A pattern with a variable in
    the place of the structure reads every key, key by key in the order of their names; on the tables
    measured, 92 to 577 entries in ten stand-ins and 1510 in a world of 300 instances, a few to some
    tens of milliseconds by that session's estimate. It is not measured on a big theory.
  - Forward: the extraction rules whose first premise the fact fits, the forward-use rules among them,
    in the order of their keys; for a concept fact `C t` the items of `C`'s activation list, those
    with a further premise too, in the list's order; then the rules about an arbitrary structure and
    the user-registered entailments that the fact brings in. Beside the items, which are all given, a
    rule that concludes, of the fact's own structure (views of major parents aside), the fact's
    concept or one of its ancestors is left out, as assumption destruction never uses it.
  - The theory part is read, not what a context holds beside it, so a fact at hand is not given
    (§3.2). What a block declared earlier is in the theory part in the block of a concept, in the
    context of an instance and in a block without a name; in the block of a locale or a class it is
    not.
  - The names are those of D16.
  - Four choices this document had left open were confirmed to that session on 2026-12-15 (this
    session's, following D9, D10 and D16): the entailments in the backward list, all items of the
    activation list, the package's own entries, and each rule as it was registered.
  - The names of the entries a concept's declaration registers (D16's last bullet) are in the package
    since `contrib/concept` 4be24ce: `cgrp.cm` and `mixed.ta` are named in both groups, as the test's
    rows show.
  - It is apart from the two functions the session "TAT attribute" asked for on the same day
    (ATTRIBUTE_PLAN.md O9); each request names the other.
- **"TAT framework"**: §5.
- **"semantic concept"**: it takes `location`, `evaluate` and the refusals of the location from D5,
  D6 and §3.4, and answers a failing item of `queries` as §3.4 does. It was told on 2026-12-13 that a
  rule's statement is printed by `Variable.import_vars` (D17), for its own printing of theorems.
- **"TAT attribute"**: its plan points here for the lookup (its D14, O10). A `recall` of a `lemma`
  prints the marks as the agent wrote them and not what `concept_rule` became (its D18), so this
  tool alone tells the agent which way a marked lemma acts. Which attribute TAT wrote for a lemma is
  recorded on the node (its D19); the lemma is listed as that attribute makes it act. The function
  that prints a rule is shared with its duplicate check and renames by D17; its approved sentences
  stand where the check prints in the context at the lemma's place. It was told on 2026-12-13 that
  the function takes the package's rule record and not a theorem alone (§3.5 step 5), its O10
  saying otherwise; correcting O10 is its own.

## 7. Open

- **O2. The agent's guide does not name the tool** (this session's; reported to the owner on
  2026-12-13). On Claude Code the model reads a tool's name alone until it loads the tool (F3), and
  the section `#### Inference` of the Concept guide (ATTRIBUTE_PLAN.md D13) names no way to see the
  rules. The name says what the tool is for, and a sentence in the guide is paid in every agent's
  context; one is put to the owner if agents in real runs do not find the tool.
- **O4. The framework's part** (§5) is designed in QUERY_FRAMEWORK_PLAN.md (rev 2, reviewed), two
  questions of which are before the owner. This design follows it in three places, which change
  if it does: `location` last among the properties (§3.1); the object's description given at the
  registration; the names of `Tool_Call` in the body (§3.5).
## 8. Facts the design rests on

- **F1. A location in the code** (read 2026-12-12, c2acc54). `mcp._location(forest, position,
  anchor_id)` turns the wire form into a parent and an index; `edit` and `move` share it.
  `NonLeaf_Node._state_at(index)` is "the state before position `index`: the child there, or the state
  after all children when the position is the end"; `_predecessor_wrote(index)` tells whether it is
  written. A failed node copies its input through, so the state after it exists. `edit` and `move`
  evaluate through `mcp._evaluate(forest, destination, agent)`, under the lock the call holds, `checks`
  "quick". A slot of a call's own is made by `Isar_State_Slot.assign` and filled by `copy_to`
  (model.py).
- **F2. A tool's schema and its hint.** The grammar is closed (`plugin._validate_node`): an object with
  `properties`, `required`, `additionalProperties: false`; a string, integer or number, each with
  `enum` or without; a boolean; an array with `items` and `minItems: 1` or without; `description`
  anywhere; no `anyOf`, no `default`; `$ref` to `Construct` alone. A schema cannot say that one
  argument is needed for one use and forbidden for another. `read_only` is one boolean a tool,
  advertised as `readOnlyHint` (`mcp_server.Tool`).
- **F3. What the clients do** (AGENT_CLIENTS_MEASURED.md; TOOL_OUTPUT_LIMITS_PLAN.md). Codex sends
  every tool's whole schema in every request. Claude Code shows the model a tool's name alone until
  the tool is loaded, and gives a name, a description and a schema's strings in their NFKC form. A
  result arrives unchanged on both, up to the limit TAT sets for the client (`mcp_server.py`).
  - Codex cuts a result in its middle past 38,400 estimated tokens, a quarter of its UTF-8 bytes
    each: about 153,000 bytes.
  - Claude Code saves a result past 128,000 UTF-16 units to a file and gives the model its first
    2,000.
- **F4. The seen set** (PRINT.md §4): `Agent.seen`, one set an agent, cleared whole when that agent's
  context is replaced (a compaction, `/clear`, `/resume`).
- **F5. Who holds the forest's lock, and for how long** (mcp.py, `run_edit` to `run_evaluate_to`;
  model.py, `Forest._run`). Every call that holds it holds it to its end: `edit` and `move` across
  their walk, `evaluate_to` across its walk and the wait of `blocking`. A job that outlives a call
  takes no lock and forks its work on the ML side. `recall` takes none. The ML side serves one
  callback at a time (MODULE_STRUCTURE.md §4.3).
- **F6. Rules in the concept package** (`contrib/concept` 38dd0f2, concept_reasoner.ML and
  concept_package.ML; read by an agent of the session concept B2 on 2026-12-13, nothing run:
  `MLML/ai-artifacts/concept_B2_open_items_sweep_2026-12-03/tat_query_answers_2026-12-13.md`; the
  bullets marked "review" read by the judge of this plan's review on the same day).
  - A `[concept_extraction]` rule is keyed by its first premise (`extractions_for`). One whose first
    premise is a concept fact is refused today (`refuse_extraction`). A forward-use rule (向前用规则),
    such as `group (prod ?G ?H) ⟹ group ?G`, is designed under `[concept_extraction]` and not built
    (`MLML/ai-artifacts/CONCEPT_FACT_ENTRY_PLAN.md` 3.5); the owner ordered it on 2026-11-28.
  - Each concept has an activation list, made once at its declaration: items `C ?𝒮 ⟹ …`, which enter
    the table, instantiated, wherever a fact `C G` is activated (`activation_list`). The facts along
    views are items: the parent's (`group ?𝒮 ⟹ monoid (group.monoid ?𝒮)`), a field's, a header
    assumption across views. An item the concept's own rule gives has a named fact of the same
    statement (`C.<parent>`, `C.q`, `C.a`, `C.item_rules(i)`); an item reached through another
    concept's rule has none.
  - A consequence on the same structure is no item and no entry: it is an entailment between
    concepts, applied inside the search's matching (`match_rule`), so an entry of a concept serves a
    goal of every concept it entails.
  - The package matches one way (review): the goal's schematic variables stay fixed in `match_rule`,
    in `extractions_for` and in the index of a key (`Net.match_term`); it unifies nowhere.
  - The backward entries of a goal are read by several functions, none giving all: the entries at the
    goal's key (`candidate_entries_for`), the rules about an arbitrary structure
    (`arbitrary_structure_rules`), each through `match_rule`, again for the form of the goal. These
    readers join the theory's entries with the context's (`entries_at`), where a block's assumed fact
    and what an activation or a taking apart stored from it are filed (review). A goal whose
    structure term has a variable at its head finds nothing by key.
  - An entry of the intro table has no name today, and its theorem is the declared rule rebuilt in
    its form, the name hint lost in the rebuilding (review). D16 changes that at the registration.
  - A concept's block fixes the free variable `𝒮`, and a rule of the package or of a lemma stated in
    a block is stored with the schematic `?𝒮` (review; `concept_package.ML`).
  - A statement that is no `Trueprop` of a constant applied to a term is no goal of the search, which
    answers nothing for it (review; `Concept_Search.run`).
  - An item whose item rule is registered is an entry of the intro table too: one statement is a
    forward rule under `ordered_group K` and a backward rule under the goal it concludes.
  - The forward half of the package's design (`CONCEPT_DESIGN_B_REASONING.md` §29 to §31, not built)
    registers some forward-acting rules under a concept, not by their first premise, and looks a
    forward-use rule up through entailments too.
- **F7. Isabelle's own lookup of rules** (Pure/Tools/find_theorems.ML): `find_theorems intro` matches a
  theorem's conclusion against the goal's conclusion; `dest` matches its first premise against the
  goal's premises.
- **F8. The notation list's function.** No `print_concept_notations` and no function printing the list
  was in `contrib/concept` on 2026-12-12 (e1d84eb, searched).
- **F9. How AoA abridges what it showed** (`contrib/Isa-Mini/IsaMini/AoA/retrieval.py`): it takes the
  first `number` results, prints those not shown, names the others in one line, and forgets at a
  compaction (`_reset_view_state`).
- **F10. What runs today** (ATTRIBUTE_PLAN.md, "What the code waits for"): TAT's ML does not load on
  the Isabelle installed, so no evaluation and no Isabelle-backed test runs until the port of
  ISABELLE2026_PORT_PLAN.md; `TAT_Std.thy` imports `Minilang_AoA` alone.
- **F11. How the plugin's halves are written** (read 2026-12-13, c2acc54). An ML half registers a
  callback with `TAT_Framework.register_callback {python_packages = …} (fn env => {name, arg_schema,
  ret_schema, function, on_interrupt, timeout})`, its state slots read by `#slot_unpacker env`
  (`Isabelle_Std/ML/TAT_Record.ML`). A Python half calls it with `isabelle_driver.call(conversation,
  name, args)`, a slot as `state.to_msgpack()`, a term as `IsaTerm(...).ascii`
  (`std/record.py`). The plugin's cases without Isabelle run on a fake table and wire
  (`test/test_record.py`); those with Isabelle take the fixture `std_conversation` (`test/conftest.py`).
  How TAT shows a lemma's statement: one `⋀` a variable and one `⟹` a premise (`std/statement.py`);
  a name the context fixes needs no entry of `for_any` (`TAT_Theorem.ML`, `undeclared`).
- **F12. Isabelle's functions named in §3.5** (Isabelle2026, src/Pure): `Proof_Context.mode_pattern`
  and `read_term_pattern`, whose check makes type variables the context does not fix schematic and a
  dummy a variable (`prepare_patterns`). Read, none of it run.
  - A `_` becomes a variable named `_dummy_` applied to every variable bound above it, a `⋀`'s among
    them (term.ML, `replace_dummy`); the name is how Isabelle itself knows these variables
    (`Term.show_dummy_patterns`). `Variable.focus` puts a fixed free variable in the place of each
    variable a `⋀` in front binds, and a variable applied to a free variable is no higher-order
    pattern (pattern.ML), which is why step 2 drops those arguments.
  - `Object_Logic.is_judgment` tells the object logic's judgment of a term; `drop_judgment` leaves a
    term that is none as it is, so the head of `⋀x. …` would be the constant `Pure.all`.
  - `Variable.import_vars ctxt th` is `import true [th]` under `set_body false`, what the attribute
    `no_vars` does (Isar/attrib.ML). Its new free variables are named by `variant_fixes` against the
    names the context uses: `Name.variant` starts from `Symbol.bump_init`, which writes a prime after
    a name that ends in a symbol and `a` after any other (name.ML; General/symbol.ML). So `?𝒮`
    becomes `𝒮'` where `𝒮` is fixed, and `?G` becomes `Ga` where `G` is.
  - `Proof_Context.pretty_thm_name ctxt (name, i)` chooses the facts of the context or of the theory,
    writes the name as it is written there and appends the index; Isabelle's simplifier trace prints
    a rule's name with it (Tools/simplifier_trace.ML).
