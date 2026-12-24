(*  Title:      Isabelle_Std/ML/TAT_Concept_Instance.ML

The ML half of the plugin's `ConceptInstance` and `ConceptFamily`
(isabelle_theory_agent/std/concept_instance.py; docs/node_classes/CONCEPT_INSTANCE.md §6, §9).
An instance is the goal of `concept_instance`, opened with the checks on its place in a
family, its conditions and its parameters; after the admission, what the command defined.
Its callback is built by `TAT_Proof_Obligation.register` (COMMON.md §3).  A family is one
transition, `concept_family`.  The commands are the concept package's (contrib/concept).
*)

structure TAT_Concept_Instance =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the goal part of an instance as the Python class sends it (§6): the constant's or the
  family's name; the concept with its type arguments; the parameters, each its name and its
  type or none; the conditions, each its name, its proposition, and whether its structure is
  marked; the entries of `where`, each the path, the term and whether it is transparent, none
  for `inherit from family` -- every text in its ascii*)
type goal =
  string * string * (string * string option) list * (string * string * bool) list
    * (string * string * bool) list option

(*with it: the name as written where that is a member's full name, `int.group`; the conditions'
  `concept` fields, each its path and its text*)
type message = goal * string option * (string * string) list

val unpack_message =
  unpackTuple3
    (unpackTuple5 (unpackString, unpackString,
       unpackList (unpackPair (unpackString, unpackOption unpackString)),
       unpackList (unpackTuple3 (unpackString, unpackString, unpackBool)),
       unpackOption (unpackList (unpackTuple3 (unpackString, unpackString, unpackBool)))),
     unpackOption unpackString, unpackList (unpackPair (unpackString, unpackString)))

val quoted = TAT_Theorem.quoted

fun refused_if [] = Accepted ()
  | refused_if messages = Refused messages


(*** the checks before the command (§6) ***)

