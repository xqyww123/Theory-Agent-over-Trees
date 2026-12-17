"""`Define`, the node class of the plugin `Isabelle_Std` for a definition by
equations (node_classes/DEFINE.md): one or more constants defined by
`definition`, or by `function (sequential, no_partials)` or plain
`function` with `termination`, the command the evaluation's choice,
recorded as `form`; an equation may have conditions; under a function
command the goals Isabelle's `fun` could not close by itself — pattern
completeness, termination — are proof obligations, each proved by one AoA
call under a task of this module and replayed by the proof check."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, ClassVar, Literal, NotRequired, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm
from IsaMini.AoA.model import Role_Major
from IsaMini.AoA.task import StdTask, aoa_task

from .. import isabelle_driver
from ..exceptions import InvalidField, series
from ..jobs import Failed, Succeeded
from ..model import (
    INDENT, NON_EMPTY, RECALL, Isar_State_Slot, Leaf, Theory, emit_lines, print_name, status_of_errors)
from ..plugin import TAT_node
from .common import (
    CONSTANT_DEFS, MIXFIX_DEFS, TERM_DESCRIPTION, Construction_Setup, Defining_Constants, Proof_Check, Proof_Job,
    Variable_With_Syntax, VariableWithSyntax_RawAST, check_not_bound_twice, check_structure_marks, constants_of,
    fixes_text, normalised, proof_wire, text_line, unverified)
from .statement import VARIABLE_DEFS, Variable, Variable_RawAST, check_variables, if_for_text, variables_of

KINDS = ("definition",)
DEFINITION, SEQUENTIAL, PLAIN = "definition", "function (sequential, no_partials)", "function"
Form = Literal["definition", "function (sequential, no_partials)", "function"]     # the command run (§1)

# The two obligations (§7), in command order; each names its task, `TAT.<obligation>`, and its key in the product.
PATTERN_COMPLETENESS, TERMINATION = "pattern_completeness", "termination"
OBLIGATIONS = (PATTERN_COMPLETENESS, TERMINATION)
Obligation = Literal["pattern_completeness", "termination"]
SPLIT = "pat_completeness"          # `completeness_method` where it split the goal and left the rest open (§1)
_WAITED_FOR = {PATTERN_COMPLETENESS: "pattern completeness", TERMINATION: "termination"}     # the owing line's words
_TACTICS = ("relation", "size_change")               # the termination call's whitelist
_GOAL_HINT_PATTERNS = ["Wellfounded.accp _ _"]       # the termination goal, `∀x. accp <name>_rel x` (§7)

# --- the texts the proof agent reads (§7), each written once here

INTERPRETATIONS = {
    "relation":
        "`relation R` proves termination with a well-founded relation `R` that the recursive calls decrease."
        " Typically `relation \"measure f\"` where `f :: arguments ⇒ nat` maps the tuple of the arguments to a"
        " number that every recursive call makes smaller, e.g. `measure (λ(xs, ys). length xs + length ys)` for"
        " `merge xs ys`. When one measure function is not enough, `relation \"measures [f1, f2]\"` compares by `f1`"
        " first and by `f2` on a tie, e.g. `measures [λ(m, n). m, λ(m, n). n]` for the Ackermann function"
        " `ack m n`. After applying the tactic, it leaves you to prove, for each recursive call, that the call's"
        " argument is below the left-hand side's argument in `R`, and that `R` is well-founded.",
    "size_change":
        "`size_change` proves termination by analyzing how the sizes of the arguments change in each recursive"
        " call. It either closes the goal or fails, leaving nothing to prove; on a large function it can take a"
        " while.",
}
_COVERED = "cover the whole argument space and agree where they overlap"     # what pattern completeness asserts


def _functions(names: Sequence[str]) -> str:
    """`the function `log2``; `the functions `even` and `odd``."""
    return ("the function " if len(names) == 1 else "the functions ") + series([f"`{n}`" for n in names], "and")


def assertion(obligation: str, names: Sequence[str]) -> str:
    """What an obligation asserts (§7), as the task's text states it."""
    if obligation == TERMINATION:
        return f"{_functions(names)} terminate{'s' if len(names) == 1 else ''}"
    return f"the equations of {_functions(names)} {_COVERED}"


