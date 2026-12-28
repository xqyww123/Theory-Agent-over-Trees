"""The jobs' wire, through the harness (MODULE_STRUCTURE §2.4,
§2.6; CONSTRUCT_INTERACTION §3.5; LOGGING.md §4, `isabelle`): the test
plugin's `TAT_test.fork_job` forks a work that passes, fails, raises a
`Bug` or waits; a stand-in job in the process's table takes the reports
`job_started` and `job_finished` bring, each sent until it is answered;
`TAT.job_cancel` and `TAT.reset` cancel the futures; a library theory loads
from source beside a running work.
Run: python -m pytest test/test_fork_job.py
"""

import asyncio
from types import SimpleNamespace

import pytest

import stand_ins
from harness import until
from Isabelle_RPC_Host import isabelle_remote_procedure
from isabelle_theory_agent import edit, isabelle_driver, jobs, model as M
from isabelle_theory_agent.exceptions import TAT_InternalError
from isabelle_theory_agent.isabelle_driver import call
from test_conversation import BREAKDOWN, Probes, errors, unreliable


class Recorded_Ending:
    """In place of a conversation's ending object: what a report ends the
    conversation with is kept here, and the harness's conversation, which
    the run's later cases need, goes on."""

    def __init__(self):
        self.ended_by: BaseException | None = None
        self.ended = asyncio.Event()

    @property
    def entered(self) -> bool:
        return self.ended_by is not None

    def end(self, ended_by: BaseException) -> None:
        if self.ended_by is None:
            self.ended_by = ended_by
            self.ended.set()


class Job:
    """A stand-in for a job's work on its way: in the process's table from
    its making, it keeps the reports it is given."""

    def __init__(self):
        self.ending = Recorded_Ending()
        self.conversation = SimpleNamespace(ending=self.ending)
        self.started_at: float | None = None
        self.reported = asyncio.Event()
        self.errors: list[str] | None = None
        self.product = None
        self.id = next(jobs._ids)
        jobs._reports[self.id] = self       # type: ignore[assignment]

    def _report(self, errors: list[str], product=None) -> None:
        self.errors, self.product = errors, product
        self.reported.set()


@pytest.fixture(autouse=True)
def an_empty_table():
    """No stand-in outlives its case in the process's table, however the
    case ends."""
    yield
    jobs._reports.clear()


async def fork(conversation, job: Job, outcome: str, path="", retry: bool = True, priority: int = 0) -> None:
    await call(conversation, "TAT_test.fork_job", ((outcome, str(path), retry), (job.id, priority)))


async def cancel(conversation, *ids: int) -> None:
    await conversation.driver.major._cancel_jobs(list(ids))


def records(log_directory, event: str, id: int | None = None) -> list[dict]:
    """The Isabelle side's records of one event, a job's when `id` is given."""
    return [r["data"] for r in stand_ins.records("isabelle", log_directory)
            if r["event"] == event and (id is None or id in (r["data"].get("id"), r["data"].get("job")))]


async def test_a_work_that_passes_and_one_that_fails_are_reported_to_their_jobs(conversation):
    """`fork_job` reports the work's end through `job_finished`: no error
    when it passed, the exception's messages when it failed; the report
    takes the job out of the table; each job leaves `job_forked` and one
    `job_ended` carrying what was reported."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    passed, failed, empty, produced = Job(), Job(), Job(), Job()
    await fork(conv, passed, "pass")
    await fork(conv, failed, "fail")
    await fork(conv, empty, "empty")                     # an `ERROR` with no text: one empty message
    await fork(conv, produced, "produce")                # a work yielding a product: `["ok", <product>]`
    await asyncio.wait_for(asyncio.gather(*(job.reported.wait() for job in (passed, failed, empty, produced))), 30)
    assert (passed.errors, failed.errors, empty.errors, produced.errors) == ([], ["tat-job-error"], [""], [])
    assert (passed.product, produced.product) == (None, "made")
    assert all(job.ending.ended_by is None and job.started_at is not None for job in (passed, failed, empty, produced))
    assert not {passed.id, failed.id, empty.id, produced.id} & set(jobs._reports)
    for job, failure in ((passed, ["ok"]), (failed, ["messages", ["tat-job-error"]]), (empty, ["messages", [""]]),
                         (produced, ["ok"])):                           # the product is not logged
        assert records(log, "job_forked", job.id) == [{"id": job.id}]
        [ended] = records(log, "job_ended", job.id)
        assert set(ended) == {"id", "failure", "cancelled", "duration"}
        assert (ended["id"], ended["failure"], ended["cancelled"]) == (job.id, failure, False)
        assert isinstance(ended["duration"], float)
    assert records(log, "report_undelivered") == [] and records(log, "bug") == []


async def test_a_work_is_forked_at_its_run_s_priority(conversation):
    """As Isabelle's queue has it."""
    conv = conversation.forest.conversation
    for priority in (0, 10):
        job = Job()
        await fork(conv, job, "priority", priority=priority)
        await asyncio.wait_for(job.reported.wait(), 30)
        assert job.product == priority


