(*  Title:      Isabelle_Std/ML/TAT_Concept_Syntax.ML

Concept-parameterized syntax at a location (docs/CONCEPT_SYNTAX.md §5).
*)

structure TAT_Concept_Syntax =
struct

datatype answer =
    Unreadable of int * string list
  | Listed of string list * int list   (*the lines; the entries of only that select nothing*)

(*the list in ctxt, Isabelle's markup stripped; shared with ConceptContext's notice*)
fun lines ctxt names =
  map Protocol_Message.clean_output (Concept_Notation.notation_lines ctxt names)


(* only (§3) *)

(*identifiers, numerals and single other symbols, blanks dropped*)
val pieces =
  Symbol_Pos.explode0 #>
  Scan.finite Symbol_Pos.stopper (Scan.repeat
    (Symbol_Pos.scan_ident >> Symbol_Pos.content || Symbol_Pos.scan_nat >> Symbol_Pos.content ||
      Scan.one (Symbol.not_eof o Symbol_Pos.symbol) >> Symbol_Pos.symbol)) #> #1 #>
  filter_out Symbol.is_blank;

fun occurs name entry = exists (is_prefix (op =) name) (suffixes entry);

(*the lines of the items an entry of only selects: a symbol whose first delimiter occurs in
  the entry, a short name occurring whole; and the indexes of the entries that select nothing*)
fun selection ctxt only =
  let
    val thy = Proof_Context.theory_of ctxt
    fun name key =
      if Concept_Notation.is_symbol_key key then
        get_first (fn Concept_Notation.Delimiter d => SOME d | _ => NONE)
          (#key (#template (the (Concept_Notation.registration thy key))))
      else SOME key
    val items = Concept_Notation.notations ctxt {names = true}
      |> map_filter (fn item => Option.map (rpair item o pieces) (name (#1 item)))
    val entries = map pieces only
    fun selects entry (ps, _) = occurs ps entry
    val selected = filter (fn item => exists (fn entry => selects entry item) entries) items
    val unmatched = map_index I entries
      |> map_filter (fn (i, entry) => if exists (selects entry) items then NONE else SOME i)
  in
    (map Protocol_Message.clean_output (maps (Concept_Notation.key_lines ctxt o #2) selected),
      unmatched)
  end

fun list st (props, names, only) =
  let
    val ctxt = Context_Position.set_visible false (Toplevel.context_of st)
    val prems = map (fn prop => TAT_Theorem.premise (NONE, prop, true)) props
    (*One Assumes as in a lemma: a later premise can constrain an earlier free.*)
    fun read ps = #2 (Expression.read_statement [Element.Assumes ps] (Element.Shows []) ctxt)
    fun listed ctxt' =
      if null only then Listed (lines ctxt' {names = names}, [])
      else Listed (selection ctxt' only)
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
  packTuple3 (packOption packInt, packList packString, packList packInt) o
    (fn Unreadable (i, lines) => (SOME i, lines, [])
      | Listed (lines, unmatched) => (NONE, lines, unmatched))

val _ = Theory.setup (TAT_Framework.register_callback
  {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Concept_Syntax.list\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple4
      (#slot_unpacker env, unpackList unpackString, unpackBool, unpackList unpackString),
    ret_schema = pack_answer,
    function = fn (slot, props, names, only) => list (#get slot ()) (props, names, only),
    timeout = NONE}))

end

end
