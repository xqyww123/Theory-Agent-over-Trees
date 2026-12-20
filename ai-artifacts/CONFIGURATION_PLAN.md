# Plan: TAT's configuration

Rev 2, 2026-12-14 (UTC), the session "TAT framework". Rev 1 went through
a two-turn review; rev 2 makes its judge's fixes, all the author's, and
needs no re-review. The owner's questions are answered (§3).
Implemented 2026-12-14 and code-reviewed, the review's fixes made.
The Isabelle2026 port is in main. Still to check: the later Scala and
ML integration, the build and the Isabelle-backed tests of this change
alone. The owner authorised local builds and tests. Commit and push
once it compiles, every new file approved (the owner, 2026-12-15:
「等编译通过再提交并推送。批准全部新文件」). The bad value's sentence for the two
switches, ``TAT requires TAT_READ_EXPERIENCE to be true or false, but it
is yes``: 「提示语按你建议来」.

## 0. What is asked

- TAT's behaviour is set by Isabelle environment variables named `TAT_…`,
  its parameters, listed in one document; the start refuses a `TAT_` name
  it does not know and a value that is not valid. The owner, 2026-12-13
  12:12 UTC, to that question: 「配置这一条这样定可以」 (quoted in
  `contrib/Semantic_Embedding/ai-artifacts/FORMALIZATION_EXPERIENCE_PLAN.md`
  §1 item 11, which also says the mechanism and the document are this
  session's).
- A plugin reads the values: in its tool's schema function and body
  (`Tool_Call.configuration`, QUERY_FRAMEWORK_PLAN §2.1), and through a
  predicate that decides whether one of its registrations is offered
  (QUERY_FRAMEWORK_PLAN §2.8, designed here in §2.5).
- The two experience switches of FORMALIZATION_EXPERIENCE_PLAN §7.5,
  `TAT_READ_EXPERIENCE` and `TAT_WRITE_EXPERIENCE`, each `true` or
  `false`, unset meaning `true`, with the refusal ``TAT_READ_EXPERIENCE
  = false requires TAT_WRITE_EXPERIENCE = false: saving an experience
  shows the stored ones that overlap with it.`` (the owner, 2026-12-14
  10:19:37 UTC, 「都可以」, relayed by "formalization experience"), reach
  the agents' tools and every AoA run TAT's construction
  jobs start, as AoA's `AoA_enable_read_memory` and
  `AoA_enable_write_memory`. That plan's §8 item 2 asks this session for
  the mechanism, the document, the two parameters, their refusal and the
  hand-off to AoA.

## 1. What exists

- One parameter, `TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS`. The Isabelle
  side reads it in `TAT_Framework.start'` (`getenv`) and sends its text
  in `launch_TAT`'s argument; `toplevel.served` parses it first, before
  the lock (`_max_concurrent_construction_jobs`: empty, no bound; else a
  positive integer, or a `TAT_StartupError`), so a refused start touches
  nothing (`test_toplevel`); `Conversation.max_concurrent_construction_jobs`
  holds it. Documented in CONSTRUCT_INTERACTION §3.2, MODULE_STRUCTURE
  §2.6 and §4.6, EXCEPTIONS §1.
- `TAT_HOME` is set by TAT's own component settings (`etc/settings`,
  `TAT_HOME="$COMPONENT"`), as every Isabelle component sets its home.
  CLUSTER_PLAN_2, approved and not implemented, adds `TAT_CLUSTER`, a
  user's setting, and `TAT_LAUNCH` and `TAT_WORKER_PLACE`, which TAT sets
  for its own processes.
- The environment the Isabelle process sees is the launcher's whole
  environment with Isabelle's settings (`ml_process.scala`), the one the
  agent client inherits too. The RPC host, where TAT's Python side runs,
  may be a process started apart from Isabelle (`RPC_Host`), so only the
  Isabelle side sees that environment. Poly/ML lists it,
  `Posix.ProcEnv.environ`.
- The test suite's fake agent client takes its instructions from
  `TAT_FAKE_ACT`, `TAT_FAKE_REPORT` and `TAT_FAKE_MARKER`, which the
  launcher's real-Isabelle tests put in that environment.
- AoA's two switches are Config options, true by default, read from the
  context of the AoA call. TAT calls AoA in one ML function,
  `TAT_Proof_Obligation.construction`, reached by two callbacks:
  `TAT.Proof_Obligation.construct`, whose setup comes from Python
  (`Proof_Job._construct`, used by `Proof_Job` and `Define`), and
  `TAT.Inductive.construct`, which builds its setup in ML
  (`TAT_Inductive.ML`).
