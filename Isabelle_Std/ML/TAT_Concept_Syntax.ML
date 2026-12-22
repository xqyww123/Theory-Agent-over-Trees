(*  Title:      Isabelle_Std/ML/TAT_Concept_Syntax.ML

Concept-parameterized syntax at a location (docs/CONCEPT_SYNTAX.md §5).
*)

structure TAT_Concept_Syntax =
struct

datatype answer =
    Unreadable of int * string list
  | Listed of string list

(*the list in ctxt, Isabelle's markup stripped; shared with ConceptContext's notice*)
fun lines ctxt names =
  map Protocol_Message.clean_output (Concept_Notation.notation_lines ctxt {names = names})

fun list st (props, names) =
  let
    val ctxt = Context_Position.set_visible false (Toplevel.context_of st)
    val prems = map (fn prop => TAT_Theorem.premise (NONE, prop, true)) props
    (*One Assumes as in a lemma: a later premise can constrain an earlier free.*)
    fun read ps = #2 (Expression.read_statement [Element.Assumes ps] (Element.Shows []) ctxt)
    fun listed ctxt' = Listed (lines ctxt' names)
    fun unreadable i exn = Unreadable (i,
      maps split_lines (TAT_Framework.messages_of_errors (Runtime.exn_messages exn)))
    (*Only on failure: the next entry after the longest readable prefix.
      A shorter prefix alone could still be ambiguous.*)
    fun locate 0 exn = unreadable 0 exn
      | locate i exn =
          (case Exn.result read (take i prems) of
            Exn.Res _ => unreadable i exn
          | Exn.Exn err => locate (i - 1) err)
  in
    if null prems then listed ctxt
    else
      (case Exn.result read prems of
        Exn.Res ctxt' => listed ctxt'
      | Exn.Exn exn => locate (length prems - 1) exn)
  end


(* the callback *)

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

val pack_answer =
  packPair (packOption packInt, packList packString) o
    (fn Unreadable (i, lines) => (SOME i, lines) | Listed lines => (NONE, lines))

val _ = Theory.setup (TAT_Framework.register_callback
  {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Concept_Syntax.list\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple3 (#slot_unpacker env, unpackList unpackString, unpackBool),
    ret_schema = pack_answer,
    function = fn (slot, props, names) => list (#get slot ()) (props, names),
    timeout = NONE}))

end

end
