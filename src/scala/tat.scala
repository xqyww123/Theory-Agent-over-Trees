/*  Title:      src/scala/tat.scala
    Author:     Qiyuan Xu

The launcher (docs/MODULE_STRUCTURE.md §5): the Isabelle tools TAT, TAT_new,
TAT_mcp and TAT_compile, and TAT_worker, which TAT's cluster starts.  All run
in the JVM that `isabelle` starts.

Nothing the JVM loads when Isabelle constructs TAT_Tools or TAT_Functions
names an Isabelle_RPC type: only object TAT_Process does, so a missing or
outdated Isabelle_RPC jar breaks TAT's own tools alone.
*/

package isabelle.tat

import isabelle._

import java.io.{BufferedReader, File => JFile, InputStreamReader}
import java.nio.file.{Files, Path => JPath}
import java.util.concurrent.TimeUnit

import scala.collection.mutable
import scala.jdk.CollectionConverters._


object TAT {
  /** the working directory's database **/

  val database: Path = Path.basic("TAT.sqlite")

  /* the table this side owns; Forest_Store's tables share the file and
     neither side reads the other's */

  object Plugins {
    val theory: SQL.Column = SQL.Column.string("theory", primary_key = true)
    val table: SQL.Table = SQL.Table("plugins", List(theory))

    def add(db: SQL.Database, plugins: List[String]): Unit =
      db.transaction {
        db.create_table(table)
        db.execute_batch_statement(db.insert_permissive(table),
          batch = plugins.map(plugin => (stmt: SQL.Statement) => stmt.string(1) = plugin))
      }

    def read(db: SQL.Database): List[String] =
      if (db.exists_table(table)) {
        db.execute_query_statement(
          table.select(List(theory), sql = "ORDER BY rowid"), List.from[String], _.string(theory))
      }
      else Nil
  }


  /* absolute: the path travels to the Python side, which may be a process
     started elsewhere (ARCHITECTURE §9); no `[` or `]`, which both clients
     read as pattern syntax in the entries that hide the directory from the
     agents (CLIENT_HOOKS.md §5) */

  def working_directory(arg: String): Path = {
    val dir = Path.explode(arg).absolute
    if (dir.implode.exists(c => c == '[' || c == ']')) {
      error(dir.implode + " contains [ or ], which TAT cannot use in a working directory path")
    }
    dir
  }


  /* what TAT_new made of the directory: its plugins' theory names, read
     before anything starts */

  def recorded_plugins(dir: Path): List[String] = {
    if (!dir.is_dir) error(dir.implode + " is not a directory")
    if (!(dir + database).is_file) {
      error(dir.implode + " holds no " + database.implode + "; run isabelle TAT_new first")
    }
    using(SQLite.open_database(dir + database))(Plugins.read)
  }


  /* the one argument of TAT_mcp and TAT_compile, read with Getopts in its
     internal mode: a usage error is an ERROR, which ends the tool with 2 */

  def working_directory_argument(getopts: Getopts, args: List[String]): Path =
    getopts(args, internal = true) match {
      case List(arg) => working_directory(arg)
      case _ => getopts.usage(internal = true)
    }


  /* TAT_new's work after the parse, shared with TAT: the absolute path and
     its refusals, the directory made, the plugins recorded */

  def create(arg: String, plugins: List[String]): Path = {
    val dir = working_directory(arg)

    // a directory TAT_new did not make is refused, so everything in a
    // working directory is TAT's (MODULE_STRUCTURE §5)
    if (dir.is_file) error(dir.implode + " is not a directory")
    if (dir.is_dir && File.read_dir(dir).nonEmpty && !(dir + database).is_file) {
      error(dir.implode + " is not empty and is not a TAT working directory")
    }

    Isabelle_System.make_directory(dir)
    using(SQLite.open_database(dir + database))(Plugins.add(_, plugins))
    dir
  }



  /** the names Isabelle refuses, for the ML side to ask (docs/COMPILATION.md §2) **/

  /* Isabelle's own predicates, not a copy of its lists: the answer is the
     words, separated by a space, of those that hold of the name */

  object Reserved_Name extends Scala.Fun_String("TAT.reserved_name") {
    val here = Scala_Project.here
    def apply(name: String): String =
      List(
        "file" -> Path.is_reserved(name),
        "theory" -> Sessions.illegal_theory(name),
        "session" -> Sessions.illegal_session(name)).filter(_._2).map(_._1).mkString(" ")
  }

  /* a ROOT entry's options, applied as Isabelle reads a ROOT -- so that
     what creation accepts, the final reading accepts: the names and values
     in turn; the answer is empty when every one is accepted, else the
     index of the first refused and Isabelle's message */

  object Check_Options extends Scala.Fun_Strings("TAT.check_options") {
    val here = Scala_Project.here
    private lazy val defaults: Options = Options.init()
    def apply(args: List[String]): List[String] = {
      def check(options: Options, specs: List[List[String]], i: Int): List[String] =
        specs match {
          case Nil => Nil
          case List(name, value) :: rest =>
            Exn.capture(options + Options.Spec(name, Some(value))) match {
              case Exn.Res(options1) => check(options1, rest, i + 1)
              case Exn.Exn(ERROR(msg)) => List(i.toString, msg)
              case Exn.Exn(exn) => throw exn
            }
          case _ => error("TAT.check_options: the arguments are not pairs")
        }
      check(defaults, args.grouped(2).toList, 0)
    }
  }



  /** Isabelle's check of a compile's output, for the ML side to ask (docs/COMPILATION.md §5) **/

