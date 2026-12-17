(*  Title:      Isabelle_Std/ML/TAT_Inductive.ML

The ML half of the plugin's `Inductive` (isabelle_theory_agent/std/inductive.py;
docs/node_classes/INDUCTIVE.md §6): the rules parsed as the `inductive` command
parses them, then read as it reads them, both under the command's bracket; the
definition refused when a rule uses a variable its `for_any` does not declare, or
declares one it does not use; the fixed parameters found on that reading -- or
the recorded ones taken -- with the notice's variables; and the definition made by
the command's own call, `Inductive.add_inductive_cmd`.
*)

structure TAT_Inductive =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*a rule as the Python class sends it: its name, its conclusion, its premises'
  propositions, its `for_any` variables each with its type or none -- every piece
  of Isabelle text in its ascii*)
type rule = string * string * string list * (string * string option) list

(*a monotonicity lemma as recorded (§6): its name; its statement and its
  variables, each with its type, as the evaluation printed them; what the texts
  name -- the head, the positions from 0 among the contracted arguments, and the
  head's type when the texts write it*)
type lemma =
  {name : string, statement : string, variables : (string * string) list,
   head : string, positions : int list, typ : string option}

(*the recorded `monos` (§6): the equations' names and the lemmas*)
type monos = string list * lemma list

fun lemma_wire ({name, statement, variables, head, positions, typ} : lemma) =
  (name, statement, variables, head, positions, typ)

val pack_monos =
  packPair (packList packString,
    packList (packTuple6 (packString, packString, packList (packPair (packString, packString)), packString,
      packList packInt, packOption packString) o lemma_wire))

val unpack_monos =
  unpackPair (unpackList unpackString,
    unpackList (unpackTuple6 (unpackString, unpackString, unpackList (unpackPair (unpackString, unpackString)),
      unpackString, unpackList unpackInt, unpackOption unpackString)
      >> (fn (name, statement, variables, head, positions, typ) =>
           {name = name, statement = statement, variables = variables, head = head, positions = positions,
            typ = typ})))

(*the facts as the command's `monos` clause cites them, in record order, the
  equations first; in a concept's block, where a fact is bound in its global form,
  a lemma in its local one*)
fun facts ctxt ((equations, lemmas) : monos) =
  let
    val local_form =
      if is_some (Concept_Package.block_of ctxt) then [Token.make_src ("of_concept", Position.none) []] else []
  in map (fn n => (Facts.named n, [])) equations @ map (fn {name, ...} => (Facts.named name, local_form)) lemmas end

fun no_facts ((equations, lemmas) : monos) = null equations andalso null lemmas

(*the definition: the kind, the constants as `Variable_With_Syntax`'s wire, the
  structures of the command's bracket, each with its concept's type, the rules, the
  recorded fixed parameters and the recorded `monos`, each NONE to be decided
  (COMMON.md §5)*)
type definition =
  string * (string * string option * string option) list * (string * string) list * rule list *
  string list option * monos option

(*as `message()` sends it: the kind, the rules' names, the constants, the
  structures, each rule's conclusion, premises and `for_any`, the two records*)
val unpack_definition =
  unpackTuple7 (unpackString, unpackList unpackString,
    unpackList (unpackTuple3 (unpackString, unpackOption unpackString, unpackOption unpackString)),
    unpackList (unpackPair (unpackString, unpackString)),
    unpackList (unpackTuple3 (unpackString, unpackList unpackString,
      unpackList (unpackPair (unpackString, unpackOption unpackString)))),
    unpackOption (unpackList unpackString),
    unpackOption unpack_monos)
  >> (fn (kind, names, constants, structures, rules, recorded, monos) =>
       (kind, constants, structures, map2 (fn name => fn (concl, prems, for_any) => (name, concl, prems, for_any)) names rules,
        recorded, monos) : definition)

(*** the command's arguments (§6) ***)

type args =
  (binding * string option * mixfix) list * (binding * string option * mixfix) list *
  Specification.multi_specs_cmd

(*the first type a rule's `for_any` gives a parameter, or none*)
fun first_type (rules : rule list) p =
  get_first (fn (_, _, _, for_any) => get_first (fn (v, T) => if v = p then T else NONE) for_any) rules

(*`cnames_syn`, `pnames_syn` and `specs` for the parameters `params`: each rule's
  `for_any` less the parameters*)
fun args ctxt ((_, constants, _, rules, _, _) : definition) params : args =
  (TAT_Mixfix.fixes ctxt constants,
   map (fn p => (Binding.name p, first_type rules p, NoSyn)) params,
   map (fn (name, concl, prems, for_any) =>
     (((Binding.name name, []), concl), prems,
      map (fn (v, T) => (Binding.name v, T, NoSyn)) (filter_out (member (op =) params o #1) for_any)))
     rules)

(*the marks the command's bracket holds: each structure with its concept's type*)
fun marks ((_, _, structures, _, _, _) : definition) = map (apsnd SOME) structures

(*** the parse (§6) ***)

(*each rule parsed, never checked, where the command parses it (specification.ML,
  prep_specs): in the context read_multi_specs leaves for the constants and the
  parameters, the bracket read into it, the rule's own `for_any` fixed; its
  conclusion and its premises*)
fun parsed ctxt ((cnames_syn, pnames_syn, specs) : args) =
  let val vars_ctxt = #2 (Specification.read_multi_specs (cnames_syn @ pnames_syn) [] ctxt) in
    specs |> map (fn ((_, concl), prems, for_any) =>
      let val rule_ctxt = #2 (vars_ctxt |> fold_map Proof_Context.read_var for_any |-> Proof_Context.add_fixes)
      in (Syntax.parse_prop rule_ctxt concl, map (Syntax.parse_prop rule_ctxt) prems) end)
  end

(*** step 1 (§6) ***)

(*step 1's reading: the predicates and the parameters, as Frees, and the rules,
  each closed over its own variables; a read that fails raises, the
  definition's failure*)
type reading = term list * term list * term list

fun read ctxt ((cnames_syn, pnames_syn, specs) : args) : reading =
  let
    val ((vars, intrs), _) = Specification.read_multi_specs (cnames_syn @ pnames_syn) specs ctxt
    val (cs, ps) = chop (length cnames_syn) (map (Free o apfst Binding.name_of o fst) vars)
  in (cs, ps, map snd intrs) end

(*a parsed term as it was written, outside the bracket's constant, which the parse
  puts around it once per mark (syntax_phases.ML, parse_term)*)
fun unbracketed (t as Const (c, _) $ u $ _) = if c = Proof_Context.implicit_structure_scopeN then unbracketed u else t
  | unbracketed t = t

(*how many of a rule's leading binders its closing added (specification.ML,
  close_form): all but those its conclusion binds itself, counted on its parse*)
fun closed_count rule (concl_parse, _) =
  length (Logic.strip_params rule) -
  length (Logic.strip_params (unbracketed (Type.strip_constraints concl_parse)))

(*** the variable checks (§6; COMMON.md §4) ***)

(*the free names of a rule's parse*)
fun parsed_frees (concl, prems) = fold Term.add_free_names (concl :: prems) []

(*§6's message on the variables a rule uses and its `for_any` does not declare, one
  per rule: of the binders its closing added, those free in its parse, which leaves
  out the variable of a `_`*)
fun undeclared_messages (rules : rule list) (intrs, parses) =
  map_index I (rules ~~ (intrs ~~ parses)) |> maps (fn (i, ((_, _, _, for_any), (rule, parse))) =>
    (case take (closed_count rule parse) (map fst (Logic.strip_params rule))
        |> inter (op =) (parsed_frees parse) |> subtract (op =) (map #1 for_any) |> sort_strings of
      [] => []
    | names =>
        [TAT_Theorem.undeclared_head names [] ^ " in " ^
          TAT_Theorem.quoted ("inductive_rules[" ^ string_of_int i ^ "]") ^
          (if length names = 1 then ": if it is a variable, declare it in that rule's `for_any`."
           else ": declare each one that is a variable in that rule's `for_any`.")]))

(*COMMON.md §4's message on the `for_any` variables, as the rules write them, that
  are not free in their rule's parse*)
fun unused_message (rules : rule list) parses =
  TAT_Theorem.unused_sentence (map_index (fn (i, ((_, _, _, for_any), parse)) =>
    ("inductive_rules[" ^ string_of_int i ^ "].statement.for_any",
     TAT_Theorem.unused_in (parsed_frees parse) (map #1 for_any)))
    (rules ~~ parses))

(*** the detection (§6) ***)

(*the occurrences in `t` as check_prem' finds them (inductive.ML): a subterm
  headed by one of the predicates (`cs`) taken whole, any other walked through
  its Abs body and both sides of $*)
fun occurrences cs t =
  if member (op =) cs (head_of t) then [t]
  else
    (case t of
      Abs (_, _, b) => occurrences cs b
    | t $ u => occurrences cs t @ occurrences cs u
    | _ => [])

(*on step 1's reading -- the rules read in the default mode, each closed over
  its own variables (specification.ML, close_form) -- the run of
  leading common variables and the notice's variables.  Each rule is taken
  apart as check_rule takes it, its binders substituted as Frees of their own
  names, a binder repeating a name free in the rule or an earlier binder's
  renamed apart (Term.variant_bounds): a `\<And>` written inside a conclusion stays
  apart from the rule's variable of the same name, as check_rule keeps it.  A
  rule's variable is one of the Frees of the binders the closing added -- the
  leading ones (`closed_count`, on its parse in `parses`) --, never one the
  context fixes.  A position's common variable is the Free every occurrence of
  every predicate carries there, equal by name and typ; none at any position
  when some predicate has no occurrence.  The run: the leading positions whose common
  variables are all different, each a rule's variable or a parameter step 1
  fixed.  The notice, while some premise has an occurrence: each rule's
  variable not in the run that is a later position's common variable, in
  position order*)
fun detect ((cs, ps, intrs) : reading) parses =
  let
    fun taken_apart (rule, parse) =
      let
        val params = Term.variant_bounds rule (Logic.strip_params rule)
        val frees = rev (map Free params)
        val concl = subst_bounds (frees, Logic.strip_assums_concl rule)
        val prems = map (curry subst_bounds frees) (Logic.strip_assums_hyp rule)
      in (map Free (take (closed_count rule parse) params), occurrences cs concl, maps (occurrences cs) prems) end
    val rules = map taken_apart (intrs ~~ parses)   (*each its variables, its conclusion's occurrences, its premises'*)
    val occs = maps (fn (_, concl_occs, prem_occs) => concl_occs @ prem_occs) rules
    fun common i =
      (case map (fn t => try (nth (snd (strip_comb t))) i) occs of
        (x as SOME (Free _)) :: xs => if forall (fn y => y = x) xs then x else NONE
      | _ => NONE)
    val commons =
      if forall (fn c => exists (fn t => head_of t = c) occs) cs
      then map common (0 upto fold (Integer.max o length o snd o strip_comb) occs 0 - 1)
      else []
    fun rule_variable x = forall (fn (frees, _, _) => member (op =) frees x) rules
    fun leading run (SOME x :: rest) =
          if (rule_variable x orelse member (op =) ps x) andalso not (member (op =) run x)
          then leading (run @ [x]) rest else run
      | leading run _ = run
    val run = leading [] commons
    val notice =
      if forall (fn (_, _, prem_occs) => null prem_occs) rules then []
      else
        map_filter I (drop (length run) commons)
        |> filter (fn x => rule_variable x andalso not (member (op =) run x))
        |> distinct (op =)
  in (map (fst o dest_Free) run, map (fst o dest_Free) notice) end

(*** the monotonicity facts: steps 3 to 5 (§6) ***)

(*step 3: the candidates in the premises of step 1's rules `rules`, every binder a
  Free named apart from the input context, so that every subterm has a type: each
  (h, ts, i) of an application `h t1 ... tn`, partial ones included, whose head
  is a constant or a variable the context fixes, not a predicate of `cs`, whose
  type ends in bool, and whose argument ti mentions a predicate and ends in bool*)
fun candidates ctxt cs rules =
  let
    fun has u = Term.exists_subterm (member (op aconv) cs) u
    fun boolish T = body_type T = HOLogic.boolT
    fun head_ok (Const _) = true
      | head_ok (v as Free (x, _)) = Variable.is_fixed ctxt x andalso not (member (op aconv) cs v)
      | head_ok _ = false
    fun fresh (x, T) used = let val (x', used') = Name.variant x used in (Free (x', T), used') end
    fun walk (Abs (x, T, b)) used = let val (v, used') = fresh (x, T) used in walk (subst_bound (v, b)) used' end
      | walk u used =
          let
            val (h, ts) = strip_comb u
            val here =
              if head_ok h andalso boolish (fastype_of u) then
                map_filter I (map_index (fn (i, a) =>
                  if has a andalso boolish (fastype_of a) then SOME (h, ts, i) else NONE) ts)
              else []
            val (inner, used') = (case h of Abs _ => walk h used | _ => ([], used))
            val (deeper, used'') = fold_map walk ts used'
          in (here @ inner @ flat deeper, used'') end
    fun rule_candidates rule used =
      let
        val (frees, used') = fold_map fresh (Logic.strip_params rule) used
        val prems = map (curry subst_bounds (rev frees)) (Logic.strip_assums_hyp rule)
      in fold_map walk prems used' |>> flat end
  in flat (#1 (fold_map rule_candidates rules (Variable.names_of ctxt))) end

(*step 4: the constants heading a rule `A --> B` of Isabelle's own set, A and B
  headed by that constant*)
fun mono_heads ctxt =
  Inductive.get_monos ctxt |> map_filter (fn th =>
    (case Thm.concl_of th of
      \<^Const_>\<open>Trueprop for \<^Const_>\<open>implies for l r\<close>\<close> =>
        (case (head_of l, head_of r) of
          (Const (a, _), Const (b, _)) => if a = b then SOME a else NONE
        | _ => NONE)
    | _ => NONE))

(*step 5: one group per head -- the constant at its application's type, or the
  fixed variable -- and the variables the context fixes that the application
  carries at its other positions, each with its position; in the order of first
  application, the positions the union, sorted*)
fun groups ctxt cands =
  let
    fun kept ts =
      map_filter (fn (j, a as Free (x, _)) => if Variable.is_fixed ctxt x then SOME (j, a) else NONE | _ => NONE)
        (map_index I ts)
    fun same ((h, k), (h', k')) =
      h aconv h' andalso eq_list (fn ((j, a), (j', a')) => j = j' andalso a aconv a') (k, k')
  in
    fold (fn (h, ts, i) => fn acc =>
      let val key = (h, kept ts) in
        (case find_index (fn (k, _) => same (k, key)) acc of
          ~1 => acc @ [(key, [i])]
        | n => nth_map n (apsnd (insert (op =) i)) acc)
      end) cands []
    |> map (apsnd (sort int_ord))
  end

(*the `mono` attribute on each of `ths`, in `ctxt`*)
fun with_monos ths ctxt = fold_rev (Context.proof_map o Thm.attribute_declaration Inductive.mono_add) ths ctxt

(*step 5's equations for a head: of a constant, the named equational entries of
  Spec_Rules whose term is the constant, alone or applied to what its definition
  depends on -- the structure of a concept's block, a variable a context fixes --,
  at a type of which the application's is an instance; and whose name reads back
  theorems the entry's own are instances of, which the `mono` attribute takes; the
  names that read back.  In a concept's block a definition is entered for the
  block's structure and under the qualifier `local`, while its fact is bound for
  every structure and without the qualifier*)
fun equations ctxt (Const (c, T)) =
      let
        val thy = Proof_Context.theory_of ctxt
        val constant = Const (c, Sign.the_const_type thy c)
        fun applied n = list_comb (constant, map (fn i => Var (("x", i), dummyT)) (1 upto n))
        fun at_T t = (case head_of t of Const (c', T') => c' = c andalso Sign.typ_instance thy (T, T') | _ => false)
        fun instance_of (th, rule) = Pattern.matches thy (Thm.full_prop_of th, Thm.full_prop_of rule)
        fun reads_back rules xname =
          (case try (Proof_Context.get_fact ctxt) (Facts.named xname) of
            SOME ths => eq_list instance_of (ths, rules) andalso can (with_monos ths) ctxt
          | NONE => false)
      in
        maps (Spec_Rules.retrieve ctxt o applied) (0 upto length (binder_types T))
        |> filter (fn {rough_classification, name, terms, ...} =>
             Spec_Rules.is_equational rough_classification andalso name <> "" andalso exists at_T terms)
        |> map_filter (fn {name, rules, ...} =>
             find_first (reads_back rules)
               [#2 (Proof_Context.markup_extern_fact ctxt name), perhaps Long_Name.dest_local name])
      end
  | equations _ _ = []

fun le a b = \<^Const>\<open>less_eq \<open>fastype_of a\<close> for a b\<close>

(*§6's lemma of a group: `P <= Q ==> h ... P ... <= h ... Q ...` at the head's
  full arity; an argument the group keeps as it is, every other a fresh variable
  -- P/Q, or P1/Q1, ... at the positions, c<k> elsewhere --, named apart from the
  context and from the base names of the statement's constants; what the texts
  name from the left side contracted by the context's abbreviations.  The
  statement printed on one line, the variables' types with their sorts.  The
  contracted head, and the lemma as a function of its name and of the head's
  type the texts write*)
fun lemma ctxt ((h, kept), positions) =
  let
    val Ts = binder_types (fastype_of h)
    val n = length Ts
    val slots = filter_out (AList.defined (op =) kept) (0 upto n - 1)
    val placeholders = map Free (Variable.variant_names ctxt (map (fn i => ("x", nth Ts i)) slots))
    fun placeholder i = nth placeholders (find_index (equal i) slots)
    fun argument f i = (case AList.lookup (op =) kept i of SOME a => a | NONE => f i)
    val (chead, cargs) =
      strip_comb (Proof_Context.contract_abbrevs ctxt (list_comb (h, map (argument placeholder) (0 upto n - 1))))
    fun contracted i = find_index (fn a => a aconv placeholder i) cargs
    val _ = if forall (fn i => contracted i >= 0) slots then ()
            else raise TAT_Framework.Bug "the contraction lost an argument of a monotonicity lemma"
    val many = length positions > 1
    fun rank i = string_of_int (find_index (equal i) positions + 1)
    fun pair_at i = map (fn v => (v ^ (if many then rank i else ""), nth Ts i)) ["P", "Q"]
    val specs = slots |> map (fn i =>
      if member (op =) positions i then pair_at i else [("c" ^ string_of_int (contracted i + 1), nth Ts i)])
    val bases = map Long_Name.base_name (Term.add_const_names h
      [\<^const_name>\<open>less_eq\<close>, \<^const_name>\<open>Trueprop\<close>, \<^const_name>\<open>Pure.imp\<close>])
    val names = Name.variant_names (fold Name.declare bases (Variable.names_of ctxt)) (flat specs)
    val vars_at = slots ~~ unflat specs (map Free names)
    fun side f = map (argument (f o the o AList.lookup (op =) vars_at)) (0 upto n - 1)
    val (ls, rs) = (side hd, side List.last)
    val statement =
      Logic.list_implies (map (fn i => HOLogic.mk_Trueprop (le (nth ls i) (nth rs i))) positions,
        HOLogic.mk_Trueprop (le (list_comb (h, ls)) (list_comb (h, rs))))
    val head =
      (case chead of
        Const (c, _) => Proof_Context.extern_const ctxt c
      | Free (x, _) => Variable.revert_fixed ctxt x
      | _ => raise TAT_Framework.Bug "the contracted head of a monotonicity lemma is no constant nor variable")
    val sorted = Config.put show_sorts true ctxt
  in
    (chead, fn name => fn typ =>
      {name = name, statement = TAT_Theorem.term_text ctxt statement,
       variables = map (apsnd (TAT_Theorem.typ_text sorted)) names, head = head,
       positions = map contracted positions, typ = typ} : lemma)
  end

(*a node's lemma names (§6): `<first predicate>_mono_`, `_mono_2_`, ...*)
fun lemma_name first 0 = first ^ "_mono_"
  | lemma_name first k = first ^ "_mono_" ^ string_of_int (k + 1) ^ "_"

(*steps 3 to 5 on step 1's reading in `ctxt`: the facts to add, the lemmas named
  after the first predicate, each lemma's head written with its type when another
  lemma has the same contracted head at a different type*)
fun facts_to_add ctxt ((cs, _, rules) : reading) : monos =
  let
    val heads = mono_heads ctxt
    val remaining =
      candidates ctxt cs rules |> filter_out (fn (Const (c, _), _, _) => member (op =) heads c | _ => false)
    val items = map (fn g as ((h, _), _) => (g, equations ctxt h)) (groups ctxt remaining)
    val first = fst (dest_Free (hd cs))
    val made = items |> filter (null o #2) |> map_index (fn (k, (g, _)) => apsnd (fn f => f (lemma_name first k))
      (lemma ctxt g))
    fun clash h h' = Term.aconv_untyped (h, h') andalso fastype_of h <> fastype_of h'
    val lemmas = made |> map (fn (h, make) =>
      make (if exists (clash h o #1) made then SOME (TAT_Theorem.typ_text ctxt (fastype_of h)) else NONE))
  in (distinct (op =) (maps #2 items), lemmas) end


(*** the evaluation (§6) ***)

(*steps 2 and 6: the call the command's parser makes (inductive.ML,
  gen_ind_decl), the marks of its bracket, the monotonicity facts `monos`*)
fun definition_transition coind marks ((cnames_syn, pnames_syn, specs) : args) monos =
  TAT_Framework.transition "inductive"
  |> Toplevel.bracket (SOME (marks, Position.none))
  |> Toplevel.local_theory NONE NONE
      (snd o Inductive.add_inductive_cmd true coind cnames_syn pnames_syn specs monos)

(*the opening function (§6): from a state, each lemma opened as `Theorem` opens
  its statement -- the `lemma` transition, refused when a variable is undeclared
  --, its goal taken, then the admission, in order; the goals and the state after
  the last admission.  The check refuses a recorded lemma whose constant an
  upstream change removed: read as a free variable the context does not fix,
  the admission would make it schematic, heading a mono rule that matches every
  goal, on which Isabelle's monotonicity proof runs forever*)
fun open_lemmas (lemmas : lemma list) st =
  fold (fn {name, statement, variables, ...} => TAT_Framework.bind_answer (fn (goals, st) =>
      TAT_Theorem.open_goal ("lemma", name, map (apsnd SOME) variables, [], statement) st
      |> TAT_Framework.bind_answer (fn (st', ()) =>
          TAT_Proof_Obligation.admit st'
          |> TAT_Framework.map_answer (pair (goals @ [TAT_Proof_Obligation.goal_of st'])))))
    lemmas (Accepted ([], st))

(*the definition with a record's facts, its lemmas opened before it; the state
  and the record*)
fun with_record define (record : monos) st =
  open_lemmas (#2 record) st
  |> TAT_Framework.bind_answer (define (facts (Toplevel.context_of st) record) o #2)
  |> TAT_Framework.map_answer (rpair record)

(*steps 2 to 6: step 2, accepted with the empty set; refused, steps 3 to 5 on
  step 1's reading, and with facts to add step 6, accepted with them; refused,
  or nothing to add, step 2's messages, the command's as written*)
fun decide define ctxt reading st =
  (case define [] st of
    Accepted st' => Accepted (st', ([], []))
  | Refused messages =>
      let val record = facts_to_add ctxt reading in
        if no_facts record then Refused messages
        else (case with_record define record st of Accepted r => Accepted r | Refused _ => Refused messages)
      end)

(*from the input state to the state after the definition, with the parameters
  run, the notice's variables, the `monos` record and the constants' subscript
  syntaxes: the rules parsed under the recorded parameters, none under NONE; step 1, read once;
  the two variable checks, whose messages refuse the definition; the detection; the
  parameters the recorded ones, or the run under NONE; the definition under the
  recorded `monos` while it works, decided otherwise -- under NONE, or a record
  that no longer works, its run refused; an empty record is step 2 itself*)
fun run (definition as (kind, constants, _, rules, recorded, monos) : definition) st =
  let
    val ctxt = Toplevel.context_of st
    val marked_ctxt = Proof_Context.read_bracket (marks definition) ctxt
    val recorded_args = args ctxt definition (these recorded)
    val parses = parsed marked_ctxt recorded_args
    val reading = read marked_ctxt recorded_args
  in
    (case undeclared_messages rules (#3 reading, parses) @ unused_message rules parses of
      [] =>
        let
          val (found, notice) = detect reading parses
          val params = the_default found recorded
          fun define facts = TAT_Framework.apply_transition
            (definition_transition (kind = "coinductive") (marks definition) (args ctxt definition params) facts)
          fun decided () = decide define ctxt reading st
        in
          (case monos of
            SOME record =>
              if no_facts record then decided ()
              else (case with_record define record st of Accepted r => Accepted r | Refused _ => decided ())
          | NONE => decided ())
          |> TAT_Framework.map_answer (fn (st', record) =>
              (st', (params, notice, record, TAT_Subscript_Syntax.of_state (map #1 constants) st')))
        end
    | messages => Refused messages)
  end

(*the callback: the input slot, the resulting slot and the definition; one
  operation into the resulting slot*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Inductive.evaluate\<close>,
   on_interrupt = Remote_Procedure_Calling.Reraise,
   arg_schema = unpackTuple3 (#slot_unpacker env, #slot_unpacker env, unpack_definition),
   ret_schema = TAT_Framework.pack_answer
     (packTuple4 (packList packString, packList packString, pack_monos, packList (packOption packString))),
         (*the parameters run, the notice's variables, the record, each constant's subscript syntax*)
   function = fn (input, result, definition) =>
     TAT_Common_Nodes.operation' result (fn () => run definition (#get input ())),
   timeout = NONE}))


(*** the jobs (§7) ***)

(*the lemmas' goals, opened from the input state before a job's fork; opening
  what the evaluation opened from the same state cannot be refused*)
fun goals input (lemmas : lemma list) =
  (case open_lemmas lemmas (#get input ()) of
    Accepted (goals, _) => goals
  | Refused messages => raise TAT_Framework.Bug ("a monotonicity lemma refused at a job: " ^ cat_lines messages))

(*a lemma's construction setup: the task `TAT.monotonicity`, its payload the
  head, the positions and the head's type, no hint, no whitelist, the goal not
  kept*)
fun setup ({head, positions, typ, ...} : lemma) : TAT_Proof_Obligation.setup =
  ({name = \<^unchecked_name>\<open>TAT.monotonicity\<close>, payload = packTuple3 (packString, packList packInt, packOption packString)
      (head, positions, typ)}, NONE, [], false)

(*the proof construction: the input slot and the record; the construction loop
  over the lemmas' goals, each under its setup, as the job's work*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = []} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Inductive.construct\<close>,
   on_interrupt = Remote_Procedure_Calling.Reraise,
   arg_schema = unpackPair (unpackPair (#slot_unpacker env, unpack_monos), unpackInt),    (*`forked`'s (args, id)*)
   ret_schema = packUnit,
   function = fn ((input, (_, lemmas)), id) =>
     let val items = goals input lemmas ~~ map setup lemmas in
       #fork_job env {id = id, work = TAT_Proof_Obligation.construct_each items}
     end,
   timeout = NONE}))

(*the proof check: the input slot, the record and each lemma's stored proof, or
  none; the check loop over the lemmas' goals as the job's work*)
val _ = Theory.setup (TAT_Framework.register_callback {python_packages = []} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Inductive.check\<close>,
   on_interrupt = Remote_Procedure_Calling.Reraise,
   arg_schema = unpackPair (unpackTuple3 (#slot_unpacker env, unpack_monos,
     unpackList (unpackOption TAT_Proof_Obligation.unpack_product)), unpackInt),
   ret_schema = packUnit,
   function = fn ((input, (_, lemmas), proofs), id) =>
     let val items = goals input lemmas ~~ proofs in
       #fork_job env {id = id, work = TAT_Proof_Obligation.check_each items}
     end,
   timeout = NONE}))

end

end
