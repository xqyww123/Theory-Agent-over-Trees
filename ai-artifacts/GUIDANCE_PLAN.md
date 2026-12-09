# Plan: guidance a plugin gives the agents — instructions and skills

Rev 3, 2026-12-07 (UTC), the session "TAT framework". Reviewed twice
(workflows wf_87f0dcf5-1d0 and wf_5e41a990-041); this revision answers
both and holds the owner's rulings (§1). Ready to implement.

## 0. What this plan does

A plugin has no way today to tell the agents anything beyond the
descriptions in its schemas and the sentences of its refusals. This plan
gives it two:

- **instructions**: text every agent of the conversation has in its
  context from its first request on, and again after a compaction;
- **skills**: longer references, of which every agent always sees the name
  and a description, and reads the body when it needs it.

A plugin registers both in its Python package. At launch the server
subclass of the client writes them into the agent directory in the
client's own form, beside the client's files it already writes there:
both clients read instructions and skills from files of the directory
they are started in. Nothing is sent through MCP.

```python
# in a plugin's package
TAT_instructions("Write every numeral in an Isabelle/HOL term with its type, as in (2::nat).")
TERM_SYNTAX = TAT_skill(Path(__file__).parent / "skills" / "isabelle-term-syntax")
```

`ai-artifacts/SKILL_MEMO.md` lists what TAT's own guidance will have to
say; this plan is the interface it is delivered through, and writes none
of it.

## 1. Decided by the owner (2026-12-04 to 2026-12-07)

- D1. One source: a plugin registers its guidance. 「赞同 来源只有一处：
  plugin 登记」
- D2. Each client's `TAT_Server` subclass delivers it. 「赞同 投递由各客户端
  的 TAT_Server 子类负责」
- D3. The interface is named `TAT_instructions` and `TAT_skill`. 「赞同」
- D4. The framework sets no length for instructions; each plugin decides.
  「这个按需来吧。你不用定，交给各个 plugins 去自主控制」
- D5. A refusal of TAT may name a skill. 「赞同 TAT 的拒绝信息可以指向
  skill」
- D6. On Claude Code the agents `Explore` and `Plan` do not get the
  instructions, and no parameter sends them there. 「我觉得有点 hacky 还是
  别做了。接受好了。」
- D7. On Codex the instructions take the place of the
  `developer_instructions` of the user's own configuration inside a TAT
  conversation. 「好的，接受用户那边的失效」
- D8. Whether a real model opens a skill unprompted is not measured.
  「不需要量」
- D9 (2026-12-06). What needs no discussion with him is the author's to
  decide: 「不需要跟我讨论的问题我交给你自决」. C10 and C11 are made under it.
- D10 (2026-12-07). The files of the agent clients in the agent directory
  — `.mcp.json`, `.claude`, `.codex`, `.agents` — are protected against
  the agents of either client, by one list (§5), and the guard's refusal
  becomes `TAT does not allow changing the files of the agent clients.`
  「都按你的建议来」
- D11 (2026-12-07). The framework registers guidance of its own through
  the same two calls, and every conversation has it (§3).
  「同意，框架自己登记，每次都带上」
- D12 (2026-12-07). On Claude Code the instructions are written to
  `.claude/rules/TAT.md` (C1). 「TAT.md 可以」
- D13 (2026-12-07). `TAT_skill` refuses a frontmatter that holds `---`
  inside it, where Claude Code ends the block (§4). Chosen in the dialog:
  "Add the check (Recommended)".

## 2. Measured

Claude Code 2.1.336 and Codex 0.163.0, a local fake model, the settings
and launch arguments TAT writes; the Codex facts on a skill's name, on
who wins and on protection also on 0.174.0. The probes' scripts:
`ai-artifacts/probes/guidance_claude_code/`,
`ai-artifacts/probes/guidance_codex/` and
`ai-artifacts/probes/guidance_rereview/`; their captures, which a
cleaning may take:
`/var/tmp/guidance_cc_probe/`, `/var/tmp/rereview_guidance/cc/runs/`,
`/tmp/claude-1002/-home-qiyuan-Current-MLML/cd350506-5d41-4c88-bf75-6222b8ed2c98/scratchpad/guidance_codex/runs/`
and
`/tmp/claude-1002/-home-qiyuan-Current-MLML/cd350506-5d41-4c88-bf75-6222b8ed2c98/scratchpad/rereview_guidance/codex/runs/`.

