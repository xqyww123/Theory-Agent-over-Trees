"""The tools of MCP_SPECIFICATION §1 (MODULE_STRUCTURE §4.6): `tools`
builds what the server advertises and runs for one conversation.
"""

from __future__ import annotations

import asyncio
import json
import unicodedata
from collections.abc import Awaitable, Callable, Generator
from contextlib import contextmanager
from typing import Any

import jsoncomment

from . import edit, isabelle_driver
from .exceptions import (
    ConstructNotSupported, ConstructOwnedByAnother, FieldsNotSeen, HoldsNoChildren, MoveBesideItself,
    LocationNotEvaluated, LocationOutsideTheory, NoQuestionPending, ProtectedNode, RawASTError, TAT_Error,
    TAT_InternalError, series)
from .jobs import RUNNING, Agent, Construction_Job, Job_Class, Standing, by_title, standing, state_lines
from .mcp_server import TOOL_TIMEOUT_SECONDS, Body, TAT_Server, Tool, Trailer, With_Trailer
from .model import (
    BRIEFING, FIELDS, Evaluation, Forest, Isar_State_Slot, JSON_Schema, Location, Node, NonLeaf_Node,
    RECALL, Relative_Focus, Session, Theory)
from .log import Log
from .plugin import (
    TOOLS_DIRECTORY, CannotLoadPlugin, Loaded, Plugin_Tool, Tool_Call, agent_arguments, as_shown, check_call,
    validate_call_schema)

# `check_construct`'s clamps on `wait_seconds` (CONSTRUCT_INTERACTION §5, §8): at
# least 3 seconds, and a minute under the clients' twelve-hour tool limit
WAIT_AT_LEAST = 3
WAIT_AT_MOST = TOOL_TIMEOUT_SECONDS - 60
NO_JOB = "No job is running."     # `check_construct`'s one-line body when nothing stands (CONSTRUCT_INTERACTION §5)
EDIT_DESCRIPTION = ("Edit Isabelle theory constructs. In every field written in English, surround every Isabelle/HOL"
                    " term with ‹ ›, e.g. ‹x ∈ A›. The rest of such a field is LaTeX: % and $ are LaTeX special characters.")



def _schema(tool: str) -> JSON_Schema:
    return jsoncomment.JsonComment().loads((TOOLS_DIRECTORY / f"{tool}.jsonc").read_text())


# `edit`'s adding actions as the Location they name (TOOL_SCHEMAS.md §1, §2)
_ACTION_POSITION = {"append": "into", "insert_before": "before", "insert_after": "after"}


async def tools(forest: Forest, loaded: Loaded, client: type[TAT_Server]) -> list[Tool]:
    """The complete list for a conversation, each schema built once."""
    result = framework_tools(forest, loaded, client.advertised_schema)
    if not loaded.tools:
        return result
    conversation = forest.conversation
    slot = Isar_State_Slot.assign(conversation)
    await isabelle_driver.plugins_state(conversation, slot.name)
    for tool in loaded.tools:
        schema = tool.schema
        if callable(schema):
            schema = await schema(conversation, slot, conversation.configuration)
        result.append(_plugin_tool(forest, tool, schema, slot, client.result_bound))
    return result


