# Plan: the files of the agent clients exist before the client starts

Rev 2, 2026-12-13 (UTC), the session "TAT framework". The owner, 2026-12-13:
「可以，这个主要是实现上的，我全部交给你自决，但必须过评审」. Rev 1 went
through a two-turn review; rev 2 makes its judge's fixes, all the
author's, and needs no re-review. Implemented 2026-12-13 and
code-reviewed, its three small fixes made.

## 0. The problem

- TAT's Codex permission profile marks each file of the agent clients
  (`guard.CLIENT_FILE_NAMES`: `.mcp.json`, `.claude`, `.codex`,
  `.agents`) `"read"` under `":workspace_roots"`, so that no agent
  changes them (CLIENT_HOOKS.md §5).
- In a working directory where only Codex has run, `.claude` and
  `.mcp.json` are missing. For a missing `"read"` path, Codex's Linux
  sandbox puts an empty file on the host at the path for the length of
  one sandboxed launch, then deletes it. A second launch starting
  meanwhile takes that file for a real one and binds it; when the first
  launch deletes it, the second's bwrap fails ("Can't find source path").
  Codex handles this only for the names it protects itself (`.git`,
  `.agents`, `.codex`, `.aws`), so `.claude` and `.mcp.json` trigger it.
- Measured on 0.174.0 and 0.175.0 with fake models: concurrent shell
  commands fail (4 to 16 of 24 per batch). Since 0.175.0 the lookup of
  AGENTS.md goes through the same sandbox and a failure is fatal, so a
  subagent spawn overlapping other launches fails (3 of 8), and so does
  about one main-session start in 30.
- TOOL_OUTPUT_LIMITS_PLAN raises TAT's Codex floor to 0.175.0, so every
  Codex user would meet it.

## 1. The change

- One rule, for both clients, in the shared `TAT_Server.configure`:
  every name of `CLIENT_FILE_NAMES` stands in the agent directory as
  itself. After the writes, for each name: a symbolic link there is
  unlinked, never followed, and a name then missing is made — `.mcp.json`
  an empty file (`_create`, exclusive), every other name an empty folder
  (`mkdir`). A name that exists, as anything but a link, is left as it
  is: the exclusive create and `mkdir` raise `FileExistsError`, which
  means "leave it". Each name inside `_writing`, so a failure is the
  `TAT_StartupError` `TAT cannot write <path>: <strerror>`.
- This loop takes the place of the one that unlinks a link at these
  names before the writes: the writes need it not, since `_reached` and
  `_replaced` already unlink a link at a name they write through.
- `guard.py` says which names are folders where the list is defined:
  `CLIENT_FOLDER_NAMES = (".claude", ".codex", ".agents")` and
  `CLIENT_FILE_NAMES = (".mcp.json", *CLIENT_FOLDER_NAMES)`, the tuple
  unchanged.
- What is made: on Codex `.claude/`, `.agents/` and an empty
  `.mcp.json`; on Claude Code `.codex/` and `.agents/`. Claude Code with
  all four names present is measured: its protection holds and a launch
  after a Codex conversation works (AGENT_CLIENTS_MEASURED.md, "Both
  clients: guidance channels", its part "Protection").
- The names made are not listed in the `configured` record's `files`:
  that list is what TAT wrote, and these hold nothing of TAT's.

## 2. Measured (fake models; Codex 0.175.0, and 0.174.0 where noted)

- With `.claude/` and an empty `.mcp.json` made: 72 concurrent shell
  commands, concurrent `apply_patch` calls and 20 starts, all succeeded;
  both threads still could not change `.claude`, `.mcp.json`, `.codex`
  or `.agents`.
- With `.agents/` made as well: 72 concurrent commands, three spawn races,
  concurrent patches, and 0.174.0, all succeeded; protection the same.
- `"deny"` instead of `"read"` on the two names still raced (3 of 84) and
  left empty files on the host; entries only for existing paths, or deny
  globs, lost the protection while the paths were missing.

## 3. Documents

- CLIENT_HOOKS.md §5, beside the sentence on unlinking a link at a name
  of the list: `configure` also makes each name still missing — an empty
  `.mcp.json`, an empty folder for the others — because Codex's sandbox
  races between concurrent commands on a `"read"` entry naming a missing
  path.
- MODULE_STRUCTURE.md §4.6, `configure`'s steps, in the code's order:
  the link at a name of the list is unlinked, and a missing name made,
  after the writes.
- AGENT_CLIENTS_MEASURED.md: a section on the race and the measurements
  above.

## 4. Tests (`test/test_mcp_server.py`)

- `test_configure_reaches_every_name_through_real_folders_only`, its last
  loop: after either client's launch all four names stand and none is a
  link, `.mcp.json` a file and the others folders; the user's files
  unchanged in number and content.
- `test_configure_writes_codexs_files` and
  `test_configure_writes_claude_codes_files_and_the_scripts`: each name
  the client does not write is empty.
- New: names that exist are left as they are — a `.mcp.json` with
  content, a `.claude` folder with a file in it, a `.claude` that is a
  plain file.
- New: a name that cannot be made, once the writes have succeeded, is
  the `TAT_StartupError` naming its path.

## 5. Not measured

The TUI's approval prompt; macOS; hosts other than this one (Ubuntu,
bubblewrap 0.9.0); real models.