**Instructions**

| | Claude Code: `.claude/rules/<name>.md`, no `paths` | Codex: `developer_instructions` in `.codex/config.toml` |
| --- | --- | --- |
| the main conversation | in its first request | in its first request, a developer message |
| subagents | general-purpose, custom, workflow and fork: yes; `Explore` and `Plan`: no | every one |
| after a compaction | read from the file again, whole, in the main conversation and in a subagent | rebuilt, whole, in both |
| size | 120,000 characters arrived whole | 200,000 characters arrived whole |
| an agent rewriting it | the file tools: refused by TAT's guard in every permission mode. The shell: refused in the default and `acceptEdits` modes; in bypass mode it rewrites, replaces and deletes the file, and the changed text loads at the next compaction. With `sandbox.filesystem.denyWrite` naming the agent directory's `.claude`, the shell is refused in bypass mode too. A Codex agent writes `.claude/` | `.codex/` is read-only to Codex's agents. A Claude Code agent writes `.codex/` and `.agents/`: its file tools, which TAT's guard lets through, and its shell |
| against the user's own settings | the user's `CLAUDE.md` files load beside it | it takes the place of `developer_instructions` in the user's `config.toml` and in a `-p` profile; a `-c developer_instructions=…` on the command line takes its place; in every subagent a `subagent_developer_instructions` of the user's `[features.multi_agent_v2]` takes its place, unless the agent directory's file sets that key too; a subagent spawned with an agent role of the user's whose file gives `developer_instructions` has the role's text in its place, a role named `default` doing so to a subagent spawned with no role and no history; the user's `AGENTS.md` loads beside it |

**Skills**

| | Claude Code: `.claude/skills/<name>/SKILL.md` | Codex: `.codex/skills/<name>/SKILL.md` |
| --- | --- | --- |
| what every agent always has | `- <name>: <description>`, in every kind of agent, `Explore` and `Plan` too | `- <name>: <description> (file: <path>)`, in every thread |
| how the body arrives | the model calls the `Skill` tool with the name: whole (60,000 characters) | the model reads the file with its shell: about 10,000 tokens a read, page by page |
| a file beside `SKILL.md` | readable inside the agent directory | readable |
| after a compaction | the list rebuilt; a body that was read kept to its first 5,000 tokens | the list rebuilt; a body that was read dropped |
| the description | cut at 1,536 characters | cut at 1,024 characters |
| the list | 1% of the context window, shared with the client's own skills and the user's | 2%, shared likewise |
| an agent rewriting it | a Claude Code agent: refused in every permission mode, the file tools by TAT's guard, the shell by the client's sandbox; a Codex agent writes it | `.codex/` and `.agents/` are read-only to Codex's agents; a Claude Code agent writes them |

What the clients' own protections leave, an agent of one client writing
the other's files, was measured with TAT's settings of today on Codex
0.163.0 and in TAT's guard. A file so written is in force at the next
launch of the other client: `.codex/agents/default.toml` takes TAT's
instructions from Codex subagents spawned with no role and no history;
`.claude/settings.local.json` overrides `.claude/settings.json`, its
sandbox settings among them. §5's list closes both ways; it was measured
to, with `denyWrite` on Claude Code and the `"read"` entries on Codex,
each with the other client's files present and absent, ordinary writes
in the agent directory still succeeding. `denyWrite` does not reach
Claude Code's file tools; TAT's guard alone refuses them.

Codex, given `"read"` on a name of the agent directory, refuses to start
when a symbolic link stands at the name (`cannot enforce sandbox
read-only path … because it crosses writable symlink`). When nothing
stands there, a shell command leaves an empty regular file of mode 0444
at the name, a mount point Codex does not remove; after one command
under §5's profile in an agent directory without Claude Code's files,
`.claude` and `.mcp.json` are such files. Claude Code's `denyWrite` on an
absent name leaves nothing.

