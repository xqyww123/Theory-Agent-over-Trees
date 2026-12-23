# Moving to the MCP SDK 2: plan

Status: revision 3, 2026-11-02; checked 2026-12-23. Phases A, B and C
are done, committed and pushed (§9). The port ships in Isabelle-MCP
0.7.1, IsaMini 0.7.1 and Semantic_Embedding 0.6.0 and later. A1's live
check ran on 2026-12-17, in TAT's port to Isabelle2026
(ISABELLE2026_PORT_PLAN.md §4, step 6); D18's on 2026-12-23 (§8). Both
passed. The owner's decisions and the studies behind them are recorded in CLUSTER_PLAN_2.md §10.0, item 2
(2026-10-29 to 2026-11-02); this plan turns them into work. A decision
cited as (D*n*) is item *n* of that record's list "To discuss with the
owner"; (R1-*n*), (R2-*n*) and (R3-*n*) are the owner's answers after
reviews R1, R2 and R3; the author's choices are marked as such. Choices
about documents and tests that keep the design are the author's (the
owner, 2026-11-02).

Review R1 (2026-11-01; Workflow wf_a4a2fe69-927; the ruling in
ai-artifacts/review/MCP2_PLAN_REVIEW_R1.json, never committed) found
revision 1 not ready. Revision 2 applies its twelve author fixes and the
owner's answers R1-1 to R1-6, and goes to re-review.

Review R2 (2026-11-02; Workflow wf_14d1b943-36c; the ruling in
ai-artifacts/review/MCP2_PLAN_REVIEW_R2.json, never committed): not ready
yet. R1's fixes mostly applied; fifteen author fixes (four major: `_meta`
from a request without params, Semantic_Embedding's
`claude-agent-sdk>=0.2.140`, the cancellation tests by abandoning the 2.x
client's call in both eras, one mechanism for the scratch interpreter);
two items for the owner (the 1.x cancellation helper, a D7 relaxation;
D18's failing check rerun with `legacy` before `_CLI_ENV` changes);
a probe for a 2026-07-28 "cancellation reached the handler" signal; R1-4's
settings line before phase A's first Isabelle-started run; then a
re-review of three places only. Revision 3 applies the fifteen fixes, the
owner's answers R2-1 and R2-2, and the probe's finding (§3.10, item 4).

Review R3 (2026-11-02; Workflow wf_70726e98-c95; the ruling in
ai-artifacts/review/MCP2_PLAN_REVIEW_R3.json, never committed), of those
three places: ready to start, no further re-review. Its seven author
fixes are applied, and its two owner items answered: R3-1 (D18's run),
and (19), (20) with Semantic_Embedding's Codex pin (§5, §8).

## 0. Goal and scope

Move the shared environment `/home/qiyuan/Current/MLML/.venv` from `mcp`
1.26.0 and `fastmcp` 3.2.4 to `mcp` 2.3.0 and `fastmcp` 4.1.4, and port
the three MCP servers that run on it:

- TAT's server, `contrib/Theory-Agent-over-Trees/isabelle_theory_agent/mcp_server.py`;
- AoA's server, `contrib/Isa-Mini/IsaMini/AoA/mcp_http_server.py`;
- Semantic_Embedding's HTTP server for its Codex driver,
  `contrib/Semantic_Embedding/Isabelle_Semantic_Embedding/interpretation_driver/mcp_server.py`.

All three serve both MCP eras: the handshake era (protocol revisions up to
2025-11-25: `initialize`, sessions, `Mcp-Session-Id`) and the revision
2026-07-28 (no handshake, no session; every request carries an envelope
in `_meta`).

Done already, outside this plan: Isabelle-MCP runs on `fastmcp` 4 and
mcp 2.3 (commit e33a4d1, not pushed; its code also runs on 3.2.4); the
shared environment has `openai-agents` 0.24.0 (with `openai` 3.41.0,
`starlette` 1.10.0) and `claude-agent-sdk` 0.2.174 (bundled Claude Code
2.1.310).

Out of scope, recorded in CLUSTER_PLAN_2.md §10.0 item 2 as found along
the way (the owner, 2026-11-01): Claude Code's permission mode, the
sandbox start failure, AoA's 300-second MCP idle timeout, the
plugin-marketplace clone; and the Codex-API driver's fault under
`openai` 3 (contrib/Isa-Mini/ai-artifacts/BUG_CODEX_DRIVER_OPENAI3_FAIL_FAST.md).
Also left as it is (the owner, 2026-11-02): AutoCorrode's
`contrib/AutoCorrode/ir/mcp_server.py`, which imports
`mcp.server.fastmcp`, absent from mcp 2.3.0, so after phase B it no
longer runs on the shared environment.

## 1. The facts the plan rests on

Measured or read in the code; the evidence is in the record and in
`contrib/Theory-Agent-over-Trees/ai-artifacts/probes/` (`mcp_2026_07_28_plan/`,
`mcp_session_id_claim/`, `mcp_session_model_audit/`, `mcp_era_live/`,
`plan_review/`, `plan_review_r2/`, `mcp2_cancel_reached/`) and
`contrib/Isa-Mini/ai-artifacts/probes/mcp2_session_audit/`.

1. **Routing.** mcp 2.3.0's session manager sends a request whose
   `MCP-Protocol-Version` header names no handshake revision to the
   2026-07-28 path (`handle_modern_request`); every other request takes
   the session path. Each request gets a new `ServerSession` object in
   both eras. A handler's context gives `ctx.protocol_version`,
   `ctx.session.client_params` (the `initialize` parameters in the
   handshake era, the envelope's on 2026-07-28) and `ctx.params`, the
   request's raw parameters (None when the request has none, as Claude
   Code's handshake-era `tools/list`).
2. **`clientInfo`.** On 2026-07-28 it is optional in the envelope; within
   it `name` and `version` are required; a malformed one is answered 400
   by the SDK before any handler. Claude Code 2.1.316 and Codex 0.163.0
   send it on every request. 2.3.0 renamed the attribute:
   `client_params.client_info` (1.x: `client_params.clientInfo`). A
   `clientInfo` in a handshake-era request's `_meta` is passed through
   unvalidated, so `_meta` is never a source of the client's identity.
3. **The clients' eras.** Claude Code (measured on 2.1.310 — the CLI
   bundled with claude-agent-sdk 0.2.174, which AoA runs — and on 2.1.314
   and 2.1.316) opens with `server/discover` at 2026-07-28 and, against
   mcp 2.3.0, stays in that era; against 1.26 it falls back to the
   handshake. `MCP_PROTOCOL_NEGOTIATION=legacy` forces the handshake;
   unset, Anthropic's remote flags (`tengu_mcp_protocol_negotiation_http`,
   a server denylist) may send it to the handshake;
   `MCP_PROTOCOL_NEGOTIATION=auto` skips both, so against mcp 2.3.0 the
   era is 2026-07-28 (read in the code of 2.1.310 and 2.1.316). Codex
   0.163.0 uses the handshake unless its under-development feature
   `mcp_2026_07_28` is on.
4. **Agent identification** (a call's `_meta` paired with a hook's
   announcement) holds in both eras, both clients, main conversation and
   subagents, `-p`/`exec` and TUI: 33 runs, no mismatch, the hook ahead
   of the call by 4–22 ms, of the first call after a reconnection by up
   to 74 ms (`mcp_era_live/logs/check_ids.txt`).
5. **No client re-sends a `tools/call` after a transport error.** After
   a handshake-era 404 ("Session not found") both re-initialize and
   re-send a call the 404 kept from TAT; its announcement is unspent.
6. **Cancellation.** On 2026-07-28 Claude Code cancels (its timeout,
   `TaskStop`, Escape) by closing the response stream; the SDK cancels
   the handler only with `json_response=False` (SSE). In the handshake
   era it sends `notifications/cancelled`, and mcp 2.3.0 answers -32800
   only when the handler returns. Neither client waits for that answer.
   Codex signals no cancellation in either era. mcp 2.3.0's client, when
   the task of a call is cancelled, makes Claude Code's gesture of the
   era: `notifications/cancelled` in the handshake era, its own POST
   aborted on 2026-07-28 (`cancel_on_abandon`, true by default). The 1.26
   client sends nothing; 1.26's server, given `notifications/cancelled`,
   cancels the handler's scope and then answers "Request cancelled"
   (code 0). 2.3.0 hands handlers and middleware a `ServerRequestContext`,
   which has no `cancel_requested`.
7. **Capabilities.** `Server.get_capabilities` builds both the
   `initialize` result (through `create_initialization_options`, in 1.26
   and 2.3.0 alike) and, in 2.3.0, the `server/discover` answer (with only
   `protocol_version`). Codex sends its sandbox state under
   `_meta["codex/sandbox-state-meta"]` (and `codex/sandbox-state`) when
   the server advertises `codex/sandbox-state-meta`, in either era.
8. **The hidden listing.** On 2026-07-28 the SDK checks `Mcp-Param-*`
   headers of every `tools/call` with arguments against the tool's schema,
   which it takes from `get_tool_input_schema` when set, else by running
   the server's `tools/list` handler; a tool not listed skips the check.
9. **Session lifetime.** mcp 2.3.0 closes a handshake-era session idle
   1800 s by default; both clients hold the standalone GET stream, which
   keeps a live client's session from idling.
10. **`_meta`.** In 2.3.0 the handler's `ctx.meta` is built by
    `RequestParams.model_validate`, which renames the client's
    `progressToken` to `progress_token`; `ctx.params["_meta"]` keeps the
    wire form. On 2026-07-28 `_meta` also carries the reserved
    `io.modelcontextprotocol/*` keys. `types.RequestParams.Meta` does not
    exist in 2.3.0.
11. **SDK changes the servers feel.** 2.3.0 no longer validates arguments
    against `inputSchema`; an exception escaping a low-level handler
    becomes a JSON-RPC error instead of an `isError` result; request
    bodies are capped at 4 MiB; a 2026-07-28 GET is answered 405.
12. **Long calls** on 2026-07-28: past 15 s the answer becomes SSE with a
    ping every 15 s; 610-second calls survived on both clients.
13. **One package, one process.** TAT imports AoA (`std/common.py:26`),
    AoA imports Semantic_Embedding; all three use the one `mcp` installed
    in the shared environment, which other sessions use while this work
    runs (editable installs: a change in a working tree is live at once).
14. **claude-agent-sdk's tool server.** `create_sdk_mcp_server` (public;
    documented as a regular `mcp.server.Server`) gives, over Streamable
    HTTP, the same texts on mcp 1.26.0 and on 2.3.0 in both eras: 1.26's
    `Input validation error: …`, an exception's text as `isError`, a
    tool's `is_error` as `isError` (probe `plan_review/sdk_server_over_http.py`).
    AoA's 20 tools, with their annotations, list as JSON values equal to
    today's listing on both majors and in both eras (probe
    `plan_review_r2/aoa_wire_listing.py`); 1.26 sends today's bytes, while
    2.3.0 orders keys differently, and differently in each era. On 1.x it
    registers with `validate_input=False` and validates itself; it catches
    only `Exception`.
