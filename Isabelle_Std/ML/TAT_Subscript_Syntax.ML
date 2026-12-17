(*  Title:      Isabelle_Std/ML/TAT_Subscript_Syntax.ML

The subscript syntax of the constants a node's command defined, as `Inductive` and
`Define` show it (docs/node_classes/COMMON.md §4): how a constant that a concept's
block defines and that takes the block's structure is written with it.
*)

signature TAT_SUBSCRIPT_SYNTAX =
sig
  val of_state : string list -> Toplevel.state -> string option list
    (*for each constant, by the name its command defined it under, in the state
      after the command: its symbol with the structure's subscript, or its name
      with it where it has no symbol; NONE for a constant that does not take the
      structure, and outside a concept's block*)
end

structure TAT_Subscript_Syntax : TAT_SUBSCRIPT_SYNTAX =
struct

(*from the concept's own table, where the definition entered each constant under its
  name, and under its symbol when it has one, as a term over the block's structure:
  the constant applied to the structure, or the constant alone*)
fun of_state names st =
  let
    val ctxt = Toplevel.context_of st
    val thy = Proof_Context.theory_of ctxt
    fun in_block concept =
      let
        val entries = Concept_Notation.own_entries thy concept
        val (structure_name, _) = dest_Free (Concept_Notation.structure_of thy concept)
        fun syntax name =
          (case find_first (fn {key, ...} => key = name) entries of
            NONE => raise TAT_Framework.Bug ("no constant " ^ quote name ^ " in the table of the concept " ^ quote concept)
          | SOME {term = Const _, ...} => NONE
          | SOME {term, ...} =>
              let val symbol =
                find_first (fn {key, term = t, ...} => Concept_Notation.is_symbol_key key andalso t aconv term) entries
              in SOME (Concept_Notation.key_text thy (the_default name (Option.map #key symbol)) (SOME structure_name)) end)
      in map syntax names end
  in (case Concept_Package.block_of ctxt of SOME concept => in_block concept | NONE => map (K NONE) names) end

end
