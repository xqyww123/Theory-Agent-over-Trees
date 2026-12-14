# Plan: Codex is given TAT's tools directly, with the assembled schema

Rev 3, 2026-12-07 (UTC), the session "TAT framework". Reviewed
(workflow wf_65f9210b-d60) and re-reviewed (wf_c2b4b56e-f66); this
revision answers the re-review, after which implementation may start.
Implemented (5b73c9c). What Codex is shown of each class's `children`,
and with it `advertised_schema`, is replaced by
`CODEX_CHILDREN_AND_DEF_NAMES_PLAN.md` (2026-12-13): §0's lines on every
client being shown the assembled schema and on nesting, §3's second
bullet, §4's sentence that every client's schema admits what the server
accepts, §6's removal of `advertised_schema`, and the first half of C1.
The clients' limits on a tool's output are replaced by
`TOOL_OUTPUT_LIMITS_PLAN.md` (2026-12-13): §0's last bullet, §2's clause
that TAT does not set `output_token_limit`, and C5.

## 0. What this plan does

Every model in Codex's catalog but `gpt-5.5` makes its session a
**code-mode-only session**: the model reaches an MCP server's tools only from a script it
has Codex run, through Codex's tool `exec`, and reads each tool's schema
as a TypeScript declaration Codex renders from it. The setting
`[features.code_mode] direct_only_tool_namespaces` names tool
namespaces, one a server, whose tools Codex gives the model instead as
**direct model tools**: function tools of the request, their JSON
schemas whole.

TAT serves Codex in a code-mode-only session today, and shows it **the
Codex view** of `edit`'s schema, bent to fit the rendering: every `$ref`
inlined, every node's `children` replaced by the one value `GivenLater`
(`ai-artifacts/CODEX_SCHEMA_PLAN.md`). This plan makes TAT's tools direct
model tools. Codex is then shown the schema Claude Code is shown — the
assembled one, references and recursion kept, `GivenLater` an arm beside
each `children` array (§4) — and the Codex view goes.

What changes for a Codex agent:

- it can give a node's contents in the same call, nested, where today it
  must make one call for each level;
- it reads every description of the schema, where today it reads those
  that stand on a field;
- a message its parent sends while it waits on a TAT call reaches it when
  the call returns, as on Claude Code, where today it reaches it at the
  script's next yield (§5);
- a TAT result longer than Codex's limit for a tool's output is cut, and
  the model cannot raise the limit, as it can for a script's output; the
  limit is a little higher than a script's default, so only a model that
  raised a script's limit loses anything (§2).

## 1. Decided by the owner

- D1 (2026-12-04): 「确认采用 direct 模式加保留引用」.
- D2 (2026-12-04, before D1): 「如果 direct 的方式可行，那我们就不用修改/移动
  the description 了」. `ai-artifacts/CODEX_DESCRIPTION_PLAN.md` is shelved.
- D3 (2026-12-06): what needs no discussion with him is the author's to
  decide: 「不需要跟我讨论的问题我交给你自决」. The choices of §9 are made
  under it.

- D4 (2026-12-06): `GivenLater` stays. 「否决。GivenLater 其自身就是很重要
  的。LLM 不一定能一口气把所有的证明想出来，GivenLater 允许 LLM 一步一步地给」

- D5 (2026-12-07): every client's schema shows `GivenLater` (§4).
  「要让 agent 在 schema 里看到 GivenLater」

## 2. Measured

**With real models** (the session "TAT concept", on the owner's order;
Codex 0.174.0, a ChatGPT login, reasoning effort low; the real
`Codex_Server` serving `edit`, `recall`, `move` and `delete` over a fake
forest of the classes TAT ships). Four arms: a code-mode-only session
with the Codex view; the same with a view whose descriptions stand on
fields; direct model tools with the assembled schema of the day, whose
`children` was the class's array alone; direct model tools with the
Codex view. The runs kept, 147 (44, 40, 44, 19 by arm), are in
`/tmp/claude-1002/-home-qiyuan-Current-MLML/eb123cb7-dc45-4906-8691-ace0844c7d66/scratchpad/codex_refs/exp/runs/`,
which a cleaning may take; their tables and the scripts are in
`ai-artifacts/probes/codex_direct_mode/exp/`.