  /* what `isabelle build` reads of the directory before building, which
     evaluates nothing, under the options and the -d directories of the
     session that asks -- TAT_Process's, whose -d directories a
     `Session_Dirs` keeps: the answer is empty when Isabelle accepts, else
     its message */

  trait Session_Dirs { def dirs: List[Path] }

  object Check_Output extends Scala.Fun("TAT.check_output", thread = true) {
    val here = Scala_Project.here
    override def invoke(session: Session, args: List[Bytes]): List[Bytes] = {
      val dirs = session match { case s: Session_Dirs => s.dirs }
      Exn.capture {
        val structure =
          Sessions.load_structure(session.session_options, dirs = dirs,
            select_dirs = List(Path.explode(Library.the_single(args).text)))
        Sessions.deps(structure.selection(Sessions.Selection.empty)).check_errors
      } match {
        case Exn.Res(_) => Nil
        case Exn.Exn(ERROR(msg)) => List(Bytes(Protocol_Message.clean_output(msg)))
        case Exn.Exn(exn) => throw exn
      }
    }
  }



  /** the configuration, for the ML side to ask (docs/CONFIGURATION.md) **/

  /* the variables, names and values in turn, of the environment the
     Isabelle process was started with (Isabelle_Process.start's default)
     whose names begin with TAT_: Isabelle/ML reads a variable only by its
     name */

  object Environment extends Scala.Fun_Strings("TAT.environment") {
    val here = Scala_Project.here
    def apply(args: List[String]): List[String] =
      Isabelle_System.Settings.env().asScala.toList.filter(_._1.startsWith("TAT_")).sortBy(_._1).
        flatMap({ case (name, value) => List(name, value) })
  }



  /** isabelle TAT_new **/

  val tat_new_tool: Isabelle_Tool =
    Isabelle_Tool("TAT_new", "create a working directory for TAT", Scala_Project.here,
      { args =>
        val plugins = new mutable.ListBuffer[String]

        val getopts = Getopts("""
Usage: isabelle TAT_new [OPTIONS] WORKING_DIRECTORY

  Options are:
    -P PLUGIN    a plugin to load in this working directory. Give the full
                 name (SESSION.THEORY) of the theory that defines the plugin.
                 Example: -P My_Nodes.Locale_Node

  Create WORKING_DIRECTORY for TAT. The recommended way to use TAT is
  isabelle TAT WORKING_DIRECTORY; with it, you don't need to run
  isabelle TAT_new yourself.
""",
          "P:" -> (arg => plugins += arg))

        val arg =
          getopts(args) match {
            case List(arg) => arg
            case _ => getopts.usage()
          }
        create(arg, plugins.toList)
      })



  /** the base heap (docs/MODULE_STRUCTURE.md §5) **/

  /* -l, -d and -o, which every tool but TAT_new takes, and what they say;
     -o's texts are kept too, for the RPC host, which starts its workers with
     them */

  class Base_Heap {
    var logic: String = Isabelle_System.default_logic()
    private val dirs_given = new mutable.ListBuffer[Path]
    private val options_given = new mutable.ListBuffer[String]
    private var user_options = Options.init()

    val getopts: List[(String, String => Unit)] =
      List(
        "d:" -> (arg => dirs_given += Path.explode(arg)),
        "l:" -> (arg => logic = arg),
        "o:" -> (arg => { user_options = user_options + arg; options_given += arg }))

    def dirs: List[Path] = dirs_given.toList
    def option_texts: List[String] = options_given.toList

    // TAT's two last, so they win -- nobody answers a dialogue in a headless
    // process, and the tracing limiter asks one
    lazy val options: Options =
      user_options.string.update("isabelle_rpc_dialogue", "absent").
        int.update("editor_tracing_messages", 0)

    // the Isabelle session layout
    lazy val session_background: Sessions.Background =
      Sessions.background(options, logic, dirs = dirs).check_errors

    // no theory is ever loaded from under the working directory
    // (docs/EVALUATOR_DESIGN.md §2): a session declared there is refused,
    // so that no file under it can be found by its session name
    def refuse_sessions_under(dir: Path): Unit = {
      val session_directories =
        session_background.sessions_structure.session_directories.toList.sortBy(_._1.getPath.nn)
      for ((file, name) <- session_directories) {
        if (File.get_relative_path(dir.canonical, File.path(file)).isDefined) {
          error("Isabelle session " + name + " is declared under the working directory " +
            dir.implode + "; TAT never loads theories from there")
        }
      }
    }

    // strict: a base heap that does not build is an ERROR
    def build(progress: Progress): Unit =
      Build.build_logic(options, logic, build_heap = true, progress = progress, dirs = dirs,
        strict = true)

    // built and up to date, as build_logic tests it
    def is_current: Boolean =
      Build.build(options, selection = Sessions.Selection.session(logic), build_heap = true,
        no_build = true, dirs = dirs).ok
  }



  /** the log (docs/LOGGING.md §7) **/

  /* Following a conversation's log directory: the path printed once the
     Python side names it, every `warning` record printed as it is written
     -- a line that is not JSON skipped (LOGGING.md §6) -- and what is left
     read at the end.  A later directory is followed once the previous one is
     drained.  Shared with TAT_compile (COMPILATION.md §5).
     `warnings` false only keeps the records from being echoed: under
     isabelle TAT nothing reaches the terminal while the client runs
     (MODULE_STRUCTURE §5); they stay in the log. */

  class Log_Follower(progress: Progress, warnings: Boolean = true) {
    // the directory, and how far into each of its files the follower has read
    private val state = Synchronized[Option[(Path, Map[String, Long])]](None)
    private val running = Synchronized(true)