async def test_the_beginning_of_a_work_is_reported_as_it_begins(conversation, tmp_path):
    conv = conversation.forest.conversation
    job, gate = Job(), tmp_path / "gate"
    await fork(conv, job, "wait", gate)
    await until(lambda: job.started_at is not None, "the beginning's report", 30.0)
    assert not job.reported.is_set()
    gate.write_text("")
    await asyncio.wait_for(job.reported.wait(), 30)


async def test_a_report_is_sent_until_it_is_answered(conversation):
    """Two tries of each fail; the third settles the job.  The log is told at
    the first failure alone."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    job = Job()
    with unreliable(lambda name, id: calls.count((name, id)) <= 2) as calls:
        await fork(conv, job, "produce")
        await asyncio.wait_for(job.reported.wait(), 30)
    assert job.product == "made" and job.started_at is not None
    assert calls == [("job_started", job.id)] * 3 + [("job_finished", job.id)] * 3
    started, finished = records(log, "report_undelivered")
    assert "failure" not in started and finished["failure"] == ["ok"]
    for record, what in ((started, "start"), (finished, "result")):
        assert record["id"] == job.id and record["message"].startswith(
            f"The {what} of job {job.id} could not be reported to the Python side: ")
        assert "no answer" in record["message"]


async def test_a_bug_in_the_work_ends_the_conversation_of_the_job(conversation):
    """A work that raises a `Bug` reports its message, which ends the
    conversation of the job the table holds; the job's body never sees
    the report; the Isabelle side records `bug` beside `job_ended`."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    job = Job()
    await fork(conv, job, "bug")
    await asyncio.wait_for(job.ending.ended.wait(), 30)
    exn = job.ending.ended_by
    assert isinstance(exn, TAT_InternalError) and str(exn) == "tat-job-bug"
    assert not job.reported.is_set() and job.id not in jobs._reports
    assert records(log, "bug", job.id) == [{"message": "tat-job-bug", "job": job.id}]
    [ended] = records(log, "job_ended", job.id)
    assert (ended["failure"], ended["cancelled"]) == (["bug", "tat-job-bug"], False)


async def test_a_cancelled_work_ends_without_a_report(conversation, tmp_path):
    """`TAT.job_cancel` cancels the futures of the ids it is given, an id
    that is not there being no error: the work is interrupted, `job_ended`
    says so, and nothing is reported."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    job = Job()
    await fork(conv, job, "wait", tmp_path / "never")
    await cancel(conv, job.id, 10 ** 9)
    await until(lambda: records(log, "job_ended", job.id), "the cancelled job's end", 30.0)
    [ended] = records(log, "job_ended", job.id)
    assert set(ended) == {"id", "cancelled", "duration"} and (ended["id"], ended["cancelled"]) == (job.id, True)
    await asyncio.sleep(0.5)
    assert not job.reported.is_set() and job.ending.ended_by is None
    await cancel(conv, job.id)              # cancelled already: no error


async def test_a_work_cancelled_while_its_beginning_is_reported_never_runs(conversation):
    """The cancel ends the wait for an answer that does not come, and the
    report is not made again; the work, which would pass at once, does not
    begin, and `job_ended` says that it was cancelled."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    job, begun, over = Job(), asyncio.Event(), asyncio.Event()

    async def started(id, connection):
        begun.set()
        await over.wait()
    isabelle_remote_procedure("job_started")(started)
    try:
        await fork(conv, job, "pass")
        await asyncio.wait_for(begun.wait(), 30)
        await cancel(conv, job.id)
        await until(lambda: records(log, "job_ended", job.id), "the cancelled job's end", 30.0)
    finally:
        over.set()
        isabelle_remote_procedure("job_started")(jobs.job_started)
    assert [e["cancelled"] for e in records(log, "job_ended", job.id)] == [True]
    assert not job.reported.is_set() and records(log, "report_undelivered") == []


