theory Test_TAT_Framework
  imports Theory_Agent_over_Trees.Theory_Agent_over_Trees
begin

text \<open>The test plugin (ai-artifacts/TEST_HARNESS_PLAN.md §5): the plugin the
  suite's \<open>isabelle TAT_worker\<close> is started with.  It registers node-class-style
  callbacks against the state slot table and the theory pipeline -- the
  \<open>TAT_test.*\<close> probes the Isabelle-backed cases call; its Python package is
  \<open>tat_test_plugin\<close>, named twice below on purpose.  The check that must fail before any conversation starts (a
  duplicated callback name) runs below as plain ML while the theory loads.\<close>

ML \<open>
(*run_commands runs Isar text, which nothing of the product does -- every
  operation builds its transition in ML and applies it through
  TAT_Framework.apply_transition (docs/MODULE_STRUCTURE.md §2.4); each of its
  commands runs exactly so.  It lives here, as test code, for the probes
  test_conversation.py runs Isar text with.*)
structure TAT_Test_Lib = struct

type command_record = {
  source : string,                (*the command's text, sliced verbatim*)
  range : Position.range,         (*within the text handed to run_commands*)
  errors : string list,           (*the messages apply_transition refused the
                                    command with*)
  output : TAT_Framework.message list (*what it printed, captured*)
}

(*messages travel as (kind, text) pairs*)
fun pairs_of_messages (msgs : TAT_Framework.message list) = map (fn {kind, text} => (kind, text)) msgs

(*offsets count symbols, as Position offsets do*)
fun span_source symbols span =
  let
    val (pos1, pos2) = Command_Span.range span
    val i = the_default 1 (Position.offset_of pos1)
    val j = the_default i (Position.offset_of pos2)
  in implode (take (j - i) (drop (i - 1) symbols)) end

(*the product's apply_transition, on a thread that is not a Future worker,
  as every product callback runs: there Isabelle forks no proof of the
  command (future.ML, proofs_enabled), so the answer is complete when it
  returns.  A task the command's ML text forks, or a proof forked inside one
  of its Par_List bodies, is not joined, as in the product.*)
fun run_span tr st =
  let
    val _ = is_none (Future.worker_task ()) orelse
      raise TAT_Framework.Bug "run_span on a Future worker"
  in
    (case TAT_Framework.capture (TAT_Framework.apply_transition tr) st of
      (TAT_Framework.Accepted st', output) => (([], output), SOME st')
    | (TAT_Framework.Refused [], _) => raise TAT_Framework.Bug "run_span: a refusal with no message"
    | (TAT_Framework.Refused errors, output) => ((errors, output), NONE))
  end

(*Split with Outer_Syntax.parse_spans, run each span through run_span,
  threading the state.  Tokenisation is one pass over the whole text (stock
  does the same, build.ML:209, eval_thy), but each span is parsed against
  the state it runs in (stock: Command.read_span per element), so a command
  *implementation* an earlier span installed parses in a later one -- a new
  *keyword* does not, its token was lexed before it existed.  The init
  handed to parse_span refuses a stray `theory` command mid-text.  One
  record per command; stops at a command that returns no state.*)
fun run_commands st text =
  let
    val keywords = Thy_Header.get_keywords (Command.read_thy st)
    val symbols = Symbol.explode text
    val spans =
      Outer_Syntax.parse_spans (Keyword.command_kind keywords) (Token.explode keywords Position.start text)
      |> filter_out Command_Span.is_ignored
    fun run [] st = ([], SOME st)
      | run (span :: rest) st =
          let
            val tr =
              Outer_Syntax.parse_span (Command.read_thy st)
                (fn () => error "Missing theory initialization")
                (Command_Span.content span)
          in
            (*a span that parses to no command produces no record: a
              marked-comment-only span arrives as Malformed_Span yet parses
              to an ignored transition*)
            if Toplevel.is_ignored tr then run rest st
            else
              let
                val ((errors, output), st') = run_span tr st
                val record : command_record =
                  {source = span_source symbols span, range = Command_Span.range span,
                   errors = errors, output = output}
              in
                (case st' of
                  NONE => ([record], NONE)
                | SOME st'' => run rest st'' |>> cons record)
              end
          end
  in run spans st end

(*records travel as (source, error messages, (kind, text) output) triples*)
fun serialize records =
  map (fn {source, errors, output, ...} : command_record =>
        (source, errors, pairs_of_messages output)) records

val pack_records =
  let open MessagePackBinIO.Pack in
    packList (packTuple3 (packString, packList packString,
      packList (packPair (packString, packString))))
  end

end
\<close>

setup \<open>
(*writes a state into the slot; the boolean picks which of two
  distinguishable states, so a copy that fabricates one is caught*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack in
  TAT_Framework.register_callback {python_packages = ["tat_test_plugin"]} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.make\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackPair (#slot_unpacker env, unpackBool),
      ret_schema = packUnit,
      function = fn (slot, top) =>
        #put slot (SOME (Toplevel.make_state (if top then NONE else SOME (Context.Theory \<^theory>)))),
      timeout = NONE})
end
\<close>

setup \<open>
(*reads the slot's discriminator; on an empty slot the table raises a Bug,
  which escapes the callback unconverted (docs/EXCEPTIONS.md §1)*)
let open MessagePackBinIO.Pack in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.is_toplevel\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = #slot_unpacker env,
      ret_schema = packBool,
      function = fn slot => Toplevel.is_toplevel (#get slot ()),
      timeout = NONE})
end
\<close>

setup \<open>
(*deletes through the slot handle: the `put NONE` route*)
let open MessagePackBinIO.Pack in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.delete\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = #slot_unpacker env,
      ret_schema = packUnit,
      function = fn slot => #put slot NONE,
      timeout = NONE})