Claude Code reads a rules file's frontmatter thus: when the file opens
with a line `---` and holds another `---` anywhere after it, even inside
a line, what lies between is dropped with no word, and a `paths` in it
keeps the file out of the first request. It ends a skill's frontmatter
the same way: a description holding `---` reaches its agents cut there,
with a parse error in the debug log alone (the code review's probe,
`…/scratchpad/code_review_guidance/`). An empty block, two lines `---`
at the top, is dropped and leaves the rest whole, whatever it opens
with. With or without it, Claude Code trims a rules file's text at both
ends, deletes an HTML comment standing on a line of its own, and adds
the file an `@<path>` outside code names, when that file exists, as a
block of its own. The captures:
`/var/tmp/rules_frontmatter_probe/`; the scripts:
`ai-artifacts/probes/rules_frontmatter/`.

The same `SKILL.md` serves both clients: a frontmatter block with `name`
and `description`, then the body.

**A skill's name**

| | Claude Code | Codex |
| --- | --- | --- |
| listed as | the directory's name; `<directory> (<name>)` when the frontmatter's `name` differs | the frontmatter's `name`; the directory's name when there is none |
| what the model acts on | the `Skill` tool takes either name, in the main conversation and in a subagent | the path in the list |
| characters | letters of either case, digits, `-`, `_`, `.`: listed and invocable; case matters. A blank-like character, `<` or `>` hides a frontmatter `name`, and two spaces in a directory's name leave the skill unloaded, with no word | any; runs of white space collapse to one space |
| length | 65 characters listed and invocable | at most 64; a longer one drops the skill, with no word to the model |
| a user's own skill of the same name | takes the place of the agent directory's, with no notice; so does the agent directory's of a bundled skill's name | listed beside it, unmarked |
| the description | — | an empty, blank or unparsable one drops the skill, with an error on standard error alone |

Both clients read the frontmatter as YAML. Claude Code holds a skill it
serves over MCP to the name pattern `^(?=.{1,64}$)[a-z0-9]+(?:-[a-z0-9]+)*$`,
the name equal to the directory's; Codex's own skill-creator validator
reads the frontmatter with `yaml.safe_load` and checks the same shape.

**Channels this plan does not use**, each for what was measured:

- MCP's `instructions`: on Claude Code cut at 4,096 UTF-16 code units
  unless an environment variable raises it, absent from each subagent's
  first request, and an agent can call TAT's tools without it; on Codex,
  with TAT's direct model tools, the description of the namespace
  `mcp__TAT` (`MCP_INSTRUCTIONS_PLAN.md`, shelved).
- A hook's `additionalContext`: at most about 10,000 characters on either
  client, and gone after a compaction.
- MCP prompts: neither client's model can use them. MCP resources and a
  tool returning the text: the model must think of calling them, and the
  result is gone after a compaction.
- Claude Code's `--append-system-prompt`: no subagent has it.
- Codex's `AGENTS.md` in the agent directory: a user message where
  `developer_instructions` is a developer message, cut at 32 KiB without
  a warning unless `project_doc_max_bytes` is raised, and the agents can
  rewrite it unless the permission profile makes the file read-only
  (`"AGENTS.md" = "read"`, measured). It would leave the user's
  `developer_instructions` in force; the owner accepted that TAT's takes
  its place (D7).

## 3. What a plugin registers

Both are module-level calls of the plugin's package, registered at import
as `TAT_import` is (PLUGIN_SYSTEM §1).

- `TAT_instructions(text)`. `text` is Markdown. A package may call it any
  number of times.
- `TAT_skill(directory)`. `directory` holds the skill as both clients read
  it: `SKILL.md`, and beside it whatever files the body refers to. The
  skill's name is the directory's name, and `SKILL.md`'s frontmatter
  gives the same `name`. The call returns the name, so that a message of
  the plugin names the skill without spelling it a second time. The
  directory is kept as an absolute path.

A conversation's guidance is the framework's own and that of its listed
packages, as its kind table is the framework's `Session` and `Theory`
and its packages' classes (D11): the framework's first, then the
packages' in registration order, each text once, at its first
registration; the skills by name. The framework's own is what the
framework's modules register through the same two calls — what every
agent must know of TAT itself, whatever classes are loaded, such as
`ai-artifacts/SKILL_MEMO.md`'s points; this plan writes none of it. Each
registration is kept with the module that made it, so that a text two
modules register reaches every conversation that lists either, once.