def _plugin_tool(forest: Forest, tool: Plugin_Tool, schema: JSON_Schema,
                 plugins: Isar_State_Slot, bound: int) -> Tool:
    conversation = forest.conversation
    if tool.location is not None:
        location = _schema("move")["properties"]["location"]
        location["description"] = tool.location
        location["properties"]["evaluate"] = {
            "type": "boolean", "description": "Whether to evaluate up to the location if it is not evaluated yet"}
        location["required"].append("evaluate")
        schema = {**schema, "properties": {**schema["properties"], "location": location},
                  "required": [*schema.get("required", []), "location"]}

    async def run(agent: Agent, arguments: dict[str, Any]) -> str | With_Trailer:
        marked: list[str] = []            # by this call; the agent's once it answers

        async def invoke(slot: Isar_State_Slot) -> str:
            try:
                return await tool.body(Tool_Call(
                    arguments, conversation, slot,
                    lambda item: item in marked or Forest.item_key(tool.name, item) in agent.seen,
                    marked.append, agent.tool_state.setdefault(tool.name, {}), conversation.configuration, bound))
            except RawASTError as e:              # the call's arguments are all the agent submitted (PLUGIN_SYSTEM §1)
                e._mark_of_tool()
                raise

        result = await (invoke(plugins) if tool.location is None else
                        _read(forest, agent, arguments.pop("location"), invoke))
        for item in marked:
            conversation.remember(agent, Forest.item_key(tool.name, item))
        return result

    try:
        result = _tool(tool.name, tool.description, schema, run, read_only=False, log=conversation.log)
    except TAT_InternalError as e:                # the schema's, which of a tool of TAT's own is a bug
        raise CannotLoadPlugin(tool.body.__module__, None, str(e)) from e
    if not unicodedata.is_normalized("NFKC", json.dumps([tool.description, schema], ensure_ascii=False)):
        raise CannotLoadPlugin(tool.body.__module__, None, f"tool {tool.name!r} is not in NFKC")
    return result


async def _read(forest: Forest, agent: Agent, location: dict[str, Any],
                invoke: Callable[[Isar_State_Slot], Awaitable[str]]) -> str | With_Trailer:
    """Copy a state under the lock. Only a normal return or a refusal
    leaves the conversation live for another round trip."""
    trailer = None
    async with forest.lock:
        position, anchor = location["position"], location["node_id"]
        if position != "into" and anchor == forest.id_of(forest):
            raise LocationOutsideTheory()
        parent, index = _location(forest, position, anchor)
        if parent is forest or isinstance(parent, Session):
            raise LocationOutsideTheory()
        source = parent._source_before(index)
        if source is None:
            if not location["evaluate"]:
                raise LocationNotEvaluated()
            ev = await _evaluate(forest, Location(parent, index), agent)
            trailer = _evaluation_trailer(forest, agent, ev)
            source = parent._source_before(index)
            if source is None:
                assert ev.stopped_at is not None
                return With_Trailer(_opening(forest, _stop_line(forest, ev.stopped_at), ev.stopped_at), trailer)
        slot = Isar_State_Slot.assign(forest.conversation)
        await source.copy_to(slot)
    try:
        text = await invoke(slot)
    except TAT_Error as error:
        await slot.delete()
        if trailer is not None:
            error._set_trailer(trailer)
        raise
    await slot.delete()
    return With_Trailer(text, trailer) if trailer is not None else text


