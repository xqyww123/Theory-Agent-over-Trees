# The plugin system

Status: design, approved 2026-09-04; §2, §3 and §5 revised 2026-10-12
with the node-class rounds (ai-artifacts/review/NODE_CLASS_RULINGS.md):
the construct checked against its construct schema, the agreement
check at every depth, the grammar without `Any`; §2 and §5 revised
2026-10-25 with the prose translator (COMPILATION.md §3): prose, and the
theory's `print_name` translating the formal comments in Isabelle text.

A node class is a plugin: an Isabelle theory carrying its evaluator, and a
Python package carrying everything else (ARCHITECTURE §6). This document is
the Python side of loading one — how a class registers, what the loader
checks, and how the loaded classes together complete the `edit` tool's
schema (TOOL_SCHEMAS.md §1). The ML side of registration is
MODULE_STRUCTURE §2.5; the conversation start that collects the packages,
§2.6.

**What TAT trusts.** A plugin is trusted code: its node classes, the
per-tree objects its emission makes, its compile callbacks and the
theories its package names run with the framework's own authority, and TAT does not defend itself against them.
What the loader checks (§5) turns a mistake into an early refusal that
names it, where that is cheap; a mistake it does not check for surfaces
where it happens, as the plugin's bug (EXCEPTIONS.md §1) — a class that
leaves an abstract method unimplemented, for one, fails at its first
instantiation. The same trust goes to whoever runs the `isabelle` tools
(MODULE_STRUCTURE §5) and to the Isabelle installation. TAT does not
trust the agent, whose every input is checked (MCP_SPECIFICATION §2,
EXCEPTIONS.md §3), nor the working directory as it finds it, which is
TAT's alone (COMPILATION.md §2): a change made there from outside is
refused, never repaired.

## 1. Loading

The Python side of a plugin is a package, named by the module strings the
plugin's theory registers as `python_packages`. The ML side collects and
deduplicates them when the major starts, or a compile, and hands the list to
the Python side (MODULE_STRUCTURE §2.6);
`plugin.load` imports each with `importlib.import_module`. Importing is
what registers: a node class is defined at module top level under
`@TAT_node`, and the decorator runs as the class statement executes. The
two framework classes, `Session` and `Theory` (`model.py`), are registered
by `load` itself, first, through the same `TAT_node`. Registration has no
other path. What a class registers into is a process-wide registry, which
holds a class exactly while the module defining it is in `sys.modules` —
the framework's two classes from the first `load`, a plugin's from the
import of its package; what `load` returns is
this conversation's kind table — those two plus the classes of the listed
packages, a class belonging to the package whose module defines it, a
module under the package counting — and the assembled `edit` schema, so a
second conversation in the same process reads the registry rather than
registering again (MODULE_STRUCTURE §4.4).

What a plugin writes beside a tree's file, it writes through a per-tree
object of its own, `out.data(cls)` of the tree's `Tree_Output`, whose
`emit_auxiliary(folder)` the compile awaits after the tree's file is
written (COMPILATION.md §3); what that needs of Isabelle it asks through
the compile callbacks its theory registers with
`TAT_Framework.register_compile_callback` (MODULE_STRUCTURE §2.5), the
only callbacks a compile's command carries besides the framework's
(COMPILATION.md §5). `Isabelle_Std` writes each tree's proof store so
(node_classes/COMMON.md §3).

A plugin's package may also declare imports: theories that the forest's
theories import besides what the agent wrote — `Isabelle_Std`'s declares
`TAT_Std.TAT_Std`, the one theory of TAT's session `TAT_Std`, which
imports `Minilang_AoA.Minilang_AoA`, through which the `stored_proof`
method is reached, and `Concept.Concept`, where the `concept` command is defined
(node_classes/CONCEPT.md),
registers the AoA tasks `Define`'s and `Inductive`'s constructions run
under (node_classes/COMMON.md §3, DEFINE.md §7, INDUCTIVE.md §7), and
sets the configuration
options `typedef_overloaded` (node_classes/COMMON.md §4) and
`concept_strict_mode` (below); a finished forest builds on that session. The declaration is a module-level call
`TAT_import(<theory name>)`, the name in the `imports` field's qualified
shape, registered at import as a node class is, into a registry of its
own, swept the same way, and returned by `load` for the listed packages
beside the kind table, each theory once. How `Theory` adds them to a theory
that imports no theory of the forest is node_classes/SESSION_AND_THEORY.md §2.

