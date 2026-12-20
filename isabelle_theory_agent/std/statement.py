"""The statement (node_classes/THEOREM.md §2, §3; COMMON.md §4): the schema
definitions `Variable` and `Statement`, which every class stating
something shares, so that the `edit` schema merges one definition
(PLUGIN_SYSTEM §5), and `Attributes`, the marks a lemma or a concept's
axiom puts on its fact;
the argument declarations a `gen` reads them through; `Statement`, what a
node keeps of one, with its reader, which judges nothing, and its check
under the field's path — `statement` for a `Theorem`, `assumes[i].statement`
for a concept's axiom, `inductive_rules[i].statement` for an `Inductive`'s
rule —; the names a lemma gives the premises of the second form; the
statement as the agent reads it; and the text of a command's item with its
premises and variables, an `Inductive`'s rule or a `Define`'s equation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, NotRequired, TypedDict, cast

from Isabelle_RPC_Host.unicode import IsaTerm, is_identifier

from ..model import INDENT, JSON_Schema, print_name, string_token
from ..prose import _comments_translated
from .common import (
    TERM_DESCRIPTION, TYPE_DESCRIPTION, Variable_With_Syntax, check_identifier, check_structure_marks, concept_predicate,
    fixes_text, normalised)

VARIABLE_DEFS: dict[str, JSON_Schema] = {
    "Variable": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "type": {"type": "string", "description": TYPE_DESCRIPTION},
        },
        "required": ["name"],
        "additionalProperties": False,
    },
}

STRUCTURE_FIELDS: dict[str, JSON_Schema] = {
    "structure": {"type": "string", "description": "an Isabelle/HOL term"},
    "concept": {"type": "string", "description": "with its type arguments, e.g. `'a group`"},
}

STATEMENT_DEFS: dict[str, JSON_Schema] = {
    **VARIABLE_DEFS,
    "Statement": {
        "type": "object",
        "properties": {
            "english": {"type": "string", "description": "the statement in English"},
            "for_any": {"type": "array", "items": {"$ref": "#/$defs/Variable"},
                        "description": "universally quantified variables to fix"},
            "premises": {"type": "array", "items": {"anyOf": [
                {"type": "object",
                 "properties": {"name": {"type": "string"},
                                "term": {"type": "string", "description": TERM_DESCRIPTION}},
                 "required": ["term"], "additionalProperties": False},
                {"type": "object",
                 "description": "assumes that a structure belongs to a concept and activates its"
                                " concept-parameterized syntax",
                 "properties": {"name": {"type": "string"}, **STRUCTURE_FIELDS},
                 "required": list(STRUCTURE_FIELDS), "additionalProperties": False},
            ]}},
            "conclusion": {"type": "string", "description": TERM_DESCRIPTION},
        },
        "required": ["english", "conclusion"],
        "additionalProperties": False,
    },
}

ATTRIBUTES_DEFS: dict[str, JSON_Schema] = {
    "Attributes": {
        "type": "object",
        "properties": {
            "simp": {"type": "boolean", "description": "declares a simplification rule"},
            "concept_rule": {
                "type": "object",
                "description": "use this rule to augment Isabelle's automated reasoning about concepts."
                               " Effective only on lemmas, theorems, corollaries and propositions; ignored"
                               " elsewhere.",
                "properties": {
                    "safe": {"type": "boolean",
                             "description": "whether applying the rule loses no information, as with `intro!`"}},
                "required": ["safe"],
                "additionalProperties": False},
            "cong_rule": {
                "type": "string",
                "description": "declares a congruence rule or an entailment between relations. Argument: the"
                               " relation as an Isabelle/HOL term, e.g. `λx y. [x = y] (mod p)`"},
        },
        "additionalProperties": False,
    },
}

class Variable_RawAST(TypedDict):
    name: str
    type: NotRequired[str]


class Premise_RawAST(TypedDict):
    name: NotRequired[str]
    term: str


class Structure_Premise_RawAST(TypedDict):
    name: NotRequired[str]
    structure: str
    concept: str


class Statement_RawAST(TypedDict):
    english: str
    for_any: NotRequired[list[Variable_RawAST]]
    premises: NotRequired[list[Premise_RawAST | Structure_Premise_RawAST]]
    conclusion: str


class Concept_Rule_RawAST(TypedDict):
    safe: bool


class Attributes_RawAST(TypedDict):
    simp: NotRequired[bool]
    concept_rule: NotRequired[Concept_Rule_RawAST]
    cong_rule: NotRequired[str]


def _text(raw: str) -> IsaTerm:
    return IsaTerm.from_agent(normalised(raw))


@dataclass(frozen=True)
class Variable:
    name: IsaTerm
    type: IsaTerm | None            # None when untyped: fixed bare (THEOREM.md §5)

    def image(self) -> dict[str, Any]:
        """The store's row, in the `unicode` spelling: no `type` key when
        untyped."""
        return {"name": self.name.unicode, **({"type": self.type.unicode} if self.type is not None else {})}

    def wire(self) -> tuple[str, str | None]:
        """The variable as the ML halves read it: the name and the type in
        `ascii`, None when untyped."""
        return (self.name.ascii, self.type.ascii if self.type is not None else None)


@dataclass(frozen=True)
class Premise:
    """A premise of the ordinary form (THEOREM.md §2): its name, None when
    left out, and its term."""
    name: IsaTerm | None
    term: IsaTerm

    def proposition(self) -> IsaTerm:
        """What the premise states, its term."""
        return self.term

    def image(self) -> dict[str, Any]:
        return {**({"name": self.name.unicode} if self.name is not None else {}), "term": self.term.unicode}


@dataclass(frozen=True)
class Structure_Premise:
    """A premise of the second form (THEOREM.md §2): its name, None when
    left out, the structure and the concept, each as written."""
    name: IsaTerm | None
    structure: IsaTerm
    concept: IsaTerm

    @classmethod
    def of_image(cls, raw: Structure_Premise_RawAST) -> Structure_Premise:
        """A statement's premise or an additional structure of `concept_syntax`."""
        return cls(_text(raw["name"]) if "name" in raw else None, _text(raw["structure"]), _text(raw["concept"]))

    def predicate(self) -> str:
        """The concept's predicate, the name of the type constructor written
        last in `concept`, `comm_group` of `'a comm_group`; the whole text
        where none is written last, which Isabelle refuses."""
        return concept_predicate(self.concept.unicode) or self.concept.unicode

    def proposition(self) -> IsaTerm:
        """What the premise states: the predicate of the structure held to
        the type written in `concept`, `comm_group (G :: 'a comm_group)`."""
        return IsaTerm.from_agent(f"{self.predicate()} ({self.structure.unicode} :: {self.concept.unicode})")

    def marked(self) -> str:
        """The proposition with the mark after it, as an axiom's
        proposition writes it in the file (CONCEPT.md §5)."""
        return f"{self.proposition().unicode} ⟦structure⟧"

    def image(self) -> dict[str, Any]:
        return {**({"name": self.name.unicode} if self.name is not None else {}),
                "structure": self.structure.unicode, "concept": self.concept.unicode}