(*whether the instance is a member of the family `name`, by the command's own test
  (concept_instance.ML, read_spec): it stands in no concept's context, and `name` is a family*)
fun is_member lthy name =
  is_none (Concept_Package.block_of lthy) andalso
  Concept_Instance.is_family (Proof_Context.theory_of lthy) name

(*what only a member may say: `inherit from family`, and the member's full name as `name`*)
fun family_messages lthy (((name, _, _, _, entries), full_name, _) : message) =
  if is_member lthy name then []
  else
    (case (entries, full_name, is_some (Concept_Package.block_of lthy)) of
      (NONE, _, true) =>
        ["An instance in a concept's context is not a member of a family, so you cannot say " ^
          "\"inherit from family\"."]
    | (NONE, _, false) =>
        [quoted name ^ " is not a family, so you cannot say \"inherit from family\"."]
    | (_, SOME full, true) =>
        ["Bad name " ^ quoted full ^ ". If you meant " ^ quoted name ^
          " as a family, you cannot extend a family in a concept's context."]
    | (_, SOME full, false) =>
        [quoted name ^ " is not a family, so you cannot name the instance " ^ quoted full ^ "."]
    | _ => [])

(*the conditions' `concept` fields that name no concept, and the conditions that read as a type,
  which the command would take as a parameter; read as the command reads a condition
  (concept_instance.ML, read_if).  A structure premise's proposition, `group (K :: 'a group)`,
  never reads as a type*)
fun condition_messages lthy (((_, _, parameters, conditions, _), _, concepts) : message) =
  let
    val (_, ctxt) = Proof_Context.add_fixes_cmd (TAT_Theorem.fixes_of parameters) lthy
    fun a_type (i, (_, prop, _)) =
      if can (Proof_Context.read_typ_abbrev ctxt) prop
      then
        SOME ("The field " ^ quoted ("conditions[" ^ string_of_int i ^ "].term") ^
          " must be a proposition: " ^ quoted prop ^ " is a type.")
      else NONE
  in TAT_Theorem.concept_messages lthy concepts @ map_filter a_type (map_index I conditions) end


(*** the goal (§6) ***)

(*the concept with its type arguments, as the command reads it, those of a concept written
  without any left to inference*)
fun concept_of ctxt text =
  let
    val thy = Proof_Context.theory_of ctxt
    val (Ts, D) = the (Concept_Package.dest_written thy (Syntax.parse_typ ctxt text))
  in
    (if null Ts then map_index (uncurry Type_Infer.param) (#args (Concept_Type.the_info thy D))
     else map (Syntax.check_typ ctxt) Ts, D)
  end

fun spec ctxt ((name, concept, parameters, conditions, entries) : goal) : Concept_Instance.spec =
  {name = Binding.name name, concept = concept, others = NONE,
   where_ =
    map (fn (path, t, transparent) =>
      ((TAT_Mixfix.read_text Concept_Package.path "where path" ctxt path, t), transparent)) (these entries),
   rewrites = [],
   if_ = map (fn (a, prop, mark) => (Binding.name a, TAT_Theorem.marked (prop, mark))) conditions,
   for_ = TAT_Theorem.fixes_of parameters}

(*the command's own transition*)
fun transition goal =
  TAT_Framework.transition "concept_instance"
  |> Toplevel.local_theory_to_proof NONE NONE (fn lthy => Concept_Instance.instance_cmd (spec lthy goal) lthy)

(*the variables of the conditions that `parameters` does not declare, the conditions read as the
  premises of a lemma that fixes the parameters; none where they do not read*)
fun undeclared ((_, _, parameters, conditions, _) : goal) st =
  let
    val premises = map (fn (_, prop, mark) => (NONE, prop, mark)) conditions
    val lemma = TAT_Theorem.statement_transition "" ("lemma", "", parameters, premises, "True", [])
    val ctxt0 = Toplevel.context_of st
  in
    (case TAT_Framework.apply_transition lemma st of
      Accepted st' =>
        TAT_Theorem.undeclared parameters ctxt0
          (Term.add_free_names (TAT_Theorem.goal_statement ctxt0 st') [])
    | Refused _ => [])
  end

(*the conditions and the terms of `where` as one statement for THEOREM.md §6's sentences on what
  no structure reads, a structure mark on one condition being read in all of them: each field its
  path and its parse, with the context they are parsed in, which fixes the parameters.  A mark in
  a term of `where` governs that term alone; the term is held to the type of its component
  (TAT_Concept.held_to_component), where the concept and the path read.  None where one of the
  fields does not parse*)
fun statement lthy = try (fn (_, concept, parameters, conditions, entries) : goal =>
  let
    val (_, ctxt) = Proof_Context.add_fixes_cmd (TAT_Theorem.fixes_of parameters) lthy
    fun held path =
      the_default I (try (fn () => TAT_Concept.held_to_component ctxt (concept_of ctxt concept) path) ())
    fun fields name parse =
      map_index (fn (i, field) => (name ^ "[" ^ string_of_int i ^ "]", [parse field]))
    val terms = map_index (fn (i, _) => length conditions + i) (these entries)
  in
    (Concept_Notation.separate_terms terms ctxt,
      fields "conditions" (fn (_, prop, mark) => Syntax.parse_prop ctxt (TAT_Theorem.marked (prop, mark)))
        conditions @
      fields "where" (fn (path, t, _) => held path (Syntax.parse_term ctxt t)) (these entries))
  end)

(*on the open goal, whose context assumes the conditions first, in the order written: refused
  where a parameter occurs in no condition and in no term of `where`, but for a member of a
  family, whose parameters are those of the member it continues; yields the names of the
  conditions in which no variable occurs*)
fun checked member ((_, _, parameters, conditions, entries) : goal) ctxt0 st =
  let
    val {context = ctxt, ...} = Proof.goal (Toplevel.proof_of st)
    val props = map Thm.prop_of (take (length conditions) (Assumption.local_prems_of ctxt ctxt0))
    val terms = map (Syntax.parse_term ctxt o #2) (these entries)
    val unused =
      if member then []
      else TAT_Theorem.unused_in (fold Term.add_free_names (props @ terms) []) (map #1 parameters)
    fun closed prop = null (Term.add_frees prop []) andalso null (Term.add_tfrees prop [])
    val closed_conditions = map_filter (fn ((a, _, _), prop) => if closed prop then SOME a else NONE) (conditions ~~ props)
  in
    refused_if (TAT_Theorem.unused_sentence [("parameters", unused)])
    |> TAT_Framework.map_answer (fn () => (st, closed_conditions))
  end

(*`open_goal` (COMMON.md §3).  The undeclared variables of the conditions are told in place of
  the command's own messages, which name internal constants.  THEOREM.md §6's sentences on what no
  structure reads follow each refusal from the command on, the one that names no structure only the
  command's own messages; with the goal open, those that name one are yielded, before the names of
  the closed conditions*)
fun open_goal (message as (goal as (name, _, parameters, _, _), _, concepts) : message) st =
  let
    val lthy = Toplevel.context_of st
    val nouns = {whole = "instance", part = SOME "condition", named = true}
    fun structures () = TAT_Theorem.structure_messages nouns (the_list (statement lthy goal))
    fun reading () =
      TAT_Theorem.refusal_messages lthy
        (fn () => not (null concepts) orelse TAT_Theorem.names_a_concept lthy (map_filter #2 parameters))
        nouns (the_list (statement lthy goal))
  in
    refused_if (family_messages lthy message)
    |> TAT_Framework.bind_answer (fn () => refused_if (condition_messages lthy message))
    |> TAT_Framework.bind_answer (fn () =>
        (case TAT_Framework.apply_transition (transition goal) st of
          Refused messages =>
            (case undeclared goal st of
              [] => Refused (messages @ reading ())
            | names => Refused (TAT_Theorem.undeclared_sentence "parameters" names @ structures ()))
        | Accepted st' =>
            (case checked (is_member lthy name) goal lthy st' of
              Refused messages => Refused (messages @ structures ())
            | Accepted (st'', closed) => Accepted (st'', (structures (), closed)))))
  end


(*** after the admission: what the command defined (§6) ***)

(*the instance's name, `int.group`, `zmod` or `group.sub`; the constant defined, its name, its
  type and the short way of writing it, which only a concept's context has, or none; for a member
  that defines none, its concept, the concept whose type that one shares and the member whose
  constant is used*)
fun after_admission (((name, concept, _, _, _), _, _) : message) st =
  let
    val lthy = Toplevel.context_of st
    val thy = Proof_Context.theory_of lthy
    val member = is_member lthy name
    val (_, D) = concept_of lthy concept
    val full_name =
      if member then Concept_Type.member_name name D
      else Long_Name.qualify (the_default "" (Option.map Long_Name.base_name (Concept_Package.block_of lthy))) name
    val defined =
      (case if member then Concept_Type.get_member thy full_name else NONE of
        SOME {head = Concept_Type.Continued c, ...} =>
          let val {concept = (_, P), ...} = the (Concept_Type.get_instance thy c)
          in (NONE, SOME (Long_Name.base_name D, Long_Name.base_name P, Concept_Type.member_name name c)) end
      | _ =>
          let
            val (shown, T) = TAT_Theorem.constant_texts thy (Sign.full_name thy (Binding.qualified_name full_name))
            val short = the_single (TAT_Subscript_Syntax.of_state [name] st)
          in (SOME (shown, T, Option.map (enclose "(" ")" o quote) short), NONE) end)
  in Accepted (st, (full_name, #1 defined, #2 defined)) end


(*** the callbacks ***)

val _ = Theory.setup (TAT_Proof_Obligation.register
  {name = \<^unchecked_name>\<open>TAT.ConceptInstance.evaluate\<close>,
   message = unpack_message,
   open_goal = open_goal,
   after_admission = after_admission,
   records =
     packPair (packPair (packList packString, packList packString),
       packTuple3 (packString,
         packOption (packTuple3 (packString, packString, packOption packString)),
         packOption (packTuple3 (packString, packString, packString))))})

(*a family: the command's own transition*)
fun family_transition name =
  TAT_Framework.transition "concept_family"
  |> Toplevel.theory (Concept_Instance.declare_family (Binding.name name))

val _ = Theory.setup (TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.ConceptFamily.evaluate\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple3 (#slot_unpacker env, #slot_unpacker env, unpackString),
    ret_schema = packList packString,
    function = fn (input, resulting, name) =>
      TAT_Common_Nodes.operation resulting (fn () =>
        TAT_Framework.apply_transition (family_transition name) (#get input ())),
    timeout = NONE}))

end

end
