# The `Session` and `Theory` node classes

Status: design, approved 2026-09-06, amended 2026-09-08 (the recorded
fields, the name grammar, §3), 2026-09-16 (§4), 2026-09-22/23 (the name
grammars, the `imports` items, the reserved names, §3), 2026-09-30
(`parent_session`'s check, §3) and 2026-10-02 (the ROOT entry, the checks
through Isabelle, the messages on the status values, `import_sessions`,
`file_path()`, §3, §4; COMPILATION.md) and 2026-10-12 (`keywords`,
`print_name`, `imports` non-empty by the framework's check, §2–§3;
ai-artifacts/review/NODE_CLASS_RULINGS.md) and 2026-10-25 (the prose
translator: the two `description`s and the two `print_name`s, §1, §2;
COMPILATION.md §3); the classes are in `model.py`, their
descriptions pinned by `test/test_descriptions.py` and §3's sentences by
`test/test_session_theory.py`.

The two node classes that carry the forest's structure: a `Session` groups
trees into one Isabelle session under construction, and a `Theory` is the
root of every tree (ARCHITECTURE §2). They are framework classes, defined
in `model.py` (ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6), and are
specified together because neither means much without the other: the
`Session`'s `name` prefixes its trees' qualified names, and a tree's
imports resolve against where the trees sit in the `Session` layer.

A class's agent-facing wording lives here: in §1 and §2 the `description`
texts of its construct schema (PLUGIN_SYSTEM §3), beside its field
table, one fenced line per description — a field with no line has no
description — and in §3 the `InvalidField` reasons its gen checks supply;
the rendering of each whole exception class its gen raises is
RENDER_BASELINES §2's (EXCEPTIONS.md §3). Baseline tests pin the lines the
way RENDER_BASELINES.md's are pinned.

## 1. `Session`

Kind: `session`.

| Field | Type | |
| --- | --- | --- |
| `name` | the Isabelle session name, `str` | authored |
| `parent_session` | the parent Isabelle session of the ROOT entry, `str`; required, no default | authored |
| `options` | `list[Session_Option]`, each `{name: str, value: str}`; empty by default | authored |
| `description` | `str`, empty by default | authored |

Its construct also declares `children`, `items` being `#/$defs/Theory`,
so a session is created with its first theories in one call.

The construct's own description:

```
Isabelle session
```

`options`:

```
Session options, as in a ROOT entry
```

`children`:

```
The session's theories
```

A `Session` owns its ROOT entry, which `compile` writes from its fields
(COMPILATION.md §2): `session "<name>" in "<name>" = "<parent_session>" +`,
then `description` as one cartouche when not empty, through
`_cartouche` (COMPILATION.md §3), untranslated: Isabelle never typesets
it, and shows it in the `\<name>` spelling on the session's browser
page; `options` when not empty, in the
ROOT's own spelling with every name and value quoted (a value the agent
supplied in quotes is unquoted first), `sessions` listing the session of
every theory the session's written trees import that is neither the
session itself nor its `parent_session` (each tree's `import_sessions`,
§2), and `theories` listing the session's written trees by short name.
Every name in the entry is written in double quotes. Its `name` prefixes
its trees' qualified names (EVALUATOR_DESIGN §7). It runs no Isabelle
commands: evaluation is transparent to it (ARCHITECTURE §3.5); it emits no
Isar, and `compile` makes its folder beside its entry, both under
`theories/` (COMPILATION.md §2). `parent_session` is
transcribed: the prover sits on the base heap regardless (ARCHITECTURE
§8), and an import the heap lacks is loaded from source when the Isabelle
session layout knows its file.

