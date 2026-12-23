# Rendering

Status: decided (2026-09-21, after two design reviews; the quickview's
focus and depth 2026-09-22; the marks, the fields, the blocks and the
summary 2026-09-30 with CONSTRUCT_INTERACTION.md; the owing line
2026-10-17; the caption 2026-10-24).

Every node renders itself through one method, in a **print mode** that
says what the reader is looking at, and at a **depth**, the number of
levels below the rendering's starting node:

```python
class Out_Focus: ...                        # not on the path to a focus: the node itself, no children
class Briefing: ...                         # the briefing: every node, to the bottom
@dataclass(frozen=True)
class Relative_Focus:                       # the quickview: every node of `nodes` is a focus, with what lies
    nodes: frozenset[Node]                  #   `depth` levels under it — its whole subtree at -1; a node
    depth: int                              #   above one is on the path
class Recall: ...                           # the recalled node and what is under it
PrintMode = Out_Focus | Briefing | Relative_Focus | Recall

def print(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> None         # the framework's: the line, print_fields, the messages, the owing line, the line telling the agent to call `construct`, the jobs' blocks, the children header, the children, the summary
def print_fields(self, indent: int, out: TextIO, mode: PrintMode, depth: int) -> bool  # the class's: its fields, answering whether it wrote a keyed line (§2); nothing and false by default
def mark(self, mode: PrintMode, depth: int) -> str                                     # the framework's default (§1); a class may override
def caption(self, mode: PrintMode, depth: int) -> str | None                           # the class's: a short text on the line, after the id and caption_joiner, before the mark (§1); None by default
def owing_line(self) -> str | None                                                     # the class's: one sentence on what the node owes, under the line where detailed (§2); None by default
def detailed(self, mode: PrintMode, depth: int) -> bool                                # the framework's: true for a focus and for Recall below depth 2
def _shows_fields(self, mode: PrintMode, depth: int) -> bool                           # the framework's: where print_fields is called — detailed, and under Recall or at a focus whose fields the agent has not seen (§2, §4)

caption_joiner: ClassVar[str] = ": "                 # the class's: between the id and the caption (§1)
shows_every_field: ClassVar[bool] = False            # the class's: whether, at a quickview's focus, the line and what print_fields writes hold every field an amend must resend; under Recall they do (§3, §4)
children_header: ClassVar[str | None] = None         # the class's: the phrase over its children where a keyed line stands above them (§2)
```

`indent` is a level, two spaces each; `depth` is 0 at the node a
rendering starts from. Every rendering is one call of
`Forest.render(node, mode, agent)` (MODULE_STRUCTURE §4.1) — `agent` the
agent it is for, whose seen set (§4) `mark` and `print_fields` reach
through the forest — which calls `node.print(0, out, mode, 0)`; the
framework adds one to both for each level it descends, with the
exception §2 names.

## 1. The line and its mark

A node's first line is `- <id> (<mark>)`: the id in its shortest form
(MCP_SPECIFICATION §2.1) and the mark `mark(mode, depth)` returns, the
framework's tags after it inside the parentheses (CONSTRUCT_INTERACTION
§6); no node's line is bare. A class may put a **caption** on the line,
a short text `caption(mode, depth)` answers — `None` on `Node` —, which
the framework writes after the id and the class's `caption_joiner`, `: `
on `Node`, before the mark: `- <id>: <caption> (<mark>)`. `Section`
answers its title where the node is detailed
(node_classes/SECTION_AND_TEXT.md §8); `LiftingContext`, joining with
` for `, its types (node_classes/LIFTING_CONTEXT.md §8); `Theorem`,
joining with a space, its marks where its statement is printed
(node_classes/THEOREM.md §8). The lone session's
line carries no dash, and the forest root writes no line of its own:
`Sessions:` is a header (§6).

The framework's default `mark` reads the node's own operations' instant
statuses through `evaluation_statuses()` — none for a `Session`, one for
a leaf, the beginning and the ending for a nesting node (MODULE_STRUCTURE
§4.1) — and `finished` (ARCHITECTURE §3.2). The first row that applies
wins:

| the node | mark |
| --- | --- |
| is `finished` | `complete` |
| has an operation of its own that is an obstacle: `cannot_evaluate` (ARCHITECTURE §3.3) | `failed` |
| its first own operation is `not_evaluated` — never reached, invalidated, or blocked: under a nesting node whose beginning failed, or in a tree one of whose resolved imports has no theory value | `not evaluated` |
| otherwise | `incomplete` |

