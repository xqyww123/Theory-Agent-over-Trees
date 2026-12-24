(*  Title:      Isabelle_Std/ML/TAT_Record.ML

The ML half of the plugin's `Record` (isabelle_theory_agent/std/record.py;
docs/node_classes/RECORD.md §6): the definition as the Python class sends it,
handed to `Record.add_record_cmd` under `Local_Theory.global_form`, as the
`record` command of the localized record port (contrib/localized_record) hands
it, and run as one transition under `TAT_Common_Nodes.operation'`, after the
reading of a `parent` written bare (TAT_Parent.ML); the answer says whether
that `parent` was applied.
*)

structure TAT_Record =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the definition as the Python class sends it: the type parameters, each its
  name and its sort; the type's name; the parent or none -- its text as
  authored and, when it was authored bare, its applied form of RECORD.md §2
  with the sentence refusing a type parameter the fields leave unused, if
  any; the fields, each its name and its type -- every piece of Isabelle text
  in its ascii*)
type definition =
  (string * string option) list * string * (string * (string * string option) option) option *
    (string * string) list

val unpack_definition =
  unpackTuple4 (unpackList (unpackPair (unpackString, unpackOption unpackString)),
    unpackString,
    unpackOption (unpackPair (unpackString, unpackOption (unpackPair (unpackString, unpackOption unpackString)))),
    unpackList (unpackPair (unpackString, unpackString)))

(*the command's own transition, with the parent's text the command reads*)
fun transition ((parameters, name, _, fields) : definition) parent =
  TAT_Framework.transition "record"
  |> Toplevel.local_theory NONE NONE
      (Local_Theory.global_form
        (Record.add_record_cmd {overloaded = false} (parameters, Binding.name name) parent
          (map (fn (field, T) => (Binding.name field, T, NoSyn)) fields)))

(*RECORD.md §6: a bare parent read against the records, each with the number
  of its type parameters*)
val parent_reading =
  TAT_Parent.reading {noun = SOME "record",
    arity = fn ctxt => Option.map (length o #args) o Record.get_info (Proof_Context.theory_of ctxt)}

(*the run on the input slot's state: the resulting state, and whether a bare
  parent was applied*)
fun evaluate st (definition as (parameters, name, parent, _) : definition) =
  parent_reading (Toplevel.context_of st) (length parameters, name) parent
  |> TAT_Framework.bind_answer (fn (text, applied) =>
      TAT_Framework.apply_transition (transition definition text) st
      |> TAT_Framework.map_answer (rpair applied))

val _ = Theory.setup (TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Record.evaluate\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple3 (#slot_unpacker env, #slot_unpacker env, unpack_definition),
    ret_schema = TAT_Framework.pack_answer packBool,
    function = fn (input, result, definition) =>
      TAT_Common_Nodes.operation' result (fn () => evaluate (#get input ()) definition),
    timeout = NONE}))

end

end
