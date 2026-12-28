# TAT's configuration

TAT's parameters are Isabelle environment variables named `TAT_…`. Set
one in your own Isabelle settings, `$ISABELLE_HOME_USER/etc/settings`, or
in the environment `isabelle` is started in: Isabelle loads its settings
at every start, and TAT reads the variables when a conversation or a
compile starts. TAT's own `etc/settings` lists every parameter as a
commented-out line, to copy into your settings.

## 1. The parameters

| variable | values | unset | what it governs | who reads it |
| --- | --- | --- | --- | --- |
| `TAT_CLUSTER` | a file's path, or `none` | `$ISABELLE_HOME_USER/etc/TAT_cluster.yaml`, or `none` when that does not exist | the configuration of the processes that run the jobs (CLUSTER.md); `none` is the defaults. A relative path starts at the directory TAT was started in | the framework, when a conversation starts; a compile uses no cluster |
| `TAT_READ_EXPERIENCE` | `true`, `false` | `true` | whether the AoA runs of construction jobs read stored formalization experiences (AoA's `AoA_enable_read_memory`) | `Isabelle_Std`'s construction jobs (node_classes/COMMON.md §3) |
| `TAT_WRITE_EXPERIENCE` | `true`, `false` | `true` | whether those runs save experiences (AoA's `AoA_enable_write_memory`), and whether the agents have the tool `write_experience` (WRITE_EXPERIENCE.md) | the same, and `Isabelle_Std`'s tool |

An empty value is taken as unset. A switch set to `false` turns its AoA
option off for those runs; `true` leaves the option as the goal's theory
declares it, which is on unless the theory declares it off.

Every `TAT_` variable in the environment TAT starts in is TAT's: the
agent client inherits that environment, so a variable meant for the
client does not begin with `TAT_`. The variables TAT sets for its own
processes are passed over: `TAT_HOME`, the component's home, which TAT's
`etc/settings` sets, and `TAT_LAUNCH` and `TAT_WORKER_PLACE`
(MODULE_STRUCTURE §4.7).

## 2. The refusals

The Python side checks the variables, then the file that `TAT_CLUSTER`
names (CLUSTER.md §4), before taking the working-directory lock, creating
logs or opening the store. The launcher may already have created the
directory and `TAT.sqlite`. A refusal of the variables lists one fault per
line: the unknown names, then each bad value, then any forbidden
combination, checked once every value is good. For example:

```
TAT does not know the environment variables TAT_MAX_JOBS and TAT_READ_EXPERIENCES.
TAT requires TAT_READ_EXPERIENCE to be true or false, but it is 1
TAT requires TAT_WRITE_EXPERIENCE to be true or false, but it is yes
```

```
TAT does not know the environment variable TAT_MAX_JOBS.
```

```
TAT_READ_EXPERIENCE = false requires TAT_WRITE_EXPERIENCE = false: saving an experience shows the stored ones that overlap with it.
```

## 3. Reading the values

The Python side reads them, once per start (MODULE_STRUCTURE §4.6), into
`Conversation.configuration`, a frozen `configuration.Configuration`
with a field per parameter, its value typed; a plugin reaches it through
the conversation (PLUGIN_SYSTEM §1). They come from the RPC host's own
environment, or, for a compile and for a conversation an Isabelle process
begins (ARCHITECTURE §9), from that process's, which sends every `TAT_`
variable it has. The Isabelle side reads none: a value its code needs
travels in a callback's arguments.

## 4. The semantic search

Searches by meaning are the semantic engine's (`Semantic_Embedding`), and
so are their settings: none begins with `TAT_`. They go into the same
`$ISABELLE_HOME_USER/etc/settings`. Two matter:

- `EMBEDDING_API_KEY`: the key of the embedding service. With the default
  service no search by meaning works without it.
- `RERANKER_MODEL`: a second model that puts the results in a better order.
  `Codex.gpt-6-luna` is reached through an installed Codex and its ChatGPT
  login, `Qwen/Qwen3-Reranker-8B` through the default embedding service
  and its key. Unset, there is no reranking.

The engine's `README.md` describes them all (§5).
