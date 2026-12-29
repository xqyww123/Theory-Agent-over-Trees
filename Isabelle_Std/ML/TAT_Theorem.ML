(*  Title:      Isabelle_Std/ML/TAT_Theorem.ML

The ML half of the plugin's `Theorem` (isabelle_theory_agent/std/theorem.py;
docs/node_classes/THEOREM.md §6): the statement opened as the `lemma` command's
goal, with the undeclared-variable and unused-variable checks on it and the
notice on what a concept provides and no structure reads, the fact's
attributes decided on the open goal from the agent's marks (§6); after the
admission, the hint on a lemma that could be marked `concept_rule`.  The callback
is built by `TAT_Proof_Obligation.register` (COMMON.md §3), whose are also the
admission, the proof construction and the proof check.
*)

structure TAT_Theorem =
struct

datatype answer = datatype TAT_Framework.answer

local open MessagePackBinIO.Pack MessagePackBinIO.Unpack in

(*the statement as the Python class sends it: the kind, the fact's name, the
  `for_any` variables with their types, the premises -- each its name or none,
  its proposition, and whether it is marked, a structure's --, the conclusion,
  and the abbreviations, each the schematic variable and the term; every term
  and type in its ascii*)
type statement =
  string * string * (string * string option) list * (string option * string * bool) list * string
    * (string * string) list

val unpack_statement =
  unpackTuple6 (unpackString, unpackString,
    unpackList (unpackPair (unpackString, unpackOption unpackString)),
    unpackList (unpackTuple3 (unpackOption unpackString, unpackString, unpackBool)),
    unpackString, unpackList (unpackPair (unpackString, unpackString)))

(*the agent's marks as the Python class sends them (§6): `simp`; `concept_rule`'s
  `safe`, none without the mark; `cong_rule`'s relation, none without the mark;
  then the attribute recorded for `concept_rule` and the one for `cong_rule`, none
  until an evaluation recorded one*)
type marks = bool * bool option * string option * string option * string option

val unpack_marks =
  unpackTuple5 (unpackBool, unpackOption unpackBool, unpackOption unpackString,
    unpackOption unpackString, unpackOption unpackString)

(*what the command is run with: `simp`, and the attribute written for each rule
  mark, none for none*)
type written = {simp : bool, concept_rule : string option, cong_rule : string option}

