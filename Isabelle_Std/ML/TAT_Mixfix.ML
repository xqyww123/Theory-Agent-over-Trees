(*  Title:      Isabelle_Std/ML/TAT_Mixfix.ML

A mixfix annotation as the plugin writes it (docs/node_classes/COMMON.md §4), read
with Isabelle's own parser of the annotation, Parse.mixfix, under the context's
keywords: what the file carries is what the command receives.  Attributes the
plugin writes are read so too, by Parse.attribs.
*)

signature TAT_MIXFIX =
sig
  val read_text : 'a parser -> string -> Proof.context -> string -> 'a
    (*Isar text read whole by the parser under the context's keywords; a text
      with a malformed symbol in any token is an error, Isabelle's own
      "Malformed symbolic character: <symbol>", as the build's token check
      refuses it; a text it does not read whole, "Malformed <what>: <text>";
      both the operation's messages*)
  val read_attribs : Proof.context -> string -> Token.src list
    (*attributes in brackets, `[simp, cong "R"]`, through Parse.attribs*)
  val read : Proof.context -> string option -> mixfix
    (*NoSyn for none; otherwise the annotation text in its ascii, parentheses
      included, as `mixfix_text` writes it, through Parse.mixfix*)
  val fixes : Proof.context -> (string * string option * string option) list ->
    (binding * string option * mixfix) list
    (*the variables as `Variable_With_Syntax`'s wire sends them -- each its name,
      its type or none, its annotation text or none -- as the commands take
      them, the annotation read under the context's keywords*)
end

structure TAT_Mixfix : TAT_MIXFIX =
struct

fun read_text parser what ctxt text =
  let
    val toks = Token.explode (Thy_Header.get_keywords' ctxt) Position.none text;
    val _ =
      (case find_first Symbol.is_malformed
          (maps (map Symbol_Pos.symbol o Input.source_explode o Token.input_of) toks) of
        SOME sym => error (Symbol.malformed_msg sym)
      | NONE => ());
  in
    (case Scan.read Token.stopper parser (filter Token.is_proper toks) of
      SOME x => x
    | NONE => error ("Malformed " ^ what ^ ": " ^ quote text))
  end

val read_attribs = read_text Parse.attribs "attributes"

fun read _ NONE = NoSyn
  | read ctxt (SOME text) = read_text Parse.mixfix "mixfix annotation" ctxt text

fun fixes ctxt variables =
  map (fn (name, typ, syntax) => (Binding.name name, typ, read ctxt syntax)) variables

end