`Session.gen` checks: the parent is the forest root `Sessions`
(`BadSessionNodeParent`); the name against the session name's grammar — a
letter, then letters, digits, underscores and interior hyphens
(`HOL-Library`), not ending in a hyphen or an underscore, and no prime,
since the name becomes a path element — with its own rendering of
`InvalidName` (RENDER_BASELINES §2), a grammar strictly narrower than the
framework's (MCP_SPECIFICATION §2), whose sentence is a backstop that
cannot fire for a `Session`; the name is not `ROOT` in any spelling, since
the session's folder would be the ROOT file's path (`ReservedSessionName`,
RENDER_BASELINES §2); `parent_session`, and every option's `name` and
`value`, are non-empty (`InvalidField`); no option name appears twice
(`InvalidField`, naming the option); then, in one question to Isabelle
answered with the first defect: the name is not one Isabelle reserves —
`Path.is_reserved`'s and `Sessions.illegal_session`'s, asked through
Isabelle's own predicates (`ReservedSessionName`) — nor one the Isabelle
session layout knows (`InvalidField`, §3), and every option is accepted
as Isabelle reads a ROOT — the Scala function `TAT.check_options`,
MODULE_STRUCTURE §2.3 — (`InvalidField`, §3, carrying Isabelle's
message, its lines joined by single spaces); last, `parent_session` is
not the session's own name, and is the
name of a `Session` the call keeps in the forest or adds before this one —
`NodeConfig`'s `parent`, `role` and `batch_before`, MODULE_STRUCTURE §4.1;
one the call adds after it is not built yet — or of a session the Isabelle
session layout knows (`InvalidField`, §3). The questions to Isabelle go
through one callback, `TAT.check_session`, which answers the first defect
(MODULE_STRUCTURE §2.3). The name's uniqueness is the framework's,
comparing names without regard to case — on a file system that does not
distinguish case two such sessions would share one folder, and Isabelle
refuses a ROOT whose entries do — through a namespace of session names
whose refusal is the id component's, `DuplicateName`, naming the holder.
Nothing checks them again: a parent deleted or
renamed afterwards, or two sessions each the other's parent, surface when
`isabelle TAT_compile` has Isabelle read the ROOT it wrote (COMPILATION.md
§2). Its trees are not chained: no tree's state is the next tree's input
(ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §6).

## 2. `Theory`

Kind: `theory`.

Every tree's root is a `Theory` node; it owns the theory header, the
`imports` list and the `end` (ARCHITECTURE §2). Its evaluator runs
the header through the framework's `begin_theory`, writing the first child's
slot — the theory begun with the setups plugins register, the concept
mechanism's strict mode among them (PLUGIN_SYSTEM §1) —, and `end` through
an ML-built `Toplevel.end_context` transition into a
resulting slot of its own,
putting the theory value into the theory table through `end_theory`
(MODULE_STRUCTURE §3; the slot, ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md
§6; the order of the two writes, `TAT_Common_Nodes.ML`).

| Field | Type | |
| --- | --- | --- |
| `name` | the theory's short name, `str`: a letter, then letters, digits and underscores; no dot, no hyphen, and no prime, since the name becomes a path element. The framework's name grammar (MCP_SPECIFICATION §2) applies as well, refusing a trailing underscore | authored |
| `imports` | `list[str]`, non-empty; each item a theory name in one of two shapes, `<short name>` or `<session>.<short name>`, each half in the session name's grammar (§1), so that the AFP's hyphenated theory names (`AList-Utils`) can be imported; no quotes, no path, no `.thy`. The header quotes every item | authored |
| `description` | `str`, empty by default; kept as written, no normalisation | authored |
| `import_sessions` | `list[str]`: the session of each import, `Resources.theory_qualifier` of its resolved long name, recorded when the header runs; stored, since the ROOT's `sessions` clause is written from a loaded forest (COMPILATION.md §2) | recorded |
| `keywords` | `frozenset[str] \| None`: the words of the theory's outer-syntax keyword table that are Isabelle identifiers — minor keywords such as `and`, `where`, `open`, `for`, and command names such as `lemma` — in Isabelle's `\<name>` spelling, listed from the two lexicons of `Thy_Header.get_keywords` when the header runs; `None` until a header run records it, which a missing row reads as too (COMPILATION.md §4); stored, since names are written into files from a loaded forest (COMPILATION.md §3). A theory of TAT's declares no keyword of its own, so the table is its imports' | recorded |

Its construct declares `children`, `items` being `#/$defs/Construct`. What
the header's and the `end`'s runs reported is no field: it lives on the
status values the answer hooks return, which the framework stores and
prints (COMPILATION.md §4; PRINT.md §3).

`name`:

```
The theory's short name
```

`imports`:

```
Theories to import
```