    private def warning(file: String, line: String): Unit =
      Exn.capture(JSON.parse(line)) match {
        case Exn.Res(record) if warnings && JSON.string(record, "level").contains("warning") =>
          val message = JSON.value(record, "data").flatMap(JSON.string(_, "message")).getOrElse("")
          val time = JSON.string(record, "ts").getOrElse("").dropWhile(_ != 'T').drop(1)
          progress.echo("### " + message + " (" + file + ", " + time + ")")
        case _ =>
      }

    // the complete lines each file gained; an incomplete last line waits,
    // and so does a file that cannot be read now -- the log is nothing the
    // launcher may fail over
    private def read(dir: Path, offsets: Map[String, Long]): Map[String, Long] =
      if (!dir.is_dir) offsets
      else {
        File.read_dir(dir).filter(_.endsWith(".jsonl")).foldLeft(offsets) { (offsets, name) =>
          val path = dir + Path.basic(name)
          val offset = offsets.getOrElse(name, 0L)
          Exn.capture(if (path.is_file) Bytes.read_file(path, offset).text else "") match {
            case Exn.Res(text) =>
              val cut = text.lastIndexOf('\n')
              if (cut < 0) offsets
              else {
                val complete = text.substring(0, cut + 1).nn
                for (line <- Library.split_lines(complete) if line.nonEmpty) warning(name, line)
                offsets + (name -> (offset + Bytes(complete).size))
              }
            case Exn.Exn(_) => offsets
          }
        }
      }

    private def drained(st: Option[(Path, Map[String, Long])]): Option[(Path, Map[String, Long])] =
      st.map({ case (dir, offsets) => (dir, read(dir, offsets)) })

    def drain(): Unit = state.change(drained)

    def follow(dir: Path): Unit =
      state.change({ st =>
        drained(st)
        progress.echo("Log: " + dir.implode)
        Some((dir, Map.empty))
      })

    Isabelle_Thread.fork(name = "TAT.log_follower", daemon = true) {
      while (running.value) { drain(); Thread.sleep(200) }
    }

    // the end: what is left is read now
    def stop(): Unit = { running.change(_ => false); drain() }
  }



  /** the agent client (docs/CONSTRUCT_INTERACTION.md §8, docs/MODULE_STRUCTURE.md §5) **/

  // the clients TAT serves, as -c names them, each with the command the shell runs
  val clients: List[(String, String)] = List("claude-code" -> "claude", "codex" -> "codex")

  def client_command(name: String): String =
    clients.collectFirst({ case (`name`, command) => command }) getOrElse
      error("TAT doesn't know the agent client " + name)

  /* the command found on PATH as the shell finds it: the entries split at
     `:`, an empty one the current directory, the first regular executable
     file taken and made absolute, nothing else -- no link followed, no `..`
     rewritten */

  def find_on_path(command: String): JPath =
    Library.space_explode(':', Isabelle_System.getenv("PATH")).iterator
      .map(entry => JPath.of(entry, command).nn)
      .find(path => Files.isRegularFile(path) && Files.isExecutable(path))
      .map(_.toAbsolutePath.nn)
      .getOrElse(error("TAT cannot find " + command + " on the path"))

  // the client isabelle TAT starts: its executable, and the user's arguments
  sealed case class Client(executable: JPath, args: List[String]) {
    def command: String = executable.getFileName.toString
  }


  /* the terminal: its mode is saved before the client starts only when stdin
     is a terminal, stdout is that same terminal, and the tool's process
     group is the terminal's foreground group; restored, and the escape-sequence
     modes switched off, after the client has been reaped when the tool still
     holds the terminal then (MODULE_STRUCTURE §5) */

  // the fields after the last `)` of /proc/self/stat, by their proc(5) names:
  // state, ppid, pgrp, session, tty_nr, tpgid
  private val Proc_Stat = """(?s).*\) (\S+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) .*""".r

  // the tool's process group is the terminal's foreground group; read through
  // the JDK, which reads to the end -- procfs reports the file's size as 0,
  // and Isabelle's File.read reads that many bytes
  private def foreground(): Boolean =
    Exn.capture(Files.readString(JPath.of("/proc/self/stat")).nn) match {
      case Exn.Res(Proc_Stat(_, _, pgrp, _, _, tpgid)) => tpgid != "-1" && pgrp == tpgid
      case _ => false
    }

  // stty on the tool's own fd 0, which must be the terminal and not a pipe:
  // the trimmed output on exit 0
  private def stty(args: List[String]): Option[String] =
    Exn.capture {
      val builder =
        isabelle.setup.Environment.process_builder(("stty" :: args).asJava, null, null, false).nn
      builder.redirectInput(ProcessBuilder.Redirect.INHERIT)
      builder.redirectError(ProcessBuilder.Redirect.DISCARD)
      val process = builder.start().nn
      val output = File.read_stream(process.getInputStream.nn)
      if (process.waitFor() == 0) Some(output.trim.nn) else None
    } match {
      case Exn.Res(mode) => mode
      case Exn.Exn(_) => None
    }

  // stdout the same file as stdin
  private def same_streams(): Boolean =
    Exn.capture(Files.isSameFile(JPath.of("/proc/self/fd/0"), JPath.of("/proc/self/fd/1"))) match {
      case Exn.Res(same) => same
      case Exn.Exn(_) => false
    }

  // the mode as `stty -g` prints it; None when stdin is no terminal, or the
  // condition above fails
  private[tat] def saved_terminal_mode(): Option[String] =
    if (foreground() && same_streams()) stty(List("-g")) else None

