"""`Inductive`, the node class of the plugin `Isabelle_Std` for predicates
defined by rules (node_classes/INDUCTIVE.md): `inductive`, the least
predicates satisfying the rules, or `coinductive`, the greatest consistent
with them; the `for` clause decided by the evaluation and recorded as
`fixed_parameters`; the monotonicity facts a rule needs beyond Isabelle's
own set supplied by the evaluation and recorded as `monos` — a function's
definition equation, or a lemma, a proof obligation proved by one AoA call
under the task of this module and replayed by the proof check."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Annotated, Any, Literal, NotRequired, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm
from IsaMini.AoA.model import Role_Major
from IsaMini.AoA.task import StdTask, aoa_task

from .. import isabelle_driver
from ..exceptions import InvalidField, ordinal, series
from ..jobs import Failed, Succeeded
from ..model import INDENT, NON_EMPTY, READY_CLEAN, RECALL, Leaf, Ready, Theory, emit_lines, status_of_errors
from ..plugin import TAT_node
from .common import (
    CONSTANT_DEFS, MIXFIX_DEFS, TERM_DESCRIPTION, Proof_Check, Proof_Job, Variable_With_Syntax,
    VariableWithSyntax_RawAST, With_Proof_Obligations, check_identifier, check_not_bound_twice, constants_of,
    constructions_from_wire, english_cartouche, fixes_text, normalised, proof_wire, text_line, unverified)
from .statement import VARIABLE_DEFS, Variable, Variable_RawAST, check_variables, variables_of
from .theorem import long_form

KINDS = ("inductive", "coinductive")


class InductiveRule_RawAST(TypedDict):
    name: str
    english: str
    for_any: NotRequired[list[Variable_RawAST]]
    premises: NotRequired[list[str]]
    conclusion: str


class Inductive_RawAST(TypedDict):
    kind: Literal["inductive", "coinductive"]
    english: str
    constants: Annotated[list[VariableWithSyntax_RawAST], NON_EMPTY]
    inductive_rules: Annotated[list[InductiveRule_RawAST], NON_EMPTY]


@dataclass(frozen=True)
class Inductive_Rule:
    """A rule as the node holds it (§1): every piece of Isabelle text an
    `IsaTerm`, normalised by its reader."""
    name: IsaTerm
    english: str
    for_any: tuple[Variable, ...]
    premises: tuple[IsaTerm, ...]
    conclusion: IsaTerm

    def image(self) -> dict[str, Any]:
        """The store's row, the construct's shape in the `unicode` spelling."""
        return {"name": self.name.unicode, "english": self.english, "for_any": [v.image() for v in self.for_any],
                "premises": [p.unicode for p in self.premises], "conclusion": self.conclusion.unicode}

    @classmethod
    def of_image(cls, image: InductiveRule_RawAST) -> Inductive_Rule:
        """The reader of a rule, the construct's or a stored image's: its
        Isabelle texts normalised, `for_any` by `variables_of`, a list left
        out empty; `english` as given, which `gen` normalises for a
        construct.  Judges nothing."""
        def term(text: str) -> IsaTerm:
            return IsaTerm.from_agent(normalised(text))
        return cls(term(image["name"]), image["english"], variables_of(image.get("for_any", [])),
                   tuple(term(p) for p in image.get("premises", [])), term(image["conclusion"]))


def notice(variables: Sequence[IsaTerm], constants: Sequence[IsaTerm]) -> str:
    """§6's notice: the variables unchanged throughout the rules but not
    leading, and the predicates, each list by `series`."""
    one = len(variables) == 1
    return (f"An optimization is possible: {series([f'`{v.unicode}`' for v in variables], 'and')}"
            f" {'is' if one else 'are'} unchanged throughout the rules but {'is' if one else 'are'} not the first"
            f" argument{'' if one else 's'} of {series([f'`{c.unicode}`' for c in constants], 'and')};"
            f" make {'it the first argument' if one else 'them the first arguments'}.")


@dataclass(frozen=True)
class Mono_Lemma:
    """A monotonicity lemma as recorded (§6): its name, its statement and
    its variables as the evaluation printed them; what the texts name — the
    head, the positions from 0 among the contracted arguments, the head's
    type when the texts write it.  Every piece of Isabelle text an
    `IsaTerm`."""
    name: IsaTerm
    statement: IsaTerm
    variables: tuple[Variable, ...]         # each typed
    head: IsaTerm
    positions: tuple[int, ...]
    type: IsaTerm | None

    def image(self) -> dict[str, Any]:
        """The store's row, in the `unicode` spelling."""
        return {"name": self.name.unicode, "statement": self.statement.unicode,
                "variables": [v.image() for v in self.variables], "head": self.head.unicode,
                "positions": list(self.positions), "type": self.type.unicode if self.type is not None else None}

    @classmethod
    def of_image(cls, image: dict[str, Any]) -> Mono_Lemma:
        return cls(IsaTerm.from_agent(image["name"]), IsaTerm.from_agent(image["statement"]),
                   tuple(Variable(IsaTerm.from_agent(v["name"]), IsaTerm.from_agent(v["type"]))
                         for v in image["variables"]),
                   IsaTerm.from_agent(image["head"]), tuple(image["positions"]),
                   IsaTerm.from_agent(image["type"]) if image["type"] is not None else None)

    def goal(self) -> str:
        """What the lemma states — its variables with their types and its
        statement, in the `unicode` spelling —: its identity from one record
        to the next (§7), which the name, its place in the record, is not."""
        variables = " and ".join(f"{v.name.unicode} :: {v.type.unicode}" for v in self.variables if v.type is not None)
        return f"fixes {variables} shows {self.statement.unicode}"

    def wire(self) -> tuple[Any, ...]:
        """As the ML half reads it, every piece of Isabelle text in `ascii`."""
        return (self.name.ascii, self.statement.ascii, [v.wire() for v in self.variables], self.head.ascii,
                list(self.positions), self.type.ascii if self.type is not None else None)

    @classmethod
    def of_wire(cls, wire: Any) -> Mono_Lemma:
        name, statement, variables, head, positions, type_ = wire
        return cls(IsaTerm.from_isabelle(name), IsaTerm.from_isabelle(statement),
                   tuple(Variable(IsaTerm.from_isabelle(v), IsaTerm.from_isabelle(t)) for v, t in variables),
                   IsaTerm.from_isabelle(head), tuple(positions),
                   IsaTerm.from_isabelle(type_) if type_ is not None else None)