`incomplete` therefore means: the node's first own operation ran, and
either a later one did not — a nesting node stopped inside, whose ending
could not run after a stop in its tree — or something under it, or
something the node itself still owes, is unfinished; under `Recall` the
summary of §2 says what. A `Session` runs no operation and is `complete`
or `incomplete` by its trees. What blocks a `not evaluated` node is not on
its line: the `failed` marks say where the obstacles are, and the tool
that ran the evaluation names the first stop in its answer
(RENDER_BASELINES §6; MCP_SPECIFICATION §4). An operation's messages
(§3) follow its status, whatever the line reads — an `Error:` block one
that is an obstacle and a `Notice:` block one that reported something:
under the default mark an `Error:` block stands beside a `failed` line,
a `Notice:` block beside a `complete` or `incomplete` one — `incomplete`
when the class still owes what the notice is about —; a class whose
mark speaks for the operations its jobs depend on
(CONSTRUCT_INTERACTION §3.1) shows another operation's messages under a
line that reads its valid or its unverified word — a `QuotientType` whose ending is refused
(node_classes/COMMON.md §3).

A class overrides `mark` to say more, and reads its instant statuses
through `evaluation_statuses()` as the default does, or the one status
its jobs see through `job_operation_status()` (CONSTRUCT_INTERACTION
§3.1). `Proof_Obligation`
answers two slots, the class's status and its proof's
(node_classes/COMMON.md §3; `Theorem`'s words, node_classes/THEOREM.md
§7). Inside the parentheses, after the mark, the framework adds its
tags: `automatic construction` on a node whose construction job has that
setting on, for every agent, and after it `needs your answer, call
\`check_construct\` to
see it` on a node whose construction job waits for the agent the
rendering is for (CONSTRUCT_INTERACTION §6).
The framework's words are RENDER_BASELINES §5's; a class's words are its
own document's.

## 2. What each mode prints

The framework writes the line at `indent`, calls `print_fields` at
`indent + 1`, writes the messages, the owing line, the line telling
the agent to call `construct` and the blocks (below), then the children
at `depth + 1`: at `indent + 1`, directly
under what was written, unless a **keyed line** stands among it — a
line carrying a key and a colon, its value on the line (`imports:
Main`) or on the lines below (`description:`, a message block's header
such as `Error:` or `Notice:`, a failure block's header over its
message), and a message without a header (§3); a field written
bare, such as `english`, the owing line, the line telling the agent to
call `construct` and a failure header closed with a period are none —,
when the
framework first writes the **children header**, the class's
`children_header` and a colon, at `indent + 1`, and the
children one level deeper. `print_fields` answers whether it wrote a
keyed line; `children_header` is the phrase, `None` on `Node`,
and a class under whose line a keyed line can stand sets its own —
`Session` `theories` and `Theory` `declarations`
(node_classes/SESSION_AND_THEORY.md §4), `Section` `declarations`
(node_classes/SECTION_AND_TEXT.md §8),
`Lifting_Block` `lifting context`, for `Lifting_Closing` and
`LiftingContext` (node_classes/COMMON.md §6, node_classes/LIFTING_CONTEXT.md §8),
`Concept_Block` `concept context`, for `Concept` and `ConceptContext`
(node_classes/CONCEPT.md §8, node_classes/CONCEPT_CONTEXT.md §8). The header is
written only where the children would be (the table below): never under
a leaf, a node in `Out_Focus` or one at `Recall`'s last depth, and
never under a node whose class sets `None`, whose children follow directly. A line
that carries no dash is not a list item and opens no level — the forest
root's header and the lone session's line (§6) — so what a node writes under it,
its fields, its children header and its children alike, stays at `indent` while `depth` still
rises, the children under a header one level in. The forest root writes no fields; the empty forest's hint, the
only line it writes under `Sessions:`, sits one level in (§6).

| mode | `print_fields` | children |
| --- | --- | --- |
| `Out_Focus` | not called | none |
| `Briefing` | not called | every child, in `Briefing` |
| `Relative_Focus(nodes, depth)`, this node in `nodes` | called until the agent has seen the node's fields, or this print, once (§4) | `depth = 0`: every child in `Out_Focus`; otherwise every child in `Relative_Focus(the children, depth − 1)`, `-1` staying `-1` |
| `Relative_Focus(nodes, depth)`, a node of `nodes` under this one | not called | every child that is in `nodes` or above one, in the same mode; every other child in `Out_Focus` |
| `Recall` | called at depths 0 and 1 | every child in `Recall`, while `depth < 3` |