def _tactics_named() -> str:
    return series([f"`{t}`" for t in _TACTICS], "or")


def task_text(obligation: str, names: Sequence[str], equations: Sequence[str]) -> str:
    """The task's part of the major agent's initial message (§7): the
    goal, the equations, each its lines as `recall` writes them, and for
    termination the tactics to try, for pattern completeness what to
    refute; a section of its own, so it ends in a blank line."""
    return "\n".join([
        f"Your proof goal (given in `proof.yaml`) is to show {assertion(obligation, names)}",
        *("  " + line for e in equations for line in e.splitlines()),
        f"Typically you should first try applying the `Tactic` operation with {_tactics_named()}."
        if obligation == TERMINATION else
        "This may not be true: if an argument is covered by no equation, or two equations disagree on one, refute the"
        ' goal, giving that argument, e.g. "No equation covers f 0 n."']) + "\n\n"


def goal_hint(names: Sequence[str]) -> str:
    """The termination call's goal hint (§7)."""
    return (f"The goal asserts the termination of {series([f'`{n}`' for n in names], 'and')}."
            f" You may try `Tactic` with {_tactics_named()}.")


class _Define_Task(StdTask):
    """The task of a construction's call (§7; AoA's USER_OPERATIONS.md
    §4.2): the payload the constants' names and the equations, each as
    `recall` writes it; the major agent's initial message opens with
    `task_text`, a worker's and the system prompt get nothing."""
    obligation: ClassVar[str]

    def __init__(self, payload: Any):
        self.names, self.equations = payload

    def task_initial(self, role, has_system):
        return task_text(self.obligation, self.names, self.equations) if isinstance(role, Role_Major) else ""


@aoa_task(f"TAT.{PATTERN_COMPLETENESS}")
class Pattern_Completeness_Task(_Define_Task):
    obligation = PATTERN_COMPLETENESS


@aoa_task(f"TAT.{TERMINATION}")
class Termination_Task(_Define_Task):
    obligation = TERMINATION


# --- the node

class Equation_RawAST(TypedDict):
    for_any: NotRequired[list[Variable_RawAST]]
    conditions: NotRequired[list[str]]
    equation: str


@dataclass(frozen=True)
class Equation:
    """An equation as the node holds it (§2): its variables, its conditions
    and the equation itself, every piece of Isabelle text an `IsaTerm`."""
    for_any: tuple[Variable, ...]
    conditions: tuple[IsaTerm, ...]
    equation: IsaTerm

    @classmethod
    def of_image(cls, image: Equation_RawAST) -> Equation:
        """The reader of an equation, the construct's or a stored image's:
        its Isabelle texts normalised, a list left out empty.  Judges
        nothing."""
        def text(raw: str) -> IsaTerm:
            return IsaTerm.from_agent(normalised(raw))
        return cls(variables_of(image.get("for_any", [])), tuple(text(c) for c in image.get("conditions", [])),
                   text(image["equation"]))

    def image(self) -> dict[str, Any]:
        """The store's row, the construct's shape in the `unicode` spelling."""
        return {"for_any": [v.image() for v in self.for_any], "conditions": [c.unicode for c in self.conditions],
                "equation": self.equation.unicode}

    def wire(self) -> tuple[Any, ...]:
        """As the ML half reads it, each `IsaTerm` as its `ascii`."""
        return (self.equation.ascii, [c.ascii for c in self.conditions], [v.wire() for v in self.for_any])

    def text(self, write: Callable[[str | IsaTerm], str], joiner: str) -> str:
        """`<equation> if <conditions> for <variables>`, every piece through
        `write`, the conditions joined by `joiner`."""
        return if_for_text(write(self.equation), [write(c) for c in self.conditions], self.for_any, write, joiner)

    def recalled(self) -> list[str]:
        """The equation as `recall` and the proof agent's task show it (§7,
        §8), in `Theorem`'s form (THEOREM.md §8): the equation bare on the
        first line; one level deeper `if` and the conditions, one a line,
        aligned, then `for` and the variables joined by `and`; every
        condition and type through `print_name`."""
        conditions = [("if " if i == 0 else "   ") + print_name(c) for i, c in enumerate(self.conditions)]
        variables = ["for " + fixes_text([Variable_With_Syntax(v.name, v.type, None) for v in self.for_any], print_name)]
        return [self.equation.unicode, *(INDENT + line for line in [*conditions, *(variables if self.for_any else [])])]