def framework_tools(forest: Forest, loaded: Loaded,
                    shown: Callable[[JSON_Schema], JSON_Schema] = lambda schema: schema) -> list[Tool]:
    """`edit`, `move` and `delete` (TOOL_SCHEMAS.md): each holds the
    forest's lock across the change, the evaluation the call asks for and
    the quickview, names the refused operation on a `TAT_Error` the change
    raises (EXCEPTIONS.md §4), and answers the `Done` line over the
    quickview (PRINT.md §5).  `evaluate_to` (MCP_SPECIFICATION §4), the
    walk under the lock, its opening line over the quickview.  And
    `recall` (RECALL.md), which renders the node in `Recall`, or the
    briefing when no node is named, under no lock.  Every rendering is
    for the calling agent; every call is checked against its tool's
    schema before the entry runs (`_tool`), `edit`'s being
    `shown(loaded.edit_schema)`, `shown` the client's `advertised_schema`
    (PLUGIN_SYSTEM §4)."""
    log = forest.conversation.log

    async def run_edit(agent: Agent, arguments: dict[str, Any]) -> str | With_Trailer:
        action, target_id = arguments["action"], arguments["target_id"]
        constructs = arguments["constructs"]
        auto_construct = arguments.get("auto_construct", False)     # off when left out (TOOL_SCHEMAS.md §1)
        async with forest.lock:
            with _operation(action, target_id) as what:
                if action == "amend":
                    old = _resolve(forest, target_id)
                    if (old.identity, FIELDS) not in agent.seen:      # PRINT.md §4
                        raise FieldsNotSeen(forest.id_of(old))
                    nodes = await edit.amend(old, constructs, auto_construct, agent)
                elif action in _ACTION_POSITION:
                    parent, index = _location(forest, _ACTION_POSITION[action], target_id)
                    nodes = await edit.insert(parent, index, constructs, auto_construct, agent)
                else:
                    raise TAT_InternalError(f"unknown action {action!r}")
            ev = await _evaluate(forest, nodes[-1], agent) if arguments["evaluate"] else None
            return _done(forest, agent, what, ev, nodes, -1)

    async def run_move(agent: Agent, arguments: dict[str, Any]) -> str | With_Trailer:
        source_id, location = arguments["source_id"], arguments["location"]
        position, node_id = location["position"], location["node_id"]
        where = f"{source_id} {position} {node_id}"   # the target phrase (TOOL_SCHEMAS.md §4)
        async with forest.lock:
            with _operation("move", where) as what:
                node = _resolve(forest, source_id)
                parent, index = _location(forest, position, node_id, moving=node)
                await edit.move(node, parent, index)
            ev = await _evaluate(forest, node, agent) if arguments["evaluate"] else None
            return _done(forest, agent, what, ev, [node], -1)

    async def run_evaluate_to(agent: Agent, arguments: dict[str, Any]) -> str | With_Trailer:
        """The walk up to the node named — the root and a session standing
        for their trees (ARCHITECTURE §3.5) — under the lock, held through
        `blocking`'s wait and the quickview; the opening line over the
        quickview of the destination at depth 0 (TOOL_SCHEMAS.md §4, PRINT.md
        §5)."""
        async with forest.lock:
            node = forest.resolve(arguments["node_id"])
            ev = Evaluation(destination=node, ignore_error=arguments.get("ignore_error", False),
                            starter=agent, checks=arguments.get("checks", "quick"))
            await forest._run(ev)
            line = f"Evaluation reached {forest.id_of(node)}." if ev.stopped_at is None \
                else _stop_line(forest, ev.stopped_at)
            return _answer(forest, agent, line, ev, [node], 0)

    async def run_delete(agent: Agent, arguments: dict[str, Any]) -> str | With_Trailer:
        node_id = arguments["node_id"]
        async with forest.lock:
            with _operation("delete", node_id) as what:
                parent = await edit.delete(_resolve(forest, node_id))
            return _done(forest, agent, what, None, [parent], 0)

    async def run_recall(agent: Agent, arguments: dict[str, Any]) -> str:
        if "node_id" not in arguments:
            return forest.render(forest, BRIEFING, agent)
        # `Forest.resolve`, not `_resolve`: a read may name the root
        return forest.render(forest.resolve(arguments["node_id"]), RECALL, agent)

    # --- the construct tools (CONSTRUCT_INTERACTION §5): no lock, each
    # synchronous from its checks to its change, the quickview as `recall`'s

    def quickview(named: list[Node], agent: Agent) -> str:
        """The nodes the call named as focuses at depth 0, an id under
        another named id left out."""
        focuses = [n for n in named if not any(n._is_under(other) for other in named)]
        return forest.render(forest, Relative_Focus(frozenset(focuses), 0), agent)

    def jobs_of_call(ids: list[str]) -> tuple[list[Construction_Job], list[Node]]:
        """The construction jobs of the nodes the ids name — a non-leaf node
        standing for every node under it — each once, in tree order, and
        the named nodes; `ConstructNotSupported` when there is none."""
        named = [_resolve(forest, id, root_ok=True) for id in ids]   # the root stands for every tree (CI §5)
        nodes = dict.fromkeys(n for root in named for n in root._tree_order())
        jobs = [job for n in nodes if (job := n.job()) is not None]
        if not jobs:
            raise ConstructNotSupported(ids[0] if len(ids) == 1 else None)
        return jobs, named

    async def run_construct(agent: Agent, arguments: dict[str, Any]) -> str:
        """`auto_construct` written on every job of the call and stored on
        every node — by the start on those it starts, here on the skipped —
        the `Started …` line over the quickview (CONSTRUCT_INTERACTION §5)."""
        jobs, named = jobs_of_call(arguments["node_ids"])
        started: list[Construction_Job] = []
        for job in jobs:
            job.auto_construct = arguments.get("auto_construct", False)
            if job.can_start():                   # not ready, constructed, running: skipped, the mark says
                job.start(agent)
                started.append(job)
            else:
                job.node._store_alone()
        notice = _notices(started, lambda cls, ids: cls.starting_notice(ids)) or "No construction job was started."
        return notice + "\n" + quickview(named, agent)

    async def run_cancel_construct(agent: Agent, arguments: dict[str, Any]) -> str:
        """`auto_construct` written and stored on every node of the call,
        every run of the caller's among them cancelled, the `Cancelled …`
        line over the quickview (CONSTRUCT_INTERACTION §5)."""
        jobs, named = jobs_of_call(arguments["node_ids"])
        cancelled: list[Construction_Job] = []
        for job in jobs:
            job.auto_construct = arguments.get("auto_construct", False)
            if job.outcome is RUNNING and job.owner is agent:   # another agent's run is skipped and goes on
                job.cancel(None)
                cancelled.append(job)
            job.node._store_alone()
        notice = _notices(cancelled, lambda cls, ids: cls.cancelling_notice(ids)) or "No construction job was running."
        return notice + "\n" + quickview(named, agent)

    async def run_check_construct(agent: Agent, arguments: dict[str, Any]) -> str | With_Trailer:
        """Returns on one of four conditions, judged at the start and on every
        wake of the caller: an interrupting message waiting; a question
        waiting — delivered again where the mailbox no longer holds it; a
        title the caller had a job of during the call and has none of now;
        the deadline (CONSTRUCT_INTERACTION §5)."""
        wait = min(max(arguments["wait_seconds"], WAIT_AT_LEAST), WAIT_AT_MOST)
        if not standing(forest, agent).jobs:
            return NO_JOB
        had: dict[str, Job_Class] = {}            # the titles the caller had a job of during the call, each with the class wording it

        def finished(stands: Standing) -> list[Job_Class]:
            """The classes of the titles the caller had and has none of now,
            construction titles first, then evaluation titles, alphabetical within."""
            for job in stands.jobs:
                had.setdefault(type(job).title(), type(job))
            left = {type(job).title() for job in stands.jobs}
            return sorted((cls for title, cls in had.items() if title not in left),
                          key=lambda cls: (not issubclass(cls, Construction_Job), cls.title()))

        def returns() -> bool:
            stands = standing(forest, agent)
            return bool(stands.waiting or any(m.interrupts for m in stands.messages) or finished(stands))
        try:
            await asyncio.wait_for(agent.sleep_until(returns), wait)
        except TimeoutError:
            pass
        for job in standing(forest, agent).waiting:
            job.repeat_question()

        def trailer() -> str:
            stands = standing(forest, agent)
            return "\n".join([*state_lines(stands),
                              *(f"All {cls.title(plural=True)} have finished." for cls in finished(stands))])
        return With_Trailer("", trailer)

    async def run_answer(agent: Agent, arguments: dict[str, Any]) -> str:
        node_id = arguments["node_id"]
        node = _resolve(forest, node_id, root_ok=True)       # the root answers NoQuestionPending (CI §5)
        job = node.job()
        if job is None or job.pending_question is None:
            raise NoQuestionPending(node_id)
        if job.owner is not agent:
            raise ConstructOwnedByAnother(node_id, job.owned_by_another_refusal())
        shaped = dict(answer_schema)
        shaped["properties"] = dict(answer_schema["properties"]) | {"answer": job.pending_question.schema}
        recovered: dict[str, str] = {}
        read = check_call(shaped, "answer", arguments, recovered=recovered)
        if recovered:
            log.tool.recovered(fields=recovered)
        return job.receive_answer(read["answer"]) or ""

    constructions, checks = loaded.construction_job_classes, loaded.evaluation_job_classes
    answer_schema = _schema("answer")
    evaluate_schema = _schema("evaluate_to")
    if checks:                                    # `checks` completed at start, absent without a class (TOOL_SCHEMAS.md §5)
        property = evaluate_schema["properties"]["checks"]
        property["description"] = property["description"].replace(
            "{titles}", _joined([cls.title(plural=True) for cls in checks], "and"))
    else:
        del evaluate_schema["properties"]["checks"]
    construct_tools: list[Tool] = []
    if constructions:
        construct_tools += [
            _tool("construct", "Start the construction jobs of nodes, such as "
                  f"{_joined([cls.title(plural=True) for cls in constructions], 'and')}.",
                  _schema("construct"), run_construct, read_only=False, log=log),
            _tool("cancel_construct", "Cancel the running construction jobs of nodes.",
                  _schema("cancel_construct"), run_cancel_construct, read_only=False, log=log)]
    if constructions or checks:
        construct_tools.append(_tool("check_construct", _check_construct_description(constructions, checks),
                                     _schema("check_construct"), run_check_construct, read_only=True, log=log))
    if constructions:
        construct_tools.append(_tool("answer", "Answer the question a construction job asked you",
                                     answer_schema, run_answer, read_only=False, log=log))

    return [_tool("edit", EDIT_DESCRIPTION, shown(loaded.edit_schema), run_edit, read_only=False, log=log),
            _tool("move", "Move an Isabelle theory construct", _schema("move"), run_move,
                  read_only=False, log=log),
            _tool("delete", "Delete an Isabelle theory construct", _schema("delete"), run_delete,
                  read_only=False, log=log),
            _tool("recall", "Read an Isabelle theory construct with what is under it, briefer the"
                  " deeper, or an outline of everything.", _schema("recall"), run_recall,
                  read_only=True, log=log),
            _tool("evaluate_to", "Evaluate Isabelle theory constructs up to a node. Already evaluated"
                  " constructs are skipped.", evaluate_schema, run_evaluate_to, read_only=False, log=log),
            *construct_tools]