end
\<close>

setup \<open>
(*env's begin_theory: header text in, the post-`theory … begin` state into
  the slot.  The package list is deliberately repeated: deduplication is the
  framework's (§2.6).*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack in
  TAT_Framework.register_callback {python_packages = ["tat_test_plugin"]} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.begin\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackPair (#slot_unpacker env,
                     unpackTuple3 (unpackString, unpackString, unpackString)),
      ret_schema = packUnit,
      function = fn (slot, (session_name, master_dir, src)) =>
        #put slot (SOME (#begin_theory env
          {session_name = session_name, master_dir = Path.explode master_dir}
          (Thy_Header.read Position.start src))),
      timeout = NONE})
end
\<close>

ML \<open>
(*an option a registered theory setup puts on (docs/MODULE_STRUCTURE.md §2.4)*)
val tat_test_setup = Attrib.setup_config_bool \<^binding>\<open>tat_test_setup\<close> (K false)
\<close>

setup \<open>TAT_Framework.register_theory_setup (Config.put_global tat_test_setup true)\<close>

setup \<open>
(*whether the slot's theory has the option on: a theory begin_theory began
  does, through the setup; no other does*)
let open MessagePackBinIO.Pack in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.setup_applied\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = #slot_unpacker env,
      ret_schema = packBool,
      function = fn slot => Config.get_global (Toplevel.theory_of (#get slot ())) tat_test_setup,
      timeout = NONE})
end
\<close>

