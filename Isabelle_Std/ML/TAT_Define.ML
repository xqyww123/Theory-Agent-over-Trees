(*  Title:      Isabelle_Std/ML/TAT_Define.ML

The ML half of the plugin's `Define` (isabelle_theory_agent/std/define.py;
docs/node_classes/DEFINE.md §6): the definition as the Python class sends it, made
by `definition`, or by `function (sequential, no_partials)` or plain `function` and
`termination` with each goal closed as `fun` closes it -- `pat_completeness auto`,
`lexicographic_order` -- or, when the method fails, admitted, the open goal kept in
the node's slot for it, the completeness goal split by `pat_completeness` first; the
command, the two methods and each open goal's hash recorded.  The proof construction
and the proof check are `TAT_Proof_Obligation`'s, one call each for the open
obligations.
*)

structure TAT_Define =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*an equation as the Python class sends it: the equation, its conditions, its
  `for_any` variables each with its type or none*)
type equation = string * string list * (string * string option) list

(*the definition: the constants -- each its name, its type or none, its mixfix
  annotation as `mixfix_text` writes it or none --, the equations,
  `auto_reduction`, every piece of Isabelle text in its ascii, and the recorded
  form -- the command to run again -- or NONE for the command to be decided
  (COMMON.md §5)*)
type definition = (string * string option * string option) list * equation list * bool * string option

val unpack_definition =
  unpackTuple4 (unpackList (unpackTuple3 (unpackString, unpackOption unpackString, unpackOption unpackString)),
                unpackList (unpackTuple3 (unpackString, unpackList unpackString,
                  unpackList (unpackPair (unpackString, unpackOption unpackString)))),
                unpackBool, unpackOption unpackString)

