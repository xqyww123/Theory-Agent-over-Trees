# Attributes on nodes: plan

Status: implemented for the `lemma` node and a concept's axiom, both on TAT's origin/main.
The `lemma` node's three marks are TAT 64c726b (2026-12-18, the owner's
「1,2. 批准」 at 10:05:52): TAT_Theorem.ML, TAT_Proof_Obligation.ML's `decide`,
theorem.py, statement.py, the documents and their tests. The ML half was first run on the local
Concept heap with stand-ins for TAT's framework (ai-artifacts/probes/theorem_marks/, never
committed). Code review of that part, 2026-12-18 (ai-artifacts/review/attribute_code_2026-12-18/,
never committed): the three rulings below hold, every approved text is verbatim; its 13 upheld
concerns, none the owner's, are fixed, no re-review. Tested on cslh19 (/var/tmp/tat_attr, made
from the port's copy, concept tree; the owner, 2026-12-18 06:22:04: 「授权你在 cslh19 上进行任意的
构建与测试」): 51d511b with 3c67d7a's fix and exactly 64c726b's content, the builds pass, 1035
tests without Isabelle and 88 Isabelle-backed pass, 1 skipped (no LaTeX there).
An axiom's marks and the guide's two sections of D13 are TAT 23a422a, by the session "TAT
concept" (its code review 2026-12-18; tested on cslh19, 91 Isabelle-backed pass, 1 skipped);
checked against D11 and B8 by this session on 2026-12-20, no departure found.
Designed and reviewed, 2026-12-15. Reviewed twice on 2026-12-11
(ai-artifacts/review/attribute_plan_2026-12-11/, never committed): the design of the `lemma` node
stood; what the two reviews found is answered in D8, §4, O2 and F15. The rulings after them were
reviewed in the third review: D19, which changed B3, B4 and B7; D20, which took the rules of a
relation out of the mark and, on 2026-12-14, has a fact `equivp t` marked `cong_rule` register a
relation; D8,
by which the agent writes a `cong_rule`'s relation; D21, the mark's name; D11, an axiom's marks.
Reviewed a third time on 2026-12-14 and again, focused, on 2026-12-15
(ai-artifacts/review/attribute_plan_2026-12-14/, …_2026-12-15_rereview/, never committed): the
bar is met; every finding is entered. O18's first point was ruled in the session "extended
cong" as recommended, which changes no text the agent sees, so no re-review is due.
Ruled after the focused re-review and not reviewed: `rule_format` before `cong "R"` (D15, run in
F29); where the check of D14 assumes the premises (run in F30); the check going by the number of
rules alone, with the sentence of two to ten rules (D14, O10). They go to the code review of the
implementation.
Maintained by the session "TAT attribute", a fork of the session "TAT concept" made on 2026-12-09.

Where to read first: §1 for what the design is; D20 for how a relation is registered; D8 for
`cong_rule`; D14 and O10 for the check of a `concept_rule`; F23, F24, F26 and F27 for what the
packages do with a relation today.

What comes next, by the owner's word of 2026-12-11 06:59:44 (「你是否应该先聚焦于 attribute 那边，走方案
评审，然后开始实现。查询工具这边我会交给你的 fork」): nothing; O8 is settled with no marks. The lookup of D14 is
designed in ai-artifacts/QUERY_TOOLS_PLAN.md by the session "TAT query", a fork of this session, and
was no part of the reviews; the printer of a rule it shares with the check is
`TAT_Theorem.rule_texts`.

TAT runs on the concept tree of Isabelle2026 since the port, TAT 7db4dea (2026-12-17), where all
three marks work: the concept mechanism, extended cong (51cb67c and b1dcbbe are in since
a77ad6d), and concept B1's two functions (`contrib/concept` 8154860, O9).

Marks. **Decided**: the owner's ruling, with their words and the time (UTC, read in the transcript,
queued messages included). **This session's**: a decision of the implementation, made under the owner's
delegation of 2026-12-09 (「不需要跟我讨论的话我交给你自决，否则请一条一条讲」) and reported to them.
**Open**: waits for the owner. A text for the agent is written only after the owner approved it.

## 1. What it is

A node that states a fact carries three marks for the agent. `simp` declares the fact a
simplification rule. `concept_rule` hands a fact about concepts to Isabelle's automation: TAT looks
at the theorem, recognises whether it is a rule to use backwards or forwards, and writes the
Isabelle attribute into the node's own command, `lemma center_comm [concept_intro]: …`. `cong_rule`
declares a congruence rule or an entailment between relations, its value the relation, which TAT
writes as given, `[cong "R"]`.

A relation other than equality is registered for the simplifier by a fact `equivp t`, a lemma or
a concept's axiom, marked `cong_rule` with the relation: TAT writes `[simplifier_relation "R"]` on
it (D20). Without the mark it is an ordinary fact.

The agent never names an Isabelle attribute.

It covers the facts a node states. It gives no way to add an attribute to a fact that exists already, or
to take one away (`declare foo [simp]`, `[simp del]`): TAT has no `declare` (node_classes/INDEX.md §3).

## 2. Decided

- **D1. A fixed set of attributes, not attribute text.** 2026-12-09 15:52:31: 「我提议设计一个只考虑确定数目的
  attributes 的机制。」
- **D2. The Isabelle attributes TAT writes**: `simp`, `concept_intro` with or without `!`,
  `concept_extraction`, extended cong's `cong "R"` with the agent's text (D8), HOL's
  `simplifier_relation` (D20), and `rule_format` before an attribute that needs the rule form
  (D15).
  - 2026-12-09 15:52:31: 「我提议只有 simp, concept_intro, concept_extraction」.
  - 16:50:46: 「concept_export 先不收，intro、elim、dest 都不收」. `concept_export` is put off, not refused;
    what its absence costs is F6.
  - 2026-12-10 08:55:27, of extended cong's attributes: 「对这个是必须支持的」 (the owner's memo of
    2026-11-29, MEMO_THEOREM_ATTRIBUTE_SLOT.md, asked for `cong entailment`).
- **D3. A structure of its own, on the `lemma` node.** 2026-12-09 16:51:51: 「我建议有一个专门的结构来做
  attributes，目前先只给在 Lemma node 下，但别的 node 如果你觉得也应该挂的话请向我提议」.
- **D4. The form of the structure.** 2026-12-10 08:45:36: 「全部赞同」, of four points:
  1. A definition `Attributes` in `$defs`: an object with one field per mark. Not an array of names: each
     mark has a place for its own description, and none can be written twice.
  2. The node's field `attributes` is optional, and so is each field in it; a field left out declares
     nothing.
  3. `attributes` comes after `statement`.
  4. What is written is written in one fixed order, `simp` first.
- **D5. One mark, `concept_rule`, for both rules of a concept; TAT recognises which.** 2026-12-10
  10:37:54: 「我建议把 cong, trans, sym, concept_intro, concept_extraction 都统一为一个前端 attribute
  `reasoning_rule`」. The rules of a relation, which that sentence put under the mark too, left it on
  2026-12-13 (D20). So the agent's marks are `simp`, `concept_rule` and `cong_rule`.
- **D21. The mark is named `concept_rule`.** The owner, 2026-12-14 05:52:58: 「我们把 reasoning_rule
  改名为 “concept_reasoning” 你觉得会更好吗？」; this session proposed `concept_rule`, beside `cong_rule`
  and the tool `concept_rules`, which lists the rules the mark adds; 05:58:23: 「赞同 concept_rule」.
  Every text for the agent names it so, and its sentences say "as a concept rule" (D9, D12, D13,
  D18, O3, O10; 2026-12-14 05:59:01: 「全部可以」).