- Registrations — `@TAT_tool`, `TAT_instructions`, `TAT_skill` — are
  module-level calls made at import, into process-wide registries;
  `plugin.load(python_packages)` selects them per conversation.

## 2. Design

### 2.1 The document

- `docs/CONFIGURATION.md` (§3): one table, a row per parameter — its
  name, its values, what unset means, what it governs, who reads it —;
  the refusals of §2.3; beside the table, the environment variables TAT
  passes over (§2.2). It says that every `TAT_` name in the environment
  TAT starts in is TAT's: the agent client inherits that environment, so
  a variable meant for the client must not begin with `TAT_`.
- A test compares the table's names with the `Configuration`'s, both
  ways, and the passed-over sentence with `PASSED_OVER`; the other
  columns are prose.

### 2.2 Reading

- Every parameter, a plugin's included, is a field of one frozen
  dataclass, `configuration.Configuration`: the field's default is the
  value when unset; its metadata holds its parser, a text to a value or
  the refusal's sentence. The environment variable's name is `TAT_` and
  the field's name in upper case. The check and the document test both
  iterate over `dataclasses.fields(Configuration)`.
- `configuration.PASSED_OVER`, the `TAT_` names TAT sets itself and
  passes over: `TAT_HOME` (§3). The rule: a name TAT sets for its own
  processes is listed there; the cluster plan's `TAT_LAUNCH` and
  `TAT_WORKER_PLACE` will be, and its `TAT_CLUSTER` will be a field.
- `configuration.COMBINATIONS`: the checks over several parameters,
  each a function from a `Configuration` to a refusal sentence or None,
  run once every value has parsed.
- The Isabelle side, in `start'` and in `compile`, collects every
  variable of its environment whose name begins with `TAT_`, as
  `(name, value)` pairs, and sends the list in the command's argument in
  place of the bound's text. It interprets nothing.
- `toplevel.conversation` takes the pairs and reads them first, before
  `_held`, so a refused start touches nothing, as the bound's check does
  today. An empty value counts as unset. The result is held by
  `Conversation.configuration`, which replaces
  `Conversation.max_concurrent_construction_jobs`. `launch_TAT` and
  `compile_TAT` both pass their pairs through: a compile reads the
  configuration too, since the first layer it shares with the start
  reads it and `plugin.load` takes it (§3).

### 2.3 The refusals

One `TAT_StartupError`, every fault on a line of its own — the unknown
names, the bad values, then the combinations — so one start shows them
all; the launcher prints it as today.

- The unknown names, one line, the plural computed (§3): ``TAT does not
  know the environment variable TAT_X.``; ``TAT does not know the
  environment variables TAT_X and TAT_Y.``
- A bad value: the parameter's own sentence; the bound's stays as it is,
  `TAT requires TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS to be a positive
  integer, but it is <text>`.
- A combination: its own sentence (the experience switches': §0).

### 2.4 Who reads the values

- The framework: `Forest`'s bound on the construction jobs, from
  `configuration`.
- A plugin, through the `Conversation` it reaches
  (`node.forest().conversation`, `Tool_Call.conversation`): its schema
  function, its tool's body (`Tool_Call.configuration` is
  `conversation.configuration`), a construction job. A registration's
  predicate is given the `Configuration` by `load` (§2.5).
- The Isabelle side reads no value itself; what its code needs travels
  in a callback's arguments. The experience switches reach AoA so:
  `TAT_Proof_Obligation.construction` and `construct_each` take a
  required argument, the pair `(read, write)`, apart from the goal's
  setup — the setup is one goal's, the switches the conversation's — and
  put an option only when its switch is off (`if read then I else
  Config.put AoA_enable_read_memory false`, the same for write), as
  `declared` puts `AoA_auto_split`, so a theory's own declaration still
  holds. Both callbacks, `TAT.Proof_Obligation.construct` and
  `TAT.Inductive.construct`, unpack the pair from their arguments, so
  the ML type checker makes every path supply it. On the Python side one
  helper in `std/common.py` turns `node.forest().conversation.configuration`
  into the pair, and `Proof_Job._construct` and the inductive job's
  `_run` both send it. This session makes the change.
