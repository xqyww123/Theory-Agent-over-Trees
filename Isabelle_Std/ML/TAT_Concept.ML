(*  Title:      Isabelle_Std/ML/TAT_Concept.ML

The ML half of the plugin's `Concept` (isabelle_theory_agent/std/concept.py;
docs/node_classes/CONCEPT.md §6): the beginning -- a bare parent read by
`TAT_Parent.reading`, the answer saying whether it was applied; each component's
type and each axiom's premises' `concept` fields judged, then the declaration by
`Concept_Package.declare'` and the block as one transition, then, in the state it
leaves, the axioms' variables, `defining_type`, each conclusion's parentheses, the
notice and the messages on what no structure reads (THEOREM.md §6) --, and the
ending, `end`.  The concept package (contrib/concept)
supplies the command's functions named here.
*)

structure TAT_Concept =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the header as the Python class sends it (§6, `declaration_wire`): whether the
  command carries `(no_type_reuse)`; the type parameters, each its name and its
  sort or none; the name; the parent or none, as `TAT_Parent.reading` takes it
  and, once read, the text the command reads; the components, each its name,
  whether it is a structure, its type or concept, a constant's annotation text or
  none and its `where` entries, each the path and the term; the concept's own
  abbreviations, each the schematic variable and the term; the axioms, each its
  name, the proposition as the file writes it, its `for_any` variables with their
  types or none, the proposition with the conclusion bare, its marks, whether
  `simp` and `cong_rule`'s relation or none, its abbreviations, each the
  schematic variable and the term, its premises' `concept` fields, each its
  path and text, and its premises of the second form the file writes without
  the mark, each its structure and its concept; whether `defining_type` is false --
  every text in its ascii*)
type component = string * bool * string * string option * (string * string) list
type axiom =
  string * string * (string * string option) list * string * (bool * string option) * (string * string) list
    * (string * string) list * (string * string) list
type 'parent header_data =
  bool * (string * string option) list * string * 'parent * component list * (string * string) list
    * axiom list * bool
type declaration = string option header_data

val unpack_declaration =
  unpackTuple8 (unpackBool, unpackList (unpackPair (unpackString, unpackOption unpackString)), unpackString,
    unpackOption (unpackPair (unpackString, unpackOption (unpackPair (unpackString, unpackOption unpackString)))),
    unpackList (unpackTuple5 (unpackString, unpackBool, unpackString, unpackOption unpackString,
      unpackList (unpackPair (unpackString, unpackString)))),
    unpackList (unpackPair (unpackString, unpackString)),
    unpackList (unpackTuple8 (unpackString, unpackString,
      unpackList (unpackPair (unpackString, unpackOption unpackString)), unpackString,
      unpackPair (unpackBool, unpackOption unpackString), unpackList (unpackPair (unpackString, unpackString)),
      unpackList (unpackPair (unpackString, unpackString)), unpackList (unpackPair (unpackString, unpackString)))),
    unpackBool)

(*the answer (§6): the messages; with none, the records -- whether each axiom's
  conclusion is written in parentheses, the attribute text TAT added to each or
  none --, the notice: whether the concept has a type of its own, its type, the
  type it reuses or none, the predicate's name and type, the constants, each its
  name, its type and the short way of writing it or none --, whether a bare
  parent was applied, and the messages on what no structure reads*)
type records = bool list * string option list
type notice = bool * string * string option * (string * string) * (string * string * string option) list

val pack_result =
  packTuple5 (packList packString,
    packOption (packPair (packList packBool, packList (packOption packString))),
    packOption (packTuple5 (packBool, packString, packOption packString, packPair (packString, packString),
      packList (packTuple3 (packString, packString, packOption packString)))),
    packBool, packList packString)

fun result (Accepted ((records, notice, structures, applied) : records * notice * string list * bool)) =
      ([], SOME records, SOME notice, applied, structures)
  | result (Refused messages) = (messages, NONE, NONE, false, [])

val quoted = TAT_Theorem.quoted

