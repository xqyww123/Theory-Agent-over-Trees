# Plan: the clients' limits on a tool result, and TAT's check of its own

Rev 2, 2026-12-13 (UTC), the session "TAT framework". Rev 1 went through
a two-turn review; rev 2 makes its judge's fixes, all the author's under
the owner's delegation; a focused re-review cleared it to implement once
its three small fixes were made, which they are. Implemented 2026-12-13;
both confirmation runs of §2.4 agreed with §0; code-reviewed, its four
small fixes made.

## 0. What the clients do

Measured on Claude Code 2.1.345 and Codex 0.175.0
(AGENT_CLIENTS_MEASURED.md, "Both clients: the limits on a tool
result"). Every TAT result is one text block
(`mcp_server._call_tool_result`).

- Claude Code.
  - A successful result arrives whole while its length in UTF-16 code
    units is at most 50,000. A longer one is saved to a file, and the
    model is given its path and the first 2,000 units.
  - `MAX_MCP_OUTPUT_TOKENS` (default 25,000, estimated as
    floor((units + 2) / 4)) is checked first, but text within 50,000
    units never reaches it, so raising it changes nothing for text.
  - A tool's `_meta["anthropic/maxResultSizeChars"]: N` in `tools/list`
    sets the limit to min(N, 500,000) and skips the token check for
    text. Measured with a stdio stand-in server and tool search off;
    §2.4's confirmation run checks it under TAT's own server.
  - An error result (`isError`) is cut when, its trailing white space
    removed, it is longer than 11,024 units: the first 5,000, a line
    counting the rest, the last 5,000. No setting changes this.
- Codex.
  - The output is a header, `Wall time: {secs:.4} seconds\nOutput:`,
    then the text; each costs ceil(UTF-8 bytes / 4) estimated tokens, the
    header 9 under 10,000 s and 10 from 10,000 s on. The budget is
    ceil(1.2 × L), L = 10,000 by default, so one block arrives whole up to
    47,964 bytes. A longer one is cut in the middle, its head and tail
    kept; the count in the marker the model reads is wrong (Codex cuts
    twice). Error results are cut alike.
  - `[mcp_servers.TAT.tools.<tool>] output_token_limit = L` in TAT's
    `.codex/config.toml` sets L for that tool alone and wins over every
    other setting. Measured with a stdio stand-in server from the main
    thread, and confirmed under TAT's own `Codex_Server` files and from a
    subagent, whose thread owns its own MCP connections (§2.4).

## 1. Decisions

- D1 (the owner, 2026-12-13). TAT takes the clients' limits into account
  and checks itself; a result over the limit is logged: 「要考虑长度的。我们
  要有自检……超过了长度可以写日志吗？」.
- D2 (the owner, 2026-12-13: 「按你建议」). On Codex every TAT tool has
  `output_token_limit = 32000`.
- D3 (this session's, under the owner's delegation of 2026-12-13: 「这些
  实现细节都交你自决了」). On Claude Code every TAT tool carries
  `_meta["anthropic/maxResultSizeChars"] = 128000`, the owner's 32K
  tokens at Claude Code's own estimate of four units a token, in place of
  `MAX_MCP_OUTPUT_TOKENS=32000`, which changes nothing for text (§0).
- D4 (this session's, under the same delegation). Following
  CONSTRUCT_INTERACTION §8, the floor is raised to the versions §0 was
  measured on: `Claude_Code_Server.measured_version` 2.1.345,
  `Codex_Server.measured_version` 0.175.0.

## 2. Design

### 2.1 Raising the limits

- `mcp_server.py` gains two constants beside `CODEX_SCHEMA_MAX_BYTES`:
  `CLAUDE_CODE_RESULT_MAX_UNITS = 128_000` and
  `CODEX_OUTPUT_TOKEN_LIMIT = 32_000`, each with a one-line comment
  naming CLIENT_HOOKS.
- Claude Code: `_list_tools` gives each tool `meta` from
  `self.tool_meta`, a class attribute: `None` on `TAT_Server`,
  `{"anthropic/maxResultSizeChars": CLAUDE_CODE_RESULT_MAX_UNITS}` on
  `Claude_Code_Server`.
- Codex: `Codex_Server._client_files` writes, after the
  `[mcp_servers.TAT]` table, one table per tool the server holds,
  `f"[mcp_servers.{SERVER_NAME}.tools.{toml_string(name)}]"` with
  `output_token_limit = CODEX_OUTPUT_TOKEN_LIMIT`: the name a quoted key,
  as every changing value reaching a TOML file is (MODULE_STRUCTURE
  §4.6). The names come from `self._tools`, so a tool added later is
  covered.

### 2.2 The check (D1)

- `TAT_Server.over_limit(text, is_error, duration) -> Over | None`, one
  method a client class defines, a pure function of what the client
  receives, computes the client's own measure of the result and returns,
  when the client would not pass it whole, the measure, the limit and the
  unit; `Over` is a small frozen dataclass.
  - Claude Code: success, `units(text) > CLAUDE_CODE_RESULT_MAX_UNITS`;
    error, `units(text.rstrip()) > 11_024`; `units` the UTF-16 length;
    `duration` unread. Unit: UTF-16 code units.
  - Codex: `ceil(len(f"Wall time: {duration:.4f} seconds\nOutput:".encode())
    / 4) + ceil(len(text.encode()) / 4) > ceil(1.2 ×
    CODEX_OUTPUT_TOKEN_LIMIT)`, for error results too, the header in
    Codex's own format. Its `Over` gives as the measure that sum, header
    included, and as the limit the budget ceil(1.2 ×
    CODEX_OUTPUT_TOKEN_LIMIT) = 38,400, the number it is compared with.
    Unit: estimated tokens.
- `_call_tool` runs it on the composed text it is about to return (the
  body's text with the delivered messages and the trailer), with the
  call's `is_error` and the `duration` it already computes, and when the
  client would not pass it whole writes one `warning` record of the `tool`
  category, `result_over_limit`: the tool, `is_error`, the measure, the
  limit, the unit and `message`, which LOGGING §3 requires of every
  warning. The event is declared as `unannounced` is,
  `result_over_limit(self, *, tool, is_error, measure, limit, unit,
  message)`. The sentence, built in one place from the `Over`:
  `The <result|error result> of <tool> is <measure> <unit>, over the
  client's limit of <limit>; the client does not pass it to the model
  whole.` — numbers with thousands separators; no plural branch, the
  measure always above a limit of at least 11,024. The result is sent as
  it is: the check reports and changes nothing the agent receives.
- `log.py`'s `_event` refuses, when a module defines its events, a
  `warning` or `error` event that declares no `message`, so such a slip
  fails at import, not inside a tool call.
- A result given up (`given_up`) or answered while ending is not checked:
  nobody receives the first, and the second is one fixed line.

### 2.3 Documents

- CLIENT_HOOKS §2 (Claude Code): the result limit, its measure, the
  `_meta` TAT sets and why not `MAX_MCP_OUTPUT_TOKENS`; the error-result
  cut. §3 (Codex): the measure, the per-tool `output_token_limit`, the
  wrong marker count; its listing of `config.toml` gains
  `[mcp_servers.TAT.tools."<each tool's name>"]` with
  `output_token_limit = 32000` after `[mcp_servers.TAT]`, and its prose
  says TAT writes one such table per tool it lists. The client versions
  it names follow D4.
- CONSTRUCT_INTERACTION §8: the floor versions (D4).
- LOGGING §4, `tool`: the row `result_over_limit`, with `message` and
  its sentence, as `report_undelivered`'s row gives its own; on Codex the
  measure counts the header and the limit is the budget.
- MODULE_STRUCTURE §4.6: `over_limit` and `tool_meta` among what a
  client class defines; the sentence listing each tool with its
  description, schema and `readOnlyHint` also names the client's `_meta`.
- AGENT_CLIENTS_MEASURED.md: §0's facts in a section of their own, with
  the report's path and §2.4's confirmation runs.
- `CODEX_DIRECT_MODE_PLAN.md`: a status line saying this plan replaces
  C5 (the clients' output limits, left open), §0's last bullet on the
  output limit, and §2's clause "which TAT does not set".

### 2.4 Tests

- `test_mcp_server.py`:
  - Claude Code's `tools/list` carries the `_meta` on every tool and
    Codex's none.
  - `configured()` gives the server one stub tool whose name needs
    quoting, `a.tool`, so the CLIENT_HOOKS §3 listing test pins the table
    and the quoting; with several tools, `mcp_servers.TAT.tools` has one
    key per tool name, each `{"output_token_limit": 32000}`.
  - `over_limit` at the boundaries: Claude Code 128,000 / 128,001 units
    with ASCII and with a two-unit character, an error result of 11,024 /
    11,025 units and one whose excess is trailing white space; Codex
    153,564 / 153,565 bytes at a short duration, with a multi-byte
    symbol, and 153,560 / 153,561 at a duration of 10,000.0 s. On the
    over side the whole `Over` is asserted: Codex 153,565 bytes at a short
    duration and 153,561 at 10,000.0 s, (38,401, 38,400, estimated
    tokens); Claude Code 128,001 ASCII, (128,001, 128,000, UTF-16 code
    units).
  - On the `serving` harness with `Claude_Code_Server`: a successful
    result of 11,105 units writes no record; then a message of 11,100
    units waits for the caller, the tool raises a short `TAT_Error`;
    exactly one `result_over_limit` record is written,
    `is_error` true, the measure the UTF-16 length of the composed text,
    the limit 11,024, the unit and its `message`, mirrored at WARNING; the
    text returned is the composed text, whole. The body's text alone is
    far under every limit, so measuring it instead, or passing a wrong
    `is_error`, fails the test.
- `test_hooks.py`, `test_the_client_info_check`: its versions move to
  the new floor's edges (D4) — Claude Code 2.1.345 and a later one such
  as 2.1.346 served, 2.1.344 refused; Codex 0.175.0 served, 0.174.9
  refused; the cross-client case takes 2.1.345, so the name alone
  refuses it. The other tests read `measured_version` and need no edit.
- `test_log.py` or the module's own test: `_event` refuses a `warning` or
  `error` event without `message`.
- Confirmation in TAT's own setup, fake models, once, both done
  2026-12-13 and agreeing with §0 (AGENT_CLIENTS_MEASURED.md):
  - Codex: TAT's `Codex_Server` with the `config.toml` its `configure`
    writes and an `output_token_limit` of 32,000, from the main thread
    and from a spawned subagent: 153,564 ASCII bytes whole, 153,565 cut.
    The agent directory first had `.claude/`, `.agents/` and `.mcp.json`
    made: without them Codex 0.175.0 does not spawn the subagent, a defect
    outside this plan (CODEX_MISSING_CLIENT_PATHS_PLAN.md).
  - Claude Code: TAT's `Claude_Code_Server` with its `_meta`, tool search
    on; results of 128,000 and 128,001 units from the main conversation
    and from a subagent; the first whole, the second saved to a file.

## 3. Not in this plan

- What a tool does to keep its results short. Two designs depend on the
  limits and are told them once this plan is implemented, each session
  correcting its own sentences:
  `contrib/Semantic_Embedding/ai-artifacts/CONCEPT_SEARCH_PLAN.md` §3.5
  (the session "semantic concept"), whose layer bounds a call's result
  against Codex's old cut; and `ai-artifacts/QUERY_TOOLS_PLAN.md` §3.5 and
  §8 F3 (the session "TAT query"), which state that cut and set no bound.
- Claude Code's clearing of old results and either client's compaction
  (not measured).