Any_Premise = Premise | Structure_Premise


def premise_text(name: IsaTerm | None, premise: Any_Premise,
                 write: Callable[[str | IsaTerm], str], mark: str) -> str:
    """Use the written premise name for display and the name from `premise_names` for emission."""
    head = f"{write(name)}: " if name is not None else ""
    suffix = f" {mark}" if isinstance(premise, Structure_Premise) else ""
    return head + write(premise.proposition()) + suffix


@dataclass(frozen=True)
class Statement:
    """A `Statement` as the node holds it (THEOREM.md §2): every piece of
    Isabelle text an `IsaTerm`, normalised by its reader."""
    english: str
    for_any: tuple[Variable, ...]
    premises: tuple[Any_Premise, ...]
    conclusion: IsaTerm

    def structure_premises(self) -> tuple[Structure_Premise, ...]:
        """The premises of the second form, in their order."""
        return tuple(p for p in self.premises if isinstance(p, Structure_Premise))

    def premise_names(self) -> tuple[IsaTerm | None, ...]:
        """The name each premise is written with in a lemma (THEOREM.md §5):
        the written one; for a premise of the second form without one, the
        first of its base, the base with `1`, with `2`, … that no other
        premise holds, written or made before it — the base the predicate's
        last part, then `_` and the structure where the structure is one
        identifier, `comm_group_G`; None for an ordinary premise without
        one."""
        taken = {p.name.ascii for p in self.premises if p.name is not None}
        names: list[IsaTerm | None] = []
        for p in self.premises:
            if p.name is not None or isinstance(p, Premise):
                names.append(p.name)
                continue
            base = IsaTerm.from_agent(p.predicate().rsplit(".", 1)[-1]).ascii
            if is_identifier(p.structure.ascii):
                base += "_" + p.structure.ascii
            name, index = base, 0
            while name in taken:
                index += 1
                name = f"{base}{index}"
            taken.add(name)
            names.append(IsaTerm.from_agent(name))
        return tuple(names)

    def structure(self) -> Any:
        """The statement as structure, each `IsaTerm` as its `ascii`:
        `Theorem`'s `goal_structure()` (THEOREM.md §4, §6), `english` aside —
        each premise its name as `premise_names` gives it or None, its
        proposition, and whether it is of the second form."""
        return ([v.wire() for v in self.for_any],
                [(n.ascii if n is not None else None, p.proposition().ascii, isinstance(p, Structure_Premise))
                 for n, p in zip(self.premise_names(), self.premises)],
                self.conclusion.ascii)

    def lines(self) -> list[str]:
        """The statement as the agent reads it (THEOREM.md §8): the
        conclusion alone, as written; `if` and the premises, one a line,
        aligned, each after its written name, a premise of the second form
        its proposition and `⟦structure⟧`; one `for` line, the variables
        joined by `and`; every premise, name and type through
        `print_name`; no `if` without premises, no `for` without
        variables."""
        premises = [premise_text(p.name, p, print_name, "⟦structure⟧") for p in self.premises]
        return if_for_lines(self.conclusion.unicode, premises, self.for_any, print_name)

    def recalled(self, name: IsaTerm, marks: str | None = None) -> list[str]:
        """An item that is a name and this statement, a concept's axiom or an
        inductive rule, as `recall` shows it (CONCEPT.md §8, INDUCTIVE.md
        §8): the name, the marks after a space where there are any
        (`Attributes.text`), `: ` and the first of `lines`, the rest and
        `english` one level deeper."""
        first, *rest = self.lines()
        head = print_name(name) + (f" {marks}" if marks else "")
        return [f"{head}: {first}", *(INDENT + line for line in [*rest, self.english])]

    def image(self) -> dict[str, Any]:
        """The store's row, in the `unicode` spelling (THEOREM.md §2)."""
        return {"english": self.english,
                "for_any": [v.image() for v in self.for_any],
                "premises": [p.image() for p in self.premises],
                "conclusion": self.conclusion.unicode}

    @classmethod
    def of_image(cls, image: Statement_RawAST) -> Statement:
        """The reader of a statement, the construct's or a stored image's:
        its Isabelle texts normalised, `for_any` by `variables_of`, a list
        left out empty, a premise told by its `term`; `english` as given,
        which `statement_of` normalises for a construct.  Judges nothing."""
        def premise(raw: Premise_RawAST | Structure_Premise_RawAST) -> Any_Premise:
            if "term" in raw:
                term = cast(Premise_RawAST, raw)["term"]
                return Premise(_text(raw["name"]) if "name" in raw else None, _text(term))
            return Structure_Premise.of_image(raw)
        return cls(image["english"], variables_of(image.get("for_any", [])),
                   tuple(premise(p) for p in image.get("premises", [])), _text(image["conclusion"]))


