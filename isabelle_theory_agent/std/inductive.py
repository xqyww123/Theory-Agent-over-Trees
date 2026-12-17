"""`Inductive`, the node class of the plugin `Isabelle_Std` for predicates
defined by rules (node_classes/INDUCTIVE.md): `inductive`, the least
predicates satisfying the rules, or `coinductive`, the greatest consistent
with them; each rule a name and a `Statement`, the premises of the form
`{structure, concept}` that begin every rule making the command's bracket;
the `for` clause decided by the evaluation and recorded as
`fixed_parameters`; the monotonicity facts a rule needs beyond Isabelle's
own set supplied by the evaluation and recorded as `monos` — a function's
definition equation, or a lemma, a proof obligation proved by one AoA call
under the task of this module and replayed by the proof check."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Annotated, Any, Literal, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm
from IsaMini.AoA.model import Role_Major
from IsaMini.AoA.task import StdTask, aoa_task

from .. import isabelle_driver
from ..exceptions import InvalidField, ordinal, series
from ..jobs import Failed, Succeeded
from ..model import INDENT, NON_EMPTY, READY_CLEAN, RECALL, Leaf, Ready, Theory, emit_lines, status_of_errors
from ..plugin import TAT_node
from .common import (
    CONSTANT_DEFS, MIXFIX_DEFS, Defining_Constants, Proof_Check, Proof_Job, Variable_With_Syntax,
    VariableWithSyntax_RawAST, check_identifier, check_not_bound_twice, constants_of, constructions_from_wire,
    english_cartouche, fixes_text, normalised, proof_wire, text_line, unverified)
from .concept import Concept
from .statement import (
    STATEMENT_DEFS, Any_Premise, Statement, Statement_RawAST, Structure_Premise, Variable, check_statement,
    statement_of)
from .theorem import long_form

KINDS = ("inductive", "coinductive")


class InductiveRule_RawAST(TypedDict):
    name: str
    statement: Statement_RawAST


class Inductive_RawAST(TypedDict):
    kind: Literal["inductive", "coinductive"]
    english: str
    constants: Annotated[list[VariableWithSyntax_RawAST], NON_EMPTY]
    inductive_rules: Annotated[list[InductiveRule_RawAST], NON_EMPTY]


@dataclass(frozen=True)
class Inductive_Rule:
    """A rule as the node holds it (§1): its name, and its statement, the
    premises of which have no names."""
    name: IsaTerm
    statement: Statement

    def image(self) -> dict[str, Any]:
        """The store's row, the construct's shape in the `unicode` spelling."""
        return {"name": self.name.unicode, "statement": self.statement.image()}

    @classmethod
    def of_image(cls, image: dict[str, Any]) -> Inductive_Rule:
        return cls(IsaTerm.from_agent(image["name"]), Statement.of_image(image["statement"]))


def rule_of(raw: InductiveRule_RawAST) -> Inductive_Rule:
    """The construct's rule as the node holds it (§2): its name normalised,
    its statement by `statement_of`, the names of its premises dropped.
    Judges nothing."""
    statement = statement_of(raw["statement"])
    return Inductive_Rule(IsaTerm.from_agent(normalised(raw["name"])),
                          replace(statement, premises=tuple(replace(p, name=None) for p in statement.premises)))


class Rules_Begin_Differently(InvalidField):
    """§4's refusal of the rules, by their indices, whose `premises` do not
    begin with `first`, the node's structure premises: one sentence for
    them all."""

    def __init__(self, rules: Sequence[int], first: Sequence[Structure_Premise]):
        self.fields = [f"inductive_rules[{i}].statement.premises" for i in rules]
        written = " ".join(f"`{json.dumps(p.image(), ensure_ascii=False)}`" for p in first)
        super().__init__(self.fields[0], f"must begin with {written}: every rule must begin its premises with the same"
                                         " `{structure, concept}` premises in the same order")

    def _cause(self) -> str:
        return (f"The field{'' if len(self.fields) == 1 else 's'} {series([f'`{f}`' for f in self.fields], 'and')}"
                f" {self.reason}.")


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

    def facts(self, write: Callable[[str | IsaTerm], str], in_concept: bool) -> list[str]:
        """The facts as the command's `monos` clause cites them (§5), each
        name through `write`, in record order, the equations first; inside a
        `Concept` a lemma in its local form, by the attribute `of_concept`."""
        local = "[of_concept]" if in_concept else ""
        return [*map(write, self.equations), *(write(lemma.name) + local for lemma in self.lemmas)]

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
class Inductive(Defining_Constants, Leaf):
    construct_schema = {
        "type": "object",
        "description": "inductive/coinductive predicate definition: defining the predicate as the least one that"
                       " satisfies the provided inductive rules, or the greatest one consistent with the provided"
                       " coinductive rules. Example: inductive star :: \"('a ⇒ 'a ⇒ bool) ⇒ 'a ⇒ 'a ⇒ bool\" where"
                       " refl: \"star r x x\" for r x | step: \"star r x z\" if \"r x y\" \"star r y z\" for r x y z",
        "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "english": {"type": "string", "description": "what is defined, in English"},
            "constants": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/Constant"},
                          "description": "the predicates defined; several for mutually inductive predicates"},
            "inductive_rules": {"type": "array", "minItems": 1,
                                "items": {"type": "object",
                                          "properties": {
                                              "name": {"type": "string",
                                                       "description": "the rule's name. Example: step"},
                                              "statement": {"$ref": "#/$defs/Statement"}},
                                          "required": ["name", "statement"], "additionalProperties": False},
                                "description": "Example: the above \"step\". If a rule has `{structure, concept}`"
                                               " premises, every rule must begin its premises with the same ones in the"
                                               " same order. An optimization: when an argument of the predicates is"
                                               " unchanged throughout the rules, such as the `r` in `star r x y`, make"
                                               " it the first argument under the same name in every rule."},
        },
        "required": ["kind", "english", "constants", "inductive_rules"],
        "additionalProperties": False,
        "$defs": {**CONSTANT_DEFS, **STATEMENT_DEFS, **MIXFIX_DEFS},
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
    subscript_syntaxes: tuple[IsaTerm | None, ...] | None    # recorded by every evaluation that goes through (§6)

    def __init__(self, parent, state, english: str, constants: tuple[Variable_With_Syntax, ...],
                 inductive_rules: tuple[Inductive_Rule, ...], fixed_parameters: tuple[IsaTerm, ...] | None = None,
                 monos: Monos | None = None, failed_obligation: str | None = None,
                 subscript_syntaxes: tuple[IsaTerm | None, ...] | None = None):
        super().__init__(parent, state)
        self.english = english
        self.constants = constants
        self.name = "_and_".join(c.name.unicode for c in constants)    # `inductive_even_and_odd` (§9)
        self.inductive_rules = inductive_rules
        self.fixed_parameters = fixed_parameters
        self.monos = monos
        self.failed_obligation = failed_obligation
        self.subscript_syntaxes = subscript_syntaxes

    @classmethod
    async def gen(cls, config, raw: Inductive_RawAST):
        """§4: the constants by `constants_of`, each name against the id
        grammar; the texts read normalised.  An amend's node has
        `fixed_parameters` and `subscript_syntaxes` None; `monos` and
        `failed_obligation` come from
        the replaced node exactly when the commit carries its outcome
        (§7), the two answering one question."""
        node = cls(config.parent, config.state, normalised(raw["english"]), constants_of(raw["constants"]),
                   tuple(rule_of(r) for r in raw["inductive_rules"]))
        old = config.replaces()
        if isinstance(old, Inductive) and node._carries_job_from(old):
            node.monos, node.failed_obligation = old.monos, old.failed_obligation
        return node

    def check_fields(self):
        """§4's field check, in its order: no two constants the same; no
        constant's type blank; each rule's name an identifier, no two the
        same; each rule's statement; every rule's premises beginning with
        the node's structure premises."""
        for i, c in enumerate(self.constants):
            check_not_bound_twice(c.name, f"constants[{i}].name", [x.name for x in self.constants[:i]])
        for i, c in enumerate(self.constants):
            if c.type is None:
                raise InvalidField(f"constants[{i}].type", "must not be blank")
        for i, r in enumerate(self.inductive_rules):
            check_identifier(r.name, f"inductive_rules[{i}].name", [x.name for x in self.inductive_rules[:i]],
                             in_term=False)
        for i, r in enumerate(self.inductive_rules):
            check_statement(r.statement, f"inductive_rules[{i}].statement")
        first = self.structure_premises()
        others = [i for i, r in enumerate(self.inductive_rules) if r.statement.premises[:len(first)] != first]
        if others:
            raise Rules_Begin_Differently(others, first)

    def structure_premises(self) -> tuple[Structure_Premise, ...]:
        """The premises of the form `{structure, concept}` every rule begins
        with (§4), the structures of the command's bracket: the longest of
        the rules' own lists, the first rule's among equals — a rule's list
        its premises of the form, each once, in order."""
        return max((tuple(dict.fromkeys(r.statement.structure_premises())) for r in self.inductive_rules), key=len)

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
        rows.put("subscript_syntaxes", [s.unicode if s is not None else None for s in self.subscript_syntaxes]
                 if self.subscript_syntaxes is not None else None)

    @classmethod
    def from_store(cls, config, rows):
        fixed, monos, syntaxes = rows.get("fixed_parameters"), rows.get("monos"), rows.get("subscript_syntaxes")
        return cls(config.parent, config.state, rows.get("english"),
                   tuple(Variable_With_Syntax.of_image(c) for c in rows.get("constants")),
                   tuple(Inductive_Rule.of_image(r) for r in rows.get("inductive_rules")),
                   tuple(IsaTerm.from_agent(p) for p in fixed) if fixed is not None else None,
                   Monos.of_image(monos) if monos is not None else None, rows.get("failed_obligation"),
                   tuple(IsaTerm.from_agent(s) if s is not None else None for s in syntaxes)
                   if syntaxes is not None else None)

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
        """§4: the constants as `Variable_With_Syntax`'s wire; the structure
        premises, each its structure and its concept; each rule's
        conclusion, its premises' propositions and its `for_any` — each
        `IsaTerm` as its `ascii`: what decides the lemmas; not the rules'
        names, which no proof of a lemma can cite."""
        return ([c.wire() for c in self.constants],
                [(p.structure.ascii, p.concept.ascii) for p in self.structure_premises()],
                [(r.statement.conclusion.ascii, [p.proposition().ascii for p in r.statement.premises],
                  [v.wire() for v in r.statement.for_any])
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
        records untouched; none records the parameters run, `monos` and the
        constants' subscript syntaxes, and the status is `Ready` with the
        notice when there are variables for it."""
        messages, what = await isabelle_driver.call(
            self.forest().conversation, "TAT.Inductive.evaluate",
            (self.state.to_msgpack(), self.resulting_state().to_msgpack(), self.message()))
        if messages:
            return status_of_errors(messages)
        parameters, variables, monos, syntaxes = what
        self.fixed_parameters = tuple(IsaTerm.from_isabelle(p) for p in parameters)
        self.monos = Monos.of_wire(monos)
        self.subscript_syntaxes = tuple(IsaTerm.from_isabelle(s) if s is not None else None for s in syntaxes)
        if not variables:
            return READY_CLEAN
        return Ready((IsaTerm.from_agent(notice([IsaTerm.from_isabelle(v) for v in variables],
                                                [c.name for c in self.constants])),))

    # --- what it prints (§8) and emission (§5)

    def _rule_text(self, rule: Inductive_Rule, variables: Sequence[Variable], write: Callable[[str | IsaTerm], str],
                   premise: Callable[[Any_Premise], str], joiner: str) -> str:
        """A rule's line: its name, the conclusion, `if` and the premises,
        each as `premise` writes it, `for` and `variables`, each when there
        are any."""
        premises = rule.statement.premises
        fixes = [Variable_With_Syntax(v.name, v.type, None) for v in variables]
        return " ".join(filter(None, (
            f"{write(rule.name)}: {write(rule.statement.conclusion)}",
            "if " + joiner.join(premise(p) for p in premises) if premises else "",
            "for " + fixes_text(fixes, write) if fixes else "")))

    def shows_every_field(self, mode, depth):
        """Under `recall` at depth 0 alone (§8): deeper the `english` texts
        are left out."""
        return super().shows_every_field(mode, depth) and depth == 0

    def print_fields(self, indent, out, mode, depth):
        """§8: the constants with their subscript syntaxes, one level
        deeper; under `Recall` the rules, each with its whole `for_any`;
        `english`, at a quickview's focus and at depth 0, where each rule's
        `english` stands one level deeper than its rule; nothing below depth
        2.  The stored text bare, a premise of the form `{structure,
        concept}` with its mark."""
        if mode is RECALL and depth > 2:
            return False
        out.write(INDENT * (indent + 1) + self.constants_recall() + "\n")
        if mode is RECALL:
            def premise(p: Any_Premise) -> str:
                return p.marked() if isinstance(p, Structure_Premise) else p.term.unicode
            for r in self.inductive_rules:
                out.write(INDENT * (indent + 1)
                          + self._rule_text(r, r.statement.for_any, IsaTerm.to_unicode, premise, " and ") + "\n")
                if depth == 0:
                    out.write(INDENT * (indent + 2) + r.statement.english + "\n")
        if mode is not RECALL or depth == 0:
            out.write(INDENT * indent + self.english + "\n")
        return False

    def _first_type(self, name: IsaTerm) -> IsaTerm | None:
        """The first type a rule's `for_any` gives the variable, or none."""
        return next((v.type for r in self.inductive_rules for v in r.statement.for_any
                     if v.name == name and v.type is not None), None)

    def emit(self, indent, out):
        """§5: the `text` line; each lemma in `Theorem`'s long form with
        `proof_text()`; the command, the fixed parameters after `for` each
        with its first type, the bracket on its own line when there are
        structure premises, each rule, its `for_any` less the fixed
        parameters, with its `english` as a formal comment under it, then
        the `monos` line when there are facts, inside a `Concept` a lemma in
        its local form; every piece of Isabelle text through the theory's
        `print_name`."""
        assert self.fixed_parameters is not None     # a node written is one an evaluation recorded (`can_emit`)
        assert self.monos is not None
        names = [c.name.unicode for c in self.constants]     # in the id grammar: one spelling
        emit_lines(indent, out, text_line(self.english, (self.kind.capitalize(), names)))
        write = self.enclosing(Theory).print_name
        for lemma in self.monos.lemmas:
            emit_lines(indent, out, long_form("lemma", lemma.name, lemma.variables, (), lemma.statement,
                                              self.proof_text(), write))
        parameters = [Variable_With_Syntax(p, self._first_type(p), None) for p in self.fixed_parameters]
        lines = [" ".join([self.kind, fixes_text(self.constants, write),
                           *(["for " + fixes_text(parameters, write)] if parameters else []), "where"])]
        if structures := self.structure_premises():
            lines.append("  (structure " + " and ".join(f"{write(p.structure)} :: {write(p.concept)}"
                                                        for p in structures) + ")")
        for i, r in enumerate(self.inductive_rules):
            remaining = [v for v in r.statement.for_any if v.name not in self.fixed_parameters]
            lines.append(("  " if i == 0 else "| ")
                         + self._rule_text(r, remaining, write, lambda p: write(p.proposition()), " "))
            lines.append(f"    ―{english_cartouche(r.statement.english)}")
        if facts := self.monos.facts(write, self.nearest(Concept) is not None):
            lines.append("monos " + " ".join(facts))
        emit_lines(indent, out, "\n".join(lines))
        return indent
