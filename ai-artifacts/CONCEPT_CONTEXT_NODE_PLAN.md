# `ConceptContext`: design

Status: design, rev 2, 2026-12-22. Implementation ordered by the owner (2026-12-22 05:00:27: 「很好 compact 后开工」,
after being told that the review's judge required no re-review once its fixes and the owner's two answers were in).
Reviewed (two-turn adversarial review, `wf_3516599b-108`): the judge's fixes are applied and the two questions
it left for the owner are answered (D10, D11); no re-review required. The owner allowed the fixes to be written
(2026-12-22 04:33:26: 「准许写进计划」).
Implemented and committed, 5f9b673 (2026-12-22). The code review `wf_016cf82d-3ad` and the recheck of 5f9b673
`wf_9abb5216-aab` each found acceptance not met and required no further review; the fixes of both are made, the
recheck's in the commit after 5f9b673. O4, O5 and O7 are committed, 0e7f4b7 (2026-12-23); their review
`wf_5e725d40-3bb` found acceptance met with no re-review, and its fixes are in. The harness case of an instance
target is b9f16f5, O6 ef97069; all pushed. Nothing of §12 is open; the state is in CONCEPT_CONTEXT_NODE_HANDOFF.md.
The owner allowed the decisions of 2026-12-22 to be written (2026-12-22: 「请写」) and the recheck's upkeep of this
plan (2026-12-23 03:42:30: 「好」).
Designed by the session "ConceptContext", a fork of the session that designs `ConceptInstance`, made on
2026-12-20 (the owner: 「接下来我将 fork 你，派一个 agent 专门去做 ConceptContext 的设计」); maintained by
"TAT ConceptInstance" since 2026-12-27.
The owner allowed this plan to be written on 2026-12-22 03:57:39 UTC (「3. 批准」).