class Define_RawAST(TypedDict):
    kind: Literal["definition"]
    english: str
    constants: Annotated[list[VariableWithSyntax_RawAST], NON_EMPTY]
    equations: Annotated[list[Equation_RawAST], NON_EMPTY]
    auto_reduction: bool


class Define_Proof_Job(Proof_Job):
    """`Define`'s proof construction (§7): `Proof_Job`'s call once per open
    obligation, in command order, each under the obligation's setup; a
    failing call ends the run, the node keeping which obligation failed
    for the sentences; the product one proof per open obligation, by its
    key."""

    def failure_header(self, failure):
        """§7: `Proof_Job`'s header while the failure is still owed — the
        obligation it names open, or, for a carried failure naming none,
        any obligation open —; None once an evaluation has recorded a
        form under which it is not, the block then stale; a node without
        a recorded form keeps the header."""
        node = self.node
        assert isinstance(node, Define)
        if node.form is not None:
            open_ = node.open_obligations()
            failed = node.failed_obligation
            if not (failed in open_ if failed is not None else open_):
                return None
        return super().failure_header(failure)

    async def _run(self):
        node = self.node
        assert isinstance(node, Define)
        proofs: dict[str, Any] = {}
        for obligation in node.open_obligations():
            construction = await self._construct(node.slot_of(obligation), node.construction_setup(obligation))
            if isinstance(construction, Failed):
                node.failed_obligation = obligation
                return construction
            proofs[obligation] = construction
        node.failed_obligation = None
        node.attach_evaluation_job(Define_Proof_Check.passed(node))
        return Succeeded(proofs)


class Define_Proof_Check(Proof_Check):
    """`Define`'s proof check (§7): every open obligation's stored proof
    replayed on its slot's goal in one fork of `TAT.Proof_Obligation.check`,
    an obligation whose proof the product lacks failing it."""

    async def _start(self):
        node = self.node
        assert isinstance(node, Define)
        job = node.job()
        assert job is not None and isinstance(job.outcome, Succeeded)
        proofs = job.outcome.product
        goals = [(node.slot_of(o).to_msgpack(), proof_wire(proofs[o]) if o in proofs else None)
                 for o in node.open_obligations()]
        await isabelle_driver.call(self.conversation, "TAT.Proof_Obligation.check", (goals, self.id))


