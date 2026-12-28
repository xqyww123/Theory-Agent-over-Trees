"""The test plugin's Python package (ai-artifacts/TEST_HARNESS_PLAN.md §5): what
`test/Test_TAT_Framework.thy` names in `python_packages`, twice.  Its one node
class, `Note`, gives a conversation of the harness every tool and both
kinds of job (the jobs plan, step 9): a `text` command, with a construction
job that asks one question and settles by the answer, and an evaluation
job whose work `TAT_test.fork_job` forks — passing, failing, or waiting for
a file the case may never write, so that the case can cancel it.  A tree
holding a note has a per-tree object, `Compiled`, which at a compile calls
the plugin's compile callback.  Its one tool, `run_a_process`, holds the
major until the process it starts there is killed.
"""

from __future__ import annotations

from typing import Literal, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm
from isabelle_theory_agent import isabelle_driver, jobs, model as M
from isabelle_theory_agent.exceptions import TAT_IsabelleError
from isabelle_theory_agent.jobs import LONG, Answered, CPU_Share, Failed, Load, Succeeded, Threads
from isabelle_theory_agent.plugin import TAT_node, TAT_tool


@TAT_tool(name="run_a_process", description="Run a process in the major that writes its pid into the file.", schema={
    "type": "object", "properties": {"file": {"type": "string", "description": "An absolute path"}},
    "required": ["file"], "additionalProperties": False})
async def run_a_process(call):
    await isabelle_driver.call(call.conversation, "TAT_test.process", call.arguments["file"])
    return "The process ended."


class Verdict(jobs.Interactive_Question):
    text = "Accept the note?"
    schema = {"type": "object",
              "properties": {"verdict": {"type": "string", "enum": ["accept", "reject"]}},
              "required": ["verdict"], "additionalProperties": False}

    def receive(self, answer):
        self.verdict = answer["verdict"]
        return Answered()


class Note_Construction(jobs.Construction_Job):
    """Asks the owner once and settles by the answer."""

    @classmethod
    def title(cls, plural=False):
        return "note constructions" if plural else "note construction"

    def failure_header(self, failure):
        return "The note was rejected:"

    def load(self):
        return Load(CPU_Share(45), LONG)

    async def _run(self):
        verdict = Verdict()
        await self.ask(verdict)
        return Succeeded(verdict.verdict) if verdict.verdict == "accept" else Failed("rejected by its owner")


class Note_Check(jobs.Evaluation_Job):
    """Its work is `TAT_test.fork_job`'s, ending as the note's `work` says;
    a waiting work waits for the file `<node id>.wait` in the working
    directory."""

    @classmethod
    def title(cls, plural=False):
        return "note checks" if plural else "note check"

    @classmethod
    def failure_header(cls, failure):
        return "The note check failed:"

    @classmethod
    def failure_notification(cls, ids, automatic):
        tail = ", so its note construction was started automatically." if automatic else "."
        return jobs.listed(ids, lambda on: f"The note check {on} failed{tail}",
                           "The following note checks failed" + tail[:-1] + ":")

    def load(self):
        return Load(Threads(1), 0)

    def work_call(self):
        path = self.conversation.working_directory / f"{self.node_id}.wait"
        return "TAT_test.fork_job", (self.node.work, str(path), True)


class Compiled:
    """The per-tree object of a tree that holds a note (COMPILATION.md §3):
    at a compile, the plugin's compile callback `TAT_test.compiled` writes
    into the tree's folder how the compile answered the `env` callback
    `TAT_test.is_toplevel`."""

    def __init__(self, out: M.Tree_Output):
        self.tree = out.tree

    async def emit_auxiliary(self, folder):
        conversation = self.tree.forest().conversation
        try:
            await isabelle_driver.call(conversation, "TAT_test.is_toplevel", "no slot")
            answer = "answered"
        except TAT_IsabelleError as e:
            answer = str(e)
        await isabelle_driver.call(conversation, "TAT_test.compiled", (str(folder), answer))


class Note_RawAST(TypedDict):
    kind: Literal["note"]
    name: str
    text: str
    work: Literal["pass", "fail", "wait"]


@TAT_node
class Note(M.Leaf):
    """A `text` command, run through `TAT_test.run`; `work` says how its
    evaluation job's work ends: `pass`, `fail` or `wait`."""

    construct_schema = {
        "type": "object",
        "properties": {
            "kind": {"const": "note"},
            "name": {"type": "string", "description": "The note's name"},
            "text": {"type": "string", "description": "The note's text"},
            "work": {"type": "string", "enum": ["pass", "fail", "wait"],
                     "description": "How the note check's work ends"},
        },
        "required": ["kind", "name", "text", "work"],
        "additionalProperties": False,
    }
    argument_schema = Note_RawAST
    construction_job_class = Note_Construction
    evaluation_job_class = Note_Check

    def __init__(self, parent, state, name: str, text: str, work: str):
        super().__init__(parent, state)
        self.name, self.text, self.work = name, text, work

    @classmethod
    async def gen(cls, config, raw):
        return cls(config.parent, config.state, raw["name"], raw["text"], raw["work"])

    def to_store(self, rows):
        rows.put("name", self.name)
        rows.put("text", self.text)
        rows.put("work", self.work)

    @classmethod
    def from_store(cls, config, rows):
        return cls(config.parent, config.state, rows.get("name"), rows.get("text"), rows.get("work"))

    def command(self) -> str:
        return f"text \\<open>{self.text}\\<close>"

    def _opr_call(self):
        return M.Operation_Call("TAT_test.run",
                                (self.state.to_msgpack(), (self.resulting_state().to_msgpack(), self.command())))

    def _opr_answer(self, answer):
        errors = [e for _, errs, _ in answer for e in errs]
        if errors:
            return M.CannotEvaluate(tuple(IsaTerm.from_agent(e) for e in errors))
        return M.Ready()

    def emit(self, indent, out):
        out.data(Compiled)
        M.emit_lines(indent, out, self.command())
        return indent
