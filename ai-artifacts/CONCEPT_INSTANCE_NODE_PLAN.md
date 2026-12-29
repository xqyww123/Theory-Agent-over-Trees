# `ConceptInstance` and `ConceptFamily`: design

Status: rev 3, 2026-12-28, implemented. Rev 2's design was reviewed
(`wf_989f7366-7c7`) and proofread, its code reviewed (`wf_7a93028b-396`). Rev 3 adds the second command of the
concept package (D18 to D21, §7a, T16); its design (`wf_b2c25962-e39`) and its code (`wf_ecabd4fe-734`) were
reviewed. All four reviews accepted, the judges' changes made, no re-review required. Every text is approved but
T16's form in the notification, which is all that is still open and not implemented (§13, O4).
Maintained by the session "TAT ConceptInstance". The owner allowed this plan to be written and sent to review
(2026-12-22 09:10:20: 「3. 可以」), `ConceptFamily` included, and left to this session what needs no discussion
(2026-12-23: 「不需要跟我讨论的我交给你自决」).

Marks.
- **Owner**: the owner's ruling, with their words and the time (UTC, read in the transcript).
- **Fable**: decided by a Fable agent on a neutral brief, 2026-12-22.
- **Judge**: decided by the review's judge, or a proposal of this session that the judge accepted.
- **Open**: waits for the owner, another session or a probe (§13).
- **(run)**: seen by running the command in Isabelle.
- A time without a date is of 2026-12-22. Letters and numbers inside the owner's words (`D1`, `A`, `C`, `3.`) are
  those of the message they answer, not this plan's.

Every text the agent reads is in §11, but for the mark words (§8) and `Concept`'s descriptions (§12); all are
approved verbatim unless marked otherwise.
`C` is `ai-artifacts/CONCEPT_DESIGN_C_INSTANCE.md` of the main repository, the authority on the command;
`D` is `CONCEPT_DESIGN_D_NOTATION.md` beside it. Zone D is the session that maintains `D` and its code.

## 1. What they are

`ConceptInstance` defines an instance of a concept and proves that it satisfies the concept, by the command
`concept_instance`. It is a leaf with a proof obligation. The context it stands in decides whether the
instance is global or nested in a concept.

`ConceptFamily` declares a concept family, by the command `concept_family`. It is a leaf without a proof.
A family is a name under which instances along the lattice of concepts are defined from general to specific:
`int.monoid`, `int.group`. A later member takes over the components of the earlier ones.

The three classes on concepts (Owner, 2026-12-20 10:18:36: 「赞同」): `Concept` declares a concept and opens
its block; `ConceptInstance` defines and proves an instance, a leaf with neither `in` nor `children`;
`ConceptContext` opens the context of an existing concept or instance.

Files: `isabelle_theory_agent/std/concept_instance.py` (both classes),
`Isabelle_Std/ML/TAT_Concept_Instance.ML`, `docs/node_classes/CONCEPT_INSTANCE.md`,
`test/test_concept_instance.py`.

## 2. Decisions

### Owner (2026-12-22 unless dated)

- **D1. `where` has one form for values** and one for inheriting: a list of `ComponentSpec`, or the string
  `inherit from family`, in this order. (09:07:37: 「批准 where 的这两支和说明」)
- **D2. No `rewrites`.** (08:19:54: 「赞同 TAT 中不做 rewrites」)
- **D3. The command lost its clause `where name: "t"`.** Values come by `=`, conditions by `if`.
  (08:39:27: 「赞同」; done in contrib/concept d9eaeb2)
- **D4. `transparent` left out is true.** (11:09:47: 「3. 可以」) `Concept` ignores the field silently
  (03:44:17: 「concept definition 直接忽略此字段」).
- **D5. No notice for a condition the agent may have forgotten**; the description of `conditions` reminds.
  (09:10:17: 「2. 可以」)
- **D6. The id is `instance_<name>_<concept>`.** (11:09:47: 「建议直接叫 instance_int_group」)
  A family's is `family_<name>`. (14:47:17: 「1. 赞同」)
- **D7. `use_syntax`.** A structure premise marks its structure only where this field is true, in lemmas too.
  (09:36:38, 10:50:03) Required in the schema, false where the agent leaves it out (11:09:47).
  "TAT concept" carries it out in `statement.py`.
- **D8. The parser is lenient, the schema is not.** (11:09:47: 「TAT 的 JSON 解析器要尽可能宽松，支持恢复不标准的
  输入」; 15:39:24: 「宽松是为了 agent 不遵守 schema 时的宽大处理」) What it recovers here is §5.
- **D9. An empty `where` goes through**: in a family everything is inherited, elsewhere Isabelle lists the
  components not specified. (14:47:17: 「2. 按你建议来」)
- **D10. A condition that mentions no parameter gets a notice**, never a refusal. (14:47:17: 「3. 可以提醒」)
- **D11. The notice of an evaluation lists the defined constant alone**, not the concept fact.
  (14:47:17: 「C 不需要显示 Concept fact 因为 TAT 用不到」) A member without a constant has one line of its
  own (15:39:24: 「2. 可以」).
- **D12. A failure under the node names the instance**, `int.group`; the notification names the node's id.
  (15:39:24: 「1. 可以」)
- **D13. `recall` always shows `transparent` or `opaque`.** (14:47:17: 「建议始终显示 transparent」;
  15:39:24: 「建议 transparent 和 opaque」)
- **D14. An instance under an instance's context is refused** by `ConceptContext.cannot_hold`; under a
  concept's context it is admitted. (session "ConceptContext", 03:22:50: 「赞同 第 6 项：选 (b)」)
- **D15. After a refusal by Isabelle, one sentence names the symbols no structure reads**, as for `Theorem` and
  `Inductive` (D78 of CONCEPT_NODE_PLAN.md). (2026-12-23: 「同意，接上报错提醒」; its words, T14, 13:35:02:
  「文案可以，同意提交」)
- **D16. What a condition's or a term's unmarked structure provides and no structure reads is told**, in the
  `Ready` and after a refusal, D15's sentence only where this one has nothing to say (D58, D65 and D80 of
  CONCEPT_NODE_PLAN.md; its words, T15, 2026-12-23 15:12: 「文案可以，批准」). How: §7, step 7.
- **D17. The node keeps its own sentences; Isabelle's warning and hint are off in TAT's theories.** Relayed
  from "TAT concept" (its D82) and read in its transcript.
  - Isabelle itself now warns of an unmarked structure and appends a hint to a refused statement's error
    (zone D; the owner, 2026-12-26 11:14:44: 「责令 D 实现」).
  - TAT's theory setup puts both options false, `Concept_Notation.unmarked_structure_warning` and
    `Concept_Notation.unmarked_structure_hint` (d4129d2), so the agent reads what it read before. The owner on
    committing that, 2026-12-27 09:23:22: 「1. 可以」.
  - Isabelle's judgment cannot stand in for this node's: it takes the conditions as one statement and each
    `where` value apart, so an unmarked condition with the bare symbol in a `where` value gets no warning,
    accepted or refused (observed 2026-12-25 on contrib/concept 7e7a932; `ai-artifacts/probes/concept_instance/w1.thy`).

