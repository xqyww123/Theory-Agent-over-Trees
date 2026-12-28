(*  Title:      Isabelle_Std/ML/TAT_Proof_Obligation.ML

The ML half of the plugin's `Proof_Obligation` (isabelle_theory_agent/std/common.py;
docs/node_classes/COMMON.md §3): the goal a class's command opens, admitted and never
proved in the tree, with the class's commands after the admission; the proof
construction, AoA's standard entry on each goal of a list; the proof check, a proof
replayed on each; the compile's writer of a tree's store.
*)

signature TAT_PROOF_OBLIGATION =
sig
  val register :
    {name : string,
     message : 'm MessagePackBinIO.Unpack.unpacker,
     open_goal : 'm -> Toplevel.state -> (Toplevel.state * 'a) TAT_Framework.answer,
     after_admission : 'm -> Toplevel.state -> (Toplevel.state * 'b) TAT_Framework.answer,
     records : ('a * 'b) MessagePackBinIO.Pack.packer} -> theory -> theory
    (*registers a class's evaluation callback (COMMON.md §3), built from the
      callback's name, the message's unpacker, the class's two steps -- each a
      function of the message -- and the packer of what they yield.  The
      arguments are the input slot and the resulting slot of the operation the
      goal opens on, with `goal_state` between them, and the message.
      `open_goal`, from the input state to the state with the goal
      open and what the class records -- refused with messages when the
      command, or a check the class makes on the open goal, refuses the input
      -- runs under `operation'` into `goal_state`; then, as one operation
      into the resulting slot, the half of `sorry` that ends a toplevel goal
      and `after_admission`, from the admitted state -- refused with messages
      when a command of the class's after the admission refuses.  The answer is
      `Refused` with the messages, or `Accepted` with the goal's `goal_hash`,
      none where it has no subgoal, and the pair of what the two steps
      yielded, packed by TAT_Framework.pack_answer: on the wire [[msgs], nil]
      or [[], [hash or nil, [a, b]]].  When either operation answers
      `Refused`, `goal_state` is emptied -- the framework releases it only
      when the operation goes from written to unwritten, which a failed run
      is not, so the goal `open_goal` opened would stand there -- and
      the resulting slot is written only when both answer `Accepted`; an
      interrupt in a step is read as `operation'` reads it (MODULE_STRUCTURE
      §2.5); a Bug is re-raised*)
  val admit : Toplevel.state -> Toplevel.state TAT_Framework.answer
    (*the admission, `apply_transition` of the half of `sorry`, which the
      callback applies and a step may try on a state of its own*)
  val decide :
    {probe : ''v,
     command : ''v -> Toplevel.state -> Toplevel.state TAT_Framework.answer,
     needed : Toplevel.state -> ''v TAT_Framework.answer} ->
    Toplevel.state -> (Toplevel.state * ''v) TAT_Framework.answer
    (*what a command runs with, decided on a probe (COMMON.md §3, §5):
      `command` run with `probe`, `needed` asked of the probe's state; where it
      answers `probe`, the probe's state is kept, otherwise `command` runs again
      with the answer; yields the state and the value, a refusal the refusal.  A
      value given beforehand, such as a recorded choice, is the probe.
      `LiftDefinition`'s `(code_dt)` (LIFT_DEFINITION.md §6),
      `Theorem`'s attributes (THEOREM.md §6)*)

  type goal = Proof.context * thm
  type product = string * int * int
  type setup =
    MiniLang_Agent_Plugin.task * (string * string list) option * (string * string) list * bool
  val no_setup : setup
    (*AoA's `usual` task and nothing else, the twin of the Python side's NO_SETUP*)
  val unpack_product : product MessagePackBinIO.Unpack.unpacker
  type switches = bool * bool
    (*the conversation's experience switches, reading and saving formalization
      experiences (docs/CONFIGURATION.md), which every construction takes*)
  val unpack_switches : switches MessagePackBinIO.Unpack.unpacker
  val goal_of : Toplevel.state -> goal
    (*the goal a state with a toplevel goal open holds: the Proof.state's context
      and goal*)
  val owed_goal : Toplevel.state -> goal option
    (*that goal; none where it has no subgoal, which is owed no proof (COMMON.md §3)*)
  val goal_hash : goal -> string
    (*the goal's hash as `stored_proof` computes it in a build, its hex: the key
      a compiled proof is stored under (COMMON.md §3)*)
  val construct_each : switches -> (goal * setup) list -> unit -> MessagePackBinIO.Pack.raw_packer option
    (*the construction loop (COMMON.md §3), a job's work for fork_job: each
      goal's construction in turn under its setup and the switches, stopping at the first
      goal it does not prove; its report on the wire ["proofs", [proof, ...]], one
      per goal in order, or ["failed", [index, reason, message]], the index the
      number of proofs made before it, the reason nil for an error*)
  val check_each : (goal * product option) list -> unit -> MessagePackBinIO.Pack.raw_packer option
    (*the check loop (COMMON.md §3), a job's work for fork_job: every goal's
      stored proof replayed in order, a goal without a proof failing; the first
      that yields no theorem is one empty error*)
end

structure TAT_Proof_Obligation : TAT_PROOF_OBLIGATION =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the half of `sorry` that ends a toplevel goal (Isar_Cmd.global_skip_proof)*)
val admit_transition =
  TAT_Framework.transition "sorry" |> Toplevel.end_proof Proof.global_skip_proof

