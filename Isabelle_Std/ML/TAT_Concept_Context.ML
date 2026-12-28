(*  Title:      Isabelle_Std/ML/TAT_Concept_Context.ML

The ML half of the plugin's `ConceptContext` (isabelle_theory_agent/std/concept_context.py;
docs/node_classes/CONCEPT_CONTEXT.md §6): the beginning, which opens the context of an existing
concept or concept instance as `context <target> begin` does, and answers whether the target is
an instance and the notice.  The ending is `Concept`'s, `TAT.Concept.close`.
*)

structure TAT_Concept_Context =
struct

datatype answer = datatype TAT_Framework.answer

(*§6's sentence for a target that names neither a concept nor a concept instance*)
fun unknown target =
  Refused ["The target " ^ TAT_Theorem.quoted target ^ " is neither a concept nor a concept instance."]

(*the target that the hook of Isabelle's `context` answers for the text, asked before a locale
  or a class (named_target.ML); only the concept package adds to it, for its concepts and its
  instances, and it answers any text*)
fun other_target thy target =
  Named_Target.Other_Target.invoke (Context.Theory thy) (thy, (target, Position.none)) NONE

fun opening other =
  TAT_Framework.transition "context"
  |> Toplevel.begin_main_target true (Named_Target.init_other [] other)

(*the term abbreviations the block binds, laid out as the header's fixes; without Isabelle's own
  ?this and dots.  Printed with the abbreviations unbound: a bound one may fold in another's term*)
fun abbrevs lthy =
  let
    val binds =
      Vartab.dest (Variable.binds_of (fold Variable.unbind_term Auto_Bind.no_facts lthy))
    val pretty = Syntax.pretty_term (fold (Variable.unbind_term o #1) binds lthy)
    fun item keyword (xi, (T, t)) =
      Pretty.blk (4, [Pretty.str (keyword ^ " "), pretty (Var (xi, T)), Pretty.str " =",
        Pretty.brk 1, Pretty.quote (pretty t)])
  in
    (case binds of
      [] => []
    | b :: bs => map (Pretty.indent 2) (item "abbrevs" b :: map (item "  and") bs))
  end

(*the notice's parts (§6): the header, the target's own printing as `print_context` shows it --
  without the lines of concept syntax it adds where the context is visible --, for an instance
  followed by its local axiom, then the block's abbreviations; the block's structures; the lines
  of concept syntax as the tool `concept_syntax` lists them without short names.  The axiom and
  the structures are printed in the context the header is printed in*)
fun notice lthy place =
  let
    val thy = Proof_Context.theory_of lthy
    val ctxt = Proof_Context.init_global thy
    val axiom =
      (case place of
        Concept_Package.In_Instance x =>
          let val {axiom, rule, ...} = Concept_Instance.instance_elements thy x in
            [Pretty.indent 2 (Pretty.block [Pretty.str (Binding.name_of axiom ^ ":"), Pretty.brk 1,
              Pretty.quote (Syntax.pretty_term ctxt (Thm.concl_of rule))])]
          end
      | _ => [])
    val header =
      Pretty.chunks
        (Local_Theory.pretty (Context_Position.set_visible false lthy) @ axiom @ abbrevs lthy)
  in
    (*the header without markup, its indents as spaces: in the PIDE print mode the process runs in,
      Pretty.string_of leaves the indents to the markup*)
    (Pretty.pure_string_of header,
     map (TAT_Theorem.term_text ctxt o #2) (Concept_Notation.block_structures lthy),
     TAT_Concept_Syntax.lines lthy {names = false})
  end

(*the beginning: the target refused when the hook answers nothing, or when the context it opens
  is neither a concept's nor an instance's; else whether it is an instance's, and the notice*)
fun open_context target st =
  (case other_target (Toplevel.theory_of st) target of
    NONE => unknown target
  | SOME other =>
      TAT_Framework.apply_transition (opening other) st
      |> TAT_Framework.bind_answer (fn st' =>
        let val lthy = Toplevel.context_of st' in
          (case Concept_Package.place_of lthy of
            Concept_Package.Outside => unknown target
          | place as Concept_Package.In_Concept _ => Accepted (st', (false, notice lthy place))
          | place as Concept_Package.In_Instance _ => Accepted (st', (true, notice lthy place)))
        end))


(* the callback *)

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

val _ = Theory.setup (TAT_Framework.register_callback
  {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.ConceptContext.open\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple3 (#slot_unpacker env, #slot_unpacker env, unpackString),
    ret_schema =
      TAT_Framework.pack_answer
        (packPair (packBool, packTuple3 (packString, packList packString, packList packString))),
    function = fn (input, resulting, target) =>
      TAT_Common_Nodes.operation' resulting (fn () => open_context target (#get input ())),
    timeout = NONE}))

end

end