async def test_a_reset_cancels_the_jobs_and_their_records_stay_in_their_conversations_log(
        conversation, tmp_path):
    """`TAT.reset` cancels every job's future first and counts them in its
    record; the task that ends afterwards writes into the log it found at
    its fork, the log of the conversation that forked it, and reports
    nothing."""
    conv, old = conversation.forest.conversation, conversation.log.directory
    job = Job()
    await fork(conv, job, "wait", tmp_path / "never")
    renewed = await conversation.restart()
    new = renewed.log.directory
    assert new != old
    await until(lambda: records(old, "job_ended", job.id), "the job's end in the old log", 30.0)
    [reset] = records(old, "reset")
    assert reset["futures_cancelled"] == 1
    assert records(old, "callback")[-1]["name"] == "TAT.reset"      # recorded where it began
    assert [e["cancelled"] for e in records(old, "job_ended", job.id)] == [True]
    assert records(new, "job_forked") == [] and records(new, "job_ended") == []
    assert not job.reported.is_set()


async def test_a_library_theory_loads_from_source_beside_a_running_work(conversation, tmp_path):
    """EVALUATOR_DESIGN §6, verified: the load of a theory in no heap
    neither waits for a job's work nor cancels it —
    the load completes while the work still runs, and the work then ends
    as it would have.  TAT_Lib_Job_Helper.thy is this case's alone: the
    loaded theories are the process's, so a second load would be skipped."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    probes = Probes(conv)
    helper = "Theory_Agent_over_Trees.TAT_Lib_Job_Helper"
    assert await probes.short_name("TAT_Lib_Job_Helper") == isabelle_driver.Free(), (
        "TAT_Lib_Job_Helper is already loaded: another case imports it")
    job, gate = Job(), tmp_path / "gate"
    await fork(conv, job, "wait", gate)
    v = await probes.begun(f"theory TAT_Test_J imports {helper} begin")
    recs = await probes.run(v, v, 'lemma "tat_lib_z = 2" by (simp add: tat_lib_z_def)')
    assert not errors(recs), recs
    assert [r["name"] for r in records(log, "theory_loaded")] == [helper]
    assert not job.reported.is_set() and records(log, "job_ended", job.id) == []   # still running
    gate.write_text("")
    await asyncio.wait_for(job.reported.wait(), 30)
    assert job.errors == []
    assert [e["cancelled"] for e in records(log, "job_ended", job.id)] == [False]


async def test_a_work_meeting_a_proper_interrupt_while_tat_had_not_cancelled_it_reports_the_failure_interrupt(conversation):
    """A work that meets a proper interrupt while TAT has not cancelled it
    -- another computation's cancellation, reaching it through a lazy value
    or a future it joins -- reports the failure `Interrupt`, as an operation
    answers one (MODULE_STRUCTURE §2.4): the conversation goes on, and
    `job_ended` does not call it cancelled."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    job = Job()
    await fork(conv, job, "interrupt")
    await asyncio.wait_for(job.reported.wait(), 30)
    assert job.errors == ["Interrupt"] and job.ending.ended_by is None
    [ended] = records(log, "job_ended", job.id)
    assert (ended["failure"], ended["cancelled"]) == (["messages", ["Interrupt"]], False)
    assert records(log, "bug", job.id) == []