  // the escape-sequence modes Claude Code and Codex set, switched off on the
  // screen shown: the kitty keyboard stack emptied (<99u), modifyOtherKeys at
  // its initial value (>4), mouse tracking, bracketed paste, focus events,
  // colour-scheme notifications, the cursor shown; each a no-op when off
  private val escape_sequence_modes_off =
    "\u001b[<99u\u001b[>4m\u001b[?1000l\u001b[?1002l\u001b[?1003l\u001b[?1006l" +
    "\u001b[?2004l\u001b[?1004l\u001b[?2031l\u001b[?25h"


  // SIGTERM's grace (the owner: at least 10 s); test/harness.py's
  // TERMINATION must exceed it plus Isabelle's own termination (about 2 s)
  val CLIENT_BOUND: Time = Time.seconds(10)

  /* The client once started: its process and the mode saved before it.
     `terminate` ends a client that still runs (MODULE_STRUCTURE §5): a
     snapshot of its descendants, SIGTERM, the bounded wait, a second
     snapshot when the client still runs at the bound, then SIGKILL to the
     client and to every process of either snapshot, and the wait; a client
     already gone is left as it is.  Then the mode is restored, and the
     escape-sequence modes switched off, when one was saved and the tool
     still holds the terminal.  Run once, every caller
     waiting for it; nothing in it can fail: a snapshot that cannot be taken
     is empty, and the rest runs uninterruptibly, as Bash.Process.terminate
     does. */

  final class Started_Client(process: Process, saved_mode: Option[String]) {
    def is_running: Boolean = process.isAlive
    def terminate(): Unit = terminated

    private def descendants(): List[ProcessHandle] =
      Exn.capture(process.descendants().nn.toList.nn.asScala.toList) match {
        case Exn.Res(processes) => processes
        case Exn.Exn(_) => Nil
      }

    private lazy val terminated: Unit =
      Isabelle_Thread.perhaps_uninterruptible {
        if (process.isAlive) {
          val before = descendants()
          process.destroy()
          val after =
            if (process.waitFor(CLIENT_BOUND.ms, TimeUnit.MILLISECONDS)) Nil else descendants()
          process.destroyForcibly()
          for (p <- before ::: after) p.destroyForcibly()
          process.waitFor()
        }
        for (mode <- saved_mode if foreground()) {
          stty(List(mode))
          Output.print_stream(escape_sequence_modes_off, stdout = true)
        }
      }
  }



  /** from the start to the end (docs/MODULE_STRUCTURE.md §5) **/

  // the tool's exit code: a normal return is 0
  def exit(rc: Int): Unit = if (rc != Process_Result.RC.ok) sys.exit(rc)


  /* A conversation, a compile or a worker: its end, the exit code and the
     interrupt at the terminal.  What it hears from is the subclass's, which
     starts it: the RPC host on its channel, or an Isabelle process by its
     protocol messages.  `client`, under isabelle TAT, is started once the
     conversation serves, and ended with it. */

  abstract class Launch(progress: Progress, client: Option[Client] = None) {
    // the end is told: what this hears from is brought to its own end, on
    // whatever thread comes first, every other waiting for it
    protected def stop(): Unit

    // the same, when the JVM is ended from outside
    protected def stop_from_outside(): Unit = stop()

    // an interrupt while `stop` waits: what this hears from is killed
    protected def kill(): Unit

    // the end's messages, a compile's report among them
    protected def report(rc: Int, messages: List[String]): Unit =
      if (Process_Result.RC.regular(rc)) messages.foreach(progress.echo(_))
      else messages.foreach(progress.echo_error_message(_))

    protected val log: Log_Follower = new Log_Follower(progress, warnings = client.isEmpty)


    /* which of the conversation's end and the client's exit came first, the
       client once started, whether one may still start, and whether an
       interrupt killed what this hears from */

    private sealed case class State(
      end: Option[(Int, List[String])] = None,
      client: Option[Started_Client] = None,
      closed: Boolean = false,
      killed: Boolean = false
    ) {
      def ended(rc: Int, messages: List[String]): State =
        if (end.isDefined) this else copy(end = Some((rc, messages)))
    }

    private val state = Synchronized(State())

    // every event that is an end enters here, and the first wins: whether
    // this one did
    protected def finish(rc: Int, messages: List[String]): Boolean =
      state.change_result(st => (st.end.isEmpty, st.ended(rc, messages)))

    protected def killed: Boolean = state.value.killed


    /* the client */

    // the conversation serves: the client started in the agent directory,
    // with TAT's launch arguments and then the user's, unless the
    // conversation has ended, a client exists, or none may start any more;
    // a client that cannot be started is the end
    protected def start_client(agent_directory: String, launch_arguments: List[String]): Unit =
      for (c <- client) {
        state.change(st =>
          if (st.end.isDefined || st.client.isDefined || st.closed) st
          else {
            val saved_mode = saved_terminal_mode()
            val builder =
              isabelle.setup.Environment.process_builder(
                (c.executable.toString :: launch_arguments ::: c.args).asJava,
                new JFile(agent_directory), null, false).nn
            builder.inheritIO()
            Exn.capture(builder.start().nn) match {
              case Exn.Res(process) =>
                // on an executor, never in this thread, which holds the lock that
                // is recording the client: `finish` under it would be overwritten
                process.onExit().nn.thenRunAsync(() => finish(process.exitValue(), Nil))
                st.copy(client = Some(new Started_Client(process, saved_mode)))
              case Exn.Exn(exn) =>
                st.ended(Process_Result.RC.failure,
                  List("TAT cannot start " + c.command + ": " + Exn.message(exn)))
            }
          })
      }

