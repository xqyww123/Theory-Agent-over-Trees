# Plan: a node's fields where the agent's context lacks them

Rev 2, 2026-12-13 (UTC), the session "TAT framework". Rev 1 went through
a two-turn review; rev 2 makes its judge's fixes and takes in D4; a light
re-review of §2 and §3 cleared it to implement once its two text fixes
were made, which they are. Implemented 2026-12-14 and code-reviewed,
the review's fixes made. D4's wording and `Session`'s and `Theory`'s
fields (§2.4) approved by the owner, 2026-12-15 (「可以了」). D5 (§2.5)
decided by the owner, implemented and code-reviewed, 2026-12-15. What
each plugin class prints is its own session's (§4).

## 0. The problem

- An amend rebuilds the node from the construct alone (MCP_SPECIFICATION
  §3.1), so the agent must resend every authored field (ARCHITECTURE
  §6.1).
- Some authored fields are printed nowhere, or only at some depths of
  `recall`: `Define.auto_reduction` never; a theorem's premise names
  never; `LiftDefinition.code_dt`, `Session.options`, the descriptions
  and `english` only at some depths. The agent guesses them.
- In a Codex experiment (2026-12-04), 16 of 18 amends of a definition
  set `auto_reduction` from true to false, unasked and unreported; a
  stored proof relying on the simp rule then fails on replay. Several
  agents amended after seeing the definition only as a grandchild in a
  `recall` of its theory.

## 1. Decisions

The owner, 2026-12-13:

- D1. The problem is that the agent cannot see the current values.
- D2. A quickview shows a node's fields once where the agent's context
  lacks them: not for a node the agent has just added, but after its
  context was replaced (a compaction, a restart): 「如果是 the agent 刚刚
  添加的，那么不打印，但如果是 compact 后（或者重启后，总之 the context
  丢了）重新读出来的，那么我认为是需要显示的」. What a class prints is its
  own: 「quickview 的信息是每个节点自定义的，可以自主决定要打印的信息量」.
- D3. The four rules put to him and approved (「可以」):
  1. For each agent and node, a record that the node's fields are in the
     agent's context: set when the agent appends or amends the node, or a
     `recall` shows the node's fields to it; cleared whenever the agent's
     context is replaced (compaction, restart, Claude Code's `/clear` and
     `/resume`). It lives in the seen set.
  2. Where a quickview details a node (a focus) without the record, the
     class prints the fields it chooses, `auto_reduction` and the like
     included, once, and the record is set; with the record, it prints
     none.
  3. Nothing is printed for a node in `Out_Focus`.
  4. `recall` always prints every value an amend must resend, wherever
     it shows a node's fields: the recalled node, its children, and the
     grandchildren's short form.

- D4 (proposed by the review; the owner, 2026-12-14: 「D4 赞同」). An
  `amend` is refused, before anything is built, when the calling agent
  lacks the record for the node it amends; the refusal names the node and
  tells the agent to call `recall` on it and amend again. The owner's
  wording (2026-12-15), in the two-line form every refused edit renders
  — the opening line, then the cause (RENDER_BASELINES §1) —, confirmed
  in that form (「可以了」):

  ```
  Cannot amend theory_X.lemma_P
  You have not read the node. Call `recall` on `theory_X.lemma_P` first.
  ```

  The harm happens at the amend, and D1–D3
  read the record only in renderings: an agent whose context was replaced
  can amend from the briefing with no `recall`, and an agent can silently
  undo another agent's amend (the amend forgets the other agents'
  records, §2.2).

- D5 (the owner, 2026-12-15: 「我认为 (b) 也可以。这儿可能需要一个通用的
  框架，允许 each Node class 决定自己的 quickview printing 是否算
  “印全了”」). A class may print part of its fields at a quickview's
  focus, as `Define` is to, and says itself whether a print holds every
  authored field an amend must resend; only such a print sets the record
  D4 checks. That the quickview's print was shown is a second record, so
  a partial one is not repeated either (§2.5). It amends D3's second
  rule, under which every such print set the record.

- D4's check reads the seen set when the amend runs, not when the agent
  wrote it: a `recall` of the node sent in the same model turn as the
  amend satisfies it. Kept so, the limit documented in PRINT.md §4 (the
  owner, 2026-12-15: 「D4 防君子不防小人。大多数时候能工作就行，这不是
  cyber security!」).