fun field i rest = "The field `components[" ^ string_of_int i ^ "]." ^ rest


(*** step 1: the components' types ***)

(*each component's type read as the command reads the header's types, together
  with the parent's, in `Type.mode_abbrev` (concept_package.ML, declare_type), and
  told a concept's type or not by `Concept_Package.dest_written`: a constant of a
  concept's type and a structure of another type refused*)
fun component_messages ctxt0 ((_, args, _, parent, components, _, _, _) : declaration) =
  let
    val thy = Proof_Context.theory_of ctxt0
    val args' = map (apsnd (Typedecl.read_constraint ctxt0)) args
    val ctxt = fold (Variable.declare_typ o TFree) args' ctxt0
    val Ts =
      Syntax.read_typs (Type.set_mode Type.mode_abbrev ctxt) (the_list parent @ map #3 components)
      |> drop (length (the_list parent))
    fun message (i, ((_, is_structure, text, _, _) : component, T)) =
      (case (is_structure, Concept_Package.dest_written thy T) of
        (false, SOME _) =>
          SOME (field i ("type` is a concept's type, " ^ quoted text ^ ": give it as `concept` instead of `type`."))
      | (true, NONE) =>
          SOME (TAT_Theorem.not_a_concept ("components[" ^ string_of_int i ^ "].concept") text)
      | _ => NONE)
  in map_filter message (map_index I (components ~~ Ts)) end


(*** steps 2 and 3: the declaration and the block, one transition ***)

(*the package's header: a `where` path read by the package's own parser; the
  concept's own abbreviations one `abbrevs` element before every axiom; each axiom
  an `assumes` clause of its own, `simp` in its binding where it carries the mark,
  its `for_any` variables the clause's `for`, its abbreviations the term bindings
  of the clause's `where`*)
fun header ctxt ((no_type_reuse, args, name, parent, components, abbrevs, axioms, _) : declaration)
    : Concept_Package.header =
  let
    fun where_entries [] = NONE
      | where_entries entries =
          SOME (Position.none,
            map (fn (path, t) => (TAT_Mixfix.read_text Concept_Package.path "where path" ctxt path, t)) entries)
    fun item (x, _, typ, mixfix, entries) =
      {name = Binding.name x, typ = typ, mixfix = TAT_Mixfix.read ctxt mixfix, where_ = where_entries entries}
    fun clause (a, declared, for_any, _, (simp, _), abbrevs, _, _) =
      ([((Binding.name a, if simp then TAT_Mixfix.read_attribs ctxt "[simp]" else []), [(declared, [])])],
        TAT_Theorem.fixes_of for_any, TAT_Theorem.abbrevs_of abbrevs)
  in
    {no_type_reuse = no_type_reuse, args = args, name = Binding.name name, major = parent,
     items = map item components,
     elements =
      (if null abbrevs then [] else [Concept_Package.Abbrevs (TAT_Theorem.abbrevs_of abbrevs)]) @
        map (Concept_Package.Assumes o clause) axioms}
  end

(*the attributes TAT adds to an axiom (§6): for one marked `cong_rule`, the text of
  `TAT_Theorem.cong_rule_text` on its proposition, kept in `added` by the axiom's
  name; none for any other*)
fun ask (axioms : axiom list) added ctxt b props =
  (case (AList.lookup (op =) (map (fn (a, _, _, _, (_, cong), _, _, _) => (a, cong)) axioms) (Binding.name_of b), props) of
    (SOME (SOME R), [prop]) =>
      let val text = TAT_Theorem.cong_rule_text ctxt prop R in
        added := AList.update (op =) (Binding.name_of b, text) (! added);
        TAT_Mixfix.read_attribs ctxt ("[" ^ text ^ "]")
      end
  | _ => [])

(*the command's own transition (concept_package.ML): the declaration, the concept
  package's text on a refused statement's error on for it alone, then its block opened as
  `begin` opens it; the concept's full name and what the entry point handed back
  of each axiom kept in `told` for the steps after it*)
fun declaration_transition concept_header ask told =
  TAT_Framework.transition "concept"
  |> Toplevel.begin_main_target true (fn thy =>
      let
        val hint = Concept_Notation.unmarked_structure_hint
        val (({name, ...}, read), thy') = Concept_Package.declare' ask concept_header (Config.put_global hint true thy)
        val thy'' = Config.restore_global hint thy thy'
        val _ = told := SOME (name, read)
      in Named_Target.init_other [] (Concept_Package.target (Concept_Package.concept_block thy'' name)) thy'' end)

(*the texts of a line between its quotes*)
fun quoted_texts line =
  map_index I (space_explode "\"" line) |> map_filter (fn (i, s) => if i mod 2 = 1 then SOME s else NONE)

(*the structure, the keys, the fact and the subscripted keys that the concept
  package's two lines on a structure not marked quote (CONCEPT_DESIGN_D_NOTATION.md
  12.2): the lines taken where they are the ones the package writes of them; none for
  any others*)
fun unmarked_lines first second =
  (case (quoted_texts first, quoted_texts second) of
    (K :: (rest as _ :: _ :: _), _ :: _ :: (subscripted as _ :: _)) =>
      let
        val (keys, fact) = split_last rest
        val written =
          "The structure " ^ quote K ^ " does not provide " ^ Concept_Type.commas_and (map quote keys) ^
            " here, as " ^ quote fact ^ " is not marked as an implicit structure"
        val written' =
          "If " ^ quote K ^ " is meant, please write " ^ quote (fact ^ " \<lbrakk>structure\<rbrakk>") ^
            (case keys of [_] => " or " | _ => ", or ") ^ Concept_Type.commas_and (map quote subscripted)
      in
        if first = written andalso second = written' andalso length subscripted = length keys
        then SOME {K = K, keys = keys, fact = fact, subscripted = subscripted}
        else NONE
      end
  | _ => NONE)

(*a refused declaration's message with the package's two lines on each structure
  taken out, each followed by THEOREM.md §6's sentence as a message of its own (§6
  step 7), by the first rule that applies, `axioms` each the names of its `for_any`
  variables and its premises of the second form written without the mark, each its
  structure and its concept: a premise on the structure gives the premise sentence,
  the field the statement of the axiom holding it, which need not be the one
  refused, `assumes` where it stands in several, its concept `...` where they
  differ; a `for_any` variable of that name gives it with the field `assumes` and
  the concept `...`; otherwise the subscript sentence with no field*)
fun reworded (axioms : (string list * (string * string) list) list) message =
  let
    fun sentence {K, keys, fact, subscripted} =
      let
        fun premise_sentence path concept =
          TAT_Theorem.structure_sentence (TAT_Theorem.not_read_head_of [path] keys) K
            (TAT_Theorem.premise_remedy {fact = fact, noun = "premise", named = false, K = K, concept = concept})
        val found =
          maps (fn (i, (_, premises)) => map_filter (fn (K', C) => if K' = K then SOME (i, C) else NONE) premises)
            (map_index I axioms)
      in
        (case found of
          (_, C) :: _ =>
            premise_sentence
              (case distinct (op =) (map #1 found) of
                [i] => "assumes[" ^ string_of_int i ^ "].statement"
              | _ => "assumes")
              (if forall (fn (_, C') => C' = C) found then "\"" ^ TAT_Theorem.json_text C ^ "\"" else "...")
        | [] =>
            if exists (fn (names, _) => member (op =) names K) axioms then premise_sentence "assumes" "..."
            else
              TAT_Theorem.structure_sentence (TAT_Theorem.not_read_head_of [] keys) K
                (TAT_Theorem.subscript_remedy subscripted))
      end
    fun scan (first :: second :: rest) =
          (case unmarked_lines first second of
            SOME quoted => scan rest ||> cons (sentence quoted)
          | NONE => scan (second :: rest) |>> cons first)
      | scan lines = (lines, [])
    val (lines, sentences) = scan (split_lines message)
  in cat_lines lines :: sentences end


(*** steps 4 to 6 and the notice, in the state the transition leaves ***)

(*step 4: one message on the undeclared variables over all the axioms, sorted,
  the axioms they occur in named; then COMMON.md §4's on the unused ones*)
fun variable_messages (axioms : axiom list) (read : Concept_Package.read_assumption list) =
  let
    val per_axiom = map (fn {undeclared, ...} => distinct (op =) (flat undeclared)) read
    val names = sort_strings (distinct (op =) (flat per_axiom))
    val occurring = map_filter (fn ((a, _, _, _, _, _, _, _), xs) => if null xs then NONE else SOME a) (axioms ~~ per_axiom)
    val undeclared_message =
      if null names then []
      else
        [TAT_Theorem.undeclared_head names occurring ^
          (if length names = 1 then
            ". If it is a component of the concept, declare it in `components`; if the axiom" ^
            (if length occurring = 1 then " is" else "s are") ^
            " to hold for every value of it, declare it in `for_any`."
           else
            ". Declare each one that is a component of the concept in `components`, and each one an axiom" ^
            " is to hold for every value of in `for_any`.")]
    val unused =
      map_index (fn (i, {unused_for, ...} : Concept_Package.read_assumption) =>
          ("assumes[" ^ string_of_int i ^ "]." ^ \<^unchecked_name>\<open>statement.for_any\<close>, flat unused_for))
        read
  in undeclared_message @ TAT_Theorem.unused_sentence unused end

(*step 5: `defining_type` false where the concept has a type of its own, one
  message per structure whose `where` leaves a component of it unspecified*)
fun type_messages not_defining thy name =
  if not_defining andalso #owner (Concept_Type.the_info thy name) = name then
    map (fn q => "The field `defining_type` must be true: `where` does not specify every component of " ^
        quoted q ^ ".")
      (Concept_Type.views_with_anonymous_fields thy name)
  else []

(*step 6: whether an axiom's conclusion keeps its parentheses: in the block, its
  `for_any` variables fixed and its abbreviations bound as the clause's `where`,
  unless its bare form reads to the term its declared form reads to; a form that
  does not read there keeps them*)
fun parenthesised lthy ((_, declared, for_any, bare, _, abbrevs, _, _) : axiom) =
  let
    val ctxt =
      #2 (lthy |> fold_map Proof_Context.read_var (TAT_Theorem.fixes_of for_any)
        |-> Proof_Context.add_fixes)
    val read =
      try (fn s => Syntax.check_prop ctxt (Specification.parse_prop_abbrevs ctxt (TAT_Theorem.abbrevs_of abbrevs) s))
  in (case (read declared, read bare) of (SOME t, SOME u) => not (t aconv u) | _ => true) end

(*the notice (§6), on the theory the declaration leaves: the head's types; the
  constants `Concept_Package.pretty_constants` lists after the predicate, each
  line as `Concept_Package.pretty_constant` writes it; a component's short way of
  writing it its symbols in `Concept_Print.print_of`, else its name with the
  structure's subscript*)
fun notice thy name (components : component list) : notice =
  let
    val ctxt = Proof_Context.init_global thy
    val {owner, scheme, args, ...} = Concept_Type.the_info thy name
    val owns = owner = name
    val typ = TAT_Theorem.typ_text ctxt
    val {components = printed, ...} = Concept_Print.print_of thy name
    val (s, _) = dest_Free (Concept_Notation.structure_of thy name)
    fun short x c =
      (case maps #symbols (filter (fn {const, concept, ...} => const = c andalso concept = name) printed) of
        [] => "(" ^ quote (x ^ "\<^bsub>" ^ s ^ "\<^esub>") ^ ")"
      | symbols => space_implode " " (map Pretty.unformatted_string_of symbols))
    val constants =
      map (fn v => (Long_Name.append name v, NONE)) (Concept_Type.reserved_view_names thy name) @
      map (fn (x, _, _, _, _) => (Long_Name.append name x, SOME x)) components
  in
    (owns, typ (if owns then scheme else Type (name, map TFree args)), if owns then NONE else SOME (typ scheme),
     TAT_Theorem.constant_texts thy name,
     map (fn (c, x) =>
         let val (shown, T) = TAT_Theorem.constant_texts thy c
         in (shown, T, Option.map (fn x => short x c) x) end)
       constants)
  end

(*the axioms as THEOREM.md §6's sentences take the statements: parsed in the
  block `lthy` as the package parses its clauses -- an axiom's `for_any`
  variables the clause's `for`, its abbreviations the clause's `where` --, each
  under `assumes[i].statement`; none where they do not parse*)
fun axiom_statements lthy (axioms : axiom list) =
  try (Specification.parse_multi_specs_abbrevs []
    (map (fn (_, declared, for_any, _, _, _, _, _) => ((Binding.empty_atts, declared), [], TAT_Theorem.fixes_of for_any)) axioms)
    (map (fn (_, _, _, _, _, abbrevs, _, _) => TAT_Theorem.abbrevs_of abbrevs) axioms)) lthy
  |> these
  |> map_index (fn (i, (clause_ctxt, (concl, _))) => (clause_ctxt, [("assumes[" ^ string_of_int i ^ "].statement", [concl])]))

(*a parse of the term that a `where` entry of a structure of the concept `p` gives
  at the text `path`, held to the type `Concept_Type.clause_type` gives the path,
  as the package reads it, but for the type of a structure, for which a structure
  of a more special concept may be given*)
fun held_to_component ctxt p path =
  let
    val thy = Proof_Context.theory_of ctxt
    val T = Concept_Type.clause_type thy p (TAT_Mixfix.read_text Concept_Package.path "where path" ctxt path)
  in if is_some (Concept_Package.dest_written thy T) then I else Type.constraint T end

(*each `where` term of a component as a statement of its own, read in the block
  `lthy` by `held_to_component`; one that does not read left out*)
fun where_statements lthy (components : component list) =
  let
    val thy = Proof_Context.theory_of lthy
    fun statement p i j (path, t) =
      (lthy, [("components[" ^ string_of_int i ^ "].where[" ^ string_of_int j ^ "].term",
        [held_to_component lthy p path (Syntax.parse_term lthy t)])])
    fun statements (i, (_, _, typ, _, entries) : component) =
      (case try (Concept_Package.dest_written thy o Syntax.read_typ (Type.set_mode Type.mode_abbrev lthy)) typ of
        SOME (SOME p) => map_filter (try (fn (j, entry) => statement p i j entry)) (map_index I entries)
      | _ => [])
  in maps statements (map_index I components) end

(*each of the concept's own abbreviations' terms as a statement of its own, read
  in the block `lthy`; one that does not parse left out*)
fun abbrev_statements lthy abbrevs =
  abbrevs |> map_index I |> map_filter (try (fn (j, (_, t)) =>
    (lthy, [("abbrevs[" ^ string_of_int j ^ "].term", [Syntax.parse_term lthy t])])))

(*THEOREM.md §6's notice on what a concept provides and no structure reads, for
  the axioms, then the `where` terms and the concept's own abbreviations, whose
  remedy is the subscript*)
fun structure_messages lthy ((_, _, _, _, components, abbrevs, axioms, _) : declaration) =
  TAT_Theorem.structure_messages {whole = "statement", part = SOME "premise", named = false}
    (axiom_statements lthy axioms) @
  TAT_Theorem.structure_messages {whole = "statement", part = NONE, named = false}
    (where_statements lthy components @ abbrev_statements lthy abbrevs)

(*steps 4 and 5 refuse the run, their messages joined, step 4's followed by
  `structure_messages`; else step 6, the texts `ask` added, the notice and
  `structure_messages`*)
fun opened (declaration as (_, _, _, _, components, _, axioms, not_defining) : declaration) (name, read) added st =
  let
    val lthy = Toplevel.context_of st
    val thy = Proof_Context.theory_of lthy
    val rule_attributes = map (fn (a, _, _, _, _, _, _, _) => AList.lookup (op =) added a) axioms
    val variables =
      (case variable_messages axioms read of [] => [] | messages => messages @ structure_messages lthy declaration)
  in
    (case variables @ type_messages not_defining thy name of
      [] =>
        Accepted (st, ((map (parenthesised lthy) axioms, rule_attributes), notice thy name components,
          structure_messages lthy declaration))
    | messages => Refused messages)
  end

(*a bare parent read as Record's is, against the concepts' types, a count that
  differs read as written (§6)*)
val parent_reading =
  TAT_Parent.reading {noun = NONE,
    arity = fn ctxt => Option.map (length o #args) o Concept_Type.get_info (Proof_Context.theory_of ctxt)}

(*the beginning: the parent's reading; step 1 -- the components' types, then the
  axioms' premises' `concept` fields (TAT_Theorem.concept_messages) --, then the
  transition, its refusal's messages `reworded`, then the steps after it; the
  answer says whether the parent was applied*)
fun open_block ((no_type_reuse, args, name, sent, components, abbrevs, axioms, not_defining)
    : (string * (string * string option) option) option header_data) st =
  let val ctxt = Proof_Context.init_global (Toplevel.theory_of st) in
    parent_reading ctxt (length args, name) sent
    |> TAT_Framework.bind_answer (fn (parent, applied) =>
      let val declaration = (no_type_reuse, args, name, parent, components, abbrevs, axioms, not_defining) in
        (case component_messages ctxt declaration @ TAT_Theorem.concept_messages ctxt (maps #7 axioms) of
          [] =>
            let
              val told = Unsynchronized.ref NONE
              val added = Unsynchronized.ref []
            in
              TAT_Framework.apply_transition
                (declaration_transition (header ctxt declaration) (ask axioms added) told) st
              |> (fn Refused messages =>
                    Refused (maps (reworded (map (fn (_, _, for_any, _, _, _, _, unmarked) =>
                      (map #1 for_any, unmarked)) axioms)) messages)
                  | answer => answer)
              |> TAT_Framework.bind_answer (fn st' => opened declaration (the (! told)) (! added) st')
              |> TAT_Framework.map_answer (fn (st', (records, notice, structures)) =>
                  (st', (records, notice, structures, applied)))
            end
        | messages => Refused messages)
      end)
  end


(*** the ending (§6) ***)

val end_transition = TAT_Framework.transition "end" |> Toplevel.end_context


(*** the concept mechanism's strict mode in every theory of the forest (PLUGIN_SYSTEM §1); zone D's
  warning and its text on a refused statement's error off: TAT reads no warning, and gives its own
  sentences (§6) ***)

val _ = Theory.setup (TAT_Framework.register_theory_setup
  (Config.put_global Concept_Package.strict_mode true
    #> Config.put_global Concept_Notation.unmarked_structure_warning false
    #> Config.put_global Concept_Notation.unmarked_structure_hint false))


(*** the callbacks ***)

val _ = Theory.setup (TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Concept.open\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackTuple3 (#slot_unpacker env, #slot_unpacker env, unpack_declaration),
    ret_schema = pack_result,
    function = fn (input, resulting, declaration) =>
      result (TAT_Common_Nodes.operation' resulting (fn () => open_block declaration (#get input ()))),
    timeout = NONE}))

val _ = Theory.setup (TAT_Framework.register_callback {python_packages = [\<^unchecked_name>\<open>isabelle_theory_agent.std\<close>]} (fn env =>
  {name = \<^unchecked_name>\<open>TAT.Concept.close\<close>,
    on_interrupt = Remote_Procedure_Calling.Reraise,
    arg_schema = unpackPair (#slot_unpacker env, #slot_unpacker env),
    ret_schema = packList packString,
    function = fn (input, resulting) =>
      TAT_Common_Nodes.operation resulting (fn () => TAT_Framework.apply_transition end_transition (#get input ())),
    timeout = NONE}))

end

end
