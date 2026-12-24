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
  arities unchecked, and `arity` asked of its head: applied when that takes
  as many type parameters as the node declares; refused, when the class
  gives a `noun`, if it takes another positive number, with the sentence
  naming it by `noun` as the context prints it; read as written otherwise
  -- refused then with the unused parameter's sentence, if any.*)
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
          SOME (c, n) =>
            if n = 0 then as_written
            else if n = declared then Accepted (SOME applied, true)
            else
              (case noun of
                SOME noun =>
                  Refused ["The parent " ^ noun ^ " `" ^ Proof_Context.extern_type ctxt c ^ "` takes " ^
                    string_of_int n ^ (if n = 1 then " type argument; `" else " type arguments; `") ^
                    name ^ "` declares " ^ string_of_int declared ^
                    ": you must specify `parent` with its type arguments."]
              | NONE => as_written)
        | NONE => as_written)
      end

end