The owner's rulings of 2026-12-28 on the second command (§7a):

- **D18. The instance has up to two kinds of proof**, the equalities of values and the axioms, proven one after
  another, each by an AoA call of its own. (03:24:42: 「赞同改成两个证明，交给两个 AoA 逐次来」) Each equality is a call
  of its own too, so that a failure names the one that failed. (05:24:43: 「可以，每条等式单独起一个 AoA」)
- **D19. An obligation with no subgoal is owed no proof**, in every class: the node is valid at the evaluation,
  `construct` skips it, and the file ends the command with `.`. (03:24:42: 「concept_instance 大多数时候的 proof
  obligation 为空，此时你在编译时要输出 `.`」; 04:21:17: 「按你建议来」 to each of: no `construct` for it; one rule for
  all classes)
- **D20. AoA gets its usual template**, no task text, for both kinds: the goals are ordinary. (04:40:48:
  「直接用普通模板不给提示去做是不是也够了？」, agreed)
- **D21. No notice of the equalities at the evaluation.** The agent is told when a proof fails (04:51:06: 「我觉得不用给，
  等 AoA refutes the goal 后直接跟 TAT 的 agent 报告错误就行」), by a sentence of its own that names the two assignments
  in the agent's words, the component and the equation, AoA's words under it (T16; 05:24:43: 「文案批准」).

### Fable

- **F1.** `inherit from family` in a concept's context is refused by TAT, before the family is looked up (§7).
- **F2.** The id's parts (§4).
- **F3.** What counts as a use of a parameter, and that a member continuing an earlier one is not checked (§7);
  the judge extends the latter to every member of a family.
- **F4.** Which refusals are TAT's and which are the command's (§6, §7).
- **F5.** Every field but `english` decides the goal (§8).
- **F6.** The mark words, the owing line, the failure sentences (§8, §11).
- **F7.** `ConceptFamily`'s place, refusals and print (§10).
- **F8.** The classes do nothing when a family or an earlier member is edited (§8).

Fable had decided that an empty `where` is refused, that a condition without a name is refused, that the
class records nothing, and that the notice gives the concept fact; D8, D9, D11 and D12 replace these.

### Judge

- **J1.** `Node.name` is computed, and the authored `int.group` is kept beside it (§4). The judge had `Node.name`
  be `int`, with `id_component` overridden; since the framework's `id_head` came, it is `int_group`.
- **J2.** The instance may stand in the block of a `Typedef` and of a `QuotientType` (§7).
- **J3.** The check of unused parameters and the notice of a condition that mentions no parameter read the
  conditions off the open goal (§7, step 6).
- **J4.** The failure header is the class's own, by a subclass of `Proof_Job`; no shared code changes (§8).
- **J5.** `full_name` is recorded, and carried over by an amend that carries the outcome (§7).
- **J6.** Conditions are printed with the names they have, made ones included (§5, §9).
- **J7.** A structure premise's `concept` is checked to be a concept, as for lemmas (§7, step 3).

The judge rejected one concern: that an `others` entry without effect in a family gives no message. That
silence is the owner's ruling of 2026-11-22 (C 3.3).

## 3. The construct

`ConceptInstance`, `additionalProperties: false`, in this order:

| field | type | required |
| --- | --- | --- |
| `kind` | const `concept_instance` | yes |
| `english` | string | yes |
| `name` | string | yes |
| `concept` | string | yes |
| `parameters` | array of `$defs/Variable` | no |
| `conditions` | array of `$defs/Premise` | no |
| `where` | `anyOf`: array of `$defs/ComponentSpec`; string with `enum` `["inherit from family"]` | yes |

`$defs/ComponentSpec`, shared with `Concept` (Owner, 04:18:43: 「赞同改名为 ComponentSpec」): `component`
(string), `term` (string), `transparent` (boolean, optional); the first two required.
`$defs/Premise` stands in `statement.py`, put there by "TAT concept".

The normal subgroup, in the context of `group`:

```json
{"kind": "concept_instance", "english": "The subgroup N of a group, given that N is normal",
 "name": "normal", "concept": "'a group",
 "parameters": [{"name": "N", "type": "'a set"}],
 "conditions": [
   {"name": "subgroup", "structure": "sub N", "concept": "'a group", "use_syntax": false},
   {"name": "conj", "term": "⋀g n. g ∈ carrier ⟹ n ∈ N ⟹ g * n * inv g ∈ N"}],
 "where": [{"component": "others", "term": "sub N"}]}
```

With `use_syntax` true on `subgroup`, `carrier` and `*` in `conj` would be those of `sub N`, and every
subgroup would be normal; seen by running the command.

The construct has no `attributes`: the command takes none on a condition, and the concept package gives the
instance's facts theirs (C 2, C 7.3). This answers O8 of ATTRIBUTE_PLAN.md.

`ConceptFamily`: `kind` const `concept_family`, `english`, `name`, all strings and required.

## 4. Name and id

- The node's id component is `instance_<name>_<concept>` (D6). `Node.id_component` answers `<id_head>_<Node.name>`,
  with the framework's class attribute `id_head` (`model.py`), and is not overridden: this class sets `id_head`
  to `"instance"`, the family class to `"family"`.
- The node holds three spellings, the last two computed by its constructor, as `Define` computes its name:

| attribute | for `int.group`, or `int`, with `int group` | who uses it |
| --- | --- | --- |
| `written_name` | the authored `name` | the print, the store, the grammar refusal, T11 |
| `declared_name` | `int`: `<name>`, the family or the constant | the command, `goal_structure()`, the message, T6, T11 |
| `Node.name` | `int_group`: `<name>_<concept>` | the framework: its check of a name, the id |

- `<name>` is the authored `name`, less a last part as in §5, L2.
- `<concept>` (F2): the type constructor written last in `concept` (`concept_predicate`, `common.py`), its part
  after the last dot, read as `ConceptContext` reads a target (`id_name`, `common.py`).

| `concept` | `<concept>` |
| --- | --- |
| `int group` | `group` |
| `('a, 'b) group_hom` | `group_hom` |
| `int Group.group` | `group` |

- Where the text is blank, or `concept_predicate` or `id_name` answers None (`int group)`, `int group.`,
  `int 5`), `gen` refuses the field `concept` (§11, T9). A name that is no concept is Isabelle's to refuse, at evaluation: `Undefined type name: "grp"`, `Unknown concept "nat set"` (run).
