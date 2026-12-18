(*  Title:      ML/TAT_Common_Nodes.ML
    Author:     Qiyuan Xu

`operation'` and `operation`, the helpers a node class writes its callbacks
against, then the predefined node classes (docs/MODULE_STRUCTURE.md §3), each
a client of TAT_Framework's node class interface.
*)

signature TAT_COMMON_NODES =
sig
  val operation' : TAT_Framework.slot -> (unit -> (Toplevel.state * 'a) TAT_Framework.answer)
                   -> 'a TAT_Framework.answer
    (*runs one operation of a node class that yields a value beside its state,
      and answers its answer: accepted with the value, its state in the slot
      (docs/EXCEPTIONS.md §1); refused with its messages, at least one -- a
      refusal with no message is a bug*)
  val operation : TAT_Framework.slot -> (unit -> Toplevel.state TAT_Framework.answer)
                  -> string list
    (*`operation'` for a run that yields nothing: the messages alone*)
end

structure TAT_Common_Nodes : TAT_COMMON_NODES =
struct

datatype answer = datatype TAT_Framework.answer

(*** Operations (§2.5) ***)

(*The callback's side of docs/EXCEPTIONS.md §1: every failure of the operation
  is data, and what escapes is a bug.  A run accepted is a state, written
  into the target slot, and the value it yields beside it; a run refused is
  its messages, the slot left to the framework, which copies the input
  through.  A run that ends in a breakdown is run again, so it must be one
  that can be: what it writes by itself, it writes anew
  (TAT_Framework.retry_breakdown, MODULE_STRUCTURE §2.5).  An exception its
  last run raised: a Bug, found however wrapped (TAT_Framework.bug_message), is
  re-raised as it arrived; a bare proper interrupt -- another computation's
  cancellation, reaching the run through a lazy value or a future it joins --
  is the refusal `Interrupt`; a breakdown is the refusal with
  TAT_Framework.breakdown_message; anything else (a failing
  import load arrives as PIDE_Loader's error, `Failed to load theories ...`
  with the nodes' errors) is a refusal of its messages,
  Runtime.exn_messages through TAT_Framework.messages_of_errors as a
  transition's errors are read.  A refusal with no message -- the run's own,
  or an exception rendering to no message at all -- would read as success
  with the slot unwritten, and is a Bug.*)
fun operation' slot (run : unit -> (Toplevel.state * 'a) answer) =
  let
    val answer =
      (case TAT_Framework.retry_breakdown run of
        Exn.Res answer => answer
      | Exn.Exn exn =>
          if is_some (TAT_Framework.bug_message exn) then Exn.reraise exn
          else if Exn.is_interrupt_proper exn then Refused ["Interrupt"]
          else
            (case TAT_Framework.breakdown_message exn of
              SOME message => Refused [message]
            | NONE => Refused (TAT_Framework.messages_of_errors (Runtime.exn_messages exn))))
  in
    (case answer of
      Accepted (st, a) => (#put slot (SOME st); Accepted a)
    | Refused [] => raise TAT_Framework.Bug "operation: a refusal with no message"
    | Refused messages => Refused messages)
  end

fun operation slot run =
  (case operation' slot (TAT_Framework.map_answer (rpair ()) o run) of
    Accepted () => []
  | Refused messages => messages)

(*** Theory ***)

(*The two operations of the Python `Theory` (model.py; docs/node_classes/
  SESSION_AND_THEORY.md §2).  Each answers the operation's error messages,
  empty when it passed, so that a failed header or `end` is the node's
  result and not a failed call; the beginning answers beside them, when it
  passed, the session of each import and the theory's keywords, which the
  Python class stores on the node.  The Python half is registered by the
  loader itself, hence no python_packages (PLUGIN_SYSTEM §1).*)

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the session of each import, in the header's order: the qualifier of the
  name the import resolves to, which the Python class records for the ROOT's
  `sessions` clause (docs/COMPILATION.md §2)*)
fun import_sessions {session_name, master_dir} (header : Thy_Header.header) =
  map (fn (import, _) =>
        Resources.theory_qualifier
          (#theory_name (Resources.import_name session_name master_dir import)))
      (#imports header)

(*the words of the theory's keyword table that are identifiers, from both
  lexicons, in the `\<name>` spelling (SESSION_AND_THEORY §2): what the
  Python class's `print_name` quotes, the rule of Token.print_name*)
fun keywords st =
  let val table = Thy_Header.get_keywords (Toplevel.theory_of st)
   in filter Symbol_Pos.is_identifier
        (Scan.dest_lexicon (Keyword.minor_keywords table) @ Scan.dest_lexicon (Keyword.major_keywords table))
  end

(*the header, from a fresh toplevel state, into the first child's slot;
  answers the header's error messages and, when it passed, the session of
  each import and the keywords*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = []} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Theory.begin\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackPair (#slot_unpacker env,
                   unpackTuple3 (unpackString, unpackString, unpackString)),
    ret_schema = packTuple3 (packList packString, packList packString, packList packString),
    function = fn (slot, (session_name, master_dir, header)) =>
      let val context = {session_name = session_name, master_dir = Path.explode master_dir} in
        (case operation' slot (fn () =>
                let val parsed = Thy_Header.read Position.start header
                in Accepted (#begin_theory env context parsed, parsed) end) of
          Accepted parsed => ([], import_sessions context parsed, keywords (#get slot ()))
        | Refused messages => (messages, [], []))
      end,
    timeout = NONE}))

(*`end`, from the slot after the children into the resulting slot, and the
  result into the theory table -- before the slot is written, so a table
  write that fails leaves no state the framework does not know of.  The
  transition is Toplevel.end_context, the one the `end` span parses to
  (EVALUATOR_DESIGN §1); on a state still inside a proof it fails, and on one
  still inside a context it ends that context and the table write fails
  (`Malformed theory`): either failure is the node's messages.*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = []} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Theory.end\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackPair (#slot_unpacker env, #slot_unpacker env),
    ret_schema = packList packString,
    function = fn (src, dst) =>
      operation dst (fn () =>
        TAT_Framework.apply_transition
          (TAT_Framework.transition Thy_Header.endN |> Toplevel.end_context) (#get src ())
        |> TAT_Framework.map_answer (tap (#end_theory env))),
    timeout = NONE}))

end

end
