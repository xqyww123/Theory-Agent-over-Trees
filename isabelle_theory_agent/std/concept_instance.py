"""`ConceptInstance` and `ConceptFamily`, the node classes of the plugin
`Isabelle_Std` for the instances of a concept
(node_classes/CONCEPT_INSTANCE.md): `concept_instance`, which defines an
instance and leaves to be proved that it satisfies the concept — a leaf
with a proof obligation —, and `concept_family`, which declares a name
under which instances are defined from general to specific, a leaf."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Literal, NotRequired, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm

from .. import isabelle_driver
from ..exceptions import InvalidField, InvalidName, series
from ..model import INDENT, Leaf, Theory, emit_lines, print_name, status_of_errors
from ..plugin import TAT_node
from .common import (
    MOVE_IT_OUT, REFUTE, Proof_Job, Proof_Obligation, check_dotted_name, check_structure_marks, concept_predicate,
    id_name, is_id_name, normalised, require_id_name, text_line, unverified)
from .concept import COMPONENT_SPEC_DEFS, Component_Spec, ComponentSpec_RawAST, constants_notice
from .lifting_context import LiftingContext
from .section import Section
from .statement import (
    PREMISE_DEFS, VARIABLE_DEFS, Any_Premise, Premise_RawAST, Structure_Premise_RawAST, Variable, Variable_RawAST,
    check_premises, check_variables, concept_fields, premise_names, premise_text, premise_wire, premises_of,
    variables_of, variables_text)

KINDS = ("concept_instance",)
FAMILY_KINDS = ("concept_family",)
INHERIT = "inherit from family"             # `where` as a string (§2)
OWING_LINE = "The instance is unverified until it is proven to satisfy the concept."


# --- the instance

class ConceptInstance_RawAST(TypedDict):
    kind: Literal["concept_instance"]
    english: str
    name: str
    concept: str
    parameters: NotRequired[list[Variable_RawAST]]
    conditions: NotRequired[list[Premise_RawAST | Structure_Premise_RawAST]]
    where: list[ComponentSpec_RawAST] | Literal["inherit from family"]


class Unknown_Concept(InvalidField):
    """`gen`'s refusal of a `concept` that does not end with a name (§4)."""

    def __init__(self, concept: IsaTerm):
        super().__init__("concept", "")
        self.concept_text = concept

    def _cause(self) -> str:
        return f"`{self.concept_text.unicode}` is not a known concept."


def concept_part(concept: IsaTerm) -> str | None:
    """§4: the concept's part of the id, `group` of `int Group.group`: the type
    constructor written last without its qualifier, in an id's letters; None
    where the text does not end with a name."""
    constructor = concept_predicate(concept.unicode)
    return id_name(IsaTerm.from_agent(constructor.rpartition(".")[2])) if constructor is not None else None


def instance_notice(constant: Any, shared: Any) -> str:
    """§6's notice from what the evaluation yielded: the constant defined, as
    `constants_notice` reads one; or, for a member that defines none, its
    concept, the concept whose type that one shares and the member whose
    constant is used."""
    if constant is not None:
        return "\n".join(constants_notice([constant]))
    concept, owner, member = shared
    return f"Defined no constant: `{concept}` shares the type of `{owner}`, so `{member}` is used."


def closed_notice(names: Sequence[str]) -> str:
    """§6's notice of the conditions in which no parameter occurs."""
    return f"No parameter occurs in the condition{'' if len(names) == 1 else 's'} {series([f'`{n}`' for n in names], 'and')}."


class ConceptInstance_Proof_Job(Proof_Job):
    """`ConceptInstance`'s proof construction (§7): `Proof_Job`'s, but for the
    header of a failure under the node, which names the instance; the
    notification names the node."""

    def failure_header(self, failure):
        node = self.node
        assert isinstance(node, ConceptInstance) and node.full_name is not None   # a goal was opened, here or on
                                                                                 # the node the outcome comes from
        if failure.kind == REFUTE:
            return f"{node.refutation_sentence(node.full_name)}:"
        return f"Failed to prove that `{node.full_name}` satisfies the concept:"