Marks.
- **Owner**: the owner's ruling, with their words and the time (UTC, read in the transcript).
- **Fable**: decided by a Fable agent on a neutral brief, 2026-12-22 (the owner's rule of 2026-12-21: what
  neither the owner nor a review's judge decided goes through a Fable agent).
- **Judge**: decided by the review's judge.
- **Framework**: proposed by the session "TAT framework", which puts it to the owner itself.
- **Open**: waits for the owner, another session or a probe (§12).

Every text the agent reads is in §10, approved verbatim unless marked otherwise.

## 1. What it is

`ConceptContext` reopens the context of a concept or a concept instance that already exists, by
`context <target> begin … end`, so that the agent can add declarations to it. It declares nothing itself.
It is a `StdBlock` of the plugin `Isabelle_Std` with a beginning and an ending and no proof obligation.

Inside `context group begin … end` the structure `𝒮 :: 'a group` is fixed and `group 𝒮` assumed, as in
the block a `Concept` node opens. Inside `context group.sub begin … end` the instance's variables are
fixed (`𝒮`, `H`), its structure term `group.sub 𝒮 H` comes before `𝒮` for symbols written without a
subscript, and its local axiom is `sub_axiom`. All of this is the concept package's
(CONCEPT_DESIGN_A_DECLARATION.md §7, CONCEPT_DESIGN_C_INSTANCE.md §11); TAT reopens the named target and
declares nothing of it again.

It is not the general `Context` node (`fixes`, `assumes`, bundles), which stays unspecified (INDEX.md).

The three concept classes (Owner, 2026-12-20 10:18:36: 「赞同」 to the division):
- `Concept` declares a concept and opens its block; it has children.
- `ConceptInstance` defines and proves an instance; it is a leaf, with neither `in` nor `children`.
- `ConceptContext` opens an existing concept's or instance's context; it has children.

Files: `isabelle_theory_agent/std/concept_context.py`, `Isabelle_Std/ML/TAT_Concept_Context.ML`,
`docs/node_classes/CONCEPT_CONTEXT.md`, `test/test_concept_context.py`.

## 2. Decisions

### Owner

- **D1. Targets.** Every name the concept mechanism lets one reopen: a concept, a nested or global
  concept instance, a family member, a family member defining no constant, also from an imported theory
  and under a qualified name. Not a structure term, a locale or a type class.
  (2026-12-21 14:47:21: 「赞同凡是 concept 机制支持重新打开的名字」)
- **D2. Where the node stands.** At theory level, directly or under any number of `Section`s; never inside
  another open concept or instance context.
  (14:47:21: 「赞同 ConceptContext 自己只能放在 theory 层，可以隔着任意层 Section，不能嵌套在另一个已经打开的
  concept 或 instance context 中」)
- **D3. Id component omissible** in both directions. (14:47:21: 「赞同允许输入和输出两个方向都省略」)
- **D4. No authored name.** The id name is derived from the target, with a number only when the same
  target is opened again among the siblings. (15:52:57: 「赞同以 target 为主、数字只管重复」)
- **D5. The notice of an opening** has three parts (14:47:21: 「建议 C + 语法，跟那个语法工具打印的一样。
  但打印新的 agent 在其 context 内尚未看见过的语法。B 的 header 也只在 the agent's context 尚未看到时才打印 /
  但 Implicit structures 始终打印，打印为 “activating the following structures in order:...”」):
  - the header — the target, its fixed variables, its assumption — and, for an instance, its local axiom;
  - the line `activating the following structures in order:` with the block's structures, without
    "implicit" (15:55:43: 「那一行的措辞我倾向于不加 implicit」), in every `ConceptContext` node's notice
    (15:55:43: 「> 始终打印 / 按你建议来」, the suggestion being every node's notice, not every listing);
  - the syntax as `concept_syntax` prints it, symbols only (15:55:43: 「语法列表的范围赞同只列符号」).
- **D6. When the header and the syntax repeat.** Each is one text, shown whole when this agent has not
  seen exactly that text, not shown when it has; any change makes a new text, shown whole.
  (2026-12-22 03:22:50 and 03:33:32: 「赞同有变化就整张重印」) No line announces what was left out: the
  owner rejected a sentence in the guide saying so (03:18:29: 「T7 反对」).
- **D7. A `ConceptInstance` under an instance's context** is refused by the placement check, before the
  leaf runs, with a remedy; under a concept's context it is admitted. (03:22:50: 「赞同 第 6 项：选 (b)」)
- **D8. No guide text.** (03:18:29: 「T7 反对」) `Concept`'s guide keeps saying block (03:18:29: 「5. 别」).
- **D9. The texts of §10**, each with its approval there.
- **D10. The notice writes the structure term as the header does** (2026-12-22 04:33:26: 「赞同 (a')」, after
  04:30:44: 「为何不统一用 `sub⇘𝒮⇙ H` 这种写法？」). The header is the package's own printing, as `print_context`
  shows it; the structures and the axiom line are printed in the header's context, `sub⇘𝒮⇙ H`; the syntax lines
  keep the stock form, `monoid.mult (group.sub 𝒮 H)`, which the listing needs (§7).
- **D11. D3 stands** (04:33:26: 「(a)」), with a cost the owner was told: a theory-level `lemma_closed` beside a
  `lemma_closed` in a context — `closed` and `group.closed` to Isabelle — makes the short id ambiguous, and the
  theory-level node is named by its full id. No id ever resolves to a wrong node.
- **D12. The notice is final** as CONCEPT_CONTEXT.md §6 shows it, probed: a concept target's (2026-12-22 08:09:09:
  「对 concept 的 notice 可以定稿了」), and an instance target's with D14's header (2026-12-22 10:48:46:
  「可以定稿，提交」).
- **D13. The notice prints without the `Notice:` head**, through the framework's messages (2026-12-22 09:58:50:
  「建议 (c) 随机制走，且可设置自定义的 header 或者无 header，相同的 header 会同类项合并」): a message may carry a header
  of the class's own or none, and messages with equal headers are gathered under one. The owner handed the design,
  with W2, to a Fable agent (ai-artifacts/STATUS_MESSAGE_FABLE_DECISION.md, 2026-12-23); the framework built it. The
  notice is three messages with no header (§7).
- **D14. An instance's header shows its type**, as `instance group.sub :: 'a group` (2026-12-22 09:58:08:
  「我认为需要打印出来的，可以让 concept C 去改」). The header is the package's printing, so concept C changes it; TAT
  takes it as before (O8).
- **D15. The header lists the block's term abbreviations** (2026-12-27 10:14:47, in "TAT concept"'s session:
  「"重新打开 concept 时，用 Isabelle 的 print_term_bindings 列出缩写"这个做法可以」), as an `abbrevs` element:
  `abbrevs ?C = "carrier"`, each further one on its line after `and` (2026-12-28 03:05:50: 「abbrevs ?C = "carrier"
  and … 这个写法批准」). The word is the JSON field's and the `concept` command's (02:55:08: 「为何不直接
  abbrevs？」), and `=` is preferred to `≡` (03:05:50). The rest was decided by a Fable agent and agreed to
  (02:55:08: 「基本同意」): every abbreviation the context binds, a parent's and an instance's concept's included,
  without Isabelle's own `?this` and `...`; printed in the block's context; inside the header's text and under
  its key, no fourth message; a target without abbreviations keeps its header (§7).

### Fable

- **F1. Fields:** `kind`, `target`, `children` and nothing else. No `english`: the block declares nothing
  and each child carries its own (as `LiftingContext`, COMMON.md §2). No `opening`: TAT has no bundle
  class, and a context opened with bundles cannot be reinitialised, so `(in …)` commands inside it fail.
  `includes`, `fixes`, `assumes` are not syntax of a named `context`.
- **F2. What the block holds** (§4): both targets the same classes save `ConceptInstance`, since one
  function builds both targets (`Concept_Package`'s `target`).
- **F3. The name** (§5).
- **F4. The beginning** opens the target through the hook Isabelle's `context` asks first (§6).
- **F5. The kind** is recorded on the node, not stored; `cannot_hold` admits while none is recorded (§4).
- **F6. Blank lines** between the notice's messages are the framework's to write (§7).
- **F7. `drop_priority = 2`, `shows_every_field = True`** (§5, §8).
- **F8. A base class `Concept_Block`** taken out of `Concept` (§11).
- **F9. `Inductive`** recognises a `ConceptContext` as it does a `Concept` (§11).
- **F10. Accepted:** no subscript syntax is shown for a constant defined in an instance's context
  (`TAT_Subscript_Syntax.ML:40` unchanged; COMMON.md §4's subscript syntax, used by `Define` and
  `Inductive`, which asks `block_of`). This session maintains that file (the owner, 2026-12-22 05:00:58:
  「你自决，不如就你」), so the gap stands as decided; a `move` onto a sibling with the same component is refused
  with `DuplicateName`, whose remedy speaks of a name the agent does not write.

### Judge

- **J1. The header** is printed by the package's own function, its rendering named, its exact text fixed by a
  probe and re-approved (§7, O1).
- **J2. Settled from sources, no probe:** the hook answers `NONE` on any text (§6); a `LiftingContext` is
  refused in an instance's context too (A 7.10, nested unnamed contexts). O1 keeps what the sources leave open.
- **J3. Children's ids** print as short as the forest allows; the drop priority decides only which component
  stays when one of two can go (§5).
- **J4. The admitted `ConceptInstance` row** needs `ConceptInstance.cannot_stand_under` to admit a
  `ConceptContext` (§4, O5).
- **J5. The blank lines after `begin` and before `end`** are the class's to write (§9).
- **J6. W2's documents** are the framework's (O2).
- **J7. `Concept_Block`** keeps its name and gets a docstring and documents (§11).
- **J8. The syntax lines** come from a function shared with the tool `concept_syntax` (§7, O6).
- **J9. A blank target** gets the unknown-target sentence from `gen`, as a target with no letter does; the
  framework's documents of `gen` are widened (§5, §11).
- **J10. Dismissed:** a separate check of `target`'s shape; the owner chose the one sentence (2026-12-21
  16:17:46: 「“target 写得不像名字” 此时不也可以直接说 “target 不是 concept 也不是 concept instance” 吗？」).

### Framework

- **W1. Taken components.** `gen` derives the name from its `NodeConfig`; the framework adds one method
  answering the components taken among the siblings, the set `_construct_siblings` checks (§5).
- **W2. Messages with seen keys** (§7): a status message may carry a key of the seen set; built with D13.

## 3. The construct

```json
{
  "type": "object",
  "description": "Opens the context of an existing concept or concept instance so you can add declarations to it. In Isabelle code: `context group.sub begin ... end`",
  "properties": {
    "kind": {"const": "concept_context"},
    "target": {"type": "string", "description": "the name of the concept or concept instance. Example: group or group.sub"},
    "children": {"type": "array", "items": {"$ref": "#/$defs/Construct"}, "description": "declarations in the context"}
  },
  "required": ["kind", "target"],
  "additionalProperties": false
}
```

| Field | Type | |
| --- | --- | --- |
| `target` | `IsaTerm`, normalised | authored |
| `name` | `str` | derived at creation (§5), stored |
| `target_is_instance` | `bool \| None` | recorded by the beginning that went through, not stored (§6) |

No field check: a target that names nothing is refused by the beginning (§6), and one from which no name
can be derived by `gen` (§5).

## 4. Placement

- `cannot_stand_under`: the theory and a `Section` admit; any other ancestor answers `Move it out.`.
  A `ConceptContext` under a `Concept` or another `ConceptContext` is so refused.
- `cannot_hold`, at any depth:

| Class | Concept target | Instance target | Answered by |
| --- | --- | --- | --- |
| `Section`, `Text` | admitted | admitted | — |
| `Theorem`, `Define`, `Datatype`, `Record` | admitted | admitted | — |
| `Inductive` | admitted | admitted (O1) | — |
| `ConceptInstance` | admitted | refused, D7's remedy | `ConceptContext.cannot_hold` |
| `Typedef`, `QuotientType`, `LiftingContext`, `LiftDefinition` | refused | refused | `Concept_Block.cannot_hold`, `Move it out.` |
| `Concept` | refused | refused | `Concept.cannot_stand_under` |
| `ConceptContext` | refused | refused | its own `cannot_stand_under` |

- `cannot_hold` asks `super()` first, then refuses a `ConceptInstance` when `target_is_instance` is true;
  with nothing recorded it admits. A child's check runs only after the beginning is `Ready`
  (`model.py:1731-1751`), and an amend or invalidation reruns the beginning first, so that case is not
  reached in a walk; were it reached, the package's own refusal stands behind it
  (`concept_instance.ML:481-482`). `Section`s in between need nothing: the check asks every ancestor.
- PLUGIN_SYSTEM §2 lets `cannot_hold` read what the ancestor's beginning recorded (`Lifting_Closing`
  does so).
- The admitted `ConceptInstance` row also needs `ConceptInstance.cannot_stand_under` to admit a
  `ConceptContext` at any depth and leave the target's kind to `ConceptContext.cannot_hold` (J4, O5): the
  placement check asks both sides for every ancestor (`model.py:699-711`).

## 5. Name and id

- Kind `concept_context`; component `concept_context_<name>`.
- **The name** (F3), computed by `gen`:
  1. the target's `ascii` spelling, so that a symbol contributes its name;
  2. its maximal runs of `[A-Za-z0-9']`, joined by `_` — dots, underscores and symbol brackets separate;
  3. from the first ASCII letter;
  4. if `concept_context_<base>` is among the taken components (W1), the smallest n ≥ 2 with
     `<base>_<n>` free.

| Target | Name |
| --- | --- |
| `group` | `group` |
| `group.sub` | `group_sub` |
| `Group.group.sub` | `Group_group_sub` |
| `group'.sub'` | `group'_sub'` |
| `\<alpha>.sub` | `alpha_sub` |

- The result lies in the name grammar (`is_valid_name`). A target with no ASCII letter, a blank one
  included, yields none; such a text is no Isabelle name, and `gen` refuses it with the unknown-target
  sentence of §10, an `InvalidField` subclass with its own `_cause` (J9).
- Taken components: the parent's children without the node an amend replaces, plus the batch's earlier
  elements (W1; until the method exists, the same set read from `config.parent.sub_nodes`,
  `config.role` and `config.batch_before`).
- An amend whose normalised target equals the replaced node's reuses its name; otherwise the name is
  derived again. The name is stored, so later inserts and deletes renumber nothing.
- Omissible in both directions (D3, D11), `drop_priority = 2` (F7). A child's id prints as short as the
  forest allows, `lemma_closed`, and is accepted with or without the component; the node's own component
  ends its own id and is never dropped from it (J3). The priority matters only when exactly one of the
  theory's and the context's components can go: then the theory's goes, on the tie the outer first
  (`model.py:2260-2282`), and the target's component stays, as Isabelle's fact name `group.closed` keeps it.
- D11's cost: beside a theory-level `lemma_closed`, a context's child `lemma_closed` makes the short id
  ambiguous (`_read` skips input-omissible components, `model.py:2214-2218`), and the theory-level node
  prints by its full id.

## 6. Evaluation

**The beginning** (F4). `_eval_beginning_opr` calls `TAT.ConceptContext.open` with the beginning's two
slots and the target in `ascii`. The ML half:
1. asks `Named_Target.Other_Target.invoke (Context.Theory thy) (thy, (target, Position.none)) NONE`,
   the hook Isabelle's `context` asks before locales and classes (named_target.ML:54-60). The concept
   package registers concepts (priority 0) and instances, family members without a constant included
   (priority 1), and nothing else. Both hooks test membership before acting and `Name_Space.intern`
   never raises, so any text gets an answer (J2). `NONE` answers that the target is unknown, and nothing
   runs. A family member without a constant is found by its own name `a.D` (`instance_named` tries the
   interned constant and the text as written);
2. otherwise runs `Toplevel.begin_main_target true (Named_Target.init_other [] other)`, the transition
   `TAT_Concept.ML` already uses;
3. reads `Concept_Package.place_of`: `In_Concept` or `In_Instance`; `Outside` is answered as unknown;
4. answers the kind and the notice's parts (§7).

`Named_Target.init_cmd` is not used: it falls through to locales and classes.
On an unknown target the beginning is an obstacle whose message is the sentence of §10. Otherwise it is
`Ready` with the notice, and `target_is_instance` is set (F5). The kind is not stored: a loaded forest
reruns every beginning before any child (COMPILATION.md).

**The ending.** `TAT.Concept.close`, unchanged: the `end` transition; its messages make the ending an
obstacle.

## 7. The notice

Three messages with no header (D13), in this order, from existing functions:

| Message | Source | Shown |
| --- | --- | --- |
| header | `Local_Theory.pretty`, the `pretty` of `Concept_Package`'s target, which `print_context` shows; for an instance, then the line `<last segment>_axiom: "…"` from `Concept_Instance.instance_elements`; then the abbreviations, from `Variable.binds_of` (D15) | when unseen (D6) |
| structures | `Concept_Type_Notation.block_structures`: one, or for a nested instance two | in every node's notice (D5) |
| syntax | the lines of the tool `concept_syntax`, from one function both call (J8) | when unseen and not empty (D6) |

- **The header** (J1, D10) is the package's text: it prints in `Proof_Context.init_global` of the theory
  with folding on, so a nested instance's term reads `sub⇘𝒮⇙ H`, and each further fixed variable stands on
  a line of its own, `and H :: "'a set"`. TAT does not reformat it. It is rendered without PIDE markup, laid
  out as Isabelle's output panel shows it, the element lines indented under the first
  (`Pretty.pure_string_of`). Cite the package's function by name: its
  line numbers move with that session's edits.
- **Rendering, as built.** The header by `Pretty.pure_string_of`: in TAT's process `Pretty.string_of` with
  `clean_output` drops its indents (measured on cslh19). The structures, one per line, by `TAT_Theorem.term_text`
  (the review's fix: a long term must not wrap). The unknown-target sentence is written by the ML half, since a
  refusal inside the operation must carry a message, and by `gen` in Python; each copy is pinned to CONCEPT_CONTEXT.md.
- **The axiom line and the structures** are printed in the header's context (D10), so that the notice
  writes the instance's term one way, `sub⇘𝒮⇙ H`, and `𝒮`; the axiom line with the header's indent.
- **The abbreviations** (D15) are written by the ML half, not by `Proof_Context.pretty_term_bindings`: that
  function's heading and `≡` are fixed, and it prints in abbreviation mode, `x ≠ y` as `¬ x = y`. They are printed
  in the block's context with the abbreviations unbound, since a bound one may fold in another's term
  (`Show_Term_Bindings`).
- **The syntax lines** keep the stock form (`monoid.mult (group.sub 𝒮 H)`): the listing prints its terms
  with folding off and the key excluded (`Concept_Notation.key_lines`; D 8.7), since a folded term would
  print back as the very key it explains, and Isabelle has no folding of the inner terms alone.
  The shared functions, split out by "notation table" (committed in 5f9b673): ML
  `TAT_Concept_Syntax.lines : Proof.context -> {names: bool} -> string list` (the package's record passed
  through; the lines with markup removed; `list` calls it, the notice with `{names = false}`), Python
  `isabelle_theory_agent.std.concept_syntax.unicode_text(lines: Sequence[str]) -> str`. The tool's empty-list
  sentence stays the tool's; an empty list writes no syntax message.
- **Seen keys** (W2): the header keyed by its text under the class's name, `Forest.item_key("ConceptContext",
  text)`, the syntax under the tool's, `Forest.item_key("concept_syntax", text)` (O6); keys under the forest
  root's identity, so that they count across nodes and only a compaction clears them (PRINT.md §4); a changed
  text is a new key. The structures message has no key.
- **Under `recall`** where the node is detailed, all three are written and their keys recorded (PRINT.md
  §4's rule for a rendering the agent asked for). Two contexts of one target at depths 0 and 1 of one
  `recall` so repeat a header.
- **Blank lines** (F6): the framework writes messages with no header at the fields' indent, one empty line
  between two, none before the first or after the last (PRINT.md §3). No message's text holds a blank line.
- The notice shows again under the framework's rule when it differs from the last run's.

W2 as built (`Status_Message`, model.py): a status's message is a bare `IsaTerm`, under `Error:` or
`Notice:`, or `Status_Message(text, header, key)`, under a header of its own or none; the node's messages
are gathered by header across its operations; a keyed message is written only while its key is unseen,
always under the whole `recall`; a message written counts as a keyed line, so the children header follows.

## 8. What it prints

- The line: the id and the mark, no caption (`- concept_context_group_sub (complete)`).
- `print_fields` writes `target: <target>` where the node is detailed — `Recall` at depths 0 and 1, a
  quickview's focus the agent has not read — and answers that it wrote a keyed line; an amend must resend
  `target`, and the id does not give it back. `shows_every_field = True`.
- The framework writes the operations' messages, the notice's at the fields' indent (§7), then the children
  under `concept context:`, the children header of `Concept_Block`.
- The mark is the framework's default; no jobs, no owing line.

The text, as built and approved (D12), is CONCEPT_CONTEXT.md §8's example.

## 9. Emission and the store

- `context <target> begin`, then one empty line when the block has children; the children, with the
  framework's empty line between siblings (`StdBlock.emit`); then `Concept_Block`'s `emit_ending`, one
  empty line and `end` (J5; as `Concept` writes them today). A dotted target is written bare, as one long
  identifier; a single identifier through the theory's `print_name`, which quotes a keyword. No `text` line.
  The file resolves the name by the same hooks, so it opens what the evaluation opened.
- Store rows: `name`, `target` (`unicode`), each read with `get`.

## 10. Texts for the agent

- Class description (2026-12-22 03:18:29: 「T1 赞同」):
  `Opens the context of an existing concept or concept instance so you can add declarations to it. In Isabelle code: `context group.sub begin ... end``
- `target` (2026-12-21 16:17:46: 「T2 赞同」): `the name of the concept or concept instance. Example: group or group.sub`
- `children` (the owner's own wording, 16:17:46): `declarations in the context`
- The notice. Its parts, its two lines `activating the following structures in order:` and, for one
  structure, `activating the following structure:`, and its blank lines are approved (shown in T4 at
  2026-12-21 16:03:46; 16:17:46: 「其他我觉得都没问题」, with the owner's blank lines), and so is the header
  being the package's own printing, D10, and the `abbrevs` lines, D15. The exact texts are CONCEPT_CONTEXT.md §6's,
  approved verbatim (D12).
- The node's printing, §8 (2026-12-22 03:05:49: 「T5 赞同」).
- Unknown target, at the beginning and in `gen` (2026-12-22 04:10:35: 「别加 here 批准 “The target `foo` is
  neither a concept nor a concept instance”」; the final period as the other refusals end). Its use for a
  target not shaped as a name is the owner's (2026-12-21 16:17:46: 「“target 写得不像名字” 此时不也可以直接说
  “target 不是 concept 也不是 concept instance” 吗？」); its use in `gen` was reported on 2026-12-22 at 03:53:45:
  `The target `foo` is neither a concept nor a concept instance.`
- A `ConceptInstance` under an instance's context; the first sentence is the framework's head. Shown at
  03:19:25; 03:22:50: 「赞同 第 6 项：选 (b)」; the owner told at 03:23:40 that this was read as approving the
  sentence, no objection; its full-id form approved with 「1. 批准」 at 03:57:39:
  `A `concept_instance` cannot stand under `session_S.theory_T.concept_context_group_sub`. `group.sub` is a concept instance. Move it to theory level or into the context of a concept.`
- The other refusals of place, with `Move it out.` (03:57:39: 「1. 批准」):
  `A `typedef` cannot stand under `session_S.theory_T.concept_context_group_sub`. Move it out.`
  `A `concept_context` cannot stand under `session_S.theory_T.concept_group`. Move it out.`
- `Concept`'s `children` description, replacing `constructs in the concept's block, under the axioms`
  (03:22:50: 「批准 Concept 的 children description」):
  `declarations in the concept's context, under the axioms. Reopen it later with a `concept_context` node to add more`

## 11. Changes elsewhere

- **`Concept_Block(StdBlock)`** in `std/concept.py` (F8, J7), named after `Lifting_Block`: `cannot_stand_under`,
  `cannot_hold` with the four classes, `children_header = "concept context"`, `_eval_ending_opr` and
  `emit_ending`, taken out of `Concept`. Its docstring, like `Lifting_Block`'s, says that it covers both kinds
  of target, its children header, the four refused classes, and that `Concept_Package.block_of` stays
  concept-only. The package's own type `block` also covers both kinds, so the name reads right.
  Agreed by "TAT concept", which maintains `Concept` (2026-12-22): the refactoring goes into this class's
  commit; its description stands in CONCEPT.md's opening paragraph, in place of `class Concept(StdBlock)` —
  the base, the five members it sets, both kinds of context, the `block_of` remark — and
  CONCEPT_CONTEXT.md points there, as LIFTING_CONTEXT.md points to COMMON.md §6. Before the commit,
  "TAT concept" gets the diff of `concept.py` and CONCEPT.md, and `test/test_concept.py` is run with it.
- **`Inductive`** (F9): `std/inductive.py:481` asks `nearest(Concept)`; it asks for `Concept_Block`.
  `TAT_Inductive.ML:57` uses `Concept_Package.block_of`, `NONE` in an instance's context; it tests
  `place_of ctxt <> Outside`, facts being fetched in global form there too and the bare `of_concept`
  serving every instance context (C 11.5-11.6; `concept_import.ML:2630-2651, 2685-2694`;
  `tests/Instance/Core_Test_Context.thy:436-477`).
  Agreed by "TAT inductive's structure", which maintains `Inductive` (2026-12-22), on these terms: the edits
  are this session's, in the commit that adds `Concept_Block`, made after its two pending batches to the
  Inductive files land (it says when), and its diff goes to it for review. The Python change as stated.
  `block_of` is already `SOME` in a reopened concept's context, so the ML change concerns an instance's
  context alone, and is made only if O1's probe shows there that `inductive` works and that a lemma stated
  there is refused bare in `monos` for its open concept premise and accepted `[of_concept]`; otherwise the
  ML stays. `test/test_inductive.py`'s `CONCEPT_CASES` / `CONCEPT_TABLE` gain one lemma in the context of a
  global instance with a condition; their block cases already stand in a reopened concept's context.
  `test_the_emitted_lemmas_and_monos_line_are_section_5_s` gains a `ConceptContext` beside the concept's block,
  pinning `nearest(Concept_Block)`. Documents: INDUCTIVE.md §5 (the `monos` line,
  "Inside a `Concept`"), §6 step 2 ("In a concept's block"), the comment on `facts` in `TAT_Inductive.ML`.
- **`Concept`'s `children` description** (§10) at `std/concept.py:331` and `docs/node_classes/CONCEPT.md`
  §2's schema and its list of descriptions, in the commit that adds `concept_context`, staged by hunk; the
  commit id goes to "TAT concept" (its request, 2026-12-22).
- **Documents:** INDEX.md's table; COMMON.md §1's table, and §5's name sources (`target`, refused by `gen`
  only when no name results, with the class's own sentence); PRINT.md §2's list of children headers;
  MCP_SPECIFICATION §2.2 on qualified names; MODULE_STRUCTURE.md's file lists; CONCEPT.md's opening paragraph
  with `Concept_Block`'s description (above); INDUCTIVE.md §5 and §6 step 2
  and the comment in `TAT_Inductive.ML` (O4). The framework's texts on `gen` — PLUGIN_SYSTEM §2's
  parenthetical and `Node.gen`'s docstring — widened to a class's own refusal of a name source that yields
  no name, by "TAT framework" (J9). W2's documents are the framework's (O2).

## 12. Open

- **O1. Done** (ai-artifacts/probes/concept_context/): `inductive`, `fun`, `function`, `primrec`, `definition`
  and `datatype` work in an instance's context. A lemma stated there is refused bare in `monos` and accepted
  `[of_concept]`, so §11's ML change of `TAT_Inductive.ML` is due (O4). The plain `record` command is refused there;
  TAT's Record needs the localized record, which was not probed. CONCEPT_CONTEXT.md §6 holds the probed notices;
  D12 settles them.
- **O7. Done**, 0e7f4b7 (2026-12-23): the notice is three `Status_Message`s with no header (§7);
  CONCEPT_CONTEXT.md §6 and §8 and the tests follow.
- **O8. Done**: concept 0187a2f prints an instance's type in its header (D14); CONCEPT_CONTEXT.md §6 and §8 and
  the raw-ML case follow it, and the instance notices are approved (D12).
- **O2. Done.** W1 is in (bf0a8f2, `NodeConfig.siblings()`); W2 with D13 and its documents is in 4b584f1, the commit
  of `ConceptInstance`.
- **O4. Done**, 0e7f4b7 (2026-12-23), as §11 says; the new row passed on Isabelle (cslh19). "TAT inductive's
  structure" approved the diff.
- **O5. Done**, 0e7f4b7 (2026-12-23): `cannot_hold` refuses a `ConceptInstance` in an instance's context with
  §10's sentence (CONCEPT_CONTEXT.md §6, COMMON.md §1's answers, CONCEPT_INSTANCE.md §6, the place test and a walk
  on the fake wire). `base_name` became `common.py`'s `id_name`, shared with `ConceptInstance` (4b584f1).
- **O6. Done**, ef97069 (2026-12-23): the tool `concept_syntax` marks a listing it prints without `only`,
  non-empty, as seen, its whole text the item (the owner to "notation table", 2026-12-23 10:32:08 UTC:
  「照建议做」, on a Fable suggestion; that session implemented it in 9bc221d). The syntax message is keyed
  `Forest.item_key("concept_syntax", <text>)` (§7); CONCEPT_CONTEXT.md §6 and §8 and the notice's test follow.

## 13. Tests

`test/test_concept_context.py`:
- the schema and every text of §10 against `docs/node_classes/CONCEPT_CONTEXT.md`;
- the name: the table of §5, the numbering against siblings and the batch, an amend keeping and changing
  the target, the refusal of a target with no letter and of a blank one;
- ids: a child printing as `lemma_closed`; D11's two short ids beside each other;
- placement: each row of §4 for both kinds, `Section`s in between, the refusal texts; the `ConceptInstance`
  row with the kind unrecorded, a concept and an instance (O5);
- evaluation against Isabelle: a concept, a nested instance, a global instance with and without
  parameters, a family member defining no constant (by `a.D`, also from an imported theory), a qualified
  target from an imported theory (a concept, and an instance with a constant), an unknown target, a locale
  or class of the target's name not opened; through the harness, a concept's context and a nested instance's,
  each with a lemma, and the file read back;
- the notice: the three messages, their headers and keys; the header's multi-line layout for a nested instance
  and for a global instance with parameters; the structures and the axiom line in the header's form (D10);
  the abbreviations of a concept, of one that extends it and of an instance (D15);
  the seen keys across two nodes (the structures alone) and under `recall`; a key holding its text, so that a
  changed text shows (the rerun itself is the framework's, test_print.py); an empty syntax list;
- printing: `print_fields` in each mode, the children header;
- emission of a dotted and a single-identifier target, with and without children, and a file that evaluates
  as the forest did.
