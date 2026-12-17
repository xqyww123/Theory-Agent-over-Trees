(*  Title:      Isabelle_Std/ML/TAT_Theorem.ML

The ML half of the plugin's `Theorem` (isabelle_theory_agent/std/theorem.py;
docs/node_classes/THEOREM.md §6): the statement opened as the `lemma` command's
goal, with the undeclared-variable and unused-variable checks on it, and nothing
after the admission; the callback is built by `TAT_Proof_Obligation.register`
(COMMON.md §3), whose are also the admission, the proof construction and the
proof check.
*)

structure TAT_Theorem =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the statement as the Python class sends it: the kind, the fact's name, the
  `for_any` variables with their types, the premises -- each its name or none,
  its proposition, and whether it is of the second form, a structure's -- and
  the conclusion; every term and type in its ascii*)
type statement =
  string * string * (string * string option) list * (string option * string * bool) list * string

val unpack_statement =
  unpackTuple5 (unpackString, unpackString,
    unpackList (unpackPair (unpackString, unpackOption unpackString)),
    unpackList (unpackTuple3 (unpackOption unpackString, unpackString, unpackBool)),
    unpackString)

(*a premise as `assumes` takes it: a premise of the second form carries the
  structure mark in its input, as `(structure)` after it does (Parse.propp)*)
fun premise (name, prop, is_structure) =
  ((the_default Binding.empty (Option.map Binding.name name), []),
   [(if is_structure then Syntax.add_structure_mark Position.none (Syntax.implode_input (Input.string prop))
     else prop, [])])

(*the `lemma` command's own transition in its long form (Pure.thy's `theorem`);
  the kind names the transition alone, Isabelle's kind being Thm.theoremK for
  every one of the four commands*)
fun statement_transition ((kind, name, for_any, premises, conclusion) : statement) =
  TAT_Framework.transition kind
  |> Toplevel.local_theory_to_proof NONE NONE
      (Specification.theorem_cmd {verbose = true, long = true, kind = Thm.theoremK} NONE (K I)
        (Binding.name name, []) []
        [Element.Fixes (map (fn (v, T) => (Binding.name v, T, NoSyn)) for_any),
         Element.Assumes (map premise premises)]
        (Element.Shows [(Binding.empty_atts, [(conclusion, [])])]))

(*the free names of the open goal: in the goal and in the premises assumed
  beside it past the input state's context `ctxt0`*)
fun goal_frees ctxt0 st =
  let val {context, goal, ...} = Proof.goal (Toplevel.proof_of st)
      val props = Thm.prop_of goal :: map Thm.prop_of (Assumption.local_prems_of context ctxt0)
   in fold Term.add_free_names props [] end

(*§6's undeclared-variable check: the free names that `for_any` does not
  declare and the input state's context `ctxt0` does not fix (a concept's
  structure inside its block, CONCEPT.md §6), which Isabelle fixed by itself;
  sorted*)
