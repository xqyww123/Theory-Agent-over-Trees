# Plan: `children` on Codex, and the names of `$defs` definitions

Rev 2, 2026-12-13 (UTC), the session "TAT framework". Rev 1 went through
a two-turn review; rev 2 makes its judge's fixes, approved by the owner
(「同意」), and a focused re-review cleared it to implement once its
three small fixes were made, which they are. Implemented 2026-12-13 and
code-reviewed.

## 0. What the model reads

- Codex 0.175.0 sends each TAT tool to OpenAI with its JSON Schema whole:
  keys sorted, `const` as a one-value `enum`, an object without
  `properties` given an empty one; nothing else changes.
- The model does not read that JSON. From its own copies of its
  declaration (15, gpt-6.2-sol; not a capture of the backend), OpenAI's
  server renders it as TypeScript-like text:
  - descriptions are `//` comments, on classes, fields and `anyOf` arms;
  - every non-recursive `$ref` is expanded in place, with the
    definition's own description, at each place it is used;
  - the recursive `Construct` inside a class's `children` is shown as
    `any // $ref: "#/$defs/Construct"`, so the items of a nested list
    have no visible shape;
  - `additionalProperties` and every `$defs` name are never shown.
- The expansion is confirmed by token counts: copying every shared
  definition in place leaves the model's input unchanged, and a sentence
  in a definition used at four places is charged four times
  (AGENT_CLIENTS_MEASURED.md, "Both clients: a definition shared by
  `$ref`").
- Recursion happens only at a class's top-level `children`: PLUGIN_SYSTEM
  §3 requires it and `_validate_construct_schema` checks it at
  registration. On the served schema, `Construct` and the six classes
  declaring `children` are on a cycle, and none is once those references
  are taken out (checked 2026-12-11).
- Claude Code sends the schema as served, in NFKC form. How Anthropic's
  server presents it to Claude is not measured.
- Evidence: AGENT_CLIENTS_MEASURED.md, the real-model measurement under
  Codex's direct model tools.

## 1. Decisions

- D1 (the owner, 2026-12-11). On Codex, each class's `children` offers
  `GivenLater` alone, its description kept: the model never writes a
  construct inside another, and gives a parent's contents in a later
  `append` to it. The cost, one more call for each parent with contents,
  is accepted: 「只能接受」.
- D2 (the owner, 2026-12-11). TAT keeps one JSON Schema; the Codex
  adapter post-processes it when serving: 「the Codex adapter 做一个
  post-processing 我们还是就维护一份 JSON schema」.
- D3 (the owner, 2026-12-11). A text the agent is shown that names a
  `$defs` definition requires that definition's own description to end
  with the name in parentheses, as `specifies a structure of a concept
  (StructureSpec)`: 「赞同把这个做法定成一条规则」. On Codex the name then
  reaches the model where the definition is expanded. A test holds the
  shipped classes to it.
- D4 (the owner, 2026-12-13: 「按你建议」). On Codex a construct whose
  `children` is a list is accepted, as on Claude Code: the checks stay
  as they are.

## 2. Design

### 2.1 `children` on Codex (D1, D2, D4)

- `plugin.py` defines `GIVEN_LATER_ARM`, `{"type": "string", "enum":
  [GIVEN_LATER]}`, beside `GIVEN_LATER`; `assemble` writes it as the
  second arm of each class's `children`.
- `plugin.py` gains `given_later_only(schema)`: a deep copy of `edit`'s
  assembled schema in which, for each class that `$defs.Construct`'s arms
  name and whose entry declares `children`, that `children` becomes
  `GIVEN_LATER_ARM` with the `anyOf`'s `description` kept on it. A field
  named `children` below a class's top level is not touched. No cycle is
  left, since recursion happens only at those fields (§0).
- `TAT_Server.advertised_schema(schema)`, a static method, returns its
  argument; `Codex_Server` overrides it with `given_later_only`.
- The schema is post-processed before the tools are built, so each tool
  stays one object. `mcp.tools(forest, loaded, shown)` takes `shown`,
  the identity by default, and builds `edit` from
  `shown(loaded.edit_schema)`; `toplevel.served` passes
  `SERVERS[client].advertised_schema`, which needs no server instance.
  The one schema `edit` is built with is then what
  `validate_call_schema` validates, what `check_call` reads, and what
  `tools/list` and `_input_schema` (the SDK's check of `Mcp-Param`
  headers) show. The server holds each tool as given, as today.
- What is checked does not change (D4). `check_call` stops at the items
  of `constructs` (`_CONSTRUCTS`) and leaves them to `edit.py`, which
  checks each construct against its class's own `construct_schema`; a
  list in `children` is accepted there on both clients. A `children` that
  is neither a list nor `GivenLater` is refused on both as today, ``The
  field `children` must be a list.`` (MODULE_STRUCTURE §4.2).
- Shape of a class's `children` on Codex:
  `{"description": <the class's>, "type": "string", "enum": ["GivenLater"]}`.

### 2.2 The rule on `$defs` names (D3)

- PLUGIN_SYSTEM §3 states the rule, with its reason in one clause, in
  its bullet "Every `description` is agent-facing text", where class
  authors read about `$defs`; §1's paragraph on guidance points to it;
  TOOL_SCHEMAS.md refers to it in one sentence beside its NFKC rule.
- `test/test_plugin.py` gains one test over what TAT ships, the tools as
  the NFKC test builds them and `STD_LOADED.guidance`: each tool's
  description and every `description` in its schema, each instruction,
  and the files of each skill directory (`SKILL.md` and the text files
  beside it). In them, every code span holding a single identifier that
  equals a key of `$defs` (case-sensitive, so kinds such as `concept`
  stay outside) requires that definition's own `description` to end with
  `(<key>)`. Bare words are not read: "Session options" names no
  definition.
- No shipped text names a definition today (checked 2026-12-11); the
  first will be `Concept`'s `components` ("TAT concept", told).

### 2.3 Documents

- PLUGIN_SYSTEM §4: what each client is shown — Claude Code the
  assembled schema, Codex the same with `children` as in §2.1 — in place
  of "Every client is shown it as it is", and of "every client is shown
  the value the server takes in place of the list".
- PLUGIN_SYSTEM §3 and §1: the rule of §2.2.
- MCP_SPECIFICATION §3.1: Claude Code's schema offers `GivenLater` beside
  the list, Codex's offers it alone; a list is accepted on both.
- MODULE_STRUCTURE §4.6: the signature `tools(forest, loaded, shown)`,
  and that `edit` is built with the schema the client's
  `advertised_schema` gives. §4.4 stays true.
- CLIENT_HOOKS §3: "each with its JSON schema whole" kept; the clause
  after the dash ("the assembled schema Claude Code is shown") replaced
  by what Codex is shown of `edit` (§2.1); then what the model reads of it
  (§0).
- TOOL_SCHEMAS: one sentence referring to the rule of §2.2, beside the
  NFKC rule.
- AGENT_CLIENTS_MEASURED.md: §0's facts, if not there yet.
- `CODEX_DIRECT_MODE_PLAN.md`: one status line saying it was implemented
  (5b73c9c), and that what Codex is shown of each class's `children`, and
  with it `advertised_schema`, is replaced by this plan: §0's lines on
  every client being shown the assembled schema and on nesting, §3's
  second bullet, §4's sentence that every client's schema admits what
  the server accepts, §6's removal of `advertised_schema`, and the first
  half of C1. The body stays.
- `CODEX_SCHEMA_PLAN.md`: its status line rewritten to give the current
  status: decision 6 and the inlining stay replaced; decisions 2 and 4
  stand again in this plan's form.
- `CONCEPT_NODE_PLAN.md`'s sentence that Codex is given the schema "as it
  is" is the session "TAT concept"'s to change; it was told.

### 2.4 Tests

- `test_plugin.py`, one test: `given_later_only` over the assembled
  schema of `[Thm, Sec, Part]` equals that schema with exactly `Sec`'s and
  `Part`'s top-level `children` replaced, so `Part`'s `frame.children`
  and its definition `Layout` stay as they are; each description is
  kept, no cycle is left, and the input equals a copy taken before the
  call. And the test of §2.2.
- `test_toplevel.py`, `test_the_client_selects_the_server_and_the_bound_is_read`:
  in its loop over both clients, the `edit` tool the server holds
  (`server._tools["edit"].input_schema`) has, on Codex, `GIVEN_LATER_ARM`
  with the class's description as the `children` of `$defs.Session` and
  `$defs.Theory`, and on Claude Code the `anyOf`; its docstring says
  `edit` is built with the schema the client's `advertised_schema` gives.
  This guards the one line of `served` that gives Codex its schema.
- `test_mcp.py`: tools built with `mcp.tools(f, ld,
  Codex_Server.advertised_schema)` accept a construct with a list in
  `children` and one with `GivenLater` (D4).
- `test_every_client_is_shown_the_tool_its_calls_are_held_to` stays as it
  is.

## 3. Open

None.

## 4. After the implementation

- The owner ordered (2026-12-13, 「可以」) the 36 items of §0's
  real-model measurement run again on Codex with this change, on gpt-6.2-sol and gpt-6.1-terra, and on Claude Code with a
  real Claude model, with his logins: to see the models write nested
  constructs through `GivenLater` and `append`, and how well Claude
  follows the schema.