So under `Relative_Focus` a node is one of three things: a **focus** — a
node of `nodes`, or under one within `depth` levels — which is detailed
and whose children are focuses one level shallower, the layer below the
last being lines only; on the **path**, above a focus, writing what it
writes off the focus; or in `Out_Focus`. `Forest.render` refuses an
empty `nodes`, a node of `nodes` outside the rendered node, and one
under another node of `nodes`.

The descent is the framework's; what a class writes under its line is
the class's, by mode (§3). Seven more things the framework
writes under a line: after `print_fields`, the operations' messages
(§3); then, when the node is detailed, the **owing line**, the one
sentence the class's `owing_line()` answers about what the node still
owes — `None` on `Node`; a class that defines answers one while its
definition is unverified (node_classes/COMMON.md §3) —; then, when the
node is detailed, owes its construction (`_unfinished()` an
`Unfinished_Construction`), the job is `NOT_STARTED`, its automatic
construction is off, and `can_start()` holds (CONSTRUCT_INTERACTION
§3.2), the line telling the agent to call `construct`: the framework's
`construct_line()`, ``Call the `construct` tool to run the proof
construction.``, the first time the agent sees it for the node's class,
and the job class's `short_construct_line()` after that, `recall`
included (§4); and then
(CONSTRUCT_INTERACTION §6), when the
node is detailed, unless an operation the node's jobs depend on is an
obstacle — its `job_operation_status()` `cannot_evaluate`
(CONSTRUCT_INTERACTION §3.1) —, one **failure block** for
the construction job when its outcome is `FAILED` and one for the check
when `check_outcome()` is `FAILED`, in that order — the construction
job's `failure_header`, the check's class's, then the
message one level deeper, the header's colon a period when the message
is empty; a `None` header prints nothing; on
every detailed rendering, the seen set aside —; then the children
header, where a keyed line stands above the children (above); and, under `Recall`, below
an `incomplete` nesting node at the last printed depth, the **summary**:
one line per group that has members — the nodes below it that are not
`failed` and whose `job_operation_status()` is `ready`
(CONSTRUCT_INTERACTION §3.1), grouped by the title their `Unfinished`
carries, construction titles first, then evaluation titles,
alphabetical within;
then the nodes `failed`, then the nodes `not evaluated`, nesting nodes
counted among them; ids in tree order, relative to the node, up to five,
the count alone past five; no period:

```
- section_Basics (incomplete)
  3 proof constructions incomplete: lemma_A, lemma_C, context_C.lemma_B
  12 proof checks incomplete
  1 node failed: definition_f
  2 nodes not evaluated: lemma_E, lemma_F
```

The summary appears under `Recall` alone, never in a quickview or the
briefing; the owing line, the line telling the agent to call
`construct` and the blocks appear wherever the node is detailed — a
focus, or `Recall` below depth 2 — and never in the
briefing, which writes nothing under a line but the empty forest's hint
(§6) and the empty node's line.

The seventh: a nesting node with no children, in a mode that shows its
children — `Briefing`, `Relative_Focus`, `Recall` while `depth < 3` —
writes where its children would go the **empty node's line**, its id the
one its own line prints, under the children header when there is one —
unless the node refuses children, `refuses_children()` answering true
(MODULE_STRUCTURE §4.1), when neither is written:

```
- theory_X (not evaluated)
  Empty so far. Call `edit` with action `append` and target_id `theory_X` to add children.
```

The same theory, one of whose imports is found nowhere (RENDER_BASELINES
§3), in a quickview for an agent whose context holds its fields (§4):
the `Error:` block is a keyed line, so the empty node's line stands
under the theory's children header:

```
- theory_X (failed)
  Error:
    Fail to load `Nowhere.Nope` because it is not found.
  declarations:
    Empty so far. Call `edit` with action `append` and target_id `theory_X` to add children.
```

## 3. Fields and messages