15. **uvicorn 0.41.0**, which the move keeps, gives each request handler
    an empty context on 2.3.0 as on 1.26.
16. **`ISABELLE_RPC_PYTHON`** is assigned unconditionally in the user's
    Isabelle settings, so an RPC host Isabelle starts runs the shared
    environment's Python whatever the caller exports.

## 2. The way across

The author's choice (D12). Each server first runs on mcp 1.x and 2.x, so
it lands while the shared environment stays on 1.26; then the
environment moves; then the 1.x branches go.

- **TAT** keeps one compatibility module,
  `isabelle_theory_agent/mcp_compat.py`. `MCP_MAJOR` is read once, from
  `importlib.metadata.version("mcp")` (the author's choice; claude-agent-sdk's
  `_mcp_compat.py` instead tests a feature,
  `hasattr(mcp.types, "jsonrpc_message_adapter")`). The module holds what
  differs by major and nothing else:
  - registering TAT's two handlers on the server `mcp_server.py` builds
    (§3.1) — 2.x: the public `add_request_handler("tools/list",
    types.PaginatedRequestParams, …)` and `add_request_handler("tools/call",
    types.CallToolRequestParams, …)`, and the server's
    `get_tool_input_schema` set (§3.4); 1.x: the decorators, `call_tool`
    with `validate_input=False`;
  - `read_request`, which hands a handler only what TAT uses: the
    request's `clientInfo` as name and version (None when the request
    states none), its protocol revision (2.x: `ctx.protocol_version`;
    1.x: the session's `client_params.protocolVersion`), and its `_meta`
    in the wire form as `Mapping[str, Any] | None` (2.x:
    `(ctx.params or {}).get("_meta")`, the SDK's own reading in
    `runner.py` ≈99-103; 1.x: `meta.model_dump(by_alias=True,
    exclude_none=True)`, today's `_dumped` body). A request without
    `_meta` gives None on both majors;
  - building the session manager (2.x: `session_idle_timeout=None`).
  TAT's transport keeps no dependency on Isa-Mini (MODULE_STRUCTURE §4.6).
- **AoA and Semantic_Embedding** need no such module: their servers are
  built with claude-agent-sdk's `create_sdk_mcp_server` (fact 14), which
  runs on both majors from 0.2.140, the floor both packages declare (§4,
  §5).
- Outside TAT's module, what depends on the installed major is in tests
  alone: TAT's harness — its list of eras, its result-reading helper and
  its reader of the server's capabilities read `MCP_MAJOR`, and its
  cancellation helper has a 1.x branch (§3.10) — and the era list of
  AoA's and of Semantic_Embedding's
  transport test (`hasattr(ClientSession, "discover")`, §4, §5). Phase C
  removes all of them and deletes the module, inlining its 2.x bodies;
  it is complete when no code or test of the three packages depends on
  the installed mcp major: `/usr/bin/grep -rnI --exclude-dir=ai-artifacts
  -e MCP_MAJOR -e 'hasattr(ClientSession'` over the three working trees
  finds nothing.

## 3. TAT

### 3.1 The port

- `request_ctx` is gone in 2.x: TAT's handlers take what `read_request`
  hands them; `ServerSession` and its import go from `mcp_server.py`.
- `_App` stays in `mcp_server.py`, a subclass of the SDK's `Server`,
  unsubscripted (`Server[Any, Any]` raises `TypeError` in 2.x), built
  the same way on both majors, `_App(self.experimental)`; it overrides
  `get_capabilities` instead of `create_initialization_options` (§3.3).
  `mcp_compat` then registers the handlers on it (§2).
- TAT validates every call itself (`check_call`, MODULE_STRUCTURE §4.6):
  1.x keeps `validate_input=False`, 2.x validates nothing.

### 3.2 The client check (D1, D2, R1-1, R1-6)

- Every request that reaches TAT's two MCP handlers (`tools/list`,
  `tools/call`) is checked, in both eras and both majors — the SDK
  answers `initialize`, `server/discover` and notifications itself, and
  hooks come by TAT's own `/hook` path. `name` is compared with the client
  `-c` chose (`claude-code`, `codex-mcp-client`), the leading dotted
  numbers of `version` with the measured version. The source is
  `read_request`'s `clientInfo`, never `_meta` (fact 2).
- Claude Code's measured version rises from 2.1.296 to 2.1.316 (R1-1):
  `Claude_Code_Server.measured_version` (`mcp_server.py:1089`),
  CONSTRUCT_INTERACTION.md ≈942, CLIENT_HOOKS.md ≈7; the handshake-era
  facts measured on 2.1.296 are carried forward, as at the raise to
  2.1.296, and TAT's live check at the end of A1 runs on 2.1.316. Codex
  stays at 0.163.0.
- `_checked` (the per-`ServerSession` cache, `mcp_server.py:535-536`)
  and its `weakref` go. At the first pass, and only then, `self.client`
  is set and `client_connected` written (D1).
- A request that fails the check, or states no `clientInfo` (D2), is
  refused through `_refuse`, which writes `client_refused` and ends the
  conversation with a `ClientRefused`. The agent is answered the existing
  line `a client TAT does not serve connected` (RENDER_BASELINES §4); the
  launcher prints `TAT cannot serve this client: it is <name> <version>;
  TAT requires <client> <version> or newer.` for a failing check and,
  approved verbatim (D2), `TAT cannot serve this client: it did not
  state its name and version; TAT requires <client> <version> or newer.`
  for none, `<client> <version>` being `-c`'s client and its measured
  version.
- `_refuse` takes the refused client and the request's protocol revision
  as required arguments, neither with a default nor a fallback to
  `self.client`, so a call site that forgets one fails instead of
  recording less: the client check passes the request's `clientInfo`
  (None recorded as an empty name and version, D2) and revision; the
  sandbox refusal passes the request's `clientInfo` and revision; the
  three refusals decided at an announcement (`mcp_server.py:1221, 1225,
  1237`) pass `self.client` and None, so their records carry no
  `protocol_version`. `_meta` is passed by the sandbox refusal alone
  (D10).
- `tools/list` answers `[]` once `self.ending.entered and
  isinstance(self.ending.ended_by, ClientRefused)` — the test `stopped()`
  already makes (`mcp_server.py:249`) — with no stored flag (R1-6). It
  thereby also answers `[]` after a sandbox refusal, which
  CONSTRUCT_INTERACTION ≈945-956 promises and today's code does not do,
  and after a refusal decided at an announcement.
- `_check_client`'s branch for a missing `client_params`
  (`TAT_InternalError("a request reached TAT before its session's
  initialize")`) becomes the D2 refusal. `Codex_Server._check_sandbox`'s
  internal error remains only for a call before `configure`, its comment
  reworded.

### 3.3 Codex's capability (D3)

`get_capabilities` is overridden — once, for both majors (fact 7) — to
add the client subclass's `experimental` (`codex/sandbox-state-meta` for
Codex, nothing for Claude Code) to whatever the SDK passes, forwarding
every other argument untouched. The `create_initialization_options`
override goes. `_check_sandbox` reads `codex/sandbox-state-meta` from
`read_request`'s `_meta` on every call (§3.6); `codex/sandbox-state` is
not read.