**A message that names a skill** says the name and nothing of how to read
it: each client's own list tells its model that. Its sentence is approved
with the message; this plan adds none.

## 4. What the loader checks

At the call, a `CannotLoadPlugin` naming the module:

- `TAT_instructions`: `text` is a string with something other than white
  space in it;
- `TAT_skill`: the directory exists and holds a file `SKILL.md` in UTF-8;
  the file opens with a frontmatter block — the lines between a first
  line `---` and the next `---` — that holds no `---` inside a line,
  where Claude Code ends the block (§2), and that `yaml.safe_load` reads
  as a mapping; its `name` is a string equal to the directory's name, of the
  pattern `^(?=.{1,64}$)[a-z0-9]+(?:-[a-z0-9]+)*$`; its `description` is a
  string with something other than white space in it; no earlier
  registration holds that name. A decoding or parsing error is refused
  with the parser's message.

These are the checks both clients' own tools hold a skill to, read
strictly (§2): with them neither client lists the skill under another
name or drops it without a word. A frontmatter value a client would
repair, such as an unquoted `x :: 'a`, is refused; quoted, it passes.

Nothing checks how long a text is, the instructions' (D4) or a
description's: what a client cuts is in §2, and PLUGIN_SYSTEM says it.

## 5. Delivery

`configure` writes the guidance with the client's files, at every launch
(CLIENT_HOOKS.md), in three steps:

1. It reads each skill's files (below). A file it cannot read is a
   `TAT_StartupError`, `TAT cannot read <path>: <strerror>`, and nothing
   has been changed.
2. It removes what a launch writes whole — on Claude Code
   `.claude/rules/TAT.md` and `.claude/skills`, on Codex `.codex/skills`
   — and unlinks a symbolic link, dangling or not, standing at any name
   of the files of the agent clients (below). What it cannot remove is
   the `TAT_StartupError` of a file it cannot write, `TAT cannot write
   <path>: <strerror>`.
3. It writes its files.

**One rule for every name.** Every name `configure` writes or removes in
the agent directory is reached through real folders only: whatever is
not a folder on the way is unlinked, never followed, and nothing below it
then remains. At the name itself a removal unlinks a symbolic link or a
file and removes a folder whole, following no link inside it; a write
replaces a symbolic link or a file, and fails on a folder. A link left at
`.claude` or `.codex`, or the empty file Codex leaves at `.claude` (§2),
is thereby unlinked, and nothing outside the agent directory is touched.

**Claude Code**

- `.claude/rules/TAT.md`: an empty frontmatter block, the two lines
  `---`, then the instructions, each as registered, a blank line between
  two, in the order of §3; with no instructions there is none. The empty
  block is what Claude Code reads as the file's frontmatter, so no text
  is taken for it (§2).
- `.claude/skills/`: one directory per skill, under its name; with no
  skills there is none.
- `.claude/settings.json`: `sandbox.filesystem.denyWrite` names each of
  the files of the agent clients (below), by the agent directory's
  canonical path, with or without guidance.

**The files of the agent clients** (D10). One list, `.mcp.json`,
`.claude`, `.codex` and `.agents`, names what of the agent directory
belongs to a client: whichever client a conversation starts, its agents
change none of them, in any permission mode.

- Claude Code's file tools: TAT's guard refuses a write to any of them,
  with `TAT does not allow changing the files of the agent clients.`
- Claude Code's shell: the `denyWrite` entries above.
- Codex's shell and `apply_patch`: TAT's permission profile gives each of
  them `"read"` under `":workspace_roots"`; Codex makes `.codex` and
  `.agents` read-only by itself as well.

The list lives in `guard.py`, which runs on the standard library alone,
and the server classes read it from there. The rest of the agent
directory stays writable.

**Codex**