@dataclass(frozen=True)
class Attributes:
    """The agent's marks on a fact it states (THEOREM.md §2): `simp`;
    `concept_rule`'s `safe`, None without the mark; `cong_rule`'s
    relation as written, None without the mark."""
    simp: bool = False
    concept_rule: bool | None = None
    cong_rule: IsaTerm | None = None

    @classmethod
    def of_image(cls, image: Attributes_RawAST | None) -> Attributes:
        """The reader of the field, the construct's or a stored image's, None
        when left out: the relation normalised.  Judges nothing."""
        image = image or {}
        return cls(image.get("simp", False),
                   image["concept_rule"]["safe"] if "concept_rule" in image else None,
                   IsaTerm.from_agent(normalised(image["cong_rule"])) if "cong_rule" in image else None)

    def image(self) -> Attributes_RawAST | None:
        """The store's row, in the `unicode` spelling: a mark not set left
        out, None for none."""
        image: Attributes_RawAST = {}
        if self.simp:
            image["simp"] = True
        if self.concept_rule is not None:
            image["concept_rule"] = {"safe": self.concept_rule}
        if self.cong_rule is not None:
            image["cong_rule"] = self.cong_rule.unicode
        return image or None

    def wire(self) -> tuple[bool, bool | None, str | None]:
        """The marks as the ML halves read them, the relation in `ascii` with
        its formal comments translated: the attribute recorded from it is
        what the file carries (COMPILATION.md §3; THEOREM.md §5)."""
        return (self.simp, self.concept_rule,
                _comments_translated(self.cong_rule.ascii) if self.cong_rule is not None else None)

    def text(self) -> str | None:
        """The marks as the agent reads them (THEOREM.md §8): in brackets, in
        the schema's order, `simp`, `safe concept_rule` or `unsafe
        concept_rule`, `cong_rule` and the relation as Isabelle's string
        token; None for none."""
        words = [*(["simp"] if self.simp else []),
                 *([f"{'safe' if self.concept_rule else 'unsafe'} concept_rule"] if self.concept_rule is not None else []),
                 *([f"cong_rule {string_token(self.cong_rule.unicode)}"] if self.cong_rule is not None else [])]
        return f"[{', '.join(words)}]" if words else None


