# Plan: the line telling the agent to call `construct`

Rev 3, 2026-10-30, after the review (ai-artifacts/review/construct_line/
PLAN_REVIEW.json, wf_a31806d1-868), the owner's answers, and the
re-review's five local fixes (REREVIEW.json, wf_20ba5dcb-19d: condition
met once applied, no further round). The owner's
rulings are in ai-artifacts/review/inductive/DECISIONS.md, "A global
follow-up, raised here"; this plan implements them before `monos`.

## 1. What the owner decided

- A node that owes a proof, whose construction is not started, tells the
  agent to call `construct`: "赞同只在 proof not started 的时候提示"调用
  construct" … 也包括 Theorem, Typedef".
- The full sentence is written once per agent and node class, the short
  one after it ("完整句按"每个 agent 的每个 node class 一次"").
- `recall` follows the same rule ("建议 recall 采用同样的简写规则"), a
  deviation from PRINT.md §4, which forbids the seen set to abridge a
  rendering the agent asked for in depth; flagged and approved.
- No line while automatic construction is on ("好的，赞同你的意见"). The
  reason I gave was that "not started" under automatic construction means
  the job cannot start; the review found one state where it can: after
  `cancel_construct` with `auto_construct` true the job is `NOT_STARTED`,
  ready, automatic construction on, and the next evaluation reaching the
  node starts it. The owner confirmed no line there either (问题 3
  "赞同"): the agent has just chosen to leave the start to the next
  evaluation.
- Only where the node is detailed (问题 1 "赞同做法 1"): a node shown as a
  line alone, out of focus, gets none — so that ten unstarted lemmas do
  not hang ten identical lines under every quickview; the owing line
  follows the same rule.
- The full sentence the framework's, the short one the job class's, with
  a default (问题 2 "框架给默认，允许 override"): see §2.
- This change first, then `monos`.
- The line has no name of its own ("不需要起名就不要老起名"); the
  documents describe it as "the line telling the agent to call
  `construct`".

## 2. The design

**When.** The framework writes the line under a node exactly when all of
these hold:

1. the node is detailed (PRINT.md §2: a focus, or under `recall` above
   the grandchildren), which the briefing never is;
2. the node owes the construction — `_unfinished()` is an
   `Unfinished_Construction` — and the job is `NOT_STARTED`; so a
   `Define` with no open obligation, whose `_unfinished()` is None, gets
   no line, nor does a `FAILED` job or a `SUCCEEDED` one;
3. the job's `auto_construct` is off;
4. `job.can_start()`: the node's `job_operation_status()` is `ready` and
   the class's `_check()` passes — so a node where an operation the job
   depends on failed or has not run gets no line; a nesting node whose
   job depends on its beginning alone (`Beginning_Proof_Obligation`:
   `Typedef`, `QuotientType`) gets the line even when its ending failed
   or has not run.

Condition 4 is the test `construct` makes before starting a job, so the
line never tells the agent to call `construct` where the call would
start nothing. The converse does not hold, by the rulings: `construct`
also restarts a `FAILED` job, or a `SUCCEEDED` one whose check `FAILED`
(condition 2 excludes both; their failure blocks say what failed), and
starts a job under automatic construction after
`cancel_construct` with `auto_construct` true (condition 3 excludes it).

**Where.** Under the owing line, before the failure blocks (none stands
under a `NOT_STARTED` job), at the owing line's indent. It is not a keyed
line: it carries no key and colon, so it never brings the children
header (PRINT.md §2). Under a nesting node it stands before the children
header and the children, or before the empty node's line.

```
- definition_sum_upto (unverified definition, proof not started)
  The definition is unverified until termination is proven.
  Call the `construct` tool to run the proof construction.
```

`Theorem` has no owing line; the line comes right under the node's:

```
- lemma_rev_rev (valid statement, proof not started)
  Call `construct` to prove.
```

**The text.** Two class methods on `Construction_Job`, in its wording
group beside `starting_notice` (jobs.py:423):