@TAT_node
class Define(Defining_Constants, Leaf):
    construct_schema = {
        "type": "object",
        "description": "defines constants by (recursive) equations",
        "properties": {
            "kind": {"const": "definition"},
            "english": {"type": "string", "description": "what is defined, in English"},
            "constants": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/Constant"},
                          "description": "the constants defined; several for mutually recursive functions"},
            "equations": {"type": "array", "minItems": 1,
                          "items": {"type": "object",
                                    "properties": {
                                        "for_any": {"type": "array", "items": {"$ref": "#/$defs/Variable"},
                                                    "description": "all variables in the equation and its conditions"},
                                        "conditions": {"type": "array",
                                                       "items": {"type": "string", "description": TERM_DESCRIPTION},
                                                       "description": "conditions under which the equation holds"},
                                        "equation": {"type": "string",
                                                     "description": "Isabelle/HOL term with literal numbers annotated."
                                                                    " Example: fib (Suc (Suc n)) = fib n + fib (Suc n)"}},
                                    "required": ["equation"], "additionalProperties": False},
                          "description": "the defining equations. Except for a single non-recursive equation whose"
                                         " arguments are distinct variables, the equations should specify the whole"
                                         ' argument space. Example: ["quot m n = ..." if "n ≠ 0", "quot m 0 ='
                                         ' undefined"]'},
            "auto_reduction": {"type": "boolean",
                               "description": "whether to add the defining equations to the system simplification set"},
        },
        "required": ["kind", "english", "constants", "equations", "auto_reduction"],
        "additionalProperties": False,
        "$defs": {**CONSTANT_DEFS, **VARIABLE_DEFS, **MIXFIX_DEFS},
    }
    argument_schema = Define_RawAST
    construction_job_class = Define_Proof_Job
    evaluation_job_class = Define_Proof_Check
    valid_word, invalid_word = "valid definition", "invalid definition"     # the mark's words (§7) ...
    unverified_word = "unverified definition"                               # ... while a proof is owed

    english: str
    constants: tuple[Variable_With_Syntax, ...]    # each its name in the id grammar (§1; COMMON.md §4)
    equations: tuple[Equation, ...]
    auto_reduction: bool
    form: Form | None                       # recorded by the first evaluation that goes through, run again by the
                                            # later ones (§1, §6)
    completeness_method: str | None         # under a function command, the method that closed the goal, or split it and
                                            # left the rest open; None: none did, and the goal is open
    termination_method: str | None          # the method that closed the goal; None: open
    failed_obligation: str | None           # recorded by the construction (§7): the obligation its last run did not prove
    subscript_syntaxes: tuple[IsaTerm | None, ...] | None    # recorded by every evaluation that goes through (§6)
    completeness_state: Isar_State_Slot     # the two goal slots (§6): each holds its goal open exactly while the
    termination_state: Isar_State_Slot      # node is `ready` and the obligation is open

    def __init__(self, parent, state, english: str, constants: tuple[Variable_With_Syntax, ...],
                 equations: tuple[Equation, ...], auto_reduction: bool, form: Form | None = None,
                 completeness_method: str | None = None, termination_method: str | None = None,
                 failed_obligation: str | None = None,
                 subscript_syntaxes: tuple[IsaTerm | None, ...] | None = None):
        super().__init__(parent, state)
        self.english = english
        self.constants = constants
        self.name = "_and_".join(self.constant_names())    # the node's name: `definition_even_and_odd` (§9)
        self.equations = equations
        self.auto_reduction = auto_reduction
        self.form = form
        self.completeness_method = completeness_method
        self.termination_method = termination_method
        self.failed_obligation = failed_obligation
        self.subscript_syntaxes = subscript_syntaxes
        self.completeness_state = Isar_State_Slot.assign(state.conversation)    # as `Proof_Obligation` mints `goal_state`
        self.termination_state = Isar_State_Slot.assign(state.conversation)

    @classmethod
    async def gen(cls, config, raw: Define_RawAST):
        """§4: the constants by `constants_of`, each name against §1's
        grammar; the texts read normalised.  On an amend,
        `failed_obligation` comes from the replaced node exactly when the
        commit carries its outcome (§7), the two answering one question."""
        node = cls(config.parent, config.state, normalised(raw["english"]), constants_of(raw["constants"]),
                   tuple(Equation.of_image(e) for e in raw["equations"]), raw["auto_reduction"])
        old = config.replaces()
        if isinstance(old, Define) and node._carries_job_from(old):
            node.failed_obligation = old.failed_obligation
        return node

    def check_fields(self):
        """§4's field check, in its order: no two constants the same; no
        constant's type blank; each equation's `for_any`; no term writing the
        structure mark, an equation's conditions before it."""
        for i, c in enumerate(self.constants):
            check_not_bound_twice(c.name, f"constants[{i}].name", [x.name for x in self.constants[:i]])
        for i, c in enumerate(self.constants):
            if c.type is None:
                raise InvalidField(f"constants[{i}].type", "must not be blank")
        for i, e in enumerate(self.equations):
            check_variables(e.for_any, f"equations[{i}]")
            for j, c in enumerate(e.conditions):
                check_structure_marks(c, f"equations[{i}].conditions[{j}]", "elsewhere")
            check_structure_marks(e.equation, f"equations[{i}].equation", "elsewhere")

    # --- the store (§1): the authored fields in the `unicode` spelling, the construct's shape, and the recorded
    #     ones; every row read with `get`, so that a missing one is refused at start

    def to_store(self, rows):
        rows.put("english", self.english)
        rows.put("constants", [c.image() for c in self.constants])
        rows.put("equations", [e.image() for e in self.equations])
        rows.put("auto_reduction", self.auto_reduction)
        rows.put("form", self.form)
        rows.put("completeness_method", self.completeness_method)
        rows.put("termination_method", self.termination_method)
        rows.put("failed_obligation", self.failed_obligation)
        rows.put("subscript_syntaxes", [s.unicode if s is not None else None for s in self.subscript_syntaxes]
                 if self.subscript_syntaxes is not None else None)

    @classmethod
    def from_store(cls, config, rows):
        syntaxes = rows.get("subscript_syntaxes")
        return cls(config.parent, config.state, rows.get("english"),
                   tuple(Variable_With_Syntax.of_image(c) for c in rows.get("constants")),
                   tuple(Equation.of_image(e) for e in rows.get("equations")), rows.get("auto_reduction"),
                   rows.get("form"), rows.get("completeness_method"), rows.get("termination_method"),
                   rows.get("failed_obligation"),
                   tuple(IsaTerm.from_agent(s) if s is not None else None for s in syntaxes)
                   if syntaxes is not None else None)

    # --- the obligations (§1, §7)

    def constant_names(self) -> list[str]:
        return [c.name.unicode for c in self.constants]       # in the id grammar: one spelling

    def _closed_by(self, obligation: Obligation) -> str | None:
        """The recorded method that closed the obligation's goal; None while
        the goal, or what `pat_completeness` left of it, stands open (§1)."""
        if obligation == TERMINATION:
            return self.termination_method
        return self.completeness_method if self.completeness_method != SPLIT else None

    def slot_of(self, obligation: Obligation) -> Isar_State_Slot:
        return {PATTERN_COMPLETENESS: self.completeness_state, TERMINATION: self.termination_state}[obligation]

    def open_obligations(self) -> tuple[Obligation, ...]:
        """The obligations the last evaluation left open, in command order:
        under a function command, each no method closed; none under
        `definition` or before any evaluation."""
        if self.form in (None, DEFINITION):
            return ()
        return tuple(o for o in OBLIGATIONS if self._closed_by(o) is None)

    def owes_proof(self):
        return bool(self.open_obligations())

    def failed_assertion(self, shown_id):
        """§7: the obligation the last run did not prove, the node by its
        id; None when the node records none (a carried outcome)."""
        if self.failed_obligation == TERMINATION:
            return f"function `{shown_id}` terminates"
        if self.failed_obligation == PATTERN_COMPLETENESS:
            return f"`{shown_id}`'s definitional equations {_COVERED}"
        return None

    def refutation_sentence(self, shown_id):
        """§7: the same obligation, refuted."""
        if self.failed_obligation == TERMINATION:
            return f"Function `{shown_id}` may not terminate"
        if self.failed_obligation == PATTERN_COMPLETENESS:
            return (f"`{shown_id}`'s definitional equations may not cover the whole argument space or agree where they"
                    " overlap")
        return None

    def construction_setup(self, obligation: Obligation) -> Construction_Setup:
        """The call's setup (§7): the task with its payload; for termination
        the goal hint, the whitelist, and the goal kept as it stands, since
        it opens with a binder, and AoA's automatic Intro on it breaks the
        methods of the whitelist."""
        names = self.constant_names()
        task = (f"TAT.{obligation}", (names, ["\n".join(e.recalled()) for e in self.equations]))
        if obligation == PATTERN_COMPLETENESS:
            return (task, None, [], False)
        return (task, (goal_hint(names), _GOAL_HINT_PATTERNS), [(t, INTERPRETATIONS[t]) for t in _TACTICS], True)

    # --- the evaluation (§6)

    def goal_structure(self) -> Any:
        """§4: the constants — names, types, syntaxes, each as
        `Variable_With_Syntax`'s wire — and the equations, each with its
        conditions and its variables, each `IsaTerm` as its `ascii`: what
        both goals are made of."""
        return ([c.wire() for c in self.constants], [e.wire() for e in self.equations])

    def message(self) -> Any:
        """The definition as `TAT.Define.evaluate` unpacks it: the goal
        structure, `auto_reduction`, and the recorded `form` — the command
        to run again, None for one to be decided (§6; COMMON.md §5)."""
        return (*self.goal_structure(), self.auto_reduction, self.form)

    def _states_inside(self, out=None):
        out = super()._states_inside(out)
        out += [self.completeness_state, self.termination_state]
        return out

    def _slots_written_by(self, operation):
        return (self.completeness_state, self.termination_state)

    async def _eval_opr(self):
        """The callback with the input slot, the two goal slots, the resulting
        slot and `message()` (§6): the messages make the node an obstacle,
        the records untouched; none records the form — decided on this run
        when none was recorded, the recorded one otherwise —, the two
        methods and the constants' subscript syntaxes."""
        messages, what = await isabelle_driver.call(
            self.forest().conversation, "TAT.Define.evaluate",
            (self.state.to_msgpack(), self.completeness_state.to_msgpack(), self.termination_state.to_msgpack(),
             self.resulting_state().to_msgpack(), self.message()))
        if not messages:
            self.form, self.completeness_method, self.termination_method, syntaxes = what
            self.subscript_syntaxes = tuple(IsaTerm.from_isabelle(s) if s is not None else None for s in syntaxes)
        return status_of_errors(messages)

    # --- the owing line (§7); the mark is `Defining_Constants`'s

    def owing_line(self):
        """What the node owes, the open obligations in command order, while
        its line reads `unverified definition`."""
        if not unverified(self):
            return None
        open_ = self.open_obligations()
        return (f"The definition is unverified until {' and '.join(_WAITED_FOR[o] for o in open_)}"
                f" {'is' if len(open_) == 1 else 'are'} proven.")

    # --- what it prints (§8) and emission (§5)

    def print_fields(self, indent, out, mode, depth):
        """§8: the constants with their subscript syntaxes, one level
        deeper, and `english`; under `Recall`, at depths 0 to 2 alone, the
        equations after the constants, and `auto_reduction` last."""
        recalled = mode is RECALL
        if recalled and depth > 2:
            return False
        definition = [self.constants_recall(), *(line for e in self.equations if recalled for line in e.recalled())]
        for line in [*(INDENT + line for line in definition), self.english,
                     *([f"auto_reduction: {'true' if self.auto_reduction else 'false'}"] if recalled else [])]:
            out.write(INDENT * indent + line + "\n")
        return recalled

    def _command(self) -> str:
        """The command the file carries (§5): `fun` when the recorded form is
        `function (sequential, no_partials)` and no obligation is open —
        `fun` is that command with the two methods that closed the goals —,
        the recorded form otherwise."""
        assert self.form is not None                      # a node written is one an evaluation recorded (`can_emit`)
        return "fun" if self.form == SEQUENTIAL and not self.open_obligations() else self.form

    def _proof_lines(self, obligation: Obligation) -> list[str]:
        """The proof after an obligation's command (§5): the recorded method's
        `by`, or `proof_text()` for an open one, after `apply
        pat_completeness` where that split the goal."""
        method = self._closed_by(obligation)
        if method is not None:
            return [f"  by {method}"]
        split = obligation == PATTERN_COMPLETENESS and self.completeness_method == SPLIT
        return [*([f"  apply {SPLIT}"] if split else []), f"  {self.proof_text()}"]

    def emit(self, indent, out):
        """§5: the `text` line; the command `_command()` names, every piece
        of Isabelle text — the constants, the equations with their
        conditions and variables — through the theory's `print_name`, under
        a function command the two proofs around `termination`; the `declare` line where `auto_reduction`
        says otherwise than the command does."""
        names = self.constant_names()
        emit_lines(indent, out, text_line(self.english, ("Definition", names)))
        write = self.enclosing(Theory).print_name
        command = self._command()
        lines = [f"{command} {fixes_text(self.constants, write)} where"]
        lines += [("  " if i == 0 else "| ") + e.text(write, " ") for i, e in enumerate(self.equations)]
        if command not in (DEFINITION, "fun"):
            lines += [*self._proof_lines(PATTERN_COMPLETENESS), "termination", *self._proof_lines(TERMINATION)]
        if self.form == DEFINITION and self.auto_reduction:
            lines.append(f"declare {write(names[0] + '_def')} [simp]")
        elif self.form != DEFINITION and not self.auto_reduction:
            # a long identifier, which no keyword can be: written bare
            lines.append("declare " + " ".join(f"{n}.simps" for n in names) + " [simp del]")
        emit_lines(indent, out, "\n".join(lines))
        return indent
