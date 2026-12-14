# The agent client's hooks

Status: decided (2026-09-30, with CONSTRUCT_INTERACTION.md §7 and §8).
The client facts these files rest on are measured in
ai-artifacts/AGENT_CLIENTS_MEASURED.md, each on the version named
there, not every one on the versions TAT requires. TAT requires of the
client that connects at least Claude Code 2.1.345 or Codex 0.175.0,
read from the `clientInfo` of each of its requests
(CONSTRUCT_INTERACTION §8).

One conversation — `isabelle TAT`, or `isabelle TAT_mcp` for a client
started by hand — serves one agent client process, Claude Code or
Codex, chosen at launch by `-c` (MODULE_STRUCTURE §5). Before serving, the
server subclass for that client writes the client's files whole into the
agent directory, `<working directory>/TAT.agents/` (ARCHITECTURE §1),
which it makes when absent, and the scripts the hooks run into
`<working directory>/.tat/` — `configure`, MODULE_STRUCTURE §4.6 — and
overwrites them at every launch, replacing a symbolic link or a file an
agent left at their names rather than writing through it, a directory
there refused but where a launch writes whole — the instructions file
and the skills directory, removed first (MODULE_STRUCTURE §4.6) — and
touching nothing else in `.tat/`: the
MCP server entry, the hooks below,
the client's settings, which also keep the agents inside the agent
directory (§5), and the guidance the plugins and the framework register
(PLUGIN_SYSTEM §1) — the instructions every agent has in its context
and the skills. `isabelle TAT_new` writes none of them. The client is
started in the agent directory, by `isabelle TAT` or by hand, where its
project-level files are read.
The two scripts are Python, standard library only, run under the
interpreter TAT's Python side runs under, as `'<python>' -I
'<working directory>/.tat/<script>'`; each finds what it needs from its
own location, and every path in a hook's command is quoted, so a working
directory with a space in its path works.
TAT never reads a hook payload's `cwd` as the working directory.

## 1. The conversation's hooks

Every hook of the conversation runs the same script, `.tat/hook.py`,
which posts the hook's standard input —
the client's JSON payload — to `POST /hook` on TAT's server
(MODULE_STRUCTURE §4.6) and prints TAT's answer on its standard output.
The hooks that keep the agents in the agent directory run another
script, which answers by itself (§5).
TAT reads the payload's `hook_event_name` and, per client, the fields
`event_of_hook` needs, and answers with the hook output JSON the client
documents:

| hook | TAT's answer |
| --- | --- |
| `PreToolUse` on a TAT tool, `mcp__TAT__…` — the announcement | records the call for `agent_of_call` (CONSTRUCT_INTERACTION §8), an internal agent's announcement on Claude Code excepted (§2); Claude Code: `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}`, which grants the call; Codex: an empty answer |
| `PreToolUse` on `TaskStop` (Claude Code) or `collaborationinterrupt_agent` (Codex) — an interruption | `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "<the two lines of CONSTRUCT_INTERACTION §7>"}}` when the interruption is refused, else an empty answer — `TaskStop` needs no grant, and Codex treats a bare `allow` as an unsupported decision and marks the hook failed |
| `Stop`, `SubagentStop` — the agent is about to stop | `{"decision": "block", "reason": "<the reason of CONSTRUCT_INTERACTION §7>"}` when the stop is blocked, else an empty answer |
| `SessionStart` (Codex) — the main conversation's context was replaced (`resume`, `clear`, `fork`, `compact`; the hook's matcher leaves out `startup`, a new thread's start) | an empty answer; the main conversation's seen set cleared (PRINT.md §4) |
| `PreCompact`, `PostCompact` (Codex) — a thread is about to compact; it has compacted | an empty answer; at each of the two, the seen set of the agent `agent_id` names — the main conversation when there is none — cleared |
| `PostCompact` (Claude Code) — some agent has compacted | an empty answer; its `transcript_path` names the session, and for a session TAT reads the hook is matched with a compaction boundary in that session's transcripts (§2's second check); nothing else read from it |

An empty answer is an empty standard output, which both clients read as
no decision. Every decision travels in the JSON; the script never exits
2 — its every failure of its own is exit 1: TAT gone or ending (status
503), a bug on the path (status 500, MODULE_STRUCTURE §4.6), no
connection, the script failing for a reason of its own. Neither client
reads exit 1 as a block, so a TAT that is gone holds nobody, while exit
2 would block every stop and refuse every interruption. Under `-p`
Claude Code grants a TAT tool call only on the announcement's answer, so
with TAT gone an agent's TAT calls are refused there and nothing else
changes.

The script is `hook.py` of the Python package (MODULE_STRUCTURE §4),
copied into `.tat/` by `configure`. It finds the running conversation
through `tat.lock` beside its own directory — the conversation's pid on
the first line when it takes the lock, its port on the second once the
server accepts, both cleared on release (MODULE_STRUCTURE §4.6) — so no
file carries a port and nothing depends on the hook's current directory.
It reads the two lines, checks the pid is alive, posts its standard input
to `http://127.0.0.1:<port>/hook` with `http.client`, connecting to the
address directly whatever proxy the environment names, prints the body
of a 200 answer, and exits 1 on everything else. It fails the same way
for an absent lock file, an emptied one, the moment before the port is
written, a pid that is no longer alive, and a port nothing accepts on (a
conversation still starting or already ending, or a recycled pid), and
for every other failure — an answer that is not 200, an exception of its
own — with this line on its standard error and exit 1:

```
TAT is not running in this directory.
```

The two scripts exist only while `.tat/` does, which `configure` makes
and no agent can reach (§5).

## 2. Claude Code

`.mcp.json` carries the server entry, `TAT`, with TAT's URL and the
twelve-hour tool limit; `.claude/settings.json` the environment, the
hooks, and the permissions and sandbox settings of §5. Claude Code is
started with `--strict-mcp-config --mcp-config=<agent
directory>/.mcp.json`, the arguments it is given at its launch before
the user's own (MODULE_STRUCTURE §4.6): it starts the MCP servers of that
file alone — TAT — and none of the user's own configuration, which the
strict flag ignores along with the project's own `.mcp.json`. The path
is joined to its option by `=`: `--mcp-config` takes every argument up to
the next option as a file, so a prompt the user gives after a separate
path would be read as a second file, and Claude Code would exit.
`CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS=0` keeps a long
`check_construct` from being moved to the background;
`CLAUDE_CODE_STOP_HOOK_BLOCK_CAP=0` switches off Claude Code's ceiling on
consecutive blocks (CONSTRUCT_INTERACTION §8). The `PreToolUse` announcement
matches `mcp__TAT__.*` and identifies the caller by its `agent_id`, empty
for the main conversation, paired with the call through `tool_use_id`;
`TaskStop`'s `task_id` is whatever the parent passed — the subagent's
`agent_id`, its launch name in any capitalisation, or an id in the old
`shell_id` field — and TAT does not read it: the refusal judges every
agent but the caller and the main conversation (CONSTRUCT_INTERACTION
§7).

A tool result reaches the model whole while its length in UTF-16 code
units is at most the tool's limit; a longer one is saved to a file, and
the model is given the file's path and the first 2,000 units. The limit
is 50,000 units unless the tool's `_meta` in `tools/list` carries
`"anthropic/maxResultSizeChars": N`, which makes it N up to 500,000;
TAT gives every tool 128,000. The `_meta` also makes Claude Code skip,
for text, its token check against `MAX_MCP_OUTPUT_TOKENS`. An error
result is cut
whatever the limit when, its trailing white space removed, it is longer
than 11,024 units: the model reads the first 5,000, a line counting
what was left out, and the last 5,000.

No compaction hook of Claude Code's — `PreCompact`, `SessionStart` with
`compact`, `PostCompact` — names the agent that compacted (measured, AGENT_CLIENTS_MEASURED.md). TAT registers `PostCompact` alone, answered with nothing and read for nothing but its `transcript_path`, the session it belongs to (the second check below), and detects an agent's compaction at that agent's next announcement, from the agent's
own transcript. The transcript is the payload's `transcript_path` for
the main conversation; for a subagent it is the file
`agent-<agent_id>.jsonl` under
`<transcript_path minus .jsonl>/subagents/`, at any depth — a workflow
agent's lies under `subagents/workflows/<run>/`. At each announcement
TAT reads the lines the file has gained since it last read it, and a
`compact_boundary` line it has not recorded is that agent's compaction
event; the line is on disk before the agent's next `PreToolUse`
(measured, AGENT_CLIENTS_MEASURED.md).

An announcement whose `transcript_path` differs from the one at the
same agent's previous announcement is that agent's compaction event
too. `/clear` and `/resume` give the conversation a new transcript; a
background subagent that keeps running across a `/clear` keeps its
context, has its later lines written under the new path, and is cleared
with the rest. From then on TAT reads the agent's file under the new
path, from its first line.

A transcript whose part TAT had read is no longer there — another file
at the path, or the file no longer ending where TAT's reading stopped:
Claude Code cuts the main transcript in place when a message is
removed, and can rewrite it under its name — is that agent's compaction
event too. TAT reads the file again from its first line, and a boundary
it has recorded counts no second time.