@dataclass(frozen=True)
class Monos:
    """The recorded `monos` (§6): the equations' names and the lemmas."""
    equations: tuple[IsaTerm, ...]
    lemmas: tuple[Mono_Lemma, ...]

    def facts(self) -> list[IsaTerm]:
        """The fact names for the command's `monos`, in record order, the
        equations first."""
        return [*self.equations, *(lemma.name for lemma in self.lemmas)]

    def lemma_stating(self, goal: str) -> Mono_Lemma | None:
        return next((lemma for lemma in self.lemmas if lemma.goal() == goal), None)

    def image(self) -> dict[str, Any]:
        return {"equations": [e.unicode for e in self.equations], "lemmas": [lemma.image() for lemma in self.lemmas]}

    @classmethod
    def of_image(cls, image: dict[str, Any]) -> Monos:
        return cls(tuple(IsaTerm.from_agent(e) for e in image["equations"]),
                   tuple(Mono_Lemma.of_image(lemma) for lemma in image["lemmas"]))

    def wire(self) -> tuple[Any, ...]:
        return ([e.ascii for e in self.equations], [lemma.wire() for lemma in self.lemmas])

    @classmethod
    def of_wire(cls, wire: Any) -> Monos:
        equations, lemmas = wire
        return cls(tuple(IsaTerm.from_isabelle(e) for e in equations),
                   tuple(Mono_Lemma.of_wire(lemma) for lemma in lemmas))


# --- the texts (§7), each written once here

def monotone_clause(head: IsaTerm, positions: Sequence[int], type_: IsaTerm | None, verb: str) -> str:
    """`` `myorf` is monotone in its first argument ``, the head with its
    type when there is one, the positions as ordinals: the clause of the
    failed assertion, the refutation sentence and the task's text."""
    written = head.unicode if type_ is None else f"{head.unicode} :: {type_.unicode}"
    return (f"`{written}` {verb} monotone in its {series([ordinal(i + 1) for i in positions], 'and')}"
            f" argument{'s' if len(positions) > 1 else ''}")