- `<name>` follows the id grammar without hyphens, as `LiftDefinition`'s name does. A `name` without a dot is
  judged by `require_id_name(written_name, "constant name")`, one with a dot as §5, L2 says. Outside the grammar
  the framework's sentence answers.
- Two siblings can have one component though Isabelle takes both: `int_add` with `group`, and `int` with
  `add_group`. The framework's `DuplicateName` answers; accepted.

`ConceptFamily`: `family_<name>`; the same grammar with the noun `family name`, new in `exceptions.py`.

## 5. What the parser recovers

The schema and the descriptions ask for the standard form; these inputs are read all the same (D8).

- **L1. A condition without a name gets one** (15:40:35: 「D1 批准」).
  A structure premise: the name a lemma gives it, `group_K`, or `group` where the structure is no identifier.
  An ordinary one, which a lemma leaves without a name: `cond`. A taken name gets `1`, `2`, … as there. Both by
  the shared function of §12. The command accepts all of these forms (run).
  The node prints the name each condition has, written or made, since T8 quotes it and an amend written from
  the print must keep it. A made name is computed, not stored; the field check judges written names alone.
- **L2. `name` written as the member's full name** (15:40:35: 「D2 赞同宽松处理」): `int.group` with a concept
  whose `<concept>` is `group` is read as the member of the family `int`.
  The part before the last dot is the node's `declared_name` (§4).
  Whether that part is a family is known only at evaluation: where it is none, and in a concept's context, the
  node is refused with T11. Any other dotted name, and one whose part before the last dot is outside the id
  grammar (`a.b.group`), is refused in `gen` with the grammar sentence,
  `InvalidName(written_name, "constant name")`.
- **L3. `where` left out is `[]`** (15:39:24: 「D3 接受」), by the framework's `default` on a required
  property, which the schema the agent receives does not carry.
- `use_syntax` left out is false, by the same `default` (D7).

An undeclared variable is not recovered: a misspelt name would become a parameter unseen. Nor is a condition
whose `term` is a type, `'a group` under the name `K`: the command would make `K` a parameter (§7, step 3).

## 6. `gen` and the field check

`gen` refuses `concept`, then `name`, as in §4 — a dotted `name` is judged against `<concept>` — and reads the
rest normalised. The field check refuses, in order:

1. `parameters`: the shared check of a variable list (COMMON.md §4), under `parameters[i].name` (§12).
2. `conditions`: the shared check of a premise list under `conditions[i]` (§12) — names that are identifiers and
   not repeated. A blank text goes to Isabelle, as in a lemma.
3. `where`, of each entry: `component` by `check_dotted_name` with the noun `component`, as `Concept`
   (CONCEPT.md §4); `term` not blank.

The structure mark `⟦structure⟧` in a term is not refused (Owner, 2026-12-23, relayed by "TAT concept"). A
condition whose term is exactly `C (K :: T) ⟦structure⟧`, with `C` the predicate `T` names, is read as the second
form with `use_syntax` true, by `premises_of`; every other text goes to Isabelle as written.

Not checked, unlike `Concept`: a component given twice. The command compares the values, and the same value
twice is no error (F4).

## 7. Evaluation

The class is `ConceptInstance(Proof_Obligation, Leaf)`. Its ML half registers with
`TAT_Proof_Obligation.register`, as `TAT_Theorem.ML` does.

**Placement** (J2). The class may stand under `Section`, `Typedef`, `QuotientType` and `Concept_Block`, at any
depth: `Theorem`'s row in COMMON.md §1 without `LiftingContext`. The block of a `Typedef` or a `QuotientType`
runs at theory level with the type's Lifting setup open, so an instance on the new type can be proved there by
`transfer`. A `LiftingContext` is an unnamed context, where the command is refused: `cannot_stand_under`
answers `Move it out.` for it and admits every other ancestor. An instance's context refuses the class by
`ConceptContext.cannot_hold` (D14).

**The message** holds `declared_name` and, where it differs, `written_name`; `concept`; the parameters; the
conditions with their names as §5 makes them, whether each is marked, and the `concept` text of a structure
premise; and `where`.

**`open_goal`**, in order. The instance is a member of a family where it stands in no concept's context
(`Concept_Package.place_of`) and `Concept_Instance.is_family` holds of `declared_name`: the command's own test
(`concept_instance.ML:602`), asked on the input state.
1. For `inherit from family`, where it is no member: T7 in a concept's context, else T6.
2. For a dotted name, where it is no member: T11.
3. The conditions, before the command runs. The messages of all of them make one refusal, T12's before T13's.
   - a structure premise's `concept` that names no concept: T12, by the check that all users of `Premise` share,
     `TAT_Theorem.concept_messages` on `concept_fields(conditions, "conditions")` (§12). A text that is no type
     keeps Isabelle's message. Without this check `tree (t :: 'a tree)`, where `'a tree` is no concept, leaves `tree` free, and T10 would
     have it declared in `parameters`;
   - an ordinary condition whose `term` reads as a type in the context with the parameters fixed
     (`Proof_Context.read_typ_abbrev`, by which the command itself decides): T13. Of a concept's type the command
     would make a parameter that `parameters` does not declare, without a message (run; C 4); TAT does not offer
     that form. A text that is neither a type nor a proposition gets Isabelle's `Failed to parse prop` (run).
4. The command, `Concept_Instance.instance_cmd` through `Toplevel.local_theory_to_proof`, its `spec` built
   from the message:
   - the name without a position; `for_` by `TAT_Theorem.fixes_of`; `if_` with `(structure)` where marked, by
     `TAT_Theorem.marked`;
   - each `where` entry a path clause, the path read by `TAT_Mixfix.read_text Concept_Package.path`, with its
     flag; `others` is an ordinary clause, the short form `= t` is not used; `rewrites = []`;
   - `inherit from family` and an empty list give no clause.
5. Where the command refuses: the conditions are opened as the premises of a lemma with the parameters as its
   `for_any` and the conclusion `True` (`TAT_Theorem.statement_transition`), and `undeclared` is asked of the free
   names of its `goal_statement`. Variables left free there are told by T10 in place of
   Isabelle's messages, which name internal constants (run). Otherwise Isabelle's messages stand, whatever the
   refusal is about, followed by step 7's sentences or else T14 (D15), under the conditions of THEOREM.md §6. The conditions and the terms of
   `where` count as one statement there: a structure mark on one condition is read in all of them (run).
   A `where` term with an undeclared name keeps the command's own sentence, which names the component.