A class writes its fields in `print_fields`, one per line, and answers
whether a line it wrote is keyed (§2); it builds its lines relative to
`indent`, a line inside a field one `INDENT` deeper, and writes them
through the framework's `emit_lines`, as emission does (COMPILATION.md
§3). The framework calls it in two
places (§2's table), both where the node is detailed: the framework
applies the depth (`_shows_fields`), no class. Under `Recall`, at depths
0 and 1, it writes every value an amend must resend, an amend
rebuilding the node from the construct alone (MCP_SPECIFICATION §3.1) —
the refusal of an amend tells the agent to `recall` the node —; at
depths 2 and 3 the node's line stands alone. At a quickview's focus whose
fields are not in the agent's context, it writes what it chooses to show
there once, in a layout of its own: all its authored fields, a part of
them, or nothing. The class tells the two apart by `mode is RECALL`.
Its `shows_every_field` says whether at the focus the node's line and
what `print_fields` writes hold every authored field an amend must
resend, which decides whether the agent may amend the node (§4); false
on `Node`, true on `Session`, `Theory` and every class whose focus print
is whole.
What `Session` and `Theory` write
is node_classes/SESSION_AND_THEORY.md §4, what `Theorem` writes
node_classes/THEOREM.md §8.

The messages are the framework's to write, in every mode but the
briefing, whether or not it calls `print_fields`: the messages the
status values of the node's own operations carry (COMPILATION.md §4). A
message is a bare `IsaTerm`, under the header `Error:` in a
`CannotEvaluate` and `Notice:` in a `Ready` that reported something — a
run that failed in part and carried on or one that warned —, or a
`Status_Message(text, header, key)`, under a header of the class's own
or none, and shown once under its key where it has one (§4). The
framework gathers the node's messages by header, across its operations,
the messages without a header as one more group, in the order each
group's first message comes. A header is written once: the
header line at `indent`, then its messages, each of its lines one level
deeper — the block `with_message(header, message)` builds (jobs.py), the
one writer of a header over a message, which also writes the failure
blocks, the notifications and `description:`, written through
`emit_lines`; the messages joined by a line break:

```
Error:
  Type unification failed: Clash of types "nat" and "bool"
  Type error in application: incompatible operand type
```

The messages without a header stand at `indent`, the fields' level,
each keeping its own indentation, one empty line between two and none
before the first or after the last. A message written, with or without a
header, counts as a keyed line (§2).

An operation's messages are its last run's, and that run is current
exactly while the status it left stands: an invalidation replaces the
value and the messages go with it, a rerun brings its own, so an
operation that is `not_evaluated`, or given `ready` without running,
shows none. The messages are written whole under `Recall` below depth 2,
elsewhere an operation's only while the agent has not seen them, and a
keyed one only while its key is unseen too (§4); never in `Briefing`. A
class writes no
messages of its own in `print_fields`; what it has to say about a run it
returns on the status (ARCHITECTURE §6.2).

## 4. The seen set

What a class wants shown once, it remembers in the **seen set** of the
agent the rendering is for, `Agent.seen: set[Key]` with `Key = tuple[int,
str | None]`, reached through the forest (MODULE_STRUCTURE §4.1): after
writing the thing it adds a key of its own choosing, and before writing
it checks; `Conversation.forget(key)` removes a key from every agent's
set. With a key that holds the text itself, a text the agent has not
been shown yet is shown. A class can so show a part of its mark once;
`mark` and `caption` are answered before `print_fields` is called, and
`_shows_fields(mode, depth)` tells them whether the node's fields are
about to be written under the line. The framework keys each own operation's messages (§3)
`(identity, "beginning")` and `(identity, "ending")` on a nesting node
and `(identity, None)` on a leaf. An `Error:` shows again after every
run. A `Notice:` shows again only when it differs from what the
operation's last run left: when an early node changes, the nodes after
it run again, and most of them report what they reported before. The
status setter does this: it discards the key when a run leaves a
`CannotEvaluate`, or a `Ready` that is not equal to the status the
operation's last run left. An invalidation is no run, nor is the `ready`
an ending is given without running (§3). A node an amend
built has no last run, so its first notice shows. A `Status_Message`'s
key is the class's, recorded when the message is written and never
discarded by the setter: where its operation's messages show again, it
shows only while its key is unseen, so a class that wants a changed text
shown puts the text into the key, and keys no message that must show
after every run. Two keys concern a
node's authored fields (below): `(identity, "fields")` says that they
are in the agent's context, and `(identity, "quickview")` that a
quickview's focus has written what the class shows there, which was not
all of them. Those five keys are the framework's, and so is every
key under the forest root's identity, `Forest.ROOT_IDENTITY`: `(0,
"background")` (CONSTRUCT_INTERACTION §5), per node class `(0,
"construct <class name>")`, the class's Python name, for the line
telling the agent to call `construct` (§2), and the item keys
`Forest.item_key(name, item)`, `(0, "<name>: <item>")`: under a plugin
tool's name for an item the tool marks as shown (PLUGIN_SYSTEM §1), under
a node class's Python name for an item its messages show; a class may
also use its plugin's tools' item keys. The root has no operations, so
only a compaction clears these. A class chooses any other key. Every
rendering that writes the thing records it, `Recall` included,
so a quickview after a `recall` does not repeat it; a class checks the
set to keep a quickview from repeating itself, never to abridge a
rendering the agent asked for in depth — save the line telling the
agent to call `construct`, which `Recall` writes in its short form too
once the agent has seen the full one for the class. A deleted node's keys stay
behind, harmlessly: the number of a deleted node is never handed out
again (`store.next_identity` only grows). An amend keeps the replaced
node's identity (MCP_SPECIFICATION §3.1), and its commit removes every
key of the node from every agent's set (`Conversation.forget_node`): an
amended node counts as new.

The fields' key, `(identity, "fields")`, is set for the calling agent
by an edit's commit on every node the agent's constructs created — on
`append`, `insert_before` and `insert_after` the batch with what is
under it, on `amend` the replacement and the nodes after it, never a
child the replacement inherits —, and by `Node.print` once it has called
`print_fields`: under `Recall` always, at a focus where the class's
`shows_every_field` is true (§3). Where it is false, a quickview's focus
sets the quickview's key instead, `(identity, "quickview")`. A focus with
either key writes no fields, so a part of them is shown once as the
whole is; the fields' key alone says that the agent has read the node.
An amend's commit removes the node's keys first, as the identity passes
to the replacement. No job touches the fields' key or the quickview's,
and no evaluation but one that corrects an authored field (ARCHITECTURE
§6.1): its hook removes every key of the node from every agent's set
(`Conversation.forget_node`), and the node counts as new, as an amended
one does. Its fields are then written at its next print as a quickview's
focus — in the result of the call that evaluated it, where it is one —
and by every `recall`. An `amend` of a node whose key the caller lacks
is refused before anything is built, `FieldsNotSeen` (EXCEPTIONS.md §3):
the agent calls `recall` on the node, or on its parent, and amends
again. The check sees what the agent had received when the
amend runs, not when it wrote the amend: a `recall` of the node sent in
the same model turn as the amend satisfies it.

A key stands for text the agent received. Every key a tool call adds is
kept on a list of the call's, and when the client gives up on the call the
tool boundary removes those keys from the caller's set
(MODULE_STRUCTURE §4.6), so what that call would have shown is shown
again. A result over the client's limit keeps its keys: TAT cannot tell
what the client dropped. What a plugin's tool marks is seen within the call
at once, and its keys join the set when the tool's function has returned its
text; a refusal adds none.

A compaction event — TAT learning that an agent's context was replaced:
on Codex the `PreCompact` and `PostCompact` hooks, which name the agent,
and a `SessionStart` of the main conversation; on Claude Code, where no hook
names the agent, a compaction boundary in the agent's own transcript,
a new transcript path, or the part of the transcript TAT had read no
longer there, found at the agent's next announcement
(CLIENT_HOOKS.md, MODULE_STRUCTURE §4.6) — clears that agent's set
whole, with what the plugins' tools keep for it (`agent_state`,
PLUGIN_SYSTEM §1), and that agent's alone: nothing it was shown can be assumed. On
Claude Code a `/clear` or a `/resume` counts as a compaction of every agent running
across it, a background subagent whose context it leaves in place
included. The agent then reads the briefing itself, `recall` with no id
(§5). Rendering is synchronous, so the set needs no lock.

## 5. The three renderings

- The **quickview** closes the body of the results of `edit`, `move`,
  `delete`, `evaluate_to`, `construct` and `cancel_construct`, before
  the messages and the trailer (CONSTRUCT_INTERACTION §5): `Forest.render` of
  the forest root in `Relative_Focus(nodes, depth)`, the nodes the call
  was about and how deep under them it looks. No other tool result
  carries one: `check_construct` and `answer` end with their own lines
  (CONSTRUCT_INTERACTION §5).

  | tool | `nodes` | `depth` |
  | --- | --- | --- |
  | `edit` | the nodes the call added — on `amend`, the replacement and those after it | `-1` |
  | `move` | the moved node | `-1` |
  | `delete` | the deleted node's parent | `0` |
  | `evaluate_to` | the destination | `0` |
  | `construct`, `cancel_construct` | the nodes the call names | `0` |

  Every node a call added is shown, to the bottom, without the fields its
  caller wrote (§4) — with them where the call's evaluation corrected
  one; the rest of the forest is the path and the lines
  beside it.
- The **briefing** is `recall` with no id (RECALL.md): `Forest.render`
  of the forest root in `Briefing`, for the calling agent — every node
  of the forest, one line each, to the bottom; what an agent reads
  after its context was replaced (CONSTRUCT_INTERACTION §8).
- `recall` with no id is the briefing above. `recall` with an id is
  `Forest.render` of the recalled node in `Recall` (MCP_SPECIFICATION
  §1.1): the node and its children with every field (§3) and everything
  written where a node is detailed, the grandchildren and the level below
  them with their lines and the messages the agent has not seen, under an
  `incomplete` nesting node at depth 3 the summary of §2, and nothing
  deeper.

## 6. The forest root

Two or more sessions — here in a quickview whose focus is `theory_X`,
for an agent whose context holds its fields (§4):

```
Sessions:
- session_A (complete)
- session_B (incomplete)
  - theory_X (not evaluated)
    Empty so far. Call `edit` with action `append` and target_id `theory_X` to add children.