- Direct model tools are selected by `[features.code_mode]
  direct_only_tool_namespaces = ["mcp__TAT"]` in the `.codex/config.toml`
  TAT writes, `tool_input_schema_max_bytes` kept raised; without the
  raise Codex compacts the schema to 353 bytes.
- The backend accepted the assembled schema in every request: `$defs`,
  36 `$ref`s, the recursion through `children`. Calls with nested
  `children` were accepted, to 5 levels below a theory and 34 constructs
  in one call.
- Asked what the tool says a `typedef` and a `definition` are, and for
  the description of `Mixfix`'s infix arm, all three models answered "not
  stated" under the Codex view and quoted the texts word for word with
  direct model tools.
- Construction tasks T1–T6 on gpt-6.2-sol, 3 runs a cell: every first
  call accepted and every run complete in all four arms. `edit` calls a
  run: 4.4 under the Codex view, 1.3 with direct model tools and the
  assembled schema; input tokens a run 128k against 69k; about 30% less
  time. Direct model tools with the Codex view keep its call counts.
- Two compactions in the middle of one turn, run on OpenAI's servers
  under the ChatGPT login with direct model tools: no TAT call ended
  between `PreCompact` and `PostCompact` in either
  (`q4_compact_B_g62sol_r1`; `review/compaction/`).
- `PreToolUse` announced every TAT call in every arm, the announcements
  as many as the calls (175 with direct model tools and the assembled
  schema); `Stop` ran once a run. Every direct call was served under
  `default_tools_approval_mode = "approve"`. A subagent saw `edit` as a
  direct model tool and its nested call was accepted; `SubagentStop`
  reached TAT. After a forced compaction the run went on with no refusal.
- A direct model tool is absent from `ALL_TOOLS`: the model cannot call
  it from an `exec` script.

**With a fake model**, the real `Codex_Server` with
`direct_only_tool_namespaces` appended to the file it writes, on Codex
0.163.0 — installed, and the lowest TAT admits — and 0.174.0 (this
session and the reviews, 2026-12-04 to 2026-12-07;
`ai-artifacts/probes/codex_direct_mode/`):

- Both honour `direct_only_tool_namespaces`: the first request carries `edit` as a direct
  model tool under the namespace `mcp__TAT`, given at once, not behind a
  tool search, with 22 `$defs` entries and 36 `$ref`s and every
  description, a class's own and an `anyOf` arm's among them; the two
  requests are byte-identical (`server163/`, `server174/`). Codex
  rewrites three things: a `const` becomes a one-valued `enum`, a bare
  object gains `"properties": {}`, and the keys of every `properties` and
  `$defs` are sorted.
- On 0.163.0 a subagent's direct call is announced, named the subagent's,
  passes the sandbox check and is served; a call of 75 seconds is served.
- A user's `[features] code_mode_only_strict_3p_tools = true` in
  `$CODEX_HOME/config.toml` undoes `direct_only_tool_namespaces` on both
  versions: no `mcp__TAT` namespace, and `edit` back inside `exec`, partly
  `unknown`, with no word to TAT; the user is warned only that a feature
  under development is on. With `code_mode_only_strict_3p_tools =
  false` in TAT's file, which outranks the user's, `edit` is a direct
  model tool again (`review/strict/`).
- A call made from an `exec` script carries `_meta.callId`
  `exec-<uuid>`; a direct call carries the backend's `call_…` id. Codex
  does not document either form.
- A subagent waits on a TAT call of 75 seconds; its parent sends it a
  message at 11 seconds. In a code-mode-only session the message reaches
  the subagent at 38 seconds, at the script's first yield, the call still
  running; with direct model tools at 82 seconds, after the call's output
  (`review/message/`, on 0.163.0, and with direct model tools on
  0.174.0).