@TAT_node
class ConceptInstance(Proof_Obligation, Leaf):
    construct_schema = {
        "type": "object",
        "description": "Defines an instance of a concept as a constant/function",
        "properties": {
            "kind": {"const": "concept_instance"},
            "english": {"type": "string", "description": "what is defined, in English"},
            "name": {"type": "string",
                     "description": "name of the constant (example: `zmod`). Or the name of a family, if you mean to"
                                    " extend the family to the concept"},
            "concept": {"type": "string", "description": "with its type arguments, example: `int field`"},
            "parameters": {"type": "array", "items": {"$ref": "#/$defs/Variable"},
                           "description": "parameters of the instance function. Example: `p :: int` in `zmod p`"},
            "conditions": {"type": "array", "items": {"$ref": "#/$defs/Premise"},
                           "description": "what the parameters must satisfy. Example: `prime p` for `zmod p` to be a"
                                          " field. Each needs a name. Consider whether to assume that the structures"
                                          " used in `where` satisfy their concepts"},
            "where": {"anyOf": [{"type": "array", "items": {"$ref": "#/$defs/ComponentSpec"}},
                                {"type": "string", "enum": [INHERIT]}],
                      "description": "Specify all components except those inherited from the family. In field"
                                     " `component`, you can use keyword `others` to denote all those not listed",
                      "default": []},
        },
        "required": ["kind", "english", "name", "concept", "where"],
        "additionalProperties": False,
        "$defs": {**VARIABLE_DEFS, **PREMISE_DEFS, **COMPONENT_SPEC_DEFS},
    }
    argument_schema = ConceptInstance_RawAST
    evaluation_callback = "TAT.ConceptInstance.evaluate"
    construction_job_class = ConceptInstance_Proof_Job
    id_head = "instance"                                                    # `instance_int_group` (§4)
    valid_word, invalid_word = "valid instance", "invalid instance"         # the mark's words (§7) ...
    unverified_word = "unverified instance"                                 # ... while the proof is owed

    english: str
    written_name: str                       # the field `name` as authored: `int`, or `int.group` (§4)
    declared_name: str                      # the constant or the family: `int`
    concept: IsaTerm
    parameters: tuple[Variable, ...]
    conditions: tuple[Any_Premise, ...]
    where: tuple[Component_Spec, ...] | None        # None: `inherit from family`
    full_name: str | None                   # recorded by every evaluation that goes through (§6): `int.group`, `zmod`
                                            # or `group.sub`

    def __init__(self, parent, state, english: str, written_name: str, concept: IsaTerm,
                 parameters: tuple[Variable, ...], conditions: tuple[Any_Premise, ...],
                 where: tuple[Component_Spec, ...] | None, full_name: str | None = None):
        super().__init__(parent, state)
        self.english = english
        self.written_name = written_name
        self.concept = concept
        part = concept_part(concept)
        assert part is not None                     # judged by `gen` (§4)
        head, _, last = written_name.rpartition(".")
        self.declared_name = head if head and last == part else written_name
        self.name = f"{self.declared_name}_{part}"
        self.parameters = parameters
        self.conditions = conditions
        self.where = where
        self.full_name = full_name

    @classmethod
    async def gen(cls, config, raw: ConceptInstance_RawAST):
        """§4: `concept` ending with a name, then `name`; the rest read
        normalised.  On an amend, `full_name` comes from the replaced node
        exactly when the commit carries its outcome, whose failure block
        names the instance (§7)."""
        concept = IsaTerm.from_agent(normalised(raw["concept"]))
        if not concept.ascii:
            raise InvalidField("concept", "must not be blank")
        if concept_part(concept) is None:
            raise Unknown_Concept(concept)
        where = raw["where"]
        node = cls(config.parent, config.state, normalised(raw["english"]), raw["name"], concept,
                   variables_of(raw.get("parameters", [])), premises_of(raw.get("conditions", [])),
                   tuple(Component_Spec.of_image(w) for w in where) if not isinstance(where, str) else None)
        if not is_id_name(node.declared_name):
            raise InvalidName(raw["name"], "constant name")
        old = config.replaces()
        if isinstance(old, ConceptInstance) and node._carries_job_from(old):
            node.full_name = old.full_name
        return node

    def check_fields(self):
        """§4's field check, in its order: the parameters; the conditions; each
        entry of `where`, its path, then its term, not blank and without the
        structure mark."""
        check_variables(self.parameters, "parameters")
        check_premises(self.conditions, "conditions")
        for i, w in enumerate(self.where or ()):
            check_dotted_name(w.component, f"where[{i}].component", (), "component")
            if not w.term.ascii:
                raise InvalidField(f"where[{i}].term", "must not be blank")
            check_structure_marks(w.term, f"where[{i}].term", "elsewhere")

    def cannot_stand_under(self, ancestor, depth) -> str | None:
        """§6: not in a `LiftingContext`, an unnamed context to Isabelle, where
        the command is refused."""
        return MOVE_IT_OUT if isinstance(ancestor, LiftingContext) else None

    # --- the store (§1): the authored fields in the `unicode` spelling, the construct's shape, `name` as written,
    #     `where` None for the string, and the recorded one; every row read with `get`, so that a missing one is
    #     refused at start

    def to_store(self, rows):
        rows.put("english", self.english)
        rows.put("name", self.written_name)
        rows.put("concept", self.concept.unicode)
        rows.put("parameters", [v.image() for v in self.parameters])
        rows.put("conditions", [c.image() for c in self.conditions])
        rows.put("where", [w.image() for w in self.where] if self.where is not None else None)
        rows.put("full_name", self.full_name)

    @classmethod
    def from_store(cls, config, rows):
        where: list[ComponentSpec_RawAST] | None = rows.get("where")
        return cls(config.parent, config.state, rows.get("english"), rows.get("name"),
                   IsaTerm.from_agent(rows.get("concept")), variables_of(rows.get("parameters")),
                   premises_of(rows.get("conditions")),
                   tuple(Component_Spec.of_image(w) for w in where) if where is not None else None,
                   rows.get("full_name"))

    # --- evaluation (§6)

    def condition_names(self) -> tuple[IsaTerm, ...]:
        """The name each condition has (§4): the written one, else one made by
        `premise_names`, of `cond` for an ordinary condition."""
        return tuple(n for n in premise_names(self.conditions, "cond") if n is not None)

    def goal_structure(self) -> Any:
        """§4: every field but `english`, each `IsaTerm` as its `ascii`: the
        name declared, the concept, the parameters, the conditions, each its
        name, its proposition and whether its structure is marked, and the
        entries of `where`, each the path, the term and `transparent`, true
        when left out, None for `inherit from family`."""
        return (self.declared_name, self.concept.ascii, [v.wire() for v in self.parameters],
                [premise_wire(n, c) for n, c in zip(self.condition_names(), self.conditions)],
                [(w.component.ascii, w.term.ascii, w.transparent is not False) for w in self.where]
                if self.where is not None else None)

    def message(self) -> Any:
        """What `TAT.ConceptInstance.evaluate` unpacks (§6): the goal structure;
        the name as written where it is the member's full name, else None; the
        conditions' `concept` fields, each its path and its text."""
        return (self.goal_structure(), self.written_name if self.written_name != self.declared_name else None,
                concept_fields(self.conditions, "conditions"))

    def record_from_evaluation(self, what):
        """§6: the instance's name in Isabelle, recorded; the notice of what the
        command defined and, where there are any, that of the conditions in
        which no parameter occurs."""
        closed, (self.full_name, constant, shared) = what
        notices = [instance_notice(constant, shared)]
        if closed:
            notices.append(closed_notice([IsaTerm.from_isabelle(n).unicode for n in closed]))
        return tuple(IsaTerm.from_agent(n) for n in notices)

    def owing_line(self):
        """§7: what the node waits for, while its line reads `unverified
        instance`."""
        return OWING_LINE if unverified(self) else None

    def refutation_sentence(self, shown_id):
        """§7: what the failure block and the notification say when the agent
        refuted it."""
        return f"`{shown_id}` may not satisfy the concept"

    # --- what it prints (§8)

    shows_every_field = True                # §8: at a quickview's focus too

    def print_fields(self, indent, out, mode, depth):
        """§8: `english`, then one keyed line per authored field in the
        schema's order, none for one that holds nothing but `where`, each
        condition after the name it has, each entry of `where` with the word
        for its `transparent`; every piece through `print_name` against no
        keyword."""
        lines = [self.english, f"name: {self.written_name}", f"concept: {print_name(self.concept)}"]
        if self.parameters:
            lines.append("parameters: " + variables_text(self.parameters, print_name))
        if self.conditions:
            lines += ["conditions:", *(INDENT + c for c in self._condition_texts(print_name, "⟦structure⟧"))]
        if self.where:
            lines += ["where:", *(f"{INDENT}{w.text(print_name)} ({'opaque' if w.transparent is False else 'transparent'})"
                                  for w in self.where)]
        else:
            lines.append(f"where: {INHERIT if self.where is None else '[]'}")
        emit_lines(indent, out, "\n".join(lines))
        return True

    def _condition_texts(self, write: Callable[[str | IsaTerm], str], mark: str) -> list[str]:
        """Each condition with the name it has, by `premise_text`."""
        return [premise_text(n, c, write, mark) for n, c in zip(self.condition_names(), self.conditions)]

    # --- emission (§5)

    def emit(self, indent, out):
        """§5: the `text` line; the command, the clauses `where`, `if` and `for`
        each when there are any, one entry of `where` and one condition a
        line, every piece of Isabelle text but an entry's path through the
        theory's `print_name`; the terminal proof."""
        write = self.enclosing(Theory).print_name
        clauses = [w.text(write) + ("" if w.transparent is False else " (transparent)") for w in self.where or ()]
        lines = [f"{self.kind} {write(self.declared_name)}: {write(self.concept)}",
                 *(("  where " if i == 0 else "    ") + c for i, c in enumerate(clauses)),
                 *(("  if " if i == 0 else "    and ") + c
                   for i, c in enumerate(self._condition_texts(write, "(structure)"))),
                 *(["  for " + variables_text(self.parameters, write)] if self.parameters else []),
                 "  " + self.proof_text()]
        emit_lines(indent, out, text_line(self.english))
        emit_lines(indent, out, "\n".join(lines))
        return indent