6. Where the command accepts, its open goal assumes the conditions as checked, one premise each in the order
   written: they are the first premises of `TAT_Theorem.goal_statement`, as many as the construct has conditions
   (J3). From them:
   - a parameter free in none of them and in no `where` term, each term parsed in the goal's context, is refused
     with COMMON.md §4's sentence under `parameters`; types do not count (F3). A member of a family is not
     checked: every later member that continues it must have the same parameters (C 10.4), and may use one that
     this member does not;
   - the names of those with neither a free variable nor a type variable are what `open_goal` yields, for T8.
7. What no structure reads (D16). The instance is one statement, its fields `conditions[i]`, then `where[i]`, in a
   context that fixes the parameters; none where a field does not parse. Zone D's
   `Concept_Notation.unmarked_structures` judges it (D 9.5, 13). A place read as another structure's, as `carrier`
   in §3's example is `𝒮`'s, gives nothing. Two things are this class's own:
   - `Concept_Notation.separate_terms` with the indices of the terms of `where`: a mark written in such a term
     governs that term alone (D 4.6).
   - Each term of `where` is held to its component's type, as the command reads it
     (`TAT_Concept.held_to_component`, which `Concept` uses too). Without it the `*` of `λx y. x * y`, given for a
     component of an `int magma` beside a condition `magma K` on `'a`, would be told as not `K`'s (run). `others`
     has no such type, and a component that is a structure sets none, since a structure of a more special concept
     may be given for it.
   - Accepted: for a `concept` written without its type arguments, against its description, these are left to
     inference; where only the term for `others`, or the member continued, settles them, a false sentence can come
     (run), beside an unmarked structure on another type.
   The sentences are `TAT_Theorem.ML`'s: `structure_messages`, T15, first in the `Ready` and after T10 and the
   unused-parameter refusal; `refusal_messages`, T15 or else T14, after the command's own messages.

The goal may have several subgoals or none. COMMON.md §3 covers a goal with none; several need nothing here, since
the AoA call of the proof construction takes the whole goal (`hammer_or_AoA'`, `agent_server.ML`).

**Passed on as Isabelle's text** (F4): reserved condition names, a field `concept` of the instance that names no
concept (step 3's check is not used on it, since the command also takes a name alone, `monoid`, and infers its
type arguments), a path that names no component, components not specified, everything
on families — a member that exists, a missing base, other parameters than the earlier member's — and every type
error.

**The notices**, given after the admission:
- the constant (§11, T4), with the short way of writing it by `TAT_Subscript_Syntax.of_state` in a concept's
  context; or, for a member without a constant, T5;
- as a second message, T8, naming the conditions that `open_goal` yielded (step 6; D10).

A notice is shown once until it changes or the agent's context is lost, by the framework (PRINT.md §4).

**Recorded** by every evaluation that goes through (J5): `full_name`, the instance's name in Isabelle,
`int.group`, `zmod` or `group.sub`, for the failure header (D12). On an amend `gen` takes it from the replaced
node exactly when the commit carries the outcome (`_carries_job_from`), as `Define` does `failed_obligation`; so
a node with a failed outcome always has it.

## 7a. The second command

Rev 3, 2026-12-28. Where it differs from §7 to §9, it replaces them.

**What the command does** (C 2.1, 5; contrib/concept 5256cd0; run). A component may be assigned several values:
twice by its own path, or once by its path and once through a structure, as `carrier = {0..}` beside
`ord = int.order`. The package stores one of them, or the value of an earlier member of the family (C 5), and
compares each other with it. Where it cannot show them equal, `concept_instance` states only the equations
`stored = assigned`, one subgoal each, under the instance's conditions. At the end of that proof the constant is
defined, and the command `satisfies_concept_axioms`, without argument, states the axioms. Until then the instance
has no fact and `Concept_Instance.instance_named` does not find it. Without such equations there is one command,
as before.

**The class** becomes `ConceptInstance(With_Proof_Obligations, Leaf)`, after `Define` (DEFINE.md §6, §7), with a
callback of its own in place of `TAT_Proof_Obligation.register`'s.

**The evaluation**, one operation:
1. §7's steps 1 to 7 on the first command. Step 6 reads the conditions off the open goal, of either kind.
   `Concept_Instance.equalities_of`, asked of the goal's context, tells which kind it is: one list per subgoal,
   each of the components and assignments the equation stands for, or `[]` for the axioms. An equation that stands
   for several is told by the first.
2. Where the goal states equations: it goes into the slot `equalities_state`, is admitted, and
   `Concept_Instance.axioms_cmd` opens the axioms.
3. The goal of the axioms goes into the slot `axioms_state` and is admitted. The hashes of the open goals (below)
   are taken from the two slots' states for `goal_hashes`. Then §7's notices.

A refusal anywhere empties both slots and is the node's. `axioms_cmd` takes the most recent declaration of the
place that waits, which is the one just admitted, so the evaluation asks for no name.

**Recorded and stored**, beside `full_name`:
- `equalities`, by the evaluation, in the order of the subgoals: each the component's path, what assigned each
  side, the two paths where one entry assigned both, and the equation's text. A side is the index of an entry of
  `where`, or the name of the family's member.
- `failed_obligation`, by the construction: the key of the obligation its last run did not prove, as `Define`'s.

An amend that carries the outcome carries both, as it does `full_name`, so that a carried failure finds its
sentence before the node is evaluated again. Both rows are read with `rows.get`, like the class's others: a
`ConceptInstance` stored before this change does not load, as was ruled for `Inductive` (MONOS_PLAN.md §3.1; the
owner, 2026-10-30: 「不兼容」).

**The obligations**, in this order: one for each equality, then the axioms where they have a subgoal (D19). Their
keys:
- An equality's is its component's path with the equation's text, in the `unicode` spelling:
  `carrier: {0..} = UNIV`. It is known by what it states, as a lemma of `Inductive` is (INDUCTIVE.md §7), not by its
  place in a list that every evaluation makes anew. The path tells apart two components of different types whose
  equations print the same.
- The axioms' is the constant `axioms`, so that their proof is checked on whatever goal a later evaluation leaves
  (§8).

`open_obligations()` answers None while the node records no hashes, after an amend too. The axioms are open where
`goal_hashes` holds one hash more than there are `equalities`.

The goals of the equalities are the subgoals of `equalities_state`, each as a goal of its own in the same context
(`Goal.init` of the subgoal): an equation has no bound variable and no premise, and none depends on another, so no
command is run and nothing is admitted. The goal of the axioms is that of `axioms_state`. One ML function makes
the list of the open goals from the two states. It serves the evaluation's hashes and the class's callbacks for
the construction and the check, which hand it to `construct_each` and `check_each`. The construction stops at the
first goal it does not prove (D18), and `failed_obligation` names it.