(*the records (DEFINE.md §1): the form -- the command run --; for each goal, the
  method that closed or split it, or NONE, with the open goal's `goal_hash`, NONE
  when it is closed; each constant's subscript syntax*)
val pack_obligation = packPair (packOption packString, packOption packString)
val pack_records =
  packTuple4 (packString, pack_obligation, pack_obligation, packList (packOption packString))

(*the methods tried on each goal (DEFINE.md §6): `by`, what `fun` runs on it
  (fun.ML, gen_add_fun), which closes it; `split`, applied where that fails*)
type methods = {by : string, split : string option}
val completeness_methods : methods = {by = "pat_completeness auto", split = SOME "pat_completeness"}
val termination_methods : methods = {by = "lexicographic_order", split = NONE}

(*the two function commands, as the form names them: the first is `fun`'s
  configuration as Isar spells it (fun.ML, fun_config), the second the default*)
val sequential = "function (sequential, no_partials)"
val plain = "function"

fun config_of command =
  if command = sequential then Function_Fun.fun_config else Function_Common.default_config

(*`by`'s one or two method texts read under the context's keywords
  (`by pat_completeness auto` is an initial and a terminal method)*)
val read_methods = TAT_Mixfix.read_text (Method.parse -- Scan.option Method.parse) "method"

(*** the commands' arguments ***)

fun specs (equations : equation list) : Specification.multi_specs_cmd =
  map (fn (equation, conditions, for_any) => ((Binding.empty_atts, equation), conditions, TAT_Theorem.fixes_of for_any)) equations

(*** the reading (DEFINE.md §6) ***)

(*the equations as the commands read them, each closed over its variables -- its
  conditions its premises, the constants Frees --, and as parsed; a read that
  fails raises, the definition's failure*)
type reading = {props : term list, parses : (term * term list) list}

fun variable_messages ((_, equations, _, _) : definition) ({props, parses} : reading) =
  TAT_Theorem.variable_messages {field = "equations", noun = "equation", for_any = "for_any"} (map #3 equations) (props, parses)

(*`definition` for one constant and one equation that is an equality whose left
  side is the constant applied to distinct variables or to nothing and whose
  right side and conditions do not mention it; `function` otherwise -- an equation
  that states its conditions or its variables itself is left to it*)
fun is_definition (([(name, _, _)], [(_, conditions, _)], _, _) : definition) ({props = [prop], parses = [parse]} : reading) =
      let
        fun is_the_constant (Free (x, _)) = x = name
          | is_the_constant _ = false
        val (concl, prems) = (Logic.strip_assums_concl prop, Logic.strip_assums_hyp prop)
        val sides =
          (case try Logic.dest_equals concl of
            SOME sides => SOME sides
          | NONE => try (HOLogic.dest_eq o HOLogic.dest_Trueprop) concl)
        val states_itself =
          length prems > length conditions orelse
          length (Logic.strip_params prop) > TAT_Theorem.closed_count prop parse
      in
        (case sides of
          NONE => false
        | SOME (lhs, rhs) =>
            let val (head, args) = strip_comb lhs in
              is_the_constant head andalso forall is_Bound args andalso not (has_duplicates (op aconv) args)
              andalso not (exists (exists_subterm is_the_constant) (rhs :: prems)) andalso not states_itself
            end)
      end
  | is_definition _ _ = false

(*A definition checks its parameters while fixed. For diagnostics, close over
  possible undeclared names before checking can erase them by beta reduction.*)
fun read ctxt (definition as (constants, equations, _, mode) : definition) =
  let
    val fixes = TAT_Mixfix.fixes ctxt constants
    val specs = specs equations
    val parses = map snd (Specification.parse_multi_specs_abbrevs fixes specs (map (K []) specs) ctxt)
    fun reading props = {props = props, parses = parses}
    fun read_function () = reading (map snd (#2 (#1 (Specification.read_multi_specs fixes specs ctxt))))
    fun read_definition () =
      let
        val ((_, eq), prems, params) = the_single specs
        val ((_, xs, _, prop), inner) = Specification.read_spec_open fixes params prems eq ctxt
        val frees = Variable.add_frees ctxt prop [] |> filter_out (member (op =) xs o fst)
      in (reading [fold (Logic.all o Free) frees prop], inner) end
    fun diagnostics (shape, inner) =
      let val (eq, prems) = the_single parses in
        if null (fold (Variable.add_free_names inner) (eq :: prems) []) then shape
        else
          let val concl :: conds = singleton (Specification.dummy_frees inner []) (eq :: prems)
          in reading [Syntax.check_prop inner (Specification.close_form inner [] conds concl)] end
      end
  in
    (case (mode, fixes, specs) of
      (SOME "definition", _, _) => (true, diagnostics (read_definition ()))
    | (NONE, [_], [_]) =>
        (case Exn.result read_definition () of
          Exn.Res result =>
            if is_definition definition (#1 result) then (true, diagnostics result)
            else (false, read_function ())
        | Exn.Exn (exn as ERROR _) =>
            let val closed = read_function () in
              if is_definition definition closed then Exn.reraise exn else (false, closed)
            end
        | Exn.Exn exn => Exn.reraise exn)
    | _ => (false, read_function ()))
  end

(*** the transitions ***)

fun definition_transition ((constants, equations, _, _) : definition) =
  TAT_Framework.transition "definition"
  |> Toplevel.local_theory NONE NONE (fn lthy =>
      let val (spec, conditions, variables) = the_single (specs equations) in
        Specification.definition_cmd {verbose = true} (SOME (the_single (TAT_Mixfix.fixes lthy constants)))
          variables conditions spec lthy |> #2
      end)

(*`function (sequential, no_partials)` under `fun`'s configuration (fun.ML,
  fun_config), or plain `function` under the default one*)
fun function_transition command ((constants, equations, _, _) : definition) =
  TAT_Framework.transition "function"
  |> Toplevel.local_theory_to_proof NONE NONE (fn lthy =>
      Function.function_cmd {verbose = true} (TAT_Mixfix.fixes lthy constants) (specs equations)
        (config_of command) lthy)

val termination_transition =
  TAT_Framework.transition "termination"
  |> Toplevel.local_theory_to_proof NONE NONE (Function.termination_cmd NONE)

(*`by <methods>` as the terminal proof of the toplevel goal `st` holds*)
fun by_transition methods st =
  TAT_Framework.transition "by"
  |> Toplevel.end_proof (Proof.global_terminal_proof (read_methods (Toplevel.context_of st) methods))

(*`apply <method>` on the toplevel goal `st` holds*)
fun apply_transition method st =
  TAT_Framework.transition "apply"
  |> Toplevel.proofs (Proof.apply (#1 (read_methods (Toplevel.context_of st) method)))

(*`declare <facts> <attributes>` (Pure.thy's command, Specification.theorems_cmd)*)
fun declare_transition facts attributes =
  TAT_Framework.transition "declare"
  |> Toplevel.local_theory NONE NONE (fn lthy =>
      Specification.theorems_cmd {verbose = true, kind = ""}
        [(Binding.empty_atts, map (fn fact => (Facts.named fact, TAT_Mixfix.read_attribs lthy attributes)) facts)] [] lthy
      |> #2)

(*** the evaluation (DEFINE.md §6) ***)

(*the goal `st` holds open, closed by the method `by` as a terminal proof, or, that
  failing, admitted, the goal left in `slot` -- as `split` leaves it, where there
  is one and it applies --; with the method that went through, NONE when none did,
  and the hash of the goal left open, NONE when none is.  The slot is empty
  before, and stays so where the goal is closed*)
fun close slot ({by, split} : methods) st =
  (case TAT_Framework.apply_transition (by_transition by st) st of
    Accepted st' => Accepted (st', (SOME by, NONE))
  | Refused _ =>
      let
        val (open_st, method) =
          (case split |> Option.map (fn m => (m, TAT_Framework.apply_transition (apply_transition m st) st)) of
            SOME (m, Accepted st') => (st', SOME m)
          | _ => (st, NONE))
        val _ = #put slot (SOME open_st)
        val hash = TAT_Proof_Obligation.goal_hash (TAT_Proof_Obligation.goal_of open_st)
      in TAT_Proof_Obligation.admit open_st |> TAT_Framework.map_answer (rpair (method, SOME hash)) end)

(*from the input state to the state after the definition's commands, with the
  records; both slots emptied first, the evaluation alone writing them.  The
  messages on the equations' variables refuse the definition.  The command is
  the recorded one when the message carries it; with none, decided here
  (DEFINE.md §6): `definition` by the equations' shape, else plain `function`
  where an equation has conditions, which `sequential` refuses, else `function
  (sequential, no_partials)`, and plain `function` on the same equations when
  that command refuses them -- the fallback of the command alone, not of the
  steps after it*)
fun run (definition as (constants, equations, auto_reduction, mode) : definition) {completeness, termination} st =
  let
    val _ = (#put completeness NONE; #put termination NONE)
    val names = map #1 constants
    val (use_definition, reading) = read (Toplevel.context_of st) definition
    val apply = TAT_Framework.apply_transition
    fun declare facts attributes st = if null facts then Accepted st else apply (declare_transition facts attributes) st
    fun by_definition st =
      apply (definition_transition definition) st
      |> TAT_Framework.bind_answer (declare (if auto_reduction then [the_single names ^ "_def"] else []) "[simp]")
      |> TAT_Framework.map_answer (rpair ("definition", (NONE, NONE), (NONE, NONE)))
    fun opened command st = apply (function_transition command definition) st
    fun finished command st_open =
      close completeness completeness_methods st_open
      |> TAT_Framework.bind_answer (fn (st', cm) =>
          apply termination_transition st'
          |> TAT_Framework.bind_answer (close termination termination_methods)
          |> TAT_Framework.bind_answer (fn (st'', tm) =>
              declare (if auto_reduction then [] else map (fn n => n ^ ".simps") names) "[simp del]" st''
              |> TAT_Framework.map_answer (rpair (command, cm, tm))))
    fun by_function command st = opened command st |> TAT_Framework.bind_answer (finished command)
    fun defined () =
      if use_definition then by_definition st
      else
        (case mode of
          SOME command => by_function command st
        | NONE =>
            if exists (not o null o #2) equations then by_function plain st
            else
              (case opened sequential st of
                Accepted st_open => finished sequential st_open
              | Refused _ => by_function plain st))
  in
    (case variable_messages definition reading of
      [] =>
        defined () |> TAT_Framework.map_answer (fn (st', (form, cm, tm)) =>
          (st', (form, cm, tm, TAT_Subscript_Syntax.of_state names st')))
    | messages => Refused messages)
  end

(*the callback: the input slot, the two goal slots, the resulting slot and the
  definition; one operation into the resulting slot, a failure anywhere its
  messages, both goal slots emptied*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Define.evaluate\<close>,
   on_interrupt = Remote_Procedure_Calling.Reraise,
   arg_schema =
     unpackTuple5 (#slot_unpacker env, #slot_unpacker env, #slot_unpacker env, #slot_unpacker env, unpack_definition),
   ret_schema = TAT_Framework.pack_answer pack_records,
   function = fn (input, completeness, termination, result, definition) =>
     let
       val answer =
         TAT_Common_Nodes.operation' result (fn () =>
           run definition {completeness = completeness, termination = termination} (#get input ()))
       val _ = (case answer of Refused _ => (#put completeness NONE; #put termination NONE) | Accepted _ => ())
     in answer end,
   timeout = NONE}))

end

end
