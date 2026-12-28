"""The agents (CONSTRUCT_INTERACTION §4), the messages and the mailboxes
(§3.4), what every job is, with the way its ML work goes to a worker
(§3.5) — the process's table of reports, and the two remote procedures
through which ML reports —, the construction jobs with their questions
(§3.1, §3.2), the evaluation jobs (§3.3), and what a node still owes
(`Unfinished`, ARCHITECTURE §3.2), as MODULE_STRUCTURE §4 lists them.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import math
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Protocol, Self, final

from Isabelle_RPC_Host import Connection, isabelle_remote_procedure

from .exceptions import BadAnswer, TAT_InternalError, series
from .log import current_agent, current_call

if TYPE_CHECKING:
    from .cluster.job_driver import Job_Driver
    from .cluster.worker import Worker
    from .log import Log, _Job
    from .model import Conversation, Evaluation, Forest, JSON_Schema, Node

Key = tuple[int, str | None]            # a seen set's key: a node's identity and what of it was shown

# The keys the running tool call added to its agent's seen set (PRINT.md
# §4), a list the tool boundary sets before the body starts: withdrawn
# when the client gives up on the call.
call_seen: ContextVar[list[Key] | None] = ContextVar("call_seen", default=None)


class Agent:
    """One agent of the client process (CONSTRUCT_INTERACTION §4): created
    when its first call or hook reaches TAT, never discarded, told apart
    from the others as an object — `identity` is how the client names it
    (LOGGING.md §3's `agent` field) and `main` whether it is the main
    conversation.  `seen` is the record of what this agent's context
    holds (PRINT.md §4); `Conversation.forget` removes a key from every
    agent's, and a compaction clears this one's and its per-tool state.
    `mailbox` holds the messages posted to it and not yet delivered
    (§3.4); a change to it wakes the agent.  `working_calls` counts its TAT
    tool calls whose bodies are running: the tool boundary holds
    `working()` around each body, from before it is spawned until it ends,
    whatever the client did meanwhile (MODULE_STRUCTURE §4.6)."""

    def __init__(self, identity: str, main: bool):
        self.identity = identity
        self.main = main
        self.seen: set[Key] = set()
        self.tool_state: dict[str, dict[str, Any]] = {}
        self.mailbox: list[Message] = []
        self.working_calls = 0
        self._woken = asyncio.Event()

    @contextmanager
    def working(self) -> Generator[None]:
        """One of the agent's TAT tool calls, for as long as its body runs."""
        self.working_calls += 1
        try:
            yield
        finally:
            self.working_calls -= 1

    def wake(self) -> None:
        """A change to the agent's mailbox or its jobs: whoever sleeps on the
        agent goes on."""
        self._woken.set()

    async def sleep_until(self, holds: Callable[[], bool]) -> None:
        """Until `holds()`, tested now and after every wake-up — with no
        await between the test and the sleep, so no wake-up is lost however
        this is called."""
        while not holds():
            self._woken.clear()
            await self._woken.wait()


# --- messages (CONSTRUCT_INTERACTION §3.4)

class Subject(Protocol):
    """What a message is about — an evaluation job, or a construction
    job's run — asked at delivery whether the message still stands."""

    def dropped_for(self, message: Message) -> str | None:
        """Why delivery drops the message, or None while it stands."""
        ...


@dataclass(frozen=True)
class Message:
    """A message: its recipient, its text, whether it interrupts the
    recipient's `check_construct`, and optionally what it is about — an
    evaluation job, or a construction job's run — and the question it
    carries."""
    recipient: Agent
    text: str
    interrupts: bool
    subject: Subject | None = None
    question: Interactive_Question | None = None
    failure: Failure | None = None


@dataclass(frozen=True)
class Failure:
    """What a failure notification carries for its delivery-time merge
    (§3.4), fixed at posting so the merge needs no live job: the class that
    words it, the node it is for, whether the failure started that node's
    construction."""
    job_class: type[Evaluation_Job]
    node_id: str
    automatic: bool


@dataclass
class _Pending:
    """One entry of a construction job's FIFO question queue (§3.4): the
    question and the future its `ask` waits on.  A replacement keeps the
    future and swaps the question, so the waiting `ask` is released by the
    answer to the replacement."""
    question: Interactive_Question
    answered: asyncio.Future[None]


def post(log: Log, message: Message) -> None:
    """Put a message into its recipient's mailbox, and wake the recipient;
    anything may post one.  It is delivered with the recipient's next tool
    result (`deliver`)."""
    message.recipient.mailbox.append(message)
    log.job.message_posted(
        recipient=message.recipient.identity,
        kind="notification" if message.question is None else "question",
        source=repr(message.subject) if message.subject is not None else None,
        interrupts=message.interrupts, text=message.text)
    message.recipient.wake()


def _dropped_for(message: Message) -> str | None:
    """Why delivery would drop the message now, or None while it stands."""
    return message.subject.dropped_for(message) if message.subject is not None else None


def waiting(agent: Agent) -> list[str]:
    """The texts the agent's mailbox would deliver now, oldest first, as
    `deliver` would compose them; they stay there."""
    return _merged_failures([message for message in agent.mailbox if _dropped_for(message) is None])


def deliver(log: Log, agent: Agent) -> list[str]:
    """Take the agent's mailbox: the texts its tool result carries after the
    body's, less each message its subject says no longer stands — a run no
    longer its job's, a question no longer pending — recorded
    `message_dropped` (§3.4).  Called by the tool boundary alone, past its
    cancellation checkpoint (MODULE_STRUCTURE §4.6)."""
    messages, agent.mailbox = agent.mailbox, []
    delivered: list[Message] = []
    for message in messages:
        reason = _dropped_for(message)
        if reason is None:
            delivered.append(message)
            log.job.message_delivered(recipient=agent.identity)
        else:
            log.job.message_dropped(recipient=agent.identity, reason=reason)
    return _merged_failures(delivered)


# --- a job of either kind (CONSTRUCT_INTERACTION §3.5)

@dataclass(frozen=True)
class Threads:
    """So many cores."""
    count: int


@dataclass(frozen=True)
class CPU_Share:
    """So many percent of the cores of the worker the job runs on."""
    percent: float


LONG = math.inf                         # a duration: how long the work takes is not known in advance


@dataclass(frozen=True)
class Load:
    """What a job asks of a worker, for its driver's placement."""
    cpu: Threads | CPU_Share
    duration: float                     # the seconds it is expected to take on a standard machine, or LONG

    @property
    def long(self) -> bool:
        return self.duration == LONG


URGENCY = 10                            # a job's, and
BLOCKING_URGENCY = 20                   # one's that a blocking evaluation waits for


class Job(ABC):
    """A job on a node: its words, what it asks of a worker, and the one
    way of its ML work there and back, `_send`."""

    def __init__(self, node: Node):
        self.node = node
        self.urgency = URGENCY              # the larger is run first
        self._sending: _Sending | None = None       # its work on its way; one at a time
        # recorded as the job starts, for the steps that may happen off the forest
        self._conversation: Conversation | None = None
        self._id = ""

    @classmethod
    @abstractmethod
    def title(cls, plural: bool = False) -> str:
        """The words for the work: `proof construction`."""

    @abstractmethod
    def load(self) -> Load:
        """What the job asks of the worker it runs on; an evaluation job
        always states its seconds.  Asked of every job at each look at the
        queue, so it makes no round trip, and a class that works it out keeps
        it."""

    @property
    def node_id(self) -> str:
        """The node's full id as the forest gives it; once the node has left
        the forest, the id recorded as the job started.  For logs and bugs,
        stable; the sentences the agent reads use `shown_id`."""
        return self.node.current_id() or self._id

    @property
    def shown_id(self) -> str:
        """The node's id in its shortest unambiguous form, for the sentences
        the agent reads (MCP_SPECIFICATION §2.1, PRINT §3); the recorded
        full id once the node has left the forest."""
        node = self.node
        return node.forest().id_of(node) if node.current_id() is not None else self._id

    @property
    def conversation(self) -> Conversation:
        if self._conversation is None:
            raise TAT_InternalError(f"the {self.title()} was never started")
        return self._conversation

    @property
    def _driver(self) -> Job_Driver[Any]:
        driver = self.conversation.driver
        assert driver is not None, "a job runs in a conversation, never in a compile"
        return driver

    @property
    def _log(self) -> _Job:
        return self.conversation.log.job

    # -- where its work is

    @property
    def worker(self) -> Worker | None:
        """The one it is on: from its assignment until its work has ended or
        is given up."""
        return self._sending.worker if self._sending is not None else None

    @property
    def started_at(self) -> float | None:
        """When ML began the work, by `time.monotonic()`; None while it waits
        for a thread there."""
        return self._sending.started_at if self._sending is not None else None

    @property
    def priority(self) -> int:
        """The work's in Isabelle's queue, which a change of the urgency
        reaches no more once the work is there."""
        sending = self._sending
        return sending.priority if sending is not None and sending.priority is not None else self.urgency - URGENCY

    @final
    async def _send(self, name: str, args: Any) -> tuple[list[str], Any]:
        """The work done by ML: the class's callback `name` called with
        `(args, run)` on the worker that the driver chooses, now or once one
        has room; the callback forks the work under `run` (MODULE_STRUCTURE
        §2.4).  Answers what its report brings: the errors, none when the
        work passed, and its product, None when it yielded none.  However
        this ends, the work is given up unless it has ended.  A job sends one
        work at a time."""
        if self._sending is not None:
            raise TAT_InternalError(f"the {self.title()} on `{self.node_id}` sends a second work beside its first")
        sending = self._sending = _Sending(self)
        try:
            worker = self._driver.schedule(self)
            if worker is None:
                sending.kept = True
            else:
                self._driver._assign(self, worker)
            # shielded: the task may be cancelled and an assignment or a report still come before it unwinds
            worker = await asyncio.shield(sending.assigned)
            if self._sending is not sending:            # withdrawn since it was assigned
                raise asyncio.CancelledError
            _reports[sending.id] = sending              # before the work begins, so that no report finds it missing
            await worker._run_job(sending, name, args)
            return await asyncio.shield(sending.reported)
        finally:
            self._withdraw(sending)

    @final
    def _withdraw(self, sending: _Sending | None, ev: Evaluation | None = None) -> None:
        """Give `sending` up, in one synchronous step; nothing once it has
        ended.  Whoever waits for it is cancelled, and so is its work, where
        it was sent: by the one cancel of the walk or the edit `ev`, else by
        a task at once.  On the ending's path no hook is called and nothing
        is sent: the end of TAT's call cancels every work."""
        if sending is None or self._sending is not sending:
            return
        self._sending = None
        _reports.pop(sending.id, None)
        sending.assigned.cancel()
        sending.reported.cancel()
        if self.conversation.ending.entered:
            return
        if sending.kept:
            self._driver.on_job_withdrawn(self)
        elif sending.worker is not None:                # None too once its report has come
            cancel = sending.worker, sending.id
            sending.leave()
            if sending.priority is None:                # not sent yet
                return
            if ev is not None:
                ev.withdrawn.append(cancel)
            else:
                self._driver._spawn(cancel_works([cancel]))


class Reported(Protocol):
    """What the report of a work needs, by its run id in the table: the
    conversation it was made in — a report arrives on a pooled connection,
    which belongs to no conversation —, the moment the work began, and the
    body that takes the work's errors, none when it passed, and its product,
    None when it yielded none."""
    id: int
    conversation: Conversation
    started_at: float | None

    def _report(self, errors: list[str], product: Any) -> None: ...


# The process's: a run id is unique across the conversations a process hosts,
# and what waits for a report is in the table from just before its work is sent
# until its report arrives or it is given up.
_ids = itertools.count(1)
_reports: dict[int, Reported] = {}


class _Sending:
    """One work of a job's on its way: kept by the driver until a worker has
    room, then on that worker until its report comes, unless it is
    withdrawn."""

    def __init__(self, job: Job):
        loop = asyncio.get_running_loop()
        self.job = job
        self.conversation = job.conversation
        self.id = next(_ids)                            # the run id
        self.since = time.monotonic()
        self.kept = False                               # by the driver, to be assigned later
        self.assigned: asyncio.Future[Worker] = loop.create_future()
        self.worker: Worker | None = None               # the one it is on
        self.priority: int | None = None                # in Isabelle's queue, once it is sent
        self.started_at: float | None = None
        self.reported: asyncio.Future[tuple[list[str], Any]] = loop.create_future()

    def leave(self) -> None:
        """The job leaves its worker, and the driver hears of it."""
        worker, self.worker = self.worker, None
        assert worker is not None
        del worker._jobs[self.job]
        self.job._driver.on_job_left_worker(self.job, worker)

    def _report(self, errors: list[str], product: Any) -> None:
        self.reported.set_result((errors, product))
        self.leave()


async def cancel_works(withdrawn: Iterable[tuple[Worker, int]]) -> None:
    """Cancel the works of sendings given up, each by its worker and its run
    id, in one round trip for each worker."""
    ids: dict[Worker, list[int]] = {}
    for worker, id in withdrawn:
        ids.setdefault(worker, []).append(id)
    for worker, of_worker in ids.items():
        await worker._cancel_jobs(of_worker)


@isabelle_remote_procedure("job_started")
async def job_started(id: int, connection: Connection) -> None:
    """The ML side's report that a work has begun, answered at once.  An id
    the table does not hold is nobody's."""
    waiting = _reports.get(id)
    if waiting is not None and waiting.started_at is None:      # a report may come twice
        waiting.started_at = time.monotonic()


@isabelle_remote_procedure("job_finished")
async def job_finished(arg: tuple[int, list[Any]], connection: Connection) -> None:
    """The ML side's report that a work ended, answered at once: the run id
    and the outcome — `["ok"]`, `["ok", <product>]`, `["messages", [...]]` or
    `["bug", <message>]`.  The body is synchronous and takes no lock.  A
    `Bug`, and whatever the body raises, ends the conversation of the work.
    A report for an id the table does not hold is nobody's, and a
    conversation that has ended hears none."""
    id, outcome = arg
    waiting = _reports.pop(id, None)
    if waiting is None or waiting.conversation.ending.entered:
        return
    try:
        match outcome:
            case ["ok"]:
                waiting._report([], None)
            case ["ok", product]:
                waiting._report([], product)
            case ["messages", [*messages]]:
                waiting._report([str(message) for message in messages], None)
            case ["bug", str(message)]:
                raise TAT_InternalError(message)
            case _:
                raise TAT_InternalError(f"job_finished was told {outcome!r} of work {id}")
    except Exception as bug:
        waiting.conversation.ending.end(bug)


# --- construction jobs (CONSTRUCT_INTERACTION §3.1, §3.2)

class Not_Started:
    """The job never ran, or its last run was cancelled; `NOT_STARTED` is
    its one value."""

    def __repr__(self) -> str:
        return "NOT_STARTED"


class Running:
    """The work is in flight — a construction job's run is the job's, an
    evaluation job's report has not come; `RUNNING` is its one value."""

    def __repr__(self) -> str:
        return "RUNNING"


@dataclass(frozen=True)
class Succeeded:
    """The run's product, the class's: a MessagePack-representable value
    (§3.1)."""
    product: Any


@dataclass(frozen=True)
class Failed:
    message: str
    kind: str | None = None     # the class's own classification of the failure, opaque to the framework (§3.1)


NOT_STARTED = Not_Started()
RUNNING = Running()
Outcome = Not_Started | Running | Succeeded | Failed
Settled = Succeeded | Failed             # what a run returns

Cancel_Reason = Literal["NODE_DELETED", "NODE_AMENDED", "CONTEXT_CHANGED"]


def failed_image(failure: Failed) -> list[Any]:
    """The `FAILED` row of the store's `job` and `check` rows (ARCHITECTURE
    §4.1): the tag, the message and the kind, nil when none."""
    return ["FAILED", failure.message, failure.kind]


def failed_of_image(row: Any) -> Failed | None:
    """The failure a `FAILED` row holds — a row of two elements, written
    before the kind, holds none —; None for a row of no known shape."""
    match row:
        case ["FAILED", str(message)]:
            return Failed(message)
        case ["FAILED", str(message), str() | None as kind]:
            return Failed(message, kind)
        case _:
            return None


def job_image(outcome: Outcome) -> list[Any]:
    """The store's `job` row (§3.1; ARCHITECTURE §4.1): a tag and, after
    it, the product, or the failure's message and kind.  `RUNNING` is
    written as `NOT_STARTED`, so a loaded forest holds no run."""
    match outcome:
        case Succeeded(product):
            return ["SUCCEEDED", product]
        case Failed():
            return failed_image(outcome)
        case _:
            return ["NOT_STARTED"]


def job_of_image(row: Any) -> Outcome | None:
    """The outcome a `job` row holds; None for a row of no known shape."""
    match row:
        case ["NOT_STARTED"]:
            return NOT_STARTED
        case ["SUCCEEDED", product]:
            return Succeeded(product)
        case ["FAILED", *_]:
            return failed_of_image(row)
        case _:
            return None


class Interactive_Question(ABC):
    """A question a construction job's run asks its owner (§3.4),
    subclassed by the job class: `text` is what the owner reads; `schema`
    an object schema for the answer, within the tool schemas' grammar
    (MODULE_STRUCTURE §4.4), validated in `ask` and substituted for the
    `answer` tool's `answer` property at answer time."""
    text: str
    schema: JSON_Schema

    @abstractmethod
    def receive(self, answer: Any) -> Answered | Interactive_Question:
        """Judge a shape-valid answer.  `Answered(response)` accepts it —
        keep what the job needs on `self`; `response` is the `answer`
        tool's text, None for the framework's default.  A question
        returned is asked instead: it replaces this one as the pending
        question and is delivered in the same tool result.  `BadAnswer`
        raised refuses it: this question stays pending."""


@dataclass(frozen=True)
class Answered:
    response: str | None = None


def on_each(ids: list[str], preposition: str = "on") -> str:
    """`on \\`A\\``; `on \\`A\\` and on \\`B\\``; `on \\`A\\`, on \\`B\\` and on
    \\`C\\`` (§5) — with the class's preposition, `of` for a proof."""
    return series([f"{preposition} `{id}`" for id in ids], "and")


def listed(ids: list[str], sentence: Callable[[str], str], header: str, preposition: str = "on") -> str:
    """§5's forms for the nodes `ids` name: up to three in one sentence —
    `sentence` given `on_each`'s phrase — more as `header` over one full
    id per line."""
    if len(ids) <= 3:
        return sentence(on_each(ids, preposition))
    return header + "\n" + "\n".join(f"  - {id}" for id in ids)


def phrased(cls: type[Job], ids: list[str], opening: str, tail: str, plural_tail: str | None = None) -> str:
    """§5's two forms for the nodes `ids` name under the job class `cls`:
    `{opening} {title} {on}{tail}.` for up to three, `{opening} following
    {plural title}{plural_tail}:` over one id per line for more — the
    opening with its article (`Started the`, `The`), `plural_tail` the
    tail's plural when it has one."""
    return listed(ids, lambda on: f"{opening} {cls.title()} {on}{tail}.",
                  f"{opening} following {cls.title(plural=True)}{tail if plural_tail is None else plural_tail}:")


def with_message(header: str, message: str) -> str:
    """A header over a message on the lines below, two spaces deeper (§6;
    PRINT.md §3) — a notification, a failure block, a status's message
    block, `description:`: the header ends in a colon, which a
    period replaces when the message is empty; the message's trailing line
    breaks dropped, its lines cut at each line break."""
    if not message:
        return header[:-1] + "."
    return header + "\n" + "\n".join("  " + line for line in message.rstrip("\n").split("\n"))


class _Run:
    """One run of a construction job — the subject of the run's messages
    (§3.4): a message stands unless the run was cancelled, so is no
    longer its job's, or its question, if it carries one, is no longer
    the job's pending question.  `attach` is an evaluation job attached
    from inside the run, applied at its settlement and gone with it
    (§3.3)."""

    def __init__(self, job: Construction_Job):
        self.job = job
        self.task: asyncio.Task[None] | None = None
        self.cancelled = False
        self.attach: Evaluation_Job | None = None

    def dropped_for(self, message: Message) -> str | None:
        if self.cancelled:
            return "the run is no longer its job's"
        if message.question is not None and self.job.pending_question is not message.question:
            return "the question is no longer its job's pending question"
        return None

    def __repr__(self) -> str:
        return f"run of the {self.job.title()} on `{self.job.node_id}`"


# The run whose code is running: set by the wrapper, inherited by the tasks
# the run spawns, None outside every run (§3.3's "from inside a run").
_run_here: ContextVar[_Run | None] = ContextVar("tat_run", default=None)


def current_run() -> _Run | None:
    return _run_here.get()


class Construction_Job(Job):
    """The job `construct` starts on a node (CONSTRUCT_INTERACTION §3.2),
    built with the node by the framework (`cls(node)`).  A class gives
    the work, `_run`, its words, its load and `_check`; the framework owns the
    outcome, the run and its question.  A run is the job's from `start`
    until it settles or is cancelled; every legitimate cancellation
    detaches it first, so a run that is no longer the job's is one
    somebody cancelled."""

    compulsory: ClassVar[bool] = True       # the forest is not complete without the job

    def __init__(self, node: Node):
        super().__init__(node)
        self.outcome: Outcome = NOT_STARTED
        self.auto_construct = False          # written by `edit`, `construct` and `cancel_construct` (§3.2)
        self.owner: Agent | None = None      # the agent whose `start` the last run was
        self._questions: list[_Pending] = []  # the FIFO question queue (§3.4); only the front is delivered/answerable
        self._current: _Run | None = None    # the job's run; None when none is
        self._runs: set[asyncio.Task[None]] = set()     # every run's task not yet unwound

    @property
    def pending_question(self) -> Interactive_Question | None:
        """The front of the FIFO question queue — the one question the agent
        sees and `answer` answers — or None when the queue is empty; the job
        is `waiting` exactly when it is not None (§3.4, §5)."""
        return self._questions[0].question if self._questions else None

    # --- the class's (§3.2)

    @abstractmethod
    def failure_header(self, failure: Failed) -> str | None:
        """The header of the job's failure block (§6), printed while the
        outcome is `FAILED`; None prints nothing.  Asked of the job, so
        that a class may name what its node owes."""

    @abstractmethod
    async def _run(self) -> Settled:
        """The work; returns the outcome.  A cancellation propagates out of
        it: its `try/finally` is its cleanup, which never starts a round
        trip on the ending's path (MODULE_STRUCTURE §4.3)."""

    def _check(self) -> bool:
        """The class's own condition for a start: whether the job can be
        started on the node as it stands.  True by default."""
        return True

    # --- the wording, composed from `title` unless the class says otherwise

    @classmethod
    def starting_notice(cls, ids: list[str]) -> str:
        return phrased(cls, ids, "Started the", "; call `check_construct` before you exit")

    @classmethod
    def cancelling_notice(cls, ids: list[str]) -> str:
        return phrased(cls, ids, "Cancelled the", "")

    @final
    @classmethod
    def automatic_notice(cls, ids: list[str]) -> str:
        """The framework's line for the constructions an evaluation started
        automatically (§5): `construct`'s forms opened with `Automatically
        started`."""
        return phrased(cls, ids, "Automatically started the", "; call `check_construct` before you exit")

    @final
    @classmethod
    def construct_line(cls) -> str:
        """The framework's line telling the agent to call `construct`, the
        first time the agent sees it for the node's class (PRINT.md §2)."""
        return f"Call the `construct` tool to run the {cls.title()}."

    @classmethod
    def short_construct_line(cls) -> str:
        """The same line after that; the full one unless the class gives a
        shorter form."""
        return cls.construct_line()

    def answered_notice(self) -> str:
        return f"Answered the {self.title()} on `{self.shown_id}`; call `check_construct` before you exit."

    def owned_by_another_refusal(self) -> str:
        return f"The {self.title()} on `{self.shown_id}` belongs to another agent."

    def finished_notification(self, outcome: Settled) -> str:
        head = f"The {self.title()} on `{self.shown_id}`"
        if isinstance(outcome, Succeeded):
            return head + " succeeded."
        return with_message(head + " failed:", outcome.message)

    def cancelled_notification(self, reason: Cancel_Reason) -> str:
        why = {"NODE_DELETED": "the node was deleted.", "NODE_AMENDED": "the node was amended.",
               "CONTEXT_CHANGED": "its context changed."}[reason]
        return f"The {self.title()} on `{self.shown_id}` was cancelled: {why}"

    # --- the framework's

    @final
    def can_start(self) -> bool:
        """Not `RUNNING`, the node's `job_operation_status()` `ready` — no
        class reads a slot the walk has not filled — and `_check()` (§3.2)."""
        return self.outcome is not RUNNING and self.node._job_operation_ready() and self._check()

    @final
    def start(self, owner: Agent) -> None:
        """Called only when `can_start()` (§3.2), synchronous: the owner
        recorded, `RUNNING`, the node stored in a transaction of its own,
        the run spawned through the ending (§9); the owner is woken, its
        jobs having changed."""
        if not self.can_start():
            raise TAT_InternalError(f"the {self.title()} on `{self.node_id}` cannot be started now")
        forest = self.node.forest()
        self._conversation, self._id = forest.conversation, forest.full_id(self.node)
        self.owner = owner
        self.node.drop_evaluation_job("construction_start")
        self.node._clear_check()
        self.outcome = RUNNING
        self._store()
        self._log.construction_started(node=self.node_id, owner=owner.identity)
        earlier = [task for task in self._runs if not task.done()]
        run = self._current = _Run(self)
        run.task = self.conversation.ending.spawn(self._running(run, owner, earlier))
        self._runs.add(run.task)
        run.task.add_done_callback(self._runs.discard)
        owner.wake()

    @final
    async def forked(self, name: str, args: Any) -> tuple[list[str], Any]:
        """For a `_run` whose work is ML's (§3.2): the work sent (`_send`), from
        whichever task of the run calls; it is given up with the run.  A run
        sends one work at a time."""
        if self._current is None or current_run() is not self._current:
            raise TAT_InternalError(f"the {self.title()} on `{self.node_id}` sends a work from no run of its")
        return await self._send(name, args)

    async def _running(self, run: _Run, owner: Agent, earlier: list[asyncio.Task[None]]) -> None:
        """The wrapper around `_run` (§3.2), in order: the log's agent is the
        owner, and the run is the one `current_run` names here and in every
        task it spawns; every earlier run of the job is waited for to
        unwind; the work; then one question — is the run still the job's?  A
        run that is settles itself; one that is not was cancelled, and
        nothing is done.
        Anything raised while the run is the job's — a cancellation it
        brought on itself included — is a bug and enters the ending; so is
        a cleanup that raised after a cancellation."""
        try:
            current_agent.set(owner.identity)
            _run_here.set(run)
            if earlier:
                await asyncio.wait(earlier)
            result = await self._run()
            if self._current is run:
                self._settle(run, result)
        except asyncio.CancelledError:
            if self._current is run:
                self._bug(TAT_InternalError(f"the run of the {self.title()} on `{self.node_id}` cancelled itself"))
            raise
        except Exception as bug:
            self._bug(bug)

    @final
    def _settle(self, run: _Run, outcome: Settled) -> None:
        """A run that ended on its own, in one synchronous stretch under no
        lock (§3.2): the outcome recorded, the pending question withdrawn,
        an attach made from inside the run applied (§3.3), the node stored
        once, `finished_notification` posted to the owner, who wakes."""
        if not isinstance(outcome, (Succeeded, Failed)):
            raise TAT_InternalError(f"{type(self).__name__}._run returned {outcome!r}, which is no outcome")
        self.outcome = outcome
        self._current = None
        self._drain()
        if run.attach is not None:
            self.node._attach_now(run.attach)
        self._store()
        failure = outcome if isinstance(outcome, Failed) else None
        self._log.construction_settled(node=self.node_id, outcome=job_image(outcome)[0],
                                       message=failure.message if failure else None,
                                       kind=failure.kind if failure else None)
        post(self.conversation.log, Message(self._owned_by(), self.finished_notification(outcome), interrupts=True))

    @final
    def cancel(self, reason: Cancel_Reason | None, ev: Evaluation | None = None) -> None:
        """Synchronous (§3.2): the run detached, its pending question
        withdrawn, `NOT_STARTED`, the work it has sent given up (§3.5) — its
        cancel the one of `ev`, the walk or the edit that cancels the job —,
        the task cancelled.  `reason` says why
        the framework cancels — the owner is then told, even when the
        owner deleted or amended the node itself; `cancel_construct` and
        the ending pass None, and nothing is told.  Writes nothing: the
        image it leaves is the one stored.  Nothing to cancel when no run
        is the job's."""
        if self.outcome is not RUNNING:
            return
        run, self._current = self._current, None
        self._drain()
        self.outcome = NOT_STARTED
        if run is not None:                      # its attach goes with it (§3.3)
            run.cancelled = True
            self._withdraw(self._sending, ev)       # whichever task of the run waits for it
            if run.task is not None:
                run.task.cancel()
        self._log.construction_cancelled(node=self.node_id, reason=reason)
        owner = self._owned_by()
        if reason is not None:
            post(self.conversation.log, Message(owner, self.cancelled_notification(reason), interrupts=True))
        else:
            owner.wake()

    @final
    async def ask(self, question: Interactive_Question) -> None:
        """For `_run` (§3.4): the question's schema validated — a failure is
        a bug in `_run` — enqueued on the job's FIFO question queue, and the
        run suspended until some `receive` accepts an answer to it.  Only
        the front question is posted to the owner and answerable; one
        enqueued behind others (a run asking from several branches at once)
        is posted when it reaches the front.  A cancellation while it waits
        withdraws this question alone.  A run asks only while it is the
        job's: an `ask` otherwise is a bug of `_run`."""
        run = current_run()
        if run is None or run is not self._current:
            raise TAT_InternalError(f"the {self.title()} on `{self.node_id}` asks a question from no run of its")
        self._validate_question(question)
        slot = _Pending(question, asyncio.get_running_loop().create_future())
        self._questions.append(slot)
        if self._questions[0] is slot:               # it is the front: deliver it now
            self._post(question, run)
        try:
            await slot.answered
        finally:
            if slot in self._questions:              # not answered: a cancellation withdraws this slot alone
                was_front = self._questions[0] is slot
                self._questions.remove(slot)
                self._log.question_withdrawn(node=self.node_id)
                if not slot.answered.done():
                    slot.answered.cancel()
                if was_front and self._questions:    # the next question becomes the visible one
                    self._post(self._questions[0].question, run)

    @final
    def receive_answer(self, value: Any) -> str | None:
        """The `answer` tool's judgement of a shape-valid answer to the
        FRONT question (§3.4, §5): `receive` accepts it — the front popped,
        its `ask` released, the next question delivered, the result the
        response or `answered_notice` — refuses it with `BadAnswer`, which
        propagates and leaves the front, or asks instead — the front's
        question replaced, its `ask` still waiting on the same future, and
        reposted, the result None."""
        if not self._questions:
            raise TAT_InternalError(f"the {self.title()} on `{self.node_id}` has no pending question to answer")
        slot = self._questions[0]
        try:
            judged = slot.question.receive(value)
        except BadAnswer:
            self._log.question_answered(node=self.node_id, outcome="refused")
            raise
        if isinstance(judged, Answered):
            self._questions.pop(0)
            if not slot.answered.done():
                slot.answered.set_result(None)
            self._log.question_answered(node=self.node_id, outcome="accepted")
            if self._questions:                      # the next question becomes the visible one
                assert self._current is not None
                self._post(self._questions[0].question, self._current)
            return judged.response if judged.response is not None else self.answered_notice()
        if isinstance(judged, Interactive_Question):
            if judged is slot.question:
                raise TAT_InternalError(f"{type(slot.question).__name__}.receive returned the pending question itself")
            self._log.question_answered(node=self.node_id, outcome="replaced")
            assert self._current is not None             # a pending question has a run
            slot.question = judged                   # the same slot and future: the waiting `ask` still waits
            self._post(judged, self._current)
            return None
        raise TAT_InternalError(f"{type(slot.question).__name__}.receive returned {judged!r}")

    @final
    def repeat_question(self) -> None:
        """The front question posted to the owner again when the mailbox no
        longer holds it — one entry per job at most (§5)."""
        if not self._questions:
            return
        assert self._current is not None             # a pending question has a run
        front = self._questions[0].question
        if not any(m.question is front for m in self._owned_by().mailbox):
            self._post(front, self._current)

    @final
    def question_message(self, question: Interactive_Question) -> str:
        """The delivered form of a question (§3.4)."""
        from .plugin import as_shown                  # plugin imports model, which imports this module
        return (f"The {self.title()} on `{self.shown_id}` asks:\n{question.text}\n"
                f"Answer with the `answer` tool, node_id `{self.shown_id}`; the answer must follow the JSON schema:\n"
                + json.dumps(as_shown(question.schema), indent=2))

    @final
    def _validate_question(self, question: Interactive_Question) -> None:
        """A question's schema validated at enqueue (`ask`): a failure is a
        bug in `_run`, raised where it is asked, not when it reaches the
        front."""
        from .plugin import validate_call_schema      # plugin imports model, which imports this module
        where = f"the question of the {self.title()} on `{self.node_id}`"
        validate_call_schema(question.schema, where)
        if "$defs" in question.schema:                # it stands in for `answer`'s property, which has none
            raise TAT_InternalError(f"{where}: the schema carries `$defs`")

    def _post(self, question: Interactive_Question, run: _Run) -> None:
        post(self.conversation.log, Message(self._owned_by(), self.question_message(question),
                                            interrupts=True, subject=run, question=question))

    @final
    def _drain(self) -> None:
        """Every pending question withdrawn (§3.4), at a cancel or a
        settlement: the queue emptied and each `ask` waiting on a slot
        cancelled, so every asking branch ends; `question_withdrawn` per
        slot; nothing when the queue is empty.  No mailbox is touched:
        delivery drops a question no longer the front."""
        slots, self._questions = self._questions, []
        for slot in slots:
            self._log.question_withdrawn(node=self.node_id)
            if not slot.answered.done():
                slot.answered.cancel()

    @final
    def _carry_from(self, old: Construction_Job) -> None:
        """An amend's commit copying the replaced node's job image (§3.1):
        the old outcome, `RUNNING` read as `NOT_STARTED`."""
        self.outcome = old.outcome if isinstance(old.outcome, (Succeeded, Failed)) else NOT_STARTED

    @final
    def _store(self) -> None:
        self.node._store_alone()

    @final
    def _bug(self, bug: BaseException) -> None:
        self.conversation.ending.end(bug)

    def _owned_by(self) -> Agent:
        if self.owner is None:
            raise TAT_InternalError(f"the {self.title()} on `{self.node_id}` has no owner")
        return self.owner


# --- evaluation jobs (CONSTRUCT_INTERACTION §3.3)

class Passed:
    """The check passed; `PASSED` is its one value."""

    def __repr__(self) -> str:
        return "PASSED"


PASSED = Passed()
Check_Outcome = Running | Passed | Failed
Stored_Check = Passed | Failed            # what the node keeps of a settled check (the `check` row)

Dropped_By = Literal["status_write", "delete", "amend", "construction_start", "attached", "ending"]


def check_image(outcome: Stored_Check) -> list[Any]:
    """The store's `check` row (ARCHITECTURE §4.1): a tag and, for a
    failure, its message and kind; a node without a stored check has no
    row."""
    return failed_image(outcome) if isinstance(outcome, Failed) else ["PASSED"]


def check_of_image(row: Any) -> Stored_Check | None:
    """The stored check a `check` row holds; None for a row of no known
    shape."""
    match row:
        case ["PASSED"]:
            return PASSED
        case ["FAILED", *_]:
            return failed_of_image(row)
        case _:
            return None


class Evaluation_Job(Job):
    """The job an evaluation starts on a node it passes (CONSTRUCT_INTERACTION
    §3.3): the class builds it, says what its work is, `work_call`, and
    writes `outcome`; the framework attaches it, starts it, reads the
    outcome and drops it."""

    def __init__(self, node: Node, starter: Agent | None):
        super().__init__(node)
        self.starter = starter                   # None when never started
        self.outcome: Check_Outcome = RUNNING
        self._ended = asyncio.Event()            # settled by its report, or dropped
        self.started_construction = False        # its failure started the node's construction (§3.3)
        forest = node.forest()
        self._conversation, self._id = forest.conversation, forest.full_id(node)
        self._task: asyncio.Task[None] | None = None

    @property
    def ended(self) -> bool:
        """Settled by its report, or dropped (§3.3)."""
        return self._ended.is_set()

    @final
    def mark_ended(self) -> None:
        self._ended.set()

    @final
    async def wait_ended(self) -> None:
        """Until the job has ended — `blocking`'s wait (§5)."""
        await self._ended.wait()

    @classmethod
    def make(cls, node: Node, starter: Agent | None) -> Self:
        """Builds the instance and begins nothing; a class whose constructor
        takes more overrides it."""
        return cls(node, starter)

    @abstractmethod
    def work_call(self) -> tuple[str, Any]:
        """The class's ML callback that forks the work, and its arguments;
        asked once, as the job starts, and makes no round trip.  The slots it
        names are the node's input and slots of the node's own, whose names
        never change."""

    @final
    def _start(self) -> None:
        """The work sent, in a task of the job's, which takes its report."""
        call = self.work_call()

        async def working() -> None:
            errors, product = await self._send(*call)
            current_agent.set(None)                     # the report belongs to no agent and no call (LOGGING.md §2)
            current_call.set(None)
            self._report(errors, product)
        self._task = self._driver._spawn(working())

    @final
    def _stop(self, ev: Evaluation | None) -> None:
        """The work of a job dropped before its report given up (§3.5), its
        cancel the one of `ev`, the walk or the edit that drops the job."""
        self._withdraw(self._sending, ev)
        if self._task is not None:
            self._task.cancel()

    def _finished(self, errors: list[str]) -> None:
        """The ML report, synchronously, under no lock: `PASSED` on no
        errors, else `FAILED` with the errors joined by newlines."""
        self.outcome = PASSED if not errors else Failed("\n".join(errors))

    @classmethod
    @abstractmethod
    def failure_header(cls, failure: Failed) -> str | None:
        """The header of the check's failure block (§6), printed from a
        `FAILED` check's outcome whether or not a job is on the node; None
        prints nothing."""

    @classmethod
    @abstractmethod
    def failure_notification(cls, ids: list[str], automatic: bool) -> str:
        """The sentence its failure sends (§3.4) for these nodes, in §5's
        forms; `automatic` says that the failure started their
        construction."""

    @final
    def _report(self, errors: list[str], product: Any) -> None:
        """The report's body, run only for a job still on its node, since a
        drop gives the work up (§3.3): `_finished`, the
        outcome stored as the node's check in a transaction of its own,
        `evaluation_reported`, a failure posted to the starter — not
        interrupting, merged at delivery with the class's others; carrying
        no job when the failure starts the node's construction under
        automatic construction (§3.4), which the body then does, the
        starter its owner — the job ended and the starter woken.  An
        outcome left `RUNNING` is a bug, as is a work that yielded a
        product: an evaluation's yields none."""
        if product is not None:
            raise TAT_InternalError(f"the work of {self!r} yielded a product")
        log = self.conversation.log.job
        self._finished(errors)
        outcome = self.outcome
        if not isinstance(outcome, (Passed, Failed)):
            raise TAT_InternalError(f"{type(self).__name__}._finished left the job RUNNING")
        self.node._store_check(outcome)
        log.evaluation_reported(node=self.node_id, outcome=check_image(outcome)[0], failure=errors or None)
        construction = None
        if isinstance(outcome, Failed) and self.starter is not None:
            job = self.node.job()
            if job is not None and job.auto_construct and job.can_start():
                construction, self.started_construction = job, True
            # the text is the one-node sentence, for the log; delivery
            # composes the merged sentence from `failure` (§3.4)
            post(self.conversation.log, Message(
                self.starter, self.failure_notification([self.shown_id], self.started_construction),
                interrupts=False, subject=None if self.started_construction else self,
                failure=Failure(type(self), self.shown_id, self.started_construction)))
            if construction is not None:
                construction.start(self.starter)          # drops this job from its node
        self.mark_ended()
        if self.starter is not None:
            self.starter.wake()

    @final
    def dropped_for(self, message: Message) -> str | None:
        return None if self.node.evaluation_job() is self else "the evaluation job is no longer on its node"

    def __repr__(self) -> str:
        return f"{self.title()} on `{self.node_id}`"


def _merged_failures(messages: list[Message]) -> list[str]:
    """The texts of delivered messages, the failures of one evaluation job
    class merged into one sentence for the nodes whose construction the
    failure started and one for the others (§3.4), each where its first
    message stood."""
    texts: list[str] = []
    groups: dict[tuple[type, bool], tuple[int, list[str]]] = {}
    for message in messages:
        failure = message.failure
        if failure is None:
            texts.append(message.text)
            continue
        key = (failure.job_class, failure.automatic)
        if key in groups:
            groups[key][1].append(failure.node_id)
        else:
            groups[key] = (len(texts), [failure.node_id])
            texts.append("")
    for (cls, automatic), (at, ids) in groups.items():
        texts[at] = cls.failure_notification(ids, automatic)
    return texts


# --- what stands for an agent (CONSTRUCT_INTERACTION §4, §5, §7)

@dataclass(frozen=True)
class Standing:
    """An agent's jobs and messages at one moment, read off the forest and
    the mailbox: the construction jobs it owns that wait for its answer
    and that run, the evaluation jobs it started that run, and the
    mailbox's messages that stand.  `check_construct` judges its return
    on it, and the stop rule its answer (§5, §7)."""
    waiting: list[Construction_Job]
    running: list[Construction_Job]
    checks: list[Evaluation_Job]
    messages: list[Message]

    def nothing(self) -> bool:
        """`check_construct` would answer `No job is running.` and deliver
        no message: the stop is allowed (§7)."""
        return not (self.jobs or self.messages)

    @property
    def jobs(self) -> list[Job]:
        return [*self.waiting, *self.running, *self.checks]

    def facts(self) -> dict[str, Any]:
        """The `stop_judged` record's `stands` (LOGGING.md §4)."""
        return {"waiting": [job.node_id for job in self.waiting], "running": [job.node_id for job in self.running],
                "checks": [job.node_id for job in self.checks], "messages": len(self.messages)}


def standings(forest: Forest | None, agents: Iterable[Agent]) -> dict[Agent, Standing]:
    """What stands for each of `agents`, in one pass over the forest (§4) —
    none before the forest is built: a job is an agent's by its owner, a
    check by its starter."""
    waiting: dict[Agent, list[Construction_Job]] = {agent: [] for agent in agents}
    running: dict[Agent, list[Construction_Job]] = {agent: [] for agent in waiting}
    checks: dict[Agent, list[Evaluation_Job]] = {agent: [] for agent in waiting}
    for node in forest._tree_order() if forest is not None else []:
        job = node.job()
        if job is not None and job.outcome is RUNNING and job.owner in waiting:
            (waiting if job.pending_question is not None else running)[job.owner].append(job)
        check = node.evaluation_job()
        if check is not None and check.outcome is RUNNING and check.starter in checks:
            checks[check.starter].append(check)
    return {agent: Standing(waiting[agent], running[agent], checks[agent],
                            [m for m in agent.mailbox if _dropped_for(m) is None]) for agent in waiting}


def standing(forest: Forest | None, agent: Agent) -> Standing:
    return standings(forest, [agent])[agent]


def by_title(jobs: Sequence[Job]) -> list[tuple[str, type[Job], list[str]]]:
    """The jobs grouped by title, alphabetical: each group's title, the
    class of its first job — which words the group — and its nodes' ids."""
    groups: dict[str, tuple[type[Job], list[str]]] = {}
    for job in jobs:
        groups.setdefault(type(job).title(), (type(job), []))[1].append(job.shown_id)
    return [(title, *groups[title]) for title in sorted(groups)]


def state_lines(stands: Standing) -> list[str]:
    """`check_construct`'s state lines (§5): the caller's jobs by title and
    situation — construction titles first, each one's waiting then running,
    then evaluation titles — up to three nodes as one sentence, more as a
    header over one id per line, each in its shortest form."""
    lines: list[str] = []
    waiting = {title: (cls, ids) for title, cls, ids in by_title(stands.waiting)}
    running = {title: (cls, ids) for title, cls, ids in by_title(stands.running)}
    for title in sorted(waiting | running):
        if title in waiting:
            lines.append(phrased(*waiting[title], "The", " is waiting for your answer", " are waiting for your answer"))
        if title in running:
            lines.append(phrased(*running[title], "The", " is still running", " are still running"))
    for _, cls, ids in by_title(stands.checks):
        lines.append(phrased(cls, ids, "The", " is still running", " are still running"))
    return lines


BLOCKED = "The `TAT` server blocked your exit:"  # the stop reason's opening line (§7)


def running_titles(stands: Standing) -> str:
    """The titles of the running jobs in their own numbers — construction
    titles first, then evaluation titles, alphabetical within, the same
    title merged — joined with commas and `and` (§7)."""
    def words(jobs: Sequence[Job]) -> list[str]:
        return [cls.title(plural=len(ids) > 1) for _, cls, ids in by_title(jobs)]
    return series(words(stands.running) + words(stands.checks), "and")


def blocked_reason(stands: Standing) -> str | None:
    """The stop hook's reason when the stop is blocked (§7): the opening
    line, the state lines, and one instruction composed from what stands;
    None when the stop is allowed."""
    if stands.nothing():
        return None
    questions = len(stands.waiting)
    the_question = "the questions" if questions > 1 else "the question"
    it = "them" if questions > 1 else "it"
    running = stands.running or stands.checks
    if questions and running:
        instruction = (f"Call `check_construct` to see {the_question} and to wait for the running "
                       f"{running_titles(stands)}; answer {it} before you exit.")
    elif questions:
        instruction = f"Call `check_construct` to see {the_question}; answer {it} before you exit."
    elif running:
        instruction = f"Call `check_construct` to wait for the running {running_titles(stands)} before you exit."
    else:
        instruction = "Call `check_construct` to read your messages before you exit."
    return "\n".join([BLOCKED, *state_lines(stands), instruction])


# --- what a node still owes (ARCHITECTURE §3.2; CONSTRUCT_INTERACTION §3.1)

class Unfinished(ABC):
    """What `_unfinished()` answers when a node owes something — the
    construction, the check, or a check not yet run; `title` the words the
    summary of CONSTRUCT_INTERACTION §6 groups by."""

    @abstractmethod
    def title(self, plural: bool = False) -> str: ...


@dataclass(frozen=True)
class Unfinished_Construction(Unfinished):
    """The construction job's outcome is not `SUCCEEDED`."""
    job: Construction_Job

    def title(self, plural: bool = False) -> str:
        return self.job.title(plural)


@dataclass(frozen=True)
class Unfinished_Check(Unfinished):
    """The check's outcome is `RUNNING` or `FAILED`."""
    outcome: Running | Failed
    job_class: type[Evaluation_Job]

    def title(self, plural: bool = False) -> str:
        return self.job_class.title(plural)


@dataclass(frozen=True)
class Unchecked(Unfinished):
    """The construction succeeded and no check has an outcome."""
    job_class: type[Evaluation_Job]

    def title(self, plural: bool = False) -> str:
        return self.job_class.title(plural)