def _joined(words: list[str], last: str) -> str:
    """Distinct words, alphabetical, joined with commas and `last` before
    the last (CONSTRUCT_INTERACTION §5)."""
    return series(sorted(set(words)), last)


def _notices(jobs: list[Construction_Job],
             notice: Callable[[type[Construction_Job], list[str]], str]) -> str:
    """The jobs' nodes named by their classes' `notice` — `starting_notice`,
    `cancelling_notice`, `automatic_notice` — one line or list per class
    (CONSTRUCT_INTERACTION §5); empty for none."""
    by_class: dict[type[Construction_Job], list[str]] = {}
    for job in jobs:
        by_class.setdefault(type(job), []).append(job.shown_id)
    return "\n".join(notice(cls, ids) for cls, ids in by_class.items())


def _order_constraint_sentence(forest: Forest, stop: Node | None) -> list[str]:
    """RENDER_BASELINES §3's sentence under the order constraint's stop —
    a tree importing a forest tree placed after it, or itself — composed
    from the forest's answer; nothing under any other stop."""
    violation = forest._order_violation(stop) if stop is not None else None
    if not isinstance(stop, Theory) or violation is None:
        return []
    item, tree = violation
    if tree is stop:
        return [f"`{forest.id_of(stop)}` imports itself. Remove `{item}` from its imports."]
    return [f"Since `{forest.id_of(stop)}` imports `{item}`, you cannot put it before `{item}`. Move it later."]