- `.codex/config.toml`: `developer_instructions`, the same joined text as
  one TOML string, and the same string again as
  `subagent_developer_instructions` under `[features.multi_agent_v2]`, so
  that a user's value of that key does not take the instructions from the
  subagents (§2). With no instructions both keys are absent. The table
  `[features.multi_agent_v2]` with `enabled = true` is written always,
  with instructions or without, in place of today's `multi_agent_v2 =
  true` under `[features]`; `code_mode_only_strict_3p_tools = false` and
  the table `[features.code_mode]` stay as they are.
- `.codex/skills/`: as on Claude Code.

**The skills' files.** Each regular file of a skill's registered
directory, links followed, is read as bytes at the launch and written
under `<skills directory>/<name>/<its path in the skill>` in
`configure`'s one loop, with mode 0666, or 0777 for a source file its
owner may execute, the umask applied. A skill of a plugin no longer
loaded is gone at the next launch, and so is anything a user or an agent
put in the skills directory. A user's own skills stay where the client
reads them besides: `~/.claude/skills` on Claude Code; `~/.agents/skills`,
`$CODEX_HOME/skills` and the `.agents/skills` of a repository enclosing
the agent directory on Codex.

The launch arguments do not change.

## 6. What the agents do not get

- On Claude Code, `Explore` and `Plan` have the list of skills and not the
  instructions (D6).
- On Codex, when there are instructions, the
  `developer_instructions` and the `subagent_developer_instructions` of
  the user's own configuration are not in force in a TAT conversation
  (D7); with none, they are. The user's `~/.codex/AGENTS.md` is in force
  either way. A user who starts Codex with `-c developer_instructions=…`
  has that text in place of the plugins' instructions.
- On Codex, a subagent spawned with an agent role of the user's whose
  file gives `developer_instructions` has the role's text in place of the
  instructions; a role named `default` does so to a subagent spawned with
  no role and no history (C11).
- A skill's body after a compaction: the agent reads it again; on Claude
  Code its first 5,000 tokens are still there.
- A skill whose name a skill of the user's own bears: on Claude Code the
  user's is the one listed and read; on Codex both are listed. On Claude
  Code a TAT skill of a bundled skill's name, such as `simplify`,
  replaces the bundled one. A plugin names its skills so that neither
  happens.
- An agent can still add text of its own beside the instructions, in
  files §5's list does not name: the agent directory's `CLAUDE.md` on
  Claude Code and `AGENTS.md` on Codex.

## 7. Code

`isabelle_theory_agent/plugin.py`:

- two registries beside `imports`, swept by `load` the same way, each
  entry kept with its registering module: `instructions`, a list of
  (module, text), and `skills`, a list of (module, name, directory);
  `imports` becomes a list of (module, theory) the same way, so that a
  theory two modules declare reaches a conversation listing either (today
  the later module alone keeps it, `plugin.py:130`);
- `load` selects each text and each theory once, in the order of its
  first registration, the framework's first: `dict.fromkeys` over the
  selected entries, at the one place that reads the three registries;
- `TAT_instructions(text) -> None` and `TAT_skill(directory) -> str`,
  with §4's checks, the frontmatter read by `yaml.safe_load`;
- a frozen dataclass `Guidance` — `instructions: tuple[str, ...]`,
  `skills: Mapping[str, Path]` — and `Loaded.guidance`: the registrations
  of the modules `FRAMEWORK_GUIDANCE_MODULES` names, which `load` imports
  before the packages as it registers the framework's classes first and
  selects with `_module_in` as it selects the packages', then the
  packages'. The tuple names a module of `isabelle_theory_agent` once the
  first text of the framework's own is approved; until then it is empty,
  and the tests give it a stand-in.

`isabelle_theory_agent/compile.py`: `_create(path, content, mode=0o666)`
takes `str` or `bytes`; its calls in `compile` (`compile.py:278`, `:287`)
and in `test_compile.py:561`, `:568` stay as they are.

`isabelle_theory_agent/mcp_server.py`:

- `TAT_Server.configure(working_directory, guidance)`, in §5's three
  steps: the skills' files read as bytes, a read's `OSError` the
  `TAT_StartupError` of §5; the class's names removed (`.claude/rules/TAT.md`
  and `.claude/skills`; `.codex/skills`) and a link at each name of
  `guard.py`'s list unlinked; then its one table of files — the client's
  files, the two scripts and the skills' files under the class's skills
  directory, each with its content and the mode `_create` opens it with —
  each write's `OSError` the `TAT_StartupError` it is today; the
  `configured` log record lists the skills' files in its list of files,
  so `log.py` and LOGGING.md stay as they are;
- the walk of `_replaced` (`mcp_server.py:149-154`) becomes one helper
  that `_replaced` and the removal share, so that §5's one rule has one
  implementation: it unlinks whatever is not a folder on the way; a
  write then makes the folders it lacks, a removal stops at the first
  absent folder;
- `_client_files(working_directory, instructions)` takes the joined text
  and still returns `dict[str, str]`: `Claude_Code_Server` adds
  `.claude/rules/TAT.md` when there are instructions, and the `denyWrite`
  entries; `Codex_Server` the two keys, `developer_instructions` before
  the first table of `config.toml`, each written by `toml_string`, which
  escapes a line break;
- `Claude_Code_Server.measured_version` becomes `"2.1.336"` (C10);
- the `denyWrite` entries and the profile's `"read"` entries from
  `guard.py`'s list.

`isabelle_theory_agent/guard.py`: the list of the files of the agent
clients, the one rule refusing a write to any of them, and the new
sentence as `CLIENTS_FILES`.

`isabelle_theory_agent/toplevel.py:159`: `server.configure(...,
loaded.guidance)`. A compile registers the same calls and uses none.

`pyproject.toml`: PyYAML (`>=6.0.3`) among the package's dependencies.
When the framework registers its first skill, the package data
(`"isabelle_theory_agent" = ["tools/*.jsonc"]` today) names the skill's
files, or an installed TAT refuses every conversation at `TAT_skill`'s
check that the directory exists.

## 8. Documents

- `docs/PLUGIN_SYSTEM.md` §1: the two registrations, beside compile hooks
  and imports, each kept with its module, each text and theory selected
  once, and the framework's own, selected for every conversation; what a
  client cuts (§2's numbers that an author must know); what Claude Code
  does to an instruction text (§2: trimmed, an HTML comment on a line of
  its own deleted, an `@<path>` naming an existing file adding it); that
  a skill's frontmatter is strict YAML, so a value holding `: ` or
  opening with an indicator character is quoted; that a skill is not
  named like a user's
  or a bundled skill (§6); §5: §4's checks; §6: where, PyYAML among the
  dependencies, and a skill's directory shipped as package data.
- `docs/CLIENT_HOOKS.md`: the status paragraph's floor, Claude Code
  2.1.336 (C10); the introduction's list of what `configure` writes;
  §2: the settings block with `denyWrite`, the file and the directory,
  who has the instructions and the skills and when; §3: the same for
  Codex, the two keys and the table form of `multi_agent_v2`; §5: the
  files of the agent clients and the one list, `denyWrite` beside the
  other sandbox settings and the profile's `"read"` entries, as what
  keeps every agent of either client from them, the instructions among
  them; the links unlinked at the list's names; the guard's rule and its
  sentence, which `test_scripts.py` reads from the fenced block there,
  and the explanation after it (`CLIENT_HOOKS.md:429`); this plan's §6 in
  the list `Accepted as they are` (`CLIENT_HOOKS.md:481`); the sentence on
  what the sandboxes leave behind (`CLIENT_HOOKS.md:540-542`) made whole:
  Codex also an `.aws/`, and an empty read-only file at `.claude` and at
  `.mcp.json` when either is absent as a command runs (§2); Claude Code
  its mount points also inside a `.git/` that Codex left in the agent
  directory itself.
- `docs/CONSTRUCT_INTERACTION.md` §8: `configure(working_directory,
  guidance)` with the guidance among what it writes; the Claude Code
  version TAT requires (C10); at `CONSTRUCT_INTERACTION.md:996`, "told to
  by a skill of its own" becomes "told to by the framework's own guidance
  (PLUGIN_SYSTEM §1)".
- `docs/MODULE_STRUCTURE.md` §4.4 (`Loaded.guidance`, the registries kept
  by module, each value selected once) and §4.6 (`configure` and its
  three steps, the one rule for every name; item 3, §5's sentence for a
  skill's file that cannot be read; the paragraph on encoders: the JSON
  and TOML files and the hooks' commands are encoded,
  `.claude/rules/TAT.md` holds the empty frontmatter block and the
  registered texts as given, joined by a blank line, and the skills and
  the two scripts are copies).
- `docs/ARCHITECTURE.md` §1, the agent directory's entry: the guidance
  among what `configure` writes.
- `ai-artifacts/AGENT_CLIENTS_MEASURED.md`: the measurements of §2, the
  re-review's among them, with the probes' place.
- `ai-artifacts/SKILL_MEMO.md`: guidance wherever it says SKILL files,
  in its title, its opening and its sections; the opening names the
  interface; the candidate on refused writes names the four files of
  D10; the owner's quotation kept word for word.

## 9. Tests

`test/test_plugin.py`:

- both registrations: the order, the framework's own first and in every
  conversation, a registration of a submodule of the stand-in counted, a
  package's own guidance selected and another's left out, the sweep
  after a failed import, `TAT_skill`'s return value, a relative directory
  kept absolute;
- each once: one text, and one import, registered by two modules arrive
  once in a conversation that lists both, and in one that lists either;
  one module registering one import twice gives it once;
- each refusal of §4: text that is no string, empty or blank; a directory
  that is absent, a file, without `SKILL.md`; `SKILL.md` not UTF-8, or
  opening with a byte-order mark; no frontmatter, one holding `---`
  inside a line, one that does not parse, one that is no mapping; no `name`, a `name` other than the
  directory's, a name outside the pattern; no `description`, an empty or
  blank one, one opening with `*` or `#`, a double-quoted one holding
  `\<`; one name registered twice, by two modules and by one;