**The failure.** `failure_header` answers None where `Proof_Job`'s does (`super().failure_header`): once an
evaluation has gone through that dropped the equation, or that left the axioms no subgoal, the failure is no
longer owed and nothing is printed (COMMON.md §3). Otherwise it writes T16 where `failed_obligation` is an
equality's, whether AoA refuted the equation or did not prove it, and T2 where it is the axioms' or where the
failure names no obligation (an interrupt, a breakdown). `finished_notification` writes T16's form for the
notification where the failure is an equality's, and is otherwise `Proof_Job`'s, T3. The owing line is T1 in every
case: the equalities are part of what makes the instance.

**The emission.** After the clauses:
- no equation: the axioms' proof, `by stored_proof` or `.`;
- one equation: `by stored_proof`, then the line `satisfies_concept_axioms` and the axioms' proof;
- several: a line `subgoal by stored_proof` for each and `done`, then the same.

```
concept_instance m6: "int monoid"
  where carrier = "{x. n ≤ x}" (transparent)
    carrier = "{n..}" (transparent)
    mult = "(+)" (transparent)
    one = n (transparent)
    one = "n + 0" (transparent)
  if nonneg: "0 ≤ n"
  for n :: int
  subgoal by stored_proof
  subgoal by stored_proof
  done
satisfies_concept_axioms
  by stored_proof
```

`stored_proof` finds each record, inside `subgoal` and for one equation without it: the hash reads the theory's
name, the context's assumptions and the subgoal alone, and `subgoal` adds no assumption. Inside `subgoal` it is the
same whether the other equation was admitted or proven, and the same as that of the subgoal as a goal of its own
(run; `ai-artifacts/probes/concept_instance/sc5.thy`, `sc6.thy`).

**The shared rule** (D19), in `Proof_Obligation` and COMMON.md §3's "A goal with no subgoal". The evaluation
answers no hash for a goal with no subgoal; the node records the empty tuple in `goal_hashes`, and
`open_obligations()` then answers none, so nothing new is stored. `proof_text` answers `.` for an obligation that
is not open. `LiftDefinition` changes with it, whose goal Isabelle may prove by itself (LIFT_DEFINITION.md §6).
The documents and tests that change: §12.

## 8. The jobs and the mark

- Mark words: `valid instance`, `unverified instance`, `invalid instance`; the owing line T1.
- `goal_structure()` is every field but `english`, `transparent` after its default and the conditions' names
  as §5 makes them. The condition names and the constant can be cited in the proof; `transparent` and the
  order of the entries can change which subgoals are left (C 5, C 8.4).
- Failure (D12, J4). `ConceptInstance_Proof_Job(Proof_Job)`, the class's `construction_job_class`, overrides
  `failure_header`, to write T2 with `full_name` where the notification names the node. It keeps the shared rule that
  a failure no longer owed prints nothing (§7a). The notification is `Proof_Job`'s own: `failed_assertion` keeps its
  default, and `refutation_sentence(name)` answers `` `<name>` may not satisfy the concept ``, which gives T3 with the
  shown id. The refuted header is the same hook called with `full_name`.
- An edit of a family or of an earlier member needs nothing here (F8). Every later node runs again, all that
  depends on families is read from Isabelle at each evaluation, and the stored proof is checked on the new
  goal.

## 9. What it prints, emission and the store

**Print.** One layout for `recall` at depths 0 and 1 and for a quickview's focus, `shows_every_field = True`,
as `Concept` (CONCEPT.md §8): `english`, then one keyed line per authored field in the schema's order, none
for a field that holds nothing. Shown to the owner on 2026-12-22; the words `(transparent)` and `(opaque)` are the
owner's (D13):

```
- instance_normal_group (unverified instance, proof not started)
  The subgroup N of a group, given that N is normal
  name: normal
  concept: "'a group"
  parameters: N :: "'a set"
  conditions:
    subgroup: "group (sub N :: 'a group)"
    conj: "⋀g n. g ∈ carrier ⟹ n ∈ N ⟹ g * n * inv g ∈ N"
  where:
    others = "sub N" (transparent)
```

- `name` is `written_name`; `parameters` by `variables_text`.
- `conditions` by `premise_text`, each with its name as §5 makes it, `⟦structure⟧` where `use_syntax` is true.
- The word after an entry of `where` is that entry's own `transparent`, which an amend must resend. What simp
  unfolds the command decides component by component (C 3.5): a component unfolds where any entry that gives it
  is transparent, a part taken from another structure is always rewritten to that structure, and an inherited
  component follows the earlier member. TAT computes none of this and gives no message.
- The string arm is the one line `where: inherit from family`; an empty list is `where: []`, since `where` is
  required and an amend must resend it.

**Emission.** Nothing of it is the agent's to write.

```
text ‹The subgroup N of a group, given that N is normal.›
concept_instance normal: "'a group"
  where others = "sub N" (transparent)
  if subgroup: "group (sub N :: 'a group)"
    and conj: "⋀g n. g ∈ carrier ⟹ n ∈ N ⟹ g * n * inv g ∈ N"
  for N :: "'a set"
  by stored_proof
```

- The last line is the plugin's `proof_text` (PROOF_TEXT_IMPLEMENTATION_PLAN.md; 9c367fb).

- The `text` line is `english` without a lead, as `Concept`'s.
- One `where` clause a line, its path bare, as `Concept` writes it (CONCEPT.md §5), `(transparent)` unless false;
  no `where` without entries.
- `(structure)` after a condition that is marked; one variable list after `for` by `variables_text`.

**Store.** The authored fields, `name` as written, `transparent` only where written, and `full_name`;
`_fields_from_store` computes the other two names again (§4). The class writes and reads its fields in
`_fields_to_store` and `_fields_from_store`; `to_store` and `from_store` are `With_Proof_Obligations`', which
stores the goals' hashes around them (9c367fb).

## 10. `ConceptFamily`

- A `Leaf` with one operation, `Toplevel.theory (Concept_Instance.declare_family …)`; no jobs, the framework's
  default mark (F7).
- It may stand in the theory, directly or under `Section`s; any other ancestor gets `Move it out.`, as for
  `Concept`. The command is a theory command and is refused in a concept's context (run).
- Isabelle's texts: a name that is a concept's, a name that is already a plain instance's.
- Declaring a family that exists is harmless; two theories may each declare it (C 10.1).
- No notice. Print: `english` alone, since the id gives the name back; `shows_every_field = True`.
- Emission: the `text` line, then `concept_family int`.

## 11. Texts for the agent

**Descriptions of `ConceptInstance`.**
- the class: `Defines an instance of a concept as a constant/function` (07:38:39)
- `english`: `what is defined, in English`, as `Concept`'s
- `name`: ``name of the constant (example: `zmod`). Or the name of a family, if you mean to extend the family to the concept`` (07:38:39)
- `concept`: ``with its type arguments, example: `int field` `` (07:38:39)
- `parameters`: ``parameters of the instance function. Example: `p :: int` in `zmod p` `` (07:38:39)
- `conditions` (09:09:20: 「行吧就这吧」; 15:39:24: 「不能删除 Each needs a name」):
  ``what the parameters must satisfy. Example: `prime p` for `zmod p` to be a field. Each needs a name. Consider whether to assume that the structures used in `where` satisfy their concepts``
