(*  Title:      Isabelle_Std/ML/TAT_Write_Experience.ML

The ML half of the tool `write_experience` (isabelle_theory_agent/std/write_experience.py;
docs/WRITE_EXPERIENCE.md §6): Isabelle_RPC's `Config.lookup` over a slot, through which the
semantic engine reads its embedding configuration in the context of the plugins' theories.
*)

structure TAT_Write_Experience =
struct

(*the context of the state the named slot holds*)
fun slot_context_unpacker (env : TAT_Framework.env) : Universal_Key.context_unpacker =
  #slot_unpacker env #>> (fn slot => Toplevel.generic_theory_of (#get slot ()))

(*Until the search layer's one list of callbacks comes to TAT (Semantic_Embedding's
  ai-artifacts/CONCEPT_SEARCH_PLAN.md §3.3): that list carries Config.lookup and replaces
  this registration.*)
val _ = Theory.setup (TAT_Framework.register_callbacks
  {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]}
  (fn env => [Config.make_config_lookup_callback (slot_context_unpacker env)]))

end