def _evaluation_trailer(forest: Forest, agent: Agent, ev: Evaluation) -> Trailer:
    """What a call that ran an evaluation adds after its messages
    (CONSTRUCT_INTERACTION §5): the constructions the walk started
    automatically, by class, then the background line."""
    def trailer() -> str:
        parts = [_notices(ev.started, lambda cls, ids: cls.automatic_notice(ids)), _background_line(forest, agent)]
        return "\n\n".join(part for part in parts if part)
    return trailer


def _background_line(forest: Forest, agent: Agent) -> str:
    """The caller's running evaluation jobs, all of them, counted by title
    (CONSTRUCT_INTERACTION §5) — nothing at zero; the first time for the
    agent, keyed `(0, "background")` in its seen set, the line also says
    what to call."""
    groups = by_title(standing(forest, agent).checks)
    if not groups:
        return ""
    words = [f"{len(ids)} {cls.title(plural=len(ids) > 1)}" for _, cls, ids in groups]
    total = sum(len(ids) for _, _, ids in groups)
    line = f"{series(words, 'and')} {'are' if total > 1 else 'is'} running in the background"
    key = (Forest.ROOT_IDENTITY, "background")
    if key in agent.seen:
        return line + "."
    forest.conversation.remember(agent, key)
    return line + "; call `check_construct` to wait for them."