def task_text(clause: str) -> str:
    """The task's part of the major agent's initial message (§7): the goal
    and what `≤` means; a section of its own, so it ends in a blank line."""
    return (f"Your proof goal (given in `proof.yaml`) is to show {clause}.\n"
            "Here `≤` on `bool` is implication (`le_bool_def`), and on functions it holds at every argument"
            " (`le_fun_def`):\n"
            "  le_bool_def: P ≤ Q ⟷ P ⟶ Q    for any P Q\n"
            "  le_fun_def: f ≤ g ⟷ (∀x. f x ≤ g x)    for any f g\n\n")


@aoa_task("TAT.monotonicity")
class Monotonicity_Task(StdTask):
    """The task of a lemma's construction (§7; AoA's USER_OPERATIONS.md
    §4.2): the payload the head, the positions and the head's type or
    None, in `ascii`; the major agent's initial message opens with
    `task_text`, a worker's and the system prompt get nothing."""

    def __init__(self, payload: Any):
        head, positions, type_ = payload
        self.clause = monotone_clause(IsaTerm.from_isabelle(head), positions,
                                      IsaTerm.from_isabelle(type_) if type_ is not None else None, "is")

    def task_initial(self, role, has_system):
        return task_text(self.clause) if isinstance(role, Role_Major) else ""


# --- the jobs (§7)

class Inductive_Proof_Job(Proof_Job):
    """`Inductive`'s proof construction (§7): one call of
    `TAT.Inductive.construct`, which opens the lemmas from the input slot
    and forks the construction loop over them; the node keeps the goal of
    the lemma the run did not prove; the product one proof per lemma, by
    its goal."""

    async def _run(self):
        node = self.node
        assert isinstance(node, Inductive) and node.monos is not None
        lemmas = node.monos.lemmas
        constructions, index = constructions_from_wire(
            *await self.forked("TAT.Inductive.construct", (node.state.to_msgpack(), node.monos.wire())))
        node.failed_obligation = lemmas[index].goal() if index is not None else None
        if isinstance(constructions, Failed):
            return constructions
        node.attach_evaluation_job(Inductive_Proof_Check.passed(node))
        return Succeeded({lemma.goal(): proof for lemma, proof in zip(lemmas, constructions, strict=True)})

    def failure_header(self, failure):
        """§7: `Proof_Job`'s header while the failure is still owed — the
        record holding the lemma it names, or, for a failure naming none,
        any lemma owed —; None once an evaluation decided a record again
        without it, the block then stale."""
        node = self.node
        assert isinstance(node, Inductive)
        owed = node._failed_lemma() is not None if node.failed_obligation is not None else node.owes_proof()
        if node.monos is not None and not owed:
            return None
        return super().failure_header(failure)


class Inductive_Proof_Check(Proof_Check):
    """`Inductive`'s proof check (§7): every lemma's stored proof replayed
    in one fork of `TAT.Inductive.check`, which opens the lemmas from the
    input slot; a lemma whose proof the product lacks — by its goal —
    fails it."""

    async def _start(self):
        node = self.node
        assert isinstance(node, Inductive) and node.monos is not None
        job = node.job()
        assert job is not None and isinstance(job.outcome, Succeeded)
        proofs = job.outcome.product
        await isabelle_driver.call(self.conversation, "TAT.Inductive.check", (
            (node.state.to_msgpack(), node.monos.wire(),
             [proof_wire(proofs[g]) if (g := lemma.goal()) in proofs else None for lemma in node.monos.lemmas]),
            self.id))