## 2. Design

### 2.1 The record

- A framework key of the seen set (PRINT.md §4), `(identity, "fields")`:
  the node's authored fields are in that agent's context. Authored
  fields change only by an amend, which forgets the key (§2.2), so no
  evaluation or job touches it. Like every key it is cleared with the
  seen set when the agent's context is replaced (PRINT.md §4's
  compaction event), and a new conversation's agents start with empty
  sets.
- One `Conversation` method, beside `forget`, adds a key to one agent's
  set and writes its `agent.seen` record; the edit's marking and
  `mcp._background_line` use it. `Forest.render` keeps its comparison of
  the set before and after.

### 2.2 Who sets it, who clears it

- **The edit's commit.** `edit.insert` and `edit.amend` take the calling
  agent (`agent: Agent | None = None`, passed as `auto_construct` is; None
  for a caller outside the tools). Inside the commit's synchronous
  block, every node of the `created` list the commit already holds gets
  the key for that agent: for `append`, `insert_before` and
  `insert_after` the batch with its descendants; for `amend` the
  replacement and the nodes after it — never a child the replacement
  inherits, which is in no `created` list.
- **The amend's forget.** Inside the same synchronous block, in the
  pointer surgery where the replacement takes the replaced node's place
  (beside `replacement.state = old.state`), before the caller's key is
  set: the replacement's keys, a class's own included, forgotten for
  every agent (`Conversation.forget_node`), an amended node counting as
  new. Not earlier: while the amend awaits `gen`,
  a `recall` or a construct tool's quickview, which take no lock, may
  show the old node and set its key, which the commit would then hand
  to the replacement with the identity.
- **A rendering.** `Node.print`, which is final, decides for every class:
  it calls `print_fields` under `Recall`, and under `Relative_Focus` for
  a focus with neither this key nor the quickview's (§2.5); never in the
  briefing, in `Out_Focus` or on the path above a focus. After
  `print_fields` it sets the key where the class says that the print
  holds every authored field (§2.5). A class tells the two cases apart by
  `mode is RECALL` alone.
- **A call its client gave up on.** A key stands for text the agent
  received. Every key a call adds — by a rendering, by the edit's
  commit, by the background line — is also appended to a list of the
  call's, held in a context variable beside `current_call` and set by
  `_call_tool` before it starts the body; when the client gave up, the
  boundary removes those keys from the caller's set and the `given_up`
  record lists them. (Today a given-up call keeps the mailbox for the
  next call but uses up its message keys; this applies to every key.)
  A result over the client's limit is not treated so: TAT cannot tell
  what the client dropped.
- **The amend's check (D4).** `mcp.run_edit`, under the lock, right
  after the amend's target is resolved, refuses when the caller lacks the
  target's key (a new `TAT_Error` class).

### 2.3 What a class prints

- Under `Relative_Focus`, `print_fields` is called only for a focus
  whose authored fields are not in the agent's context and whose
  quickview print the agent has not seen, and the class prints what it
  chooses of its authored fields (D3.2, D5).
- Under `Recall` it prints as now, never consulting the key (PRINT.md
  §4: the seen set never abridges a rendering the agent asked for), and
  where it shows the node's fields at depths 0 to 2 its lines include
  every value an amend must resend (D3.4).
- The operations' messages are still written in every mode but the
  briefing, whether or not `print_fields` is called.

### 2.4 Session and Theory

The framework's two classes are this plan's to change, their wording
the owner's: a focus without the key prints their authored fields
(`Session`: `parent_session`, `options`, `description`; `Theory`:
`imports`, `description`); under `Recall`, `Session`'s `description` also
at depth 1 and `Theory`'s at depths 1 and 2 (D3.4).

### 2.5 Whether a print is whole (D5)

- `Node.shows_every_field(mode, depth) -> bool`, the class's: whether
  the node's line and what `print_fields` writes under it hold every
  authored field an amend must resend. By default true under `Recall` at
  depths 0 to 2 (D3.4) and false at a quickview's focus; `Session` and
  `Theory` answer true at a focus too. At `Recall`'s depth 0 every class
  answers true: the refusal sends the agent there.