### 3.4 The hidden listing (D5)

In 2.x the registration (§2) sets the server's `get_tool_input_schema` to
a lookup of the advertised schema in `self._tools` (None for an unknown
name), so `_list_tools` runs exactly for the client's own `tools/list`
requests.

### 3.5 Session manager (D6, D14)

2.x: `session_idle_timeout=None` (D6); `json_response` stays `False`
(fact 6); `max_sessions` stays at its default (D6, the owner). The 4 MiB
body cap stays (D14, the author's: a call's arguments are a model's
output; `/hook` is TAT's own path, outside the SDK).

### 3.6 `_meta` (D9, the author's, amended after R1; D10)

`read_request` hands each handler the call's `_meta` once, in the wire
form (fact 10), or None. Three places read keys from it, each as
`(meta or {}).get(…)`: `call_id`, Codex's `agent_of_call` and
`_check_sandbox` (`mcp_server.py` ≈726, ≈1390-1393, ≈1417);
`_take_announcement`, `_caller` and Claude Code's `agent_of_call` pass
the mapping on. None of the keys read (`claudecode/toolUseId`, `callId`,
`threadId`, `sessionId`, `codex/sandbox-state-meta`) is reserved.
`unannounced` and the sandbox refusal's `client_refused` log it whole
(D10): on 2026-07-28 with the `io.modelcontextprotocol/*` keys and the
wire's `progressToken`. `_extra` and `_dumped` go; the eight other
`types.RequestParams.Meta` annotations (`mcp_server.py` ≈720-1409)
become `Mapping[str, Any] | None`. A call with no `_meta` stays None, so
those records keep omitting the field.

### 3.7 The era (D4, R1-2, R1-3)

TAT pins neither client's era: no `MCP_PROTOCOL_NEGOTIATION` in anything
TAT writes or passes, no `mcp_2026_07_28` in Codex's configuration (D4).
D4's premise is corrected (R1-3): `MCP_PROTOCOL_NEGOTIATION=auto` does
force negotiation (fact 3); the conclusion stands. The protocol revision
of each request TAT records is logged (R1-2): `client_connected`,
`client_refused` (when a request was refused) and `call` gain
`protocol_version`, `read_request`'s revision (`"2025-11-25"`,
`"2026-07-28"`, …), a keyword their event methods in `log.py` (≈170,
≈173, ≈192) gain; every other record of a call joins its `call` by the
call's id.

### 3.8 Cancellation (D7, D8)

Unchanged in behaviour: the body runs to its end shielded, and at the
checkpoint a cancellation that reached the handler leads to `given_up`,
the mailbox kept (CONSTRUCT_INTERACTION §3.4). Changed:

