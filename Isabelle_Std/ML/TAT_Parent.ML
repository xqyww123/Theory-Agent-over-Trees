(*  Title:      Isabelle_Std/ML/TAT_Parent.ML

The reading of a `parent` written bare, shared by the classes whose node
extends a type by its name (docs/node_classes/COMMON.md §4; RECORD.md §6):
the text the command reads, and whether it is the parent applied to the
node's type parameters.
*)

structure TAT_Parent =
struct

datatype answer = datatype TAT_Framework.answer

(*the parent as the class's message carries it -- its text, and when it is
  bare its applied form with the sentence refusing a type parameter the
  rest of the node leaves unused, if any -- or none; read against the node's
  number of type parameters and its name.  A parent written with its
  arguments is read as written.  A bare one is parsed in the context,
  arities unchecked, and `arity` asked of its head: read as written when
  that takes no type parameters or is none of the class's kind -- refused
  then with the sentence, if any --, applied when it takes as many as the
  node declares, and refused otherwise with the sentence naming it, as the
  context prints it, by `noun`.*)
fun reading _ _ _ NONE = Accepted (NONE, false)
  | reading _ _ _ (SOME (text, NONE)) = Accepted (SOME text, false)
  | reading {noun, arity} ctxt (declared, name) (SOME (text, SOME (applied, unused))) =
      let
        val as_written =
          (case unused of NONE => Accepted (SOME text, false) | SOME message => Refused [message])
        val head =
          (case try (Syntax.parse_typ ctxt) text of
            SOME (Type (c, _)) => Option.map (pair c) (arity ctxt c)
          | _ => NONE)
      in
        (case head of
          NONE => as_written
        | SOME (_, 0) => as_written
        | SOME (c, n) =>
            if n = declared then Accepted (SOME applied, true)
            else
              Refused ["The parent " ^ noun ^ " `" ^ Proof_Context.extern_type ctxt c ^ "` takes " ^
                string_of_int n ^ (if n = 1 then " type argument; `" else " type arguments; `") ^
                name ^ "` declares " ^ string_of_int declared ^
                ": you must specify `parent` with its type arguments."])
      end

end