async def test_a_work_meeting_a_breakdown_is_run_again_where_it_may_be(conversation):
    """A work that ends in a breakdown while TAT has not cancelled it is run
    again, at most three more times, when its fork allows it (MODULE_STRUCTURE
    §2.4): one that passes then reports that; the last breakdown is the work's
    failure, and the conversation goes on.  Each breakdown leaves a record that
    names the job."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    for outcome, retry, errors, runs in (("breakdown_once", True, [], 1), ("breakdown", True, [BREAKDOWN], 4),
                                         ("breakdown", False, [BREAKDOWN], 1)):
        job = Job()
        await fork(conv, job, outcome, retry=retry)
        await asyncio.wait_for(job.reported.wait(), 30)
        assert job.errors == errors and job.ending.ended_by is None
        assert [r["run"] for r in records(log, "breakdown", job.id)] == list(range(1, runs + 1))
        [ended] = records(log, "job_ended", job.id)
        assert (ended["failure"], ended["cancelled"]) == (["messages", errors] if errors else ["ok"], False)
        assert records(log, "bug", job.id) == []


async def test_a_breakdown_of_a_work_tat_cancelled_is_the_cancels(conversation, tmp_path):
    """The interrupt of TAT's own cancel may arrive as a breakdown: the work
    is not run again, nothing is recorded but its end, nothing reported."""
    conv, log = conversation.forest.conversation, conversation.log.directory
    job = Job()
    await fork(conv, job, "wait_breakdown", tmp_path / "never")
    await asyncio.sleep(0.2)                                # the work waits: cancelled now, it is running
    await cancel(conv, job.id)
    await until(lambda: records(log, "job_ended", job.id), "the cancelled job's end", 30.0)
    [ended] = records(log, "job_ended", job.id)
    assert set(ended) == {"id", "cancelled", "duration"} and ended["cancelled"] is True
    assert ended["duration"] > 0                            # it ran: one cancelled before its start records 0
    assert records(log, "breakdown", job.id) == []
    await asyncio.sleep(0.5)
    assert not job.reported.is_set() and job.ending.ended_by is None


# --- the test plugin's node class: both jobs over the wire (the jobs plan, step 9)

def note(name: str, work: str = "pass") -> dict:
    return {"kind": "note", "name": name, "text": f"the note {name}", "work": work}


async def test_the_notes_jobs_over_the_wire(conversation):
    """The test plugin's `note` (tat_test_plugin): its evaluation job's work
    is forked by `TAT_test.fork_job` and settles by the report — `PASSED`,
    or `FAILED` with the work's message posted to the starter; one dropped
    by an edit has its future cancelled on the Isabelle side; its
    construction job asks one question and settles by the answer."""
    forest, log = conversation.forest, conversation.log.directory
    conv = forest.conversation
    agent = stand_ins.agent(conv)

    async def insert(parent, index, raws):
        async with forest.lock:
            return await edit.insert(parent, index, raws)

    (sess,) = await insert(forest, 0, [
        {"kind": "session", "name": "TAT_NOTES", "parent_session": "HOL",
         "children": [{"kind": "theory", "name": "TAT_NOTES_A", "imports": ["Main"],
                       "children": [note("P"), note("Q", "fail"), note("R", "wait")]}]}])
    (thy,) = sess.sub_nodes
    p, q, r = thy.sub_nodes
    await thy.evaluate_to(None, False)
    assert all(isinstance(n._status, M.Ready) for n in (p, q, r)), [n._status for n in (p, q, r)]
    for n in (p, q, r):
        n.start_evaluation_job(agent)
    checks = [n.evaluation_job() for n in (p, q, r)]
    await until(lambda: checks[0].ended and checks[1].ended, "the two checks' end", 30.0)
    assert p.check_outcome() is jobs.PASSED and q.check_outcome() == jobs.Failed("tat-job-error")
    assert jobs.deliver(conv.log, agent) == [f"The note check on `{forest.id_of(q)}` failed."]
    await until(lambda: checks[2].started_at is not None, "the beginning of the waiting check's work", 30.0)
    # the run id of each work, by the way it ends; the works go in the order the walk or the case starts them
    trips = [r["data"]["arguments"] for r in stand_ins.records("round_trip", log)
             if r["data"]["name"] == "TAT_test.fork_job"]
    ids = {work: id for (work, _, _), (id, _) in trips}
    assert list(ids) == ["pass", "fail", "wait"] and conv.driver.major.jobs == (checks[2],)
    assert records(log, "job_ended", ids["pass"])[0]["failure"] == ["ok"]
    # the waiting work: dropped by the edit that deletes its node, cancelled on the Isabelle side
    async with forest.lock:
        await edit.delete(r)
    assert checks[2].ended and r.evaluation_job() is None
    await until(lambda: records(log, "job_ended", ids["wait"]), "the dropped check's end", 30.0)
    [ended] = records(log, "job_ended", ids["wait"])
    assert ended["cancelled"] is True and jobs._reports == {} and conv.driver.major.jobs == ()
    # the construction job: one question, settled by the answer
    job = p.job()
    assert job.can_start()
    job.start(agent)
    await until(lambda: job.pending_question is not None, "the construction's question", 30.0)
    assert jobs.deliver(conv.log, agent)[0].startswith(f"The note construction on `{forest.id_of(p)}` asks:\nAccept the note?")
    assert job.receive_answer({"verdict": "accept"}) == (
        f"Answered the note construction on `{forest.id_of(p)}`; call `check_construct` before you exit.")
    await until(lambda: job.outcome is not jobs.RUNNING, "the construction's outcome", 30.0)
    assert job.outcome == jobs.Succeeded("accept") and p.is_finished() is False   # its check was dropped by the start
    assert p.check_outcome() is None
