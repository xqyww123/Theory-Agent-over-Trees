theory TAT_Std
  imports Minilang_AoA.Minilang_AoA Concept.Concept
begin

text \<open>The theory every theory of a forest imports (docs/PLUGIN_SYSTEM.md §1): the
  \<open>stored_proof\<close> method, through Minilang_AoA, the \<open>concept\<close> command, through Concept,
  and the AoA tasks the plugin's proof constructions run under -- a \<open>Define\<close>'s two
  (docs/node_classes/DEFINE.md §7) and an \<open>Inductive\<close>'s one
  (docs/node_classes/INDUCTIVE.md §7) --, registered here once, so that AoA resolves them in
  the theory of every goal of the forest.  It sets the
  configuration option \<open>typedef_overloaded\<close> once, for every type definition of a
  forest (docs/node_classes/COMMON.md §4), and the concept mechanism's strict mode,
  \<open>concept_strict_mode\<close>, the default of a library built on it (docs/PLUGIN_SYSTEM.md
  §1).  Nothing of the framework: a finished forest builds on this session alone.\<close>

declare [[typedef_overloaded, concept_strict_mode]]

setup \<open>
  MiniLang_Agent_Plugin.register_task {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std.define\<close>]}
    {name = \<^unchecked_name>\<open>TAT.pattern_completeness\<close>}
  #> MiniLang_Agent_Plugin.register_task {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std.define\<close>]}
    {name = \<^unchecked_name>\<open>TAT.termination\<close>}
  #> MiniLang_Agent_Plugin.register_task {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std.inductive\<close>]}
    {name = \<^unchecked_name>\<open>TAT.monotonicity\<close>}
\<close>

end
