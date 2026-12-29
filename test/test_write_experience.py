"""`write_experience` (WRITE_EXPERIENCE.md): the call, the answers, and the agent's
state around the engine's `write_experience`, which a recording stand-in plays here
(Semantic_Embedding's tests cover the engine)."""

import asyncio
import json

import pytest
from Isabelle_RPC_Host.universal_key import EntityKind
from Isabelle_Semantic_Embedding.experience_store import (
    Embedding_Failed, Empty_Field, Pending_Refusal, Possible_Duplicate, Saved, Updated, declared_experiences)
from Isabelle_Semantic_Embedding.semantics import SemanticRecord

import test_model as tm
import test_session_theory as ts
from baselines import DOCS, fenced_blocks, stated
from harness import text_of
from isabelle_theory_agent import isabelle_driver, jobs, mcp, plugin
from isabelle_theory_agent.configuration import Configuration
from isabelle_theory_agent.exceptions import InvalidField
from isabelle_theory_agent.jobs import Agent
from isabelle_theory_agent.mcp_server import Claude_Code_Server
from isabelle_theory_agent.plugin import validate_call_schema
from isabelle_theory_agent.std import write_experience as we

table = ts.table                     # the fake state slot table and the fake wire, per test
DOC = DOCS / "WRITE_EXPERIENCE.md"
K1, K2 = bytes(32), bytes([1]) * 32


def record(name: str, when: str, experience: str, declared: bool | None = None) -> SemanticRecord:
    return SemanticRecord(EntityKind.EXPERIENCE, name, None, when, None, [], experience, None,
                          experience_category="formalization", declared=declared)


CARD = ("card_of_infinite_set", "Stating a property of the cardinality `card A` of a set that may be infinite.",
        "`card A` is 0 for an infinite set `A`; add the premise `finite A` to a statement about `card A`.")


def loaded(**switches: bool) -> plugin.Loaded:
    return plugin.load(["isabelle_theory_agent.std"], Configuration(**switches))


def the_tool(**switches: bool):
    """The tool as a conversation with Claude Code builds it, and the forest."""
    load = loaded(**switches)
    forest = ts.Forest_Under_Test(kinds=load.kinds)
    tools = asyncio.run(mcp.tools(forest, load, Claude_Code_Server))
    return [t for t in tools if t.name == we.NAME], forest