**From Codex's source** (0.163.0): a direct call's output reaches the
model behind `Wall time: N seconds\nOutput:`, cut to the model's
truncation policy, 10,000 tokens and a fifth more for the catalog's
models (`core/src/tools/context.rs:185-214`,
`core/src/tools/handlers/mcp.rs:236-240`); a server's tool may set its own
`output_token_limit` (`config/src/mcp_types.rs:85-87`), which TAT does not
set; an `exec` script's output is cut at 10,000 tokens unless the model
raises it (`core/src/unified_exec/mod.rs:74`). The server's
`tool_timeout_sec` holds in the MCP call path both kinds of tool share
(`codex-mcp/src/binding.rs:389`); Codex's own default is 300 seconds. A
thread compacts in the middle of a turn only once its calls have
returned (`core/src/session/turn.rs:3280-3289`).

**Measured after implementing** (§8; `after/`, `nine/`): every item of
§8's list holds on 0.163.0 and 0.174.0 with TAT's own files unmodified,
and the real backend accepted one request carrying all nine tools.

**Not measured**: reasoning efforts other than low; 0.163.0 against the
real backend, whose request is the same; `evaluate_to`, `construct`,
`cancel_construct`, `answer`, `move` and `delete` called by a real model;
how an agent of either client divides its work between nested `children`
and `GivenLater` when the schema offers both (§4).

## 3. The change

- `.codex/config.toml` gains, in its `[features]` table,

  ```toml
  code_mode_only_strict_3p_tools = false
  ```

  and the table

  ```toml
  [features.code_mode]
  direct_only_tool_namespaces = ["mcp__TAT"]
  ```

  the namespace being `mcp__` and the server's name.
  `tool_input_schema_max_bytes` stays: Codex compacts a schema above it
  whatever the tool's exposure.
- Codex is shown each tool's schema as it is: the assembled `edit` schema,
  as Claude Code is. No server class shows another schema, so the
  per-client schema, `advertised_schema`, goes, and so does
  `plugin.given_later_inlined`.
- A call is held to the assembled schema as before.

What still makes TAT's tools nested tools of `exec`, undoing
`direct_only_tool_namespaces`, is what outranks TAT's file: a `-c` the
user gives after TAT's launch arguments, an administrator's managed
configuration, or a later Codex. Then most of
`edit`'s classes reach the model as `unknown`, and TAT serves the calls;
it does not read the form of a call's id, which Codex does not document.
TAT leaves a user's own `-c` to the user as it does today: a `-c
features.multi_agent_v2=false` silently takes the refusal of an
interruption away.

## 4. `GivenLater`

`GivenLater` stays (D4): the server accepts `children: "GivenLater"` from
every client where the class declares `children` and takes the construct
as one without `children`. `append`'s part of `edit`'s `action`
description no longer names it, for every client (the owner, 2026-12-09,
to the session "TAT concept": 「直接把 `(the way to give children marked
`GivenLater`)` 这段删除」):

```
append: add the constructs at the end of the target's children
```

Every client's schema shows the value (D5): `assemble` writes each
class's top-level `children` declared as an `anyOf` of two arms,
the class's array and the value, the class's description kept on the
`anyOf`:

```jsonc
"children": { "description": "The session's theories",
              "anyOf": [ { "type": "array", "items": { "$ref": "#/$defs/Theory" } },
                         { "type": "string", "enum": ["GivenLater"] } ] }