A plugin's theory may also register, with
`TAT_Framework.register_theory_setup`, a setup that the framework applies to
every theory a conversation begins (MODULE_STRUCTURE §2.4). The file carries
nothing of it, so a setup may only refuse more: a build reads the file
without it. `Isabelle_Std`'s puts on the concept mechanism's strict mode,
`Concept_Package.strict_mode`, which turns into errors what the mechanism
otherwise warns of and takes, and puts off the mechanism's warning on a
structure not marked and its text on a refused statement's error
(`Concept_Notation.unmarked_structure_warning`, `unmarked_structure_hint`):
TAT reads no warning and gives its own sentences (THEOREM.md §6); a
`Concept`'s declaration turns the text on for itself (CONCEPT.md §6). `TAT_Std` puts strict mode on too, but a theory takes
an option's value from its first parent that sets one, so a forest theory
whose first import set flex mode would be in flex mode without the setup.

A package may also register tools. `TAT_tool` decorates the async
function that answers a tool's calls:

```python
@TAT_tool(name="concept_syntax", description=DESCRIPTION, schema=SCHEMA,
          location="The position at which the symbols are resolved. It gives the implicit structures activated there.")
async def run(call: Tool_Call) -> str: ...
```

A conversation listing the package offers the tool after the framework's
tools, in registration order. MCP's `readOnlyHint` is false for every
such tool.

- `schema` is the schema of the arguments, in the grammar of
  MODULE_STRUCTURE §4.4. It may instead be an async function that returns
  one, called once, at the start of the conversation, with the
  conversation, the state slot of a tool without `location` (below) and
  the configuration.
- `location`, when given, makes the tool read at a location of the
  forest, and is the description of the argument `location`, which TAT
  adds to the schema, last and required (TOOL_SCHEMAS.md §2). TAT
  resolves it, and evaluates up to it when the call asks, before it runs
  the function; the schema a package writes has no `location`.
- `when` is that of a text or a skill, below.

The function returns the text the agent reads, or raises a `TAT_Error`.
To refuse an argument it raises `InvalidField` with the argument's path
and a predicate, or calls with that path a check it shares with a node
class. A `RawASTError` leaving the function is marked the call's
(`of_tool`, EXCEPTIONS.md §3), since the call's arguments are all the
agent submitted to it; `InvalidField`, `MissingField` and
`UnexpectedField` then say tool and argument (RENDER_BASELINES §2). The
predicate is agent-facing text: its baseline is in the tool's document,
pinned by the tool's test. A refusal of another shape is a subclass with
a sentence of its own, as `Entry_Not_Read` is (CONCEPT_SYNTAX.md §4).
It runs under no lock, and its argument has:

| Field | What it is |
| --- | --- |
| `arguments` | the call's arguments, as the check against the schema read them (MODULE_STRUCTURE §4.4), without `location` |
| `slot` | with `location`, a copy of the state there, deleted after the call: an edit made meanwhile does not change it; without, a state whose theory imports the theories the conversation was started with |
| `conversation`, `configuration` | the conversation, through which the function calls Isabelle — `isabelle_driver.call`, or a library given `conversation.connection` (MODULE_STRUCTURE §4.3) — and its configuration |
| `seen(item)`, `mark_seen(item)` | whether an earlier answer showed the calling agent `item`, any string that names something the tool shows; and the record that this answer shows it, under `Forest.item_key(<tool name>, item)` (PRINT.md §4) |
| `agent_state` | a dict of the tool's own for the calling agent, emptied when that agent's context is replaced |
| `result_bound` | how many bytes of UTF-8 the text may have for the client to pass it to the model whole |

A client can give up on a call and drop its answer. The call's marks are
then withdrawn, and what the function put into `agent_state` stays. So
`agent_state` holds what the call did, and what depends on the agent
having read an answer is asked of `seen`. A tool that refuses once and
lets a second call confirm does it so: it returns the refusal as its text,
since a call that raises leaves no marks; it marks that refusal under a
string no earlier refusal had, since a call that is given up loses only
the marks it was the first to make; and it takes a second call for a
confirmation when that mark is `seen`.

A package may also give the agents guidance beyond the descriptions in
its schemas and the sentences of its refusals, through two module-level
calls registered the same way, each entry with its module:

- `TAT_instructions(text)`: a Markdown text every agent of a
  conversation listing the package has in its context from its first
  request on, and again after a compaction. A package may call it any
  number of times; the framework sets no length.