setup \<open>
(*run_commands from one slot into another.  A run that ends with no state
  leaves the target slot deleted -- `put NONE`.*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.run\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackPair (#slot_unpacker env,
                     unpackPair (#slot_unpacker env, unpackString)),
      ret_schema = TAT_Test_Lib.pack_records,
      function = fn (src, (dst, text)) =>
        let
          val (records, st') = TAT_Test_Lib.run_commands (#get src ()) text
          val _ = #put dst st'
        in TAT_Test_Lib.serialize records end,
      timeout = NONE})
end
\<close>

setup \<open>
(*two run_commands on two threads of their own, which may overlap: output must
  land in each run's own records with no crossover -- a buffer belongs to
  one capture on one thread.  The caller is the conversation's thread, never
  a worker, so the join only waits.*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack
  fun on_own_thread f =
    let
      val result = Future.promise I
      val _ =
        Isabelle_Thread.fork (Isabelle_Thread.params \<^unchecked_name>\<open>TAT_test.run_parallel\<close>)
          (fn () => Future.fulfill_result result (Exn.capture_body f))
    in result end
in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.run_parallel\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackPair (#slot_unpacker env,
                     unpackPair (#slot_unpacker env, unpackPair (unpackString, unpackString))),
      ret_schema = packPair (TAT_Test_Lib.pack_records, TAT_Test_Lib.pack_records),
      function = fn (sa, (sb, (ta, tb))) =>
        let
          val sta = #get sa () and stb = #get sb ()
          val fa = on_own_thread (fn () => TAT_Test_Lib.run_commands sta ta)
          val fb = on_own_thread (fn () => TAT_Test_Lib.run_commands stb tb)
          val (ra, _) = Future.join fa and (rb, _) = Future.join fb
        in (TAT_Test_Lib.serialize ra, TAT_Test_Lib.serialize rb) end,
      timeout = NONE})
end
\<close>

setup \<open>
(*TAT_Common_Nodes.operation under each answer of its run and each kind of
  exception (docs/EXCEPTIONS.md §1): accepted, its state written and no
  message; a user-level error, as messages -- one carrying a position, its
  markup stripped; refused, its messages; a Bug, a refusal with no message,
  and an exception rendering to no message, all three escaping the callback;
  a proper interrupt, the refusal `Interrupt`, raised under the run itself and
  inside a transition; a breakdown in the first `times` runs, bare, in a
  Par_Exn and inside a transition, and one beside an error.  `once` answers
  an error when the run itself is run again; `fallback` goes on after a
  refused transition, as a class with a second command to try does;
  `overflow` is a thread's stack at its limit.*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack
  val st = Toplevel.make_state NONE
  val accepted = TAT_Framework.Accepted st
  fun transition f =
    TAT_Framework.apply_transition (TAT_Framework.transition "tat_test" |> Toplevel.keep (fn _ => f ())) st
in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.operation\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackTuple3 (#slot_unpacker env, unpackString, unpackInt),
      ret_schema = packList packString,
      function = fn (slot, outcome, times) =>
        let
          val calls = Unsynchronized.ref 0
          fun breakdown exn () =
            if Unsynchronized.inc calls <= times then raise exn else ()
          val runs = Unsynchronized.ref 0
          fun once answer = if Unsynchronized.inc runs = 1 then answer () else error "the run ran again"
        in
          TAT_Common_Nodes.operation slot (fn () =>
            (case outcome of
              "ok" => accepted
            | "error" => error "tat-user-error"
            | "position" => error ("tat-pos" ^ Position.here (Position.line 1))
            | "refused" => TAT_Framework.Refused ["tat-refused-1", "tat-refused-2"]
            | "bug" => once (fn () => raise TAT_Framework.Bug "tat-bug")
            | "nothing" => TAT_Framework.Refused []
            | "silent" => raise Exn.EXCEPTIONS []
            | "interrupt" => once Isabelle_Thread.raise_interrupt
            | "transition_interrupt" => once (fn () => transition Isabelle_Thread.raise_interrupt)
            | "breakdown" => (breakdown Exn.Interrupt_Breakdown (); accepted)
            | "breakdown_wrapped" => (breakdown (Par_Exn.make [Exn.Interrupt_Breakdown]) (); accepted)
            | "breakdown_beside_error" =>
                once (fn () => raise Par_Exn.make [Exn.Interrupt_Breakdown, ERROR "tat-user-error"])
            | "transition_breakdown" =>
                once (fn () => transition (breakdown Exn.Interrupt_Breakdown))
            | "fallback" =>
                once (fn () =>
                  (case transition (breakdown Exn.Interrupt_Breakdown) of
                    TAT_Framework.Refused _ => accepted
                  | answer => answer))
            | "overflow" =>
                let fun f n = 1 + f (n + 1)
                in transition (fn () => ignore (f 0 : int)) end
            | _ => raise Fail ("unknown outcome " ^ outcome)))
        end,
      timeout = NONE})
end
\<close>

setup \<open>
(*TAT_Framework.capture on the conversation's thread (docs/MODULE_STRUCTURE.md
  §2.4), one case each: the operation's messages -- for `nested`, the inner
  capture's texts --, and what the outer capture holds, as (kind, text) pairs.
  `times` breakdowns before a run goes through, as in TAT_test.operation.*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack
  val st = Toplevel.make_state NONE
  val accepted = TAT_Framework.Accepted st
  fun transition f =
    TAT_Framework.apply_transition (TAT_Framework.transition "tat_test" |> Toplevel.keep (fn _ => f ())) st
in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.capture\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackTuple3 (#slot_unpacker env, unpackString, unpackInt),
      ret_schema = packPair (packList packString, packList (packPair (packString, packString))),
      function = fn (slot, case_name, times) =>
        let
          val calls = Unsynchronized.ref 0
          fun breakdown () = if Unsynchronized.inc calls <= times then raise Exn.Interrupt_Breakdown else ()
          fun operation run = TAT_Common_Nodes.operation slot run
          fun captured f = TAT_Framework.capture f () |> apsnd TAT_Test_Lib.pairs_of_messages
          fun warn_then_fail () : unit = (warning "w"; error "e")
          fun forked f = Future.join (Future.fork f)
        in
          (case case_name of
            "refused_transition" => captured (fn () => operation (fn () => transition warn_then_fail))
          | "raised" => captured (fn () => operation (fn () => (warn_then_fail (); accepted)))
          | "nested" =>
              captured (fn () =>
                let val ((), inner) = TAT_Framework.capture writeln "in"
                in writeln "out"; map #text inner end)
          | "nested_error" =>
              captured (fn () => (#1 (TAT_Framework.capture warn_then_fail ()) handle ERROR _ => (); []))
          | "nested_interrupt" =>
              captured (fn () =>
                (#1 (TAT_Framework.capture (fn () => (warning "w"; Isabelle_Thread.raise_interrupt ())) ())
                  handle Exn.Interrupt_Break => ();
                 []))
          | "output_messages" =>
              captured (fn () =>
                (TAT_Framework.output_messages
                  [{kind = Markup.writelnN, text = "a"}, {kind = Markup.warningN, text = "b"},
                   {kind = Markup.legacyN, text = "Legacy feature! c"}, {kind = Markup.tracingN, text = "d"},
                   {kind = Markup.informationN, text = "e"}];
                 []))
          | "breakdown" => captured (fn () => operation (fn () => (warning "w"; breakdown (); accepted)))
          | "before_retry" =>
              captured (fn () => (warning "before"; operation (fn () => (warning "w"; breakdown (); accepted))))
          | "fork" => captured (fn () => (forked (fn () => warning "forked"); warning "own"; []))
          | "fork_output_messages" =>
              captured (fn () => (forked (fn () => TAT_Framework.output_messages [{kind = Markup.warningN, text = "w"}]); []))
          | _ => raise Fail ("unknown case " ^ case_name))
        end,
      timeout = NONE})
end
\<close>

setup \<open>
(*env's end_theory: the slot's state -- after its `end` has run -- into the
  conversation's theory table*)
let open MessagePackBinIO.Pack in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.end\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = #slot_unpacker env,
      ret_schema = packUnit,
      function = fn slot => #end_theory env (#get slot ()),
      timeout = NONE})
end
\<close>

setup \<open>
(*env's fork_job under each end of a job's work (docs/CONSTRUCT_INTERACTION.md
  §3.3): it passes, fails with a message carrying markup, which the report
  strips, raises a Bug, meets a proper interrupt or a breakdown -- in every run,
  or in its first alone --, or waits for the file the case names to appear --
  for as long as the case likes, or until it is cancelled, which
  `wait_breakdown` meets as a breakdown.  `priority` yields its task's*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.fork_job\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackPair (unpackTuple3 (unpackString, unpackString, unpackBool), #run_unpacker env),
      ret_schema = packUnit,
      function = fn ((outcome, path, retry), run) =>
        let
          val runs = Unsynchronized.ref 0
          fun wait () =
            let val file = Path.explode path
            in while not (File.exists file) do Time.sleep (Time.fromMilliseconds 50) end
        in #fork_job env {run = run, retry = retry, work = fn () =>
          if outcome = "produce" then SOME (packString "made")
          else if outcome = "priority" then
            SOME (packInt (Task_Queue.pri_of_task (the (Future.worker_task ()))))
          else
            ((case outcome of
              "pass" => ()
            | "fail" => error (Markup.markup Markup.keyword1 "tat-job-error")
            | "empty" => error ""
            | "bug" => raise TAT_Framework.Bug "tat-job-bug"
            | "interrupt" => Isabelle_Thread.raise_interrupt ()
            | "breakdown" => raise Exn.Interrupt_Breakdown
            | "breakdown_once" => if Unsynchronized.inc runs = 1 then raise Exn.Interrupt_Breakdown else ()
            | "wait" => wait ()
            | "wait_breakdown" =>
                (case Exn.capture_body wait of
                  Exn.Exn exn => if Exn.is_interrupt exn then raise Exn.Interrupt_Breakdown else Exn.reraise exn
                | Exn.Res () => ())
            | _ => raise Fail ("unknown outcome " ^ outcome)); NONE)}
        end,
      timeout = NONE})
end
\<close>

setup \<open>
(*the command spans a build cuts a text into under the keyword table of the
  theory in the slot, each as its source: what a file's header must stay one
  of (SESSION_AND_THEORY §2)*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack in
  TAT_Framework.register_callback {python_packages = []} (fn env =>
    {name = \<^unchecked_name>\<open>TAT_test.spans\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackPair (#slot_unpacker env, unpackString),
      ret_schema = packList packString,
      function = fn (slot, text) =>
        let val keywords = Thy_Header.get_keywords (Toplevel.theory_of (#get slot ()))
        in Outer_Syntax.parse_spans (Keyword.command_kind keywords) (Token.explode keywords Position.none text)
           |> map (fn span => implode (map Token.unparse (Command_Span.content span)))
        end,
      timeout = NONE})
end
\<close>

setup \<open>
(*two callbacks of one registration, sharing a state: the numbers noted so far*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack Remote_Procedure_Calling in
  TAT_Framework.register_callbacks {python_packages = []} (fn _ =>
    let val noted = Unsynchronized.ref ([] : int list) in
      [mk_callback
        {name = \<^unchecked_name>\<open>TAT_test.note\<close>, on_interrupt = Reraise,
         arg_schema = unpackInt, ret_schema = packUnit,
         function = fn n => noted := n :: !noted, timeout = NONE},
       mk_callback
        {name = \<^unchecked_name>\<open>TAT_test.noted\<close>, on_interrupt = Reraise,
         arg_schema = unpackUnit, ret_schema = packList packInt,
         function = fn () => rev (!noted), timeout = NONE}]
    end)
end
\<close>

setup \<open>
(*a process this Isabelle starts, which writes its pid into the file and runs
  until it is killed, and the callback as long*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack in
  TAT_Framework.register_callback {python_packages = []} (fn _ =>
    {name = \<^unchecked_name>\<open>TAT_test.process\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackString,
      ret_schema = packUnit,
      function = fn file =>
        ignore (Isabelle_System.bash_process
          (Bash.script ("echo $$ > " ^ File.bash_path (Path.explode file) ^ "; exec sleep 3600"))),
      timeout = NONE})
end
\<close>

setup \<open>
(*a conversation that this Isabelle begins itself (docs/MODULE_STRUCTURE.md
  §2.6), on a thread of its own: `start` begins it on the working directory;
  `interrupt` interrupts that thread, and answers once the call has ended: what
  it ended in, and what was printed meanwhile*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack Remote_Procedure_Calling
  val own_theory_name = Context.theory_long_name \<^theory>
  val started = Synchronized.var \<^unchecked_name>\<open>TAT_test.started\<close> NONE
  fun start directory =
    let
      val theory = PIDE_Loader.get_theory own_theory_name
      val ended = Future.promise I
      fun conversation () =
        (case Exn.capture_body (Future.interruptible_task (fn () =>
            TAT_Framework.start [theory] directory 0 "claude-code")) of
          Exn.Res () => "returned"
        | Exn.Exn exn => if Exn.is_interrupt exn then "Interrupt" else Runtime.exn_message exn)
      val thread =
        Isabelle_Thread.fork (Isabelle_Thread.params \<^unchecked_name>\<open>TAT_test.start\<close>)
          (fn () => Future.fulfill ended (TAT_Framework.capture conversation ()))
    in Synchronized.change started (K (SOME (thread, ended))) end
  fun interrupt () =
    let val (thread, ended) = the (Synchronized.value started)
    in
      Isabelle_Thread.interrupt_thread thread;
      Future.join ended |> apsnd TAT_Test_Lib.pairs_of_messages
    end
in
  TAT_Framework.register_callbacks {python_packages = []} (fn _ =>
    [mk_callback
      {name = \<^unchecked_name>\<open>TAT_test.start\<close>, on_interrupt = Reraise,
       arg_schema = unpackString, ret_schema = packUnit, function = start, timeout = NONE},
     mk_callback
      {name = \<^unchecked_name>\<open>TAT_test.interrupt\<close>, on_interrupt = Reraise,
       arg_schema = unpackUnit, ret_schema = packPair (packString, packList (packPair (packString, packString))),
       function = interrupt, timeout = NONE}])
end
\<close>

setup \<open>
(*a compile callback (docs/MODULE_STRUCTURE.md §2.5), which the per-tree object of
  a tree holding a note calls at a compile: the text into the file `compiled` of
  the folder*)
let open MessagePackBinIO.Pack MessagePackBinIO.Unpack in
  TAT_Framework.register_compile_callback {python_packages = ["tat_test_plugin"]}
    {name = \<^unchecked_name>\<open>TAT_test.compiled\<close>,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = unpackPair (unpackString, unpackString),
      ret_schema = packUnit,
      function = fn (folder, text) => File.write (Path.append (Path.explode folder) (Path.basic "compiled")) text,
      timeout = NONE}
end
\<close>

ML \<open>
(*a duplicated callback wire name is rejected before anything starts: a
  conversation's, and a compile's, a framework callback's name among them*)
let
  fun dup name =
    {name = name,
      on_interrupt = Remote_Procedure_Calling.Reraise,
      arg_schema = MessagePackBinIO.Unpack.unpackUnit,
      ret_schema = MessagePackBinIO.Pack.packUnit, function = I, timeout = NONE}
  val dup_name = \<^unchecked_name>\<open>TAT_test.dup\<close>
  fun one thy = TAT_Framework.register_callback {python_packages = []} (K (dup dup_name)) thy
  fun two thy = TAT_Framework.register_callbacks {python_packages = []}
    (K (replicate 2 (Remote_Procedure_Calling.mk_callback (dup dup_name)))) thy
  fun compiled name thy = TAT_Framework.register_compile_callback {python_packages = []} (dup name) thy
  fun check entry register =
    (case Exn.capture_body (fn () => entry (register \<^theory>)) of
      Exn.Exn (ERROR msg) =>
        if String.isSubstring "Callback registered twice" msg then ()
        else raise Fail ("wrong rejection: " ^ msg)
    | Exn.Exn e => Exn.reraise e
    | Exn.Res _ => raise Fail "duplicate callback name was not rejected")
  fun start thy = TAT_Framework.start' "never_called" [thy] "" 0 ""
  fun compile thy = ignore (TAT_Framework.compile [thy] "")
in
  List.app (check start) [one #> one, two];
  List.app (check compile) [compiled dup_name #> compiled dup_name,
    compiled \<^unchecked_name>\<open>TAT.log_directory\<close>]
end
\<close>

end