- **D20. A fact `equivp t` marked `cong_rule` registers a relation, and a congruence rule is a
  lemma marked `cong_rule`.** The owner, 2026-12-13 10:14:40: 「方向就这样定，
  entailment 归 cong_rule」; the relation node that day designed is dropped for a predicate, the
  owner's proposal of 2026-12-14 07:15:35 after their talk with the session "extended cong",
  ruled at 07:21:09 (「1. 确认 2. 用 equivp … 3. 你发 4. 可以」).
  - A relation is registered by a lemma, or an axiom of a concept, whose statement is
    `equivp t` (HOL's, Equiv_Relations.thy, in Main), an equivalence, and which the agent marks
    `cong_rule` with the relation.
  - Not a preorder: TAT does not recognise `partial_preordering t`, and the guide names
    equivalences alone (the owner, 2026-12-14 14:19:45: 「我们还是简单一点吧，把 preorder 先统一从
    TAT 的说明中移除」; 14:21:19, of the recognition: 「对，识别也去掉」). A preorder on its own
    does nothing (F24). Such a lemma is an ordinary fact.
  - The agent proves it as any lemma; conditions are premises, `0 < p ⟹ equivp (λx y.
    [x = y] (mod p))`.
  - It registers only where the agent marks it `cong_rule` with the relation, `cong_rule:
    "λx y. [x = y] (mod p)"` (the owner, 2026-12-14 15:43:50: 「1. 可以」, of this session's
    proposal; it replaces their 「4. 可以」 of 07:21:09, under which TAT wrote the attribute on
    every such fact, and 「只在能登记时才写」 of 14:24:29). `simp` keeps its meaning: on
    `equivp t` it declares the fact a simplification rule and registers nothing. Why `cong_rule`:
    an agent may mark `equivp t` `simp` only to have the fact in the simplifier, and Isabelle
    registers a relation by `cong` (`[cong "R"]` on its reflexivity theorem).
  - On a lemma marked `cong_rule` whose conclusion is `equivp t`, TAT writes
    `[simplifier_relation "R"]`, `R` the agent's text as given, with `rule_format` before it
    where the statement has `∀` or `⟶` (D15). The attribute checks that `R` is the relation of
    the statement (15:43:50: 「既然 agent 给了，就应该检查一下」): it reads `R` as `[cong "R"]`
    does, its free variables standing for parameters, and takes the fact where its relation is
    `R` with values for those variables (`"mq p"` takes a fact about `mq 5`; `"mq 5"` refuses a
    fact about `mq p`; a λ-term is compared after η-contraction). Built: Isabelle2026/
    extended_cong b1dcbbe, tests 8cce078, fixed after its code review in ecbb985; the design and
    the message approved in the session "extended cong", 2026-12-15 02:05:12: 「两点都可以，文案照
    用」.
  - Isabelle's refusals are passed to the agent as they are: a relation that cannot be
    registered (`Bad relation …`), a relation that is not the statement's, ``This fact is about
    the relation "mq p", not about the relation "mq 5":`` and the fact on the next line (a
    single name printed without quotes). An `equivp t` without
    the mark is an ordinary fact: `equivp (λxs ys. set xs = set ys)` stated for a `QuotientType`
    (MEMO.md), `equivp R ⟹ equivp (λx y. R (f x) (f y))`.
  - The attribute is HOL's, not a mechanism of the simplifier (the owner in the session
    "extended cong", 07:25:04: 「其实我感觉 equivp 这些不需要 simplifier 这边的插件机制，完全可以
    HOL 那边自建一个 `equiv_relation` 的 attribute 然后自动拆出来」; 07:27:04: 「1. 可以 2. 带上 3.
    继续做完」; one attribute for both, 07:27:48 and 07:29:32: 「我建议把两个 attributes 统一为一个，
    例如叫作 `[simplifier_relation]`」「好。文案可以」). On `conds ⟹ equivp t` it derives, the
    conditions carried over, the reflexivity theorem, declared `[cong "t"]`, which registers `t`;
    the transitivity rule, `[trans]`; the symmetry rule, `[sym]`; and the relation's own
    congruence rule with one premise `p = p'` for each parameter of `t`, `[cong "t"]` (F24). On
    `conds ⟹ partial_preordering t`, which TAT does not write it on, it derives the first two
    (F26). `t` passes the form check of
    `[cong "R"]`. On any other fact it is an error: ``[simplifier_relation] needs a fact that
    concludes "equivp R" or "partial_preordering R":``, then the fact. Built: Isabelle2026/
    extended_cong 1864d51, tests `contrib/extended_cong` 266959a (2026-12-14). Pure exports
    `Simplifier.cong_named R`, the attribute `[cong "R"]` with `R` a term.
  - Why not a node (07:15:35): a node can stand where a lemma stands, and serves no concept
    axiom; a predicate serves both. A relation of a concept's own components is registered by
    an axiom `equivp eq` of its header marked `cong_rule` (D11).
  - Order: extended cong takes `[cong "R"]` on a congruence rule before `R` is registered, with
    a warning, and uses it from the registration on; it looks up the transitivity rule where the
    relation is used (approved there 07:07; built, 1864d51). The warnings, ``The simplification
    cannot work on the relation "R": missing reflexivity theorem`` and ``…: missing transitivity
    rule`` (the owner's wording there, 08:09), are no agent's (D10): a rule whose relation is
    never registered is unused without a word.
  - So the order is free for every relation of a rule. A declaration with a relation written,
    `[cong "R"]` or `[cong "(=)"]`, reads a premise whose relation is neither registered nor
    written by its shape: the one pair of arguments of its head that the rule relates (O18,
    point 1: the owner in the session "extended cong", 2026-12-14 14:49:08: 「选第三种，两点一并
    批准」; Isabelle2026/extended_cong 51cb67c, tests c545b61). Before, such a premise was read as
    a condition, and the rule refused with a message that does not name it (F28).
  - What it costs (accepted there): a rule whose premise has a relation's shape but whose
    relation can never be registered, such as AFP Eudoxus_Reals' `eudoxus_sgn_cong'`, is an
    ordinary congruence rule only under plain `[cong]`, which TAT does not write (D8). Such a
    rule cannot be marked.
  - What the relation node brought goes with it: its kinds and fields, the names of its facts,
    TAT's derivation of the relation's own congruence rule, its recall. Of what was ruled for it,
    two things stand: a condition on a relation's parameters needs nothing of TAT, `simp`
    proving it where it uses the relation (F24); and a fact name taken already is Isabelle's to
    refuse, as for every node.
  - A lemma marked `cong_rule` states a congruence rule or an entailment between two
    relations; the mark's value is the relation, written by the agent (D8).
  - `cong_rule` is a third mark in `Attributes`, beside `simp` and `concept_rule`, not a kind
    of the `lemma` node (2026-12-14 05:52:58: 「1. 可以」, of this session's recommendation after
    the owner's doubt of 2026-12-13 10:45:22 whether a kind is better than an attribute). Its
    description: D12.
  - `cong_rule` and `simp` stay two marks (2026-12-14 06:11:42: 「赞同不合并，保持分开」, of this
    session's recommendation). With one mark TAT would write `[simp]` wherever `rule_kind` does
    not read a congruence rule or an entailment, and a congruence rule slightly off is read as
    `Other_Theorem` (simplifier.ML, `rule_kind`): it would become a simplification rule without a
    word, the fallback D17 refuses.
  - What it ends. A lemma is no longer read as a transitivity, symmetry or reflexivity rule, and
    none is read as a rule of a relation unless it is marked so: a monotonicity lemma or
    `normal N G ⟹ subgroup N G` marked `concept_rule` fits no kind (D17).
- **D6. `concept_rule: {safe: bool}`.** 2026-12-10 10:47:05: 「建议 `reasoning_rule: {safe: bool}`」.
  `safe` is the `!` of `concept_intro` (F11): `{"safe": true}` on a rule recognised as `concept_intro`
  writes `[concept_intro!]`. `safe` is required, so that `{}` is never written (the owner agreed to that
  for the earlier form `concept_intro: {safe: bool}`, 09:03:53: 「若对，我赞同」). On a rule written
  `concept_extraction` it changes nothing.
- **D7. What a lemma marked `concept_rule` is written as.** 2026-12-10 10:47:05:
  「按你建议来，但 concept_intro 和 concept_extraction 这边的判定会比较复杂，你跟 concept B2 讨论一下，
  看能否用最新的判断是前向使用还是后向使用的机制」.
  1. The conclusion is a concept fact: `concept_intro` where the package's check of a `concept_intro`
     rule accepts the lemma; otherwise `concept_extraction` where its check of a `concept_extraction`
     rule accepts it; otherwise refused. The answer is the same in strict and flex mode (F15, F20).
     - Where both checks accept, backwards (13:39:38: 「赞同取消 12:59 那条规则，一律后向」): a rule the
       owner made at 12:59:42, forwards where the first premise has a variable the structure of the
       conclusion lacks, is withdrawn; it rested on a wrong statement of this session's (F20). So
       `ideal I R ⟹ comm_group (ring.add R)` is written `concept_intro`.
     - `sub H G ⟹ cgrp (center H)`, which makes a new term forwards and leaves a variable to the facts
       at hand backwards, is written `concept_intro`; the package's check stays as it is. Decided by a
       Fable agent the session concept B2 started on the owner's order (13:16:50: 「你可以让 concept B2
       启动一个 Fable agent 决策一下这个问题」), its report checked by concept B2 (F20).
     - A rule about an arbitrary structure (`domain R ⟹ finite (carrier R) ⟹ field R`) is written
       `concept_intro`, the package choosing its direction (F15).
  2. The conclusion is no concept fact: the lemma fits no kind and is refused (D17, O3). The rules
     of a relation, which stood here, are D20's.
- **D15. The recognition looks through `∀` and `⟶`.** 2026-12-10 13:27:28: 「对 transitivity, symmetry
  and reflexivity rules 的判别一定要拆开 HOL.All, HOL.implies」, said when those rules were lemmas; it
  holds for every lemma TAT recognises, one marked `concept_rule` and a fact `equivp t`.
  How (13:31:34: 「赞同 rule_format 的做法，连同"存下来的是规则形式"这个后果」):
  - TAT brings the statement into rule form with `Object_Logic.rulify` (`rulify_term` on a
    proposition), the function behind the attribute `rule_format`, before it recognises. It is
    Pure's and reads the object logic's own rules: in HOL it turns `∀` into `⋀`, `⟶` into `⟹`,
    and `∀x∈A` into a premise `x ∈ A` (HOL.thy, Set.thy: `atomize_all`, `atomize_imp`,
    `atomize_ball`).
  - The attributes read the rule form only: `[simplifier_relation]` reads `Thm.concl_of`
    (Equiv_Relations.thy, `dest_fact`), the concept package its own form (concept_reasoner.ML).
    So where the rule form differs from the statement, the text TAT records and writes starts
    with `rule_format`, `rule_format, simplifier_relation`, `rule_format, concept_intro!` (B7),
    and the fact is then stored in rule form. Run for `[simplifier_relation]` (F29).
  - So does `cong "R"` on a lemma marked `cong_rule`: `rule_format, cong "R"` where the rule
    form differs (the owner, 2026-12-15 08:55:14: 「赞同在前面加 rule_format」). Without it,
    `[cong "R"]` refuses a conclusion with `∀` or `⟶`, and takes a premise `∀x∈B. f x = g x`
    without using it (F29).
  - A conjunction is not opened: one lemma, one rule.
- **D16. TAT does not ask what kind of rule a `cong_rule` lemma is** (D8, 2026-12-14): it asks
  only whether its conclusion is `equivp t` (B8). `Simplifier.rule_kind`, which
  extended cong built for TAT on the owner's word of 2026-12-10 (F19), stays extended cong's;
  nothing of TAT's calls it. A symmetry rule is looked up where a rule is turned round, not at
  the registration (the owner, 2026-12-10 15:14:45).
- **D17. A mark that fits no kind is refused, never taken as `[simp]`; a forward rule whose conclusion
  is no concept fact is outside the mark.** 2026-12-11 05:37:23: 「那我想我们还是不要 fallback 了，还是
  报错吧。报错信息要提醒用户走 `[simp]`」「问题 6 赞同不归它管」.
  - No fallback to `[simp]`: a lemma meant as a rule whose shape is slightly off would become a
    simplification rule without a word. The refusal reminds of `simp` instead (O3).
  - `normal N G ⟹ subgroup N G`: step 1 of D7 takes a lemma only where its conclusion is a concept
    fact. The owner placed such a lemma with the simplifier on 2026-12-02 (F21), so the agent marks
    it `simp` and states `normal N G ⟹ group N` for the concept fact.
  - What the mark draws on such a lemma: the refusal of a mark that fits no kind. Since D20 it is
    not read as an entailment between two relations, whatever its variables' types.
  - What it costs (F21): no other forward rule on `subgroup` fires on a fact `normal a b`, each
    needing its direct lemma; and the agent has no way to choose `concept_extraction` for such a
    lemma, which the package would take.
- **D18. A `recall` shows a lemma's marks on its line, after the id.** 2026-12-11 07:23:03: 「recall
  一个 lemma 时要印它的标记的」「能否跟 Isabelle 那样加在名字后面，例如 `lemma name[simp, unsafe
  reasoning_rule, safe reasoning_rule]` 之类的？」; 07:50:12, of this session's form: 「第一点可以的」.
  - `- lemma_center_comm [simp, safe concept_rule] (valid statement, proven)`: after the id and a
    space, before the mark. The words are `simp`, by `safe` `safe concept_rule` or
    `unsafe concept_rule`, and `cong_rule "eqm p"`, which shows the relation so that an amend
    keeps it, in D4's order. A lemma without a mark has no brackets. (The words of
    `concept_rule`: 2026-12-14 05:59:01, 「全部可以」; of `cong_rule`: 07:50:44, 「recall 印成
    [cong_rule "eqm p"] 可以」.)
  - Shown on the line wherever the statement is printed: under `Recall` at depths 0 and 1, and at
    a quickview's focus where its fields are shown, once (THEOREM.md §8; "TAT framework"'s
    CLASS_FIELDS change, which shows a lemma's fields at a focus so that the agent may amend from
    there). The owner, 2026-12-17 09:48:26: 「焦点处也印」, of this session's question; 09:48:32:
    「但只印一次对吗」. The briefing keeps its line.
  - Why: an amend replaces the node and is written from what a `recall` shows, and `attributes` is
    optional, so a mark not shown would be lost at the next amend without a word.
  - What `concept_rule` became is not printed. `Define` prints neither `auto_reduction` nor the
    command it chose (DEFINE.md §8).
  - (this session's) The marks are `Theorem`'s caption, joined to the id by a space: the class's
    `caption_joiner` (PRINT.md §1), "TAT framework"'s, which agreed on 2026-12-17 (the owner,
    2026-12-18 06:22:04: 「可以」).
- **D19. What `concept_rule` is written as is decided once and recorded.** The owner's proposal,
  2026-12-11 12:19:18: 「我建议把 reasoning rule 具体是何种 rule 记录下来，除非改了 statement 否则就
  不变了，你觉得如何？」; this session agreed.
  - The kind is a matter of the statement alone (D7). What reads the context before the node is
    the check of D14.
  - It is TAT's convention of a recorded choice (COMMON.md §5): the evaluation that decides
    records the text written (B7); every later evaluation runs the recorded text alone; an amend
    makes a node with nothing recorded, which decides again.
  - So the recognition and the check of D14 run where the text is decided and not again: a rule
    added before the node later, which covers it, draws nothing.
  - A recorded text that Isabelle refuses has the evaluation decide again, as with nothing
    recorded (the owner, 2026-12-13 09:48:08: 「同意」, of this session's proposal), as
    `Inductive`'s `monos` is (COMMON.md §5; INDUCTIVE.md §6). How: B3.
  - (this session's) What `cong_rule` is written as is no recorded choice of COMMON.md §5, which
    decides once. It is computed wherever the statement is read, at every evaluation: on a
    lemma's open goal, and for an axiom in `declare'`'s call (B8). It costs one match of the
    statement, and the written text always fits the statement as read, so Isabelle's refusal is
    the node's refusal (B4) and nothing is decided again. The record serves the file; a lemma's
    probe also runs with it, which saves a run and never changes the outcome (B3). The
    relation's text is the agent's (D8).
- **D8. The agent writes the relation of a `cong_rule`; TAT writes it as given.** The owner,
  2026-12-14 07:15:35, after their talk with the session "extended cong": 「[cong R] 里的 R 还是
  必须给的，且不能 TAT 自己算，需要 agent 给」; 07:31:52, of this session's proposal: 「cong_rule
  改成字符串，值就是 [cong "R"] 里的 R，可以」.
  - `"cong_rule": "eqm p"` on a lemma or an axiom is written `[cong "eqm p"]`. An ordinary
    congruence rule, which rewrites by `=` alone, takes `"(=)"`, written `[cong "(=)"]`. It
    differs from plain `[cong]` in one thing: a premise of a relation not registered is read by
    its shape, so a rule that rewrites by such a relation is refused with O17's message, and a
    rule whose premise has a relation's shape only is not taken (D20, "Order").
  - An entailment `R x y ⟹ W x y` takes the relation it concludes, `"W"`, written
    `[cong "W"]`: the owner chose that extended cong reads `[cong "W"]` on an entailment into
    `W` as the entailment (07:31:52: 「赞同 entailment 用第一种办法」); ruled in the session
    "extended cong" at 07:47 and built (1864d51): `[cong "W"]` on a rule that reads as an
    entailment into `W`, and is not of a symmetry rule's shape, declares it as
    `[cong entailment "W"]` does.
  - A fact `equivp t` takes its relation, `"t"`, written `[simplifier_relation "t"]` (D20).
  - So TAT computes no relation: it writes the agent's text as given. At every evaluation it
    matches the statement to choose between `cong "R"` and `simplifier_relation "R"` (B8), and
    records the chosen text for the file (B7). A rule marked wrongly draws extended cong's
    message as it is (O3).
- **D9. TAT gives a hint on a lemma that could be marked `concept_rule` and is not.** 2026-12-10
  08:55:27: 「建议 agent 声明，另加提示」; 10:12:42: 「concept_extraction 那边也要有自动提示」. It replaces
  the automatic registration ruled on 2026-12-01 (`CONCEPT_TAT_NOTES.md` item 23; the cost measured
  since: F5). The hint goes through the notice mechanism the plugin has (COMMON.md §3), which `Typedef`
  and `Inductive` use: `Theorem`'s `after_admission`, today the identity, runs the recognition on the
  admitted theorem; `Theorem`'s `record_from_evaluation` answers the sentence; the framework prints it
  as a `Notice:` block (PRINT.md §3).
  - It is due where the lemma is not marked, its conclusion is a concept fact, step 1 of D7 finds a
    kind, and the check of D14 does not prove the conclusion, so that the hint never leads to a mark
    that is then refused. The third condition costs a search at the evaluation of every such lemma (the
    owner, 2026-12-10 12:59:42: 「赞同 第 3 个条件，连同它的代价」). The shapes of a relation's rules are
    too common to hint at. There is no way to dismiss a hint.
  - "Not marked" is not marked `concept_rule`: a lemma marked `simp` or `cong_rule` gets the hint
    too (this session's reading, 2026-12-18 06:22:04: 「可以」). Its `simp` does not hide the hint:
    run on the Concept heap, 2026-12-17.
  - The sentence, the owner's of 12:59:42 with two slips mended, approved on 13:13:44 (「提示那一句
    批准」), the mark's name as D21 (2026-12-14 05:59:01: 「全部可以」): ``It seems a rule that can
    augment Isabelle's automated reasoning about concept facts. Consider attributing it with
    `concept_rule`.``
- **D10. Nothing an attribute prints as a warning is given to the agent.** 2026-12-10 08:55:27:
  「attribute 印的 warning 不给 agent」; of `Ignoring duplicate rewrite rule`: 「这个不需要给 agent」.
  So TAT's rule stays (COMPILATION.md, "One form per status"). What is silent by it: F9.
- **D11. An axiom of a `concept` node carries `simp` and `cong_rule`, not `concept_rule`.**
  2026-12-10 08:45:36: 「concept 的 assumption 挂」; of `cong_rule`, 2026-12-14 06:04:15: 「我认为是
  需要给 cong_rule 的」, against this session's recommendation to leave it out for now. It
  replaces "no attribute on an assumption" in CONCEPT_NODE_PLAN.md O11; the session "TAT concept"
  keeps that plan and is to be told (O9).
  - Not `concept_rule`, by F4: the package uses an axiom that is a concept fact already.
  - A relation of an ancestor concept is registered for every structure (F23), so an axiom's
    `[cong "R"]` on it is taken (the owner, 2026-12-14: 「可以登记关于祖先中的 eq relation 的
    呀」).
  - A relation of the concept's own components is registered by an axiom `equivp eq` of the
    header marked `cong_rule` (D20). Run (F27): the header takes its axioms' attributes in the
    order written, and `[trans]`, `[cong "eq"]` and `[sym]` on separate axioms register the
    relation for a structure, an instance and the block. So does one axiom `equivp eq` with
    `[simplifier_relation]`, before or after the congruence axioms, written or added through
    `declare'` (F28).
  - An axiom `equivp t` marked `cong_rule` gets `[simplifier_relation "t"]` from TAT, as a lemma
    does (D20), in the concept's one declaration (B8). The header's attributes take effect in
    its order. The order of its axioms is free, as that of lemmas is (D20, "Order"), also for an
    axiom that mixes two relations of the concept's own (run, F28).
  - The item of `assumes` refers to the one `Attributes`, the marks written in place in it, and
    `concept_rule` on an axiom is ignored without a word; the description of `concept_rule` says
    so (the owner in the session "TAT concept", 2026-12-14 10:30:37, after seeing every
    construct's schema: 「我还是倾向用一个 attributes 结构，然后 concept axioms 直接忽略
    concept_rule. 可以在 concept_rule's description 中加一句“只可标记在 Lemma-like node 上，其余
    无效” 然后 Simp, CongRule 直接内联」; this replaces their 「好的，赞同」 of 10:03 to an object
    of the axiom's own). It would do nothing there (F4). The sentence is D12's.
  - (this session's) A `recall` of an axiom prints a `concept_rule` the agent wrote there, as
    D18 prints every mark: an amend is written from what `recall` shows.
- **D12. The descriptions of the marks.** The guide's two sections (D13) say what they are for.
  - `simp`: `declares a simplification rule` (the owner, 2026-12-10 10:12:42).
  - `concept_rule`: `use this rule to augment Isabelle's automated reasoning about concepts` (the
    owner's, 2026-12-14 05:58:23: 「建议 “use this rule to augment Isabelle's automated reasoning
    about concepts”」), followed by a sentence that it takes effect on a lemma only (D11),
    approved 2026-12-14 14:24:51: `Effective only on lemmas, theorems, corollaries and
    propositions; ignored elsewhere.`
  - Its `safe`: ``whether applying the rule loses no information, as with `intro!` `` (2026-12-10
    11:02:20: 「批准」).
  - `cong_rule`: ``declares a congruence rule or an entailment between relations. Argument: the
    relation as an Isabelle/HOL term, e.g. `λx y. [x = y] (mod p)` `` (the owner's form,
    2026-12-14 07:50:44, its example the guide's; 08:04:59: 「统一后的 description 可以」). It
    does not name a fact `equivp R`; the guide's second sentence does (D13). This session's
    proposal of 2026-12-14 15:20:21 kept the description and had the guide carry that use; the
    owner's answer of 15:43:50 took it and wrote that sentence.
- **D13. The guide says what `concept_rule`, a fact `equivp t` and `cong_rule` are for.**
  2026-12-10 11:02:20: 「concept_intro, concept_exception 的描述要写进 the instruciton 里了，在
  `#### Block` 后加一段」. Two sections, both approved.
  - The first follows the Concept guide's `#### Block` (CONCEPT_NODE_PLAN.md §7); approved on 13:23:12
    (「建议“Isabelle can reason incompletely about...” 其他的批准」), the mark's name as D21
    (2026-12-14 05:59:01: 「全部可以」):

    ```
    #### Inference

    Isabelle can reason incompletely about whether a given structure belongs to a given concept. Mark rules with attribute `concept_rule` to strengthen this automation, e.g. `group G ⟹ comm_group (center G)` or `subgroup H G ⟹ group H`.
    ```

  - The second: its first sentence approved (2026-12-14 08:04:59: 「第一句没有问题」), less the
    preorder (14:19:45: 「把 preorder 先统一从 TAT 的说明中移除」, O18, point 2); its second the
    owner's, 15:43:50: 「建议 “To provide the rules, mark `equivp R` and each congruence rule with
    attribute `cong_rule`.”」, since `equivp R` is marked too (D20). Nothing follows on a rule that
    concludes an equation (O17).

    ```
    ### Simplify by relations

    Isabelle's simplifier is extended to support an arbitrary equivalence relation `R` other than HOL.eq, if you first prove `equivp R` and then provide congruence rules `R' x x' ⟹ R'' y y' ⟹ R (f x y) (f x' y')`, to simplify the arguments of `f` by potentially different relations `R'`, `R''`. To provide the rules, mark `equivp R` and each congruence rule with attribute `cong_rule`.
    ```

    - It names no entailment between two relations (the owner, 2026-12-11 04:44:06: 「我想 the
      instruction 已经足够了？」).
    - Order: the guide puts `equivp R` before its rules, which no relation needs (D20,
      "Order").
- **D14. The agent can look up the rules bound to a proposition, and a rule that repeats one is caught
  by a check.**
  - The lookup, 2026-12-10 11:02:20: 「需要提供一个工具以允许 the agent 查询绑定在一个 proposition pattern
    上的有哪些 concept_intro rules (显示为后向作用的 rules) 与 concept extraction rules（显示为前向作用的
    rules）」. It is the tool `concept_rules` of QUERY_TOOLS_PLAN.md (O10).
  - The check, 11:56:39, in place of an interactive question, which the owner found not to serve
    (F16): 「我们能有一种确定的 sound 的机制来检查一条 concept intro/extraction 规则是否是重复的吗？例如
    把 the concept premises 提取出来比较，若相同的 sources 和 destination 已经有了就报警？若已有的不带
    条件，或者条件蕴含了新增的，就报错？」 The check is the package's own search: in the state where
    the new rule is a theorem and not yet registered, its premises are assumed and the search is asked
    for its conclusion (this session's proposal; 12:06:57: 「非常好的想法，赞同，而且可以把用到的 rules
    记录下来／如果只有至多一条 rule 被用到，那么就直接报错，否则就只是报警，并把 the rules 全部列出，
    让 the agent 来选择是否要删掉此节点」).
    - The premises are assumed in the place they have when the rule is used (the owner, 2026-12-15
      11:07:08: 「赞同，按你的建议改」). For a lemma written `concept_intro` they are only given, to
      the search and to the simplifier: nothing is taken apart, and no registered rule acts on them.
      For one written `concept_extraction` the first premise is a fact at hand and taken apart, the
      others only given. With every premise at hand the check refuses rules that are of use (F30).
      The cost: some rules that repeat others are taken without a word.
    - Proved with at most one rule used: the mark is refused.
    - Proved with two or more: a notice listing every rule used; the agent decides. Only for ten rules
      or fewer; with more the mark is taken without a word (12:17:32: 「此 warning 只在 the rules 数目
      小于等于 10 时打印，否则是无 warning 直接接受的」).
    - Not proved: nothing. So a rule with the same concept premises and conclusion as an existing one
      under other conditions draws nothing (12:17:32: 「赞同 不再为"来源和目标相同、条件不同"报警」).
    - The `safe` marks are not compared: a new rule that only adds `safe` to the one rule used is
      refused like any other (12:39:20: 「不需要分那么细，此时也直接报错好了。不需要区分 safe/unsafe
      here」).
    - A rule used (12:33:55: 「赞同 B2 的建议」): a step of the solution the proof takes that applies an
      entry of the tables, a user's or the package's; not a fact at hand, not the step to the
      selector-normalized form, not a condition the simplifier closed. None used: the conclusion is at
      hand or follows along parent edges alone. Found with conditions left counts as not proved.
      (this session's, 2026-12-15) An entailment `C ?S ⟹ D ?S` that a user registered counts as a
      rule used, though the search applies it inside a step.
    - A rule's name is its name hint; a rule without one is shown by its statement alone, and no fact
      is searched for (12:39:20: 「name hint 没有就直接不打印名字好了，还快一点」). An entry of the
      package's table records that name at the registration (the owner in the session concept B1,
      2026-12-13: 「同意，记名字」, in place of their decision that an entry stores no name; F17).
    - The rules that took the first premise apart, on the way to a fact the proof uses, are rules used
      and listed like the others (the owner, 2026-12-15 14:05:54: 「可以」, of this session's
      proposal). So a lemma written `concept_extraction` has no case of its own: the number of rules
      alone decides. This replaces their 「赞同报错」 of 12:33:55, a refusal without a list, which
      rested on the package not telling those rules (F17).
    - The sentences, the owner's, each rule shown as its name and its statement: of one rule,
      「The lemma/theorem/... as a reasoning rule is covered by rule `center_comm: <打印出 the
      center_comm>`. Remove the attribute.」 (12:17:32); of two to ten, 「The lemma as a concept rule is
      redundant and covered by the composition of the following rules:」 (2026-12-15 14:01:40, in place
      of their "covered by the following rules" of 12:17:32). The three sentences as written: O10.
  What is left of both: O10.

## 3. The schema

The `lemma` node (the class `Theorem`, node_classes/THEOREM.md §2) gains its last property:

```jsonc
"properties": {
  "kind":       { "type": "string", "enum": ["lemma", "theorem", "corollary", "proposition"] },
  "name":       { "type": "string" },
  "statement":  { "$ref": "#/$defs/LongStatement" },
  "attributes": { "$ref": "#/$defs/Attributes" }
},
"required": ["kind", "name", "statement"]
```

```jsonc
"Attributes": {
  "type": "object",
  "properties": {
    "simp":           { "type": "boolean", "description": "declares a simplification rule" },
    "concept_rule":   { "type": "object",
                        "description": "use this rule to augment Isabelle's automated reasoning about concepts. Effective only on lemmas, theorems, corollaries and propositions; ignored elsewhere.",
                        "properties": {
                          "safe": { "type": "boolean",
                                    "description": "whether applying the rule loses no information, as with `intro!`" } },
                        "required": ["safe"], "additionalProperties": false },
    "cong_rule":      { "type": "string",
                        "description": "declares a congruence rule or an entailment between relations. Argument: the relation as an Isabelle/HOL term, e.g. `λx y. [x = y] (mod p)`" }
  },
  "additionalProperties": false
}
```

The descriptions are D12's. None can stand beside a `$ref` (F8). `LongStatement` is today's name
(THEOREM.md §2); CONCEPT_NODE_PLAN.md renames it `Statement` (its D25).

`cong_rule` (D20) is the third mark above, a string, the relation (D8). The lemma's `kind` stays
one of the four commands.

A relation is registered by a lemma or an axiom `equivp t` marked `cong_rule` with the relation
(D20); it needs no field besides `cong_rule`.

An item of a concept's `assumes` refers to `Attributes` too (D11), in the concept node's schema,
which is CONCEPT_NODE_PLAN.md's.

## 4. The backend (this session's)

- **B1. Emission.** The attributes follow the name in the node's own command:
  `lemma subgroup_is_group [simp, concept_intro]:`; `assumes l_one [simp]: "…"`. Without one, no brackets.
  - (this session's) In one fixed order, on a lemma and an axiom alike: `simp` (D4); then the
    recorded text (B7): what `cong_rule` is written as, `cong "R"` or `simplifier_relation "R"`
    (B8), or what `concept_rule` is written as, either with `rule_format` at its head where it
    has it. On an axiom `simp` is written in the binding and the rest is answered by TAT's
    function, which the concept package appends after the written attributes (`declare'`, B8),
    so this order is the one evaluated (the session "TAT concept", 2026-12-14). `rule_format`
    after `simp` costs nothing: HOL's `mksimps` opens `⟶` and `∀` already (simpdata.ML,
    `mksimps_pairs`).
  - A lemma marked both `concept_rule` and `cong_rule` has both written, `concept_rule`'s first.
    No fact is both kinds of rule, so Isabelle refuses one of them, with its own message
    (2026-12-18 06:22:04: 「可以」).
- **B2. Evaluated as emitted.** The evaluation gives the attributes to the same command, in its binding
  (`Specification.theorem_cmd`, TAT_Theorem.ML), and runs no `declare` after it. In a concept's block the
  two differ: a `lemma` with its attributes is one row of the concept's table of facts, a later `declare`
  another row without a name (`CONCEPT_E_IMPORT_PLAN.md` 5.3).
- **B3. The recognition needs the theorem**, which exists once the goal is admitted. So where
  nothing is recorded (D19), a node marked `concept_rule` is evaluated in three steps: the command
  is run without the rule's attribute, as a probe; on the probe's state, which is never written into
  a slot, the goal is admitted, and on the theorem so made TAT recognises the kind (D7, D15), makes
  the check of D14, and answers the attribute's text, with D14's notice where that
  check finds two to ten rules, or the refusal; then the command is run with the attribute.
  - The probe runs without any attribute, `simp` and `cong_rule`'s too, so that the fact is
    registered nowhere when it is checked: as a simplification rule it could prove its own
    conclusion in the search (2026-12-18 06:22:04: 「可以」).
  - This is `TAT_Proof_Obligation.decide` (COMMON.md §3; TAT_Proof_Obligation.ML), the helper
    `LiftDefinition` decides `(code_dt)` with: a command run as a probe, a question asked of the
    probe's state, the command run with the answer. It is generalised from a `bool` to any value,
    the value the probe runs with becoming an argument: `true` for `LiftDefinition`, no attribute
    here. The notice travels in the value beside the text; the command reads the text alone. No
    second probe is written.
  - The command `decide` runs, as the probe and with the answer, is THEOREM.md §6's `open_goal`
    with the attribute's text as an argument: the `lemma` transition, then the checks of undeclared
    and of unused variables on the open goal. So their refusals come before any recognition: a
    misspelt constant, which Isabelle reads as a variable, draws the sentence of an undeclared
    variable and not the advice to drop the mark.
  - With a text recorded for `concept_rule` (D19), `decide` is given it: the command is run with
    it, with no probe, no recognition and no check. An attribute acts when the goal is admitted,
    after `open_goal` has answered. So under a record `open_goal` tries the admission on a state
    of its own, as `LiftDefinition` tries it on its probe's state; where Isabelle refuses there,
    it decides again, as with nothing recorded. A lemma marked `concept_rule` is so admitted
    twice at every evaluation, with no recognition and no search.
  - A lemma marked `cong_rule` goes through `decide` too, at every evaluation: what the mark is
    written as depends on its statement (B8). It has no trial admission. (this session's, from
    the review of 2026-12-14, matter 6) `decide` is generalised further: where the answer equals
    the value the probe ran with, the probe's state is kept and the command is not run again,
    as CONCEPT_NODE_PLAN.md §3 does for the concept node. The probe runs with the recorded
    text, so such a lemma opens its goal twice only where the answer changes. `LiftDefinition`
    saves a run with it; COMMON.md §3 and LIFT_DEFINITION.md §6 are corrected when this is
    built, and COMMON.md §5 then names this kind beside the recorded choices: a text computed
    from the authored fields as read, at every evaluation, recorded for the file alone.
  - An unmarked lemma has no probe; its hint is D9's.
- **B4. A refusal.** A node whose mark fits no kind, or that the check of D14 finds covered, or whose
  attribute Isabelle refuses, is `CannotEvaluate` with the messages (COMMON.md §3): the line
  `(invalid statement)`, no proof constructed until the node is amended. A text recorded for
  `concept_rule` that Isabelle refuses draws no refusal of its own: the evaluation decides again
  (D19), and the node is refused only where that decision refuses it.
- **B5. An amend of `attributes` alone keeps the proof.** `attributes` is no part of `goal_structure()`
  (THEOREM.md §4): the goal is the same, and a fact's attributes take effect after its own proof.
- **B6. Strict mode.** Every forest theory has `concept_strict_mode` on (CONCEPT_NODE_PLAN.md D11).
- **B7. What is recorded.** `Theorem` gains two recorded fields, `concept_rule_attribute` and
  `cong_rule_attribute`: the Isabelle attribute written for each mark, as the text that stands in
  the brackets after `simp`: `concept_intro!`, `cong "eqm p"`, `simplifier_relation "eqm p"`,
  with `rule_format` at its head where the rule form differs from the statement (D15). A
  `cong_rule`'s relation is the agent's text (D8); which attribute carries it depends on the
  statement (B8), and the file is written from the record.
  - Two fields, not one (the owner, 2026-12-18 06:22:04: 「可以」, of this session's report): the
    one is decided once and run again as recorded, the other computed at every evaluation, and
    the ML must tell them apart to try the first alone.
  - `concept_rule`'s text is a recorded choice of COMMON.md §5 (D19), as `LiftDefinition`'s
    `with_code_dt` is (LIFT_DEFINITION.md §1, §6): decided by the first evaluation that goes
    through and run again as recorded by every later one, until Isabelle refuses it and the
    evaluation decides again, as `monos` is. `cong_rule`'s text is computed at every evaluation
    (D19, B8).
  - `None` on a node with neither mark, which has nothing to decide; on a fresh node, on the one
    an amend makes, and after evaluations that all failed. The field is carried in the message;
    stored, a file being written from a loaded forest (COMPILATION.md §3), and read back with
    `rows.get`.
  - `open_goal` yields the text, and the notice of D14 where there is one. `record_from_evaluation`
    stores the text and answers the notice as the `Ready`'s message (COMMON.md §3), as `Typedef`'s
    does; the notice is not recorded, so it is given by the evaluation that decides and by no
    later one.
  - B1 writes `simp` where the mark is set, then this text. After a refusal the text stays what
    the last evaluation that went through recorded, which `can_emit` keeps out of a file.
- **B8. A relation's fact** (D20). Not designed; what follows from the decisions, and what is to
  be found.
  - On a lemma marked `cong_rule` TAT looks at the statement where the goal is open
    (`open_goal`, B3), before any admission, and writes `[simplifier_relation "R"]` where it
    concludes `equivp t`, `[cong "R"]` otherwise, `R` the agent's text. It asks at every
    evaluation (D19): the recorded text is the value `decide`'s probe runs with, so where the
    answer is the same the probe's state stands and the goal is opened once (B3).
  - (this session's) The recognition is one ML function of a context, a proposition as a term
    and the agent's text `R`, which answers the text to write: `simplifier_relation "R"` where
    the conclusion of its rule form (`Object_Logic.rulify_term`, D15), under `⋀` and `⟹`, is
    `equivp t`, `cong "R"` otherwise, either with `rule_format` at its head where the rule form
    differs from the proposition (D15). So `Theorem` and the `concept` node take one text from
    one function (the review of CONCEPT_NODE_PLAN.md, 2026-12-14). Written and run as a probe
    (F29). A lemma gives it its statement: the premises assumed in the open goal's context, then
    the goal; an axiom the proposition as read in the concept's declaration. For the choice of
    attribute only the conclusion counts, so the stored `C ?𝒮 ⟹ …` would answer the same.
    Whether `R` is `t` is the attribute's check (D20).
  - (this session's) The command reads the text in brackets by `TAT_Mixfix.read_attribs`, the
    reader of `Define`'s attributes moved where `Theorem` loads after it, as the file has it
    (B2): `R` is quoted as Isabelle's string, and read back it is the agent's text (F29).
  - The function is `TAT_Theorem.cong_rule_text`.
  - On an axiom: the concept is declared once (the owner, in the session "TAT concept",
    2026-12-14 11:05:11: 「concept 是我们自己写的，完全可以要求 concept 那边为我们的 TAT 定制一个接口，
    就不需要跑两次了」), by `Concept_Package.declare'` (contrib/concept bf6a5f9; its interface is
    CONCEPT_NODE_PLAN.md §3, D63). It asks TAT, for each axiom after it is read and before any
    attribute is evaluated, what to append after the written attributes. TAT's function is
    called there for an axiom marked `cong_rule`, found by the axiom's name, as on a lemma, at
    every evaluation; `cong "R"` is not written in the binding. An axiom without the mark is
    answered nothing. `declare'` gives the callback the axiom's name (`contrib/concept` ef24902,
    asked of concept A1 by the session "TAT concept" on 2026-12-14). The answer is recorded in the `concept` node's
    `rule_attributes`, one entry per axiom, for the file alone (D19).
  - What Isabelle refuses of the registration is the node's refusal with Isabelle's messages
    (B4): a relation of no registrable shape (F24), a relation that is not the statement's
    (D20), a condition that mentions a variable not in the relation, a relation whose converse
    is registered.
  - A generic lemma `equivp R ⟹ equivp (list_all2 R)` marked `cong_rule: "list_all2 R"`
    registers `list_all2 ?R` under its condition; a condition that fails costs 130 to 280 µs
    where the relation would be used (F24).
  - An axiom's `simp` needs no step of its own: it is in the binding of the concept's one
    declaration (F22).

Nodes without attributes, and why. `Define` keeps `auto_reduction`: it declares the defining equations,
not a fact the agent named, by a different command for `definition` and for `fun` (DEFINE.md §5).
`Inductive`'s rules: what people write there is `intro` and `elim`, outside D2. `Datatype`, `Record`,
`Typedef`, `QuotientType`, `LiftDefinition`: their facts are Isabelle's, declared by its packages. A
premise of a `lemma`: it acts in that lemma's proof alone. `concept_instance`: the command takes no
attribute on a condition, and the concept package gives the instance's facts theirs
(CONCEPT_INSTANCE_NODE_PLAN.md §3, reviewed 2026-12-23).

## 5. Open

What waits for the owner: nothing. What waits for other sessions: nothing. The sentences of O3 and
O10 that D20 does not touch are settled. The lookup is QUERY_TOOLS_PLAN.md's (O10).

- **O17. Which relation the argument of `cong_rule` is, for a rule that concludes an equation:
  settled, the guide says nothing of it.** A rule for a predicate that respects the relation
  concludes an equation, `[x = x'] (mod p) ⟹ (p dvd x) = (p dvd x')`; its argument is the
  relation of its premise, not `=`. The owner (2026-12-14): 「能报错给 agent 的话我认为比起
  instruction 里模糊地写更加具体，更加易懂」. extended cong refuses `[cong "(=)"]`, which is
  `[cong]`, on it with a message that names the right relation (simplifier.ML, `rewrites_by`;
  read in the source at 1c0b672, not run): ``This congruence rule rewrites by the relation
  "λx y. [x = y] (mod p)": declare it with [cong "λx y. [x = y] (mod p)"]:``, then the rule. On a
  rule that concludes the relation, `concludes`: ``This congruence rule concludes a statement of
  the relation "…": declare it with [cong "…"]:``. On a relation that fits neither,
  `no_rewriting`: ``Neither the conclusion nor a rewriting of this rule is a statement of the
  relation "…":``. Whether TAT passes these as they are is O16, point 11.
  - These messages come whether or not the relation of the premise is registered yet: a
    declaration reads such a premise by its shape (D20, "Order"; 51cb67c).
- **O18. What the review of 2026-12-14 puts to the owner**
  (ai-artifacts/review/attribute_plan_2026-12-14/review.md, never committed). Each is a fact in
  the code that shows a ruled design or an approved text false as written.
  1. A congruence rule that also rewrites by a second relation not yet registered (D20,
     "Order"). Sent to the session "extended cong" on the owner's order (「你把这个问题反馈给
     extended cong，责怪它为何不提醒我」); ruled there 2026-12-14 14:49:08 and built (51cb67c): a
     declaration reads such a premise by its shape. The order is free for every relation, a
     concept's axioms need none (D11), and O17's message comes before the registration too.
  2. A preorder on its own (D13). A preorder on its own does nothing: it lacks its own
     congruence rule, which concludes an equation, false for a relation that is not symmetric
     (F24). Ruled 2026-12-14 14:19:45 and 14:21:19: the guide names equivalences alone, its
     text approved (D13), and TAT does not recognise `partial_preordering t` (D20, B8).
  3. A lemma `equivp t` whose `t` cannot be registered (D20). Ruled 2026-12-14 15:43:50: a fact
     `equivp t` registers only where the agent marks it `cong_rule`, and Isabelle's refusals are
     passed on (D20); unmarked, it is an ordinary fact.
- **O16. What D20 leaves to settle**, as put to the owner on 2026-12-13, ruled one by one. Each
  open point carries this session's recommendation.
  1. Void with the node, but for a fact name taken already, Isabelle's to refuse (D20).
  2. Settled without a ruling here: a condition on a relation's parameters is never refused
     (D20, F13). The
     owner asked whether the prover is the fallback for the conditions of a relation
     (2026-12-13 15:23:54: 「默认的 fallback solver 不是 Isabelle system simplifier 吗？」), had this
     session ask the session "extended cong" (15:45:47: 「好」), and made it so there (F24).
  3. Ruled: `cong_rule` is a mark, and its description (D20); with it the other mark is named
     `concept_rule` (D21), its description narrowed (D12), and every sentence that names it
     rewritten (O3, O10).
  4. Ruled: an axiom carries `cong_rule` (D11), and a relation of the concept's own components
     is registered by an axiom `equivp eq` of its header marked `cong_rule` (D20). The owner
     rejected a way round
     that makes the agent restate a rule (2026-12-14 06:13:31: 「太绕了，不能接受」).
  5 to 8, 10. Void: they were the relation node's texts (D20).
  9. Ruled: the guide's second section (D13). A relation is a constant or a fixed variable
     applied to arguments, the two related terms among them (F24): `λx y. x mod p = y mod p`
     cannot be registered, `λx y. [x = y] (mod p)` can; the draft does not say so, Isabelle's
     message telling it where it arises.
  11. Ruled: the refusal of a `cong_rule` is extended cong's message (O3); an axiom refers to the
      one `Attributes`, its `concept_rule` ignored (D11, the owner's ruling of 10:30:37, after an
      object of the axiom's own had been ruled at 10:03).
      - What the object of the axiom's own would have cost (09:11:29). Counted with o200k on the compact JSON
        of the two marks' fragments, not run (`ai-artifacts/probes/relation_node/attr_tokens.py`): Claude Code, which
        pays a shared definition once (F8), 233 against 162 tokens, +71 (about +120 of Claude's
        input at the ratio of the 2026-12-11 measurement, 7,237 input for 4,203 o200k); Codex,
        which expands each `$ref` in place, 222 against 280, −58, the axiom's copy losing
        `concept_rule`.

- **O1. A loop found at a declaration is no error in strict mode** (the owner asked on 2026-12-10;
  F9). (this session's) TAT does nothing of its own: the notice is a warning, which D10 keeps from the
  agent. The package ends such a loop soundly after one round (F12), the one remedy its notice names
  is the attribute `extract_concepts`, which TAT does not offer, and an error would fall on the
  declaration whose fact first meets the rules, which need not be the rule's own. Whether the package
  makes it an error is the concept sessions' to take to the owner, not TAT's.
  - The concept side settled the same for every case D10 does not name, a concept's or an
    instance's declaration and a fact in a proof: the loop's notice and the line of the limit are
    handed to no agent, by TAT or by AoA (the session B3, 2026-12-12, by a Fable agent under the
    owner's delegation of 14:07:54, 「全部交给 Fable agents 去决策」; its notes
    `MLML/ai-artifacts/concept_B3_open_items_2026-12-12/fable_decisions/F3.md`, item 38).
  - The package keeps the loop's notice and the line of the limit warnings in strict mode too: the
    concept side's decision, not the owner's own word (the session B3, 2026-12-12, by a Fable
    agent under the owner's delegation of 15:41:21 to the concept sessions, 「遇到问题就交给 Fable
    agents 决策」; the same directory, F4.md, matter 3). So an agent never hears of a loop found;
    the concept sessions keep that among the costs the owner has not signed.
- **O11. `simp` on a lemma that states a relation not yet registered**: settled, with nothing of
  TAT's. `simp` is written with no recognition, and no test
  by shape tells a relation from a predicate (`a ≤ a + 1`, `P a b`). (this session's) TAT does
  nothing of its own, the session "extended cong" agreeing.
  - The package connects the two: the registration of a relation picks up the `[simp]` statements
    declared before it that state the relation, also in a locale and its interpretations. So `simp`
    and the registration have no order, and TAT writes `[simp]` wherever the agent marks it.
  - The owner left it to the session "extended cong" in that session (2026-12-11: 「这个交给你自决了」).
    Committed and pushed on 2026-12-11: Isabelle2026/extended_cong de6c6a8, tests in the feature
    repository 8644411.
  - Not covered: a `[simp]` statement and a registration that meet only at a theory merge, which the
    owner accepted (「可以接受」); `⟶` as a relation; for a fact with outer `⋀` parameters, a
    `simp del` after the registration, which does not find the rule picked up.
- **O2. The first step of D7, what is left.** The function is concept B1's, in `contrib/concept`
  since 8154860 (2026-12-16): `Concept_Reasoner.rule_attribute: Proof.context -> thm ->
  rule_attribute option`, with `datatype rule_attribute = Concept_Intro | Concept_Extraction`. TAT
  gives it the theorem in rule form (D15) and adds the `!` itself (D6).
  - The package exports one function answering which attribute to write, or neither with its texts
    (the owner allows the request, 2026-12-10 11:02:41; O9). The package has no such place today: the
    two attributes alone combine `check_rule` and `check_extraction`. Concept B2 advises it, since the
    classification changes soon (the entailment `C ?S ⟹ D ?S`, forward-use rules) and a composition
    kept in TAT would go stale without an error.
  - (this session's) Where the function answers neither, the lemma fits no kind and is refused with
    O3's sentence. The package's texts are not passed on: they name the two Isabelle attributes,
    which the agent cannot write. So the function need not return them.
  - (this session's) TAT asks the function only inside step 1: where the conclusion of the rule
    form is a concept fact by the package's own exported test, `Concept_Package.dest_fact`, which
    `check_rule` makes too. Any other conclusion draws D17's refusal and is never put to the
    function, so what it would answer there does not matter: it would take
    `normal N G ⟹ subgroup N G` as `concept_extraction`.
- **O3. The other sentences TAT writes** (those of the check of D14 are in O10). The node is named by
  its kind, without backquotes.
  - "Remove the attribute" names the attribute in every sentence, a lemma carrying up to three
    marks (2026-12-14 05:59:01, 「全部可以」, of the sentences of `concept_rule` as rewritten for D21).
  - `concept_rule` that fits no kind: refused (the owner's sentence of 2026-12-10 14:27:04,
    「赞同报错」; the reminder of `simp`, D17, approved on 2026-12-11 05:44:44; rewritten for D21).
    It is also what a marked lemma draws whose conclusion is no concept fact.
    - On a lemma that carries `simp` already: ``The lemma is not recognized as any concept rule
      that Isabelle can utilize. Remove the attribute `concept_rule`.``
    - On any other: ``The lemma is not recognized as any concept rule that Isabelle can utilize.
      Replace the attribute `concept_rule` with `simp`, or remove it.``
  - A lemma or an axiom marked `cong_rule` that extended cong refuses draws extended cong's
    message as it is, as every refusal of Isabelle's (B4), and no sentence of TAT's (the owner,
    2026-12-14 09:11:29: 「1. 可以」): it names the relation to give (O17), and TAT does not read
    the rule (D16). The drafts written for the relation node and for a relation computed by TAT,
    and the sentence of a concealed relation, are withdrawn.
- **O10. The lookup and the check of D14.** The lookup is the tool `concept_rules`, designed with
  the owner in a plan of its own, ai-artifacts/QUERY_TOOLS_PLAN.md, by the session "TAT query", a
  fork of this session (the owner, 2026-12-11 06:59:44). The check stays with this plan.
  - What the two share: a rule is printed as `name: statement`, or by its statement alone, its
    variables without question marks. One function prints it for both (QUERY_TOOLS_PLAN.md D17,
    the owner in that session, 2026-12-13): the statement of `Variable.import_vars ctxt thm`,
    what the attribute `no_vars` does, which makes a rule's variables free and renames one only
    where the context uses its name already. So at the level of a theory a rule prints as in
    the approved sentences, and in a concept's block the structure of a stored rule prints as
    `𝒮'`, apart from the block's own `𝒮`.
    - The new name comes from `Name.variant`, which starts from `Symbol.bump_init`: a prime after
      a name that ends in a symbol, the letter `a` after any other. So `?𝒮` prints as `𝒮'` where
      `𝒮` is fixed, and `?G` as `Ga` where `G` is.
    - The function takes a context and a rule as the package gives it, its theorem and the name
      recorded at its registration (F17; the package's record `{thm, name: Thm_Name.T}`), and
      gives the name and the statement as two texts. The theorem does not carry the name: the
      package rebuilds an entry's theorem. The context is that of the place, so that one rule
      prints one way.
    - The name is printed by `Proof_Context.pretty_thm_name`, which gives the index, as in
      `C.item_rules(2)`.
    - So the function of the package that the check uses (O9) reports each rule with its
      recorded name.
  - (this session's) The check prints in the context at the lemma's place, that of the probe's
    state after the admission (B3), where the new lemma's own variables are not fixed: a rule
    that names a variable as the lemma does is not renamed for it.
  - The function of the concept package that the lookup needs is that session's to ask for.
  - The check (D14), what is open. What the package can report is F17 (the session concept B2).
    - The function is one of the package's, in `Concept_Fact` beside `host_premise`, concept B1's,
      in `contrib/concept` since 8154860 (2026-12-16; tests `tests/Search/Covering_Test.thy`, run
      again by this session on that day's Concept heap, 86 checks passed, F30's example among
      them; bdb3d07 fixed a lemma whose proof needs an arithmetic equation among its premises,
      reported `Not_Covered` before): `covering: Proof.context -> thm -> covering`.
      The context is that of the lemma's place, the lemma not registered there. It answers one of:
      - `Not_Covered`: not proved without conditions left, or the goal limit stops the search.
      - `No_Rule`: the conclusion is at hand or follows along parent edges; the third sentence below.
      - `By_Rules of rule list`: every rule the proof takes, each once, from the conclusion down, then
        the rules that acted on the way to the facts at hand it takes (D14): extraction rules, and a
        rule about an arbitrary structure that acted forwards. TAT counts them: one, the first
        sentence; two to ten, the second; more, nothing. For a lemma written `concept_extraction`
        the search with every premise only given runs first, and its list is the answer where it
        proves the lemma. The list is a true composition, not always the shortest.
      - `rule` is `{thm, name: Thm_Name.T}`, the name `Thm_Name.empty` for none. Without a name are
        the item rules of a concept, listed in the strengthened form the search uses, and the
        strengthened form that stands for a user's rule.
    - The sentences as written, all three settled: the node named by its kind, without backquotes (the
      owner, 2026-12-10 13:36:55: 「改成 The lemma as a reasoning rule is covered by the rule... lemma
      不需要反引号，之后的也不要」); a rule without a name shown by its statement alone; the mark's
      name as D21 and the attribute named (2026-12-14 05:59:01, 「全部可以」).
      - refused, one rule: ``The lemma as a concept rule is covered by the rule `center_comm: group
        G ⟹ comm_group (center G)`. Remove the attribute `concept_rule`.``
      - the notice, two to ten rules (approved on 2026-12-15 14:05:54): `The lemma as a concept rule
        is redundant and covered by the composition of the following rules:`, then one rule a line,
        then ``Consider removing the attribute `concept_rule`.``
        Each rule's line is indented by two spaces, as the tool `concept_rules` indents its rules
        (2026-12-18 06:22:04: 「可以」).
      - refused, no rule (approved on 2026-12-10 13:39:38): ``The lemma as a concept rule is
        redundant: Isabelle derives its conclusion from its premises without any rule. Remove the
        attribute `concept_rule`.``
- **O8. Attributes on a `concept_instance` node: settled, none.** The node's construct has no
  `attributes` (CONCEPT_INSTANCE_NODE_PLAN.md §3, by the session "TAT ConceptInstance", reviewed
  2026-12-23): the command takes none on a condition, and the concept package gives the instance's
  facts theirs. Nothing is asked of this session.
- **O9. What is asked of other sessions, and when.**
  - Of the session concept B1, two exported functions of the concept package (the owner,
    2026-12-10 11:02:41: 「可以请 concept B1 在 contrib/concept 里写第 1 件的那个导出函数，但最好等我们的
    方案都基本定下来了再去问」): which attribute to write (O2), asked only of a lemma whose conclusion
    is a concept fact; the check of D14 (O10). Asked on 2026-12-13, after the two reviews; their
    names and signatures agreed on 2026-12-15 (O2, O10). Both are concept B1's, the second too, as
    it reads the search, whose code concept B1 keeps. Both are in `contrib/concept` since
    8154860 (2026-12-16), with no measurable cost to ordinary traversals (concept B1's timing,
    within about 2 per cent). The rules bound to a proposition are the lookup's, the session
    "TAT query"'s to ask.
  - Of the session "extended cong": what `Simplifier.rule_kind` answers for a rule of a relation not
    registered, the change of D16 with the session "relation entailment", and the pickup of `[simp]`
    statements at a registration: done (F19, O11). So is the function that reads a relation's text
    as `[cong "R"]` reads it, asked on 2026-12-13 and built the same day (F19), which TAT no
    longer needs.
  - The session "TAT concept" keeps CONCEPT_NODE_PLAN.md, which carries this plan's part for the
    `concept` node by reference (its D51, §3, `rule_attributes`): every mark of an axiom, the one
    declaration by `declare'` (B8), the recall of D18, the guide of D13. The word the agent reads
    for an assumption is `axiom` (its texts). Its file writes an axiom's `for_any` as the
    `assumes` clause's `for`; the proposition B8's function gets is closed by `⋀` either way.
    - The owner told it, 2026-12-14 10:01:58: 「请跟 TAT attribute agent 更新，设计更新了。这部分以
      TAT attribute agent 为准」. On the owner's ruling of 10:30:37 in its session, an item of
      `assumes` refers to `Attributes`, an axiom's `concept_rule` ignored (D11); its `recall`
      prints that mark. Told by this session on 2026-12-14: the rule form (D15), one order for
      lemma and axiom (B1), B8's function answering the text, preorders dropped, a relation's
      fact registering only where marked `cong_rule` (D20).
    - Told on 2026-12-15: since extended cong 51cb67c the order of a concept's axioms is free,
      also for an axiom that rewrites by another relation of the concept's own (D11, D20
      "Order").
  - Of the session "extended cong", 2026-12-14, on the owner's word (07:21:09, 「3. 你发」): the
    rules derived from a fact `equivp t` or `partial_preordering t`. Ruled there the same day
    (D20): HOL's attribute `[simplifier_relation]`, and congruence rules
    taken before their relation is registered; `[cong relation]` is not done. And `[cong "W"]`
    on an entailment into `W` (D8), ruled there at 07:47. All built: 1864d51, tests 266959a.
  - Of the session "extended cong", 2026-12-14 about 15:45, on the owner's ruling of 15:43:50
    (D20): an optional argument `[simplifier_relation "R"]`, read as `[cong "R"]` reads its
    relation and checked to be the relation of the fact, with an error naming both, its wording
    for the owner there. Ruled there 2026-12-15 02:05:12 and built: b1dcbbe (D20).
  - Of the session concept A1, 2026-12-14: the header's order. Answered the same day (F27).
    Asked of it on 2026-12-15 (D11): the same probe with `eq_equiv [simplifier_relation]:
    "equivp eq"` before and after the congruence axioms; an axiom `eqA x x' ⟹ eqB (f x) (f x')`
    marked `[cong "eqB"]` with eqA's `equivp` axiom before and after it, to run again if O18
    point 1 is built; the header through `declare'` with a test callback. Answered the same day
    (F28). Run again on the tree with 51cb67c on 2026-12-15 (F28).
  - The concept design's common file `MLML/ai-artifacts/CONCEPT_DESIGN_INDEX.md` 7.4 names the
    mark `reasoning_rule` and has it write extended cong's attributes; both are out of date (D20,
    D21). Not this session's file.
  - The session concept A1 answered the request below the same day (F23): the registration holds;
    it mends the block's reading of a relation's text; whether `simp` uses the relation it has
    put to the session "extended cong" and forwards the answer.
  - Of the session concept A1, asked on 2026-12-13, for the owner's requirement on a concept's
    block (D20): whether lemmas of a block with `[trans]`, `[cong "R"]` and `[sym]` register the
    relation for every instance of the concept; which text of `R` the block reads, the component's
    short name as the agent writes it in the block or `rxb.rx ?𝒮`; and whether the simplifier then
    rewrites by the relation on an instance. Its commit 7800a3b (2026-12-12; F22) changed how a
    header assumption's attributes are evaluated; this plan rests on it for every mark of an
    axiom (D11's order, B1, B8): what `declare'` appends is evaluated by the same threaded
    evaluation.

## 6. Facts the design rests on

- **F1. How often each attribute is written.** Counted on 2026-12-09 by a script over the heads of
  `lemma`, `theorem`, `corollary` and `proposition` (the list after the name; `declare`, `lemmas` and the
  attributes inside `shows … and …` not counted). Percentages are of the facts with an attribute.

  | | HOL-Algebra | all of Isabelle/HOL | AFP 2026-10-26 |
  | --- | --- | --- | --- |
  | stated facts | 2,677 | 70,555 | 318,796 |
  | with an attribute | 398 | 17,792 | 67,606 |
  | `simp` | 310 (77.9%) | 11,536 (64.8%) | 39,128 (57.9%) |
  | one of `intro`, `elim`, `dest` | 89 (22.4%) | 1,709 (9.6%) | 8,329 (12.3%) |
  | `iff` | 8 (2.0%) | 771 (4.3%) | 2,296 (3.4%) |
  | `code` | 0 | 1,012 (5.7%) | 2,247 (3.3%) |

  In `declare` the AFP writes `simp del` 1,491 times and `simp` 1,246 times.
- **F2. Where the two concept attributes take effect**
  (`CONCEPT_LOCAL_CONTEXT_WARNING_PLAN.md` §3): at the theory level, in a block on a theory, in a
  concept's block and in an instance's context, silently. In a locale or a class they do not, and warn.
- **F20. A variable a backward rule leaves is asked of the facts at hand** (the Fable agent's report of
  2026-12-10, `MLML/ai-artifacts/concept_B2_direction_of_undetermined_rules_2026-12-10/decision.md`; the
  points below verified by the session concept B2 in the code and tests of `contrib/concept` edf6f72;
  nothing run).
  - The search instantiates the variables a rule leaves from the facts in hand, by default
    (`concept_fact_instantiate_rule_variables`). The committed test of this shape:
    tests/Search/Search_Values_Test.thy, rule `sb h g ⟹ sq h r ⟹ grp (k2 h)`, goal `grp (k2 ta)`: with
    both facts in hand no condition is left; with `sb ta tb` alone the condition `sq ta ?r` is left.
  - So for `sub H G ⟹ cgrp (center H)` and the goal `cgrp (center X)`: with `sub X K` in hand, nothing
    is left. Without such a fact `concept_fact` leaves `sub X ?G`; inside `simp` the step is dropped
    and the goal is not proved.
  - Inside a proof the fact that would fire the lemma forwards is the fact that closes the condition
    backwards, so forward use proves nothing more there.
  - What backward use costs: the conclusion is never in hand (not for `blast`, no value for a goal with
    an unknown structure), which the owner accepted for such lemmas on 2026-12-01; one run for values
    at each goal of that key, not measured; the value comes from the hypotheses in force, the
    simplifier's premises and the facts handed to the package, not from a theory-level fact the proof
    does not name.
  - Measured earlier by concept B1, not rerun, on 24 lemmas none of which leaves a variable:
    constructions as `[concept_intro]` proved 106 of 120 calls; all as `[concept_extraction]` 87, in
    over twenty times the time.
  - Not established: no committed test of a single-premise lemma of this shape inside `simp` or
    `auto`; three cases and one build would settle it, on the owner's order.
- **F21. What a forward rule between two relation facts does** (the session concept B2, 2026-12-11:
  read in `contrib/concept` 69110a3 by an agent of its, nothing run; its notes
  `MLML/ai-artifacts/concept_B2_fable_decisions_2026-12-10/checks/relation_rules_facts.md`).
  - With `normal N G ⟹ sub N G` and `sub H G ⟹ grp H` both `[concept_extraction]`, the traversal of
    `normal a b` gives `sub a b`, applies the rules to it again and gives `grp a`, which enters the
    table.
  - Where a fact is traversed: in a proof at every fact only with `auto_concept_extraction` on (off
    by default), otherwise where `simp` or the method `concept_fact` assumes the premise; at the
    theory level only by `[extract_concepts]`.
  - `sub a b` itself is at hand only in a proof's lookup table, and only with that option on or by
    `[extract_concepts]`; never at the theory level, and not where `simp` or the method takes the
    premise apart. A condition `sub a ?G` that a backward rule leaves closes from it only then;
    otherwise the user's `[simp]` lemmas must prove it.
  - The check accepts `x ∈ A ∩ B ⟹ x ∈ A` and `x < y ⟹ x ≤ y`, without a warning. A rule is keyed
    by its whole first premise and fires on every fact that fits, of any type, wherever a fact is
    taken apart. Not measured.
  - With the direct lemma `normal N G ⟹ grp N` alone, `grp a` still comes out; no other extraction
    rule on `sub` fires on a fact `normal a b`.
  - The owner's decisions of 2026-12-02, recorded in `CONCEPT_FACT_ENTRY_PLAN.md` 3.6: the package
    takes `[concept_extraction]` on `normal ?N ?G ⟹ subgroup ?N ?G` where a user wants it (13:25:32:
    「用户想标注 [concept_extraction] 的话是合理的是可以的啊」); closing a condition by such a lemma is the
    simplifier's work (13:22:05: 「既然是用 simplifier，你把 `normal ?N ?G ⟹ subgroup ?N ?G` 注册成
    simp, intro 不就够了吗？」); the concept package keeps no table of entailments between relations.
- **F18. What the check of an extraction rule accepts** (`contrib/concept` 9fa8d15, concept_reasoner.ML,
  `found_in_conclusion`). It walks the conclusion, opened at its connectives and quantifiers. A term
  there is fine when it occurs in the first premise, when it holds no variable, or when it is a field or
  a view applied to a term that is fine; a variable of the first premise applied to arguments is read
  through to its arguments. Any other term is one the first premise does not contain: `center H` in
  `sub H G ⟹ cgrp (center H)`, `ff x` in `gr x ⟹ gr (ff x)`. With one such term the lemma is not
  accepted: an error in strict mode, its text naming `concept_intro` where the lemma can be used
  backwards. The reason: a forward rule runs on every fact its first premise fits, and one that makes a
  term its premise lacks makes a new structure each time, on which rules run again
  (`CONCEPT_FACT_ENTRY_PLAN.md` 3.6).
- **F3. Their refusals**, for example
  `A concept_intro rule cannot have a conclusion that is not a concept fact. The conclusion of your rule
  must have the form "concept_predicate structure"`, and, where the check of `concept_extraction` does not
  accept a lemma, `A concept_extraction rule cannot have a conclusion containing a term that its premise
  does not contain. Please declare your rule [concept_intro] instead` (`contrib/concept` 9fa8d15,
  concept_reasoner.ML: `check_rule`, `refuse_extraction`, `check_extraction`; the last is exported, the
  first is not).
- **F4. Attributes on a header assumption of a concept.** The command takes them
  (concept_package.ML, `val assumption`); what only declares acts on the assumption's stored global
  form, `C ?S ⟹ …` (`CONCEPT_A_DECLARATION_PLAN.md` 2.3; how they are evaluated: F22).
  - `simp`. By itself the package adds a rule `C ?S ⟹ A ≡ True` for an assumption `A` that has no premise
    of its own, is not a concept fact, and mentions the structure. For an equation that rule proves the
    equation and does not rewrite by it; an assumption with a premise, such as a monoid's
    `x ∈ carrier ⟹ one ⊗ x = x`, gets nothing. Such assumptions need `[simp]` written.
  - `concept_intro`. On an assumption that is not a concept fact it is refused (F3). On one that is, the
    package deliberately makes no introduction rule: the concept's activation list stands in its place
    (the same plan, 2.3, "激活列表").
  - `concept_extraction`. The plans name it as the way to have an assumption's conclusion given forwards
    on every fact `C G` (`CONCEPT_FACT_CONDITION_PLAN.md` §8 item 1). Forward use is not implemented:
    today's code refuses a rule whose first premise is a concept fact (9fa8d15, `refuse_extraction`).
    Substituting every header assumption on every concept fact is the cost of a locale the owner wants
    the concept mechanism to avoid (`CONCEPT_FACT_ENTRY_PLAN.md` 3.5, 2026-12-01).
- **F5. The cost of registering every theorem of `concept_intro` shape**, measured by the session concept E
  on 2026-12-03 on seven algebra libraries (recorded in CONCEPT_NODE_HANDOFF.md): 39.2% to 54.9% of the
  import time goes there, against 1.3% to 3.3% with the theorems marked by hand at the theory level.
- **F6. What `concept_export` does** (`CONCEPT_E_IMPORT_PLAN.md` 5.3): a lemma of a concept's block with it
  gets a named copy at every place the concept is imported, such as `int.group.inv_closed`, whether or not
  the copy is needed there. Without it no lemma of a concept TAT writes has a name on an instance; a proof
  cites the general `group.inv_closed`, which carries the premise `group ?S`.
- **F7. Outside D2 by this session's reading, not ruled one by one**: `iff` (`simp` has most of its
  effect), `code` (TAT has no command of code generation), `split`, the named collections of single
  libraries, `mono` and `transfer_rule` (their nodes supply them), `case_names` and `consumes`,
  `concept_import_simp` (it marks facts that exist already).
- **F8. A description beside a `$ref` is read on one client only.** Measured on 2026-12-10 by the session
  "TAT concept" (Claude Code 2.1.341, Codex 0.175.0, real calls): Claude Code shows the model the
  description beside the `$ref` and the definition's own; Codex puts the definition in the `$ref`'s place
  with the definition's own description and drops the one beside it. A description of `Attributes` and of
  each field in it is read on both.
  - What a shared definition costs, measured on 2026-12-11 by the session "TAT framework" with real
    models (`ai-artifacts/probes/ref_tokens/REPORT.md`): on Codex every `$ref` that is not recursive
    is expanded before the model reads the schema, so a definition is paid once for each place that
    refers to it, as a copy in place would be; on Claude Code a shared definition is paid once.
- **F9. What strict mode turns into an error, and what it does not** (`contrib/concept` 9fa8d15, every
  place that reads `concept_strict_mode`): a `concept_extraction` its check does not accept; a `lemma` in a
  concept's block whose name hides a fact of the concept; a rewriting of an instance that stands inside a
  conjunction. The notice of a loop found by assumption destruction and the line that concept extraction
  stopped at its limit are warnings in both modes; no plan read says otherwise. Under D10 an agent whose
  rule causes either hears nothing.
- **F11. What `!` claims and does** (the session concept B2, 2026-12-10). A `[concept_intro!]` rule is
  safe: its premises hold if and only if its conclusion does; without `!` they are only sufficient.
  - The search: a step by a `!` rule adds no leap of its own, one without adds 1
    (`CONCEPT_FACT_SEARCH_NO_EXTENSION_PLAN.md` 5.4; `concept_fact_max_leaps` is 20), and a nearer
    solution replaces a farther one.
  - A wrong `true` never harms soundness and does harm proofs: a wrongly safe rule can replace the right
    solution and leave the goal with conditions that do not hold; and `concept_instance` leaves an
    obligation whole only where a `!` rule applies, then uses safe rules alone, so the user can get an
    obligation that cannot be proved where the definition's axioms could.
  - On a rule that ends as `[concept_extraction]` it is ignored: extraction rules carry no such mark.
  - In the concept package's tests 92 of 650 uses of `concept_intro` carry it.
- **F12. The notice of a loop is sound and not complete** (the session concept B1, 2026-12-10; its plan
  `CONCEPT_DESTRUCTION_ENDING_PLAN.md` §5, its proofs
  `ai-artifacts/concept_loop_detection_final_report_2026-11-29.md` 2.4 to 2.10).
  - Proved: when the notice is printed the run without a limit never ends; on a run that ends by itself
    the detection never fires and changes nothing. Of the three ways a fact grows, growth of a type is
    argued, not proved. Measured: 464 pairs of runs that end by themselves, no notice, the same result.
  - Proved: no detection is both sound and complete; real loops go unfound and end at
    `concept_extraction_limit`.
  - A loop found runs one round: the facts of later rounds are not made. The owner accepted this on
    2026-11-29.
  - Under strict mode the commonest looping rule, `gr x ⟹ gr (ff x)` as `[concept_extraction]`, is refused
    at its own declaration. Loops still reach a strict theory through a rule declared in a flex-mode
    theory it imports, and through shapes the check accepts, such as `rel f x ⟹ rel f (f x)`. Measured
    by concept B1 on `contrib/concept` 2c17fd0: the notice then falls on the declaration whose fact first
    meets the rules.
- **F13. What registering a relation takes** (`EXTENDED_CONG_PLAN.md` 3.1 to 3.5; extended cong
  1864d51). TAT writes none of these attributes itself: `[simplifier_relation]` makes them (D20).
  - The reflexivity theorem with `[cong "R"]` registers the relation. A transitivity rule that
    fits is looked up where the relation is used; without one the relation is registered with
    the warning ``…: missing transitivity rule``.
  - A symmetry rule is not required and has no order: it is searched among the `[sym]` rules of the
    context in use where a rule of the relation is turned round (D16; be184db).
  - A rule `[cong "R"]` before `R` is registered is stored with a warning and used from the
    registration on; so is a rule with a premise of another relation not registered, read by
    its shape, a warning given for each such relation (51cb67c; D20, "Order").
  - What is refused (`check_registration`): a relation of no registrable form, a relation whose
    converse is registered, a condition that mentions a variable not in the relation, and every
    fitting transitivity rule having such a condition.
  - A cong rule concludes `R (f t₁ … tₙ) (f u₁ … uₙ)` with the same `f`, a constant or a fixed variable,
    on both sides; each argument has at most one premise. A premise `R y y` or `y = y` of an
    argument `y` that stands unchanged on the right is a condition, however `R` is read
    (extended cong ecbb985, 2026-12-15): so a rule `tq x x' ⟹ tq y y ⟹ pl x y = pl x' y`,
    refused under `[cong "(=)"]` with O17's advice, is taken under `[cong "tq"]`.
  - The relation must be reflexive and transitive on the whole type: a condition of the reflexivity
    theorem or of the transitivity rule may mention the relation's parameters only.
- **F19. The function that names the kind of a relation's rule**, which TAT no longer calls
  (D16): extended cong's `Simplifier.rule_kind: Proof.context -> thm -> rule_kind`, its kinds
  (`Transitivity_Rule`, `Symmetry_Rule`, `Reflexivity_Rule`, `Extended_Rule`, `Entailment_Rule`,
  `Ordinary_Rule`, `Other_Theorem`) tried in that order. Committed and pushed on 2026-12-11 (Isabelle2026/extended_cong be184db,
  with the search of the symmetry rule where it is used and the engine's `reads_as_rule` taking a
  relation; tests in the feature repository f1cef81). The terms are the relation to write in
  `[cong "R"]`, with the theorem's schematic variables.
  - Every kind is read from the theorem alone and needs no relation registered; a rule that fits two
    candidate relations is `Other_Theorem`. A rule of equality is one like any other, but a
    reflexivity theorem of an equality is `Other_Theorem`.
  - A congruence rule: the related pair of the conclusion is two arguments of its head that apply one
    constant or fixed variable to the same number of arguments, exactly one such pair; each premise's
    relation follows from the terms it relates, which the conclusion fixes; then the shape checks of
    a declaration.
  - An entailment: the related pair is two variables that are arguments of the head of the conclusion
    and of the head of the last premise; exactly one such pair must pass the engine,
    `Cong_Entailment.reads_as_rule ctxt (SOME R) thm`.
  - A symmetry rule also has the shape of an entailment from the converse, so symmetry is tried first;
    no other two kinds overlap.
  - `Ordinary_Rule` is what stock's `cong` takes, with the same head on both sides, and that passes
    the shape checks of an extended rule (one rewriting per argument, an argument without a premise
    unchanged on both sides), so that `a + b = b + a` is `Other_Theorem`; a real cong rule with a
    hypothesis about a later premise's result is `Other_Theorem` too. The shape checks came on
    2026-12-10 (the owner approved them in the session "extended cong"; its tree fc46234, tests
    834f053).
  - A congruence rule of HOL whose hypotheses are written with `=simp=>` (`ball_cong_simp`, a BNF's
    `map_cong_simp`) is `Other_Theorem`: Pure does not know `simp_implies` and reads the premise as
    a condition. The same rule written with `⟹` is `Ordinary_Rule`. The owner accepted it in the
    session "extended cong" on 2026-12-11; read in the code by that session, its tests to come.
  - `rule_kind` reads a premise by its shape, and so does every declaration with a relation
    written since 51cb67c (D20, "Order"). There `R u t` gives `Other_Theorem`, before an
    extended rule of the converse.
  - Its test cases: contrib/extended_cong, tests/hol/Extended_Cong_Test_Rule_Kind.thy.
  - For a rule of a relation not registered (`tu` not registered, `ru1` registered; reported by the
    session "extended cong", its tests passing on cslh19):
    - `tu G x x' ⟹ tu G (fo x) (fo x')`: `Extended_Rule (tu G, {unregistered = [tu G]})`;
    - `tu G x x' ⟹ ru1 G (fo x) (fo x')`: `Extended_Rule (ru1 G, {unregistered = [tu G]})`;
    - `ru1 G x y ⟹ tu G x y`: `Entailment_Rule (tu G, {registered = false})`;
    - `tu G x y ⟹ ru1 G x y`: `Entailment_Rule (ru1 G, {registered = true})`, and `[cong entailment]`
      takes it, the engine using it from its declaration on.
- **F22. How an attribute written on a header assumption of a concept is applied** (`contrib/concept`
  7800a3b, concept_package.ML, `define`, as its author, the session concept A1, reported it on
  2026-12-12; this session read the commit and its tests,
  tests/Declaration/Header_Attribute_Test.thy, on a tree that has extended cong).
  - The attributes of all assumptions are evaluated in the header's order by one evaluation that
    threads one context through them: an attribute finds what those of the earlier assumptions
    declared. What only declares is then applied to the theory in the same order.
  - That evaluation meets each assumption as it is written: the structure `𝒮` fixed, `C 𝒮` an
    assumption of the context. An attribute that changes the theorem (`rule_format`) acts on the
    assumption's own premises and variables. The theorem and the arguments of the attributes left
    on it then leave the context by one export: `𝒮` becomes `?𝒮` and `C ?𝒮` the first premise.
  - What is stored, and what a declaration is applied to in the theory, is that global form,
    `C ?𝒮 ⟹ …`: the `rule` of the assumption's component, which `Concept_Package.the_concept` gives.
    The transitivity rule the theory has is the stored theorem (its test T10).
  - The arguments are read as the header's text is: a component's short name means the component
    (`rx` is `rxd.rx 𝒮`), `𝒮` the structure, a long name itself; a name the header does not know
    stays a free variable. The concept's own notation is not registered there: the hook that
    registers it (`Declared`; concept_notation.ML, `declared`) runs at the end of `define`.
  - `[cong "R"]` reads its argument in pattern mode (`read_relation`: `Proof_Context.mode_pattern`),
    which takes a variable written with a question mark. `[cong "rxd.rx ?𝒮"]` is accepted and
    kept as written; so are `[cong "rxd.rx 𝒮"]` and `[cong "rx"]`, the forms an agent writes,
    kept as `rxd.rx ?𝒮`. A reflexivity assumption before its `[trans]` assumption was refused at
    7800a3b; since extended cong 1864d51 it is registered with a warning (F13).
  - The package's tests T15 and T16 pin a header whose axioms carry `[trans]`, `[cong "…"]` and
    `[cong entailment]`: accepted. On an axiom marked `cong_rule`, TAT's function answers
    `cong "R"` or `simplifier_relation "R"` with the agent's text, and `declare'` appends it
    after the written attributes (B8).
  - A reflexivity axiom of a relation in which the structure does not occur is refused, the
    declaration with it: stored, its condition `C ?𝒮` mentions a variable outside the relation
    (T11; F13).
  - A declaration that refuses a theorem without premises refuses such an assumption, `sym` among
    them; a symmetry axiom has a premise.
- **F23. A relation declared by the lemmas of a concept's block** (run by the session concept A1 on
  2026-12-13, concept tree 273685c with `contrib/concept` 4c3a37a; its probe and outputs
  `MLML/ai-artifacts/concept_A_prototype/tat_block_probe/`). In the block of a concept with the
  components `rx` and `f`: the transitivity rule with `[trans]`, the reflexivity theorem with
  `[cong "…"]`, the symmetry rule with `[sym]`, and `rx x y ⟹ rx (f x) (f y)` with `[cong "…"]`.
  - With the relation written `cc.rx ?𝒮`: accepted. After the block `cc.rx S a b` is a statement
    of a registered relation for an arbitrary structure `S` and for an instance of the concept;
    the stored congruence rule is an extended rule; in the block the relation is registered too.
  - Written `rx`, or `cb.rx 𝒮`: accepted since `contrib/concept` 22c7d64 (concept A1,
    2026-12-14): an attribute's arguments now leave the block with its theorem, and the theory
    and every level register the same relation. So the text the agent writes in a block is read
    as written. Still refused: `declare foo [cong "rx"]` on a fact taken by name in a block,
    which needs `[of_concept _, cong "rx"]`; TAT writes no `declare` for the agent.
  - The same lemmas at the theory level with the premise `cd G`: registered, an extended rule.
  - With these lemmas alone `simp` does not prove `rx a b ⟹ rx (f a) (f b)`, in the block, under
    a premise `C G`, for an instance, or in that control; it does prove `rx a a`. Two things are
    missing, and both are needed (the session "extended cong", run on plain HOL at 000578f, its
    probe `MLML/ai-artifacts/extended_cong_prototype/phase4_one_rule/own_cong_probe/`: neither
    alone proves it, both together do, under a premise `cd G` and for an instance). Both are
    met since: the prover proves the conditions, `concept_fact` among its solvers (1c0b672;
    F24); the relation's own congruence rule comes from `[simplifier_relation]` (1864d51, D20).
- **F24. What a registered relation needs before `simp` rewrites by it** (extended cong's README,
  "Congruence rules", "Registering a relation", "Conditions", read on 2026-12-13; F23's run).
  - Which terms can be registered at all (`relation_refusal`, simplifier.ML; run by the session
    "extended cong" on 2026-12-13 at 000578f, its
    `MLML/ai-artifacts/extended_cong_prototype/phase4_one_rule/own_cong_probe/forms/`). The
    statement `R x y` must be a constant or a fixed variable applied to arguments, among which
    `x` and `y` each stand once, as whole arguments, the others not mentioning them.
    - Registered: `λx y. [x = y] (mod p)`, which is `λx y. cong x y p`; `eqm p` after
      `definition eqm p x y ⟷ x mod p = y mod p`.
    - Refused: `λx y. x mod p = y mod p`, with ``Bad relation "λx y. x mod p = y mod p": x and y
      must be arguments of its head (=), each occurring nowhere else``.
    - An abbreviation does not help, being unfolded when the text is read. So a relation that is
      not of this form needs a constant defined for it first; the other head is a fixed
      variable, as a locale's parameter.
  - The relation's own congruence rule, `G = G' ⟹ eqs G x x' ⟹ eqs G y y' ⟹ eqs G x y = eqs G' x'
    y'`, declared `[cong "eqs G"]`. Without it the two sides of a statement `l R r` stand at `≡`
    and are not rewritten by `R`, so a congruence rule of an operation is never chosen.
    `[simplifier_relation]` derives it on `equivp t` (D20); on `partial_preordering t` none
    exists: it concludes an equation, since the root of a goal is a position of `≡`, and
    `x ≤ x' ⟹ y ≤ y' ⟹ (x ≤ y) = (x' ≤ y')` is false (`0 ≤ 1`, `0 ≤ 0`, but `0 ≤ 0` is true and
    `1 ≤ 0` false). A preorder would need the goal `x ≤ y` replaced by the stronger `x' ≤ y'`,
    an implication, with `y` rewritten against the direction of `≤`: no form of extended cong
    today (measured by the session "extended cong" on 2026-12-13: a relation `S` that is not
    symmetric, `g` monotone, `S a b ⟹ S (g a) (g b)` not proved, with or without an entailment
    into an equivalence).
  - The conditions of the reflexivity theorem and of the transitivity rule are proved as every
    condition of a congruence rule: by the first condition solver of the simpset that accepts
    it, else by a rewriting at its root, else by the prover. Where one is not proved the relation
    is not used there, without a message. So `simp` uses a relation with the condition `0 < p`
    wherever it proves `0 < p`: from a hypothesis `0 < p`, from `2 < p`, for a literal `7`
    (Isabelle2026/extended_cong 1c0b672, tests `contrib/extended_cong` 5553def, by the owner's
    ruling in the session "extended cong", 2026-12-14 05:45:06 UTC: 「批准，去掉这个例外」, on this
    session's request; before, such a condition that no condition solver accepted counted as
    not proved). Measured there: about 10 µs with `0 < p` among the hypotheses, 460 µs from
    `2 < p` by linarith, 130 to 280 µs where it fails.
  - For a concept: the facts of a relation declared in a block, or under a premise `C G`, carry
    the condition `C ?𝒮`. It is proved by the prover, whose solver `concept_fact` proves it
    (since 1c0b672; `contrib/concept` b57d72d, 2026-12-14 15:58 UTC, removed the package's own
    entry in the table of condition solvers as needless). Its test
    `tests/Reasoner/Condition_Solver_Slot_Test.thy` keeps the checks that `simp` uses a relation
    of a concept's header, for a structure variable, an instance and the block.
  - What needs symmetry at all (`MLML/ai-artifacts/EXTENDED_CONG_PLAN.md` 3.1, 3.2, and its cost
    7.4 item 6, which the owner signed on 2026-12-09). The engine never uses a symmetry rule: at
    a position of `R` the rewriting by `R`'s rules, the congruence rules that conclude `R`, the
    entailments and the conditions work for any registered relation. Symmetry is needed in two
    places: to turn a rule round (`simp flip:`, an assumption of the wrong direction), and in
    the proof of the relation's own congruence rule, which the user writes. The second is what
    lets a goal, whose root stands at `≡`, come to a position of `R` inside a statement `l R r`.
  - A relation without symmetry (the session "extended cong", 2026-12-13, from the code at 000578f
    and a run, its `own_cong_probe/Preorder_Probe.thy`). Nothing puts the two sides of `l R r` at
    `R`. Registered alone it gives `simp` the rule `R x x ≡ True` and the two reflexivity solvers,
    no more. It is of use through an entailment into an equivalence `W` (`R x y ⟹ W x y`,
    `[cong entailment]`) that has its own rule: at a position of `W` the rewrite rules of `R`
    apply and a congruence rule that concludes `R` is a candidate. That is directed rewriting
    inside the statements of an equivalence, as reduction inside convertibility. In its run
    `W (g pa) (g pb)` is proved from `S pa pb` with the entailment and not without it;
    `S (g pa) (g pb)` is proved in neither.
  - The own rule of an equivalence with parameters (the same answer). `conditions ⟹ R G x x' ⟹
    R G y y' ⟹ R G x y = R G x' y'` is accepted and enough; the parameter is then frozen, the
    declaration warns, and a parameter not in normal form stays so inside a statement. Advised:
    `G = G'` for each parameter, written first, with `R G' x' y'` on the right; the relations and
    conditions name `G`, not `G'`. It is declared `[cong "R G"]`, the relation's own text.
- **F27. A concept's header takes its axioms' attributes in the order written** (run by the
  session concept A1, 2026-12-14, `contrib/concept` 22c7d64; its
  `MLML/ai-artifacts/concept_A_tat_header_order_2026-12-14/`). A header axiom writes its
  attributes between its name and the colon, `eq_refl [cong "eq"]: "eq x x"`. With the axioms
  `eq_trans [trans]`, `eq_refl [cong "eq"]`, `eq_sym [sym]`, the own rule `eq_cong [cong "eq"]`
  and `mult_cong [cong "eq"]`, in this order: the concept is declared; `eq` is registered for a
  structure variable, for an instance and in the block; `simp` proves `eq (mult a b) (mult a' b)`
  from `eq a a'` in all three places. With `mult_cong` before `eq_refl` the declaration is
  refused at `mult_cong`: ``"eq⇘𝒮⇙" is not a registered relation: declare its reflexivity
  theorem with [cong "eq⇘𝒮⇙"] first``, which extended cong's change of 2026-12-14 removes (D20).
- **F28. `[simplifier_relation]` in a concept's header** (run by the session concept A1,
  2026-12-15, concept tree b941e67 with extended cong 5fff633, `contrib/concept` f4ad6e5 and its
  uncommitted `declare'` that passes the axiom's name; its
  `MLML/ai-artifacts/concept_A_tat_simplifier_relation_2026-12-14/`).
  - F27's header with `eq_equiv [simplifier_relation]: "equivp eq"` for the three axioms of
    `eq`, before or after `eq_cong` and `mult_cong [cong "eq"]`: declared; `eq` registered and
    `simp` proving the congruence of `mult` for a structure variable, an instance and the block.
  - Two relations of the concept's own, each by its `equivp` axiom with `[simplifier_relation]`,
    and `f_cong [cong "eqB"]: "eqA x x' ⟹ eqB (f x) (f x')"`. With eqA's `equivp` axiom before
    `f_cong`: declared, and `simp` proves `eqA a a' ⟹ eqB (f a) (f a')` in the three places. After
    it: the concept is refused with ``Bad congruence rule: the argument x' of the right-hand side
    must be the argument x of the left-hand side, or the result of a rewriting of x:``, which
    does not name `eqA`. Run again on the concept tree a77ad6d, which has extended cong
    51cb67c and b1dcbbe, `contrib/concept` 1ab742c (2026-12-15): in either order declared, and
    `simp` proves it in the three places (D20, "Order"). The other runs unchanged.
  - F27's header through `declare'`, `eq_equiv` written without the attribute and a test
    callback adding `simplifier_relation` where the conclusion is `equivp _`: asked of
    `eq_equiv` alone, declared, the relation used, in either order. The propositions reach the
    callback closed by `⋀`, as B8 expects.
- **F29. B8's function, written and run** (this session, 2026-12-15, Isabelle2026/extended_cong
  ecbb985 with its HOL heap, in a raw ML console; `ai-artifacts/probes/cong_rule_text/`, the
  function `TAT_Rule_Attributes.cong_rule_text`; `eqa p x y ⟷ x mod p = y mod p`,
  `app_on A f = f ` A`).
  - The function answers `simplifier_relation "R"` where the rule form concludes `equivp t`,
    `cong "R"` otherwise, either with `rule_format` at its head where the rule form differs from
    the statement. Thirteen statements give the expected text; `equivp R ∧ equivp S` gives
    `cong "R"`. The agent's text is quoted as Isabelle's string (`"` and `\` escaped), and read
    back by `TAT_Define.read_attribs` (TAT_Mixfix.ML loaded on Isabelle2026) the relation's
    token holds it as written, `\<lambda>` included.
  - Without `rule_format`: `[simplifier_relation "eqa p"]` refuses `∀p. equivp (eqa p)` and
    `0 < p ⟶ equivp (eqa p)` (D20's message); `[cong "eqa p"]` refuses
    `∀x x' y y'. eqa p x x' ⟶ eqa p y y' ⟶ eqa p (x + y) (x' + y')` with ``The conclusion is
    not a statement of the relation "eqa p":``; `[cong "(=)"]` takes
    `A = B ⟹ (∀x∈B. f x = g x) ⟹ app_on A f = app_on B g` without a word, and `simp` then does
    not prove `app_on B (λx. if x ∈ B then f x else g x) = app_on B f`.
  - With `rule_format` before the attribute all four are taken and used: the relation
    registered, and `simp` proving what the rule is for.
  - A lemma of TAT states its premises by `assumes` (TAT_Theorem.ML, `statement_transition`), so
    the open goal holds the conclusion alone. The fact the attributes act on is the premises
    assumed in the goal's context, then the conclusion (`Assumption.local_prems_of`, as
    `goal_frees` reads them). From the conclusion alone the function answers `cong "(=)"` for
    `app_on`'s rule with `∀x∈B. f x = g x` written as a premise: the case taken without a word.
  - The command with the attributes read from the text (`Specification.theorem_cmd`, built as
    TAT builds it) and the command as a file has it give the same results.
  - `equivp R ⟹ equivp (list_all2 R)` with `"list_all2 R"` registers `list_all2 ?R`;
    `"eqa 5"` on `equivp (eqa p)` draws D20's message.
- **F30. A premise assumed as a fact at hand makes the check of D14 refuse a rule of use** (this
  session, 2026-12-15, on concept B1's Concept heap of that day, in a raw ML console;
  `ai-artifacts/probes/covering_check/`). `grp` is a concept, `sb` a plain relation:
  `sb_grp [concept_extraction]: sb H G ⟹ grp H`, `cen_sb [simp]: grp G ⟹ sb (cen G) G`, and the
  new lemma `L [concept_intro]: sb (cen G) G ⟹ grp (cen G)`.
  - With L's premise assumed and L not declared, `concept_fact` proves L's conclusion: `sb_grp`
    acts on the premise.
  - `grp G ⟹ grp (cen G)` is not proved without L and is proved with it, in either order of the
    first two: used backwards, L has its premise closed by the simplifier, and it is never a fact at
    hand for `sb_grp` to act on.
  - That premises can be given without rules acting on them is concept B1's reading of the code
    (`hold_premises` of concept_reasoner.ML for the search, a few new lines for the simplifier); not
    run.
- **F26. HOL's predicates for an equivalence and a preorder** (run on Isabelle2026's HOL,
  2026-12-14; `ai-artifacts/probes/relation_node/Preorder_Predicate_Probe.thy`). In Main:
  `equivp :: ('a ⇒ 'a ⇒ bool) ⇒ bool`, `equivp R = (∀x y. R x y = (R x = R y))`, with `equivpI:
  reflp R ⟹ symp R ⟹ transp R ⟹ equivp R`; `partial_preordering :: ('a ⇒ 'a ⇒ bool) ⇒ bool`,
  `partial_preordering R ≡ (∀a. R a a) ∧ (∀a b c. R a b ⟶ R b c ⟶ R a c)`, with
  `partial_preordering.intro`; `partial_preordering (λx y :: nat. x ≤ y)` and
  `partial_preordering R ⟷ reflp R ∧ transp R` are proved. HOL has no other predicate for a
  preorder on `'a ⇒ 'a ⇒ bool`: `preorder_on` is of a set of pairs, `class.preorder` takes `<`
  too.
- **F25. A fact name taken already** (run on Isabelle2026's HOL, 2026-12-13;
  `ai-artifacts/probes/relation_node/Name_Clash_Probe.thy`). A second fact of one name in a
  theory is refused where it is stored, at the end of its proof: ``Duplicate fact declaration
  "T.eqm_trans" vs. "T.eqm_trans"``. A fact named as one of an imported theory is accepted and
  hides it; the old one answers to its long name.
- **F17. What the package can report of a search** (the session concept B2, 2026-12-10, read in
  `contrib/concept` edf6f72, nothing run).
  - Built and exported: assuming premises and searching a conclusion (`Concept_Fact.host_premise` does
    it; `Concept_Search.search`, `Concept_Search.tidy`). The answer tells found with no condition left,
    found with conditions left, not found, and stopped at the goal limit. A branch cut by
    `concept_fact_max_leaps` reads as not found.
  - Built: the derivation, each step with the entry it applied (`{concept, rule, user, safety, pos}`).
    `user` tells a user's rule from the package's; the kinds of the package's own are not told apart; the
    step to the selector-normalized form is. Not built: a function reading the rules used out of it; the
    field is documented as for tests. A goal may hold several solutions, alternatives of which the proof
    takes the first whose premises hold. What closed a condition is the simplifier's run, with no rule
    recorded.
  - An entry is to record a name (the session concept B1, 2026-12-13, on the owner's word of that
    day in its session; to be built with the functions of O9, not built yet): the name hint of
    the fact it was declared with, empty where there is none; the direct items of an activation
    list get the name of the concept's own rule; a rule the package makes stays unnamed. So the
    rules the check of D14 lists carry the names of the users' rules and of the instances', and
    nothing is looked up by its statement. `concept_rules` reads the same names.
  - `safety` of each entry is there: `Unsafe`, `Safe_By_User`, `Safe_By_System`; after a join an entry
    shows the stronger mark, and the package's own rules are not all safe.
  - Extraction: `extract_concepts` then `lookup_fact` say whether a conclusion is at hand. Which
    extraction rules led to it is known inside the traversal and handed out nowhere; concept B1
    added a record of them with `covering` (D14; 8154860).
  - Every limit is a count, none a time; for the same theory text and options the same derivation is
    expected. What one call costs is not measured: it is the work of one `by concept_fact` with the
    premises assumed.
- **F16. The framework's interactive question** (CONSTRUCT_INTERACTION.md §3.4, §5). A construction job
  asks it from its run (`ask`, an `Interactive_Question`: a text, a JSON schema for the answer, and
  `receive`, which accepts the answer, refuses it, or asks another); the run waits; the node's line
  shows `needs your answer`; the owner answers with the tool `answer`. Only a construction job asks: an
  evaluation answers a status at once and cannot wait, and an `Evaluation_Job` has no `ask` (it starts
  its work, takes the report, and may send a notification). A `lemma`'s construction job is its proof
  construction; its evaluation job, the proof check, runs only where a stored proof is unchecked. An
  attribute takes effect at the evaluation, so a rule is registered before any question about it can be
  asked.
  - What a pending question holds up: the job that asked, and the agent's exit (§7: the stop hook blocks
    it until the answer). Not the agent's other calls: the question arrives at the end of its next tool
    result, whatever the tool, and makes a waiting `check_construct` return.
- **F15. What the two checks answer on each shape** (the session concept B2, 2026-12-10, on
  `contrib/concept` 680645b; `check_rule` / `check_extraction`, then what this session's rule writes).
  Neither check reads the strict mode.

  | the lemma | the checks | written |
  | --- | --- | --- |
  | `grp G ⟹ cgrp (center G)` | accepted / refused | `concept_intro` |
  | `normal N G ⟹ group (quot G N)` | accepted / not accepted, its text naming `concept_intro` | `concept_intro` |
  | `ideal I R ⟹ comm_group (ring.add R)` | accepted / accepted | `concept_intro` (O2) |
  | `domain R ⟹ finite (carrier R) ⟹ field R` | accepted / accepted | `concept_intro` |
  | `C S ⟹ D S` at every type | refused / refused | refused |
  | `subgroup H G ⟹ group H` | refused / accepted | `concept_extraction` |
  | `group (prod G H) ⟹ group G` | refused / refused | refused |
  | `normal N G ⟹ subgroup N G` | refused / accepted | refused (D17) |

  - Row 4, a rule about an arbitrary structure: both attributes do the same with it; only
    `concept_intro` can carry `!`.
  - Row 5 is an entailment under both attributes (the owner, 2026-12-01, 2026-12-02) since
    `contrib/concept` 6af53be, so it is now written `concept_intro`. Row 7 is a forward-use rule,
    written `concept_extraction` once concept B1's part d step 3 is in (its word, 2026-12-15).
  - For rows 4 and 5 the owner decided on 2026-12-10, in concept B2's session, that the package chooses
    backward or forward use at each fact; so TAT decides which attribute to write, not the direction.