val admit = TAT_Framework.apply_transition admit_transition

fun decide {probe, command, needed} st =
  command probe st |> TAT_Framework.bind_answer (fn st' =>
    needed st' |> TAT_Framework.bind_answer (fn v =>
      if v = probe then Accepted (st', v) else command v st |> TAT_Framework.map_answer (rpair v)))

type goal = Proof.context * thm

fun goal_of st =
  let val {context, goal, ...} = Proof.goal (Toplevel.proof_of st)
   in (context, goal) end

fun owed_goal st =
  let val goal = goal_of st
   in if Thm.no_prems (#2 goal) then NONE else SOME goal end

(*the hash of every subgoal, which the bare `stored_proof` looks its record up by*)
val goal_hash = Hasher.hex o Hasher.all_goals

(*the body of a class's evaluation callback: `register`'s contract; each
  step is applied to the message inside its operation, so that whatever the
  step does on the message is the operation's too; the goal, where one is
  owed, hashed inside the first*)
fun evaluate (input, goal, result) open_goal after_admission message =
  let
    val answer =
      TAT_Common_Nodes.operation' goal (fn () =>
        open_goal message (#get input ())
        |> TAT_Framework.map_answer (fn (st, a) => (st, (Option.map goal_hash (owed_goal st), a))))
      |> TAT_Framework.bind_answer (fn (hash, a) =>
          TAT_Common_Nodes.operation' result (fn () =>
            admit (#get goal ()) |> TAT_Framework.bind_answer (after_admission message))
          |> TAT_Framework.map_answer (fn b => (hash, (a, b))))
    val _ = (case answer of Refused _ => #put goal NONE | Accepted _ => ())
  in answer end

fun register {name, message, open_goal, after_admission, records} =
  TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
    {name = name,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackTuple4 (#slot_unpacker env, #slot_unpacker env, #slot_unpacker env, message),
     ret_schema = TAT_Framework.pack_answer (packPair (packOption packString, records)),
     function = fn (input, goal, result, m) =>
       evaluate (input, goal, result) open_goal after_admission m,
     timeout = NONE})

(*the product on the wire (COMMON.md §3): the method text and the two times of
  its replay in milliseconds, thread CPU then wall, as the store orders them*)
type product = string * int * int
val pack_product = packTuple3 (packString, packInt, packInt)
val unpack_product = unpackTuple3 (unpackString, unpackInt, unpackInt)

(*what a goal's construction comes to (COMMON.md §3): the proof, or the agent's
  give-up -- AoA's reason, `refute`, `surrender`, `resource_exhausted`,
  `resource_unavailable` or `technical_failure`, and the message the class
  prints under its header: for a refutation or a surrender the agent's own
  words, AoA's detail; for the other three AoA's `give_up_message`, the `aoa`
  method's rendering -- the banner over the detail, the banner alone when the
  detail is empty*)
datatype construction = Proof of product | Gave_Up of MiniLang_Agent_AoA.reason * string

fun gave_up (reason, detail) =
  Gave_Up (reason,
    if reason = "refute" orelse reason = "surrender" then detail
    else MiniLang_Agent_AoA.give_up_message reason detail)

(*the setup of a goal's construction (COMMON.md §3; DEFINE.md §7): the task, AoA's
  `usual` or a class's; the goal hint -- its text and its whole_prop patterns --
  or none; the tactic whitelist, each a method name and its interpretation, every
  entry shown in the prompt; whether the goal is kept as it stands, AoA's
  automatic Intro not inserted on it*)
type setup =
  MiniLang_Agent_Plugin.task * (string * string list) option * (string * string) list * bool

val no_setup : setup = (MiniLang_Agent_AoA.usual, NONE, [], false)

(*the setup as the Python side sends it, the task built: its name and its
  payload, a pair of string lists, or none for `usual`*)
val unpack_setup =
  unpackTuple4
    (unpackOption (unpackPair (unpackString, unpackPair (unpackList unpackString, unpackList unpackString))),
     unpackOption (unpackPair (unpackString, unpackList unpackString)),
     unpackList (unpackPair (unpackString, unpackString)),
     unpackBool)
  >> (fn (task, hint, tactics, kept) =>
       ((case task of
          NONE => MiniLang_Agent_AoA.usual
        | SOME (name, payload) =>
            {name = name, payload = packPair (packList packString, packList packString) payload}),
        hint, tactics, kept))

(*the call's declarations on the goal's proof context, for the call alone,
  through the ML entries AoA exports for a caller holding a context; the task
  AoA resolves in the goal's theory, where TAT_Std registers the plugin's.  The
  goal kept as it stands is an auto-Intro hook answering No_Intro on exactly the
  call's leading goal -- the sequent's first premise, the term the decision
  compares (AUTO_INTRO_DECISION.md §2) -- so that the goals a method derives
  keep their automatic Intro; and the call runs without AoA's split segment
  (AoA_auto_split false), which could rewrite that goal before the decision
  sees it*)
fun declared ((_, hint, tactics, kept) : setup) (ctxt, sequent) =
  ctxt
  |> (if kept then Config.put AoA_auto_split false else I)
  |> (case hint of
        NONE => I
      | SOME (text, patterns) =>
          Context.proof_map (Agent_Hint.add_goal_hint {text = text, whole_prop = patterns, subterm = []}))
  |> (if null tactics then I
      else
        Context.proof_map (MiniLang_Agent_AoA.add_tactics
          (map (fn (name, interpretation) => (name, {interpretation = interpretation, in_prompt = true})) tactics)))
  |> (case (kept, Thm.prems_of sequent) of
        (true, goal :: _) =>
          Context.proof_map (Auto_Intro.add_hook (\<^unchecked_name>\<open>TAT.Proof_Obligation.construct\<close>, fn _ => fn g =>
            if g aconv goal then SOME Auto_Intro.No_Intro else NONE))
      | _ => I)

type switches = bool * bool

val unpack_switches = unpackPair (unpackBool, unpackBool)

(*a switch off puts AoA's option off for the call; one on leaves it alone, so a
  theory's own declaration still holds*)
fun switched ((read, write) : switches) =
  (if read then I else Config.put MiniLang_Agent_AoA.AoA_enable_read_memory false)
  #> (if write then I else Config.put MiniLang_Agent_AoA.AoA_enable_write_memory false)

(*one construction: one call of AoA's standard entry on the goal, under the
  call's setup and the conversation's switches, no proof store read or written;
  the proof, or the agent's give-up with its reason.  The engine's own failure
  is the error `method_error` renders it as; any other Auto_Fail is re-raised.
  Sync raises them at the call, the join joins a value*)
fun construction switches ((ctxt, sequent) : goal, setup as (task, _, _, _) : setup) =
  let val (fut, _) =
        MiniLang_Agent_AoA.hammer_or_AoA'
          {fact_override = Sledgehammer_Fact.no_fact_override, proof_id = NONE,
           hammer_timeout = NONE, async_mode = Phi_Sledgehammer_Solver.Sync,
           read_store = SOME false, write_store = SOME false,
           task = task, user_operations = []} (declared setup (ctxt, sequent) |> switched switches) sequent
      val (times, text) = Future.join fut
      val (cpu, wall) = Phi_Proof_Store.ms_of_times times
  in Proof (text, cpu, wall) end
  handle MiniLang_Agent_AoA.Agent_Give_Up (reason, detail, _) => gave_up (reason, detail)
       | exn as Phi_Sledgehammer_Solver.Auto_Fail _ => MiniLang_Agent_AoA.method_error exn

(*an error at a goal is that goal's failure, its messages read as fork_job reads
  them; an interrupt, which is the job's, and a Bug are re-raised for fork_job*)
fun construct_each switches goals () =
  let
    fun failed proofs (reason, message) =
      packPair (packString, packTuple3 (packInt, packOption packString, packString))
        ("failed", (length proofs, reason, message))
    fun loop proofs [] = packPair (packString, packList pack_product) ("proofs", rev proofs)
      | loop proofs (goal :: rest) =
          (case Exn.capture_body (fn () => construction switches goal) of
            Exn.Res (Proof proof) => loop (proof :: proofs) rest
          | Exn.Res (Gave_Up (reason, message)) => failed proofs (SOME reason, message)
          | Exn.Exn exn =>
              if TAT_Framework.interrupted exn orelse is_some (TAT_Framework.bug_message exn) then Exn.reraise exn
              else failed proofs (NONE, cat_lines (TAT_Framework.messages_of_errors (Runtime.exn_messages exn))))
  in SOME (loop [] goals) end

(*the proof construction (COMMON.md §3): the goals, each the slot that holds it
  with its setup, and the conversation's switches -- one goal for a
  Proof_Obligation, one per open obligation for a Define (DEFINE.md §7) --, the
  construction loop as the job's work, which is not run again after a breakdown: a
  run may have cost a long AoA session.  AoA's Python half is served by this
  process: the plugin's package imports it.*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = []} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Proof_Obligation.construct\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema =
      unpackPair (unpackPair (unpackList (unpackPair (#slot_unpacker env, unpack_setup)), unpack_switches),
                  #run_unpacker env),    (*`Job._send`'s (args, run)*)
    ret_schema = packUnit,
    function = fn ((goals, switches), run) =>
      let val goals = map (apfst (fn slot => goal_of (#get slot ()))) goals in
        #fork_job env {run = run, retry = false, work = construct_each switches goals}
      end,
    timeout = NONE}))

(*one stored proof replayed on its goal by auto_sledgehammer's replay_record, as
  AoA and `stored_proof` replay one: a goal state out is true; none -- or no
  proof -- false, the replay saying only that it failed; an interrupt is
  re-raised for fork_job to read (MODULE_STRUCTURE §2.4);
  anything else the replay raises is a bug, logged by replay_record at its site
  "store replay", and ends the conversation*)
fun replays ((ctxt, sequent), SOME (text, cpu, wall)) =
      (case Exn.capture_body (fn () =>
              Phi_Sledgehammer_Solver.replay_record (ctxt, sequent) (Phi_Proof_Store.times_of_ms (cpu, wall), text)) of
        Exn.Res replayed => is_some replayed
      | Exn.Exn exn =>
          if TAT_Framework.interrupted exn then Exn.reraise exn
          else raise TAT_Framework.Bug ("the proof check's replay raised: " ^ Runtime.exn_message exn))
  | replays (_, NONE) = false

fun check_each goals () = if forall replays goals then NONE else error ""

(*the proof check (COMMON.md §3): the goals, each with its stored proof -- one
  for a Proof_Obligation, one per open obligation for a Define (DEFINE.md §7)
  --, the check loop as the job's work*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = []} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Proof_Obligation.check\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackPair (unpackList (unpackPair (#slot_unpacker env, unpackOption unpack_product)), #run_unpacker env),
    ret_schema = packUnit,
    function = fn (goals, run) =>
      let val goals = map (apfst (fn slot => goal_of (#get slot ()))) goals in
        #fork_job env {run = run, retry = true, work = check_each goals}
      end,
    timeout = NONE}))

(*the compile's writer of a tree's store (COMMON.md §3): the tree's folder, its
  short name and its records in emit order, each a key and a proof, appended to
  the store beside the tree's file under the key, with no hash -- every reader
  finds TAT's records by id; a failed write raises, and ends the compile*)
val _ = Theory.setup (TAT_Framework.register_compile_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]}
  {name = \<^unchecked_name>\<open>TAT.Proof_Obligation.append_proof\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple3 (unpackString, unpackString, unpackList (unpackPair (unpackString, unpack_product))),
    ret_schema = packUnit,
    function = fn (folder, name, records) =>
      let val store = Phi_Proof_Store.store_file (Path.explode folder) name in
        List.app (fn (key, (text, cpu, wall)) =>
            Phi_Proof_Store.append_store_file store
              (key, {hash = NONE, time = Phi_Proof_Store.times_of_ms (cpu, wall), proof = text}))
          records
      end,
    timeout = NONE})

end

end