Claude Code also runs internal agents of its own, each on a copy of a
conversation under a new `agent_id` and with no transcript: the prompt
suggestion after each turn of the main conversation, the progress
summary of a running background subagent, and others. An internal
agent's `PreToolUse` carries an `agent_id` and no `agent_type`; a
subagent's carries both. Claude Code refuses an internal agent's tool
call itself after the hooks, whatever they answer. TAT answers an
internal agent's announcement with the grant and does nothing else
(CONSTRUCT_INTERACTION §8). When the main conversation runs as a custom
agent — `--agent`, or the setting `agent` — an internal agent's
`PreToolUse` carries that agent's type instead, and TAT takes it for a
subagent's. `CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false` in the settings
below removes the prompt suggestion, the most frequent internal agent,
and the `SubagentStop` it fires after every turn.

When TAT does not find the main conversation's transcript at an
announcement, the main conversation cannot be served, and the
conversation ends (CONSTRUCT_INTERACTION §8). A subagent whose transcript
TAT has not yet found is served at its announcement, and its transcript
is read from the first announcement at which it exists — a subagent of
type `fork` (`subagent_type: fork`) gets its transcript seconds after its
first call. What the transcript holds at that first reading is no
compaction event, so a compaction it records before then goes unseen. A
transcript TAT has found and can no longer read, and a payload naming no
transcript, end the conversation for any agent.

Two checks guard the premise, and a failed check ends the conversation
with a `TAT_InternalError` carrying its message (CONSTRUCT_INTERACTION
§8): a boundary whose own timestamp precedes the agent's previous served
announcement; and a `PostCompact` for a session TAT reads that no
boundary of that session's matches. Each such hook is matched with one
boundary in the session's transcripts — the main conversation's file
and every `.jsonl` under its directory — timestamped within 10 seconds
before the hook, or appearing within 10 seconds after it, TAT reading
those transcripts while a hook waits; a `PostCompact` for a session TAT
does not read yet starts no check. Neither check clears a seen set.
Claude Code writes no transcript when it is started with
`--no-session-persistence`, or through the SDK with
`persistSession: false`. It also writes none when its environment
carries `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1`, or when an interactive
Claude Code is started from inside another one;
`CLAUDE_CODE_SKIP_PROMPT_HISTORY=0` and
`CLAUDE_CODE_FORCE_SESSION_PERSISTENCE=1` below turn the transcript back
on in those two cases.

```json
{ "mcpServers": { "TAT": { "type": "http", "url": "http://127.0.0.1:<port>/mcp", "timeout": 43200000 } } }
```

```json
{ "env": { "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "0", "CLAUDE_CODE_STOP_HOOK_BLOCK_CAP": "0",
           "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "0", "CLAUDE_CODE_FORCE_SESSION_PERSISTENCE": "1",
           "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false" },
  "permissions": { "allow": ["Bash"], "deny": ["EnterWorktree"], "blockReadsOutsideWorkingDirectories": true },
  "sandbox": { "enabled": true, "failIfUnavailable": true, "allowUnsandboxedCommands": false,
               "network": { "allowAllUnixSockets": true, "allowedDomains": ["*"] },
               "filesystem": { "denyRead": ["<working directory>", "/run"],
                               "denyWrite": ["<agent directory>/.mcp.json", "<agent directory>/.claude",
                                             "<agent directory>/.codex", "<agent directory>/.agents"] } },
  "hooks": {
    "PreToolUse":   [ { "matcher": "mcp__TAT__.*", "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] },
                      { "matcher": "TaskStop",     "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] },
                      { "matcher": "Write|Edit|NotebookEdit|MultiEdit", "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/guard.py'" } ] },
                      { "matcher": "Agent|Task",   "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/guard.py'" } ] } ],
    "Stop":         [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "SubagentStop": [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "PostCompact":  [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "WorktreeCreate": [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/guard.py'" } ] } ] } }
```