- `TAT_skill(directory)`: a skill, a longer reference of which every
  agent always has the name and a description and reads the body when
  it needs it. `directory` holds `SKILL.md` — a frontmatter block, the
  lines between a first line `---` and the next, with `name` and
  `description` and no `---` inside a line, where Claude Code ends the
  block, then the body — and beside it whatever files the body
  refers to, the format both clients read. The skill's name is the
  directory's name, and the frontmatter gives the same `name`; the call
  returns it, so a message of the plugin names the skill without
  spelling it twice. A message that names a skill says the name and
  nothing of how to read it: each client's own list tells its model
  that. The directory is kept as an absolute path and read at every
  launch, so a package ships it as package data.

Either call, and `TAT_tool`, takes a keyword `when`, a function of the
conversation's `Configuration` (CONFIGURATION.md §3): the text, the skill
or the tool is given only to a conversation whose configuration it holds
of, asked at every `load`, since one process can serve conversations
started with different variables. A package reads the configuration itself through
the conversation it reaches, `conversation.configuration`.

A conversation's guidance is the framework's own — what the framework's
modules register through the same two calls, `FRAMEWORK_GUIDANCE_MODULES`
in `plugin.py`, selected for every conversation — then that of its
listed packages, in registration order, each text once; the skills by
name. The client's server subclass writes it into the agent directory in
the client's own form at every launch (CLIENT_HOOKS.md §2, §3).

What an author must know of the clients (measured,
ai-artifacts/AGENT_CLIENTS_MEASURED.md):

- Claude Code trims an instruction text at both ends, deletes an HTML
  comment standing on a line of its own, and adds the file an `@<path>`
  outside code names, when that file exists. Its agents `Explore` and
  `Plan` have the skills and not the instructions.
- A skill's description is cut at 1,536 characters on Claude Code and at
  1,024 on Codex; the list of skills has 1% of the context window on
  Claude Code and 2% on Codex, shared with the client's and the user's
  own skills.
- A skill's frontmatter is read as strict YAML: a value holding `: `, or
  opening with an indicator character such as `*`, `#` or `&`, is
  quoted, and so is one holding ` #`, where an unquoted value ends
  without a word.
- A skill is not named like a skill of the user's own or one bundled
  with a client: on Claude Code the user's replaces TAT's, and TAT's
  replaces a bundled one; on Codex both are listed.
- A guidance text that names a `$defs` definition follows §3's rule on
  such names.

A package that fails to import — a syntax error, a registration check
below — fails the conversation start: a plugin's bug is never skipped
quietly. The failed import takes the failing module out of `sys.modules`,
and with it what that module had registered, so the next `load` takes the
fixed module; a module it had imported cleanly before failing stays, with
what that one registered, so a fix inside such a module needs a new host
process — the imported modules are the process's (ARCHITECTURE §9).

## 2. What a class declares

A node class derives from `Leaf` or `StdBlock` (MODULE_STRUCTURE §4.1)
and is registered with `@TAT_node`, which takes no arguments.
`Unchained_Node` is the framework's alone (§5): its `Session` chains no
children, so `Theory`, which has a result, owns the slot for it — it
mints the slot on `state.conversation` in its constructor, which `gen`
and `from_store` both reach, returns it from `resulting_state()`, and
appends it in `_states_inside()`, so it is released when the node leaves.
A class may own a further slot, as `Proof_Obligation` does with
`goal_state`: it mints and appends it the same way, and names it in
`_slots_written_by(operation)`, so that the framework releases it with
the result of the operation that writes it (MODULE_STRUCTURE §4.1,
"States") — `goal_state` with the result of the node's `job_operation`,
a block's beginning for `QuotientType`.
Besides its hooks a class declares, as class attributes:

| attribute | what it is |
| --- | --- |
| `construct_schema` | the complete JSON schema of a construct of this class, hand-written (§3) |
| `argument_schema` | a TypedDict of the same fields, which types `gen`'s `raw`; a submitted construct is checked against `construct_schema` itself, and the loader holds the two to each other (§5; MODULE_STRUCTURE §4.4) |
| `output_omissible`, `input_omissible`, `drop_priority` | the id properties of MCP_SPECIFICATION §2.1; compulsory in both directions and priority 0 by default, so an omissible class declares them and a leaf declares none |
| `id_head`, optional | what heads the node's id component in place of its kind, `None` by default: the kind (MCP_SPECIFICATION §2) |
| `namespace`, optional | the forest-wide namespace the node's name lives in, which the framework checks against the forest and the call (MODULE_STRUCTURE §4.2), and the `BadEdit` to raise when the name is taken — `Theory`'s short names, `DuplicateTheoryShortName` |
| `construction_job_class`, `evaluation_job_class`, optional | the class's job classes, `None` by default: the `Construction_Job` subclass `construct` starts on the node, the `Evaluation_Job` subclass an evaluation starts on it (CONSTRUCT_INTERACTION §3) |
| `job_operation`, optional | the operation that writes what the node's jobs read, an `Operation_Name`: `THE_OPERATION` for a `Leaf`'s one, `BEGINNING` or `ENDING` for a `StdBlock`'s; the jobs depend on it and on every own operation before it (CONSTRUCT_INTERACTION §3.1). The base's default is its last operation, so a class that declares nothing has jobs depending on every operation; a `StdBlock` class whose jobs read what its beginning wrote declares `Operation_Name.BEGINNING`, as the plugin's `Beginning_Proof_Obligation` does (node_classes/COMMON.md §3) |
| `caption_joiner`, optional | what the framework writes between the id and the caption (`caption`) on the node's line, `: ` by default (PRINT.md §1) |
| `shows_every_field`, optional | whether, at a quickview's focus, the node's line and what `print_fields` writes there hold every authored field an amend must resend, so that the print counts as reading the node; false by default (PRINT.md §3, §4) |
| `children_header`, optional | the phrase over the children where a keyed line stands under the node's line, `None` by default (PRINT.md §2) |

The two schemas describe one thing twice, for two readers — the agent and
the type checker — and the loader holds them to each other (§5). Isabelle
text among a class's fields is typed `IsaTerm` (MODULE_STRUCTURE §4.3),
which `gen` builds with `IsaTerm.from_agent` from the submitted
string. Prose among a class's fields — an `english`, a heading's title, a
passage, a `Theory`'s `description` — is `str`, which `gen` stores as
`raw` holds it, its whitespace normalised where the class's document says
so, and which emission writes through `latex_of` (COMPILATION.md §3). A
prose field's schema description says what the field holds and that it
is in English — "the statement in English", "the heading, in English" —,
which is how the `edit` tool's description, on every field written in
English (TOOL_SCHEMAS.md §1), reaches it.

Where a node of the class may stand inside its theory is answered by
two methods a class overrides, each from its own side: a container's
`cannot_hold(descendant, depth)` and a node's
`cannot_stand_under(ancestor, depth)`, `depth` the number of steps
between the two, 1 for a parent and its child. Each answers the remedy —
sentences of the class's own, approved and pinned in its document,
saying what the agent does instead or may not do — or `None`, the
default, which admits. The placement check asks both for a node and
every ancestor in its tree, outermost first, at evaluation alone, before
the node's first own operation, and never with a class: the first answer
is the operation's `CannotEvaluate`, the hook not called, its message the
head the framework writes — the kind with its article, the ancestor it
cannot stand under by its full id — and the remedy after it (RENDER_BASELINES §3;
MODULE_STRUCTURE §4.1). Both methods are synchronous and read only what
cannot change without the node being invalidated: the classes, the
kinds, the authored fields, the ancestor's full id and what its beginning
recorded. A nesting class that takes no child by what its beginning
recorded answers `refuses_children()`, `False` by default, which its own
`cannot_hold` reads and the empty node's line reads too (PRINT.md §2) —
`Lifting_Closing` while its setup is not made (node_classes/COMMON.md
§6). The framework's classes answer nothing: the forest's shape — the
root holds sessions, a session holds theories, every other node stands
inside a theory — is the framework's own, checked at the edit
(MODULE_STRUCTURE §4.2; EXCEPTIONS.md §3).

A class's `gen` refuses only what keeps the node from being built: the
node's own name, and the names that name is computed from, outside the
id grammar without hyphens (`InvalidName`, node_classes/COMMON.md §5);
it reads the rest. Every other judgement the class makes of the node's
fields is the field check's: `check_fields()`, which a class
overrides, raises `InvalidField` for the first thing wrong with the
node's authored fields, in the class's order, with the class's
sentence under the field's path, and does nothing by default. The
framework asks it after the placement check, before the node's first
own operation, at evaluation alone: the `InvalidField` is that operation's
`CannotEvaluate`, its message the exception's sentence alone
(RENDER_BASELINES §2), the hook not called; anything else it raises is
its class's bug (EXCEPTIONS.md §1). It is synchronous and reads the
node's class, kind and authored fields alone — never its recorded
fields, its ancestors, its children or the wire. A node it refuses
stays in the forest and in its store, `from_store` rebuilding it as
`gen` built it, until an amend replaces it. `Session` runs no operation
and `Theory`'s `imports` are read before its beginning, so their `gen`s
judge their fields themselves (node_classes/SESSION_AND_THEORY.md).