# --- the family (§9)

class ConceptFamily_RawAST(TypedDict):
    kind: Literal["concept_family"]
    english: str
    name: str


@TAT_node
class ConceptFamily(Leaf):
    construct_schema = {
        "type": "object",
        "description": "Declares a concept family",
        "properties": {
            "kind": {"const": "concept_family"},
            "english": {"type": "string", "description": "what the family stands for in English"},
            "name": {"type": "string", "description": "Example: int"},
        },
        "required": ["kind", "english", "name"],
        "additionalProperties": False,
    }
    argument_schema = ConceptFamily_RawAST
    id_head = "family"                      # `family_int`

    english: str
    name: str                               # in the id grammar without hyphens

    def __init__(self, parent, state, english: str, name: str):
        super().__init__(parent, state)
        self.english = english
        self.name = name

    @classmethod
    async def gen(cls, config, raw: ConceptFamily_RawAST):
        require_id_name(raw["name"], "family name")
        return cls(config.parent, config.state, normalised(raw["english"]), raw["name"])

    def cannot_stand_under(self, ancestor, depth) -> str | None:
        """The command is a theory's: the theory and a `Section` admit; any
        other ancestor refuses with `MOVE_IT_OUT` alone."""
        return None if isinstance(ancestor, (Theory, Section)) else MOVE_IT_OUT

    def to_store(self, rows):
        rows.put("english", self.english)
        rows.put("name", self.name)

    @classmethod
    def from_store(cls, config, rows):
        return cls(config.parent, config.state, rows.get("english"), rows.get("name"))

    async def _eval_opr(self):
        """`TAT.ConceptFamily.evaluate`, one transition: its messages make the
        node an obstacle, none is `Ready`."""
        messages = await isabelle_driver.call(
            self.forest().conversation, "TAT.ConceptFamily.evaluate",
            (self.state.to_msgpack(), self.resulting_state().to_msgpack(), self.name))
        return status_of_errors(messages)

    shows_every_field = True                # the id gives the name back

    def print_fields(self, indent, out, mode, depth):
        """`english` alone."""
        emit_lines(indent, out, self.english)
        return False

    def emit(self, indent, out):
        """The `text` line, then the command."""
        emit_lines(indent, out, text_line(self.english))
        emit_lines(indent, out, f"{self.kind} {self.enclosing(Theory).print_name(self.name)}")
        return indent