```

Every client's schema then admits what the server accepts and shows the
value the sentence names; no sentence is added. On a class that declares
`children`, a value that is neither a list nor `GivenLater` is refused as
today, ``The field `children` must be a list.``. A class's own
`construct_schema` stays as its author wrote it and as registration
checks it; only the assembled schema shows the `anyOf`. Nothing checks a
construct against the assembled schema: `check_call` and
`validate_call_schema` pass over `edit`'s constructs, and `edit.py` checks
each against its class's own schema.

## 5. What rests on the script, in the documents

Five passages say what follows from the model calling TAT's tools from a
script:

- CLIENT_HOOKS.md §3, and CONSTRUCT_INTERACTION §8 after it: a call can
  end between `PreCompact` and `PostCompact`, its result delivered into
  the new context — the reason given for clearing a thread's seen set at
  both hooks;
- CLIENT_HOOKS.md §4 and CONSTRUCT_INTERACTION §1: the script can hold a
  result back until after a compaction, or for ever;
- CONSTRUCT_INTERACTION §7: a message reaches a busy subagent at its next
  step, "within about half a minute (Codex)".

With direct model tools a call's result is the function call's output,
which no script holds, and a thread takes its next step, and compacts,
only when its calls have returned (§2). A call is made from an `exec`
script only when a setting that outranks TAT's file undoes
`direct_only_tool_namespaces` (§3). So:

- Both compaction hooks stay registered (C6). CLIENT_HOOKS §3's reason
  says what is true: with direct model tools Codex finishes a thread's
  calls before it compacts; a call made from an `exec` script can end
  between the two hooks. CONSTRUCT_INTERACTION §8 stays as it is.
- The passages on a result held back say it of a call made from an
  `exec` script.
- CONSTRUCT_INTERACTION §7's clause becomes one rule for both clients: a
  message to a busy subagent arrives at its next step, which a subagent
  waiting on a TAT call takes when the call returns.

## 6. Code

`isabelle_theory_agent/mcp_server.py`:

- a constant `TOOL_NAMESPACE = f"mcp__{SERVER_NAME}"`, and `TOOL_PREFIX`
  becomes `TOOL_NAMESPACE + "__"`, so the namespace the configuration
  names and the prefix the hooks match are spelt once;
- `Codex_Server._client_files`: §3's line in `[features]` and its table;
- `Codex_Server.advertised_schema` and `TAT_Server.advertised_schema`
  removed; `__init__` holds the tools as given; the imports of
  `given_later_inlined` and of `dataclasses.replace`, used there alone,
  removed;
- `CODEX_SCHEMA_MAX_BYTES` stays, its comment saying the bound holds for
  every exposure.

`isabelle_theory_agent/plugin.py`: `given_later_inlined` removed;
`GIVEN_LATER` stays, read by `edit.py` and by `assemble`, which writes
each class entry's top-level `children` as §4's `anyOf`, a fresh dict
over the class's array and the class's description.

`isabelle_theory_agent/edit.py` and `tools/edit.jsonc` do not change.

## 7. Documents

- `docs/CLIENT_HOOKS.md` §3: a code-mode-only session and direct model
  tools; `direct_only_tool_namespaces`, under which alone Codex gives
  TAT's tools as direct model tools, and `code_mode_only_strict_3p_tools`,
  which a user's file could otherwise turn on against it; that Codex
  compacts a schema above `tool_input_schema_max_bytes` whatever the
  tool's exposure; the configuration block, which `test_mcp_server.py`
  holds the written file to; the compaction passage's reason (§5). §4:
  the passage on a result held back says it of a call made from an
  `exec` script.
- `docs/CONSTRUCT_INTERACTION.md` §1: the bullet on the script, as
  CLIENT_HOOKS §4; §7: the clause on a message to a busy subagent (§5);
  §8 stays.
- `docs/PLUGIN_SYSTEM.md` §3: its sentence on what the loader does to a
  class's schema placed under `#/$defs/<class name>` names both things,
  hoisting its `$defs` (§4) and writing its top-level `children`, where
  declared, as this plan's §4 `anyOf`, and then that nothing else
  changes. §4: the sentences on the schema shown to a client that cannot
  take recursion go — "The assembled schema keeps its references. The
  loader never inlines a `$ref`." stays — and the assembly's item on each
  class entry says how its `children` is written.
- `docs/MODULE_STRUCTURE.md` §4.4: its last sentence, on a client shown a
  schema other than the one a call is held to, goes; §4.6: every client
  is shown the assembled schema.
- `docs/MCP_SPECIFICATION.md` §3.1: its last sentence, "It is what a
  client shown the schema without recursion (PLUGIN_SYSTEM §4) writes",
  becomes that every client's schema offers the value beside the list.