    // the client ended, and none may start any more
    private def end_client(): Unit = {
      val started = state.change_result(st => (st.client, st.copy(closed = true)))
      started.foreach(_.terminate())
    }


    /* an interrupt at the terminal: the client's while one runs, and when its
       exit is still to be entered; the end, when there is none; after it,
       what `stop` waits for is killed */

    private def interrupt(): Unit = {
      val after_the_end =
        state.change_result(st =>
          if (st.client.exists(c => c.is_running || st.end.isEmpty)) (false, st)
          else if (st.end.isEmpty) {
            (false, st.ended(Process_Result.RC.failure, List("Interrupt")).copy(closed = true))
          }
          else (true, st.copy(killed = true)))
      if (after_the_end) kill()
    }


    /* waits for the end and tells it; answers the tool's exit code: the
       client's when its exit came first, else the end's, and 2 after an
       interrupt that killed */

    final def run(): Int = {
      // the JVM ended from outside -- SIGTERM, a hangup -- is an end too, of
      // which nothing is said
      val shutdown_hook =
        Isabelle_System.create_shutdown_hook {
          finish(Process_Result.RC.failure, Nil)
          end_client()
          stop_from_outside()
        }
      try {
        Exn.Interrupt.signal_handler(interrupt()) {
          val (rc, messages) =
            try { state.guarded_access(st => st.end.map(x => (x, st))) }
            finally { end_client() }
          log.drain()
          report(rc, messages)
          stop()
          log.stop()
          if (killed) Process_Result.RC.failure else rc
        }
      }
      finally { Isabelle_System.remove_shutdown_hook(shutdown_hook) }
    }
  }



  /** the RPC host (docs/MODULE_STRUCTURE.md §4.7, §5) **/

  // the Python it runs under, chosen as Isabelle_RPC chooses its hosts'
  // (python_cmd in its Tools/RPC.ML)
  private def python(): String =
    proper_string(Isabelle_System.getenv("ISABELLE_RPC_PYTHON")) orElse
      proper_string(Isabelle_System.bash("command -v python3 || command -v python").out) getOrElse
      "python3"

  /* The conversation's RPC host, started with `launch` as TAT_LAUNCH, and its
     channel: the host's standard output carries messages, one JSON object a
     line; its standard input is the launcher's life, and carries one line,
     the answer to build_base_heap.  A plain process, as the client is:
     Isabelle's Bash.process would kill it with the JVM, and it ends a
     conversation by itself.  Its log is `log_file`, its argument, where its
     standard error goes too; -u, because it exits without writing out what
     Python still buffers. */

  class Host_Launch(
    progress: Progress,
    base: Base_Heap,
    launch: JSON.Object.T,
    client: Option[Client],
    log_file: Path
  ) extends Launch(progress, client) {
    private def terminated(rc: Int, lines: List[String]): String =
      cat_lines(("TAT's RPC host terminated: " + Process_Result.RC.print(rc)) :: lines)

    private val process: Process = {
      val builder =
        isabelle.setup.Environment.process_builder(
          List(python(), "-u", "-m", "isabelle_theory_agent.host",
            File.platform_path(log_file)).asJava, null, null, false).nn
      builder.environment().nn.put("TAT_LAUNCH", JSON.Format(launch))
      builder.redirectError(ProcessBuilder.Redirect.appendTo(log_file.file))
      Exn.capture(builder.start().nn) match {
        case Exn.Res(process) => process
        case Exn.Exn(exn) =>
          error(terminated(Process_Result.RC.startup_failure, List(Exn.message(exn))))
      }
    }

    // the machines that would stay running if the host died now, whether it
    // cleans up, and whether the channel has ended
    private sealed case class Channel(
      machines: List[String] = Nil,
      cleaning_up: Boolean = false,
      ended: Boolean = false)

    private val channel = Synchronized(Channel())


    /* one message; what cannot be decoded is an end */

    private def message(line: String): Unit =
      try {
        val msg = JSON.Object.parse(line)
        def decoded[A](x: Option[A]): A = x getOrElse error("Unknown message")

        msg.keys.toList match {
          case List("log_directory") =>
            log.follow(Path.explode(decoded(JSON.string(msg, "log_directory"))))
          case List("build_base_heap") => build_base_heap()
          case List("line") => progress.echo(decoded(JSON.string(msg, "line")))
          case List("machines") =>
            val machines = decoded(JSON.strings(msg, "machines"))
            channel.change(_.copy(machines = machines))
          case List("serving") =>
            val (url, agent_directory, launch_arguments) =
              decoded(
                for {
                  serving <- JSON.value(msg, "serving")
                  url <- JSON.string(serving, "url")
                  agent_directory <- JSON.string(serving, "agent_directory")
                  launch_arguments <- JSON.strings(serving, "launch_arguments")
                } yield (url, agent_directory, launch_arguments))
            progress.echo("TAT is serving on " + url)
            start_client(agent_directory, launch_arguments)
          case List("ending") =>
            val (rc, messages) =
              decoded(
                for {
                  ending <- JSON.value(msg, "ending")
                  rc <- JSON.int(ending, "code")
                  messages <- JSON.strings(ending, "messages")
                } yield (rc, messages))
            finish(rc, messages)
          case List("cleaning_up") => channel.change(_.copy(cleaning_up = true))
          case _ => decoded(None)
        }
      }
      // a failure let out would leave neither a client nor an end
      catch {
        case exn: Throwable =>
          finish(Process_Result.RC.failure,
            List("A message of TAT's RPC host could not be decoded: " + Exn.message(exn) +
              "\n" + line))
      }

    // on a thread of its own, so that the channel is heard meanwhile; an
    // interrupt stops a build under way, and during the check before it is
    // `interrupt` above
    private def build_base_heap(): Unit =
      Isabelle_Thread.fork(name = "TAT.build_base_heap", daemon = true) {
        Exn.capture(base.build(progress)) match {
          case Exn.Res(_) =>
            // a host that is gone is the channel's to tell
            Exn.capture {
              val answer = process.getOutputStream.nn
              answer.write(UTF8.bytes("built\n"))
              answer.flush()
            }
          case Exn.Exn(exn) => finish(Process_Result.RC.failure, List(Exn.message(exn)))
        }
      }


    /* the channel read to its end, which is the host's: its return code, and
       whether that was the conversation's end, no other having come */

    private val reader: Future[(Int, Boolean)] =
      Future.thread("TAT.channel", daemon = true) {
        val stdout = new InputStreamReader(process.getInputStream, UTF8.charset)
        Exn.capture(File.read_lines(new BufferedReader(stdout), message))
        val rc = process.waitFor()
        val is_end = finish(Process_Result.RC.failure, List(host_failure(rc)))
        channel.change(_.copy(ended = true))
        (rc, is_end)
      }

    // never fails: the channel's end is told after it
    private def host_failure(rc: Int): String =
      terminated(rc,
        Exn.capture(File.read(log_file)) match {
          case Exn.Res(text) => Library.trim_split_lines(text).takeRight(20)
          case Exn.Exn(exn) => List(Exn.message(exn))
        })


    /* the end: the host's standard input closed, which it takes for the
       launcher's end, and the channel heard to its end, without a bound */

    protected def stop(): Unit = stopped

    private lazy val stopped: Unit = {
      Exn.capture(process.getOutputStream.nn.close())

      val cleaning_up =
        channel.guarded_access(st =>
          if (st.cleaning_up || st.ended) Some((st.cleaning_up, st)) else None)
      if (cleaning_up) {
        progress.echo(
          "Cleaning up the cluster (stopping its servants, releasing its machines). " +
          "Press Ctrl-C to exit now" +
          (if (channel.value.machines.isEmpty) "." else "; machines may then be left running."))
      }

      val (rc, is_end) = reader.join
      val machines = channel.value.machines
      log.drain()
      // 130: the interrupt that is the end also ended a host that was still
      // importing TAT, in the terminal's process group, with nothing started
      if (!is_end && !killed && rc != Process_Result.RC.ok && rc != Process_Result.RC.interrupt) {
        progress.echo_error_message(host_failure(rc))
      }
      if (machines.nonEmpty) {
        progress.echo("Exiting without cleaning up; these machines may be left running: " +
          machines.mkString(", "))
      }
      else if (cleaning_up && rc == Process_Result.RC.ok) {
        progress.echo("The cluster is cleaned up.")
      }
    }

    // the host's process group, and so what it has started; then the host
    // alone, which may still be in the terminal's, by its handle:
    // Process.destroyForcibly would close the channel, and with it what the
    // host has said
    protected def kill(): Unit = {
      isabelle.setup.Environment.kill_process(process.pid.toString, "KILL")
      process.toHandle.nn.destroyForcibly()
    }
  }


