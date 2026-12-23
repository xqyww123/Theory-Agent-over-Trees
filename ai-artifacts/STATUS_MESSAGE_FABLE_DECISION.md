# Status messages with a header of their own and a seen key: Fable's design (2026-12-23)

The owner handed W2 (parts of a notice shown once, for
`ConceptContext`) together with their (c) — 「建议 (c) 随机制走，且可设置自定义的
header 或者无 header，相同的 header 会同类项合并」 — to Fable. Its design, to
build:

## Data

```python
@dataclass(frozen=True)
class Status_Message:
    text: IsaTerm
    header: str | None        # a line ending in a colon; None: no header
    key: Key | None = None    # a key of the seen set

Ready.messages, CannotEvaluate.messages: tuple[IsaTerm | Status_Message, ...]
```

A bare `IsaTerm` is a message under the status's header (`Error:` for a
`CannotEvaluate`, `Notice:` for a `Ready`), no key. No sentinel for the
default: a class wanting a keyed message under it writes the header itself.
Name: `jobs.Message` exists (the mailbox's).

## Rendering (`Node._print_messages`), prototyped against the real `Node.print`

```python
if mode is BRIEFING:
    return False
seen = self.forest().agent.seen
whole = mode is RECALL and self.detailed(mode, depth)
blocks: dict[str | None, list[str]] = {}          # by header, in the order first written
for operation, status in zip(self._operation_names(), self.evaluation_statuses()):
    if isinstance(status, NotEvaluated) or not status.messages:
        continue
    key = (self.identity, operation)
    if not whole and key in seen:
        continue
    seen.add(key)
    default = "Error:" if isinstance(status, CannotEvaluate) else "Notice:"
    for message in status.messages:
        text, header, once = ((message.text, message.header, message.key)
                              if isinstance(message, Status_Message) else (message, default, None))
        if once is not None:
            if not whole and once in seen:
                continue
            seen.add(once)
        blocks.setdefault(header, []).append(text.unicode.rstrip("\n"))
for header, texts in blocks.items():
    if header is None:
        for i, text in enumerate(texts):
            if i:
                out.write("\n")
            emit_lines(indent, out, text)
    else:
        emit_lines(indent, out, with_message(header, "\n".join(texts)))
return bool(blocks)
```

- Merging by the header's text, across both operations of the node; a
  header at most once under a node; blocks in the order of each header's
  first written message; inside, the operations' order then the status's.
- Place: where message blocks stand today (after `print_fields`, before the
  owing line). A headed block is today's `with_message` block.
- No header: each text at `indent` (the fields' level), inner indentation
  kept, one empty line (bare `"\n"`) between two, none before the first or
  after the last. Not taken: the owner's "perhaps after a blank line"
  before the first (a one-clause addition if he wants it).
- Any written message counts as a keyed line for PRINT.md §2 (children
  under the children header). An operation whose messages are all seen
  writes nothing, records its key, brings no children header.
- Seen keys: `Briefing` writes and records nothing; `Recall` at depths 0–1
  writes every message whatever the set holds and records the operation's
  key and every written message's key; elsewhere, per operation while
  `(identity, operation)` is unseen, every unkeyed message and each keyed
  one whose key is unseen; keys take effect at once inside a rendering;
  they go through `agent.seen`, so `seen_added` logs them and a given-up
  call withdraws them. Not taken: the plan's refinement (no repeat inside
  one `recall`); keyed lines inside one header-less paragraph.
- `_forget_messages` unchanged in code: equality compares text, header and
  key; a message's own key is never discarded by the setter; a class puts
  the text into the key to have a changed text shown; an amend's
  `forget_node` removes keys under the node's identity, not root keys.

## Root keys

`Forest.item_key(name: str, item: str) -> Key` =
`(Forest.ROOT_IDENTITY, f"{name}: {item}")`; `name` a plugin tool's name or
a node class's Python name; `mcp.py`'s `_plugin_tool` uses it; a node class
may key a message under its own name or under a tool of its own plugin.

## Store and log

A bare `IsaTerm` stored as its `unicode` string, as today; a
`Status_Message` as `{"text", "header"}` (header string or nil), plus
`"key": [identity, text]`; `_status_from_store` reads both, refuses anything
else at start; schema version stays 1; the `evaluation.operation` log
record takes the same list.

## Unchanged

Every existing class (bare `IsaTerm`s), its printed text, rows and log;
`status_of_errors`, `record_from_evaluation`, the placement refusal,
`emit_lines`, `with_message`, the texts `Error:`/`Notice:`, the mark. No
existing class leaves messages under one header on both operations.

## Changes

Code: model.py (`Status_Message`, annotations and docstrings,
`_status_to_store`/`_status_from_store`, `_print_messages`,
`Forest.item_key`, docstrings of `_forget_messages` and `Node.print`);
mcp.py `_plugin_tool`; compile.py ~315 (either form's text); jobs.py
`with_message` docstring. Documents: PRINT.md §1, §2, §3, §4;
COMPILATION.md §4 ("One form per status", "Storage"); ARCHITECTURE.md
glossary "message", §3.2; CONSTRUCT_INTERACTION glossary; MODULE_STRUCTURE
§4.1 ("Status", the seen set); RENDER_BASELINES §5 (a class's header, one
fence for header-less messages); RECALL.md (messages by depth); LOGGING.md
§4 (`operation`); PLUGIN_SYSTEM §1 (`seen`/`mark_seen` row → `item_key`).

Tests (test_print.py): a class's header; no header (indent, one `""`
between two, none at the ends, inner indent kept); merging by first
occurrence incl. a custom `Notice:`; across operations, and the ending
alone when the beginning's key is seen; a keyed message once across two
nodes, unkeyed at both; all keyed and seen → nothing, key recorded, no
children header; a header-less message brings the children header;
`recall` depth 1 writes seen keyed messages and records keys, depth 2
honours them; the briefing writes and records nothing; an equal rerun
shows nothing; a rerun with one keyed text changed shows the unkeyed and
the new text only; a `CannotEvaluate`'s keyed message not repeated after a
rerun; the RENDER_BASELINES fence pinned. Store/log/compile: round trips
for custom and no header with and without key; a bare message still a
string, an old row reads; a malformed map refused at start; the
store-mirror invariant; the `operation` record; the compile report prints
a `Status_Message`'s text. Keys: `item_key` equals what `mark_seen`
writes; with the test plugin a tool-marked item keeps a keyed message from
being written and `call.seen` is true after a rendering wrote one; a
given-up call withdraws message keys. Every existing suite unchanged.

ConceptContext's side (its session): three messages with `header=None` —
the header keyed `Forest.item_key("ConceptContext", text)`, the structures
unkeyed, the syntax keyed by its own or the tool's name; `notice_text`
stops joining with blank lines.