- the full sentence, `@final`, the framework's, composed from the title
  as `automatic_notice` is: ``Call the `construct` tool to run the
  {title}.`` — `proof construction` for every Isabelle_Std class, so it
  reads as the owner approved;
- the short sentence, overridable, its default the full sentence: a job
  class with no shorter form is never abridged, and the framework adds
  no agent-facing words beyond the full sentence. `Proof_Job` (std/
  common.py) answers the owner's ``Call `construct` to prove.``, which
  `Define_Proof_Job` inherits; so every Isabelle_Std rendering is word
  for word as approved, and no framework file says "prove" (the test
  plugins' `Note_Construction` and test_mcp's `Search` are not proofs).

**The seen set.** The key `(Forest.ROOT_IDENTITY, "construct <class
name>")`, the node class's Python name (`Theorem`, `Define`, …), unique
across loaded classes (PLUGIN_SYSTEM §5, plugin.py:282): one per agent
and node class. The forest root's identity is safe for keys of this
kind: `Conversation.forget` is called only by the status setter with an
operation's key (model.py:548) and the root has no operations, so only a
compaction clears such a key. `(0, "background")` (mcp.py:300) is the
same kind and is spelled with `Forest.ROOT_IDENTITY` too, a one-token
change outside this plan's subject, invisible to the agent. Before
writing, the framework checks the key: absent, the full sentence and the
key added; present, the job class's short one. Every rendering adds and
checks it, `recall` and quickviews alike (the approved deviation). A
compaction clears the agent's set (PRINT.md §4), so the full sentence
comes back after one. The key is logged as every key a rendering adds
(`Forest.render`'s `log.agent.seen`).

## 3. The code

- isabelle_theory_agent/jobs.py: the two class methods on
  `Construction_Job`.
- isabelle_theory_agent/model.py: a `@final` method
  `_print_construct_line(indent, out, mode, depth)` beside
  `_print_owing_line`, called right after it in `Node.print`; its guard
  `not self.detailed(mode, depth)` alone; it returns nothing, so it never
  feeds `keyed`. `Node.print`'s docstring lists it.
- isabelle_theory_agent/std/common.py: `Proof_Job`'s short sentence.
- isabelle_theory_agent/mcp.py:300: `Forest.ROOT_IDENTITY` for the 0.

## 4. The documents (edited by hand)

Checked against conditions 1–4; every other `proof not started` in docs/
is a mark table, a node not evaluated, a node at `recall` depth 2 or
deeper, a node out of focus, or a node under automatic construction.

**The one rendered example that changes:** DEFINE.md §8's quickview
block (line 677), edited in place (no new fenced block: test_define
unpacks fixed counts at :499, :643, :791, :853), with its lead-in at
:672-674 ("the owing line stands under the mark alone") rewritten.

**Prose that gains the line:**
- PRINT.md: the comment at :22 beside `print`; §2 at :102 (the messages,
  the owing line, the line, the blocks), :107-109 (the line among the
  lines that are not keyed), :147 and :188 (six more things → seven, the
  sixth → the seventh), :183 (where it appears: detailed, never in the
  briefing); §3 at :219-220; §4 at :258 — one statement: the three
  message keys and every key under the forest root's identity are the
  framework's, `(0, "background")` (CONSTRUCT_INTERACTION §5) and this
  line's key per node class, only a compaction clearing the latter; a
  class chooses any other key; and the exception, for this line alone,
  to "never to abridge a rendering the agent asked for in depth".
- RENDER_BASELINES §5: the framework's full sentence with one example,
  and that the short sentence is the job class's.
- CONSTRUCT_INTERACTION §3.2: the short sentence joins the wording row
  (:221, "class, overridable defaults from `title`"), its default the
  full sentence; the full sentence gets a row of its own marked
  "framework", as `can_start` (:214); §6: one sentence pointing to
  PRINT.md §2.
- node_classes/COMMON.md §3: `Proof_Job`'s sentences gain the short one,
  and the lead-in at :364-366 ("name the node by its id") is rewritten to
  cover a sentence that names no node.
- RECALL.md §2 (:31-34): the line among what a level gets, and that
  under `recall` too it is full once per agent and node class, short
  after.
- TYPEDEF.md §8 (:561-565), QUOTIENT_TYPE.md §8 (:594-598): the ordered
  lists gain it after the owing line.

## 5. The tests

**New, test_print.py**, with its stand-ins (test_print imports no
Isabelle_Std class): `Proof_Construction` (test_print.py:55), the job
class of `Lemma` (:72) and its subclass `Standing` (:887), gains a short
sentence as `Proof_Job` has; a new job class with no short form and a
node class using it serve the "full both times" case.
`test_the_lines_of_render_baselines_section_5` (test_print.py:248)
unpacks the section's new block too, and that block is the expected
rendering of the first case's first node, so the full sentence is no
literal in a test:

- two detailed `Lemma`s: the first full, the second short; a
  `Standing` (another class): full;
- a job class without a short form: full both times;
- a `recall` afterwards: short (the approved deviation);
- the agent's seen set cleared: full again (pins that the record lives
  there; the real clear is test_hooks.py:567, :627);