- This session adds the two switches' fields, their rows, their
  combination check with its sentence (§0), and their tests. Their
  guidance is "formalization experience"'s, two registrations with
  `when` (§2.5): the heading with the first paragraph when reading is
  on, the second paragraph when writing is on.

### 2.5 A registration offered by the configuration

- `@TAT_tool`, `TAT_instructions` and `TAT_skill` take an optional
  keyword, `when: Callable[[Configuration], bool]`.
  `plugin.load(python_packages, configuration)` keeps a registration
  when it has no `when` or its `when` is true, at every load, never at
  import: the registries are process-wide, and one RPC host can serve
  conversations started in different environments.
- A guidance paragraph that depends on a switch is a registration of
  its own; the client joins the texts with a blank line, so the agent
  reads the same text.

## 3. Decided by the owner

Decided, the owner, 2026-12-14:

- The document is `docs/CONFIGURATION.md`: 「单独一份
  docs/CONFIGURATION.md 是必须的」. The values are set in Isabelle's
  settings — the user's `$ISABELLE_HOME_USER/etc/settings`, or the
  shell's environment —, which Isabelle loads at every start; TAT reads
  no settings file itself.
- `TAT_HOME` passed over (§2.2): 「实现上的事交给你自决」.
- The unknown name's sentence is the first sentence alone, its plural
  computed: ``TAT does not know the environment variable TAT_X.``,
  ``TAT does not know the environment variables TAT_X and TAT_Y.``
  (「按你建议来。但只有 "TAT does not know the environment variable
  TAT_X." 这一句也够了」).
- A compile, too, refuses an unknown name or a bad value (「按你建议来」).
- TAT's own `etc/settings`, which ships with the component, also lists
  every parameter as a commented-out line under a one-line comment, a
  header pointing to `docs/CONFIGURATION.md` (「按你建议来」), as put to
  the owner:

  ```
  # TAT's parameters (docs/CONFIGURATION.md); copy a line into your own
  # $ISABELLE_HOME_USER/etc/settings to set it.
  # The bound on the construction jobs running at once: a positive integer; unset, no bound.
  #TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS=4
  # Whether agents and AoA runs read stored experiences: true or false; unset, true.
  #TAT_READ_EXPERIENCE=true
  # Whether agents and AoA runs save experiences: true or false; unset, true.
  #TAT_WRITE_EXPERIENCE=true
  ```

  A user copies the lines they want into their own settings; nothing
  writes into the user's settings (the packaging rules forbid a
  post-link that writes outside the environment, isabelle-packaging-ci
  `PACKAGING_DESIGN.md` §9). The document test checks these names too.

## 4. Documents and tests

- New `docs/CONFIGURATION.md`. CONSTRUCT_INTERACTION §3.2,
  MODULE_STRUCTURE §2.6 and §4.6, EXCEPTIONS §1, and the sentences
  saying a compile has no bound (`model.py`'s `Conversation`,
  `toplevel.conversation`, CONSTRUCT_INTERACTION §3.2, MODULE_STRUCTURE):
  the bound read through the configuration. PLUGIN_SYSTEM: a plugin
  reads `conversation.configuration`; the `when` keyword.
  QUERY_FRAMEWORK_PLAN §2.8 points to §2.5.
- The fake agent client's variables renamed outside the prefix —
  `FAKE_CLIENT_ACT`, `FAKE_CLIENT_REPORT`, `FAKE_CLIENT_MARKER` — in
  `fake_agent_client.py` and every reader.
- Tests: the fields against the document and `etc/settings`; an
  unknown name, a bad value, a combination, several faults at once (one
  refusal, every line, an unknown name not hiding a combination), a
  refused conversation and compile leaving the directory empty;
  `TAT_HOME` passed over; an empty value as unset; the bound as today
  through the configuration; the Isabelle side's list, the harness's
  `launch_TAT` finding the bound among the pairs; a stand-in package's
  text and skill with `when`, present or absent by the configuration,
  through `load` and through a conversation's start; both construction
  jobs sending `(read, write)` as configured, `(True, False)` among
  them; the two Isabelle-backed scripted AoA cases recording AoA's
  memory flags, saving off in one and both off in the other.
  `@TAT_tool`'s `when` and `Tool_Call.configuration`, with their tests,
  come with QUERY_FRAMEWORK_PLAN's implementation (its §5).
- Told: "formalization experience" (this session takes on §2.4's last
  two items), the cluster session (`PASSED_OVER` and `TAT_CLUSTER`).