- accepted: a quoted `name`, a folded or next-line `description`, CRLF
  line ends;
- `test_theorem.py:59` and `test_plugin.py:1483-1485`, which treat
  `plugin.imports` as a dict, follow the list.

`test/test_mcp_server.py`, for each server class, through `configure` on
a temporary directory:

- instructions of two packages with a quote, a backslash, a line break
  and a non-ASCII character: `.claude/rules/TAT.md` holds the joined text;
  `tomllib` reads `developer_instructions` back as the same text and the
  rest of `config.toml` as before;
- no instructions: no `.claude/rules/TAT.md`, one left by an earlier
  launch removed; neither key in `config.toml`;
- `subagent_developer_instructions` reads back as the same text, and
  `features.multi_agent_v2.enabled` as true, with instructions and
  without; on a working directory reached through a symbolic link,
  `sandbox.filesystem.denyWrite` holds each of the four files of the
  agent clients by the canonical agent directory's path, and the profile
  gives each `"read"`;
- skills: each directory written with its files; a skill of an earlier
  launch gone; a symbolic link, and a regular file, at the skills
  directory replaced, a link's target untouched; no skills, no
  directory; a skill whose source directories are mode 0555 and files
  0444, configured twice, the second time succeeding and the copies
  writable by their owner; an executable script executable in the copy;
  a skill's file that cannot be read refused with §5's sentence, nothing
  in the agent directory changed;