  /* a conversation on the working directory `dir`, for TAT_mcp and TAT */

  def conversation(
    progress: Progress,
    dir: Path,
    base: Base_Heap,
    port: Int,
    client_name: String,
    client: Option[Client] = None
  ): Unit = {
    val plugins = recorded_plugins(dir)
    base.refuse_sessions_under(dir)
    val launch =
      JSON.Object(
        "working_directory" -> File.platform_path(dir),
        "port" -> port,
        "client" -> client_name,
        "cores" -> Multithreading.num_processors(),
        "logic" -> base.logic,
        "directories" -> base.dirs.map(_.absolute.implode),
        "options" -> base.option_texts,
        "plugins" -> plugins)
    val time = Date.now().format(Date.Format("uuuu-MM-dd'T'HH-mm-ss"))
    val log_file =
      Isabelle_System.make_directory(Path.explode("$ISABELLE_HOME_USER/log")) +
        Path.basic("TAT_host_" + ProcessHandle.current().nn.pid + "_" + time + ".log")
    exit(new Host_Launch(progress, base, launch, client, log_file).run())
  }



  /** isabelle TAT_mcp **/

  val tat_mcp_tool: Isabelle_Tool =
    Isabelle_Tool("TAT_mcp", "start a TAT conversation", Scala_Project.here,
      { args =>
        val base = new Base_Heap
        var client_name = clients.head._1
        var port = 0

        val getopts = Getopts("""
Usage: isabelle TAT_mcp [OPTIONS] WORKING_DIRECTORY

  Options are:
    -c CLIENT    the agent client that will connect: """ + clients.map(_._1).mkString(" or ") + """
                 (default: """ + clients.head._1 + """)
    -l BASE      the base heap (default: ISABELLE_LOGIC=""" + quote(base.logic) + """)
    -p PORT      the port of the MCP server (default: a random one the system assigns)
    -d DIR       as Isabelle's -d: a further directory whose ROOT declares
                 Isabelle sessions
    -o OPTION    as Isabelle's -o: override an Isabelle system option, except
                 threads, which the cluster's configuration sets
                 (docs/CLUSTER.md)

  Start a TAT conversation on WORKING_DIRECTORY, providing the MCP service
  at http://127.0.0.1:PORT/mcp.
""",
          (base.getopts ::: List[(String, String => Unit)](
            "c:" -> (arg => client_name = arg),
            "p:" -> (arg => port = Value.Int.parse(arg)))): _*)

        val dir = working_directory_argument(getopts, args)
        // after the options, not in -c's handler: Getopts appends a line of
        // its own to an error raised there, and the refusal is one sentence
        client_command(client_name)

        conversation(new Console_Progress(), dir, base, port, client_name)
      })