```

Exactly one: neither `Sessions:` nor the list. The framework's `print`,
descending from the forest root into its only child at `depth >= 1`,
writes the session's line without the dash and keeps what the session
writes under it at the same indent; a `recall` that starts at the
session itself, at depth 0, keeps the dash. The same quickview:

```
session_A (incomplete)
- theory_Base (complete)
- theory_X (not evaluated)
  Empty so far. Call `edit` with action `append` and target_id `theory_X` to add children.
```

None, in every mode:

```
Sessions:
  There are no Isabelle sessions yet. Call `edit` with action `append` and target_id `Sessions` to declare one.
```

`Sessions:` is a header, not a node's line, and carries no mark.

## 7. An example

The quickview after an `evaluate_to` on `theory_X` — the focus, at depth
0 — for an agent whose context holds the theory's fields, in a forest of
one session and three theories; `definition_f` failed
with a two-line message, `lemma_P` after it is blocked, `lemma_A` before
it ran and still owes its proof, and `theory_Y`, which imports
`theory_X`, was invalidated by the edit that put `definition_f` there;
the result's first line, above this quickview, is `Evaluation stopped at
definition_f.` (TOOL_SCHEMAS.md §4):

```
session_A (incomplete)
- theory_Base (complete)
- theory_X (incomplete)
  - lemma_A (valid statement, proof not started)
  - definition_f (invalid definition)
    Error:
      Type unification failed: Clash of types "nat" and "bool"
      Type error in application: incompatible operand type
  - lemma_P (not evaluated, proof not started)
- theory_Y (not evaluated)
```

The lines with a dash, the default marks and the message block are the
framework's (§3), `Theorem`'s and `Define`'s marks the classes' own.
`theory_Base` and `theory_Y` are
in `Out_Focus`; `theory_X` is the focus, and writes no field, the
agent's context holding them (§4) — its beginning ran and the stop inside
it kept its ending from running, so it is `incomplete`; the call's depth
is 0, so its children are in `Out_Focus`. `lemma_A` ran and still owes its
proof: `With_Proof_Obligations`'s two-slot mark (node_classes/COMMON.md
§3). `definition_f` is a `Define`, whose line reads `invalid definition`
where Isabelle refused the definition (node_classes/DEFINE.md §7); the
block is the framework's `Error:` for its `CannotEvaluate`, and stands
here to fix the block's place.

## 8. The classes' own marks and fields

`Theorem`'s are node_classes/THEOREM.md §7 and §8, `Define`'s
node_classes/DEFINE.md §7 and §8, `Inductive`'s node_classes/INDUCTIVE.md
§7 and §8; `Section`'s caption and `Text`'s text are
node_classes/SECTION_AND_TEXT.md §8, `LiftingContext`'s caption
node_classes/LIFTING_CONTEXT.md §8.