- the one rule, in the test of what an agent left
  (`test_mcp_server.py:949`): the link targets hold what a wrong walk
  would delete — `users/.claude` a `skills/<name>/SKILL.md` and a
  `rules/TAT.md`, `users/.codex` a `skills/<name>/SKILL.md`; a link at
  `.claude` on Claude_Code_Server and at `.codex` on Codex_Server, each
  configured with skills and without, with instructions and without;
  the targets untouched, and `.claude` and `.codex` real folders after
  their class's launch;
- an empty regular file of mode 0444 at `.claude`, as Codex leaves it,
  on Claude_Code_Server with skills and without: `configure` succeeds;
- a symbolic link at each of the four names, a dangling one among them,
  for each server class: unlinked, its target untouched;
- `test/test_scripts.py`: the guard refuses a write to each of the four,
  and to a path under each directory, with the new sentence, and allows
  one elsewhere in the agent directory;
- every existing call of `configure` (`test_hooks.py:248`, `:529`,
  `:1025`, `:1288`, `:1380`, `:1423`; `test_mcp_server.py:911`, `:944`)
  passes `Guidance()`; the `configured` record, asserted at
  `test_mcp_server.py:940` and `test_toplevel.py:84`, lists the skills'
  files in a test that has skills; the version floor's test
  (`test_hooks.py:344-350`) follows C10.