class Engine:
    """The engine's `write_experience`: answers `outcomes` in turn and records
    what each call was handed (the context, the category, created, pending)."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.handed: list[tuple] = []

    async def __call__(self, connection, ctxt, category, name, when, experience, patterns, created, pending):
        self.handed.append((ctxt, category, name, patterns, dict(created), pending))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Possible_Duplicate):
            return outcome, Pending_Refusal(name, {r.name: {k} for k, r in outcome.overlap})
        if isinstance(outcome, (Saved, Updated)):
            created[name] = outcome.key
            return outcome, None
        return outcome, pending


def call(tool, agent: Agent, name: str, dropped: bool = False) -> str:
    """One call by `agent`; with `dropped`, the client gives up on it: the keys
    it added leave the seen set, as the tool boundary does (PRINT.md §4)."""
    added: list = []
    jobs.call_seen.set(added)
    try:
        return asyncio.run(tool.run(agent, {"name": name, "when_to_use": "When.", "experience": "Do."}))
    finally:
        jobs.call_seen.set(None)
        if dropped:
            agent.seen.difference_update(added)


def test_the_call_and_the_switch():
    schema, = (json.loads("\n".join(block)) for block in fenced_blocks(DOC, "2."))
    assert stated(DOC, "Tool description") == [we.DESCRIPTION]
    (tool,), _ = the_tool()
    assert (tool.input_schema, tool.description) == (schema, we.DESCRIPTION) == (we.SCHEMA, we.DESCRIPTION)
    assert not tool.read_only
    validate_call_schema(we.SCHEMA, we.NAME)
    [guide] = fenced_blocks(DOC, "5.")
    assert we.GUIDE == "\n".join(guide) and we.GUIDE in loaded().guidance.instructions
    off = loaded(read_experience=False, write_experience=False)
    assert we.NAME not in [t.name for t in off.tools] and we.GUIDE not in off.guidance.instructions
    assert the_tool(write_experience=False)[0] == []


def test_the_answers(monkeypatch):
    updated, saved, refused, _, _, _, failed = fenced_blocks(DOC, "3.")
    [empty] = fenced_blocks(DOC, "4.")
    overlap = [(K1, record(*CARD)),
               (K2, record("finite_sums", "Summing over a set with `sum f A`.",
                           "`sum f A` is 0 for an infinite `A`; state the finiteness of `A`."))]
    (tool,), _ = the_tool()
    engine = Engine(Updated(K1), Saved(K1), Possible_Duplicate(overlap), Embedding_Failed(),
                    Possible_Duplicate(overlap[:1]), Empty_Field("when_to_use"))
    monkeypatch.setattr(we, "write_experience", engine)
    me = Agent("main", True)
    assert [call(tool, me, "card_of_infinite_set") for _ in "ab"] == ["\n".join(updated), "\n".join(saved)]
    assert call(tool, me, "card_lemmas") == "\n".join(refused)
    assert [call(tool, me, "x")] == failed
    assert call(tool, me, "card_lemmas").splitlines()[0] == refused[0].replace(
        "2 existing experiences", "1 existing experience")
    with pytest.raises(InvalidField) as e:
        call(tool, me, "x")
    assert type(e.value) is InvalidField and e.value.of_tool
    assert [str(e.value).replace("when_to_use", "name")] == empty
    assert {(tm.TABLE.values[h[0]], h[1], h[3]) for h in engine.handed} == {
        ("the plugins' theories", "formalization", None)}


def test_the_refusal_with_declared_experiences(monkeypatch):
    """§3: a declared experience's first line, the overwriting line with declared
    and other experiences and without it with declared ones only, a text of
    several lines."""
    _, _, refused, overwriting, only_declared, several_lines, _ = fenced_blocks(DOC, "3.")
    card = (K1, record(*CARD, declared=True))
    sums = (K2, record("finite_sums", "Summing over a set with `sum f A`.",
                       "`sum f A` is 0 for an infinite `A`; state the finiteness of `A`."))
    quotient = (K1, record("quotient_zero", "Stating a property of the zero of a quotient structure.",
                           "The quotient keeps the element type; its carrier is the set of representatives.\n"
                           "So its zero is `𝔯 0`, not `0`: state facts about `𝔯 0`.", declared=True))
    (tool,), _ = the_tool()
    engine = Engine(*(Possible_Duplicate(o) for o in ([card], [card, sums], [quotient])))
    monkeypatch.setattr(we, "write_experience", engine)
    me = Agent("main", True)
    assert call(tool, me, "card_lemmas") == "\n".join(only_declared)
    mixed = [only_declared[2] if line == "- experience `card_of_infinite_set`:" else line for line in refused]
    mixed[-2:-1] = overwriting
    assert call(tool, me, "card_lemmas") == "\n".join(mixed)
    assert call(tool, me, "zeros").splitlines()[2:2 + len(several_lines)] == several_lines


def test_a_refusal_counts_only_once_its_answer_arrived_and_until_a_store(monkeypatch):
    """§3: the refusal's own mark, not the shown experiences', decides whether a
    refusal is pending (the third pair of calls: an experience shown earlier,
    then a refusal lost), and a store clears it (the last four calls)."""
    k = (K1, record("theirs", "When.", "Do."))
    (tool,), _ = the_tool()
    duplicate = Possible_Duplicate([k])
    engine = Engine(*[duplicate] * 5, Saved(K2), duplicate, duplicate, Saved(K1), duplicate)
    monkeypatch.setattr(we, "write_experience", engine)
    me = Agent("main", True)
    for name, dropped in [("b", True), ("b", True), ("b", False), ("c", False), ("d", True), ("d", False),
                          ("b", True), ("b", False), ("z", False), ("b", False)]:
        call(tool, me, name, dropped)
    rb, rc = (Pending_Refusal(n, {"theirs": {K1}}) for n in "bc")
    assert [h[5] for h in engine.handed] == [None, None, None, rb, rc, None, None, None, rb, None]


def test_the_state_is_the_agents_and_goes_with_its_context(monkeypatch):
    (tool,), _ = the_tool()
    engine = Engine(Saved(K1), Possible_Duplicate([(K2, record("y", "When.", "Do."))]), Saved(K1), Saved(K1))
    monkeypatch.setattr(we, "write_experience", engine)
    me, other = Agent("main", True), Agent("worker", False)
    call(tool, me, "a")
    call(tool, me, "b")
    call(tool, other, "a")
    me.seen.clear()                                      # a compaction (PRINT.md §4)
    for state in me.tool_state.values():
        state.clear()
    call(tool, me, "a")
    assert [(h[4], h[5]) for h in engine.handed] == [
        ({}, None), ({"a": K1}, None), ({}, None), ({}, None)]


async def test_the_engine_reads_its_configuration_in_the_plugins_theories(std_conversation, monkeypatch):
    """§6: `Config.lookup` over the plugins' slot, asked as the engine asks it."""
    answers = []

    async def engine(connection, ctxt, *_, **__):
        answers.append(await connection.config_lookup("Semantic_Embedding.embedding_model", ctxt))
        return Saved(K1), None

    monkeypatch.setattr(we, "write_experience", engine)
    async with std_conversation.client() as session:
        result = await session.call_tool(we.NAME, {"name": "n", "when_to_use": "When.", "experience": "Do."})
    assert not result.is_error and text_of(result) == "Saved experience `n`."
    assert len(answers) == 1 and isinstance(answers[0], str)


async def test_the_callbacks_of_declared_experiences_answer_over_the_plugins_slot(std_conversation, monkeypatch):
    """§6: the three callbacks of declared experiences answer over the plugins'
    slot, which declares none: the engine's read, then the other two asked as
    the engine asks them."""
    answers = []
    conversation = std_conversation.forest.conversation

    async def engine(connection, ctxt, *_, **__):
        answers.append(await declared_experiences(connection, ctxt, "formalization"))
        answers.append(await isabelle_driver.call(conversation, "Experience.declared_keys",
                                                  (ctxt, "formalization")))
        answers.append(await isabelle_driver.call(conversation, "Experience.declared_records",
                                                  (ctxt, [])))
        return Saved(K1), None

    monkeypatch.setattr(we, "write_experience", engine)
    async with std_conversation.client() as session:
        result = await session.call_tool(we.NAME, {"name": "n", "when_to_use": "When.", "experience": "Do."})
    assert not result.is_error
    assert answers == [{}, [b"", []], []]
