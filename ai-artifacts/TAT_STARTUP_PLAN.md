# How a conversation starts, where the major runs, and the watchdog: plan

Status: revision 3, 2026-12-23. Of §11, phases A and B are implemented.
Reviewed twice; the second review (Workflow `wf_3c9d7a99-be0`) accepts it with
the fixes written in here, which a further reader has checked. It carries out
CLUSTER_PLAN_2.md §10.0 item 7. §13 lists where it departs from an earlier
decision. Nothing in it waits for the owner.

Terms are CLUSTER_PLAN.md §3's. In short: the **launcher** is the JVM
behind `isabelle TAT` and `isabelle TAT_mcp`; the **RPC host** is the
Python process the conversation runs in; the **major** is the Isabelle
that holds every node's state, worker id 0; a **servant** is any other
**worker**; the **watchdog** is one Python program per machine, the parent
of that machine's workers.

Jobs, placement, replay, the configuration's syntax and each driver's
machines are CLUSTER_PLAN.md's.

## 1. Today

- The launcher checks the working directory and the session layout,
  builds the base heap when needed, starts one Isabelle process itself,
  loads TAT's theory through `PIDE_Loader`, and sends the protocol command
  `TAT.start` (`TAT_Process.launch`, src/scala/tat.scala).
- That Isabelle loads the plugins' theories and calls `launch_TAT`
  (`TAT_Framework.start`). With `RPC_Host` unset it first starts the RPC
  host, which exits the moment that Isabelle goes (`attached_lifeline`,
  Isabelle_RPC's rpc.py); with it set, it dials a host started elsewhere.
- The conversation is built from that call's connection (toplevel.py):
  configuration, lock, log, ending object, `Conversation`, store, plugins,
  `Forest`, server.
- The launcher hears `TAT.log_directory`, `TAT.serving` and `TAT.finished`
  as protocol messages of its Isabelle.

## 2. The processes

```
isabelle TAT (launcher, JVM)
├── the agent client
└── the RPC host (Python)                       the conversation
    ├── the watchdog of its own machine         under every driver that has a worker there
    │   ├── isabelle TAT_worker  (JVM + Poly/ML)    the major
    │   └── isabelle TAT_worker  …                  servants
    └── ssh, Slurm, a cloud's API  →  a watchdog on each other machine, its workers under it
```

Who learns of whose end, and how:

| who ends | who learns | how |
| --- | --- | --- |
| the launcher | the RPC host | end of file on its standard input |
| the RPC host | the launcher | end of file on the host's standard output |
| the RPC host | every watchdog, every worker | its connection closes |
| a worker | its watchdog; the RPC host | its child exits; the connection closes |
| a watchdog, a machine, the network | the RPC host | the watchdog's connection closes, by TCP keepalive (§6) when nothing closes it |
| the network, seen from the machine | the watchdog | TCP keepalive on its own connection |

Every conversation has one JVM more than today, the launcher's, which no
longer holds the Isabelle. The JVM of a running `isabelle TAT_mcp`
occupied 1.4 GiB on 2026-12-23 (two of them, Isabelle2026).

## 3. The launcher and the RPC host

### 3.1 The launcher's part

`isabelle TAT` and `isabelle TAT_mcp` keep their command lines and
MODULE_STRUCTURE §5's steps 1 to 3 up to the check of the session layout.
Then they start the RPC host in place of an Isabelle:

- The command is `<python> -m isabelle_theory_agent.host <log>`, `<python>` as
  Isabelle_RPC chooses it (`ISABELLE_RPC_PYTHON`, else `python3`, else
  `python` on the path; RPC.ML, `python_cmd`).
- It is started by a plain `ProcessBuilder`, as the client is: Isabelle's
  `Bash.process` kills its process within about a second when the JVM ends
  (bash.scala, `terminate`), which would cut the ending short.
- The environment is the launcher's, with `TAT_LAUNCH` added: one JSON
  object with `working_directory`, `port`, `client`, `logic` (the base
  heap), `directories` (`-d`, absolute), `options` (`-o`, as given) and
  `plugins` (from `TAT.sqlite`).
- Standard error goes to the host's log, a file of its own under
  `$ISABELLE_HOME_USER/log/`, of which the launcher prints
  the last 20 lines when the host fails (§3.3).

### 3.2 The channel

- **The host's standard input is the launcher's life.** The launcher
  writes to it only the answer to `build_base_heap`. End of file means
  that the launcher ends the conversation or is dead. SIGTERM and SIGHUP
  to the host mean the same: stopping a systemd scope, ending a login
  session or shutting the machine down signals every process. The host
  installs both handlers before step 6 of §4.
- **The host's standard output carries messages**, one JSON object a line:

| message | the launcher |
| --- | --- |
| `{"log_directory": <path>}` | prints `Log: <path>` and follows it (LOGGING.md §7) |
| `{"build_base_heap": true}` | runs today's `Build.build_logic`; when it succeeds, writes one line to the host's standard input |
| `{"line": <text>}` | prints it: the cluster's line at the start (CLUSTER_PLAN.md §14, T4), the waiting line (§8) |
| `{"machines": [<labels>]}` | keeps the last one, prints nothing |
| `{"serving": {"url", "agent_directory", "launch_arguments"}}` | prints the URL; under `TAT` starts the client |
| `{"ending": {"code", "messages"}}` | the conversation's end, with what `TAT.finished` carries today; recorded unless an end is already recorded; then §3.3 |
| `{"cleaning_up": true}` | prints §12's line |

- `machines` lists what would stay running if the RPC host died now: a
  cloud driver's VMs, each from before the request that creates or starts
  it until the cloud has accepted its stop or deletion, by its name until
  its label is known. `Cloud_Driver` sends the whole list at every change.
  The other drivers never send it: their watchdogs end by themselves
  (§7.6).
- The host's first acts, once TAT is imported, are `os.setsid()`, so that a
  signal to the
  terminal's process group never reaches it or its children, and moving
  both ends of the channel to descriptors its children do not inherit,
  descriptor 0 then being `/dev/null` and descriptor 1 the host's log. So no
  stray print enters the channel, and no child holds it open.
- A message to a launcher that is gone is dropped, so no step of the
  ending depends on it.
- The RPC library logs to the same file.

### 3.3 The end, seen from the launcher

The launcher keeps the first of two events, as today: the conversation's
end or the client's exit. Whichever comes first:

1. It ends the client if it still runs (`CLIENT_BOUND`, as today).
2. It prints the messages of the end.
3. It closes the host's standard input.
4. It reads the channel to its end, with no bound, printing the clean-up
   line.
5. It exits by today's rule: the client's code, or the end's.

- **`The cluster is cleaned up.`** is printed when `cleaning_up` came, the
  host exited 0 and the last `machines` is empty.
- **An interrupt at the terminal.** While a client runs it is the
  client's. With no client it is the conversation's end, `Interrupt` and
  exit 2 as today. Once the end has begun, an interrupt SIGKILLs the RPC
  host's process group, the channel is read to its end, which is immediate,
  and the tool exits 2; every watchdog then ends its machine's processes by itself.
- **`Exiting without cleaning up; …`** is printed whenever the channel has
  ended and the last `machines` is not empty: after such an interrupt,
  after a host that died, after a deletion the cloud refused. Under the
  other clusters nothing stays running, and it is never printed.
- **A base heap that does not build**, or an interrupt during its build,
  is an end of the launcher's own: `Failed to build Isabelle/<BASE>`,
  exit 2 as today.
- **SIGTERM or a hangup** runs steps 1, 3 and 4 in the JVM's shutdown
  hook. A launcher killed outright leaves the host its end of file, and
  the host ends the conversation alone.
- **A host that ends without `ending`**, or cannot start, is the end
  `TAT's RPC host terminated: <rc>` followed by the last lines of its
  standard error, exit 2. One that ends non-zero after `ending`, other
  than by the launcher's SIGKILL, prints that line as well, and the
  recorded end stands.

### 3.4 `RPC_Host`

- `isabelle TAT` and `isabelle TAT_mcp` always start their own RPC host. It
  listens on 127.0.0.1 at a port the system assigns. In the Isabelle-first
  order it listens where that Isabelle dialled.
- What a watchdog or a worker dials:
  - on the RPC host's own machine, that listener, at the address it is open
    on, or 127.0.0.1 when it is open on every address;
  - on another machine, CLUSTER_PLAN.md §11.4.
- TAT reads neither `RPC_Host` nor `RPC_Listen` from its environment: they
  say what an Isabelle dials and where an RPC host started by hand listens.
  TAT sets `RPC_Host` for every watchdog and worker it starts, over an
  inherited one.

### 3.5 `isabelle TAT_compile`

- It keeps starting its own Isabelle: a compile has no agent, no cluster
  and no major. Of §4's step 1 it reads the `TAT_` variables alone.
- `TAT.start` goes, and `TAT.serving` whole: the callback, its protocol
  message and the launcher's handler. `TAT.compile`, `TAT.log_directory`
  and `TAT.finished` stay for the compile.
- The launcher's code for the end, the exit code and the interrupt is
  written once, the source of its events — the channel, or protocol
  messages — a parameter.

## 4. The start, step by step

The RPC host makes these steps in both orders (§4.2).

1. The `TAT_` variables and the cluster configuration are read and
   checked (`cls.check`), and the RPC host's own listener is opened. A
   refusal is a `TAT_StartupError`, exit 2; nothing has been touched.
2. The working directory's lock.
3. The log directory, told to the launcher at once, and the `Log`.
4. The ending object.
5. The `Conversation`; the store opened; the MCP port bound. Every refusal
   that needs no Isabelle has now been made.
6. The driver made, then `driver.provision()`: the major is **adopted**
   (§4.2) or **started**, with whatever else the driver starts at once.
7. The major connected (§5.2): the plugins' Python packages, the `Forest`.
   The packages are loaded in a thread (`asyncio.to_thread(plugin.load,
   …)`), so that the RPC host goes on answering the other workers.
8. The tools and the server built, the client's files written.
9. Under a fixed preset, every servant connected (§8).
10. The server accepts, its port is written into the lock, and the
    launcher is told that TAT serves.

`toplevel.py` keeps its context managers, one more between the first two:

- `conversation()` is steps 2 to 5 without the port, given the
  `Configuration` that step 1 read;
- `with_major()` is steps 6 and 7; its exit does §9's steps 2 to 4;
- `served()` enters `conversation()`, binds the port, enters
  `with_major()`, then does steps 8 to 10.

A compile enters `conversation()` alone, its store read-only, then loads
the plugins and the `Forest` by the one function that step 7 also calls.

**An end before serving.** The start's long waits run through
`Ending.spawn`: `driver.provision()`, the major connected, the plugins'
import, every servant connected. Entering the ending cancels them, and the
start raises what ended the conversation. The launcher's end of file and a
worker's loss enter the ending as they do while TAT serves. `with_major()`
is entered before `provision` starts anything; its exit enters the ending
for whatever escaped and waits for the cancelled tasks. Before step 4
nothing has been started, and an end of file simply ends the host.

### 4.1 What the `Conversation` no longer holds

- It is made without a connection. `Conversation.connection` answers the
  major's, `driver.major._connection`; in a compile, which has no driver,
  the connection of the compile's own Isabelle.
- `isabelle_driver.call` and a library's `Connection.callback` go through
  it as today, the `callback_handler` being set when the major connects.
- The `start` record of LOGGING.md §4 is written before the major is
  there, so it no longer names the Python packages; `plugins_loaded`
  names each kind's.

### 4.2 The two orders

- **The RPC host first**: `isabelle TAT` and `TAT_mcp`. The steps run in
  `isabelle_theory_agent.host`, and the major is always started.
- **An Isabelle first**: any Isabelle that calls `TAT_Framework.start` (a
  REPL, a user's session). The steps run in its `launch_TAT` call.
  - It is adopted as the major when the configuration places the major on
    the RPC host's machine and it runs there. It runs there when the
    address its connection comes from is one of that machine's own, which
    is so when a throw-away socket can be bound to it at port 0 (measured
    2026-12-23 on every address of a machine, 127.0.1.1 included).
  - An adopted major's cores are the `threads` it reports, which
    `launch_TAT`'s argument carries. It has no watchdog: TAT did not start
    it.
  - Otherwise it is the launcher's Isabelle: its call stays open for the
    conversation's life, it runs no job, and its end ends the
    conversation.
  - How to start further workers comes from `TAT_LAUNCH` in that
    Isabelle's environment, which reaches Python among the `TAT_`
    variables `launch_TAT` already sends. A configuration that must start
    a worker without it is refused at step 1 (§12).

Both tell the launcher through one interface, `Launcher`, with two
implementations: the channel (§3.2), and the connection of the Isabelle
that called, whether or not it is the major. The second says its lines
with Isabelle_RPC's `Connection.writeln`, so they are ordinary output of
the command that called `TAT_Framework.start`:

- the log directory: the callback `TAT.log_directory`, as today, and the
  line `Log: <path>`;
- a line: itself; serving: `TAT is serving on <url>`;
- `build_base_heap`, `machines`, `cleaning_up`: nothing;
- the end: nothing, since the call itself returns or raises the messages.

## 5. The workers

### 5.1 `isabelle TAT_worker`

One tool for the major and the servants, started by the watchdog alone.
Its options are `-l`, `-d`, `-n`, `-o` and `-P`; `RPC_Host` and
`TAT_WORKER_PLACE` are in its environment.

1. It checks that the base heap is built and up to date and never builds
   it. With `-n` it does not check: the RPC host gives `-n` on its own
   machine, where the launcher has just answered `build_base_heap`.
2. It starts the Isabelle process as `TAT_compile` does and loads TAT's
   theory.
3. It sends the protocol command `TAT.worker` with the plugins' theory
   names. The ML side loads them and calls the remote procedure
   `launch_TAT_worker`, with the callbacks `launch_TAT` has today.
4. It exits 0 when that call returns, and 2 on any failure.

Its standard output is JSON lines for the watchdog: `{"timeout_scale":
<n>}` before the process starts, and `{"failed": [<messages>]}` on a
failure, a heap that is not up to date and a plugin that does not load
included.

### 5.2 `launch_TAT_worker`

`(place, python_packages, threads, log_directory)`; it returns when the
worker is dismissed.

- The place names the conversation, the machine and the worker (§5.3), so
  the RPC host finds the `Worker`. A place nobody awaits is refused.
- `Worker.cores` becomes `threads`, and the worker becomes CONNECTED. The
  Isabelle is not told its worker id: nothing it sends needs it.
- For the major, the conversation then goes on with step 7. A major on
  the RPC host's machine is told the conversation's log directory and
  appends to it as today; every other worker writes its records under
  `$ISABELLE_HOME_USER/log/TAT_worker/`, in a directory named by its start
  time, which it passes in this call and the conversation's log records.

### 5.3 The place

`<conversation>/<machine>/<worker>`, e.g. `tat-3f2a9c/cn-05/1`:

- the conversation's part is derived from the RPC host's machine and the
  working directory, so it is the same at the next start;
- the machine's part is the SSH host, the machine's number under Slurm,
  the VM's name in a cloud, `local` on the RPC host's machine;
- the worker's part is its index on the machine.

A process of a machine carries its place as `TAT_WORKER_PLACE` in its
initial environment: a worker and everything it starts, the whole value;
the watchdog, the value without the worker's part.

### 5.4 Cores

The major is a worker of its machine like any other: the machine's cores
are split among its workers, the major first, unless `major.cores` fixes
its own. Every worker TAT starts has `threads` equal to its cores,
whatever `options` or `-o threads` say. `workers_per_node` in the `major`
entry means what it means on every entry, a cloud's included: servants may
then run beside the major.

## 6. The major

| driver | the major's machine |
| --- | --- |
| `Local_Driver` | the RPC host's |
| `SSH_Driver` | the host the `major` entry names; without one, the RPC host's |
| `Slurm_Driver` | the job's first node |
| `Cloud_Driver` | the RPC host's |

- It is started through the driver's hook `start_workers(workers)`, with
  the servants that start at the same time. On the RPC host's machine
  every driver uses the helper `_start_local`.
- **The base heap** is built only for the RPC host's machine: the first
  call of `_start_local` in a conversation asks the launcher for it
  (`build_base_heap`) before it starts the watchdog. In the Isabelle-first
  order the request does nothing, that Isabelle running on the heap.
  Elsewhere a missing or outdated heap ends the start with `TAT_worker`'s
  text, `… build it there first`; nothing is built on a Slurm login node.
- A worker's command and environment, its `RPC_Host` (§3.4) included, come
  from `_worker_launch`, built from `TAT_LAUNCH` and, on another machine,
  that machine's settings.
- A failed start of the major ends the conversation; no restart applies to
  it. Its plugins or its base heap failing is such a failed start,
  Isabelle's messages its `<reason>`.
- **A lost major.** Every way of learning that the major's connection is
  gone goes through `_lost(major)`, which acts once: a call on that
  connection, and `launch_TAT_worker`, which waits for the worker's
  release or the connection's end (`connection.read()`).
  - `_lost` asks the driver `explain_loss(worker) -> str | None`,
    read-only, within 10 s; only Slurm answers (§10). It asks in a task of
    its own (`Ending.spawn`), since Isabelle_RPC cancels a procedure 3 s
    after its peer closes. Then it enters the ending with the driver's
    line, or else the lost major's. The launcher prints that line without
    a traceback. The agents' line stays `Isabelle is gone`.
  - A call on the lost major, in flight or begun later, never enters the
    ending itself: it waits for the ending and raises what ended the
    conversation.
- **TCP keepalive** finds a dead machine or a cut network: on the RPC
  host's side of every connection from another machine, idle time
  `heartbeat_interval` and probes adding up to `heartbeat_timeout`.
  `TCP_USER_TIMEOUT` is the sum of the two: it bounds data never
  acknowledged, and a smaller value would cut the probes short. The
  watchdog sets the same on its connection.
- The major gets no heartbeat. An operation may hold its connection for
  minutes, so an unanswered one would say nothing, and its watchdog ends
  it when the RPC host is gone (§7.6).

## 7. The watchdog

### 7.1 The program

- `isabelle TAT_watchdog`, a script tool of TAT's component
  (`lib/Tools/TAT_watchdog`, `ISABELLE_TOOLS` in `etc/settings`) running
  one Python file with the standard library alone, under
  `ISABELLE_RPC_PYTHON`, else `python3`.
- It takes no option. Its environment holds `RPC_Host` (§3.4) and
  `TAT_WORKER_PLACE`, its machine's place; everything else comes from the
  RPC host (§7.2).
- Its log is a file under `$ISABELLE_HOME_USER/log/`; its workers'
  standard error goes there too. Logs older than 7 days are removed, as
  Isabelle_RPC removes an attached host's.

### 7.2 Its connection

The watchdog dials the RPC host and calls the remote procedure
`launch_TAT_watchdog(place, hostname)`. **That call stays open for the
conversation's life**, and everything between the two goes through it:

- **Acceptance.** The RPC host accepts a machine's place once per start,
  and only while it awaits that machine's watchdog. On accepting, the
  procedure writes one message at once (`connection.write`, as
  `attached_lifeline` does), the machine's launch as JSON:
  - the settings of §7.3 to §7.5 and the keepalive's two times;
  - its workers, each with its place, command, environment and whether it
    is the major.

  Until it arrives the watchdog touches nothing and keeps a fixed
  keepalive of its own. Refused, or unable to connect, it exits non-zero,
  having killed and started nothing.
- **A report**: a further message `(0, <report>)` on the connection, which
  the procedure reads with `connection.read()`.
- **An order**: `{"end": <place>}`, written by the RPC host; the watchdog
  ends that worker (§7.5).
- **The call answered**: the machine is no longer needed.
- **The connection closed or timed out**: the RPC host is gone.

Measured on Isabelle_RPC 0.7.0, 2026-12-23: messages sent during a call
arrive in order; the procedure learns of a caller's end within 0.01 s; the
answer arrives afterwards. The library needs no change. The watchdog packs
and unpacks MessagePack for these few shapes itself, a small function.

A machine's launch command that ends before its watchdog is accepted is a
failed start, the last lines of its standard error the `<reason>`. After
the acceptance its end means nothing. Under Slurm one `srun` starts every
machine, and §10 says how each one's end is told.

The reports:

| report | what the RPC host does |
| --- | --- |
| a worker ended: its place, and why, by itself (return code, `failed` messages) or killed for memory (use, limit, its own use) | below |
| memory running out on the major's machine, nothing left to kill | the warning of CLUSTER_PLAN_2.md §10.1 item 12 |

A worker's end:

- The workers of a place end one after the other, and each end gives one
  report. So a report belongs to the first worker the place has had under
  this watchdog whose end is not yet reported.
  - One still STARTING is then LOST (`_lost`), a failed start with the
    cause as its `<reason>`.
  - One still CONNECTED, the report having been read before its
    connection's end, is then LOST with `connection closed`. No order to
    end it follows, and the connection's end changes nothing afterwards,
    since `_lost` acts once.
- The end is counted (§7.7) and recorded in the log.
- A kill for memory while TAT serves adds item 11's warning when the
  report belongs to a worker. A place past `restarts_per_hour` (§7.7) has
  none until it connects; its report goes to the log alone.

### 7.3 Memory

- What is watched is the user's own quota and use: the nearest cgroup up
  from the watchdog's that sets a memory limit, its use less what the kernel
  can take back; with no limit on any level, the machine's `MemAvailable`
  against `MemTotal`. Read every 0.5 s.
  - On cgroup v2 the limit is the lower of `memory.high` and `memory.max`,
    and `active_file`, `inactive_file` and `slab_reclaimable` can be taken
    back; on v1 it is `memory.limit_in_bytes`, and `total_active_file` and
    `total_inactive_file` can be.
- Two thresholds, each the lower of its fraction and the limit less
  2 GiB. Kills are by SIGKILL.
  - `memory_prover_kill_at`, 0.90: the listed provers, largest first, until
    the use without them is below it.
  - `memory_restart_at`, 0.95: when the use without the provers killed is
    still there, the servant using most, with its children; one at each
    reading.
- No reading is taken while a process that the last one killed is still
  ending: its memory comes back only then.
- The major is never killed, nor anything the watchdog did not start.
- On the major's machine, at or above `memory_restart_at` with neither a
  listed prover nor a servant left, it reports once, and again only after
  the use has been 2 GiB below `memory_prover_kill_at`.
- `oom_score_adj`: provers 1000, servants 900, the major's left as it is.

### 7.4 Provers

A process is a prover when its executable's base name is in
`prover_executables` (`eprover`, `vampire`, `SPASS`, `zipperposition`,
`cvc5-bin`, `z3`, `veriT` by default) and its environment holds a place of
this machine. It is killed when

- it uses more than `prover_memory_limit`, 8 GiB; or
- it is older than `prover_time_limit`, 600 s, times its Isabelle's
  `timeout_scale`.

### 7.5 A worker's end

At every end of a worker, one it killed included, and when the RPC host
orders a worker's end:

1. every process of this user whose environment holds the worker's place
   is killed by SIGKILL, rescanning until none is left;
2. the end is reported, and nothing more when it exited 0 (dismissed), or
   when it is the major;
3. otherwise the worker is started again after `restart_backoff`, once
   the memory in use is below `memory_prover_kill_at`. It never gives up.

An order that finds no worker running at its place does nothing.

### 7.6 The watchdog's own start and end

- **Once accepted**, and before it starts a worker, it kills by SIGKILL
  every process of this user whose place is its machine's, alone or
  followed by `/` and more, itself and its ancestors excepted: what an
  earlier run left, its watchdog included.
- **It ends** when its call is answered, when its connection is gone, or
  when no worker runs and none waits to be started again. It waits up to 5 s for
  its workers to end by themselves, does steps 1 and 2 of §7.5 for each, and
  exits 0. Its connection stays open until it exits, so its closing says
  that the machine is clean.
- Without `/proc` (macOS) it starts, ends and restarts workers, and
  watches neither memory nor provers nor leftovers.

### 7.7 Who restarts what

- **The watchdog's connection stands**: the watchdog restarts its
  servants. The RPC host makes the place's next `Worker`, STARTING and
  with a new id, at the moment the old one is LOST, so that the servant
  counts as on its way and an on-demand driver starts no machine in its
  place. Past `restarts_per_hour` it makes one only when the place
  connects.
  - It counts a place's ends by the reports, each end giving one, and
    takes T5's `<n>` from that count. Past `restarts_per_hour` the place
    counts as one that cannot be started until it stays up, so that a
    place that loops still stops TAT (CLUSTER_PLAN.md §9.4).
  - A servant may be lost while its Isabelle still runs: it missed a
    heartbeat, or a step of its replay was refused. The RPC host closes its
    connection and orders its end (CLUSTER_PLAN.md §6.6), and the watchdog
    restarts it like any other.
- **The watchdog's connection is gone, or did not come within
  `start_timeout`**: every worker of the machine is lost. The driver first
  ends what it launched for that machine alone (its `ssh`, a replacement's
  one-node Slurm job, its VM stopped as a released one is); a node of the
  conversation's own job is left alone. Then the preset decides whether to
  start it again, under its backoff and `restarts_per_hour`.

## 8. Before serving

- Under a fixed preset (local, ssh, slurm) step 9 waits, with no bound,
  until every servant is CONNECTED. The on-demand preset waits for the
  major alone.
- Until TAT serves, a worker the start waits for that reaches LOST, for
  whatever reason, ends the conversation (§12's texts); none is restarted.
  A servant the start does not wait for follows the on-demand preset's
  ordinary rule from its first moment.
- `start_timeout` bounds the time from the launch of a machine's watchdog,
  the base heap built — under Slurm, from its job running — to its
  acceptance. After that a start fails only when the worker ends; loading
  the plugins' theories has no bound, as today.
- The waiting line is printed from the moment `provision` has launched,
  whenever its text changes, if a servant is awaited or the major is on
  another machine.

## 9. The ending

What ends a conversation, in either order: everything that does today; the
launcher's end of file; the major's loss; before serving, the loss of a
servant the start waits for.

1. The ending is entered and the calls in flight are answered, as today;
   for the launcher's end of file the line is §12's. The server has
   stopped; then the launcher is told `ending`. An end of file or a signal
   after this is ignored.
2. The jobs are dropped with no hook called. Every worker is RELEASED and
   its call answered, or, when it is still STARTING, its end ordered (§7.2);
   then every watchdog's call is answered.
3. With machines besides the RPC host's own, the launcher is told
   `cleaning_up`.
4. Every watchdog's connection is waited for: it closes when the watchdog
   has cleaned its machine, or by keepalive when the machine is dead or
   cut off. Then `driver.close()` ends what the driver launched: its local
   watchdog, its `ssh` and `srun` processes, killed if they still run; its
   Slurm jobs cancelled; each VM stopped or deleted on its own, a refusal written to
   the log with the cloud's message and stopping no other. No bound under
   `isabelle TAT` and `TAT_mcp`; about 30 s in the other order.
5. The store closed, `ended` written, the lock released.
6. The host lets the requests it is still answering end, a proof agent's
   among them, for at most 30 s; then it ends its own process group, as an
   attached host does, and exits, with 0 when the steps above completed.

An end in §4's steps 1 to 3 is told by `ending`, whose code is the tool's
2; the host itself then exits 0. The lock is held through step 4, so that
no next conversation cleans what this one is still ending.

In the other order the attached host leaves its Isabelle's process group,
with the `ssh` and `srun` it starts, and lets these steps run for up to
30 s when that Isabelle goes; then it ends its own process group and exits
(§11, Isabelle_RPC).

The watchdog of the RPC host's own machine is started in a session of its
own (`start_new_session=True`), so that no signal to the host's group
reaches it: it always sees its connection close, and cleans its machine
(§7.6).

## 10. Slurm

- The driver runs one `srun` as its own child, as `SSH_Driver` runs `ssh`.
  It asks for all `count` nodes at once, the major's included, waits in
  the queue and starts a watchdog on each:

  ```
  srun --label --no-kill --nodes=<count> --ntasks-per-node=1
    --cpus-per-task=<cores_per_node> --hint=nomultithread --time=<time_limit>
    --partition=<partition> --job-name=<conversation> <srun_arguments>
    sh -c 'RPC_Host=<address> TAT_WORKER_PLACE="tat-3f2a9c/$SLURM_PROCID" \
           /path/to/isabelle TAT_watchdog; echo $?'
  ```

  - `<conversation>` is the conversation's part of the place.
  - `--label` puts the machine's number before each line of output, so the
    driver knows whose it is. The last line is the watchdog's exit code.
  - `--hint=nomultithread` makes `<cores_per_node>` physical cores, as under
    every driver. `srun_arguments` may override it.
  - Removed from its environment, which `srun` passes on to every node:
    - `SLURM_JOB_ID`, with which `srun` would start inside that job instead
      of asking for nodes;
    - `ISABELLE_SETTINGS_PRESENT`, `ISABELLE_SITE_SETTINGS_PRESENT` and
      `ISABELLE_IDENTIFIER`, with which a node's `isabelle` would keep the
      login node's settings instead of evaluating its own.
- A machine whose exit code comes before its watchdog was accepted is a
  failed start, its last lines the `<reason>`. When `srun` itself ends
  first, the `<reason>` is `the Slurm job <job id> ended: <state>`.
- The job's id is found by the job's name with `squeue`, one start at a
  time.
- A machine's label is `job <job id>` until its watchdog connects, then
  the node's name, which that call carries.
- Leftover jobs are cancelled by name before the conversation's first
  `srun`, and the conversation's own by `scancel` at the ending.
- `check` asks `srun --test-only`.
- `request_replacement_nodes`: when a node is lost while serving, a
  further one-node `srun` with the same options and the next free machine
  number, a start of the driver's own under `restarts_per_hour`.
- `explain_loss` asks `sacct -j <job id> -o State`; TIMEOUT gives the
  time-limit text.
- To be measured on a real cluster before this part is written; if it
  fails, the nodes are asked for by `sbatch` with a script that calls
  `srun`:
  - `--no-kill` on the job and on the step when a node other than the
    first fails;
  - the labelled output and the exit code when one task of several fails;
  - finding the job's id;
  - `sacct` right after a time limit.
- Not served: a cluster whose administrator forbids or shortens jobs
  without a batch script.

## 11. Work, in order

**A. The new start with the major alone** (needs neither PROOF_TEXT nor a
change of Isabelle_RPC beyond the first item below):
the host entry and the channel; the launcher; `TAT_worker`; steps 1 to 10
with `Cluster_Driver` and `Local_Driver` reduced to the start of workers;
the watchdog without §7.3 and §7.4; the ending. After it `isabelle TAT`
does what it does today.

**B. The watchdog's memory and prover watch.** What the RPC host says of a
servant killed for memory (§7.2: item 11's warning, §12's `<reason>`) comes
with C; the watchdog reports it already, and the log's `worker_ended` holds
the figures.

**C. Servants**, with CLUSTER_PLAN.md: local ones, §8's wait, SSH, Slurm,
the clouds.

**Isabelle_RPC**
(contrib/Isabelle_RPC/ai-artifacts/HOST_LISTEN_AND_UNWIND_PLAN.md):
- for A: `Server.start()`, which tells when the server listens and on
  which port;
- for C: `RPC_Listen`, and `Server.listen(address)`, a further listener
  opened from inside the host; the conversation that opened one closes it;
- the attached host outlives its Isabelle by up to 30 s and answers what
  is in progress.

**The tests** (the author's):
- The harness brings its base heap up to date with `isabelle build -b
  <logic>` within today's `STARTUP` bound, since `TAT_worker` never
  builds. It starts one `isabelle TAT_worker` on its own RPC host, in
  place of `isabelle TAT_mcp`, and hands its connection to each case's
  conversation as an adopted major after `TAT.reset`.
- The Isabelle-first order, one case on that Isabelle: a callback of the
  test plugin calls `TAT_Framework.start` on a thread of its own, on a
  second working directory. The Isabelle is adopted, the URL answers a
  client, and interrupting the thread ends the conversation and frees the
  lock.
- test_launcher.py runs `isabelle TAT` and `TAT_mcp` whole. Each of these
  leaves no process and a free lock: the client's exit; Ctrl-C before the
  client; SIGTERM and SIGKILL of the launcher; SIGKILL of the RPC host; a
  plugin that does not load; a directory already held; a port in use and a
  store of another schema version, no Isabelle started; SIGKILL of the
  major's Isabelle during an operation, the printed line checked.
- With stand-in drivers and no Isabelle: end of file, SIGTERM and SIGHUP
  to the RPC host while the start waits and while another machine is in
  use, each reaching `driver.close()` and freeing the lock; a second interrupt, a SIGKILL of
  the host and a refused deletion, each naming the VM left running.
- The watchdog under pytest against made-up `/proc` and cgroup trees, and
  against a stand-in RPC host and stand-in workers: a second watchdog at a
  place already accepted is refused and the live one untouched; a worker
  ordered to end is killed and started again; a connected worker's report is
  read before and after its connection's end.
- The same-machine test: a server on 0.0.0.0 dialled at 127.0.1.1 counts
  as this machine, a foreign address does not.
- Keepalive with the network cut, once, by hand.

**The documents**: ARCHITECTURE §9, MODULE_STRUCTURE §2.6, §4.6 and §5,
LOGGING.md §4, §5 and §7, CONFIGURATION.md, RENDER_BASELINES §4,
TEST_HARNESS_PLAN.md §1 item 1.

## 12. Texts

Approved, and used here as they are (CLUSTER_PLAN_2.md §10.0 item 7 and
§10.1): `TAT's RPC host terminated: <rc>`; `TAT cannot listen on
<address>: …`; `TAT was started the wrong way for the <cluster>
cluster: …`; the clean-up lines and `Exiting without cleaning up; …`; the
agents' line `TAT has stopped: the user stopped it; …`; `TAT's major
Isabelle process on machine <machine> …` and `Servant <id> on machine
<machine> …`, each with `; TAT stops` and the bracket; the time-limit
text; `isabelle TAT_worker`'s usage text; items 11 and 12.

Approved 2026-12-23; the owner leaves later changes of these four to the
author:

- **The waiting line** (§8). It counts every worker the start waits for,
  the major included:
  - `Waiting for the cluster: <k> of <n> Isabelle processes connected
    [machines up: <labels>; starting: <labels>]`
  - for one: `Waiting for the cluster: <k> of 1 Isabelle process connected
    [machines up: <labels>; starting: <labels>]`
- **`<reason>` of a servant killed for memory before it connected**:
  `killed by TAT's watchdog because memory ran low`.
- **The clean-up line's last clause**, `; machines may then be left
  running`, is printed only when the last `machines` is not empty. Without
  it the line is `Cleaning up the cluster (stopping its servants, releasing
  its machines). Press Ctrl-C to exit now.`
- **`isabelle TAT_watchdog`**, in Isabelle's tool list `for TAT's cluster
  only: run a TAT conversation's Isabelle processes on one machine`, and
  its usage text:

  ```
  Usage: isabelle TAT_watchdog

    For TAT's cluster only: run a TAT conversation's Isabelle processes on
    one machine, and watch their memory and external provers. TAT starts it
    on the machines of its cluster; it is not run by hand.
  ```

`<reason>` when a worker ended before it connected and said nothing:
`Isabelle process terminated: <rc>`, the launcher's words today.

`TAT_worker`'s line in Isabelle's tool list repeats its approved usage
text: `for TAT's cluster only: run one of a TAT conversation's Isabelle
processes`.

The bracket `[machines up: …; starting: …]` lists every machine but the
RPC host's own, the major's included when it is elsewhere. Under the
`local` cluster, which has no other, no line carries it.

## 13. Departures from approved decisions

Items 1 to 6 were judged sound by the second review; items 1 to 8 were
decided by a Fable agent on the owner's order, item 9 by the owner (all
2026-12-23).

1. **The watchdog holds one connection for the conversation's life**, in
   place of one short call per report (2026-12-23). It also takes over:
   - the search over `ssh` for leftovers before each start (item 23), now
     the watchdog's first act once it is accepted, by SIGKILL at once;
   - a worker ending itself when heartbeats stop (the second cluster
     review's A5, the start-up review's A3): the watchdog ends it. So the
     major gets no heartbeat. A servant's heartbeats serve the RPC host
     alone: they find an Isabelle that is alive but hung, whose end it
     then orders;
   - the refusal of a place nobody awaits, before any Isabelle starts.
2. **`start_timeout`** ends at the watchdog's acceptance, not at the
   worker's connection (§8): a plugin loading from source may take
   minutes, and an Isabelle that dies is reported at once.
3. **An interrupt during the clean-up** kills the RPC host, and the
   watchdogs then end their machines' processes. Only cloud VMs can be
   left running.
4. **The store is opened and the MCP port bound before the major is
   started** (§4), where item 7 puts steps 6 to 10 after its attaching:
   neither needs an Isabelle, and a refusal after a Slurm queue would
   waste the allocation.
5. **A call on a lost major waits for the ending** (§6), in place of "on
   the major, as today" in CLUSTER_PLAN_2.md §5.1, which would end the
   conversation before the driver is asked why.
6. **No Isabelle passes `TAT.serving` or `TAT.finished` of a conversation
   to a launcher** (item 7, 2026-10-30): `isabelle TAT` hears both from
   the RPC host, and an Isabelle that began the conversation is told by
   ordinary output and by its call's end.
7. **A restarted servant's next `Worker` is made when the old one is
   LOST** (§7.7), not when the place connects (CLUSTER_PLAN_2.md §5.3).
   Cost: a servant held back for memory counts as on its way for as long
   as it is held.
8. **`Exiting without cleaning up; …` is printed when machines may really
   stay running** (§3.3), not at every second Ctrl-C (item 7,
   2026-11-01).
9. **Slurm: one `srun` as the driver's child** (§10), in place of one
   `sbatch` with a script (2026-10-30); the key `sbatch_arguments` is
   `srun_arguments`. It is still one request for every node, with
   `--no-kill`, and a watchdog that cannot start tells the driver why at
   once. Costs: the clusters §10 does not serve; the nodes must reach
   `srun`'s ports on the login node.

Items 10 to 12 come from phase B's implementation and its review (Workflow
`wf_df150239-41b`).

10. **What counts as memory in use, and as a limit** (§7.3).
    CLUSTER_PLAN_2.md §10.0 item 7 takes back `inactive_file` alone and knows
    `memory.max` alone.
    - The kernel takes back the active file cache too, and `MemAvailable`
      already counts it as free. A mapped file of 0.4 GiB, read three times in
      a cgroup of 0.9 GiB, was counted as in use; TAT's vector store is a
      mapped file of over 20 GiB.
    - At `memory.high` the kernel kills nothing but slows every process of the
      cgroup nearly to a stop. The whole machine's memory was read instead.
11. **After a kill, no reading until the processes killed are gone** (§7.3),
    in place of one servant at each reading. A process of 12 GiB gave nothing
    back for 0.3 s after its SIGKILL, and all of it after 1.2 s, so that the
    next reading would have killed a second servant without need.
12. **Memory running out is reported again only after the use has been 2 GiB
    below `memory_prover_kill_at`** (§7.3), in place of below it. Under a
    limit of 20 GiB both thresholds are the limit less 2 GiB, and a use that
    wavered there was reported twice within a second.