- `where`, none on its arms (09:07:37):
  ``Specify all components except those inherited from the family. In field `component`, you can use keyword `others` to denote all those not listed``
- `ComponentSpec.component`, `.term`: `Concept`'s texts of today
- `ComponentSpec.transparent` (04:09:53; `(opaque)` added, 2026-12-23: 「5. 批准」):
  `false to keep the components abstract (opaque), hiding their concrete constructions`

**Descriptions of `ConceptFamily`.**
- the class: `Declares a concept family`; `name`: `Example: int` (07:02:32, 07:16:03)
- `english`: `what the family stands for in English` (14:47:17)

**T1. The owing line** (14:47:17: 「A 批准」, with the mark words):
`The instance is unverified until it is proven to satisfy the concept.`

**T2. A failure under the node** (15:39:24: 「1. 可以」, with T3):
- ``Failed to prove that `int.group` satisfies the concept:``
- refuted: `` `int.group` may not satisfy the concept: ``

**T3. A failure in the notification:**
- ``No proof of `theory_X.instance_int_group` was found:``, `Theorem`'s sentence
- refuted: `` `theory_X.instance_int_group` may not satisfy the concept: ``

**T4. The constant** (14:47:17, D11), laid out as `Concept`'s notice:

```
Defined constant:
  group.sub :: "'a group ⇒ 'a set ⇒ 'a group" ("sub⇘𝒮⇙")
```

**T5. No constant** (15:39:24: 「2. 可以」):
``Defined no constant: `comm_group` shares the type of `group`, so `int.group` is used.``

**T6. No family** (09:10:17, the owner's words; the final period as the other refusals end):
`` `zmod` is not a family, so you cannot say "inherit from family". ``

**T7. In a concept's context** (14:47:17: 「D 批准」, with T10):
``An instance in a concept's context is not a member of a family, so you cannot say "inherit from family".``

**T8. A condition without a parameter** (2026-12-23: 「这两句可以」):
- one: ``No parameter occurs in the condition `p`.``
- several: ``No parameter occurs in the conditions `p` and `q`.``

**T9. `concept` that does not end with a name**, the text as given (the owner's words, 2026-12-23):
`` `int group)` is not a known concept. ``
A blank one gets the shared sentence, ``The field `concept` must not be blank.``

**T10. Undeclared variables:** ``Undeclared variable `p`: declare it in `parameters`.``
``Undeclared variables `p` and `q`: declare them in `parameters`.``
The owner refused a second remedy, to bind the variable in the condition (2026-12-23: 「agent 正确的做法是 declare it in `parameters`，不应该写 ⋀」).

**T11. A dotted name that is no member's.**
- `int` is no family (2026-12-23: 「3. 批准」): `` `int` is not a family, so you cannot name the instance `int.group`. ``
- in a concept's context (2026-12-23, the owner's words: 「批准」):
  ``Bad name `int.group`. If you meant `int` as a family, you cannot extend a family in a concept's context.``

**T12. A condition's `concept` that is no concept** (session "TAT concept", 2026-12-22 12:48:03: 「2. 可以」, one
sentence for premises and components):
``The field `conditions[0].concept` must be a concept with its type arguments, such as `'a group`: `'a list` is not one.``