- After `print_fields`, `Node.print` sets `(identity, "fields")` where
  the class answers true, and otherwise, at a focus, a second framework
  key, `(identity, "quickview")`. A focus with either key prints no
  fields.

## 3. Documents and tests

- PRINT.md §2 (the table: `print_fields` not called in `Out_Focus` or
  on the path; a focus while the agent lacks the key), §3 (§2.3; "in
  every mode but the briefing" for where the messages are written), §4
  (the key, who sets and clears it, the given-up withdrawal, D4), §7 (the
  example's reason, "writes no field, since fields are `Recall`'s
  alone"); the theory-focused examples of §2, §6 and §7 rendered for an
  agent holding the theory's key, so they keep showing what they
  illustrate.
- RECALL.md §2: the sentence that a `Session` at depth 1 writes no
  `description`, its rendered block and its test; a pointer to PRINT.md
  §3 for D3.4.
- node_classes/SESSION_AND_THEORY.md §4 (§2.4), COMPILATION.md:974 ("in
  every mode but the briefing").
- MODULE_STRUCTURE.md §4.1 (the `Conversation` method), §4.2 (the
  entries take the agent; the commit forgets and marks), §4.6
  (`run_edit` passes the agent; `_background_line` uses the method; the
  given-up withdrawal).
- MCP_SPECIFICATION.md §3.1: when the identity passes, every agent's
  record of having seen the node's fields is dropped; the refusal of D4.
  EXCEPTIONS.md §3: D4's class. RENDER_BASELINES §2: its cause line, once
  the owner approves it; test_exceptions.py pins that line with `check`,
  and the D4 cases elsewhere assert the class and its fields only.
  LOGGING.md §4: `given_up` lists the withdrawn keys.
- Tests, with a stand-in class whose `print_fields` writes `fields`
  whenever it is called, so that the tests pin the framework's gate:
  - `test_print.py`: `Out_Focus`, the path and a focus, each with its text
    and whether the key is in the set; `recall` at depths 0, 1 and 2 sets
    the key and at 3 does not, and prints `fields` whatever the key; the
    briefing sets none; a cleared set brings `fields` back; one agent
    against another. The existing assertion on the `seen` records
    (test_print.py:618) gains the focus's key.
  - `test_mcp.py`, two agents registered through `stand_ins.agent`:
    `append` marks the batch with its descendants; the other agent's
    `evaluate_to` prints `fields` once. The amend: the first agent, after
    a compaction event, calls `evaluate_to` on a theory with
    declarations (the theory gets the key, its children none), then
    amends it: the quickview prints `fields` under the inherited children
    and not under the replacement. The forget's place: while the stand-in
    `gen` waits on an event, the second agent `recall`s the node; after
    the commit it lacks the key and its next quickview prints `fields`.
  - The given-up call: an `evaluate_to` whose client gives up; the next
    quickview prints the fields and the messages again.
  - D4: an amend after a compaction is refused; after a `recall` of
    the node, its parent or its grandparent it passes; a retry without a
    `recall` is refused; agent A's amend after B's of the same node is
    refused; consecutive amends, and an amend of a node the agent
    appended, pass; a node seen only at depth 3 or in `Out_Focus` is
    refused.

## 4. Handed to the plugin classes' sessions, once this plan is cleared

Each class decides, in its own document and with the owner's approval of
the wording, what its `print_fields` prints, once, for a quickview focus
whose fields are not seen, in the class's own layout; where that and
the node's line hold every authored field an amend must resend, it
overrides `shows_every_field` to say so (§2.5). It also makes its
`recall` depths 0 to 2 show every value an amend must resend (D3.4), or,
at a depth 1 or 2 where it shows no fields, answers false. Known gaps: `Define`
(`auto_reduction`), `Theorem` (premise names), `LiftDefinition`
(`code_dt`), `Inductive` (a rule's `for_any` entries), `Section`
(`title`), `Text` (its text, written only at depths 0 and 1), every
class's `english` beyond depth 0. Their documents' §8 lead sentences,
which say the messages are written "wherever `print_fields` is called",
become "in every mode but the briefing", and their tables' `Out_Focus`
row becomes "not called"; the framework's commit may fix these, since
they state a framework fact.