`description`:

```
A summary of the theory, in English
```

`children`:

```
The theory's declarations
```

A non-empty `description` is emitted as a `text ‹…›` block before the
`theory` line, the content as stored and no period added, through
`document_cartouche` with `lists` (COMPILATION.md §3; ARCHITECTURE §4,
§5): a Markdown item that starts a line makes a list. It is never
run: evaluation runs the header and the `end` alone. An amend that
changes it re-evaluates the tree like any other amend. `Theory` writes its
text through `emit_beginning` — that block, then the header, each line
ending in a newline — and `emit_ending`, the `end` (COMPILATION.md §3).

The header `Theory` runs and the header it emits are one text, built by
one function: the `theory` line, the agent's `imports`, and — on a theory
that imports no theory of the forest — the imports the loaded plugins
declare (PLUGIN_SYSTEM §1), which every other theory receives through
the forest theories it imports. The agent writes none
of them, and `recall` shows the agent's items alone (§4); their sessions
are recorded in `import_sessions` with the agent's, so the ROOT's
`sessions` clause names them (COMPILATION.md §2). The theory's own name
is written as a string token (COMPILATION.md §3), as every import is —
`theory "A"`: whoever builds the file reads its header with the
keyword table of its imports, and the header is one text, which
evaluation runs before any keyword is recorded; a string token is one
token under every table.