- no line under: automatic construction on, the node ready and the job
  `NOT_STARTED` (set `job().auto_construct = True` on such a node, not on
  a running or proven one); a `RUNNING`, `FAILED`, `SUCCEEDED` job; a
  job instance with `compulsory = False` (as test_jobs.py:323, :939); a
  compulsory job whose `_check()` is false (as `Never`,
  test_jobs.py:1820); a node whose evaluation failed; a node not
  evaluated; a node out of focus; the briefing;
- on `Keyed_Goal_Section` (test_print.py:942) as a focus: one child and
  nothing keyed — the line, then the child, no `contents:`; the ending
  refused — the `Error:` block, the line, `contents:`, the child; no
  child — the line, then the empty node's line.

**New, test_define:** a `Define` with no open obligation gets no line
(condition 2, on a real node).

**New, test_common:** ``Call `construct` to prove.`` read from COMMON.md
§3's new row and compared with `Proof_Job`'s and `Define_Proof_Job`'s
short sentence (no test reads that table today; DEFINE.md §8's
quickview, a fresh agent's first rendering, checks only the full one).

**Existing tests that change (measured by the review's in-memory probe,
not grepped):** test_print.py:529-536 (`lemma_P` gains the full
sentence at :529's depth 2 and the short one at depth −1 — split the
chain —, and the short one at :533 and :536; :528 and :531 do not
change) and the children-header test at :966; test_define through
DEFINE.md §8's block, and its comment at :654 ("a focus: the owing line
alone") rewritten; Isabelle-backed:
test_theorem, test_define, test_typedef, test_quotient_type,
test_lift_definition, test_section_text (:430-431, `lemma_rev_rev` at
recall depth 1 gains the line at `lines[6]`). Whether a node shows the
full or the short sentence depends on the agent's earlier calls; an
`edit`'s quickview usually shows the full one first.

**Mutants** (the pytest plugin, counting FAILED lines; a mutant that
fails to load is reported apart), each with the case that kills it:
condition 1 dropped (out of focus); condition 2's `_unfinished()` half
dropped (`compulsory = False`); its `NOT_STARTED` half dropped (`FAILED`);
condition 3 dropped (automatic construction, ready, not started);
`can_start()` replaced by `_job_operation_ready()` (`_check()` false);
the key per agent only (the other class gets full); `recall` always full
(the `recall` case); the short sentence hard-coded in the framework (the
class without a short form); `Proof_Job`'s override removed (the
test_common case); the line counted as keyed (`Keyed_Goal_Section`,
no `contents:`); the line after the children (`Keyed_Goal_Section`).
Each new test seen red before the code.

## 6. Verification

The quick suite; every Isabelle-marked test (the change is in
`Node.print`, which every class renders through; a hand-picked list
missed test_section_text), the two recall-layout tests red at HEAD
(test_datatype, test_lift_definition) reported apart. No `isabelle
build`.