- `ai-artifacts/AGENT_CLIENTS_MEASURED.md`: §2's facts, among them where
  Codex shows a description in a code-mode-only session
  (`ai-artifacts/probes/codex_direct_mode/descriptions/`) and the limit
  on a direct call's output; its facts of 0.156.1 on a message to a busy
  subagent and on what only code mode reaches marked as facts of a
  code-mode-only session, and its record of `children` shown as
  `"GivenLater"` (`:577-580`) as a fact of the Codex view.
- The status lines of `ai-artifacts/CODEX_SCHEMA_PLAN.md` — its Codex
  view and the clause "no `code_mode` setting" of its decision 5,
  replaced by this plan; its decisions 3 and 9 stand — and of
  `ai-artifacts/CODEX_DESCRIPTION_PLAN.md` (shelved, D2).

## 8. Tests

- `test/test_mcp_server.py`: the test of what each server class shows
  becomes that a server holds each tool as given; the written
  `config.toml` against CLIENT_HOOKS.md's block, which now holds §3's
  line and table.
- `test/test_plugin.py`: the two tests of the Codex view go; the
  assembled schema of the classes TAT ships stays far under
  `CODEX_SCHEMA_MAX_BYTES`. The view's test of `GivenLater` moves to the
  assembled schema: over the classes TAT ships, it admits every example,
  every example of a class declaring `children` with `GivenLater` there
  and with nested children, and refuses `GivenLater` on a class that
  declares no `children`.
- `test/test_plugin.py:1094-1106`, the assembly test, is renamed after
  what it checks and asserts every class entry exactly: a class without
  `children` unchanged; a class whose `children` has no description given
  the `anyOf` with none; a class whose `children` carries a description
  given it on the `anyOf`, not on the array arm, while that class's own
  `$defs` entry holding a field named `children` comes back unchanged. Its
  union, hoisting and deep-copy assertions stay, which hold a class's own
  `construct_schema` as written.
- `test/test_edit.py`'s test of `GivenLater` stays.

Measured after implementing, not committed:

- with a fake model on Codex 0.163.0 and 0.174.0: the first request
  carries every TAT tool as a direct model tool with its schema whole; a
  call with nested `children` is announced, served and its nodes built; a
  subagent's call likewise; an interruption TAT refuses is refused
  (`collaborationinterrupt_agent`, CLIENT_HOOKS.md §3); a direct call of
  more than 300 seconds is served; with
  `code_mode_only_strict_3p_tools = true` in the probe's `CODEX_HOME`,
  TAT's tools are still direct model tools;
- with a real model, on the owner's subscription through the session
  "TAT concept"'s harness: one request with all nine of TAT's tools as
  direct model tools, accepted by the backend.

## 9. Choices this plan makes

- C1. `advertised_schema` goes with its one override: no client is shown
  a schema of its own, and each tool is one object, what the agent is
  told and what a call is held to.
- C2. `tool_input_schema_max_bytes` stays as it is: measured needed with
  direct model tools too.
- C3. The rule that recursion happens only at `children` (PLUGIN_SYSTEM
  §3) stays: the agreement check rests on it too.
- C4. TAT's file sets `code_mode_only_strict_3p_tools = false`, the one
  setting of a user's file known to undo `direct_only_tool_namespaces`,
  as it sets what its other facts depend on. No check at run time of
  which kind of tool a call came through (§3).
- C5. A TAT result longer than Codex's limit for a tool's output is left
  as it is here: TAT bounds no result's length, and its documents name no
  client's limit, Claude Code's or Codex's. The clients' limits on a
  tool's output, and what TAT does about them, are a task of their own.
- C6. Both of Codex's compaction hooks stay registered, as the owner
  decided on 2026-10-01 (`CONSTRUCT_DECISIONS.md:745-758`): with direct
  model tools no call ends between them, but a call made from an `exec`
  script, where a setting outranking TAT's file puts TAT's tools, can.

## 10. Not in this plan

- The guidance a plugin gives the agents: `ai-artifacts/GUIDANCE_PLAN.md`.
- Raising the Codex version TAT admits: 0.163.0 honours
  `direct_only_tool_namespaces`.
- The clients' limits on a tool's output (C5).