- the comment at `mcp_server.py:1026-1027` ("the SDK has answered the
  client itself") states both eras: in the handshake era the SDK answers
  the client itself (2.3.0 once the handler returns; 1.26, in phases A
  and B, at the cancellation), on 2026-07-28 nothing is answered; phase
  C drops the clause on 1.26;
- CONSTRUCT_INTERACTION §3.4's guarantee is worded precisely (D8): the
  mailbox is kept for a call whose cancellation reached TAT before the
  checkpoint; a handshake-era stream dropped without
  `notifications/cancelled` is invisible to TAT and happens only when the
  client exits, its messages then nobody's (decision of 2026-10-02); on
  2026-07-28 the closed stream is the cancellation.

### 3.9 Documents

- CONSTRUCT_INTERACTION §1 (≈59-63, the version read from `initialize`),
  §3.4 (D8), §8 (≈936-958: `initialize`, `clientInfo` per request, the
  measured version 2.1.316, the Codex capability, "refuses the session" →
  "refuses the client, ending the conversation"; "a `TAT_StartupError`
  naming both versions" (≈946-947), untrue of D2's sentence, becomes a
  pointer to the launcher's sentences, kept in MODULE_STRUCTURE §4.6
  alone). §8 states R1-6 once, as a rule for every refusal: once a
  refusal of the client has ended the conversation — a name or version
  failing the check, no `clientInfo`, Codex's sandbox, the transcript —
  `tools/list` lists no tool and every call is answered the ending's
  line; the transcript passage (≈1015-1021) cites the rule;
- MODULE_STRUCTURE §4.6: ≈1493-1500 (on 2.x the SDK checks no
  arguments; the `validate_input=False` clause and "against the SDK's
  defaults" adjusted); ≈1504-1505 (the reason the hand-off is out of
  band: an escaping exception is a JSON-RPC error on 2.x, D13);
  ≈1506-1514 (the cancellation answer); ≈1533 ("refuses a session or an
  agent" → "refuses a client or an agent", its list gaining D2's client
  that states no name and version); ≈1575-1580 (the standalone stream
  exists in the handshake era only); ≈1618-1630 (the check per request,
  the capability through `get_capabilities`, and D2's sentence verbatim
  beside the launcher's existing one at ≈1625-1627);
- EXCEPTIONS.md ≈68-84;
- LOGGING.md (R1-2): row :101 `client_connected` — the `clientInfo` of
  the first request that passed the check, its name and version, and its
  `protocol_version`; row :102 `client_refused`, which today reads "the
  same" as :101 and so lists its own fields — the refused request's
  `clientInfo` (an empty name and version when the request stated none;
  the client that passed, for a refusal decided at an announcement), its
  `protocol_version` when a request was refused, the `message`, and the
  call's `_meta` when the sandbox refused; row :118 `call` gains
  `protocol_version`;
- RENDER_BASELINES.md ≈332-335: the sixth line is for "the client's name
  or version failing the check, or not stated, in a later request";
- ARCHITECTURE.md ≈888-894; CLIENT_HOOKS.md ≈5-8 (and the version at ≈7)
  and ≈446-457;
- AGENT_CLIENTS_MEASURED.md (D11, the author's): every existing fact
  marked as measured in the handshake era; the era measurements of
  2026-10-31 on cslh19 added as entries (the permission-mode study of
  2026-11-01 is outside the upgrade); ≈31-34 marked as measured against
  mcp 1.26; a new entry: Claude Code 2.1.316 sends `server/discover`
  before every connection, which settles what ≈35-40 left open, and
  against mcp 2.3.0 is answered and stays on 2026-07-28 (fact 3).

The launcher sentence `TAT refuses this Codex session: …` stays (D15).

### 3.10 Tests

The existing MCP tests run in both eras instead of a parallel set of new
ones.

1. **One harness function opens every SDK client session.** It takes the
   era — `"handshake"` calls `initialize()`, `"2026-07-28"` calls
   `discover()`, as Claude Code opens — and whether the client announces
   its calls; it unpacks the transport as `read, write, *_`, which works
   on both majors. test_hooks.py's `plain_client` and its inline sessions
   fold into it; `fake_agent_client.py`, a separate process, unpacks the
   same way.
2. **Every test of `test_mcp_server.py` and `test_hooks.py` that uses a
   client takes the era as a parameter**: both eras on 2.x, the handshake
   era only on 1.x (the only one a 1.26 server serves). The era list is
   read from `mcp_compat.MCP_MAJOR`. The Isabelle-backed `Harness` uses
   2026-07-28 on 2.x, Claude Code's era. On 2.x the SDK client's
   handshake-era `list_tools` carries no params, so these tests cover a
   request without params (fact 1).
3. **Raw HTTP only for what no SDK client can send:** a request without
   `clientInfo`; a malformed envelope (the SDK's 400, nothing recorded);
   a 2026-07-28 GET (405); a 2026-07-28 `notifications/cancelled` (202,
   the call continuing to `result`).
4. **Cancellation (D7, R2-1).** One harness helper, entered before the
   call, cancels the call in flight and returns once the cancellation has
   reached TAT's handler. The three cancellation tests
   (`test_mcp_server.py` ≈660-697, parametrized with `slow_bug`, and
   ≈1115-1150; `test_hooks.py` ≈282-307) release the body only then, go
   on with the same session, and check TAT's records — `given_up`, the
   mailbox unchanged, `working_calls` dropping only when the body ends.
   Their bodies and assertions are the same on both majors and in both
   eras.
   - On 2.x the helper, on entry, appends a test-side entry to the
     server's public `Server.middleware` list
     (`server._manager.app.middleware`; the SDK reads the list on every
     request) and removes it when it returns; it abandons the SDK
     client's call (cancels its task), which makes the measured clients'
     gesture of each era (fact 6), and awaits an event the entry sets:
     for `tools/call` the entry runs a watcher task beside `call_next`.
     The watcher sits in the handler's enclosing scopes, so the
     cancellation that makes TAT's checkpoint raise cancels the watcher
     too, and the watcher then sets the event unless the call was
     already answered. No fixed sleep, no
     private SDK field. Probe `mcp2_cancel_reached/probe.py`, on 2.3.0
     with uvicorn 0.41.0 and anyio 4.12.1 (the shared environment's) and
     with uvicorn 0.54.0: abandoning the call, awaiting the event, then
     releasing the body gives `given_up` 200 times of 200 in each era;
     releasing at once gives `result` 200 times of 200 (the race the
     event closes); a call not abandoned leaves the event unset.
   - On 1.x, in phases A and B (R2-1: D7 relaxed for this branch alone),
     the helper keeps today's lines: it reads `session._request_id`
     before the call, sends `notifications/cancelled` with that id, and
     awaits 1.26's answer "Request cancelled" — 1.26 cancels the
     handler's scope before it answers (fact 6), so the answer marks the
     point the cancellation has reached TAT.
5. **One harness helper reads `isError` and `inputSchema`** during
   phases A and B — its callers are the 106 `.isError` reads in thirteen
   test files (21 in `test_mcp_server.py`, 12 in `test_hooks.py`, 73 in
   eleven Isabelle-backed files) and the one `inputSchema` read
   (`test_mcp_server.py` ≈195); phase C rewrites them to `.is_error` and
   `.input_schema` and deletes it. `McpError` and
   `types.ClientNotification` leave the tests' bodies; the cancellation
   helper's 1.x branch keeps them until phase C. A second helper,
   `server_capabilities`, reads the capabilities a session was opened
   with for item 7's capability case: 1.26 names the reader
   `get_server_capabilities()`, 2.3.0 `server_capabilities` (a
   property); phase C inlines its 2.x body and deletes it too (the
   author's, found while implementing, 2026-11-02).
6. **Existing tests rewritten for D1, R1-6 and R1-2**, none kept beside
   its rewrite:
   - `test_hooks.py` ≈401-426 (named for a check per session, and
     expecting a `client_connected` per session and `first` still listing
     every tool after `third` is refused) is renamed and rewritten: two
     clients that pass the check in one conversation give one
     `client_connected`; after a third client's request is refused, every
     client's `tools/list`, `first`'s included, answers `[]`;
   - `test_the_client_info_check`'s docstring (≈363-367): every request
     is checked, `client_connected` written once per conversation;
   - the existing whole-dict assertions on `client_connected` and
     `client_refused` gain `protocol_version` (≈176, ≈381-382, ≈395,
     ≈507-508), but not the one at ≈734, on a refusal decided at an
     announcement, whose record carries none (§3.2);
   - the sandbox test (≈485-510) also asserts `[]` for `tools/list`
     after the sandbox refusal.
7. **Cases the existing suite lacks**, run in both eras where an SDK
   client can (a case an existing test already makes is its 2026-07-28
   leg, no new function): an announced Claude Code call and a Codex call
   attributed by `threadId`/`callId` served on 2026-07-28, and
   `unannounced` there; the records' `protocol_version`
   (`client_connected`, `client_refused`, `call`); a request without
   `clientInfo` sent after one that passed,
   recorded with an empty name and version (the order that catches a
   fallback), its `ClientRefused` sentence equal to D2's approved text,
   `<client> <version>` taken from `-c`'s client and its
   `measured_version`, as at ≈389-391; in the handshake era only, a call
   whose `_meta` carries a forged `clientInfo`, sent by the SDK client
   (`call_tool(..., meta=...)`, which sends any key as given), the check
   reading the session's own; `initialize` and `server/discover`
   advertising `codex/sandbox-state-meta`; a Codex call without the
   policy refused, one with the profile's policy served; no `_list_tools`
   run inside a 2026-07-28 `tools/call` with arguments; D10's logged
   `_meta` equal to the wire form, the envelope keys and `progressToken`
   included (`test_hooks.py` ≈507-508, and ≈206-209, whose expected
   `unannounced` `_meta` gains the envelope keys on 2026-07-28); the
   measured version's boundary for Claude Code (2.1.315 refused; 2.1.316
   and 2.1.320 served; `test_hooks.py` ≈176 reading the constant rather
   than a literal, ≈355-361).

No test helper goes into `mcp_compat.py`. The cases of the 2026-07-28
era alone (item 3's raw requests, item 7's request without
`clientInfo`, the case of no `_list_tools` inside a call) carry the
harness's mark `requires_2026_07_28`, a skip on 1.x. Phase C removes the
era restriction with that mark, the result-reading helper, the
capabilities reader and the cancellation helper's 1.x branch; the tests'
bodies do not change.

### 3.11 Declarations

`pyproject.toml:30`, TAT's only declaration of `mcp` (its `conda/`
directory is empty): `mcp>=1.26` becomes `mcp>=1.26,<3` in phase A and
`mcp>=2.3,<3` in phase C; `uvicorn>=0.41` (line 31) stays. TAT's
`IsaMini` floor (`pyproject.toml:26`, `>=0.3.5`) rises in phase C to the
IsaMini release that carries AoA's port (R1-5).

## 4. AoA

All the author's, keeping today's behaviour, except where a decision is
cited.

- **The server is built with `create_sdk_mcp_server`** (fact 14).
  `_create_mcp_server` makes one `SdkMcpTool(name, description, schema,
  handler, annotations)` for each entry of `_tool_schemas_for(session)`.
  Each handler holds its tool's name and does today's `call_tool` body —
  `bind_session_context`, the permission check, `executor.execute` — and
  returns `{"content": [{"type": "text", "text": result}], "is_error":
  is_error}`. The server is `create_sdk_mcp_server(f"proof-{id(session)}",
  tools=...)["instance"]`; the session manager and `_ManagedMCPApp` stay.
  Argument validation and the `isError` mapping of an exception come from
  the SDK's tool server, with 1.26's texts on both majors (D16, the
  author's, amended after R1). AoA's server code tests no mcp major.
- `raise asyncio.CancelledError("connection lost")`
  (`mcp_http_server.py` 2864-2865) stays (D17); it still passes through,
  as the SDK's tool server catches only `Exception`.
- The unused extras path (`:2920-2930, 2953-2958`; no caller passes it)
  goes.
- Unregistering an endpoint no longer cancels a 2026-07-28 call in
  flight. Nothing depends on that: AoA unregisters only after
  `ClaudeSDKClient` has ended the CLI, whose closed stream cancels the
  call (fact 6), and `Session.close()` cancels and awaits the call's work
  task (`adopt_task`) before a fork's teardown completes and before the
  main session's directory is removed (`driver_claude_code.py`
  ≈325-345, ≈930-991; `model.py` ≈13220-13228).
- **The era** is pinned nowhere (D18). The live AoA proof at the end of
  A2 (§6) checks that an interaction fork reuses the main session's
  prompt cache: the fork's first request reads the resumed conversation
  from the cache — its `cache_read_input_tokens` cover the resumed
  conversation, its `cache_creation_input_tokens` only the fork's own new
  messages — the criterion of 2026-10-17 (33,371 tokens resumed, 33,369
  read, 388 written; Isa-Mini `ai-artifacts/TASK_PROMPT_HANDOFF.md:47`).
  The numbers are read from the fork's first request in the CLI's
  transcript of the fork session,
  `~/.claude/projects/<AoA's working directory, non-alphanumerics as
  '-'>/<session>.jsonl` (`_cli_project_dir`, `driver_claude_code.py`
  ≈808), where each assistant entry carries its own request's usage; the
  history copied from the main session comes first, so the fork's first
  request is the first after the fork's own question. The fork session
  is the `session=` of the `[COST]` record inside the fork's interaction
  in `interaction.yaml`; that record holds the turn's sums and its
  `iterations` only the turn's last request, so neither gives the first
  request (the 2026-10-17 miss, run C, shows there as 40,192 read and 98
  written; its transcript's first request, 17,899 read and 20,683
  written). Tool definitions byte-identical to the main session's are its
  precondition (`driver_claude_code.py:54-60`); on 2.3.0 the bytes differ
  between eras (fact 14), so the main session and the fork must run in
  the same era. The run is on 2026-07-28 whatever the remote flags say:
  `MCP_PROTOCOL_NEGOTIATION=auto` is exported, with `ISABELLE_RPC_PYTHON`,
  where the run's Isa-REPL server is started. The CLI's environment is
  the driver's process's (the attached host's) with `_CLI_ENV` laid over
  it (claude-agent-sdk `subprocess_cli.py` ≈819-825), so the run
  procedure checks the variable in the CLI process's
  `/proc/<pid>/environ`; the check exports it and never sets it through
  `_CLI_ENV`. The run proves Isa-Mini's
  `ai-artifacts/probes/ClaudeCode_Fork_Cache_Live.thy`, as it is (the
  ClaudeCode driver, `AoA_interactive_retrieval = "yes"` — the default
  "no" never forks — and the proof store off). Runs are repeated until
  one has both a fork and a worker, at most five (R3-1): a worker is the
  model's own choice, and two of the four recorded runs on this theory's
  lemma started one; five without a worker go to the owner. A worker
  passes when its tool calls are answered on 2026-07-28 without a
  transport error and its endpoint is registered and unregistered, as
  AoA's log shows. Every run that forks is judged by the cache criterion;
  should a fork not reuse the cache, the run is repeated once with
  `legacy` in place of `auto` (R2-2): a fork that then reuses it puts
  `MCP_PROTOCOL_NEGOTIATION=legacy` into `_CLI_ENV` within A2, before the
  move; one that still does not leaves `_CLI_ENV` unchanged, and both
  runs go to the owner. The check is not weighed by its cost (the owner,
  2026-11-02).
- **Session manager:** `session_idle_timeout=None` in phase C, a plain
  keyword once only 2.x remains (a held GET stream keeps a live client's
  session alive meanwhile, fact 9; AoA routes by URL path).
- **Declarations:** `mcp>=1.26,<3` in phases A–B, `>=2.3,<3` in phase C
  (`pyproject.toml:80`, `conda/recipe.yaml:333`); the `claude-agent-sdk`
  floor (`pyproject.toml:64`, `conda/recipe.yaml:331`) rises to 0.2.140,
  the first release whose `create_sdk_mcp_server` runs on mcp 2 (it
  declares `mcp>=1.23.0,<3.0.0`; earlier releases declare `mcp<2` or no
  upper bound at all, and the latter fail on mcp 2), its tool server, from
  `class SdkMcpTool` to `return McpSdkServerConfig`, byte-identical to
  0.2.174's; conda-forge has it. In phase C IsaMini's
  `Isabelle_Semantic_Embedding` floor (`pyproject.toml:54`,
  `conda/recipe.yaml:299`) rises to the release carrying
  Semantic_Embedding's port, and IsaMini itself is released with its
  version raised by 0.0.1 (R1-5).
- `contrib/Isa-Mini/Agent/IsaMini_MCP/` is deleted (the owner, D12).
- **Test:** AoA has none over HTTP. A transport test,
  `IsaMini/AoA/test_mcp_transport.py` (a new file: the owner's approval
  at its commit; a `test_*.py`, so `setup.py` leaves it out of the
  wheel), drives the server with the installed major's client in each
  era the major serves — `["handshake", "2026-07-28"] if
  hasattr(ClientSession, "discover") else ["handshake"]`, the test's one
  line that depends on the major — and reads each result in the wire
  form, `model_dump(by_alias=True, mode="json", exclude_none=True)`,
  whose `isError`, `content` and `inputSchema` are the same keys on both
  majors: a session registered; `tools/list` equal to what
  `_tool_schemas_for(session)` advertises (a schema without a string
  `type` and `properties` would otherwise be rewritten silently by
  `_build_input_schema`); a valid call; an invalid call answered 1.26's
  exact `Input validation error: …`; an exception answered `isError`; a
  refused listed tool.
- **AoA's tests**, as A2 and phase B run them: the transport test, under
  pytest; and every other `IsaMini/AoA/test_*.py` but
  `test_cache_reuse.py` — none needs Isabelle, a REPL or a model — a file
  with a `__main__` block as `python <file>` (seven have no `test_`
  function, so pytest would collect nothing from them), the rest under
  pytest. Not among them: `test_cache_reuse.py`, which calls the real
  Claude API (D18's live check covers the fork's cache), and
  `test_AoA.py`, whose scripted test driver never reaches the HTTP server
  and whose imports from `mcp_http_server` the port leaves as they are.

## 5. Semantic_Embedding

- **The Codex driver's HTTP server** (`interpretation_driver/mcp_server.py`):
  `build_mcp_server` returns `create_sdk_mcp_server(SERVER_NAME,
  tools=[replace(t, handler=<bind_context(), then await t.handler>) for t
  in tools])["instance"]`; `to_call_tool_result`, `_content_block` and the
  docstring at ≈64-89 (which says the translation exists because the
  Codex server "cannot reach" the SDK's) go. The Codex driver and the
  Claude Code driver then run the same tool code. The docstring at
  ≈102-107 stays true (fact 15) and is not touched.
- `session_idle_timeout=None` in phase C, as AoA.
- Its Claude Code and DeepSeek drivers already use the in-process
  `create_sdk_mcp_server`: nothing to port.
- **Declarations:** `mcp>=1.26,<3` (phase C: `>=2.3,<3`) and `uvicorn` in
  the pyproject `codex` extra only (`pyproject.toml` ≈93-98, beside
  `openai-codex==0.144.4`); neither is declared today. For these two the
  conda recipe stays unchanged: it leaves the Codex backend out on
  purpose (`recipe.yaml` ≈364-373). From A3 the base dependency
  `claude-agent-sdk` (`pyproject.toml:81`; `conda/recipe.yaml:363` in the
  recipe's spelling) gains the floor `>=0.2.140` (§4), with a one-line
  comment saying why: all three paths build a tool server — the Claude
  Code and DeepSeek drivers and the ported Codex server — and pip
  upgrades an installed package only when it must, so without the floor
  an old SDK could stay beside mcp 2.3 and fail at the first tool server
  it builds. The floor also leaves out the releases up to 0.1.50, which
  drop `is_error`. Semantic_Embedding is released with its version raised
  by 0.0.1 for IsaMini's floor (R1-5).
- **Test:** a new `tests/test_interpretation_mcp_server.py` (a new file:
  the owner's approval at its commit) drives `InterpretationMCPServer`
  over loopback HTTP with the installed major's client in each era the
  major serves — the era list as AoA's transport test has it, the test's
  one line that depends on the major; the two tests share no code — and
  reads each result in the wire form as AoA's does, with stand-in
  `SdkMcpTool`s (handlers returning multi-line text) and a stand-in task
  whose `connection` is a sentinel:
  `tools/list` gives each advertised schema; a valid call arrives with
  its text whole and `isError` false, its handler having seen
  `Connection.current()` be the sentinel; invalid arguments give 1.26's
  `Input validation error: …`; a tool's `is_error` arrives as `isError`;
  a handler that raises arrives as `isError` with the exception's text.
- Its Codex stays pinned at 0.144.4, which has no 2026-07-28 (D20): its
  own client meets the server in the handshake era only, while the
  server serves and is tested in both eras.

## 6. Order of work

**Phase A — both majors, the shared environment on 1.26.** One project
at a time, each committed separately (per-commit approval, new files
approved one by one): A1 TAT, A2 AoA, A3 Semantic_Embedding. Each is
tested (A2 by AoA's tests, §4) on 1.26 in the shared environment and on
2.3.0 in a scratch environment: a new venv given the shared
environment's freeze (`uv pip install --no-deps -r`, its `-e` lines
included, so both environments run the same working trees), then moved
by phase B's own `uv pip install mcp==2.3.0 fastmcp==4.1.4` — the real
stack (uvicorn 0.41.0, anyio 4.12.1, …), unlike the probe environments
behind some facts of §1. The shell's `VIRTUAL_ENV` is the shared
environment, so nothing here is left to a default: the scratch venv is
made from the shared environment's interpreter (`uv venv --python
/home/qiyuan/Current/MLML/.venv/bin/python <scratch>`, which takes its
base, CPython 3.12.3); both uv commands take `--python
<scratch>/bin/python`; every 2.3.0 run starts from
`<scratch>/bin/python` (`-m pytest …`, or `<file>` for AoA's files with
a `__main__` block). Heavy runs only with the CPU idle.

How a 2.3.0 run puts the server on the scratch interpreter:

- harness-driven cases already do: the pytest process is the host
  (`harness.py` ≈729-760);
- before phase A's first run that Isabelle starts, `ISABELLE_RPC_PYTHON`
  in the user's Isabelle settings becomes a default,
  `ISABELLE_RPC_PYTHON="${ISABELLE_RPC_PYTHON:-/home/qiyuan/Current/MLML/.venv/bin/python}"`,
  in both settings files that assign it today
  (`~/.isabelle/Isabelle2026/etc/settings:34`,
  `~/.isabelle/Isabelle2025-2/etc/settings:34`; R1-4; Isabelle_RPC's
  conda recipe's convention);
- from then on, every 2.3.0 run that Isabelle starts outside the harness
  exports `ISABELLE_RPC_PYTHON=<scratch>/bin/python` before `isabelle`
  starts, and the attached RPC host Isabelle starts — the user's default,
  with no `RPC_Host` set — runs on it: `test_launcher.py`'s
  Isabelle-backed cases, A1's `isabelle TAT_mcp`, and A2's Isa-REPL
  server, started anew for that run;
- the run procedure (not product code) checks which interpreter served
  each live run, from the attached host's command line.

Live checks, on the scratch environment, against fake model APIs except
where said:

- end of A1: TAT itself (`isabelle TAT_mcp`) with Claude Code 2.1.316
  (2026-07-28 by default) and with Codex 0.163.0 (the handshake, and
  2026-07-28 with its feature on) — announcements, the checks, the
  sandbox policy, a cancellation, a long call; on this machine, where
  TAT's heaps exist; a heap build, if one is needed, only on the owner's
  command. Deferred, with the Isabelle-backed part of TAT's suite (the
  owner, 2026-11-02): TAT's Scala side is not yet ported to the
  Isabelle2026 in `contrib/` — `lib/tat.jar` fails there with a
  `NoSuchMethodError`, Isabelle2025-2's Java cannot load it, and
  `tat.scala` has four compile errors against Isabelle2026 — so
  `isabelle TAT_mcp` runs on neither major on this machine. A1 is
  committed on the rest; both run once TAT runs on Isabelle2026, with
  the driver `probes/mcp2_live_a1/live.py` (written, not yet run);
- end of A2: D18's live AoA proof with the ClaudeCode driver (a real
  model; Isa-REPL on `Minilang_AoA`), on the CLI AoA runs, the bundled
  2.1.310 (fact 3), under `MCP_PROTOCOL_NEGOTIATION=auto`: its theory,
  its runs until one has a fork and a worker, its criteria, where the
  variable is set, and the one rerun with `legacy`, as §4 says (R2-2,
  R3-1). Deferred (the owner, 2026-11-02): Isa-Mini does not yet build
  on the Isabelle2026 in `contrib/` (`library/function/proof_local_inductive.ML:513`
  uses `addsimps`, gone from Isabelle2026), and on Isabelle2025-2 the
  REPL server does not start (Semantic_Embedding's jar is compiled for
  Isabelle2026's Java). A2 is committed on the rest; D18's check ran on
  2026-12-23, once Isa-Mini ran on Isabelle2026 (§8).

**Phase B — the shared environment moves.** Precondition: no Python
process of the shared environment runs but the `isabelle-mcp` servers and
`pyright-langserver` — no Isabelle_RPC host, `isabelle TAT_mcp` server,
AoA run or Semantic_Embedding run in flight. A freeze is saved to
`ai-artifacts/venv_freeze_before_mcp2_<date>.txt` at the MLML root; then
`uv pip install mcp==2.3.0 fastmcp==4.1.4`; then TAT's suite, AoA's
tests (§4), Semantic_Embedding's tests (its transport test among them) and
Isabelle-MCP's unit tests (its four `mode=` tests then pass). An
`isabelle-mcp` server that fails after the move is restarted and then
runs on `fastmcp` 4. If a suite fails, the rollback returns the
environment to the freeze: `uv pip install --no-deps -r` the freeze's
pinned lines (`--no-deps`, because the environment's current set does not
resolve: `mitmproxy` against `typing-extensions`), then the removal of
every package a fresh freeze lists and the saved one does not, until a
fresh freeze equals the saved one. One short live run after the move is
optional.

**Phase C — the 1.x branches go.** `mcp_compat.py` inlined to its 2.x
bodies; the harness's era restriction and its mark
`requires_2026_07_28`, its result-reading helper, its capabilities
reader and its cancellation helper's 1.x branch removed, callers
rewritten mechanically;
the era lists of AoA's and Semantic_Embedding's transport tests become
literals; the SDK types' camelCase keywords in product code, which both
majors accept (`types.Tool(inputSchema=…)`,
`ToolAnnotations(readOnlyHint=…)`, `CallToolResult(isError=…)`:
`mcp_server.py` ≈982-984, ≈1559-1561; AoA's `mcp_http_server.py`
≈2079-2081), take the 2.x field names; complete by §2's check.
Declarations to `mcp>=2.3,<3`; AoA's and Semantic_Embedding's
`session_idle_timeout=None`; Semantic_Embedding and IsaMini released with
their versions raised by 0.0.1, and the floors between packages raised to
them (TAT's `IsaMini`, IsaMini's `Isabelle_Semantic_Embedding`) (R1-5).
The suites again.

## 7. What changes for the agent and the user

Nothing an agent reads changes. The launcher gains one sentence (D2), and
its refusal sentences name Claude Code 2.1.316 (R1-1). Three records gain
`protocol_version` (R1-2). A conversation may now run on 2026-07-28,
Claude Code's default against mcp 2.3.0.

## 8. Open items

- D18's live AoA proof (§6, end of A2): **passed**, 2026-12-23, on
  Isabelle2026.
  - The engine now proves the theory's lemma before the agent starts, so
    the five runs called `run_AoA` directly on the same lemma. They ran
    on Isa-Mini's working tree, another session's uncommitted changes
    to the driver and the MCP server included.
  - All five proofs were found and replayed. All 41 requests were on
    2026-07-28 and answered 200.
  - Each of the six forks read the resumed conversation from the cache
    in its first request: 35,868 to 35,871 tokens read, 758 to 1,681
    written. No rerun with `legacy` is needed (R2-2).
  - None of the five started a worker; the owner then ordered up to three
    runs on a harder lemma, three independent inductions, of which the
    first started two. Both workers' calls were answered on 2026-07-28,
    the two `subagent` calls after 170 s and 74 s; all 50 requests were
    answered 200; the proof was found and replayed; each of the eleven
    forks again read the resumed conversation from the cache.
  - AoA's log records a worker's start and end, not its endpoint's
    unregistering, which its cleanup makes unconditionally
    (`driver_claude_code.py` ≈361): read, not observed.
  - Records: `/var/tmp/aoa_d18_20261223/`.
- Discussing a raise of Semantic_Embedding's Codex pin, 0.144.4 (the
  owner, 2026-11-02).
- The scratch environments are removed (2026-12-23). The records of
  cslh19's `~/tmp/tat_mcp_era_measure/` are in
  `~/archive/claude-scratchpad/cslh19-tat_mcp_era_measure-records-20261223.tar.zst`;
  those of `probes/mcp_era_live/logs/` in
  `~/archive/claude-scratchpad/tat-mcp_era_live-records-20261223.tar.zst`
  (its scripts stay in place).

## 9. Where the work stands (2026-11-02)

Reviews R1 to R3 are done and applied (revision 3 with R3's seven
author fixes and R3-1); every owner item is answered (R3's item on (19)
and (20): the pin stays for now, D20, its raise discussed after this
work, §8; AutoCorrode's MCP server left as it is, §0). The owner agreed
to start phase A on 2026-11-02, and, the same day, to run the
Isabelle-backed suite and A1's live check even should `isabelle TAT_mcp`
have to build a base heap.

Phase A:

- R1-4's settings line is in both settings files, checked with
  `isabelle getenv`: unset, the shared environment's Python; exported,
  the caller's.
- The scratch environment is `/var/tmp/mcp2-scratch-venv`, built as §6
  says (the shared environment's freeze, then mcp 2.3.0 and `fastmcp`
  4.1.4; uvicorn 0.41.0 and anyio 4.12.1 kept).
- A1 is committed in TAT as d77b72c (the owner's approval, the new
  `mcp_compat.py` and the two plans included; MLML tracks no TAT
  pointer, so nothing there): `mcp_compat.py`, `mcp_server.py`, `log.py`,
  `pyproject.toml`; the tests of §3.10, and `test_log.py`'s calls of the
  tool event, which gained `protocol_version`; the documents of §3.9,
  with the two eras defined in CONSTRUCT_INTERACTION §2 and
  `mcp_compat.py` in MODULE_STRUCTURE §4's list. Pyright finds nothing
  in the three product files on either major. `test_mcp_server.py` and
  `test_hooks.py`: 98 passed and 5 skipped (the 2026-07-28 cases) on
  1.26, 166 passed on 2.3.0. Mutants installed in memory by a pytest
  plugin (the check reading `_meta`, a refusal falling back to the
  client that passed, no schema lookup, `tools/list` still listing after
  a refusal, `client_connected` at every pass, no protocol revision, the
  envelope dropped from a logged `_meta`, no capabilities override, a
  request without `clientInfo` let through) each turn cases red: every
  one on 2.3.0; on 1.26 those a 1.26 server can show — not the
  fallback, the schema lookup, the envelope or the request without
  `clientInfo`, which arise on 2026-07-28 alone.
- TAT's whole suite, run with Isabelle2026's `bin` first on `PATH` (the
  shell's `isabelle` is Isabelle2025-2): 867 passed, 5 skipped on 1.26;
  935 passed on 2.3.0; on both, the same 84 Isabelle-backed cases error
  and two cases of `test_launcher.py` fail, all on `tat.jar` (§6, A1's
  live check: TAT is not yet ported to Isabelle2026). The owner
  decided, 2026-11-02, that A1 is committed on this evidence, and the
  Isabelle-backed cases and A1's live check run once TAT runs on
  Isabelle2026.
- A2 is committed in Isa-Mini as e5b50d3 (the owner's approval, the new
  `test_mcp_transport.py` included): `_create_mcp_server` on
  `create_sdk_mcp_server`, the extras path gone, the declarations,
  `Agent/IsaMini_MCP/` deleted. A name no tool has is now answered the
  SDK's `Tool 'X' not found` instead of AoA's `Unknown tool: X` (told to
  the owner; every listed tool has its handler). AoA's tests (§4): the
  16 files with a `__main__` block exit 0, and pytest passes 97 on 1.26
  and 100 on 2.3.0; three mutants of the server (no permission check,
  `isError` dropped, a schema rewritten) each turn the transport test
  red on both majors. Pyright: no new error. D18's live check is
  deferred (§6).
- A3 is committed in Semantic_Embedding as 146852e (the owner's
  approval, the new `tests/test_interpretation_mcp_server.py`
  included): `build_mcp_server` on `create_sdk_mcp_server`,
  `to_call_tool_result` and `_content_block` gone, the declarations of
  §5. Its `tests/`: 83 passed on 1.26, 85 on 2.3.0; two mutants (no
  connection bound, `is_error` dropped) each turn the new test red on
  both majors.
- MLML d7757729 moves the pointers of Isa-Mini and Semantic_Embedding to
  those commits (the owner's approval; nothing pushed). MLML tracks no
  pointer of TAT.

Phase A's ports are done; its live checks wait for Isabelle2026 (§6).

Phase B, done 2026-11-02 (the move at 11:51 UTC; the owner's start, after
a compaction):

- The precondition held: the shared interpreter ran only `isabelle-mcp`
  servers and `pyright-langserver` (checked by command line and by the
  libraries each Python process had mapped).
- The freeze before the move is
  `/home/qiyuan/Current/MLML/ai-artifacts/venv_freeze_before_mcp2_2026-11-02.txt`
  (204 lines; the rollback's source, §6). The dry run listed exactly the
  changes made on the scratch environment: certifi 2026.2.25 →
  2026.10.23, `fastmcp` 3.2.4 → 4.1.4 with `fastmcp-slim` 4.1.4 added,
  mcp 1.26.0 → 2.3.0 with `mcp-types` 2.3.0 added, `openapi-pydantic`
  0.5.1 → 0.6.0, `uncalled-for` 0.3.1 → 0.4.1. After the move the
  freezes of the shared and the scratch environment are identical.
- The suites, from the shared interpreter with Isabelle2026's `bin` first
  on `PATH`, equal the scratch environment's results: TAT's whole suite
  935 passed, and the same 86 cases as there fail (84 Isabelle-backed
  errors, two `test_launcher.py` failures), all on `tat.jar`'s
  `NoSuchMethodError`; AoA's tests (§4, run by
  `/home/qiyuan/.claude/jobs/614adc75/tmp/aoa_tests.sh`): the 16 files
  with a `__main__` block exit 0, pytest 100 passed;
  Semantic_Embedding's `tests/` 85 passed; Isabelle-MCP's unit tests
  (`-m "not integration"`) 958 passed, 56 deselected, its four `mode=`
  tests among them (on `fastmcp` 3.2.4 they had failed).
- An `isabelle-mcp` server started before the move fails every tool call
  with `No module named 'fastmcp.server.tasks.routing'`: 3.2.4 imports
  that module at the first call, and 4.1.4 has none (measured on this
  session's own server). A server started after the move runs on
  `fastmcp` 4.1.4: 24 tools listed, a call answered. A server is
  restarted only from the Claude Code session that runs it (`/mcp`,
  reconnect); the 27 running at the move are the owner's to restart.
  This session's, reconnected by the owner, answers on 4.1.4; Claude
  Code 2.1.312 started a new server and kept the old one's connection
  open, so the old process stays, idle, until the session ends.
- The optional live run cannot be made yet: neither TAT nor AoA runs on
  Isabelle2026 (§6). `ISABELLE_RPC_PYTHON`'s default, the shared
  interpreter, is now on mcp 2.3.0.

Phase C, started 2026-11-02 (the owner's word), its code done:

- TAT: `mcp_compat.py` deleted. Its 2.x bodies are in `mcp_server.py`:
  the two handlers and the schema lookup are handed to the SDK's
  `Server` by its constructor's public keywords `on_list_tools`,
  `on_call_tool` and `get_tool_input_schema` (the author's, in place of
  `add_request_handler`), the handlers taking the SDK's context and
  parameters; `Request` and `_read_request` stand beside `_App`, and
  starlette's request is named `starlette.requests.Request`; the session
  manager is built in `__init__` with `session_idle_timeout=None`; the
  SDK types take their 2.x field names; the checkpoint comment lost its
  1.26 clause. The harness: `ERAS` is a literal; `requires_2026_07_28`,
  `mcp_field`, `server_capabilities` and the cancellation helper's 1.x
  branch are gone, their callers rewritten; the watcher is typed as the
  SDK's middleware (`ctx`, `call_next`). MODULE_STRUCTURE: `mcp_compat.py`
  left §4's list, and §4.6's sentences on the two majors went.
  `pyproject.toml`: `mcp>=2.3,<3`.
- AoA: `ToolAnnotations` in the 2.x field names,
  `session_idle_timeout=None`, the transport test's era list a literal,
  `mcp>=2.3,<3` in `pyproject.toml` and the recipe.
- Semantic_Embedding: `session_idle_timeout=None`, the transport test's
  era list a literal, the `codex` extra's `mcp>=2.3,<3`.
- §2's check finds nothing. The suites as in phase B: TAT 935 passed,
  the same 86 cases failing on `tat.jar`; AoA's 16 files exit 0, pytest
  100 passed; Semantic_Embedding 85 passed; Isabelle-MCP 958 passed.
  The nine mutants of A1, moved onto the inlined code, each turn TAT's
  MCP tests red (166 passed without them). Pyright: no new error in the
  changed files.

The owner, 2026-11-02: the commits approved — Semantic_Embedding
7cea2b4, Isa-Mini a4140c1, TAT 690aa47 with this plan and
CLUSTER_PLAN_2.md §10.0 item 2's entries since d77b72c, MLML 02da5fac
with the pointers of the two submodules. (TAT's hashes are those of
its history as rewritten on 2026-11-11, which removed review JSON from
every commit; the old to new map is in
`/var/tmp/tat-rewrite-20261111/old-to-new.txt`.) IsaMini is not released before Isa-Mini runs on
Isabelle2026, so IsaMini's floor `Isabelle_Semantic_Embedding>=0.5.1`
(`pyproject.toml:54`, `conda/recipe.yaml:299`), IsaMini 0.7.1 and TAT's
floor `IsaMini>=0.7.1` (`pyproject.toml:26`) wait for that port.
Semantic_Embedding 0.5.1 may be released (by the SKILL conda-release:
a `v*` tag, its unpushed commits pushed with it) unless it needs further
tests first, in which case it waits.

The author's answer, to the owner: it needs them. (1) No real client has
called Semantic_Embedding's tools on mcp 2.3.0: its pinned Codex 0.144.4
against the ported HTTP server, and the Claude Code driver's
in-process tool server (claude-agent-sdk's); the transport test drives
the HTTP server with the Python SDK's client alone. (2) 0.5.1 would also
ship the twelve commits since v0.5.0 that are not this work's (from
7296563 to 798d737: the entity catalog, the link layer, migrations,
plain-text printing through `RPC_Pretty`), whose Isabelle-backed tests
this work has not run, and the working tree holds another session's
uncommitted edits to Semantic_Embedding's `Test/` theories. (3) Found
after 690aa47: Semantic_Embedding's ML calls `RPC_Pretty.plain_string`
(`Tools/explain_term.ML`, the Sledgehammer embedding; commit 3068d3d),
which Isabelle_RPC has from 0.5.2 on (its commit 02ca48f), while
Semantic_Embedding declares `isabelle-rpc >=0.5.0` (`conda/recipe.yaml:334`,
`pyproject.toml`): beside isabelle-rpc 0.5.0 or 0.5.1 its Isabelle side
would not build. The floor is not this work's to raise. Since then
(checked 2026-11-11): Semantic_Embedding's 69bb058 (its port to
Isabelle2026, 2026-11-05) raised the recipe to `isabelle-rpc >=0.5.3`,
for a stronger reason of its own, while `pyproject.toml:64` still reads
`>=0.5.0`; at the owner's word the session `semantic embedding 2026` was
told to raise it to match. The same commit records its Isabelle-backed
tests run on Isabelle2026 (`batch -D Test`, four sessions), which bears
on (2). (3) is settled by Semantic_Embedding faf017c (that session's,
approved by the owner there, pushed to origin with 146852e and 7cea2b4):
`isabelle-rpc >=0.6.0` in both declarations, for `Theory_Hash_Store`
(called since 0ede715), and `isabelle-performant-ml >=0.3.0,<0.4.0` in
the recipe, which isabelle-rpc 0.6.0 itself requires.

(1) is done (2026-11-03; the owner asked whether it could run before
Isa-Mini reaches Isabelle2026, and it needs neither Isa-Mini nor
Isabelle): Semantic_Embedding's
`ai-artifacts/probes/mcp2_driver_live/live.py` runs one turn of the
ClaudeCode driver (the bundled CLI 2.1.310, the in-process tool server)
and of the Codex driver (the pinned Codex 0.144.4, the HTTP server) as
`_run_agent` does, with a stand-in tool and TAT's fake model APIs
(`probes/mcp_era_live`). On mcp 2.3.0 both turns end without an error,
the tool is called once with the model's arguments, and the model reads
its three-line Unicode answer whole; under Codex the tool sees the
task's connection, and every request is of the handshake era (Codex
0.144.4 negotiates 2025-06-18). A mutant dropping a line of the answer
turns the answer check red for both drivers. On mcp 1.26 with the code
before the port (798d737, in a scratch venv from the freeze of phase B),
the model reads the same text, the wall time Codex prefixes aside: Codex
renders an MCP result as `Wall time: … seconds\nOutput:\n` followed by
its content blocks' JSON, on either major.

On resuming, read this plan in full and CLUSTER_PLAN_2.md §10.0 item 2
from "mcp (item 28)" to its end.

The conversation with the owner is in Chinese, always; the plan in
English; plans edited by hand; no code before the owner agrees.