Measured after implementing, not committed: the real server classes and a
fake model on both clients — the instructions and the list of skills in
the first request of the main conversation and of a general-purpose
subagent, and after a compaction; a skill's body read; on each client, a
write by its agents — shell, file tool or `apply_patch`, main
conversation and subagent, Claude Code in bypass mode — to each of the
four files of the agent clients refused, the other client's directory
existing or not yet, while an ordinary write elsewhere in the agent
directory succeeds; on Claude Code a launch in an agent directory holding
a `.git` works; a Claude Code launch with skills after a Codex
conversation in a fresh working directory; a Codex launch with a
symbolic link left at `.claude` and at `.mcp.json` starting; what each
sandbox leaves behind, for CLIENT_HOOKS §5; on Claude Code, a text
opening with a line `---` arriving whole; on Codex, under the table form
of `multi_agent_v2`, a subagent started and stopped as today
(`collaborationinterrupt_agent`, CLIENT_HOOKS.md §3).

## 10. Choices this plan makes

- C1. On Claude Code one file, `.claude/rules/TAT.md`, not
  `.claude/CLAUDE.md` and not a file per plugin: a name of TAT's own,
  which neither the client's memory commands nor a user writes, and one
  file leaves none of an earlier launch behind. The name is agent-visible:
  Claude Code puts the line `Contents of <agent directory>/.claude/rules/TAT.md
  (project instructions, checked into the codebase):` before the text for
  every agent that has it, as it does for a `CLAUDE.md`; the owner
  approved it (D12).
- C2. The skills directory is written whole (§5). The other way, a record
  of which directories TAT wrote, keeps a user's hand-placed skills at
  the price of a file to maintain; both clients read a user's skills
  from the user's own directory as well.
- C3. A skill is registered as a directory in the clients' common format
  and written as it is, so its author writes and tries it with the
  clients' own tools; TAT reads its frontmatter's `name` and
  `description` alone.
- C4. `TAT_skill` returns the name (§3).
- C5. The guidance is an argument of `configure`, which writes the files;
  the constructor stays as it is.
- C6. MCP's `instructions` stays unsent (§2).
- C7. On Claude Code the `denyWrite` entries (§5): the shell can change
  the instructions in bypass mode (§2), and this is the one setting that
  closes it for every shell
  command. A deny rule `Edit(//<agent directory>/.claude/**)` was measured
  to hold as well; the file tools are TAT's guard's already.
- C8. On Codex the text is written under both keys (§5), which goes with
  D7: the user's `subagent_developer_instructions` does not take the
  instructions away from the subagents.
- C9. A skill's frontmatter is held to the format both clients' own tools
  hold it to, read strictly (§4), rather than to what each client
  happens to repair.
- C10. `Claude_Code_Server.measured_version` rises to 2.1.336, the
  version every Claude Code fact of §2 was measured on, as
  CONSTRUCT_INTERACTION §8 raises it with every round of measurement;
  Claude Code 2.1.316 to 2.1.335 is then refused.
- C11. A Codex user's agent role that replaces the instructions in its
  subagents (§6) is accepted, as D7 is: no setting adds to a role's text,
  and shadowing the user's roles from the agent directory's file would
  replace them whole.

## 11. Not measured

- Claude Code's auto permission mode: it does not run against a fake
  model. `denyWrite` is the sandbox's, which does not depend on the mode.
- Whether the read-only entry for `AGENTS.md` holds in a Codex subagent,
  and its shell part on 0.174.0; this plan does not use it.
- A skill's name in Claude Code's interactive mode: measured under `-p`.

## 12. Not in this plan

- Any guidance text: each is its plugin's, and for the plugin TAT ships,
  wording the owner approves.
- A refusal sentence that names a skill (§3).
- Guidance for `Explore` and `Plan` (D6).