**T13. A condition that is a type** (2026-12-23, the owner prefers it to Isabelle's general error: 「你的报错更精准」):
``The field `conditions[0].term` must be a proposition: `'a group` is a type.``

**T14. The symbols no structure reads** (2026-12-23 13:35:02: 「文案可以」), one sentence for all fields that write one:

```
In the fields `conditions[1]` and `where[0]`, `*` is not read as a structure's: the instance has no condition with `use_syntax` true. If you mean a structure's, give it such a condition, or write the subscript, e.g. `*⇘...⇙`.
```

**T15. What is not read as a condition's structure's** (2026-12-23 15:12: 「文案可以，批准」): D65's statement
sentences (CONCEPT_NODE_PLAN.md §12) with `condition` for `premise`, and `"name": "..."` first in the object, since
every condition needs a name. For one symbol, and for several symbols or fields:

```
In the field `conditions[1]`, `*` is not read as `G`'s. If you mean `G`'s, give `group G` as the condition `{"name": "...", "structure": "G", "concept": "'a group", "use_syntax": true}`.
In the fields `conditions[1]` and `where[0]`, `*` and `carrier` are not read as `G`'s. If you mean `G`'s, give `group G` as the condition `{"name": "...", "structure": "G", "concept": "'a group", "use_syntax": true}`.
```

**T16. Two assignments that may disagree** (2026-12-28: 「文案批准」), AoA's words under it. An assignment is the
entry of `where` as the agent wrote it, without quotes:

```
The assignments `carrier = {0..}` and `ord = int.order` may disagree on the component `carrier`. Cannot prove `{0..} = UNIV`:
```

and where the stored value is an earlier member's:

```
The assignment `add = int_add.group` may disagree with `int.monoid` on the component `carrier`. Cannot prove `{0..} = UNIV`:
```

and where one entry assigns both sides, `rng` the instance's concept (2026-12-28 10:37:09: 「文案批准」):

```
The assignment `ops = G1` may violate the concept `rng`, which requires `ops.add.carrier` and `ops.mul.carrier` to be the same. Cannot prove `{0..} = UNIV`:
```

It holds of every such entry: one entry reaches a component twice only where the concept makes two components of
the assigned structure the same one, in its own header, in a parent's, or in the concept of one of its components
(concept_type.ML, `given_leaves`; run, `ai-artifacts/probes/concept_instance/sc8.thy`).

In the notification, which must name the node — **not yet approved** (§13, O4):

```
In `theory_X.instance_m2`, the assignments `carrier = {0..}` and `ord = int.order` may disagree on the component `carrier`. Cannot prove `{0..} = UNIV`:
```

**The guide**, after `#### Inference` (07:38:39: 「guide 这一节就这样定」):

```
#### Instances and Families

You can only define an instance of a concept by `concept_instance`.

Instances can form a family along the lattice of concepts, defined from general to specific. Example: `int.semigroup`, `int.monoid`, `int.group`. Name convention: `{family name}.{concept name}`.
```

and the first sentence of "Concept-parameterized syntax" (13:13:46: 「要写也是 “and constants defined in its
context” 我不反对」):
`The operators and components of a concept, and constants defined in its context, take the structure they belong to as a subscript: …`

## 12. Changes elsewhere

In this session's commit:
- `concept.py`, CONCEPT.md: `StructureSpec` in place as the second arm of `components`' items with the
  description `an instance of another concept`; its `where` items `$ref` `ComponentSpec`; `transparent` dropped
  on reading; and the two descriptions the owner approved with it (07:56:15, 08:00:56):
  - `components` ends after `… or an instance of another concept (e.g. the commutative group of a ring)`;
  - `where`: ``defines all or some of its components and leaves the rest free. Example: `concept 'a ring = 'a monoid + add: 'a comm_group where carrier = carrier⇘\<S>⇙` defines the carrier of the group `add` to be the carrier of the ring (inherited from the monoid). As usual, `⇘\<S>⇙` can be left out here. Always prefer `where` to an equivalent assumption such as `assumes add_carrier: "carrier⇘add⇙ = carrier⇘\<S>⇙"`: TAT's automation works better with it.``
  `ComponentSpec` is defined in `concept.py`, where today's `where` entry stands, and imported from there.
- PLUGIN_SYSTEM.md §3's example of a description that ends with its definition's name, which is `StructureSpec`'s
  today; `test_concept.py`'s schema test, which pins `STRUCTURE_SPEC_DEFS`.
- `GUIDE` in `concept.py` and its copy in CONCEPT.md §10, as §11. "TAT concept" sees the diff of its files first.
- COMMON.md:
  - §1: the row `ConceptInstance` | `Section`, `Typedef`, `QuotientType`, `Concept_Block`; the row
    `ConceptFamily` | `Section`; each class's `cannot_stand_under` in the list of answers;
  - §3: the class's mark words; that it has a refutation sentence, no assertion and a failure header of its own;
    `full_name` among the fields a `gen` reads from the replaced node;
  - §4: `ConceptInstance` among the users of `Variable` and `Premise`; `ComponentSpec` in the table of shared
    definitions, with its file;
  - §5: the name sources.
- The sentence "What stands inside the block": LIFTING_CONTEXT.md excepts a `concept_instance` and a
  `concept_family`, TYPEDEF.md and QUOTIENT_TYPE.md a `concept_family`.
- `test_common.py`: `EXAMPLES` has one construct of each kind; the placement test's `remedy` knows the two classes'
  `Move it out.`
- `exceptions.py`: the noun `family name` in `Id_Name_Grammar`; EXCEPTIONS.md §3, RENDER_BASELINES.md §2 and
  `test_exceptions.py`, which list the grammars.
- Registration: `std/__init__.py`, which imports each class module; `Isabelle_Std/TAT_Isabelle_Std.thy`, which
  loads each ML file; MODULE_STRUCTURE.md's table of what each class's callback runs.
- INDEX.md; MCP_SPECIFICATION §2 (these ids as examples).

For rev 3 (§7a):
- The shared rule (D19), with COMPILATION.md §4 and §5 where they speak of the store and the proof text:
  - COMMON.md §3: "A goal with no subgoal", and what the section says of such a goal elsewhere: the product `-`, the
    goals' hashes, the callback's answer, `open_obligations()`, the mark and the emission. MODULE_STRUCTURE.md's row
    `Proof_Obligation`; ARCHITECTURE.md §2.1's sentence on `sorry`.
  - The documents' examples whose goal Isabelle closes by itself, which now end in `.`: `dl_length`
    (LIFT_DEFINITION.md §5 and §6, TYPEDEF.md §5) and `fempty` (QUOTIENT_TYPE.md §5; by reading, the tests decide).
    LIFT_DEFINITION.md §5's list of terminal proofs gains `.`.
  - The tests that hold the old rule for these two: `test_lift_definition.py`, `test_typedef.py`,
    `test_quotient_type.py`, `test_lifting_context.py`, and in `test_common.py` the test that compiles and reads back
    one theory per class (its product for `dl_length`, its counts of `stored_proof` and `sorry`).
- This class, in this session's commit:
  - CONCEPT_INSTANCE.md.
  - COMMON.md §3: the class's base, its own construction and check callbacks beside `Inductive`'s, its failure
    sentences, and `full_name`, `equalities` and `failed_obligation` among the fields a `gen` reads from the replaced
    node.
  - The class's rows in MODULE_STRUCTURE.md and INDEX.md.
  - `test_common.py`: the product of `int_mod_cmonoid`, now under the key `axioms`.

By others:
- "TAT concept", in `statement.py`, `common.py` and the ML; all but the last done on 2026-12-23:
  - `Premise` and `use_syntax`;
  - a premise list by itself, for a class that holds no `Statement`: `premises_of(raw)`,
    `check_premises(premises, path)` and `premise_names(premises, base=None)`, `cond` the base here;
  - `check_variables(variables, path)`, which refuses under `<path>[j].name`, and its path in COMMON.md §4;
  - `TAT_Theorem.concept_messages`, the check that a premise's `concept` names a concept, for the pairs of a field
    path and the `concept` text that `concept_fields(premises, path)` makes;
  - `"default": false` on `use_syntax`;
  - the structure mark read by `premises_of` and `check_structure_marks` removed, its uses here included (§6).
- "TAT inductive's structure": `use_syntax` in `Inductive`.
- Zone D, `Concept_Notation.unmarked_structures` (contrib/concept 553f04f), and "TAT concept",
  `structure_messages` and `refusal_messages` (355aab0): D16's sentences, for every class.
- "TAT framework", all done on 2026-12-23:
  - a string `enum` arm beside a list arm;
  - `default` on a required property, an `anyOf` included, checked against the property's schema by the loader and
    left out of the schema the agent receives;
  - `id_head`, checked by the loader, with the documents that define the component as kind and name.
- "ConceptContext": `cannot_hold` for this class (O5 of CONCEPT_CONTEXT_NODE_PLAN.md).

## 13. Open

All on the second command (§7a), and only O4 is open:
- **O1. Done**, contrib/concept acc9cf6: `Concept_Instance.equalities_of` (§7a), its records `{path, stored, given,
  routes}`, `routes` the two paths where one entry assigns both sides. A clause's number is the position of its entry
  in `where` as passed to `instance_cmd`, from 0. The entries that the package takes out before it compares count
  too: `others`, and in a member that continues an earlier one an entry that restates it (`monoid = int.monoid`).
- **O2. Done**: this session makes the shared change of D19 ("TAT framework", 2026-12-28), `LiftDefinition`'s part
  included, which no session maintains now (the owner, 2026-12-28: 「好」). An obligation not owed has no goal hash,
  takes no key in `Proof_Keys` and leaves no record in the store at a compile.
- **O3. Done**: T16 has a form for one entry of `where` that assigns both sides of an equation. It happens where the
  concept makes two components of a part the same one: with `ops: "'a two" where add.carrier = carrier
  mul.carrier = carrier`, the one entry `ops = G1` assigns `carrier` twice, and `G1` may have two different carriers
  (run; `ai-artifacts/probes/concept_instance/sc7.thy`). `equalities_of` gives the two paths for it.
- **O4.** T16's form in the notification waits for the owner and "TAT framework", who settle whether a node's failure
  is told by a notification at all, or under the node alone. The rest is written without it: until then the
  notification of an equality's failure is `Proof_Job`'s own, T3.

What follows Isabelle's refusal (§7, steps 5 and 7) was to move into Isabelle for every node (the owner
to "TAT concept", 2026-12-24 08:40:47: 「让写 Isabelle 的人也看到这提示不好吗？当然 AoA 也许不应该看，但可以通过
configuration option 来关闭呀」, 08:41:41: 「好」). It is there, and off under TAT: D17. `refusal_messages` stays.