@TAT_node
class Inductive(With_Proof_Obligations, Leaf):
    construct_schema = {
        "type": "object",
        "description": "inductive/coinductive predicate definition: defining the predicate as the least one that"
                       " satisfies the provided inductive rules, or the greatest one consistent with the provided"
                       " coinductive rules. Example: inductive star :: \"('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool\" where"
                       " refl: \"star r x x\" | step: \"star r x z\" if \"r x y\" \"star r y z\"",
        "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "english": {"type": "string", "description": "what is defined, in English"},
            "constants": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/Constant"},
                          "description": "the predicates defined; several for mutually inductive predicates"},
            "inductive_rules": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/InductiveRule"},
                                "description": "the inductive/coinductive rules. An optimization: when an argument of"
                                               " the predicates is unchanged throughout the rules, such as the `r` in"
                                               " `star r x y`, make it the first argument and give it the same"
                                               " variable name in every rule."},
        },
        "required": ["kind", "english", "constants", "inductive_rules"],
        "additionalProperties": False,
        "$defs": {
            "InductiveRule": {
                "type": "object",
                "properties": {
                    "name": {"type": "string",
                             "description": "the rule's name. Example: refl, which a later proof cites as star.refl"},
                    "english": {"type": "string", "description": "the rule in English"},
                    "for_any": {"type": "array", "items": {"$ref": "#/$defs/Variable"},
                                "description": "universally quantified variables to fix"},
                    "premises": {"type": "array", "items": {"type": "string", "description": TERM_DESCRIPTION},
                                 "description": "premises to assume"},
                    "conclusion": {"type": "string",
                                   "description": "an Isabelle/HOL term, which must be an application of one of the"
                                                  " predicates. Example: star r x z"},
                },
                "required": ["name", "english", "conclusion"],
                "additionalProperties": False,
            },
            **CONSTANT_DEFS, **VARIABLE_DEFS, **MIXFIX_DEFS,
        },
    }
    argument_schema = Inductive_RawAST
    construction_job_class = Inductive_Proof_Job
    evaluation_job_class = Inductive_Proof_Check
    valid_word, invalid_word = "valid definition", "invalid definition"     # the mark's words (§7) ...
    unverified_word = "unverified definition"                               # ... while a proof is owed

    english: str
    constants: tuple[Variable_With_Syntax, ...]    # each its name in the id grammar (COMMON.md §4)
    inductive_rules: tuple[Inductive_Rule, ...]
    fixed_parameters: tuple[IsaTerm, ...] | None   # recorded by the first evaluation that goes through, run again by
                                                   # the later ones (§1, §6)
    monos: Monos | None                     # recorded with them (§1, §6); carried with the outcome by an amend
    failed_obligation: str | None           # recorded by the construction (§7): the goal of the lemma its last run
                                            # did not prove

    def __init__(self, parent, state, english: str, constants: tuple[Variable_With_Syntax, ...],
                 inductive_rules: tuple[Inductive_Rule, ...], fixed_parameters: tuple[IsaTerm, ...] | None = None,
                 monos: Monos | None = None, failed_obligation: str | None = None):
        super().__init__(parent, state)
        self.english = english
        self.constants = constants
        self.name = "_and_".join(c.name.unicode for c in constants)    # `inductive_even_and_odd` (§9)
        self.inductive_rules = inductive_rules
        self.fixed_parameters = fixed_parameters
        self.monos = monos
        self.failed_obligation = failed_obligation

    @classmethod
    async def gen(cls, config, raw: Inductive_RawAST):
        """§4: the constants by `constants_of`, each name against the id
        grammar; the texts read normalised.  An amend's node has
        `fixed_parameters` None; `monos` and `failed_obligation` come from
        the replaced node exactly when the commit carries its outcome
        (§7), the two answering one question."""
        node = cls(config.parent, config.state, normalised(raw["english"]), constants_of(raw["constants"]),
                   tuple(replace(Inductive_Rule.of_image(r), english=normalised(r["english"]))
                         for r in raw["inductive_rules"]))
        old = config.replaces()
        if isinstance(old, Inductive) and node._carries_job_from(old):
            node.monos, node.failed_obligation = old.monos, old.failed_obligation
        return node

    def check_fields(self):
        """§4's field check, in its order: no two constants the same; no
        constant's type blank; each rule's name an identifier, no two the
        same; each rule's `for_any`."""
        for i, c in enumerate(self.constants):
            check_not_bound_twice(c.name, f"constants[{i}].name", [x.name for x in self.constants[:i]])
        for i, c in enumerate(self.constants):
            if c.type is None:
                raise InvalidField(f"constants[{i}].type", "must not be blank")
        for i, r in enumerate(self.inductive_rules):
            check_identifier(r.name, f"inductive_rules[{i}].name", [x.name for x in self.inductive_rules[:i]],
                             in_term=False)
        for i, r in enumerate(self.inductive_rules):
            check_variables(r.for_any, f"inductive_rules[{i}]")

    # --- the store (§1): the authored fields in the `unicode` spelling, and the recorded ones; every row read with
    #     `get`, so that a missing one is refused at start

    def to_store(self, rows):
        rows.put("english", self.english)
        rows.put("constants", [c.image() for c in self.constants])
        rows.put("inductive_rules", [r.image() for r in self.inductive_rules])
        rows.put("fixed_parameters",
                 [p.unicode for p in self.fixed_parameters] if self.fixed_parameters is not None else None)
        rows.put("monos", self.monos.image() if self.monos is not None else None)
        rows.put("failed_obligation", self.failed_obligation)

    @classmethod
    def from_store(cls, config, rows):
        fixed, monos = rows.get("fixed_parameters"), rows.get("monos")
        return cls(config.parent, config.state, rows.get("english"),
                   tuple(Variable_With_Syntax.of_image(c) for c in rows.get("constants")),
                   tuple(Inductive_Rule.of_image(r) for r in rows.get("inductive_rules")),
                   tuple(IsaTerm.from_agent(p) for p in fixed) if fixed is not None else None,
                   Monos.of_image(monos) if monos is not None else None, rows.get("failed_obligation"))

    # --- the obligations (§7)

    def owes_proof(self):
        return self.monos is not None and bool(self.monos.lemmas)

    def _failed_lemma(self) -> Mono_Lemma | None:
        """The record's lemma stating what the last run did not prove; None
        when the node records none (an error on no lemma) or the record no
        longer has it."""
        if self.failed_obligation is None or self.monos is None:
            return None
        return self.monos.lemma_stating(self.failed_obligation)

    def failed_assertion(self, shown_id):
        """§7: the lemma the last run did not prove, the node by its id."""
        lemma = self._failed_lemma()
        if lemma is None:
            return None
        return f"{monotone_clause(lemma.head, lemma.positions, lemma.type, 'is')}, as `{shown_id}` requires"

    def refutation_sentence(self, shown_id):
        """§7: the same lemma, refuted."""
        lemma = self._failed_lemma()
        if lemma is None:
            return None
        return f"{monotone_clause(lemma.head, lemma.positions, lemma.type, 'may not be')}, which `{shown_id}` requires"

    def owing_line(self):
        """While the line reads `unverified definition` (§7)."""
        return "The definition is unverified until the monotonicity is proven." if unverified(self) else None

    # --- the evaluation (§6)

    def goal_structure(self) -> Any:
        """§4: the constants as `Variable_With_Syntax`'s wire and each rule's
        conclusion, premises and `for_any`, each `IsaTerm` as its `ascii`:
        what decides the lemmas; not the rules' names, which no proof of a
        lemma can cite."""
        return ([c.wire() for c in self.constants],
                [(r.conclusion.ascii, [p.ascii for p in r.premises], [v.wire() for v in r.for_any])
                 for r in self.inductive_rules])

    def message(self) -> Any:
        """The definition as `TAT.Inductive.evaluate` unpacks it: `kind`, the
        rules' names, `goal_structure()`, the recorded fixed parameters and
        the recorded `monos`, each None to be decided (COMMON.md §5)."""
        return (self.kind, [r.name.ascii for r in self.inductive_rules], *self.goal_structure(),
                [p.ascii for p in self.fixed_parameters] if self.fixed_parameters is not None else None,
                self.monos.wire() if self.monos is not None else None)

    async def _eval_opr(self):
        """The callback with the input slot, the resulting slot and
        `message()` (§6): the messages make the node an obstacle, the
        records untouched; none records the parameters run and `monos`, and
        the status is `Ready` with the notice when there are variables for
        it."""
        messages, what = await isabelle_driver.call(
            self.forest().conversation, "TAT.Inductive.evaluate",
            (self.state.to_msgpack(), self.resulting_state().to_msgpack(), self.message()))
        if messages:
            return status_of_errors(messages)
        parameters, variables, monos = what
        self.fixed_parameters = tuple(IsaTerm.from_isabelle(p) for p in parameters)
        self.monos = Monos.of_wire(monos)
        if not variables:
            return READY_CLEAN
        return Ready((IsaTerm.from_agent(notice([IsaTerm.from_isabelle(v) for v in variables],
                                                [c.name for c in self.constants])),))

    # --- what it prints (§8) and emission (§5)

    def _fixed(self) -> tuple[IsaTerm, ...]:
        return self.fixed_parameters or ()

    def _for_any_less_fixed(self, rule: Inductive_Rule) -> list[Variable_With_Syntax]:
        """The rule's `for_any` less the fixed parameters, as `fixes_text`
        takes them."""
        fixed = self._fixed()
        return [Variable_With_Syntax(v.name, v.type, None) for v in rule.for_any if v.name not in fixed]

    def _predicates_text(self, write: Callable[[str | IsaTerm], str],
                         type_of: Callable[[IsaTerm], IsaTerm | None]) -> str:
        """The constants as `fixes_text` writes them, then `for` and the fixed
        parameters, each with `type_of`'s type, when there are any."""
        parameters = [Variable_With_Syntax(p, type_of(p), None) for p in self._fixed()]
        return " ".join(filter(None, (fixes_text(self.constants, write),
                                      "for " + fixes_text(parameters, write) if parameters else "")))

    def _rule_text(self, rule: Inductive_Rule, write: Callable[[str | IsaTerm], str], joiner: str) -> str:
        """A rule's line: its name, the conclusion, `if` and the premises,
        `for` and its `for_any` less the fixed parameters, each when there
        are any."""
        remaining = self._for_any_less_fixed(rule)
        return " ".join(filter(None, (
            f"{write(rule.name)}: {write(rule.conclusion)}",
            "if " + joiner.join(write(p) for p in rule.premises) if rule.premises else "",
            "for " + fixes_text(remaining, write) if remaining else "")))

    def print_fields(self, indent, out, mode, depth):
        """Under `Recall` alone (§8): at depths 0 to 2 the constants with the
        fixed parameters' names and the rules, one level deeper; at 0 also
        each rule's `english`, one level deeper still, and `english`; the
        stored text bare."""
        if mode is RECALL and depth <= 2:
            write = IsaTerm.to_unicode
            out.write(INDENT * (indent + 1) + self._predicates_text(write, lambda _: None) + "\n")
            for r in self.inductive_rules:
                out.write(INDENT * (indent + 1) + self._rule_text(r, write, " and ") + "\n")
                if depth == 0:
                    out.write(INDENT * (indent + 2) + r.english + "\n")
        if mode is RECALL and depth == 0:
            out.write(INDENT * indent + self.english + "\n")
        return False

    def _first_type(self, name: IsaTerm) -> IsaTerm | None:
        """The first type a rule's `for_any` gives the variable, or none."""
        return next((v.type for r in self.inductive_rules for v in r.for_any if v.name == name and v.type is not None),
                    None)

    def emit(self, indent, out):
        """§5: the `text` line; each lemma in `Theorem`'s long form with
        `proof_text()`; the command, the fixed parameters after `for` each
        with its first type, each rule with its `english` as a formal
        comment under it, then the `monos` line when there are facts; every
        piece of Isabelle text through the theory's `print_name`."""
        assert self.fixed_parameters is not None     # a node written is one an evaluation recorded (`can_emit`)
        assert self.monos is not None
        names = [c.name.unicode for c in self.constants]     # in the id grammar: one spelling
        emit_lines(indent, out, text_line(self.english, (self.kind.capitalize(), names)))
        write = self.enclosing(Theory).print_name
        for lemma in self.monos.lemmas:
            emit_lines(indent, out, long_form("lemma", lemma.name, lemma.variables, (), lemma.statement,
                                              self.proof_text(), write))
        lines = [f"{self.kind} {self._predicates_text(write, self._first_type)} where"]
        for i, r in enumerate(self.inductive_rules):
            lines.append(("  " if i == 0 else "| ") + self._rule_text(r, write, " "))
            lines.append(f"    ―{english_cartouche(r.english)}")
        if facts := self.monos.facts():
            lines.append("monos " + " ".join(write(f) for f in facts))
        emit_lines(indent, out, "\n".join(lines))
        return indent