The qualified name is `<Session name>.<name>`, computed, never stored; the
tree's file path, `<Session name>/<name>.thy`, is `file_path()`, which
gives both the `master_dir` the header is evaluated under, its folder
relative to the working directory, and the file `compile` writes, the
path relative to `theories/` (COMPILATION.md §2).
`Theory.gen` checks: the parent is a `Session` (`BadTheoryNodeParent`); the
theory name's grammar (`InvalidName`); the short name, through
`check_new_theory_short_name`, against what Isabelle has loaded
(`DuplicateTheoryShortName`, with the holder's long name) and against the
names no tree can bear — those the Isabelle session layout declares
global, `Main`, `FOL`, …, and those Isabelle reserves, `Path.is_reserved`'s
and `Sessions.illegal_theory`'s, asked through Isabelle's own predicates
(`ReservedTheoryName`, EVALUATOR_DESIGN §7; COMPILATION.md §2); each
item of `imports` non-empty and in one of its two shapes
(`InvalidField`, §3) — an empty `imports` is refused before `gen` by the
framework's check of the construct, `must not be empty`
(MODULE_STRUCTURE §4.4). The short name's uniqueness within the forest and the
batch is the framework's, comparing names without regard to case, since
Isabelle refuses two theory files whose names differ only in case
(ai-artifacts/FIRST_END_TO_END_RUN_PLAN.md §3; `DuplicateTheoryShortName`
names the holder). Whether an import exists is reported by `begin_theory`
at evaluation, which also records `import_sessions` and `keywords`.

A piece of Isabelle text — a name, a term, a type, a sort, a
proposition — is written in the `unicode` spelling, bare or quoted as
Isabelle's string token. The theory's `print_name(text)` writes the
tree's file: bare when its `ascii` spelling is an identifier
(`Isabelle_RPC_Host.unicode.is_identifier`) that is not among the
theory's `keywords` — the rule of Isabelle's own `Token.print_name` for
an identifier: `lemma open:` is refused by Isabelle, so `lemma "open":`,
`fixes "for"`; `UNIV` bare, `"{xs. distinct xs}"`, `"'a ⇒ 'b"`, `"0"`,
`"List.list"` and `"0.5"` quoted. A keyword as a name is no failure:
Isabelle accepts it quoted at every use. It quotes through the
always-quoted writer, which translates the formal comments inside the
text and writes a string token (COMPILATION.md §3). The file takes its
`\<name>` form from the compile's conversion (COMPILATION.md §2).
The module-level `print_name(text)` writes `recall`, read by the agent,
and every message: bare when its `ascii` spelling is one token of a kind
Isabelle's `Parse.embedded` reads unquoted, as `Token.explode` cuts it
against no keyword (`is_embedded_token`) — an identifier, a long
identifier, a symbolic identifier, a schematic variable, a type
variable, a natural number: `List.list`, `'a`, `≤`, `0` bare,
`"0.5"`, `"'a ⇒ 'b"` quoted —, quoting with `string_token`, a formal
comment shown as written. Which pieces a class writes through it its own
document's §8 says. While
`keywords` is `None`, no keyword is known. `Theory.can_emit` is the
framework's default and `keywords` known: a tree whose keyword table
is `None` is not written (COMPILATION.md §3, §4). A node of a plugin
reaches its theory as `enclosing(Theory)` (PLUGIN_SYSTEM §2).

## 3. The `InvalidField` reasons

The two classes' gen checks render these sentences (RENDER_BASELINES §2's
`InvalidField` shape, with the reason the class's own): the first for an
empty `parent_session`, an empty item of `imports`, and an empty option
name or value — the framework's check of the construct says it for an
empty `imports` (MODULE_STRUCTURE §4.4); the second and third for
`parent_session` naming no existing session, or the session itself (§1);
the fourth for an option set twice; the fifth for an item of `imports`
that is not a theory name in one of its two shapes; the sixth for a
session name the Isabelle session layout already knows; the last for an
option Isabelle refuses, with Isabelle's message, its lines joined by
single spaces:

```
The field `parent_session` must not be empty.
The field `parent_session` must name an existing session; `HOL-Libary` is not one.
The field `parent_session` must not name the session itself.
The field `options[1].name` sets the option `document` a second time.
The field `imports[1]` must be a theory name without quotes; a path is not allowed.
The field `name` must not be the name of an existing Isabelle session; `Graph_Theory` is one.
The field `options[1]` is not accepted by Isabelle: Unknown option "documnet".
```

## 4. What they print

What is written under each class's line in each mode — the class's
`print_fields`, and the framework's messages (PRINT.md §2, §3);
the line and the children are the framework's, and both classes take the
framework's default `mark`. The framework calls `print_fields` under
`Recall` at depths 0 and 1 and at a quickview's focus whose fields are
not in the agent's context (PRINT.md §4); at such a focus each class
writes every authored field of its node, and its `shows_every_field` is
true. On the
path, in `Out_Focus` and in the briefing it calls neither class's. `Session` runs no operation, so it has no messages;
`Theory`'s two operations' messages are the framework's to write, from
the status values, in every mode but the briefing — under `Error:` for
a `CannotEvaluate` and `Notice:` for a `Ready`, whole under `Recall`
below depth 2, elsewhere while the agent has not seen them (PRINT.md §3, §4); `Theory`'s
`print_fields` writes its fields alone.

| mode | `Session` | `Theory` |
| --- | --- | --- |
| `Out_Focus` | nothing | messages |
| `Relative_Focus`, on the path | nothing | messages |
| `Relative_Focus`, a focus whose fields the agent's context lacks | `parent_session`, `options`, `description` | `description`, `imports`, messages |
| `Relative_Focus`, a focus whose fields the agent's context holds | nothing | messages |
| `Recall`, depths 0 and 1 | `parent_session`, `options`, `description` | `description`, `imports`, messages |
| `Recall`, depths 2 and 3 | nothing | messages |

The lines:

```
parent_session: HOL
options: quick_and_dirty = true, document = false
description:
  Sorting, verified.
imports: Main HOL-Library.Multiset
```

`options` and `description` are left out when empty; `options` is one
line in the ROOT's own spelling; `description` is a block, one indent
deeper, since it may run to several lines, the same form for both
classes; `imports` is one line, the items the agent wrote, separated by
spaces, without the imports the plugins declare (§2).

Every line above is keyed, so wherever a class wrote one, or the
framework wrote a message block, the children stand one level deeper
under the class's children header (PRINT.md §2). `Session`'s is
`theories` and `Theory`'s `declarations`: under `Recall` a session's
theories stand under `theories:` and a theory's children under
`declarations:` where the node is at depth 0 or 1, and at depth 2 its
children follow its line directly unless a message block stands above
them; in a quickview a `Session`'s theories stand
under `theories:` only where it wrote its fields, at a focus whose
fields the agent's context lacks, and otherwise follow its line
directly; a theory's children stand under `declarations:` when its
fields or a message block stand above them.
