(*  Title:      ML/TAT_Framework.ML
    Author:     Qiyuan Xu

The framework of TAT's evaluator (docs/MODULE_STRUCTURE.md §2): state slots,
the theory table, the theory loader, running commands, node classes, and the
conversation.  Knows no node class.

A conversation's state slot table, theory table and evaluation jobs are
those of one call of `start` or `worker`, as AoA's state table is one
`IsaMini.AoA` call's (contrib/Isa-Mini/Agent/agent_server.ML:937): `reset`
empties the tables and cancels the jobs when the call ends, and as the
callback `TAT.reset` when a fresh conversation begins within the call
(docs/ARCHITECTURE.md §9); the callbacks are that call's too.  A node class
reaches the conversation only through the `env` handed to its registered
function.
*)

signature TAT_FRAMEWORK =
sig
  (*** Bugs (docs/EXCEPTIONS.md §1) ***)
  exception Bug of string             (*an invariant TAT broke -- the framework's or
                                        a node class's; a callback never turns it
                                        into data*)
  val bug_message : exn -> string option
                                      (*the first Bug in an exception: bare, in a
                                        Par_Exn or in an Exn.EXCEPTIONS; found before
                                        any interrupt the exception holds beside it*)
  val interrupted : exn -> bool       (*an interrupt of either kind: bare, in a Par_Exn
                                        or in an Exn.EXCEPTIONS*)
  val breakdown_message : exn -> string option
                                      (*the one message of a breakdown: bare, or a
                                        Par_Exn that holds nothing else*)
  val retry_breakdown : (unit -> 'a) -> 'a Exn.result
                                      (*runs its argument, and again while it ends in
                                        a breakdown, at most 3 more times, each
                                        breakdown recorded (§2.5); the last result*)

  (*** State slots (§2.1) ***)
  type slot = {
    get : unit -> Toplevel.state,           (*a Bug when the slot holds nothing: a
                                              node runs only after its input is
                                              written (ARCHITECTURE §3.5)*)
    put : Toplevel.state option -> unit     (*NONE deletes*)
  }

  (*** Running commands (§2.4) ***)
  datatype 'a answer = Accepted of 'a | Refused of string list
                                      (*a run's answer: what it was accepted with, or
                                        the messages it was refused with, at least one*)
  val map_answer : ('a -> 'b) -> 'a answer -> 'b answer
  val bind_answer : ('a -> 'b answer) -> 'a answer -> 'b answer
  val pack_answer : 'a MessagePackBinIO.Pack.packer -> 'a answer MessagePackBinIO.Pack.packer
                                      (*[[msgs], nil] or [[], x]: a packer a callback
                                        answering an answer may use*)
  val messages_of_errors : Runtime.error list -> string list
                                      (*the errors as messages, markup stripped*)
  val transition : string -> Toplevel.transition
                                      (*an empty transition of the named command*)
  val apply_transition : Toplevel.transition -> Toplevel.state -> Toplevel.state answer
                                          (*one transition through Toplevel.command_exception,
                                            interactive: accepted with the state, or refused
                                            with messages_of_errors of its error; run again
                                            after a bare breakdown (retry_breakdown), the last
                                            one's message a refusal; a proper interrupt
                                            propagates*)

  (*** Output (§2.4) ***)
  type message = {kind : string, text : string}
                                      (*what was printed on one of the six channels
                                        captured: the kind Isabelle's markup name, the
                                        text markup stripped*)
  val capture : ('a -> 'b) -> 'a -> 'b * message list
                                      (*f x, and what this thread printed meanwhile,
                                        oldest first; captures nest, a message going
                                        to the innermost; when f fails with an error,
                                        what it printed is passed on (output_messages),
                                        and with an interrupt dropped; a run retried
                                        after a breakdown leaves only its last run's*)
  val output_messages : message list -> unit
                                      (*each printed again on its kind's channel: to
                                        the enclosing capture, or where the channel
                                        went before TAT replaced it*)

  (*** Node classes (§2.5) ***)
  type run = {id : int, priority : int}
                    (*one sending of a job's work: the id its reports carry, and
                      its priority in Isabelle's queue*)
  type env = {
    slot_unpacker : slot MessagePackBinIO.Unpack.unpacker,
                      (*reads a slot name off the wire, on this conversation's table*)
    begin_theory : {session_name : string, master_dir : Path.T} ->
                   Thy_Header.header -> Toplevel.state,
                      (*§2.4's, imports resolved through this conversation's tables*)
    end_theory : Toplevel.state -> unit,
                      (*§2.4's, the result put into this conversation's theory table*)
    run_unpacker : run MessagePackBinIO.Unpack.unpacker,
                      (*reads a run off the wire, the second argument of a
                        callback that forks a job*)
    fork_job : {run : run, retry : bool, work : unit -> MessagePackBinIO.Pack.raw_packer option} -> unit
                      (*§2.4's: the work as a Future task, its beginning and its
                        end reported to Python by the remote procedures
                        job_started and job_finished, the end with the
                        product the work yields -- a construction's; an
                        evaluation's yields none; retry: whether the work may be
                        run again after a breakdown*)
  }
  val register_callbacks :
    {python_packages : string list} ->    (*the class's Python half; imported at
                                            conversation start, filling the kind
                                            table (§4.4)*)
    (env -> Remote_Procedure_Calling.callback' list) -> theory -> theory
                                          (*applied once, as `start` or `worker` begins:
                                            what it makes the callbacks share until that
                                            call ends, past a TAT.reset*)
  val register_callback :
    {python_packages : string list} ->
    (env -> ('a, 'b) Remote_Procedure_Calling.callback) -> theory -> theory
                                          (*the one callback of the record*)
  val register_compile_callback :
    {python_packages : string list} ->
    ('a, 'b) Remote_Procedure_Calling.callback -> theory -> theory
    (*a callback a compile's command carries and a conversation's does not;
      made without an env, so it reaches no state slot, theory table or job*)
  val register_theory_setup : (theory -> theory) -> theory -> theory
                                          (*a setup begin_theory applies to every
                                            theory a conversation begins (§2.4); the
                                            file carries nothing of it, so it may only
                                            refuse more: a build reads the file
                                            without it*)

  (*** Conversation (§2.6) ***)
  val start' : string -> theory list -> string -> int -> string -> unit
                      (*the Python procedure that is the conversation, called once
                        its package is loaded; the theories whose ancestries name
                        the node classes; the working directory; the port to serve
                        on; the agent client's name*)
  val start : theory list -> string -> int -> string -> unit
                      (*start' "launch_TAT"*)
  val worker : theory list -> unit
                      (*the same callbacks, held for the conversation of an RPC host
                        that runs already, by its procedure launch_TAT_worker; returns
                        when that host dismisses this Isabelle*)
  val compile : theory list -> string -> bool * string list
                      (*the same theories and working directory, through the Python
                        procedure compile_TAT (docs/COMPILATION.md §5): whether every
                        tree was written, and the report's lines*)
end

structure TAT_Framework : TAT_FRAMEWORK =
struct

(*** Bugs ***)

(*A callback answers every failure of its operation as data, so an exception
  escaping one is a bug by definition (docs/EXCEPTIONS.md §1); this is the
  one TAT raises on purpose -- the framework or a node class -- which a
  callback's exception handling lets through.*)
exception Bug of string

(*A Bug may arrive wrapped: inside the Par_Exn of a parallel computation, or
  inside an Exn.EXCEPTIONS.  One test for `operation`, record_callback
  and fork_job; a Bug beside an interrupt is still a Bug.*)
fun bug_message (Bug message) = SOME message
  | bug_message (Exn.EXCEPTIONS exns) = get_first bug_message exns
  | bug_message exn =
      (case Par_Exn.dest exn of
        SOME exns => get_first bug_message exns
      | NONE => NONE)

(*An interrupt of either kind -- bare, or hidden in the Par_Exn of a
  parallel computation (Par_Exn keeps a breakdown, dropping only a proper
  interrupt) or in an Exn.EXCEPTIONS.  The test of a cancelled job's end, and
  of a replay's.*)
fun interrupted (Exn.EXCEPTIONS exns) = exists interrupted exns
  | interrupted exn =
      Exn.is_interrupt exn orelse
      (case Par_Exn.dest exn of
        SOME exns => exists interrupted exns
      | NONE => false)

(*** Output (§2.4) ***)

(*Six channels are replaced once, when a conversation's callbacks are made,
  with a function that puts the message into the buffer of the capture
  running on its thread, and calls the function it replaced on a thread with
  none: a Future task or a fork starts without one.*)
structure Output_Routing = struct

type message = {kind : string, text : string}

(*this thread's capture buffer, newest first*)
val buffer : message list Unsynchronized.ref Thread_Data.var = Thread_Data.var ()

fun route kind fallback outputs =
  (case Thread_Data.get buffer of
    NONE => fallback outputs
  | SOME msgs =>
      (*total, unlike a YXML parse: a routed output call must never raise*)
      Unsynchronized.change msgs
        (cons {kind = kind, text = Protocol_Message.clean_output (implode outputs)}))

(*Each channel carries Isabelle's own name for it, the kind of its messages:
  urgent output is writeln with an urgent property (isabelle_process.ML), and
  a proof's or definition's result block prints through it
  (proof_display.ML).  Not captured: state_fn -- states are read off the
  states --, error_message_fn -- errors travel as refusals --, and the PIDE
  protocol's status_fn, report_fn, result_fn, system_message_fn and
  protocol_message_fn.*)
val channels = [
  (Private_Output.writeln_fn, Markup.writelnN),
  (Private_Output.writeln_urgent_fn, Markup.writelnN),
  (Private_Output.tracing_fn, Markup.tracingN),
  (Private_Output.warning_fn, Markup.warningN),
  (Private_Output.information_fn, Markup.informationN),
  (Private_Output.legacy_fn, Markup.legacyN)]

(*Idempotent.  init_protocol sets the channels around the protocol loop of
  every process, so a replacement made while a heap is built would not reach
  a process started from it.*)
val installed = Synchronized.var \<^unchecked_name>\<open>TAT.output_routing\<close> false
fun install () =
  Synchronized.change installed (fn true => true | false =>
    (List.app (fn (r, kind) => Unsynchronized.change r (route kind)) channels; true))

(*straight onto the channel, as Output's functions print: legacy_feature's
  prefix is in the text already; writeln goes to writeln_fn, the first of its
  kind*)
fun output_messages msgs =
  List.app (fn {kind, text} => ! (the (AList.lookup (op =) (map swap channels) kind)) [text]) msgs

fun capture f x =
  let
    val msgs = Unsynchronized.ref []
    val result = Thread_Data.setmp buffer (SOME msgs) (Exn.capture f) x
    val printed = rev (! msgs)
  in
    (case result of
      Exn.Res y => (y, printed)
    | Exn.Exn exn => (if interrupted exn then () else output_messages printed; Exn.reraise exn))
  end

(*a function setting the innermost capture's buffer back to what it holds now;
  nothing to set back on a thread without a capture*)
fun checkpoint () =
  (case Thread_Data.get buffer of
    NONE => K ()
  | SOME msgs => let val held = ! msgs in fn () => msgs := held end)

end

type message = Output_Routing.message
val capture = Output_Routing.capture
val output_messages = Output_Routing.output_messages

(*** The log (docs/LOGGING.md §5) ***)

structure Log = struct

(*JSON, enough for one record's line: Isabelle/ML has no JSON of its own*)
datatype json =
  String of string | Int of int | Real of real | Bool of bool |
  Array of json list | Object of (string * json) list

local
  fun escape c =
    (case c of
      #"\"" => "\\\"" | #"\\" => "\\\\" | #"\n" => "\\n" | #"\r" => "\\r" | #"\t" => "\\t"
    | _ =>
        if Char.ord c < 32
        then "\\u" ^ StringCvt.padLeft #"0" 4 (Int.fmt StringCvt.HEX (Char.ord c))
        else str c)
in
  fun string_of (String s) = enclose "\"" "\"" (String.translate escape s)
    | string_of (Int i) = signed_string_of_int i
    | string_of (Real r) = Real.fmt (StringCvt.FIX (SOME 6)) r
    | string_of (Bool b) = if b then "true" else "false"
    | string_of (Array xs) = enclose "[" "]" (commas (map string_of xs))
    | string_of (Object fields) =
        enclose "{" "}" (commas (map (fn (k, v) => string_of (String k) ^ ":" ^ string_of v) fields))
end

fun seconds time = Real (Time.toReal time)

(*a record's `ts`: UTC, to the microsecond*)
fun timestamp () =
  let
    val now = Time.now ()
    val micro = Time.toMicroseconds now mod 1000000
  in
    Date.fmt "%Y-%m-%dT%H:%M:%S" (Date.fromTimeUniv now) ^ "." ^
    StringCvt.padLeft #"0" 6 (LargeInt.toString micro) ^ "Z"
  end

(*One conversation's log: the records made before the Python side has named
  the directory, held latest first; then the file isabelle.jsonl there.  A
  write never raises and reports nothing: what stops it stops the Python
  side too, which reports.*)
datatype state = Held of string list | Writing of Path.T
type T = state Synchronized.var

fun create () : T = Synchronized.var \<^unchecked_name>\<open>TAT.log\<close> (Held [])

(*The process's current log, an empty one from this file's load, so the
  theories a start loads before the conversation begins are recorded;
  `reset` installs a fresh one; a job keeps the one it found at its fork.*)
val current : T Synchronized.var = Synchronized.var \<^unchecked_name>\<open>TAT.log.current\<close> (create ())
fun get_current () = Synchronized.value current
fun renew () = Synchronized.change current (K (create ()))

val never_raising = Event_Log.never_raising (K ())

fun record (log : T) {event, level, data} =
  never_raising (fn () =>
    let
      val line =
        string_of (Object [("ts", String (timestamp ())), ("category", String "isabelle"),
          ("event", String event), ("level", String level), ("data", Object data)]) ^ "\n"
    in
      Synchronized.change log
        (fn Held lines => Held (line :: lines)
          | writing as Writing path => (File.append path line; writing))
    end)

(*the Python side names the directory once it exists (LOGGING.md §5): the
  records held so far go there first*)
fun tell (log : T) directory =
  never_raising (fn () =>
    let val path = Path.append directory (Path.basic \<^unchecked_name>\<open>isabelle.jsonl\<close>) in
      Synchronized.change log
        (fn Held lines => (if null lines then () else File.append_list path (rev lines); Writing path)
          | Writing _ => Writing path)
    end)

end

(*** Breakdowns (§2.5) ***)

(*An interrupt without Isabelle's mark.  Some come again on the same input --
  a thread's stack at its limit --, some do not -- a cancel whose mark was lost
  in a race --, and nothing tells them apart; so what ended in one is run again a
  few times where it may be, and the last breakdown is its failure.*)
fun breakdown_message exn =
  if Interrupt_Family.all_breakdown exn then
    SOME ("Isabelle stopped in the middle of this, without an error message. " ^
      "It probably ran out of stack space; a looping simp rule is a common cause.")
  else NONE

(*e, and again while it ends in a breakdown, up to `runs` runs; the last
  result.  Every breakdown is recorded, in the log given, with the run id for a
  job's work; one of a job TAT has cancelled is the cancel's, and ends the
  loop unrecorded.  What a broken run printed is taken out of the capture
  again before the next.*)
fun run_again log {job, runs, cancelled} e =
  let
    val set_back = Output_Routing.checkpoint ()
    fun record n =
      Log.record log {event = "breakdown", level = "warning",
        data = [("run", Log.Int n)] @ map (fn id => ("job", Log.Int id)) (the_list job) @
          [("message", Log.String ("Isabelle raised Interrupt_Breakdown in run " ^ string_of_int n ^
            " of at most " ^ string_of_int runs ^ "."))]}
    fun loop n =
      (case Exn.capture_body e of
        result as Exn.Exn exn =>
          if Interrupt_Family.all_breakdown exn andalso not (cancelled ())
          then (record n; if n < runs then (set_back (); loop (n + 1)) else result)
          else result
      | result => result)
  in loop 1 end

val max_runs = 4

fun retry_breakdown e =
  run_again (Log.get_current ()) {job = NONE, runs = max_runs, cancelled = K false} e

(*** State slots ***)

type slot = {get : unit -> Toplevel.state, put : Toplevel.state option -> unit}

structure Slots = struct

(*A pure table under a Synchronized.var (EVALUATOR_DESIGN §1.1).  Every
  write is one atomic change over the pure table, so a compound operation
  (copy, batch delete) is ordinary pure code inside one change and no
  locked operation can nest another; a read takes an atomic snapshot.*)
type T = Toplevel.state Symtab.table Synchronized.var

fun create () : T = Synchronized.var \<^unchecked_name>\<open>TAT.slots\<close> Symtab.empty

fun get (slots : T) name =
  (case Symtab.lookup (Synchronized.value slots) name of
    SOME st => st
  | NONE => raise Bug ("State slot " ^ quote name ^ " holds no state"))

fun put' name (SOME st) = Symtab.update (name, st)
  | put' name NONE = Symtab.delete_safe name

fun put (slots : T) name st = Synchronized.change slots (put' name st)

(*the pairs in order, in one change: after each, `dst` holds what `src` holds,
  nothing included -- by construction*)
fun copy (slots : T) pairs =
  Synchronized.change slots (fold (fn (src, dst) => fn tab => put' dst (Symtab.lookup tab src) tab) pairs)

fun delete (slots : T) names = Synchronized.change slots (fold Symtab.delete_safe names)

fun exists (slots : T) name = Symtab.defined (Synchronized.value slots) name

(*a fresh conversation on the same process (docs/ARCHITECTURE.md §9): how
  many it cleared, for the `reset` record*)
fun clear (slots : T) = Synchronized.change_result slots (fn tab => (Symtab.size tab, Symtab.empty))

fun slot (slots : T) name : slot = {get = fn () => get slots name, put = put slots name}

end

(*** Theory table ***)

structure Theories = struct

(*One per conversation (§2.2), the shape of Slots.  `put` keys by the theory
  value's own long name, so the key cannot disagree with the value; it is
  the string §2.3's resolution produces, because begin_theory qualifies the
  name through the same import_name call.  A second write overwrites: TAT
  re-evaluates on every edit (EVALUATOR_DESIGN §3).*)
type T = theory Symtab.table Synchronized.var

fun create () : T = Synchronized.var \<^unchecked_name>\<open>TAT.theories\<close> Symtab.empty

fun lookup (theories : T) name = Symtab.lookup (Synchronized.value theories) name

fun put (theories : T) thy =
  Synchronized.change theories (Symtab.update (Context.theory_long_name thy, thy))

(*delete_safe: a tree whose header failed never stored a value*)
fun delete (theories : T) names = Synchronized.change theories (fold Symtab.delete_safe names)

fun clear (theories : T) =
  Synchronized.change_result theories (fn tab => (Symtab.size tab, Symtab.empty))

end

(*** Theory loader ***)

structure Loader = struct

(*One load at a time (EVALUATOR_DESIGN §6), so that a `theory_loaded`
  record names the load that added the theory.*)
val lock = Synchronized.var \<^unchecked_name>\<open>TAT.thy_load\<close> ()

(*A theory loaded from source through the session's PIDE document
  (PIDE_Loader), one per call by signature: it is loaded only if it and
  every import of it check cleanly, forks included; a failing load raises
  with the nodes' errors.  The record `theory_loaded` (LOGGING.md §4), one
  per theory the load added, each with the load's whole duration, is written
  on both outcomes: the clean nodes of a failing load stay loaded; those of an
  interrupted load, which PIDE_Loader pins after the interrupt has returned, a
  later load records, or none does.

  The import is the one name the Isabelle session layout gives the file
  (EVALUATOR_DESIGN §6): <session>.<short name>, or the short name alone when
  the layout declares it global -- never a path, never a bare non-global
  name, never a qualified name whose short name is global.  Under the empty
  qualifier use_theories' own import_name leaves such a name unchanged, so
  the theory loads under exactly this name.*)
fun load name =
  Synchronized.change_result lock (fn () =>
    let
      val loaded_before = PIDE_Loader.all_theories ()
      val start = Time.now ()
      val result = Exn.capture_body (fn () => PIDE_Loader.use_theories "" Path.current [name])
      val _ =
        Thread_Attributes.uninterruptible (fn _ => fn () =>
          let
            val duration = Log.seconds (Time.now () - start)
            val log = Log.get_current ()
          in
            List.app (fn added =>
                Log.record log {event = "theory_loaded", level = "info",
                  data = [("name", Log.String added), ("duration", duration)]})
              (subtract (op =) loaded_before (PIDE_Loader.all_theories ()))
          end) ()
    in (the_single (Exn.release result), ()) end)

(*The last two steps of EVALUATOR_DESIGN §2's order: the base heap, then a
  load from source -- of a theory whose file the Isabelle session layout
  knows, nothing by path (§2.3), and never under a qualified name whose
  short name the layout declares global (`HOL.Main`): Isabelle would load
  the file a second time as a theory of that name, and a later theory
  importing both dies of the duplicate short name (EVALUATOR_DESIGN §7).
  Also how a theory named to the launcher (§5) is fetched, before any
  conversation -- so no theory table here.  Wording: RENDER_BASELINES.md.*)
fun fetch theory_name =
  let
    val global_short_name =
      Long_Name.is_qualified theory_name andalso
      is_some (Resources.global_theory (Long_Name.base_name theory_name))
  in
    (case PIDE_Loader.lookup_theory theory_name of
      SOME thy => thy
    | NONE =>
        if is_some (Resources.find_theory_file theory_name) andalso not global_short_name
        then load theory_name
        else error ("Fail to load `" ^ theory_name ^ "` because it is not found."))
  end

(*Import resolution in the order of EVALUATOR_DESIGN §2, behind one
  Resources.import_name call (§7).*)
fun resolve theories {session_name, master_dir} (import, _) =
  let val {theory_name, ...} = Resources.import_name session_name master_dir import in
    (case Theories.lookup theories theory_name of
      SOME thy => thy
    | NONE => fetch theory_name)
  end

(*a theory the launcher names (§5), by its SESSION.THEORY name: the guard
  refuses any unqualified name, even a global one fetch alone would load,
  with the launcher's own sentence.  import_name supplies Isabelle's own
  refusals of a `.thy` suffix and of a path-shaped name.*)
fun fetch_named name =
  if Long_Name.is_qualified name
  then fetch (#theory_name (Resources.import_name "" Path.current name))
  else error ("The plugin theory must be fully qualified (SESSION.THEORY), but provided " ^
              quote name)

(*Isabelle's own predicates on a name, asked instead of copying its lists
  (docs/COMPILATION.md §2): the Scala function TAT.reserved_name of
  lib/tat.jar answers the words of those that hold -- `file`
  (Path.is_reserved), `theory` (Sessions.illegal_theory), `session`
  (Sessions.illegal_session).  The process of the tool that started this
  Isabelle answers the call through its protocol loop (MODULE_STRUCTURE
  §2.6).*)
fun reserved kinds name =
  exists (member (op =) kinds) (space_explode " " (\<^scala>\<open>TAT.reserved_name\<close> name))

(*The Isabelle half of the short-name check (§2.3), one of three answers in
  this order: a loaded theory bears the short name -- its long name, which
  for a global theory is the short name itself; none does but the Isabelle
  session layout declares the name global -- reserved, since theory_name
  would leave a tree so named unqualified -- or Isabelle refuses it as a
  file or theory name; free.  The rejection and its wording are Python's
  (RENDER_BASELINES.md).*)
datatype short_name_answer = Taken of string | Reserved | Free

fun check_new_theory_short_name name =
  let val short = Long_Name.base_name name in
    (case List.find (fn n => Long_Name.base_name n = short) (PIDE_Loader.all_theories ()) of
      SOME long => Taken long
    | NONE =>
        if is_some (Resources.global_theory short) orelse reserved ["file", "theory"] short
        then Reserved else Free)
  end

(*Whether the Isabelle session layout knows a session of the name (§2.3).
  Resources.check_session fails on an unknown one; the context serves its
  report only.*)
fun is_known_session name =
  can (Resources.check_session \<^context>) (name, Position.none)

(*`Session.gen`'s one question (§2.3), answered with the first defect: the
  name reserved as a file or session name; the name one the Isabelle session
  layout knows; an option Isabelle does not know, or whose value is of the
  wrong type -- its place among the options and Isabelle's message; a parent
  the layout does not know -- `parent` is NONE when the forest settled it.
  The options are applied as Isabelle reads a ROOT, by the Scala function
  TAT.check_options of lib/tat.jar (§5), so that what passes here the final
  reading accepts.  The forest half and every rejection are Python's
  (SESSION_AND_THEORY.md §1).*)
datatype session_answer =
  Session_Ok | Name_Reserved | Name_Known | Option_Refused of int * string | Parent_Unknown

fun check_session (name, parent, options) =
  let
    fun refused () =
      (case \<^scala>\<open>TAT.check_options\<close> (maps (fn (option, value) => [option, value]) options) of
        [] => NONE
      | [i, msg] => SOME (Value.parse_int i, msg)
      | answer => raise Fail ("TAT.check_options answered " ^ commas_quote answer))
  in
    if reserved ["file", "session"] name then Name_Reserved
    else if is_known_session name then Name_Known
    else
      (case refused () of
        SOME answer => Option_Refused answer
      | NONE =>
          (case parent of
            SOME session => if is_known_session session then Session_Ok else Parent_Unknown
          | NONE => Session_Ok))
  end

end

(*** Running commands ***)

(*§2.4: a run's answer -- the datatype of the signature --, its two combinators
  and its packer, the wire form of docs/node_classes/COMMON.md §3.*)
datatype 'a answer = Accepted of 'a | Refused of string list

fun map_answer f (Accepted x) = Accepted (f x)
  | map_answer _ (Refused messages) = Refused messages

fun bind_answer f (Accepted x) = f x
  | bind_answer _ (Refused messages) = Refused messages

fun pack_answer p =
  let open MessagePackBinIO.Pack in
    packPair (packList packString, packOption p)
    o (fn Accepted x => ([], SOME x) | Refused messages => (messages, NONE))
  end

(*§2.4: the messages of Runtime errors, Runtime.exn_messages of an exception
  -- markup stripped: in the PIDE print mode the process runs in, any markup
  in a message -- a position, a pretty-printed term -- is YXML.*)
fun messages_of_errors errors = map (Protocol_Message.clean_output o #2 o #1) errors

(*an empty transition of the command `name`: the kind marks `theory` and
  `end`, which Toplevel.make checks and provide_init requires; on TAT's path
  nothing else reads it*)
fun transition name =
  Toplevel.make {name = name, is_begin = false, pos = Position.none,
    kind =
      if name = Thy_Header.theoryN then Keyword.thy_begin
      else if name = Thy_Header.endN then Keyword.thy_end
      else ""}

(*§2.4: one transition, built in ML by its operation, applied through
  Toplevel.command_exception in interactive mode, which is load-bearing:
  `sorry` is refused without it (Pure/Isar/method.ML, EVALUATOR_DESIGN §1).
  command_exception re-raises a proper interrupt itself and raises every
  other failure as EXCURSION_FAIL (exn, _), exn the command's error: a bare
  breakdown has the transition run again, and the last one is its refusal
  (§2.5); anything else is read by messages_of_errors.  A breakdown inside a
  wrapper (a Par_Exn, an Exn.EXCEPTIONS) is the command's error, as in stock:
  on a state with a context command_transition wraps such an exception in
  Runtime's CONTEXT, while it leaves a bare interrupt bare
  (Runtime.exn_context); and no load runs inside a transition.*)
fun apply_transition tr st =
  let
    fun run () =
      Accepted (Interactive.setmp true (Toplevel.command_exception tr) st)
      handle Runtime.EXCURSION_FAIL (exn, _) =>
        if Exn.is_interrupt exn then Exn.reraise exn
        else Refused (messages_of_errors (Runtime.exn_messages exn))
  in
    (case retry_breakdown run of
      Exn.Res answer => answer
    | Exn.Exn exn =>
        (case breakdown_message exn of
          SOME message => Refused [message]
        | NONE => Exn.reraise exn))
  end

(*§2.4.  The header's name is qualified through the same one import_name call
  as every import (EVALUATOR_DESIGN §7), as Isabelle's own loading does: the
  theory value's long name is then the string resolution produces, which is
  what the theory table keys by.
  The transition is the one the `theory` span parses to -- its parser is
  Thy_Header.args >> K Toplevel.prepare_init (pure_syn.ML), everything but
  the init discarded -- with our init provided where Outer_Syntax.parse_span's
  second argument would provide it (EVALUATOR_DESIGN §1), run from
  Toplevel.make_state NONE.  The header carries no options (TAT's headers
  name the theory and its imports alone), and Resources.begin_theory reads
  only the name, the position and the keywords of its record.  The plugins'
  setups (register_theory_setup) are applied to the theory it begins, in
  registration order.*)
fun begin_theory theories setups (context as {session_name, master_dir}) (header : Thy_Header.header) =
  let
    val (name, name_pos) = #name header
    (*theory names carry no dot (MCP_SPECIFICATION §2), so a qualified name
      here is a framework bug -- and letting it through would unhook the
      theory-table key from (session, tree)*)
    val _ =
      if Long_Name.is_qualified name
      then raise Bug ("Theory header names a qualified theory: " ^ quote name)
      else ()
    val qualified = #theory_name (Resources.import_name session_name master_dir name)
    val parents = map (Loader.resolve theories context) (#imports header)
    val thy : Resources.thy =
      {name = {node = "", master_dir = master_dir, theory = qualified}, pos = name_pos,
       imports = [], options = [], keywords = #keywords header, condition_bad = (false, ""),
       errors = [], initiators = []}
    val tr =
      transition Thy_Header.theoryN
      |> Toplevel.position name_pos
      |> Toplevel.provide_init (fn () =>
          {skip_theory = false, theory = Resources.begin_theory thy parents |> fold I setups})
  in
    (case apply_transition tr (Toplevel.make_state NONE) of
      Accepted st => st
    | Refused messages => error (cat_lines messages))
  end

(*§2.4: the value the theory table stores.  The state must have run the
  node's `end` already; its position lives in the node's text, not here.*)
fun end_theory theories st = Theories.put theories (Toplevel.end_theory Position.none st)

(*What ends the Isabelle tool that started this process, TAT_worker or
  TAT_compile (§2.6, §5): the protocol message TAT.finished, a code and
  messages in build_session_finished's shape; it takes the first.*)
fun tell_finished (answer : int * string list) =
  answer
  |> let open XML.Encode in pair int (list string) end
  |> single
  |> Output.protocol_message [Markup.function \<^unchecked_name>\<open>TAT.finished\<close>]

(*** Jobs (§2.4; docs/CONSTRUCT_INTERACTION.md §3.5) ***)

type run = {id : int, priority : int}

structure Jobs = struct

(*What a job's work came to, as Python's job_finished is told it: on the wire
  ["ok"], ["ok", <product>] -- the value a construction's work yields, packed
  by the class --, ["messages", [...]] or ["bug", <message>].  A work TAT
  cancelled reports nothing: the Python side cancels only a job it has
  dropped, and `reset` ends the conversation that would hear.*)
datatype outcome =
  Passed | Produced of MessagePackBinIO.Pack.raw_packer | Messages of string list | Bug_Raised of string

local open MessagePackBinIO.Pack in

fun pack_outcome Passed = packList packString ["ok"]
  | pack_outcome (Produced product) = packPair (packString, I) ("ok", product)
  | pack_outcome (Messages messages) = packPair (packString, packList packString) ("messages", messages)
  | pack_outcome (Bug_Raised message) = packPair (packString, packString) ("bug", message)

(*the two remote procedures, through Isabelle_RPC's registry; each answers at
  once, so one left unanswered this long is made again*)
val report_timeout = Time.fromSeconds 60
val started : (int, unit) Remote_Procedure_Calling.command =
  {name = "job_started", arg_schema = packInt,
   ret_schema = MessagePackBinIO.Unpack.unpackUnit, callback = [], timeout = SOME report_timeout}
val finished : (int * outcome, unit) Remote_Procedure_Calling.command =
  {name = "job_finished", arg_schema = packPair (packInt, pack_outcome),
   ret_schema = MessagePackBinIO.Unpack.unpackUnit, callback = [], timeout = SOME report_timeout}

end

(*the wire's value, for the log*)
fun json_of_outcome Passed = Log.Array [Log.String "ok"]
  | json_of_outcome (Produced _) = Log.Array [Log.String "ok"]
  | json_of_outcome (Messages messages) =
      Log.Array [Log.String "messages", Log.Array (map Log.String messages)]
  | json_of_outcome (Bug_Raised message) = Log.Array [Log.String "bug", Log.String message]

(*the report of a work that raised exn: a Bug before anything else; an
  interrupt nothing when TAT cancelled the work, and otherwise -- Python
  still waits for the job -- the failure `operation` reads in one
  (TAT_Common_Nodes.ML): a proper one's `Interrupt`, a breakdown's message; an
  exception rendering to no message -- which would read as success -- a bug*)
fun outcome_of cancelled exn =
  (case bug_message exn of
    SOME message => SOME (Bug_Raised message)
  | NONE =>
      if cancelled andalso interrupted exn then NONE
      else if Exn.is_interrupt_proper exn then SOME (Messages ["Interrupt"])
      else
        (case (breakdown_message exn, exn) of
          (SOME message, _) => SOME (Messages [message])
        | (NONE, ERROR "") => SOME (Messages [""])     (*one empty error, which Runtime would render `Error`*)
        | _ =>
            (case messages_of_errors (Runtime.exn_messages exn) of
              [] => SOME (Bug_Raised "fork_job: an exception with no message")
            | messages => SOME (Messages messages))))

(*A job from its fork to its end.  A task cancelled before it began never
  runs -- Future skips its body -- so its end is the canceller's to record:
  the phase says who writes job_ended, exactly once per job_forked, and
  whether an interrupt of the work was TAT's own cancel.  The log is the one
  current at the fork (LOGGING.md §5).*)
datatype phase = Pending | Running | Cancelled | Ended
type job = {future : unit future, phase : phase Synchronized.var, log : Log.T}
(*the jobs by their run ids; and whether the call that the conversation is
  served over has ended, after which nobody waits for a report*)
type T = {table : job Inttab.table Synchronized.var, unheard : bool Synchronized.var}

fun create () : T =
  {table = Synchronized.var \<^unchecked_name>\<open>TAT.jobs\<close> Inttab.empty,
   unheard = Synchronized.var \<^unchecked_name>\<open>TAT.jobs_unheard\<close> false}

fun call_ended ({unheard, ...} : T) = Synchronized.change unheard (K true)

fun ended (log : Log.T) id outcome duration =
  Log.record log {event = "job_ended", level = "info",
    data = [("id", Log.Int id)] @
      (case outcome of SOME outcome => [("failure", json_of_outcome outcome)] | NONE => []) @
      [("duration", Log.seconds duration), ("cancelled", Log.Bool (is_none outcome))]}

(*a report, made until it is answered: one that fails is made again after a
  second, on another connection -- call_command closes one that failed --, and
  the first failure is recorded; nothing more once nobody waits for it, the job
  cancelled or the call ended.  Only a try takes interrupts, which its caller
  defers: its timeout is one, and so is a cancel.  A report that did arrive,
  only its answer lost, does no harm the second time*)
fun report ({unheard, ...} : T) (log : Log.T) id (what, data) cancelled command arg =
  let
    fun undelivered exn =
      let
        val reason =
          (case exn of
            Remote_Procedure_Calling.Remote_Calling_Failure {message, ...} => message
          | Timeout.TIMEOUT _ =>
              "it did not answer within " ^ string_of_int (Time.toSeconds report_timeout) ^ " seconds"
          | _ => Runtime.exn_message exn)
      in
        Log.record log {event = "report_undelivered", level = "warning",
          data = ("id", Log.Int id) :: data @
            [("message", Log.String ("The " ^ what ^ " of job " ^ string_of_int id ^
              " could not be reported to the Python side: " ^ reason))]}
      end
    fun unheard_within time =
      Synchronized.timed_access unheard (K (SOME (Time.now () + time)))
        (fn true => SOME ((), true) | false => NONE)
      |> is_some
    fun send first =
      (case Exn.capture_body (Future.interruptible_task
          (fn () => Remote_Procedure_Calling.call_command command arg)) of
        Exn.Res () => ()
      | Exn.Exn exn =>
          if cancelled () then ()
          else
           (if first then undelivered exn else ();
            if unheard_within (Time.fromSeconds 1) then () else send false))
  in send true end

(*§2.4's fork_job: the work as a Future task of a group of its own, the
  future kept under the id, waiting in Isabelle's queue at the run's priority;
  an interrupt reaches the work and the tries of its two reports, and the rest
  runs with interrupts deferred, so a work that ended is always reported.  With
  `retry` the work is run again after a breakdown (§2.5).  A job that TAT has
  cancelled is neither run again nor reported.  The table changes with the fork
  in one uninterruptible step: no task runs that the table does not hold.*)
fun fork (jobs as {table, ...} : T) {run = {id, priority}, retry, work} =
  let
    val log = Log.get_current ()
    val phase = Synchronized.var \<^unchecked_name>\<open>TAT.job\<close> Pending
    fun task () =
      Thread_Attributes.uninterruptible_body (fn run =>
        if Synchronized.change_result phase (fn Pending => (true, Running) | p => (false, p)) then
          let
            fun is_cancelled () = Synchronized.value phase = Cancelled
            val _ = report jobs log id ("start", []) is_cancelled started id
            val start = Time.now ()
            val result =
              if is_cancelled () then Isabelle_Thread.interrupt_exn     (*its interrupt may be spent on the report*)
              else
                run_again log
                  {job = SOME id, runs = if retry then max_runs else 1, cancelled = is_cancelled}
                  (fn () => run work ())
            val cancelled = Synchronized.change_result phase (fn p => (p = Cancelled, Ended))
            val _ = Synchronized.change table (Inttab.delete_safe id)
            val outcome =
              (case result of
                Exn.Res NONE => SOME Passed
              | Exn.Res (SOME product) => SOME (Produced product)
              | Exn.Exn exn => outcome_of cancelled exn)
            val _ = ended log id outcome (Time.now () - start)
            val _ =
              (case outcome of
                SOME (Bug_Raised message) =>
                  Log.record log {event = "bug", level = "error",
                    data = [("message", Log.String message), ("job", Log.Int id)]}
              | _ => ())
          in
            if cancelled then ()
            else
              Option.app (fn outcome =>
                report jobs log id ("result", [("failure", json_of_outcome outcome)]) (K false)
                  finished (id, outcome)) outcome
          end
        else ())
  in
    Thread_Attributes.uninterruptible_body (fn _ =>
      Synchronized.change table (fn tab =>
        if Inttab.defined tab id
        then raise Bug ("Job " ^ string_of_int id ^ " forked twice")
        else
          let
            val _ = Log.record log {event = "job_forked", level = "info", data = [("id", Log.Int id)]}
            val params =
              {name = \<^unchecked_name>\<open>TAT.job\<close>, group = SOME (Future.new_group NONE), deps = [], pri = priority,
               interrupts = true}
            val future = singleton (Future.forks params) task
          in Inttab.update (id, {future = future, phase = phase, log = log}) tab end))
  end

(*a job taken off the table: one still Pending ends here; a Running one is
  marked, and ends when the interrupt reaches its work; one that has ended is
  left to its report*)
fun cancel (id, {future, phase, log} : job) =
  (case Synchronized.change_result phase
        (fn Pending => (Pending, Ended) | Running => (Running, Cancelled) | p => (p, p)) of
    Pending => (ended log id NONE Time.zeroTime; Future.cancel future)
  | Running => Future.cancel future
  | _ => ())

(*TAT.job_cancel: the ids looked up, their futures cancelled; an id that is
  not there -- its job ended -- is not an error*)
fun cancel_ids ({table, ...} : T) ids =
  Thread_Attributes.uninterruptible_body (fn _ =>
    Synchronized.change_result table (fn tab =>
      (map_filter (fn id => Option.map (pair id) (Inttab.lookup tab id)) ids,
       fold Inttab.delete_safe ids tab))
    |> List.app cancel)

(*every job's future cancelled; how many, for the `reset` record*)
fun cancel_all ({table, ...} : T) =
  Thread_Attributes.uninterruptible_body (fn _ =>
    let val taken = Synchronized.change_result table (fn tab => (Inttab.dest tab, Inttab.empty))
    in List.app cancel taken; length taken end)

end

(*** Node classes ***)

type env = {
  slot_unpacker : slot MessagePackBinIO.Unpack.unpacker,
  begin_theory : {session_name : string, master_dir : Path.T} ->
                 Thy_Header.header -> Toplevel.state,
  end_theory : Toplevel.state -> unit,
  run_unpacker : run MessagePackBinIO.Unpack.unpacker,
  fork_job : {run : run, retry : bool, work : unit -> MessagePackBinIO.Pack.raw_packer option} -> unit
}

(*Registrations ride on the theory (§2.5): a conversation's node classes are
  exactly the classes whose theories the starting theory imports, and
  re-evaluating a registering theory cannot register twice -- the fresh
  theory value carries the registration once.*)
structure Registrations = Theory_Data
(
  type T =
    (serial *
     {python_packages : string list, make : env -> Remote_Procedure_Calling.callback' list,
      compile : Remote_Procedure_Calling.callback' list}) list
  val empty = []
  val merge = Library.merge (eq_fst op =)
)

(*The observer of every callback a command of TAT's runs (§2.5): the log
  event `callback` -- how long the callback's function ran, whether it
  returned, raised or was interrupted -- and `bug` when a Bug left it.  The
  log is the one current when the callback began, so TAT.reset's own record
  lands in the conversation it ends.*)
fun record_callback name =
  let
    val log = Log.get_current ()
    val start = Time.now ()
    fun finish exn =
      let
        val outcome =
          (case exn of
            NONE => "returned"
          | SOME exn => if Exn.is_interrupt exn then "interrupted" else "raised")
        val _ =
          Log.record log {event = "callback", level = "info",
            data = [("name", Log.String name), ("duration", Log.seconds (Time.now () - start)),
                    ("outcome", Log.String outcome)]}
      in
        (case Option.mapPartial bug_message exn of
          SOME message =>
            Log.record log {event = "bug", level = "error",
              data = [("message", Log.String message), ("callback", Log.String name)]}
        | NONE => ())
      end
  in finish end

fun register_callbacks {python_packages} make =
  Registrations.map (cons (serial (), {python_packages = python_packages, make = make, compile = []}))

fun register_callback packages f =
  register_callbacks packages (single o Remote_Procedure_Calling.mk_callback o f)

fun register_compile_callback {python_packages} callback =
  Registrations.map (cons (serial (),
    {python_packages = python_packages, make = K [],
     compile = [Remote_Procedure_Calling.mk_callback callback]}))

(*The setups of the theories a conversation begins (§2.4) ride on the theory
  as registrations do.*)
structure Theory_Setups = Theory_Data
(
  type T = (serial * (theory -> theory)) list
  val empty = []
  val merge = Library.merge (eq_fst op =)
)

fun register_theory_setup setup = Theory_Setups.map (cons (serial (), setup))

(*** Conversation ***)

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the three answers on the wire, a tagged list: ["taken", <long name>],
  ["reserved"], ["free"]*)
fun pack_short_name_answer (Loader.Taken long) = packList packString ["taken", long]
  | pack_short_name_answer Loader.Reserved = packList packString ["reserved"]
  | pack_short_name_answer Loader.Free = packList packString ["free"]

(*the session check's answers in the same shape: ["ok"], ["name_reserved"],
  ["name_known"], ["option", <its index, in digits>, <Isabelle's message>],
  ["parent_unknown"]*)
fun pack_session_answer answer =
  packList packString
    (case answer of
      Loader.Session_Ok => ["ok"]
    | Loader.Name_Reserved => ["name_reserved"]
    | Loader.Name_Known => ["name_known"]
    | Loader.Option_Refused (i, msg) => ["option", string_of_int i, msg]
    | Loader.Parent_Unknown => ["parent_unknown"])

(*The Python side names the log directory, absolute (LOGGING.md §5, §7):
  the records held so far go there, and the tool that started this process
  is told, as TAT.finished tells it: TAT_compile follows the directory, and
  nothing else hears the message.  A compile's command carries it too
  (COMPILATION.md §5).*)
val log_directory =
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.log_directory\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackString,
     ret_schema = packUnit,
     function = fn directory =>
       (Log.tell (Log.get_current ()) (Path.explode directory);
        Output.protocol_message [Markup.function \<^unchecked_name>\<open>TAT.log_directory\<close>] [XML.Encode.string directory]),
     timeout = NONE}

(*Isabelle's check of a compile's output (COMPILATION.md §5): what `isabelle
  build` reads of the directory before building, which evaluates nothing, by the
  Scala function TAT.check_output of lib/tat.jar (§5) under the -d directories
  and the options of the TAT_compile that started this process; Isabelle's
  message when it refuses, NONE when it accepts.  Carried by a compile's command
  alone.*)
val check_output =
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.check_output\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackString,
     ret_schema = packOption packString,
     function = fn directory =>
       (case \<^scala>\<open>TAT.check_output\<close> [directory] of
         [] => NONE
       | [message] => SOME message
       | answer => raise Fail ("TAT.check_output answered " ^ commas_quote answer)),
     timeout = NONE}

(*the callbacks of a command, refused when two share a name: the dispatch table
  would silently keep one of them*)
fun distinct_callbacks callbacks =
  (case duplicates (op =) (map #name callbacks) of
    [] => callbacks
  | names => error ("Callback registered twice: " ^ commas_quote names))

(*The end of a conversation on this process: every job's future cancelled
  first, both tables emptied, recorded into this conversation's log, which a
  fresh one then replaces (LOGGING.md §5); a cancelled job's task ends later,
  into the log it found at its fork*)
fun reset slots theories jobs =
  let
    val futures_cancelled = Jobs.cancel_all jobs
    val slots_cleared = Slots.clear slots
    val theories_cleared = Theories.clear theories
    val _ =
      Log.record (Log.get_current ()) {event = "reset", level = "info",
        data = [("futures_cancelled", Log.Int futures_cancelled),
                ("slots_cleared", Log.Int slots_cleared),
                ("theories_cleared", Log.Int theories_cleared)]}
  in Log.renew () end

fun framework_callbacks (slots : Slots.T) (theories : Theories.T) (jobs : Jobs.T) plugins = [
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.plugins_state\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackString,
     ret_schema = packUnit,
     function = fn name => Slots.put slots name (SOME (Lazy.force plugins)),
     timeout = NONE},
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.state_copy\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackList (unpackPair (unpackString, unpackString)),
     ret_schema = packUnit, function = Slots.copy slots, timeout = NONE},
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.state_delete\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackList unpackString,
     ret_schema = packUnit, function = Slots.delete slots, timeout = NONE},
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.state_exists\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackString,
     ret_schema = packBool, function = Slots.exists slots, timeout = NONE},
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.theory_delete\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackList unpackString,
     ret_schema = packUnit, function = Theories.delete theories, timeout = NONE},
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.check_new_theory_short_name\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackString,
     ret_schema = pack_short_name_answer, function = Loader.check_new_theory_short_name,
     timeout = NONE},
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.check_session\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackTuple3 (unpackString, unpackOption unpackString,
                                unpackList (unpackPair (unpackString, unpackString))),
     ret_schema = pack_session_answer, function = Loader.check_session, timeout = NONE},
  log_directory,
  (*the futures of the jobs whose run ids it is given, cancelled (§2.4)*)
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.job_cancel\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackList unpackInt,
     ret_schema = packUnit, function = Jobs.cancel_ids jobs, timeout = NONE},
  (*a fresh conversation begins within the same call*)
  Remote_Procedure_Calling.mk_callback
    {name = \<^unchecked_name>\<open>TAT.reset\<close>,
     on_interrupt = Remote_Procedure_Calling.Reraise,
     arg_schema = unpackUnit,
     ret_schema = packUnit, function = fn () => reset slots theories jobs, timeout = NONE}
]

(*Step 2 (§2.6), which every entry shares: the theories'
  registrations -- one reached through several ancestries counts once -- and
  their Python packages*)
fun collect theories =
  let val regs = distinct (eq_fst op =) (maps (rev o Registrations.get) theories)
  in (regs, distinct (op =) (maps (#python_packages o #2) regs)) end

(*What every entry ends on (§2.6): the Python package loaded, its procedure
  called, every callback it runs recorded, a failure of the call an ERROR --
  its message the Python traceback without the line end it ends in, which
  would be printed as a line of its own*)
fun call_python command arg =
  (Remote_Procedure_Calling.load ["isabelle_theory_agent"];
   Remote_Procedure_Calling.observe_callbacks record_callback
       (fn () => Remote_Procedure_Calling.call_command command arg)
     handle Remote_Procedure_Calling.Remote_Calling_Failure {message, ...} => error (trim_line message))

(*Every variable of the environment whose name begins with TAT_, as
  (name, value) pairs: the configuration, which the Python side reads
  (docs/CONFIGURATION.md); nothing here interprets it.  Isabelle/ML reads a
  variable only by its name, so the Scala function TAT.environment of
  lib/tat.jar lists them, from the environment this process was started
  with (§5).*)
fun tat_environment () =
  let
    fun pairs (name :: value :: rest) = (name, value) :: pairs rest
      | pairs [] = []
      | pairs _ = raise Fail "TAT.environment answered an odd number of strings"
  in pairs (\<^scala>\<open>TAT.environment\<close> []) end

val pack_environment = packList (packPair (packString, packString))

(*Steps 1 to 3 (§2.6), which a conversation's Isabelle and a worker share:
  `body` on the Python packages of the theories' registrations and on the
  callbacks; and, however it ends, `reset`*)
fun with_callbacks theories body =
  let
    val _ = Output_Routing.install ()
    val slots = Slots.create ()
    val theory_table = Theories.create ()
    val jobs = Jobs.create ()
    val setups = map #2 (distinct (eq_fst op =) (maps (rev o Theory_Setups.get) theories))
    (*This unpacker must not raise: mk_callback re-raises a failed argument read,
      which ends the command (contrib/Isabelle_RPC/Tools/RPC.ML), here the whole
      conversation.  It is safe because Slots.slot only builds two closures and
      touches no table -- do not "validate the slot exists" here.*)
    val env : env = {
      slot_unpacker = fn src =>
        let val (name, src') = unpackString src in (Slots.slot slots name, src') end,
      begin_theory = begin_theory theory_table setups,
      end_theory = end_theory theory_table,
      run_unpacker = unpackPair (unpackInt, unpackInt) >> (fn (id, priority) => {id = id, priority = priority}),
      fork_job = Jobs.fork jobs}
    val (regs, packages) = collect theories
    (*Shared by schema functions and tools without a location, across resets.*)
    val plugins = Lazy.lazy (fn () =>
      Theory.begin_theory ("TAT_Plugins", Position.none) theories
      |> Context.Theory |> SOME |> Toplevel.make_state)
    val callbacks =
      distinct_callbacks
        (maps (fn (_, {make, ...}) => make env) regs @ framework_callbacks slots theory_table jobs plugins)
  in \<^try>\<open>body (packages, callbacks) finally (Jobs.call_ended jobs; reset slots theory_table jobs)\<close> end

(*Both entries say how many threads this Isabelle has: the cores of the
  `Worker` that stands for it (docs/MODULE_STRUCTURE.md §4.7).*)
fun start' procedure theories working_directory port client =
  with_callbacks theories (fn (packages, callbacks) =>
    let
      val conversation
            : (string list * string * int * string * (string * string) list * int, unit)
                Remote_Procedure_Calling.command =
        {name = procedure,
         arg_schema =
           packTuple6 (packList packString, packString, packInt, packString, pack_environment, packInt),
         ret_schema = unpackUnit, callback = callbacks, timeout = NONE}
    in
      call_python conversation
        (packages, working_directory, port, client, tat_environment (), Multithreading.max_threads ())
    end)

(*The worker's place among the conversation's, by which the RPC host knows it
  (docs/MODULE_STRUCTURE.md §4.7), is in the environment it was started with.*)
fun worker theories =
  with_callbacks theories (fn (packages, callbacks) =>
    let
      val command : (string * string list * int, unit) Remote_Procedure_Calling.command =
        {name = "launch_TAT_worker",
         arg_schema = packTuple3 (packString, packList packString, packInt),
         ret_schema = unpackUnit, callback = callbacks, timeout = NONE}
    in
      call_python command (getenv "TAT_WORKER_PLACE", packages, Multithreading.max_threads ())
    end)

(*The compile's command carries the framework's TAT.log_directory and
  TAT.check_output and the registrations' compile callbacks, none made from an
  env, so a compile evaluates nothing by construction (docs/COMPILATION.md §5).*)
fun compile theories working_directory =
  let
    val (regs, packages) = collect theories
    val command
          : (string list * string * (string * string) list, bool * string list)
              Remote_Procedure_Calling.command =
      {name = "compile_TAT", arg_schema = packTuple3 (packList packString, packString, pack_environment),
       ret_schema = unpackPair (unpackBool, unpackList unpackString),
       callback = distinct_callbacks ([log_directory, check_output] @ maps (#compile o #2) regs),
       timeout = NONE}
  in call_python command (packages, working_directory, tat_environment ()) end

end

val start = start' "launch_TAT"

(*The handler of the protocol commands TAT_worker and TAT_compile send once
  this theory is loaded (§2.6, §5).  `entry` reads the command's arguments into the
  plugins' theory names and what to run on the loaded theories, which
  answers the code and the lines of a normal result.  Forked off the
  protocol loop -- which reads one message at a time, and answers the
  Scala.function calls of a loading theory -- as a plain Isabelle thread,
  inside no theory, interruptible as build_session's is
  (Pure/Build/build.ML); every path ends in TAT.finished, in
  build_session_finished's shape: the entry's answer, or 2 with the
  exception's messages -- "Interrupt" for an interrupt, "CRASHED" when the
  messages could not be rendered.*)
fun define_entry name (entry : string list -> string list * (theory list -> int * string list)) =
  Protocol_Command.define name (fn args =>
    let
      (*by name: \<^theory> here is this theory before TAT_Common_Nodes registers
        its node classes; PIDE_Loader holds the finished value*)
      val own_theory_name = Context.theory_long_name \<^theory>
      fun body () =
        let val (plugins, run) = entry args
        in run (map Loader.fetch_named (own_theory_name :: plugins)) end
      (*a breakdown -- a terminal interrupt among them -- arrives as
        Interrupt_Breakdown, which exn_message_list renders "exception
        Interrupt_Breakdown raised", not "Interrupt"; the sic arm is
        build_session's*)
      fun messages exn =
        if Exn.is_interrupt exn then ["Interrupt"]
        else
          (case Exn.capture Runtime.exn_message_list exn of
            Exn.Res msgs => msgs
          | Exn.Exn _ (*sic!*) => ["CRASHED"])
      fun finished result =
        tell_finished (case result of Exn.Res answer => answer | Exn.Exn exn => (2, messages exn))
    in
      ignore (Isabelle_Thread.fork (Isabelle_Thread.params name) (fn () =>
        finished (Exn.capture_body (Future.interruptible_task body))))
    end)

(*TAT.worker: the plugins' theory names; 0 when the RPC host dismissed the
  worker*)
val _ =
  define_entry \<^unchecked_name>\<open>TAT.worker\<close>
    (fn plugins => (plugins, fn theories => (worker theories; (0, []))))

(*TAT.compile: the working directory, then the plugins' theory names; the
  report's lines, with 0 when every tree was written and 1 when one was not*)
val _ =
  define_entry \<^unchecked_name>\<open>TAT.compile\<close>
    (fn working_directory :: plugins =>
          (plugins, fn theories =>
            let val (written, lines) = compile theories working_directory
            in (if written then 0 else 1, lines) end)
      | _ => raise Match)

end