fun undeclared for_any ctxt0 frees =
  sort_strings (filter_out (Variable.is_fixed ctxt0) (subtract (op =) (map #1 for_any) frees))

(*the unused-variable check (COMMON.md §4): the declared `names` not among the
  free names `frees`, in order*)
fun unused_in frees names = subtract (op =) frees names

(*names joined by `, ` with `last` before the final one, the twin of the
  framework's `exceptions.series`*)
fun series _ [one] = one
  | series last names = String.concatWith ", " (take (length names - 1) names) ^ " " ^ last ^ " " ^ List.last names

fun quoted name = "`" ^ name ^ "`"

(*a term, and a type, printed on one line in `ctxt`, Isabelle's markup stripped;
  a type's sorts under `show_sorts` in `ctxt`*)
fun term_text ctxt t = Protocol_Message.clean_output (Pretty.unformatted_string_of (Syntax.pretty_term ctxt t))
fun typ_text ctxt T = Protocol_Message.clean_output (Pretty.unformatted_string_of (Syntax.pretty_typ ctxt T))

(*the head of an undeclared-variable sentence, `Theorem`'s and a concept's
  axiom's (§6; CONCEPT.md §6): the variables, then the axioms they occur in
  when any are named, each list by `series`, the nouns in number*)
fun undeclared_head names axioms =
  "Undeclared variable" ^ (if length names = 1 then " " else "s ") ^ series "and" (map quoted names)
  ^ (if null axioms then ""
     else " in the axiom" ^ (if length axioms = 1 then " " else "s ") ^ series "and" (map quoted axioms))

(*`Theorem`'s one message on undeclared variables; no message when there is none*)
fun undeclared_sentence [] = []
  | undeclared_sentence names =
      [undeclared_head names [] ^
        (if length names = 1 then ": declare it in `for_any`." else ": declare them in `for_any`.")]

(*COMMON.md §4's one message on unused variables: each `for_any` list as its
  path and its unused names, in field order; a list with none left out; no
  message when none has one*)
fun unused_sentence groups =
  (case filter_out (null o #2) groups of
    [] => []
  | groups' =>
      let
        val clauses = groups' |> map_index (fn (i, (path, names)) =>
          (if i = 0 then "The" else "the") ^ " field `" ^ path ^ "` declares " ^ space_implode " " (map quoted names))
        val joined = (case split_last clauses of ([], one) => one | (front, last) => commas front ^ ", and " ^ last)
      in [joined ^ (if length (maps #2 groups') = 1 then ", but it is not used." else ", but they are not used.")] end)

(*** a command's specifications that each declare their own `for_any`: `Define`'s
  equations, `Inductive`'s rules (COMMON.md §4) ***)

(*each specification parsed, never checked, where the command parses it
  (specification.ML, prep_specs): in the context read_multi_specs leaves for the
  command's variables `vars`, the specification's own variables fixed; its
  proposition and its premises*)
fun parsed ctxt vars (specs : Specification.multi_specs_cmd) =
  let val vars_ctxt = #2 (Specification.read_multi_specs vars [] ctxt) in
    specs |> map (fn ((_, concl), prems, for_any) =>
      let val spec_ctxt = #2 (vars_ctxt |> fold_map Proof_Context.read_var for_any |-> Proof_Context.add_fixes)
      in (Syntax.parse_prop spec_ctxt concl, map (Syntax.parse_prop spec_ctxt) prems) end)
  end

(*a parsed term as it was written, outside the bracket's constant, which the parse
  puts around it once per mark (syntax_phases.ML, parse_term)*)
fun unbracketed (t as Const (c, _) $ u $ _) = if c = Proof_Context.implicit_structure_scopeN then unbracketed u else t
  | unbracketed t = t

(*how many of the leading binders of a specification, as read_multi_specs reads
  it, its closing added (specification.ML, close_form): all but those its
  proposition binds itself, counted on its parse*)
fun closed_count prop (concl_parse, _) =
  length (Logic.strip_params prop) -
  length (Logic.strip_params (unbracketed (Type.strip_constraints concl_parse)))

(*the messages on the variables of the specifications in `field`: one for each that
  uses variables its `for_any` does not declare, `noun` its name in the sentence,
  then the one on the declared ones that nothing uses, `for_any` the list's path
  in an item.  Undeclared are, of the binders the closing added, those free in the
  parse, which leaves out the variable of a `_`; a name that a concept's block
  gives a meaning is free in the parse and no binder.  `props` the specifications as
  read, `parses` as parsed*)
fun variable_messages {field, noun, for_any = path} for_anys (props, parses) =
  let
    fun item i = field ^ "[" ^ string_of_int i ^ "]"
    val declared = map (map fst) for_anys
    val frees = map (fn (concl, prems) => fold Term.add_free_names (concl :: prems) []) parses
    fun undeclared (((prop, parse), names), names') =
      take (closed_count prop parse) (map fst (Logic.strip_params prop))
      |> inter (op =) names |> subtract (op =) names' |> sort_strings
    fun message (_, []) = []
      | message (i, names) =
          [undeclared_head names [] ^ " in " ^ quoted (item i) ^
            (if length names = 1 then ": if it is a variable, declare it in that " ^ noun ^ "'s `for_any`."
             else ": declare each one that is a variable in that " ^ noun ^ "'s `for_any`.")]
  in
    maps message (map_index I (map undeclared (props ~~ parses ~~ frees ~~ declared))) @
    unused_sentence (map_index (fn (i, (names, names')) => (item i ^ "." ^ path, unused_in names names')) (frees ~~ declared))
  end

(*`Theorem`'s `open_goal` (COMMON.md §3): the statement's transition from the
  input state to the state with the goal open, refused when a variable is
  undeclared or unused -- the undeclared-variable message first; yields
  nothing*)
fun open_goal (statement as (_, _, for_any, _, _) : statement) st =
  TAT_Framework.apply_transition (statement_transition statement) st
  |> TAT_Framework.bind_answer (fn st' =>
      let
        val ctxt0 = Toplevel.context_of st
        val frees = goal_frees ctxt0 st'
        val messages =
          undeclared_sentence (undeclared for_any ctxt0 frees) @
          unused_sentence [(\<^unchecked_name>\<open>statement.for_any\<close>, unused_in frees (map #1 for_any))]
      in if null messages then Accepted (st', ()) else Refused messages end)

(*`after_admission` the identity, `Accepted` with the state and nothing*)
val _ = Theory.setup (TAT_Proof_Obligation.register
  {name = \<^unchecked_name>\<open>TAT.Theorem.evaluate\<close>,
   message = unpack_statement,
   open_goal = open_goal,
   after_admission = K (fn st => Accepted (st, ())),
   records = packPair (packUnit, packUnit)})

end

end