def _check_construct_description(constructions: tuple[Any, ...], checks: tuple[Any, ...]) -> str:
    """Completed at start (TOOL_SCHEMAS.md §5): the construction titles
    singular, the evaluation titles plural, the `or all …` part absent
    without evaluation job classes — the verb then singular —, the first
    slot absent without construction job classes."""
    slots = []
    if constructions:
        slots.append("any " + _joined([cls.title() for cls in constructions], "or"))
    if checks:
        slots.append("all " + _joined([cls.title(plural=True) for cls in checks], "or"))
    return (f"Wait until {' or '.join(slots)} {'have' if checks else 'has'} finished, or a message arrives."
            " Returns at once when nothing is running. To ensure all jobs have finished, call it repeatedly.")


def _tool(name: str, description: str, schema: JSON_Schema, run: Body, read_only: bool, log: Log) -> Tool:
    """One schema per tool is what the agent is told, less its defaults,
    and what a call is held to: the schema validated as the tool is built
    (`plugin.validate_call_schema`) and shown less its defaults
    (`plugin.as_shown`), and every call, its strings repaired by the input
    layer (`plugin.agent_arguments`), checked against it before `run` sees
    it as read (`plugin.check_call`), a `recovered` record written when
    the check recovered something; the constructs inside `edit`'s are
    `edit.py`'s to check, element by element.  Both steps stand inside the
    tool's body, after the tool log's `call` record."""
    validate_call_schema(schema, name)

    async def checked(agent: Agent, arguments: dict[str, Any]) -> str | With_Trailer:
        recovered: dict[str, str] = {}
        arguments = check_call(schema, name, agent_arguments(arguments), recovered=recovered)
        if recovered:
            log.tool.recovered(fields=recovered)
        return await run(agent, arguments)
    return Tool(name, description, as_shown(schema), checked, read_only)


@contextmanager
def _operation(opr: str, target: str) -> Generator[str]:
    """The operation's phrase, which the `Done` line and the `Cannot` line
    both carry: yielded to the entry, and written onto a `TAT_Error` the
    change raises (EXCEPTIONS.md §4)."""
    try:
        yield f"{opr} {target}"
    except TAT_Error as e:
        e._set_operation(opr, target)
        raise