## 14. Tests

`test/test_concept_instance.py`:
- the schemas and every text of §11 against `docs/node_classes/CONCEPT_INSTANCE.md`;
- names and ids: the table of §4, two members of one family as siblings, `DuplicateName`, a bad name;
- the recoveries of §5: each condition name made, and printed as T8 quotes it; a dotted name with and without a
  family and in a concept's context (the edit takes it, its id is `instance_int_group`, `recall` shows
  `name: int.group`, and so after a restart); `where` and `use_syntax` left out;
- the field check of §6, each refusal under its path;
- placement: each row of COMMON.md §1 (an instance admitted under `Typedef` and `QuotientType`, refused under
  `LiftingContext`), an instance's context, `ConceptFamily` under a concept and under a `Typedef`;
- evaluation against Isabelle:
  - a global instance with and without parameters; a nested one; one in a `Typedef` block, on constants lifted
    there, its goal proved by `transfer`;
  - three members of a family, one without a constant; an empty list and `inherit from family` in and outside a
    family and in a concept's context;
  - undeclared variables in a condition, one and two; an unused parameter, refused outside a family and in a
    concept's context; an unused one in a family's first member, accepted, and then a later member that uses it;
  - a condition without a parameter; one whose `term` is a concept's type, with and without a name, and one whose
    `term` is another type, all with T13; one that is neither a type nor a proposition;
  - a condition whose `concept` is a type but no concept, with `use_syntax` true and false, refused by T12 and not
    by T10; the instance's own `concept` given as a name alone, accepted;
- one construct with `use_syntax` true and false on its structure premise: accepted, and refused since the bare
  names of its other condition are then no structure's. The normal subgroup of §3 would not tell the two apart,
  the command accepting it either way;
- what no structure reads: beside an unmarked `K` with a symbol of its own, an `int magma` where `K` is on `int`,
  told; where `K` is on another type, not told, the instance's concept with and without its type arguments; `K`
  marked in one term of `where`, that term left out; the sentence after an undeclared variable, after an unused
  parameter and after the command's refusal, T14 where no condition names `K`;
- `use_syntax` and `transparent` in the text sent and in the emitted file;
- the marks, the owing line, the failure sentences in both places, a proof carried over when `english` alone
  changes and not when `transparent` does; a failure carried over the same way, its header naming the instance
  before the node is evaluated again;
- printing in each mode; emission; a file that evaluates as the nodes did;
- the second command (§7a):
  - no equation, one and two; with conditions and parameters; in a concept's context; a member of a family whose
    inherited value differs, with and without a constant of its own;
  - the entry that T16 names where others stand before it: `others`, and in a family one that restates the earlier
    member (`monoid = int.monoid`, then a `carrier` that differs);
  - one entry that assigns both sides: T16 with the concept and the two paths, the rule in the concept's own header
    and in the concept of one of its components;
  - the axioms with and without a subgoal, after equations and alone;
  - a failure on the first equation, on the second and on the axioms, refuted and not proven: the sentence under
    the node and in the notification, after a restart, and carried over by an amend;
  - a failure on an equation, then an evaluation without that equation, or with another in its place; a failure on
    the axioms, then an evaluation that leaves them no subgoal: no failure block, and `valid instance` alone where
    nothing is owed;
  - a failure that names no obligation: T2 while anything is owed, nothing once nothing is;
  - the keys: after an amend of an earlier member, of two proven equations the one that remains keeps its proof; two
    components of different types whose equations print the same each keep their own proof;
  - the file of each read back by Isabelle, its proofs found by `stored_proof`;
- the shared rule (D19): `test_lift_definition.py`'s construction on `dl_length`, whose goal has no subgoal, is
  replaced: the node is valid at the evaluation, owes nothing, `construct` skips it, and its line ends with `.`. A
  node of such a class stored before the rule reads right after its next evaluation. A rerun that turns an owed goal
  into one not owed, or back, clears the stored check. A compile writes no record for it. The other tests that
  change: §12.

### A trial by a real model (2026-12-24)

What a model does with the texts of §11, which the tests cannot show. Approved by the owner as a plan of five
steps (「同意」); its files are `ai-artifacts/probes/concept_instance/trial/`, never committed.

- How: the whole `isabelle TAT -l TAT_Std -c codex <working directory> exec "<task>"` on TAT 746c75d and a real
  Isabelle, Codex 0.179.0 with the login's defaults, `gpt-6.3-astra` at effort `medium`. The working directory
  holds the concepts `monoid`, `group` and `comm_group` beforehand. Each task is one sentence of mathematics that
  names no field; proofs are left out (`construct` forbidden).
- Tasks, each run twice. Written from the task: the group of the integers; the family `int` with three members;
  `zmod n`; the opposite group of `G`; the product of two groups of one type; `sub H` in the context of `group`.
  Corrected from a mistaken instance left in the theory: one accepted with T15's notice, one refused with the
  sentence that names the structure, one refused with T14.
- Result: 18 sessions, each right with one `edit`: the six written tasks accepted at the first call, the three
  mistaken instances corrected by one amend after the agent had read the sentence. `use_syntax` was never left
  out. In 9 of the 10 sessions that use a structure's symbols the agent wrote every subscript, with `use_syntax`
  true in five and false in four; in one it set `use_syntax` and wrote none, as the sentence says. Members were
  named in full, `int.group`; the last member said `inherit from family`; `others` was not used in a written task.
- Not covered: another model or effort; proofs; larger tasks, or ones that do not name the constant; an instance
  in a `Typedef` block; `ConceptContext`. Two runs a task do not bound how often a model errs.
- Seen while preparing it, each told to "TAT concept", whose functions make the sentences:
  - the sentence prints the predicate with its theory, `Group_Basics.group G`, where HOL has a constant of the
    same short name;
  - two conditions with `use_syntax` true on structures of one type, and no subscript: accepted, every symbol
    read as the first structure's, and nothing is said;
  - where no condition names a structure, a bare symbol gets T14 and a bare name (`one`) Isabelle's text alone.