A class sets `name` in its `gen` to the name the agent supplied, or to
one computed from its fields (a `Datatype`'s, DATATYPE.md §2), and
refuses there a field that yields no name; the framework makes the id
component `<kind>_<name>` from it, or `<id_head>_<name>` where the class
sets an `id_head` (MCP_SPECIFICATION §2). Besides its
own node, a class may read `forest().conversation` — what
MODULE_STRUCTURE §4.1 lists; of its log a class writes `note` records
alone, the named events being the framework's (LOGGING.md §3, §5) —,
`forest().id_of` for a node's id as the agent sees it,
`nearest(cls)` and `enclosing(cls)`, the nearest ancestor that is an
instance of `cls` — None, or an error, when there is none —, and so its
theory's `print_name`, `enclosing(Theory).print_name`, the writer of every
piece of Isabelle text its file carries: against the stored `keywords`,
the formal comments inside the text translated
(node_classes/SESSION_AND_THEORY.md §2; COMPILATION.md §3), its own
`operation_slots(operation)` — an operation's input slot and resulting
slot, what it runs from and into
(MODULE_STRUCTURE §4.1, "States") — and `job_operation_status()`, the
one status the node's jobs see (CONSTRUCT_INTERACTION §3.1), and
nothing with a leading underscore, except the hooks it is
meant to override: `_unfinished` and `_carries_job_from` on the node, `_states_inside` and
`_slots_written_by` for a slot the class owns, and on its job classes
`_run`, `_check`, `_on_context_change`, `_start` and `_finished`
(CONSTRUCT_INTERACTION §3.2, §3.3), as the operations' hooks already are:
`_opr_call` and `_opr_answer` on a `Leaf`, `_beginning_opr_call`,
`_beginning_opr_answer`, `_ending_opr_call` and `_ending_opr_answer` on a
`StdBlock`.

**What an operation may do.** A class's operation may be run again on
another Isabelle, from the call its call hook answers at that time. So:

- A call hook reads only what invalidates the operation when it changes:
  the node's authored fields, the slots, and what an answer hook recorded on
  the node, from an earlier operation or from this operation's own last run.
  It reads no job's state, no check and nothing of an agent's.
- The ML callback is registered by `register_callback` (MODULE_STRUCTURE
  §2.5) and calls no remote procedure. Its result and the slots it writes
  are determined by its arguments, the slots it reads and the loaded
  theories; its only effects on the process are the slot table, the theory
  table and the loader's cache.

These are conventions; nothing checks them.

## 3. The construct schema

`construct_schema` is a Python `dict` holding the whole JSON schema of the
class's construct. The loader places a copy of it under
`#/$defs/<class name>`, hoisting its `$defs` to the top level and writing
its top-level `children`, where declared, as an `anyOf` of its array and
`GivenLater` (§4), and changes nothing else.

```python
@TAT_node
class Theorem(Proof_Obligation, Leaf):
    construct_schema = {
        "type": "object",
        "properties": {
            "kind":       {"type": "string", "enum": ["lemma", "theorem", "corollary", "proposition"]},
            "name":       {"type": "string"},
            "statement":  {"$ref": "#/$defs/Statement"},
            "attributes": {"$ref": "#/$defs/Attributes"},
        },
        "required": ["kind", "name", "statement"],
        "additionalProperties": False,
        "$defs": {**STATEMENT_DEFS, **ATTRIBUTES_DEFS},
    }
```

- `properties.kind` names, as an `enum` or a `const`, every kind the class
  answers to. It is the only source of that list: the kind table is built
  from it.
- A nesting class that lets the agent submit contents in one call
  declares `children` itself — `{"type": "array", "items": {"$ref":
  "#/$defs/Construct"}, ...}`, or with a narrower `items`, such as
  `Session`'s `{"type": "array", "items": {"$ref": "#/$defs/Theory"}}`.
  One that does not declare it takes contents only through later `edit`
  calls — a `children` in its construct is refused. A narrower `items`
  only describes where a node may stand: a node is refused by the forest's
  shape, which the framework checks at the edit, or by the placement
  check, at evaluation (§2). A
  leaf class declares no `children`.
- A required property may carry a `default` in its own entry — beside
  `type`, `anyOf` or `$ref` —, the value it takes when the agent leaves
  the field out or writes it `null` (MODULE_STRUCTURE §4.4); the
  TypedDict keeps the field `Required`, so `gen` always finds it. The
  agent is never shown it (§4): the field stays the agent's to write.
- Shared structures go in the class's own `$defs`, each key a Python
  identifier, and are used through `$ref`; a `$ref` under the top-level
  `children` names `Construct` or a node class (the bullet above), every other
  `$ref` a key of that `$defs`. Recursion happens only at `children`: no
  `$defs` entry refers back to itself, directly or through other
  entries, and no TypedDict nests itself (MODULE_STRUCTURE §4.4).
- Every `description` is agent-facing text. For a class TAT ships, it is
  approved wording, kept in the class's document under `docs/node_classes/`
  beside its field table; for a class delivered separately, it is its
  author's. A text the agent is shown that names a `$defs` definition in a
  code span requires that definition's own `description` to end with the
  name in parentheses, `<description> (<Name>)`: Codex's model is never shown a `$defs` name, only each
  definition expanded where it is used, with its own description
  (CLIENT_HOOKS.md §3). `test_plugin.py` holds the shipped tools and
  guidance to it.

The class is written in Python rather than as a JSON string because the
loader works on the structure — merging `$defs`, checking references — and
serialises once, at start.

## 4. Assembly

After every package is imported, the loader builds the `$defs` of the
`edit` schema once:

- `#/$defs/<class name>`: each class's `construct_schema`, in registration
  order — the order `UnknownKind` lists kinds in (EXCEPTIONS.md §3) — less
  its `$defs`, which the next item hoists; every `$ref` resolves at the
  document root, so the nested copy would be dead weight sent on every
  call. Its top-level `children`, where declared, becomes an `anyOf` of
  two arms, the declared array and `{"type": "string", "enum":
  ["GivenLater"]}`, the declared `description` on the `anyOf`, so that
  the client is shown the value the server takes in place of the list
  (MCP_SPECIFICATION §3.1). The check of a construct reads the class's
  own `construct_schema` (MODULE_STRUCTURE §4.2);
- every class's `$defs`, merged by name at the top level (§5);
- `#/$defs/Construct`: `{"anyOf": [{"$ref": "#/$defs/Theory"}, {"$ref":
  "#/$defs/Theorem"}, ...]}` over the class entries, in the same order.

`edit`'s hand-written file (TOOL_SCHEMAS.md §1) carries an empty `$defs`;
`load` fills a copy of it for the conversation it is starting.

The assembled schema keeps its references. The loader never inlines a
`$ref`. Claude Code is shown it as it is. Codex is shown it with the
top-level `children` of each class `Construct` names offering
`GivenLater` alone, the description kept (`plugin.given_later_only`,
`Codex_Server.advertised_schema`): in the assembled schema the model
behind Codex would be shown the recursive `Construct` inside a class as
`any` (CLIENT_HOOKS.md §3); on Codex a node's children therefore come in
later calls, and a list there is still accepted.
The client's schema is applied before the tools are built, so it is the
one a call is checked against (MODULE_STRUCTURE §4.6). Every client is
shown it less every `default` (`plugin.as_shown`), a plugin tool's
schema and a question's schema alike; the check reads the defaults.

## 5. What the loader checks

Every failure is a `CannotLoadPlugin`, a `TAT_StartupError` (EXCEPTIONS.md
§1), which ends the conversation or the compile, carrying the package, the
class, and the reason. At registration, per class:

- `construct_schema` is a well-formed JSON schema
  (`jsonschema.Draft202012Validator.check_schema`), an object with
  `additionalProperties: false` at the top;
- `properties.kind` is present with an `enum` or a `const`, not both,
  and nothing else but `type` — `"string"` when present — and
  `description`, every value a string
  within the name grammar of MCP_SPECIFICATION §2 — it heads the id
  component `<kind>_<name>` unless the class sets an `id_head` — and
  `kind` is in `required`;
- an `id_head` it sets is within the same grammar;
- no kind it names is registered by another class, no other class has
  the same Python class name, and no other class's id components have
  the same head — its `id_head`, else each of its kinds;
- no field of `construct_schema` bears the name of a row the framework
  stores, `kind` and `children` aside — `last_evaluation_statuses`
  (COMPILATION.md §4), `job`, `check` and `auto_construct` (ARCHITECTURE
  §4.1): such a class would load and then fail at its first store;
- if `children` is declared, the class is not a `Leaf`, `children` is
  not in `required` — no construct must carry it, and an amend's may not
  — and the property is `{"type": "array", "items": X}` and nothing else
  but a `description`, with `X` a `$ref` of the form `#/$defs/<Name>`,
  or an `anyOf` of such; a construct, an amend's included, may carry
  `GivenLater` in its place (MCP_SPECIFICATION §3.1);
- the class is not omissible on output while compulsory on input
  (MCP_SPECIFICATION §2.1);
- a `construction_job_class`, when the class declares one, is a
  `Construction_Job` subclass that implements `title`, `failure_header`
  and `_run`, and overrides none of the framework's members —
  `can_start`, `start`, `cancel`, `ask`, `receive_answer`, `repeat_question`,
  `question_message` (CONSTRUCT_INTERACTION §3.2); an
  `evaluation_job_class` an `Evaluation_Job` subclass that implements
  `title`, `_start`, `failure_header` and `failure_notification`, and
  overrides neither `_report` nor `dropped_for` (§3.3);
- a `Leaf` or `StdBlock` class's `job_operation` is among its
  `_operation_names()` (§2; CONSTRUCT_INTERACTION §3.1): the plugin's
  `Proof_Obligation` bare on a block, whose `job_operation` is a leaf's,
  is refused, and so is `Beginning_Proof_Obligation` on a leaf;
- a plugin's class — every class but the framework's `Session` and
  `Theory` — does not derive from `Unchained_Node` and does not override
  `_evaluate`, so no node of a plugin's class skips `_placed`
  (MODULE_STRUCTURE §4.1);
- the class does not override `is_finished` — `_unfinished` is the
  override point (ARCHITECTURE §3.2) — nor `_operations_ready` nor
  `job_operation_status` nor
  `_own_statuses` (MODULE_STRUCTURE §4.1), nor `print` nor
  `_children_to_print` — `print_fields`, `owing_line`, `mark` and `caption` are, beside the class attributes `caption_joiner`, `shows_every_field` and `children_header` (PRINT.md); the
  methods a class never overrides carry `typing.final` as well, so the
  type checker says it before the loader does;
- a `StdBlock` class does not override `emit` — the children are the
  framework's to place (COMPILATION.md §3) — and it overrides
  `_ending_opr_call` exactly when it overrides `emit_ending`, since both
  say whether the class has an ending command;
- an override is a coroutine function exactly when the method it
  overrides is — the framework's, or one of the plugin's own base
  classes: `print_fields`, `owing_line`, `mark` and `caption` are plain, as rendering is
  synchronous (PRINT.md), and so are `can_emit`, `emit`, `emit_beginning`
  and `emit_ending`, and `cannot_hold`, `cannot_stand_under`,
  `refuses_children` and `check_fields` (§2), and an operation's call and
  answer hooks; `gen` is a coroutine;
- the class defines neither `__eq__` nor `__hash__`: a node is equal to,
  and hashed as, itself alone, since nodes live in sets (PRINT.md §2);
- the class overrides `gen`, `to_store` and `from_store`: the framework's
  defaults only raise, and a class missing one would fail at its first
  edit or at the next start instead of here;
- `argument_schema` is a TypedDict — an empty one for a class with no
  fields — within the closed annotation grammar (MODULE_STRUCTURE §4.4),
  a field optionally wrapped in `NotRequired[X]` or `Required[X]`, which
  the loader reads off the annotation itself, and no TypedDict in it
  nests itself;
- every `$defs` key is a Python identifier, and no `$defs` entry is a
  bare `$ref`; every `$ref` outside the top-level `children` has the
  form `#/$defs/<Name>` and names a key of the class's own `$defs` —
  judgeable now, since a class carries what it refers to;
- a `default` stands only in the entry of a required property, never on
  `kind` or `children`, an `items`, an `anyOf` arm, a `$defs` entry or
  the schema's top, and is a value its property accepts as written, so
  that none needs recovering itself; a field that tells a union's object
  arms apart carries none — not the choosing field, and of two arms told
  apart by their fields one requires, without a default, a field the
  other does not declare (MODULE_STRUCTURE §4.4); a tool's schema and a
  question's keep the same rules;
- every `$defs` entry is reached by a `$ref` of the class's schema
  outside the top-level `children`, directly or through other entries,
  and none refers back to itself: the construct schema's walk follows
  each `$ref` into its entry once, refusing an entry met again on its own
  path and, at the end, an entry it never reached, the class and the key
  named;
- the two schemas agree, at every depth, a `$ref` followed into
  `$defs`: an object carries `additionalProperties: false`, its
  `properties` are exactly the TypedDict's keys and its `required`
  exactly the TypedDict's required keys — at the top, `kind` and
  `children` set aside on the schema's side and `kind` on the
  TypedDict's, for `properties` and `required` alike; below the top,
  nothing set aside; a `string` is a `str`, or with an `enum` a
  `Literal` of those values; a `boolean`, an `integer` and a `number`
  are `bool`, `int` and `float`; an `array` is a list of what its
  `items` is, with `minItems: 1` a non-empty list; an `anyOf`, no arm
  of which is itself an `anyOf`, is a union whose arms pair with its
  own one for one — by JSON type, and objects as they are told apart
  (MODULE_STRUCTURE §4.4), the fields that could choose the same on
  both sides, a field's `enum` read where the arm writes it and not
  behind a `$ref`: by a choosing field, by its values; by their fields,
  by the fields they declare —, an arm `{"type":
  "null"}`, JSON null, pairing with `None`: the one place null is
  admitted, as an arm of an `anyOf` and nowhere else (MODULE_STRUCTURE
  §4.4); and no schema carries a keyword besides
  these, `description`, a required property's `default`, and `$defs` at
  the top alone. Values, fields
  and arms are compared as
  sets, never by position, since an annotation does not reliably keep
  its order (MODULE_STRUCTURE §4.4). So what a construct schema says of
  the class's own fields — which the check enforces — is what `gen`'s
  `raw` holds, and no string in it holds U+0005, U+0006 or a lone
  surrogate (MCP_SPECIFICATION §1). Which classes a `children` property's `items` admit
  only describes where a node may stand (§3).

At assembly, once every class is known:

- every `$ref` under the top-level `children` names `Construct` or a
  node class, never a `$defs` entry of the class itself — a target only
  judgeable once every class is registered;
- no class's `$defs` uses a reserved name — `Construct` or any node class
  name;
- two classes defining the same `$defs` name define it equally (`dict`
  equality); otherwise the error names both classes and the name;
- the assembled `edit` schema is itself well-formed.

TAT's test suite validates the assembled schema again, with `jsonschema`,
against the classes TAT ships.

The guidance (§1) is checked at each call. `TAT_instructions`: the text
is a string with something other than white space in it.
`TAT_skill`: the directory exists and holds a file `SKILL.md` in UTF-8;
the file opens with a frontmatter block that holds no `---` inside a
line and that `yaml.safe_load` reads as a mapping; its `name` is a string equal to the directory's name, of
lowercase letters and digits in words joined by `-`, at most 64
characters; its `description` is a string with something other than
white space in it; no earlier registration holds that name. A decoding
or parsing error is refused with the parser's message. These are the
checks both clients' own tools hold a skill to, read strictly, so that
neither client lists the skill under another name or drops it without a
word; nothing checks how long a text is.

A tool (§1) is checked at each `load` that selects it: its name is one
MCP allows, no framework tool has it (the files of
`isabelle_theory_agent/tools/`, whether or not the conversation offers
the tool), and no other tool selected has it. Its schema, or what its
schema function returned, is checked as the tools are built: within the
grammar of MODULE_STRUCTURE §4.4, and, with the description, in NFKC form
(TOOL_SCHEMAS.md).

A compile runs on a forest loaded from the database and never
evaluated, every instant status `not_evaluated`, so `can_emit`, `emit`
and a per-tree object read only what is stored — authored fields, the
recorded fields the class stores, its `Theory`'s stored `keywords`
through the theory's `print_name`, which translates the formal comments
in the Isabelle text it writes, `last_evaluation_statuses()`,
`check_outcome()` and `job()` (COMPILATION.md §3). A per-tree object's
`emit_auxiliary` writes only into the folder it is given, beside the
tree's file, and never the `.thy` or the ROOT (COMPILATION.md §5).

## 6. Where

Registration, the kind table, assembly and the argument schema grammar
live in `plugin.py` (MODULE_STRUCTURE §4.4); `edit`'s schema file is
`isabelle_theory_agent/tools/edit.jsonc`. `jsonschema`, `jsoncomment`
(which reads the `.jsonc` files, as in AoA) and PyYAML (which reads a
skill's frontmatter) are dependencies of the package. A skill's
directory is package data of the package registering it, named in its
`pyproject.toml`, or an installed package refuses every conversation at
`TAT_skill`.