def _resolve(forest: Forest, id: str, *, root_ok: bool = False) -> Node:
    """The node an id names: `Sessions` only where the caller says
    `root_ok` — `into` for `_location`, and `construct`/`cancel_construct`/
    `answer`, for which the root stands for every tree (CI §5) —,
    `ProtectedNode` elsewhere (TOOL_SCHEMAS.md §1, §2).  A tool that reads
    the root (`recall`, `evaluate_to`) resolves through `forest.resolve`,
    not here."""
    node = forest.resolve(id)
    if node is forest and not root_ok:
        raise ProtectedNode(id)
    return node


def _location(forest: Forest, position: str, anchor_id: str,
              moving: Node | None = None) -> tuple[NonLeaf_Node, int]:
    """A Location (ARCHITECTURE §1) resolved: the anchor the call names,
    and the parent and the index a batch is inserted at, or the node
    `moving` lands at — that one counted after the node's removal
    (TOOL_SCHEMAS.md §2).  `Sessions` is an anchor only for `into`, the
    one position that needs no parent (TOOL_SCHEMAS.md §1, §2)."""
    anchor = _resolve(forest, anchor_id, root_ok=position == "into")
    if position == "into":
        if not isinstance(anchor, NonLeaf_Node):
            raise HoldsNoChildren(anchor_id, anchor.kind)
        return anchor, len(anchor.sub_nodes) - (1 if moving is not None and moving.parent is anchor else 0)
    if position not in ("before", "after"):
        raise TAT_InternalError(f"unknown position {position!r}")
    if anchor is moving:
        raise MoveBesideItself(forest.id_of(anchor))
    parent = edit.parent_of(anchor)
    index = anchor.index_of()
    if moving is not None and moving.parent is parent and moving.index_of() < index:
        index -= 1
    return parent, index + (1 if position == "after" else 0)


async def _evaluate(forest: Forest, destination: Node | Location, agent: Agent) -> Evaluation:
    """`evaluate` true (MCP_SPECIFICATION §3.2): run up to the change's
    natural destination under the lock the call holds, `ignore_error`
    unset, the checks `quick` (MODULE_STRUCTURE §4.2 step 4); the walk,
    with where it stopped and what it started."""
    ev = Evaluation(destination=destination, ignore_error=False, starter=agent, checks="quick")
    await forest._run(ev)
    return ev


def _done(forest: Forest, agent: Agent, what: str, ev: Evaluation | None, nodes: list[Node],
          depth: int) -> str | With_Trailer:
    """A successful change's result (TOOL_SCHEMAS.md §4): the `Done` line,
    naming the stop when evaluation did not reach its destination, over
    the quickview."""
    line = f"Done: {what}"
    if ev is not None and ev.stopped_at is not None:
        line += f"; evaluation stopped at {forest.id_of(ev.stopped_at)}"
    return _answer(forest, agent, line + ".", ev, nodes, depth)


def _stop_line(forest: Forest, stop: Node) -> str:
    return f"Evaluation stopped at {forest.id_of(stop)}."


def _opening(forest: Forest, line: str, stop: Node | None) -> str:
    return "\n".join([line, *_order_constraint_sentence(forest, stop)])


def _answer(forest: Forest, agent: Agent, line: str, ev: Evaluation | None, focuses: list[Node],
            depth: int) -> str | With_Trailer:
    """A successful call's result over the quickview (TOOL_SCHEMAS.md §4,
    PRINT.md §5): its opening line, the order constraint's sentence under
    a stop of that kind, the quickview of `focuses` at `depth` for the
    caller; a call that evaluated asks for the evaluation's trailer
    (CONSTRUCT_INTERACTION §5)."""
    assert forest.lock.locked(), "a call's answer is rendered under the forest lock"
    stop = ev.stopped_at if ev is not None else None
    text = "\n".join([_opening(forest, line, stop),
                      forest.render(forest, Relative_Focus(frozenset(focuses), depth), agent)])
    return text if ev is None else With_Trailer(text, _evaluation_trailer(forest, agent, ev))