def variables_of(raw: Sequence[Variable_RawAST]) -> tuple[Variable, ...]:
    """A `for_any` list, the construct's or a stored image's, each name and
    type normalised, an empty type none (COMMON.md §4).  Judges nothing."""
    variables: list[Variable] = []
    for v in raw:
        type_ = normalised(v.get("type", ""))
        variables.append(Variable(IsaTerm.from_agent(normalised(v["name"])), IsaTerm.from_agent(type_) if type_ else None))
    return tuple(variables)


def variables_text(variables: Sequence[Variable], write: Callable[[str | IsaTerm], str]) -> str:
    """The variables as `fixes_text` writes them: joined by `and`, a typed
    one `x :: <type>`."""
    return fixes_text([Variable_With_Syntax(v.name, v.type, None) for v in variables], write)


def if_for_text(proposition: str, premises: Sequence[str], variables: Sequence[Variable],
                write: Callable[[str | IsaTerm], str]) -> str:
    """A command's item that states its premises and its variables:
    `<proposition> if <premises> for <variables>`, the proposition and the
    premises as given, `if` and `for` each when there are any."""
    return " ".join(filter(None, (proposition, "if " + " ".join(premises) if premises else "",
                                  "for " + variables_text(variables, write) if variables else "")))


def if_for_lines(proposition: str, premises: Sequence[str], variables: Sequence[Variable],
                 write: Callable[[str | IsaTerm], str]) -> list[str]:
    """`if_for_text`'s item on lines (THEOREM.md §8): the proposition; `if`
    and the premises, one a line, aligned; one `for` line.  A caller
    listing several items indents the lines after the first."""
    return [proposition, *(("if " if i == 0 else "   ") + p for i, p in enumerate(premises)),
            *(["for " + variables_text(variables, write)] if variables else [])]


def check_variables(variables: Sequence[Variable], path: str) -> None:
    """The `for_any` check (COMMON.md §4; THEOREM.md §4), under
    `<path>.for_any[j].name`: each name an Isabelle identifier on its
    `ascii` form, not ending with an underscore, no two the same."""
    for j, v in enumerate(variables):
        check_identifier(v.name, f"{path}.for_any[{j}].name", [x.name for x in variables[:j]], in_term=True)


def statement_of(raw: Statement_RawAST) -> Statement:
    """The construct's statement as the node holds it (THEOREM.md §2): read
    by `Statement.of_image`, its `english` normalised.  Judges nothing."""
    return replace(Statement.of_image(raw), english=normalised(raw["english"]))


def check_statement(statement: Statement, path: str) -> None:
    """THEOREM.md §4's check of a statement under the field's `path`: its
    `for_any` by `check_variables`; every written premise name an Isabelle
    identifier, which may end with an underscore, no two the same; then no
    term writing the structure mark (COMMON.md §4), the premises' terms in
    order, then the conclusion."""
    check_variables(statement.for_any, path)
    written = [(i, p.name) for i, p in enumerate(statement.premises) if p.name is not None]
    for k, (i, name) in enumerate(written):
        check_identifier(name, f"{path}.premises[{i}].name", [n for _, n in written[:k]], in_term=False)
    for i, p in enumerate(statement.premises):
        if isinstance(p, Premise):
            check_structure_marks(p.term, f"{path}.premises[{i}].term", "premise")
    check_structure_marks(statement.conclusion, f"{path}.conclusion", "statement")