  /** isabelle TAT **/

  val tat_tool: Isabelle_Tool =
    Isabelle_Tool("TAT", "start a TAT conversation and its agent client", Scala_Project.here,
      { args =>
        val base = new Base_Heap
        val plugins = new mutable.ListBuffer[String]
        var client_name = clients.head._1
        var port = 0

        val getopts = Getopts("""
Usage: isabelle TAT [OPTIONS] WORKING_DIRECTORY [CLIENT_ARGS ...]

  Options are:
    -P PLUGIN    a plugin to load in this working directory, as isabelle TAT_new -P
    -c CLIENT    the agent client: """ + clients.map(_._1).mkString(" or ") + """ (default: """ + clients.head._1 + """)
    -l BASE      the base heap, as isabelle TAT_mcp -l
    -p PORT      the port of the MCP server, as isabelle TAT_mcp -p
    -d DIR       as Isabelle's -d: a further directory whose ROOT declares
                 Isabelle sessions
    -o OPTION    as Isabelle's -o: override an Isabelle system option, except
                 threads, which the cluster's configuration sets
                 (docs/CLUSTER.md)

  Create WORKING_DIRECTORY for TAT when it does not exist, start a TAT
  conversation on it, and start CLIENT in its agent directory,
  WORKING_DIRECTORY/TAT.agents, with CLIENT_ARGS. The conversation ends
  when the client exits.
""",
          (base.getopts ::: List[(String, String => Unit)](
            "P:" -> (arg => plugins += arg),
            "c:" -> (arg => client_name = arg),
            "p:" -> (arg => port = Value.Int.parse(arg)))): _*)

        // the options stop at WORKING_DIRECTORY; what follows is the client's, untouched
        val (arg, client_args) =
          getopts(args, internal = true) match {
            case arg :: rest => (arg, rest)
            case Nil => getopts.usage(internal = true)
          }
        // the client's name and its executable before anything is created
        val executable = find_on_path(client_command(client_name))
        val dir = create(arg, plugins.toList)

        // the tool's own output on stderr: stdout is the client's
        val progress = new Console_Progress(stderr = true)
        progress.echo("Starting TAT... It may take a while")
        conversation(progress, dir, base, port, client_name,
          client = Some(Client(executable, client_args)))
      })



  /** isabelle TAT_compile (docs/COMPILATION.md) **/

  val tat_compile_tool: Isabelle_Tool =
    Isabelle_Tool("TAT_compile", "write a TAT working directory's theories and ROOT",
      Scala_Project.here,
      { args =>
        val base = new Base_Heap

        val getopts = Getopts("""
Usage: isabelle TAT_compile [OPTIONS] WORKING_DIRECTORY

  Options are:
    -l BASE      the base heap (default: ISABELLE_LOGIC=""" + quote(base.logic) + """)
    -d DIR       as Isabelle's -d: a further directory whose ROOT declares
                 Isabelle sessions
    -o OPTION    as Isabelle's -o: override an Isabelle system option

  Write the theories of WORKING_DIRECTORY as .thy files, and a ROOT that
  declares its sessions, into WORKING_DIRECTORY/theories, which it
  replaces whole. No TAT conversation may be running on it.

  Exit code 0: every theory was written. 1: some theory was not written,
  and the report says which and why. 2: the compile did not complete.
""",
          base.getopts: _*)

        val dir = working_directory_argument(getopts, args)

        exit(TAT_Process.compile(new Console_Progress(), dir, base))
      })



  /** isabelle TAT_worker (docs/MODULE_STRUCTURE.md §4.7) **/

  val tat_worker_tool: Isabelle_Tool =
    Isabelle_Tool("TAT_worker",
      "for TAT's cluster only: run one of a TAT conversation's Isabelle processes",
      Scala_Project.here,
      { args =>
        // the watchdog reads the standard output, one JSON object a line; the
        // messages of a failure go to the standard error too, which is its log
        def tell(entry: JSON.Object.Entry): Unit =
          Output.output(JSON.Format(JSON.Object(entry)), stdout = true)
        def failed(messages: List[String]): Unit = tell("failed" -> messages)

        val base = new Base_Heap
        val plugins = new mutable.ListBuffer[String]
        var check = true

        val getopts = Getopts("""
Usage: isabelle TAT_worker [OPTIONS]

  Options are:
    -l BASE      the base heap (default: ISABELLE_LOGIC=""" + quote(base.logic) + """)
    -d DIR       as Isabelle's -d: a further directory whose ROOT declares
                 Isabelle sessions
    -n           do not check that the base heap is up to date
    -o OPTION    as Isabelle's -o: override an Isabelle system option
    -P THEORY    a theory declaring TAT plugins (repeatable)

  For TAT's cluster only: run one of a TAT conversation's Isabelle
  processes. TAT starts it on the machines of its cluster; it is not
  run by hand.
""",
          (base.getopts ::: List[(String, String => Unit)](
            "n" -> (_ => check = false),
            "P:" -> (arg => plugins += arg))): _*)

        try {
          if (getopts(args, internal = true).nonEmpty) getopts.usage(internal = true)
          if (check && !base.is_current) {
            error("TAT_worker requires the base heap " + base.logic +
              ", built and up to date on this machine; build it there first")
          }
          tell("timeout_scale" -> base.options.real("timeout_scale"))
          exit(TAT_Process.worker(base, plugins.toList, failed))
        }
        catch { case exn: Throwable => failed(List(Exn.message(exn))); throw exn }
      })
}