`<python>` is the interpreter TAT's Python side runs under; `<agent
directory>` is the canonical path of `<working directory>/TAT.agents`.

The project settings load only when Claude Code starts in the agent
directory; the stall watchdog is left as it is.

The instructions are `.claude/rules/TAT.md`: an empty frontmatter block,
the two lines `---`, then the registered texts as given, a blank line
between two, the framework's first; with no instructions there is no
such file. Claude Code reads a rules file's frontmatter from its first
line `---` to the next `---`, even one inside a line, and drops it; the
empty block is what it drops, so no text is taken for one. Claude Code
gives the text to the main conversation in its first request and to
every subagent but `Explore` and `Plan`, and reads the file again after
a compaction. It trims the text at both ends, deletes an HTML comment
standing on a line of its own, and adds as a block of its own the file
that an `@<path>` outside code names, when that file exists. Each agent
has the line `Contents of <agent directory>/.claude/rules/TAT.md
(project instructions, checked into the codebase):` before the text.

The skills are `.claude/skills/<name>/`, each a copy of the skill's
registered directory: every agent, `Explore` and `Plan` too, has each
skill's name and description, and calls the `Skill` tool with the name
for its body. A skill of the user's own of the same name, in
`~/.claude/skills`, takes the place of TAT's with no notice, and so does
TAT's of a skill bundled with Claude Code.

## 3. Codex

`.codex/config.toml` carries the server entry, `TAT`, with the URL,
`tool_timeout_sec` 43200, `tool_input_schema_max_bytes` 1000000 and
`default_tools_approval_mode = "approve"`, and below it a table for each
tool TAT lists, its name a quoted key, with `output_token_limit =
32000`;
`check_for_update_on_startup = false`; `features.multi_agent_v2.enabled
= true`, under which alone the interruption tool is named
`collaborationinterrupt_agent`; `features.code_mode_only_strict_3p_tools
= false` and `features.code_mode.direct_only_tool_namespaces =
["mcp__TAT"]`; and the permission profile of §5. `.codex/hooks.json`
carries the hooks.
Every model of Codex's catalog but `gpt-5.5` makes its session a
code-mode-only session: the model reaches an MCP server's tools only
from a script it has Codex run, through Codex's tool `exec`, and reads
each tool's schema
as a TypeScript declaration Codex renders, writing `unknown` past 32
`$ref` expansions, a fixed bound. `direct_only_tool_namespaces` names the
namespace of TAT's tools, which Codex then gives the model as direct
model tools instead: function tools of the request, each with its JSON
schema whole — for `edit`, the assembled schema with each class's
`children` offering `GivenLater` alone (PLUGIN_SYSTEM §4), with `strict`
false, so the model's arguments are not held to it. The model does not
read that JSON: OpenAI's server renders it as TypeScript-like text, each
description a comment, each `$ref` expanded where it is used with the
definition's own description, and neither `additionalProperties` nor a
`$defs` name shown. A recursive `$ref` is shown as `any`, so in the
assembled schema the items of a class's `children` would have no visible
shape; Codex's schema has no recursive `$ref`
(ai-artifacts/AGENT_CLIENTS_MEASURED.md). A
`code_mode_only_strict_3p_tools = true` in the
user's own configuration would undo it; TAT's file, which outranks the
user's, sets it false. Above `tool_input_schema_max_bytes` bytes of JSON
(default 5,000) Codex compacts a tool's schema, the tool direct or nested
in `exec`, so the bound is raised. What outranks TAT's file — a `-c` the
user gives after TAT's arguments, an administrator's managed
configuration — can still make TAT's tools nested tools of `exec`, most
of `edit`'s classes then `unknown` to the model; TAT serves the calls
either way.
A tool's output reaches the model behind a header, `Wall time: <seconds,
four decimals> seconds\nOutput:`; header and text each count a quarter
of their UTF-8 bytes, rounded up, as estimated tokens, against a budget
of 1.2 times the tool's `output_token_limit`, rounded up — 10,000 by
default, a budget of 12,000; 32,000 for each of TAT's tools, a budget of
38,400. An output over the budget, an error result alike, is cut in the
middle, its beginning and end kept, and the count of what was left out
that the model reads is wrong, as Codex cuts twice.
The announcement identifies the caller by the call's `_meta.threadId`
(the same value as `_meta["x-codex-turn-metadata"].thread_id`), paired
with the call through `tool_use_id` = `_meta.callId`; a hook payload
names its agent by `agent_id`, the subagent's thread id, and a payload
without one is the main conversation's, whose thread id is the payload's
`session_id`; `interrupt_agent`
names its target by a path, which TAT does not read, as it reads no
`task_id` on Claude Code: the refusal judges every agent other than the
caller and the main conversation — held by the stop rule, or with a
TAT call still working (CONSTRUCT_INTERACTION §7). `SessionStart` fires for
`startup`, `resume`, `clear`, `compact` and `fork`. Codex runs project
hooks only when the project is trusted and only under
`--dangerously-bypass-hook-trust`, which has no configuration equivalent:
both come from the client class, as the arguments the client is given at
its launch before the user's own (MODULE_STRUCTURE §4.6) — the third
block below, one argument per line, as the client receives them — and
no sandbox option is (§5). The trust is given under `<agent directory>`,
the canonical path of `<working directory>/TAT.agents`, symbolic links
resolved, which is also the directory the client is started in;
`<working directory>` is the absolute path as given; the table with
`<tool>` stands once for each tool's name.

```toml
check_for_update_on_startup = false
default_permissions = "tat-agent"

