(*  Title:      Isabelle_Std/ML/TAT_Concept_Rules.ML

The ML half of the tool `concept_rules` (isabelle_theory_agent/std/concept_rules.py;
docs/CONCEPT_RULES.md §5): each proposition read at a location, and the concept
rules the concept package would use on it as a goal and on it as a fact, each
printed in the location's context.
*)

structure TAT_Concept_Rules =
struct

(*the first rules of a group, each its name, empty for none, and its statement;
  the number of all*)
type group = (string * string) list * int

datatype reading =
    No_Constant of string               (*the head, printed*)
  | Rules of group * group              (*backward; forward*)

datatype answer =
    Unreadable of string list           (*Isabelle's message, its lines*)
  | Read of bool * reading              (*whether it has a premise*)

(*the proposition as a pattern, in the mode of Proof_Context.read_term_pattern:
  `?x` kept, `_` a variable, a type the text does not fix left open; the failure
  where it cannot be read, which Isabelle raises inside Par_Exn; an interrupt
  propagates*)
fun read_pattern ctxt =
  Exn.result (Syntax.read_prop (Proof_Context.set_mode Proof_Context.mode_pattern ctxt))

(*`\<And>` in front taken off, its variables fixed in a context of the proposition's
  own.  The variable of a `_` is applied to every variable bound above it, the
  innermost first (Term.replace_dummy_patterns), those just fixed its last
  arguments: these are dropped, so that it stays a pattern variable*)
fun focused ctxt prop =
  let
    val ((params, body), ctxt') = Variable.focus NONE prop ctxt
    val fixed = rev (map (Free o #2) params)
    val k = length fixed
    fun unapplied t =
      (case strip_comb t of
        (Var (xi as ("_dummy_", _), T), args) =>
          let
            val n = length args
            val args' = map unapplied args
          in
            if n >= k andalso eq_list (op aconv) (drop (n - k) args', fixed) then
              Var (xi, take (n - k) (binder_types T) ---> funpow n range_type T)
              |> rpair (take (n - k) args') |> list_comb
            else list_comb (Var (xi, T), args')
          end
      | (Abs (x, T, b), args) => list_comb (Abs (x, T, unapplied b), map unapplied args)
      | (h, args) => list_comb (h, map unapplied args))
  in (if k = 0 then body else unapplied body, ctxt') end

(*the head under the judgment of a goal or a fact; none for one that is no
  judgment of the object logic, such as a premise that is itself a rule, which is
  not asked about*)
fun judged_head ctxt t =
  if Object_Logic.is_judgment ctxt t then SOME (Term.head_of (Object_Logic.drop_judgment ctxt t))
  else NONE

(*the first `at_most` rules, printed in the location's context, and the count*)
fun group ctxt at_most rules = (map (TAT_Theorem.rule_texts ctxt) (take at_most rules), length rules)

(*a proposition read at the location whose context is `ctxt` (§5's five steps):
  the goal is the conclusion, the fact the first premise, both the proposition
  where it has no premise*)
fun answer ctxt at_most prop =
  let
    val (body, ctxt') = focused ctxt prop
    val prems = Logic.strip_imp_prems body
    val goal = Logic.strip_imp_concl body
    val fact = (case prems of first :: _ => first | [] => goal)
    val heads = map (judged_head ctxt') [goal, fact]
    fun rules ask (t, SOME _) = group ctxt at_most (ask ctxt' t)
      | rules _ (_, NONE) = ([], 0)
  in
    Read (not (null prems),
      (case find_first (fn h => not (is_Const h)) (map_filter I heads) of
        SOME h => No_Constant (TAT_Theorem.term_text ctxt' (Term.show_dummy_patterns h))   (*`_` as `_`, as find_theorems prints*)
      | NONE =>
          Rules (rules Concept_Search.backward_rules (goal, nth heads 0),
            rules Concept_Search.forward_rules (fact, nth heads 1))))
  end

(*one answer a proposition, each in the ascii the agent's text was sent in*)
fun lookup st (texts, at_most) =
  let val ctxt = Toplevel.context_of st in
    texts |> map (fn text =>
      (case read_pattern ctxt text of
        Exn.Res prop => answer ctxt at_most prop
      | Exn.Exn exn => Unreadable (maps split_lines (TAT_Framework.messages_of_errors (Runtime.exn_messages exn)))))
  end


(*** the callback ***)

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*a choice of two as `[x, nil]` or `[nil, y]`*)
fun pack_either (a, b) = packPair (packOption a, packOption b)

val pack_group = packPair (packList (packPair (packString, packString)), packInt)

val pack_reading = pack_either (packString, packPair (pack_group, pack_group)) o
  (fn No_Constant h => (SOME h, NONE) | Rules gs => (NONE, SOME gs))

val pack_answer = pack_either (packList packString, packPair (packBool, pack_reading)) o
  (fn Unreadable lines => (SOME lines, NONE) | Read r => (NONE, SOME r))

val _ = Theory.setup (TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Concept_Rules.lookup\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple3 (#slot_unpacker env, unpackList unpackString, unpackInt),
    ret_schema = packList pack_answer,
    function = fn (slot, texts, at_most) => lookup (#get slot ()) (texts, at_most),
    timeout = NONE}))

end

end