/* The Isabelle process of TAT_compile and TAT_worker (MODULE_STRUCTURE §5): the
   one object that names an Isabelle_RPC type (the header's rule), reached from
   object TAT only through `compile` and `worker`, whose signatures name none. */

object TAT_Process {
  import TAT._
  import isabelle.isabelle_rpc.PIDE_Loader

  /* the process's session: non-interactive, its Resources and theory loader
     PIDE_Loader's (Isabelle_RPC), through whose PIDE document every theory
     not in the base heap loads; the -d directories kept for TAT.check_output */

  class TAT_Session(options: Options, background: Sessions.Background, val dirs: List[Path])
    extends PIDE_Loader.Session(options, background) with Session_Dirs

  val own_theory: String = "Theory_Agent_over_Trees.Theory_Agent_over_Trees"


  /* An Isabelle process on the base heap, which is built: TAT's own theory
     loaded into it, then the protocol command `command` with `arguments`.  It
     is heard by its protocol messages; its end is TAT.finished, a failed
     start, a failed load of TAT's theory, or the process's termination. */

  private class Isabelle_Launch(
    progress: Progress,
    base: Base_Heap,
    command: String,
    arguments: List[String]
  ) extends Launch(progress) {
    protected def functions: Session.Protocol_Functions =
      List("TAT.finished" -> ((msg: Prover.Protocol_Output) => {
        // as build_job.scala decodes build_session_finished: the messages carry markup
        val (rc, messages) =
          try {
            val (rc, errs) = {
              import XML.Decode._
              pair(int, list(self))(Symbol.decode_yxml(msg.text))
            }
            (rc, errs.map(Pretty.string_of(_, metric = Symbol.Metric, pure = true)))
          }
          // wider than build_job's clause: XML.Decode throws XML.Error, not
          // ERROR, and this message is the end itself
          catch {
            case exn: Throwable =>
              (Process_Result.RC.failure,
                List("TAT.finished could not be decoded: " + Exn.message(exn)))
          }
        finish(rc, messages)
        true
      }))

    private val session = new TAT_Session(base.options, base.session_background, base.dirs)

    session.init_protocol_handler(new Session.Protocol_Handler {
      override val functions: Session.Protocol_Functions = Isabelle_Launch.this.functions
    })

    // the process ending before it answers is an end too; before it is ready,
    // it is await_startup's to tell, with the process's syslog
    private var ready = false
    session.phase_changed += Session.Consumer[Session.Phase]("TAT") {
      case Session.Ready => ready = true
      case Session.Terminated(result) if ready || result.ok =>
        finish(Process_Result.RC.failure, List("Isabelle process terminated: " + result.print_rc))
      case _ =>
    }

    private val process =
      Isabelle_Process.start(base.options, session, base.session_background,
        Store(base.options).session_heaps(base.session_background, logic = base.logic),
        eval_main = Command_Line.ML_tool(List("Isabelle_Process.init_build ()")))

    // on a thread of its own: neither wait here is cut short by an end, and
    // the loader's does not end when the process dies
    Isabelle_Thread.fork(name = "TAT.boot", daemon = true) {
      Exn.capture {
        process.await_startup()
        session.loader.use_theories("", "", List(own_theory))
      } match {
        case Exn.Res(_) => session.protocol_command(command, arguments.map(XML.Encode.string): _*)
        case Exn.Exn(exn) => finish(Process_Result.RC.failure, List(Exn.message(exn)))
      }
    }

    protected def stop(): Unit = stopped
    private lazy val stopped: Unit = session.stop()

    // a SIGTERM or a hangup of the tool's process group ends Isabelle's
    // bash_process too, the process's parent: the session takes that for the
    // process's end and would wait for as long as an ML computation runs
    override protected def stop_from_outside(): Unit = { process.terminate(); stop() }

    protected def kill(): Unit = process.terminate()
  }


  /* the compile of a working directory (docs/COMPILATION.md §5): its report
     told, or what ended it; the code */

  def compile(progress: Progress, dir: Path, base: Base_Heap): Int = {
    val plugins = recorded_plugins(dir)
    base.refuse_sessions_under(dir)
    base.build(progress)
    val launch =
      new Isabelle_Launch(progress, base, "TAT.compile", File.platform_path(dir) :: plugins) {
        // the Isabelle side passes the directory the Python side named
        // (LOGGING.md §7), absolute, as the Python side spelled it
        override protected def functions: Session.Protocol_Functions =
          super.functions :::
            List("TAT.log_directory" -> ((msg: Prover.Protocol_Output) => {
              log.follow(Path.explode(XML.Decode.string(Symbol.decode_yxml(msg.text))))
              true
            }))
      }
    launch.run()
  }


  /* a worker, until the RPC host dismisses it; a failure's messages are told
     to `failed` */

  def worker(base: Base_Heap, plugins: List[String], failed: List[String] => Unit): Int = {
    val launch =
      new Isabelle_Launch(new Console_Progress(stderr = true), base, "TAT.worker", plugins) {
        override protected def report(rc: Int, messages: List[String]): Unit = {
          if (messages.nonEmpty) failed(messages)
          super.report(rc, messages)
        }
      }
    launch.run()
  }
}


class TAT_Tools
  extends Isabelle_Scala_Tools(TAT.tat_tool, TAT.tat_new_tool, TAT.tat_mcp_tool,
    TAT.tat_compile_tool, TAT.tat_worker_tool)

class TAT_Functions
  extends Scala.Functions(TAT.Reserved_Name, TAT.Check_Options, TAT.Check_Output, TAT.Environment)