[features]
code_mode_only_strict_3p_tools = false

[features.multi_agent_v2]
enabled = true

[features.code_mode]
direct_only_tool_namespaces = ["mcp__TAT"]

[permissions.tat-agent.filesystem]
":minimal" = "read"
"<working directory>" = "deny"
"<the real path of /etc/resolv.conf, when outside :minimal>" = "read"

[permissions.tat-agent.filesystem.":workspace_roots"]
"." = "write"
".mcp.json" = "read"
".claude" = "read"
".codex" = "read"
".agents" = "read"

[permissions.tat-agent.network]
enabled = true

[mcp_servers.TAT]
url = "http://127.0.0.1:<port>/mcp"
tool_timeout_sec = 43200
tool_input_schema_max_bytes = 1000000
default_tools_approval_mode = "approve"

[mcp_servers.TAT.tools."<tool>"]
output_token_limit = 32000
```

```json
{ "hooks": {
    "PreToolUse":   [ { "matcher": "mcp__TAT__.*", "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] },
                      { "matcher": "collaborationinterrupt_agent", "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "Stop":         [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "SubagentStop": [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "SessionStart": [ { "matcher": "resume|clear|compact|fork", "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "PreCompact":   [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ],
    "PostCompact":  [ { "hooks": [ { "type": "command", "timeout": 10, "command": "'<python>' -I '<working directory>/.tat/hook.py'" } ] } ] } }
```

```
--dangerously-bypass-hook-trust
-c
projects={"<agent directory>"={trust_level="trusted"}}
```

`PreCompact` and `PostCompact` fire for every thread that compacts, the
main conversation and each subagent, with `agent_id` naming a subagent
(measured, AGENT_CLIENTS_MEASURED.md); `SessionStart` fires for the main
conversation only. A thread that is no spawned subagent — a `/review`
thread — carries no `agent_id`: its compaction is taken for the main
conversation's, and its own set, should it call TAT, is never cleared.
TAT clears the thread's seen set at both compaction hooks. A direct
model tool's call has returned before its thread compacts; a call made
from an `exec` script — where TAT's tools are when something outranking
TAT's file undoes `direct_only_tool_namespaces` — can end while the
thread's summary is being written, between the two hooks, its result
delivered into the new context: cleared at `PreCompact`, the set is
empty for that rendering; cleared again at `PostCompact`, it forgets
what that rendering recorded. A compaction that fails runs `PreCompact`
alone, and the thread's set is then cleared for nothing. Nothing a compaction hook
answers reaches the model, and TAT answers all three hooks with nothing;
the agent reads the briefing itself, `recall` with no id (PRINT.md §5).

The instructions are `developer_instructions` in `config.toml`, before
its first table — the registered texts joined as in §2, one TOML string —
and the same string again as `subagent_developer_instructions` in
`[features.multi_agent_v2]`; with no instructions neither key is
written. Codex gives the main thread and every subagent the text as a
developer message in its first request, and rebuilds it after a
compaction. TAT's value takes the place of the user's own
`developer_instructions`, in `~/.codex/config.toml` or a profile, and the
second key that of the user's `subagent_developer_instructions`. A `-c
developer_instructions=…` the user gives at launch takes the place of
TAT's, and so does an agent role of the user's whose file gives
`developer_instructions`, in the subagents spawned with that role — a
role named `default` in a subagent spawned with no role and no history.
With no instructions the user's own values are in force; the user's
`AGENTS.md` loads beside them either way.

The skills are `.codex/skills/<name>/`, as on Claude Code: every thread
has each skill's name and description and the path of its `SKILL.md`,
and reads the file with its shell. A skill of the user's own of the same
name is listed beside TAT's, unmarked.

On Codex a blocked stop's reason reaches the model XML-escaped and cut at
about 10 KB; the reason carries no message, so nothing of substance is
lost (CONSTRUCT_INTERACTION §7, AGENT_CLIENTS_MEASURED.md).

## 4. What is not handled

`SessionEnd` fires on Claude Code's `/clear` and `/resume` and on Codex's
idle unload while agents still work, and what follows the client's exit
is ARCHITECTURE §9's, so TAT registers no `SessionEnd` hook. The client behaviours
that bypass every hook — Escape, Claude Code's stall watchdog and
`maxTurns`, a session ended with a subagent running, SIGINT — are
accepted as they are (CONSTRUCT_INTERACTION §1). So is a result held
back on Codex when TAT's tools are nested tools of `exec` (§3): the
script through which the model then calls them can keep a result and
print it to the model only after the thread has compacted, or never.
TAT rendered it before any hook told of that compaction, so what it left out as already shown may be gone from the
context it arrives in. A rewind of the
conversation — Claude Code's rewind menu restoring the conversation to
an earlier prompt, or Esc Esc to edit an earlier prompt and send it
again — removes context, fires no hook and writes no compaction
boundary; TAT assumes it does not happen (CONSTRUCT_INTERACTION §1).

## 5. The agents stay in the agent directory

With its own tools — its shell and the client's file tools — an agent,
the main conversation or a subagent, reads and writes no file of the
user's but those of the agent directory, short of the gaps listed at the
end of this section: not the working directory, of which the agent
directory is a subdirectory, nor the rest of the user's files. Each
client's own sandbox enforces it, configured by the files `configure`
writes (§2, §3); `isabelle TAT` starts the client and wraps it in
nothing, and the sandbox is the client's own. Whatever keeps the
agents in holds whether or not TAT runs: the sandbox settings, deny
entries, and on Claude Code a guard script, `.tat/guard.py`, which opens
no connection. The conversation's hooks (§1) are the only ones TAT
answers.

Beyond that the agents are left what the client gives them. Every tool
the client has is theirs, the tools of whatever other MCP servers it has
included, git worktrees alone excepted. Their shell has the network:
every outside host, and the machine's own addresses, TAT's port among
them — the agents are trusted not to forge requests to it. On both
clients the hooks' commands and the client's own requests to TAT's
server run outside the sandbox, so the hook script reads `tat.lock`
although no agent can. A program installed among the user's files —
under `/home` — is not found by an agent's shell. All of it but an
escalation on Codex is measured (AGENT_CLIENTS_MEASURED.md), in the
clients' non-interactive modes.

**Claude Code.** Shell commands run in Claude Code's sandbox
(`sandbox.enabled`), without which Claude Code refuses to start
(`failIfUnavailable`) and which an agent cannot ask to leave
(`allowUnsandboxedCommands: false`); they need no approval
(`permissions.allow: ["Bash"]`, which Claude Code honours only once the
user has trusted the folder it keys trust on — the nearest directory at
or above the agent directory that holds a `.git`, else the agent
directory itself, and once Codex has run in the agent directory, which
leaves an empty `.git/` there, the agent directory itself; a trusted
parent does not count under `-p`; without it a command Claude Code
cannot analyse, one with a subshell for instance, is refused outside
`bypassPermissions` mode).
`permissions.blockReadsOutsideWorkingDirectories` makes the file
tools refuse every path outside the agent directory and denies sandboxed
commands the roots that hold user files — `/home`, `/root`, `/mnt`,
`/media`, `/srv` and their like; `sandbox.filesystem.denyRead` adds the
working directory, which may lie under none of those, and `/run`.
`sandbox.network.allowAllUnixSockets` lets a sandboxed command connect
to any Unix socket; it is written on every host, because on one whose
AppArmor restricts unprivileged user namespaces the sandbox runs no
command without it, and `/run` is denied so that the sockets there — the
user's D-Bus among them — are not reached through it.
`allowedDomains: ["*"]` lets a command reach any host without a prompt.
`/tmp` stays readable: the sandbox's network proxy keeps its socket
there, and hiding `/tmp` cuts the network.

Those settings stop reads, not the file tools' writes, and they stop no
worktree. The guard script judges both. Claude Code runs it before each
call of a file-writing tool and of the tool that launches a subagent, and
at each creation of a worktree; it finds the agent directory beside its
own, reads the hook's JSON, answers from that alone, and never exits 2.
A failure of its own answers as the hook it serves needs: a write is
refused with the first sentence below, a worktree creation fails as
below, a subagent launch gets no decision and exit 1, which no client
reads as a block; a payload it cannot parse at all, whose hook it cannot
tell, gets the write's refusal.

A write by a file tool is judged by one fixed rule: the path in the
tool's arguments (`file_path`, `notebook_path`) must be absolute, as
Claude Code hands it over, and is made canonical by `os.path.realpath`
— `..` removed, symbolic links resolved, dangling ones too, a file that
does not exist yet through its nearest existing ancestor; when the
canonical path lies inside the canonical agent directory and is none of
the files of the agent clients there (below), nor below one, the answer is
`allow`, and otherwise `deny` with one of two reasons:

```
TAT allows writing only inside <agent directory>.
TAT does not allow changing the files of the agent clients.
```

The rule reads nothing else — not the permission mode, not the agent.
The `allow` is what lets a write inside the agent directory through in
the `default`, `acceptEdits`, `auto` and `bypassPermissions` modes, and
the `deny` holds in each of them and against any allow rule.

Git worktrees are refused because Claude Code makes one itself, outside
the sandbox, in the git repository around the agent directory.
`permissions.deny: ["EnterWorktree"]` takes that tool away, and the hook
`WorktreeCreate` is what refuses every other creation — a subagent
launched with `isolation: "worktree"`, an isolation set in a subagent's
definition, or, by Claude Code's documentation, `claude --worktree`: the
guard prints the sentence on its standard error and exits 1, the one case
in which it exits non-zero, and Claude Code fails a creation whose hook
gives it no path, the guard unable to start included. The guard also
answers the `PreToolUse` on the tool that launches a subagent, `Agent`:
`deny` with the sentence when the call asks for `isolation: "worktree"`,
no decision otherwise — which changes only what the agent reads, the
sentence alone instead of after `WorktreeCreate hook failed:` and the
hook's command line. The sentence:

```
TAT does not allow git worktrees. Start the subagent without worktree isolation.
```

**Codex.** The permission profile `tat-agent`, which
`default_permissions` selects: read of the system directories
(`:minimal` — on Linux `/bin`, `/sbin`, `/usr`, `/etc`, `/lib`, `/lib64`,
`/nix/store`, `/run/current-system/sw`), write of the agent directory
(`:workspace_roots`), read alone of the files of the agent clients in
it, the
network on, and nothing else — Codex's sandbox starts from an empty
filesystem, so nothing of the working directory, the user's files or
the host's `/tmp` is visible inside. The working directory is also
denied by name, which keeps an escalated or retried command inside the
sandbox. With the network on, the shell shares the host's network. To
resolve an outside name it must read the resolver's file, so `configure`
adds one read entry: the real path of `/etc/resolv.conf`, when that
lies outside the `:minimal` directories — on a host that runs
systemd-resolved, `/run/systemd/resolve/stub-resolv.conf`. The entry
names the real path and never the symbolic link, on which the sandbox
fails every command. `apply_patch` obeys the same profile, and Codex has
no other file tool and no worktree tool, so it needs no guard script.
A sandbox option at launch — `-s`,
`--dangerously-bypass-approvals-and-sandbox`, neither among the launch
arguments of §3 — makes Codex ignore the
profile, so TAT checks it: TAT's server declares
`capabilities.experimental["codex/sandbox-state-meta"]` in its
`initialize` result and in its `server/discover` answer, Codex then
sends the policy in force as `_meta["codex/sandbox-state-meta"]` with
every tool call, in either MCP era, and a call whose policy is not the
profile's — the profile's is recognised by its `deny` entry on the
working directory, and a call without the key is not the profile's —
refuses the client, ending the conversation (CONSTRUCT_INTERACTION §8).

**The files of the agent clients.** One list in `guard.py` — `.mcp.json`,
`.claude`, `.codex` and `.agents` in the agent directory — names what
belongs to a client there: its settings, the instructions and the skills
(§2, §3). Whichever client a conversation starts, its agents change none
of them, in any permission mode: on Claude Code the guard's rule for the
file tools and `sandbox.filesystem.denyWrite`, naming each by the
canonical agent directory's path, for the shell; on Codex the profile's
`"read"` entries under `":workspace_roots"`, for the shell and
`apply_patch`, except that in the TUI Codex asks the user to approve an
`apply_patch` there and writes it when the user does. Claude Code reloads its settings while a session runs, so
an agent that could write them could switch the sandbox off; and a file
one client's agent writes among the other client's is in force at that
client's next launch. The rest of the agent directory stays writable.
At every launch, once its files are written, `configure` unlinks a
symbolic link standing at a name of the list, never following it, and
makes each name then missing — an empty `.mcp.json`, an empty folder for
the others: under the `"read"` entries Codex refuses to start when a
path they name is a symbolic link, and its sandbox races between
concurrent commands on an entry naming a missing path (a placeholder it
creates and deletes on the host), failing commands, subagent spawns and
starts. Every name
`configure` writes or removes in the agent directory is reached through
real folders only: whatever is not a folder on the way is unlinked,
never followed (MODULE_STRUCTURE §4.6).

Accepted as they are:

- TAT cannot tell whether Claude Code's sandbox is on, and a user can
  switch it off at launch.
- On Claude Code `/tmp` is readable, and Claude Code's own temp
  directory, `/tmp/claude-<uid>`, which all the user's sessions share,
  is writable too. Its sandbox subtracts from the whole filesystem, so a
  path under none of the roots above stays readable.
- An MCP server the client has runs outside the sandbox and shows the
  agents whatever it reaches; one that reads files by their paths shows
  them the working directory, and one that writes files writes where
  the agents direct it. Claude Code, started with `--strict-mcp-config`
  (§2), starts besides TAT its browser extension's server and the tools
  of the user's Claude Code plugins that register tools, those built
  into Claude Code, such as `easel`, among them; an agent calls such a
  tool with no permission check and no hook of TAT's seeing the call,
  and the tool runs in Claude Code's own process. Codex starts besides
  TAT the MCP servers of the user's own configuration and account,
  `codex_apps` among them (measured 2026-10-13, Claude Code 2.1.296 and
  Codex 0.156.1, and 2026-12-08, Claude Code 2.1.339,
  AGENT_CLIENTS_MEASURED.md). A user who wants the working directory
  neither read nor written by the agents turns those plugins off on
  Claude Code, each by `"<id>": false` in `enabledPlugins`, the ids
  `claude plugin list` gives, and removes every such server from Codex's
  configuration; the account's `codex_apps`, which that configuration
  does not list, stays.
- A service of the machine that an agent's shell can reach is the
  agent's to use: over the network, TAT's own port included, and on
  Claude Code through a Unix socket outside `/run` — a tmux server's or
  the X display's under `/tmp` — through which a command acts outside
  the sandbox; the socket route is inferred from the measured one
  through `/run`, not measured itself.
- Claude Code itself re-opens to the agents the user's git configuration
  (`~/.gitconfig`, `~/.config/git/`) and parts of `~/.claude` — skills,
  plugins, rules, agents, commands, shell snapshots.
- Claude Code loads by itself, outside any sandbox, the `CLAUDE.md` of
  the directories above the agent directory and, when the agent
  directory lies inside a git repository Claude Code trusts, the index
  of the notes it keeps for that repository (its auto-memory,
  `MEMORY.md` under `~/.claude/projects/<repository>/memory/`); those
  files are the user's, and both are in the agents' context (measured
  2026-10-13, Claude Code 2.1.296, AGENT_CLIENTS_MEASURED.md).
- By Claude Code's documentation, a skill an agent writes into a
  subdirectory of the agent directory can carry hooks, which run outside
  the sandbox; not measured.
- Between the guard's check of a path and Claude Code's own write, an
  agent that swaps a directory of the path for a symbolic link can make
  the write land outside the agent directory.
- A guard script that cannot start — its interpreter gone — lets every
  write through; a worktree is still refused.
- On Claude Code the agents `Explore` and `Plan` have the skills and not
  the instructions (§2).
- On Codex, where there are instructions, the user's own
  `developer_instructions` and `subagent_developer_instructions` are not
  in force; a `-c developer_instructions=…` at launch, and an agent role
  of the user's that gives `developer_instructions`, replace TAT's (§3).
- A skill's body that an agent read is gone after a compaction, on
  Claude Code but its first 5,000 tokens; the agent reads it again.
- A skill of the user's own named like one of TAT's replaces it on
  Claude Code and is listed beside it on Codex (§2, §3).
- An agent can add text of its own beside the instructions, in files the
  list of the files of the agent clients does not name: the agent
  directory's `CLAUDE.md` on Claude Code, `AGENTS.md` on Codex.
- The scripts exist only while `.tat/` does. A user who removes it while
  a client runs makes the interpreter exit 2 at every hook, which both
  clients read as a block: of every write, every subagent launch, every
  TAT call and every stop.
- Under `isabelle TAT` the client runs in Isabelle's settings
  environment, like every program an Isabelle tool starts, and that
  environment's `LD_LIBRARY_PATH` can end in an empty element (measured
  on this host), which the loader reads as the current directory. The
  client's current directory is the agent directory, where the agents
  write, and the hooks' commands run there with the client's
  environment; so a shared library an agent writes into the agent
  directory under a name the loader looks for is loaded outside the
  sandbox by the hooks' commands at every hook, on Claude Code by the
  program that starts its sandbox, and by the next client — the
  loader's documented behaviour, not measured.

Claude Code's sandbox leaves empty files and directories behind: an
empty `.claude/.cc-writes/` in the agent directory after any shell
command, made outside its sandbox, and another at the root of a git
repository that encloses the agent directory; inside that repository's
`.git/` it leaves empty entries of its own: a `config.worktree` file,
`info/`, `branches/`, `worktrees/` and their like. Codex's leaves
nothing in the agent directory, only a directory of its own under its
temporary directory.