(*the text in the fact's brackets, in the order written (§5)*)
fun attributes_text ({simp, concept_rule, cong_rule} : written) =
  commas ((if simp then ["simp"] else []) @ the_list concept_rule @ the_list cong_rule)

(*a premise's proposition as a command takes it: a marked one carries the
  structure mark in its input, as `(structure)` after it does
  (Parse.marked_prop)*)
fun marked (prop, is_marked) =
  if is_marked then Syntax.add_structure_mark Position.none (Syntax.implode_input (Input.string prop)) else prop

(*a premise as `assumes` takes it*)
fun premise (name, prop, is_marked) =
  ((the_default Binding.empty (Option.map Binding.name name), []), [(marked (prop, is_marked), [])])

(*a `for_any` list as a command's fixes*)
fun fixes_of for_any = map (fn (v, T) => (Binding.name v, T, NoSyn)) for_any

(*a statement's abbreviations as the `abbrevs` element and a clause's `where`
  take them (Parse_Spec.abbrevs)*)
fun abbrevs_of abbrevs = map (apfst (the o Lexicon.read_variable)) abbrevs

(*the `lemma` command's own transition in its long form (Pure.thy's `theorem`),
  the fact's attributes the text `attributes` read as the file has it in
  brackets, none where it is empty; the kind names the transition alone,
  Isabelle's kind being Thm.theoremK for every one of the four commands*)
fun statement_transition attributes ((kind, name, for_any, premises, conclusion, abbrevs) : statement) =
  TAT_Framework.transition kind
  |> Toplevel.local_theory_to_proof NONE NONE (fn lthy =>
      Specification.theorem_cmd {verbose = true, long = true, kind = Thm.theoremK} NONE (K I)
        (Binding.name name,
          if attributes = "" then [] else TAT_Mixfix.read_attribs lthy ("[" ^ attributes ^ "]")) []
        [Element.Fixes (fixes_of for_any),
         Element.Abbrevs (abbrevs_of abbrevs),
         Element.Assumes (map premise premises)]
        (Element.Shows [(Binding.empty_atts, [(conclusion, [])])]) lthy)

(*the statement of the goal open in `st`, as written: the premises assumed past
  the input state's context `ctxt0`, then the conclusion.  Its free names are
  those the variable checks read; the fact the attributes act on is its export*)
fun goal_statement ctxt0 st =
  let val {context, goal, ...} = Proof.goal (Toplevel.proof_of st) in
    Logic.list_implies (map Thm.prop_of (Assumption.local_prems_of context ctxt0),
      Logic.unprotect (Thm.concl_of goal))
  end

(*§6's undeclared-variable check: the free names that `for_any` does not
  declare and the input state's context `ctxt0` does not fix (a concept's
  structure inside its block, CONCEPT.md §6), which Isabelle fixed by itself;
  sorted*)
fun undeclared for_any ctxt0 frees =
  sort_strings (filter_out (Variable.is_fixed ctxt0) (subtract (op =) (map #1 for_any) frees))

(*the unused-variable check (COMMON.md §4): the declared `names` not among the
  free names `frees`, in order*)
fun unused_in frees names = subtract (op =) frees names

(*names joined by `, ` with `last` before the final one, the twin of the
  framework's `exceptions.series`*)
fun series _ [one] = one
  | series last names = String.concatWith ", " (take (length names - 1) names) ^ " " ^ last ^ " " ^ List.last names

fun quoted name = "`" ^ name ^ "`"

(*the sentence on a field whose text is not a concept with its type arguments*)
fun not_a_concept field text =
  "The field " ^ quoted field ^ " must be a concept with its type arguments, such as `'a group`: " ^
    quoted text ^ " is not one."

(*the check of a premise's `concept` (THEOREM.md §6): each pair a field's path and
  its text, read as a type in `ctxt` with type abbreviations kept, as a concept's
  header reads its types (concept_package.ML, declare_type), and told a concept's
  type or not by `Concept_Package.dest_written`; a sentence for each that is not*)
fun concept_messages ctxt fields =
  let
    val thy = Proof_Context.theory_of ctxt
    val Ts = Syntax.read_typs (Type.set_mode Type.mode_abbrev ctxt) (map #2 fields)
    fun message ((field, text), T) =
      if is_some (Concept_Package.dest_written thy T) then NONE else SOME (not_a_concept field text)
  in map_filter message (fields ~~ Ts) end

(*a term, and a type, printed on one line in `ctxt`, Isabelle's markup stripped;
  a type's sorts under `show_sorts` in `ctxt`*)
fun term_text ctxt t = Protocol_Message.clean_output (Pretty.unformatted_string_of (Syntax.pretty_term ctxt t))
fun typ_text ctxt T = Protocol_Message.clean_output (Pretty.unformatted_string_of (Syntax.pretty_typ ctxt T))

(*a constant's name and its type, as a notice shows them*)
fun constant_texts thy c =
  let val ctxt = Proof_Context.init_global thy in
    (Proof_Context.extern_const ctxt c,
     typ_text ctxt (Logic.unvarifyT_global (Consts.type_scheme (Sign.consts_of thy) c)))
  end

(*the head of an undeclared-variable sentence, `Theorem`'s and a concept's
  axiom's (§6; CONCEPT.md §6): the variables, then the axioms they occur in
  when any are named, each list by `series`, the nouns in number*)
fun undeclared_head names axioms =
  "Undeclared variable" ^ (if length names = 1 then " " else "s ") ^ series "and" (map quoted names)
  ^ (if null axioms then ""
     else " in the axiom" ^ (if length axioms = 1 then " " else "s ") ^ series "and" (map quoted axioms))

(*the one message on variables that the list `field` of the construct does not
  declare; no message when there is none*)
fun undeclared_sentence _ [] = []
  | undeclared_sentence field names =
      [undeclared_head names [] ^ ": declare " ^ (if length names = 1 then "it" else "them") ^
        " in " ^ quoted field ^ "."]

(*COMMON.md §4's one message on unused variables: each `for_any` list as its
  path and its unused names, in field order; a list with none left out; no
  message when none has one*)
fun unused_sentence groups =
  (case filter_out (null o #2) groups of
    [] => []
  | groups' =>
      let
        val clauses = groups' |> map_index (fn (i, (path, names)) =>
          (if i = 0 then "The" else "the") ^ " field `" ^ path ^ "` declares " ^ space_implode " " (map quoted names))
        val joined = (case split_last clauses of ([], one) => one | (front, last) => commas front ^ ", and " ^ last)
      in [joined ^ (if length (maps #2 groups') = 1 then ", but it is not used." else ", but they are not used.")] end)

(*** a command's specifications that each declare their own `for_any`: `Define`'s
  equations, `Inductive`'s rules (COMMON.md §4) ***)

(*how many of the leading binders of a specification, as read_multi_specs reads
  it, its closing added (specification.ML, close_form): all but those its
  proposition binds itself, counted on its parse*)
fun closed_count prop (concl_parse, _) =
  length (Logic.strip_params prop) -
  length (Logic.strip_params (Type.strip_constraints concl_parse))

(*the names of the binders its closing added that are free in its parse, which
  leaves out the variable of a `_`*)
fun closed_variables prop (parse as (concl, prems)) =
  take (closed_count prop parse) (map fst (Logic.strip_params prop))
  |> inter (op =) (fold Term.add_free_names (concl :: prems) [])

(*the messages on the variables of the specifications in `field`: one for each that
  uses variables its `for_any` does not declare, `noun` its name in the sentence,
  then the one on the declared ones that nothing uses, `for_any` the list's path
  in an item.  Undeclared are the `closed_variables` not declared; a name that a
  concept's block gives a meaning is free in the parse and no binder.  `props` the
  specifications as read, `parses` as Specification.parse_multi_specs_abbrevs
  parses them*)
fun variable_messages {field, noun, for_any = path} for_anys (props, parses) =
  let
    fun item i = field ^ "[" ^ string_of_int i ^ "]"
    val declared = map (map fst) for_anys
    val frees = map (fn (concl, prems) => fold Term.add_free_names (concl :: prems) []) parses
    fun undeclared ((prop, parse), names') = closed_variables prop parse |> subtract (op =) names' |> sort_strings
    fun message (_, []) = []
      | message (i, names) =
          [undeclared_head names [] ^ " in " ^ quoted (item i) ^
            (if length names = 1 then ": if it is a variable, declare it in that " ^ noun ^ "'s `for_any`."
             else ": declare each one that is a variable in that " ^ noun ^ "'s `for_any`.")]
  in
    maps message (map_index I (map undeclared (props ~~ parses ~~ declared))) @
    unused_sentence (map_index (fn (i, (names, names')) => (item i ^ "." ^ path, unused_in names names')) (frees ~~ declared))
  end

(*** the symbols no structure reads (§6) ***)

(*whether one of the type texts `texts`, each read as `concept_messages` reads one,
  holds a concept's type; a text that does not read holds none*)
fun names_a_concept ctxt texts =
  let
    val thy = Proof_Context.theory_of ctxt
    fun holds text =
      (case try (Syntax.read_typ (Type.set_mode Type.mode_abbrev ctxt)) text of
        SOME T => Term.exists_subtype (is_some o Concept_Package.dest_written thy) T
      | NONE => false)
  in exists holds texts end

(*the keys of the symbols the parses `terms` write without a subscript, each once,
  an outer symbol before an inner one*)
fun unsubscripted_symbols terms =
  let
    fun add t =
      (case Concept_Notation.dest_trigger t of
        SOME (key, Bound 0) => if Concept_Notation.is_symbol_key key then insert (op =) key else I
      | _ => I)
    fun walk (t as f $ u) = walk u o walk f o add t
      | walk (t as Abs (_, _, body)) = walk body o add t
      | walk t = add t
  in rev (fold walk terms []) end

(*a key as the concept package writes it, quoted, with the subscript of `on` or
  without one*)
fun quoted_key thy on key = quoted (Concept_Notation.key_text thy key on)

(*the head the sentences on what no structure reads share: the fields at `paths`,
  none for no path, and the keys' texts `keys`, each list by `series`, the nouns in
  number*)
fun not_read_head_of paths keys =
  (case paths of
    [] => ""
  | [_] => "In the field " ^ series "and" (map quoted paths) ^ ", "
  | _ => "In the fields " ^ series "and" (map quoted paths) ^ ", ") ^
  series "and" (map quoted keys) ^ (if length keys = 1 then " is" else " are") ^ " not read as "

fun not_read_head thy paths keys = not_read_head_of paths (map (fn key => Concept_Notation.key_text thy key NONE) keys)

(*the sentence naming the structure `K` (§6), its head and its remedy given*)
fun structure_sentence head K remedy =
  head ^ quoted K ^ "'s. If you mean " ^ quoted K ^ "'s, " ^ remedy ^ "."

(*the remedy of the subscript: the subscripted keys' texts `keys`*)
fun subscript_remedy keys = "write " ^ series "and" (map quoted keys)

(*the sentences after a refused reading of `statements`, each the list of its
  fields, a field its path and its parses, the premises' first: none unless
  `evidence`, the node naming a concept's type in a field; one for each statement
  whose parses carry no structure mark, anywhere, of either kind -- a premise
  setting `use_syntax` is sent with one -- and write symbols without a subscript
  that no implicit structure of `ctxt` provides, naming the fields that write
  them.  `whole` and `part` are the nouns for a statement and for its premise*)
fun symbol_messages ctxt evidence {whole, part} statements =
  let
    val thy = Proof_Context.theory_of ctxt
    val provided = map #1 (Concept_Notation.notations ctxt {names = false})
    val mark = member (op =) [Proof_Context.implicit_structureN, Proof_Context.implicit_structure_annotationN]
    val unprovided = subtract (op =) provided o unsubscripted_symbols
    fun message fields =
      (case
        if exists (exists (Term.exists_Const (mark o #1)) o #2) fields then []
        else filter_out (null o unprovided o #2) fields of
        [] => NONE
      | named =>
          let val keys = unprovided (maps #2 named) in
            SOME (not_read_head thy (map #1 named) keys ^
              "a structure's: the " ^ whole ^ " has no " ^ part ^ " with `use_syntax` true. " ^
              "If you mean a structure's, give it such a " ^ part ^ ", or write the subscript, e.g. " ^
              quoted_key thy (SOME "...") (hd keys) ^ ".")
          end)
  in if evidence then map_filter message statements else [] end

(*a statement as the notice below takes it: the context its fields were parsed
  in -- each clause's, from Specification.parse_multi_specs_abbrevs -- and its
  fields as `symbol_messages` takes them*)
type parsed_statement = Proof.context * (string * term list) list

(*the nouns of the sentences: `whole` a statement's, `part` its premise's, none
  where it takes none, as a `where` term, and whether the premise's object
  starts with `"name": "..."`*)
type nouns = {whole : string, part : string option, named : bool}

(*a text as the content of a JSON string: a quote, and a backslash that begins
  no symbol, escaped*)
fun json_text s = implode (map (fn "\"" => "\\\"" | "\\" => "\\\\" | c => c) (Symbol.explode s))

(*the remedy of the premise of the second form: `fact` given as the premise `noun`,
  its object starting with `"name": "...",` where `named`, the structure `K`;
  `concept` the JSON value*)
fun premise_remedy {fact, noun, named, K, concept} =
  "give " ^ quoted fact ^ " as the " ^ noun ^ " `{" ^ (if named then "\"name\": \"...\", " else "") ^
    "\"structure\": \"" ^ json_text K ^ "\", \"concept\": " ^ concept ^ ", \"use_syntax\": true}`"

(*the notice on what a concept provides and no structure reads (§6): for each
  statement, a message for each structure that Concept_Notation.unmarked_structures
  finds, naming the fields that write its keys and the keys; its remedy the premise
  of the second form where the statement takes one and no binder binds a variable
  of the structure, otherwise the subscript holding the concept fact, the reading
  the judgment tried; `...` for a concept's type not determined*)
fun structure_messages ({part, named, ...} : nouns) (statements : parsed_statement list) =
  let
    fun messages (ctxt, fields) =
      let
        val thy = Proof_Context.theory_of ctxt
        fun message ({concept, structure_term, concept_type, premise, keys} : Concept_Notation.unmarked_structure) =
          let
            val K = term_text ctxt structure_term
            val fact = term_text ctxt (Const (concept, dummyT) $ structure_term)
            val all_keys = distinct (op =) (maps #2 keys)
            val remedy =
              (case (premise, part) of
                (true, SOME noun) =>
                  premise_remedy {fact = fact, noun = noun, named = named, K = K,
                    concept =
                      (case concept_type of
                        SOME T => "\"" ^ json_text (typ_text ctxt T) ^ "\""
                      | NONE => "...")}
              | _ => subscript_remedy (map (fn key => Concept_Notation.key_text thy key (SOME fact)) all_keys))
          in structure_sentence (not_read_head thy (map #1 keys) all_keys) K remedy end
      in map message (Concept_Notation.unmarked_structures ctxt fields) end
  in maps messages statements end

(*the sentences after a refused reading of the statements, per statement in order
  (§6): its `structure_messages`, else `symbol_messages` on it, where the
  statement takes a premise, in the input context `ctxt`, `evidence ()` the
  evidence that takes*)
fun refusal_messages ctxt evidence (nouns as {whole, part, ...} : nouns) statements =
  statements |> maps (fn statement as (_, fields) =>
    (case (structure_messages nouns [statement], part) of
      ([], SOME noun) => symbol_messages ctxt (evidence ()) {whole = whole, part = noun} [fields]
    | (messages, _) => messages))

(*** the fact's attributes, from the agent's marks (§6; ATTRIBUTE_PLAN.md) ***)

(*`rule_format, ` where the rule form `rule` of the proposition `prop` differs
  from it, the empty text otherwise (ATTRIBUTE_PLAN.md D15)*)
fun format_prefix prop rule = if rule aconv prop then "" else "rule_format, "

(*the attribute written for `cong_rule: R` on a fact stating `prop`, a lemma's or a
  concept's axiom's (ATTRIBUTE_PLAN.md B8): `simplifier_relation "R"` where the
  rule form of `prop` concludes `equivp t` under \<And> and \<Longrightarrow>, `cong "R"` otherwise, R the
  agent's text as an Isabelle string*)
fun cong_rule_text ctxt prop R =
  let
    val rule = Object_Logic.rulify_term ctxt prop
    val name =
      (case Logic.strip_assums_concl rule of
        \<^Const_>\<open>Trueprop for \<open>\<^Const_>\<open>equivp _ for _\<close>\<close>\<close> => "simplifier_relation"
      | _ => "cong")
  in format_prefix prop rule ^ name ^ " " ^ Symbol_Pos.quote_string_qq R end

(*a concept rule as the agent reads it, the check's and the tool `concept_rules`'s
  (ATTRIBUTE_PLAN.md O10): its name as written in `ctxt`, empty for none, and its
  statement on one line in `ctxt`, its variables free, one renamed where `ctxt` uses
  its name already*)
fun rule_texts ctxt ({thm, name} : Concept_Fact.rule) =
  (if Thm_Name.is_empty name then ""
   else Protocol_Message.clean_output (Pretty.unformatted_string_of (Proof_Context.pretty_thm_name ctxt name)),
   term_text ctxt (Thm.prop_of (Variable.import_vars ctxt thm)))

(*the rule on one line: `name: statement`, or the statement alone*)
fun rule_text ctxt rule = (case rule_texts ctxt rule of ("", statement) => statement | (name, statement) => name ^ ": " ^ statement)

val remove_concept_rule = "Remove the attribute `concept_rule`."

(*the refusal of a `concept_rule` that fits no kind, the node named by its kind;
  `simp` whether the lemma carries that mark (ATTRIBUTE_PLAN.md O3)*)
fun not_recognized kind simp =
  "The " ^ kind ^ " is not recognized as any concept rule that Isabelle can utilize. " ^
  (if simp then remove_concept_rule else "Replace the attribute `concept_rule` with `simp`, or remove it.")

(*the check of D14 on the rule form `rule` in `ctxt`, where it is registered
  nowhere (ATTRIBUTE_PLAN.md O10): refused where the context proves its conclusion
  with no rule or with one, the notice where with two to ten, nothing otherwise*)
fun covered ctxt kind rule =
  (case Concept_Fact.covering ctxt rule of
    Concept_Fact.Not_Covered => Accepted NONE
  | Concept_Fact.No_Rule =>
      Refused ["The " ^ kind ^ " as a concept rule is redundant: Isabelle derives its conclusion " ^
        "from its premises without any rule. " ^ remove_concept_rule]
  | Concept_Fact.By_Rules [r] =>
      Refused ["The " ^ kind ^ " as a concept rule is covered by the rule `" ^ rule_text ctxt r ^ "`. " ^
        remove_concept_rule]
  | Concept_Fact.By_Rules rs =>
      Accepted (if length rs > 10 then NONE
        else SOME (cat_lines
          (("The " ^ kind ^ " as a concept rule is redundant and covered by the composition of the following rules:") ::
            map (prefix "  " o rule_text ctxt) rs @ ["Consider removing the attribute `concept_rule`."]))))

(*the concept attribute the rule form `rule` takes: none where its conclusion is no
  concept fact or the package accepts it as neither (ATTRIBUTE_PLAN.md D7, D17)*)
fun concept_kind ctxt rule =
  if is_some (Concept_Package.dest_fact (Proof_Context.theory_of ctxt) (Logic.strip_assums_concl (Thm.prop_of rule)))
  then Concept_Reasoner.rule_attribute ctxt rule
  else NONE

(*the context of the admitted state `st`, and the rule form of the fact it holds
  under `name`*)
fun admitted_rule name st =
  let
    val ctxt = Toplevel.context_of st
    val thm = Proof_Context.get_fact_single ctxt (Facts.named name)
  in (ctxt, thm, Object_Logic.rulify ctxt thm) end

(*`concept_rule`'s attribute decided on the admitted state `st` of a probe without
  attributes, where the lemma is registered nowhere (ATTRIBUTE_PLAN.md B3): its kind,
  with `!` where `safe` marks a `concept_intro` and `rule_format` before it where the
  rule form differs; then the check of D14.  The attribute and the notice, or the
  refusal*)
fun concept_rule_decided (kind, name) simp safe st =
  let val (ctxt, thm, rule) = admitted_rule name st in
    (case concept_kind ctxt rule of
      NONE => Refused [not_recognized kind simp]
    | SOME k =>
        covered ctxt kind rule |> TAT_Framework.map_answer (pair
          (format_prefix (Thm.prop_of thm) (Thm.prop_of rule) ^
            (case k of
              Concept_Reasoner.Concept_Intro => if safe then "concept_intro!" else "concept_intro"
            | Concept_Reasoner.Concept_Extraction => "concept_extraction"))))
  end

(*D9's hint, on the admitted state `st` of a lemma not marked `concept_rule`: where
  its rule form takes a concept attribute and the check of D14 does not prove its
  conclusion*)
fun hint name st =
  let val (ctxt, _, rule) = admitted_rule name st in
    if is_none (concept_kind ctxt rule) then NONE
    else
      (case Concept_Fact.covering ctxt rule of
        Concept_Fact.Not_Covered =>
          SOME ("It seems a rule that can augment Isabelle's automated reasoning about concept facts. " ^
            "Consider attributing it with `concept_rule`.")
      | _ => NONE)
  end

(*** the callback ***)

(*the statement's transition from the input state, the fact's attributes
  `written`, its refusal's messages followed by `reading ()`; then the checks on
  the open goal: refused when a variable is undeclared or unused -- the
  undeclared-variable message first --, followed by `variables ()`*)
fun run {reading, variables} (statement as (_, _, for_any, _, _, _) : statement) written st =
  (case TAT_Framework.apply_transition (statement_transition (attributes_text written) statement) st of
    Refused messages => Refused (messages @ reading ())
  | Accepted st' =>
      let
        val ctxt0 = Toplevel.context_of st
        val frees = Term.add_free_names (goal_statement ctxt0 st') []
        val messages =
          undeclared_sentence "for_any" (undeclared for_any ctxt0 frees) @
          unused_sentence [(\<^unchecked_name>\<open>statement.for_any\<close>, unused_in frees (map #1 for_any))]
      in if null messages then Accepted st' else Refused (messages @ variables ()) end)

val no_attributes = {simp = false, concept_rule = NONE, cong_rule = NONE}

(*the statement opened with no attribute, yielding nothing: `Inductive`'s lemmas
  (INDUCTIVE.md §6)*)
fun open_goal statement =
  run {reading = K [], variables = K []} statement no_attributes #> TAT_Framework.map_answer (rpair ())

(*the statement parsed as its transition parses it, the marks in it, as the
  statements `structure_messages` takes: its one field `statement`; none where
  it does not parse*)
fun statement_parse ctxt ((_, _, for_any, premises, conclusion, abbrevs) : statement) =
  try (the_single o Specification.parse_multi_specs_abbrevs []
    [((Binding.empty_atts, conclusion), map (fn (_, prop, m) => marked (prop, m)) premises, fixes_of for_any)]
    [abbrevs_of abbrevs]) ctxt
  |> the_list |> map (fn (clause_ctxt, (concl, prems)) => (clause_ctxt, [("statement", prems @ [concl])]))

(*`Theorem`'s `open_goal` (COMMON.md §3; §6): `run`, the attributes decided by
  TAT_Proof_Obligation.decide (ATTRIBUTE_PLAN.md B3).  The probe runs with what is
  recorded, or with no attribute where `concept_rule`'s is to be decided.  `needed`
  answers `cong_rule`'s attribute from the open goal's statement; `concept_rule`'s
  as recorded where the admission tried on the probe's state goes through,
  otherwise decided on an admitted probe without attributes.  Both read the fact
  as it is stored, so `rule_format` is written only where it changes the fact.
  Yields the attribute of each rule mark, D14's notice and `structure_messages`.
  Before all, the premises' `concept` fields, each its path and text, by
  `concept_messages`; a refused transition's messages followed by
  `refusal_messages`, the evidence the node naming a concept's type in a
  premise's `concept` or a `for_any` type, a refusal of the variable checks
  followed by `structure_messages`*)
fun open_goal_with_marks (statement as (kind, name, for_any, _, _, _) : statement,
    (simp, concept_rule, cong_rule, recorded_concept, recorded_cong) : marks, concepts) st =
  let
    val ctxt0 = Toplevel.context_of st
    val nouns = {whole = "statement", part = SOME "premise", named = false}
    fun structures () = structure_messages nouns (statement_parse ctxt0 statement)
    fun reading () =
      refusal_messages ctxt0 (fn () => not (null concepts) orelse names_a_concept ctxt0 (map_filter #2 for_any))
        nouns (statement_parse ctxt0 statement)
    val opened = run {reading = reading, variables = structures} statement
    val probe =
      if is_some concept_rule andalso is_none recorded_concept then no_attributes
      else
        {simp = simp, concept_rule = if is_some concept_rule then recorded_concept else NONE,
         cong_rule = if is_some cong_rule then recorded_cong else NONE}
    fun decided safe st' =
      TAT_Proof_Obligation.admit st'
      |> TAT_Framework.bind_answer (concept_rule_decided (kind, name) simp safe)
      |> TAT_Framework.map_answer (apfst SOME)
    fun needed st' =
      let
        val goal_ctxt = #context (Proof.goal (Toplevel.proof_of st'))
        (*the statement in the normal form of the stored fact (Goal.norm_result)*)
        val stored = Drule.norm_hhf (Proof_Context.theory_of goal_ctxt) (goal_statement ctxt0 st')
        val cong = Option.map (cong_rule_text goal_ctxt stored) cong_rule
        val concept =
          (case (concept_rule, recorded_concept) of
            (NONE, _) => Accepted (NONE, NONE)
          | (SOME safe, NONE) => decided safe st'
          | (SOME safe, SOME text) =>
              (case TAT_Proof_Obligation.admit st' of
                Accepted _ => Accepted (SOME text, NONE)
              | Refused _ => opened no_attributes st |> TAT_Framework.bind_answer (decided safe)))
      in
        concept |> TAT_Framework.map_answer (fn (concept_text, notice) =>
          ({simp = simp, concept_rule = concept_text, cong_rule = cong}, notice))
      end
  in
    (case concept_messages ctxt0 concepts of
      [] =>
        TAT_Proof_Obligation.decide
          {probe = (probe, NONE), command = fn (written, _) => opened written, needed = needed} st
        |> TAT_Framework.map_answer (fn (st', ({concept_rule, cong_rule, ...} : written, notice)) =>
            (st', (concept_rule, cong_rule, notice, structures ())))
    | messages => Refused messages)
  end

(*`Theorem`'s `after_admission`: D9's hint on a lemma not marked `concept_rule`*)
fun after_admission ((_, name, _, _, _, _) : statement, (_, concept_rule, _, _, _) : marks, _) st =
  Accepted (st, if is_some concept_rule then NONE else hint name st)

val _ = Theory.setup (TAT_Proof_Obligation.register
  {name = \<^unchecked_name>\<open>TAT.Theorem.evaluate\<close>,
   message = unpackTuple3 (unpack_statement, unpack_marks, unpackList (unpackPair (unpackString, unpackString))),
   open_goal = open_goal_with_marks,
   after_admission = after_admission,
   records =
     packPair (packTuple4 (packOption packString, packOption packString, packOption packString,
       packList packString), packOption packString)})

end

end
