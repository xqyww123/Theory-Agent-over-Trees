"""`ConceptInstance` and `ConceptFamily`, the node classes of the plugin
`Isabelle_Std` for the instances of a concept
(node_classes/CONCEPT_INSTANCE.md): `concept_instance`, which defines an
instance and leaves to be proved that it satisfies the concept, and, where
a component is assigned several values, that they are equal — a leaf with
proof obligations —, and `concept_family`, which declares a name
under which instances are defined from general to specific, a leaf."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal, NotRequired, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm

from ..exceptions import InvalidField, InvalidName, series
from ..model import (
    INDENT, Isar_State_Slot, Leaf, Operation_Call, Ready, Theory, Tree_Output, emit_lines, print_name,
    status_of_errors)
from ..plugin import TAT_node
from .common import (
    MOVE_IT_OUT, REFUTE, Proof_Job, With_Proof_Obligations, check_dotted_name, check_no_dummy_type,
    concept_predicate, id_name, is_id_name, normalised, require_id_name, text_line, unverified)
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
AXIOMS = "axioms"                           # the axioms' key among the obligations (§7)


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


@dataclass(frozen=True)
class Equality:
    """An equation the command leaves to be proved, that two values assigned
    to one component are equal (§6), every text in the `unicode` spelling."""
    component: str                      # its path: `ops.add.carrier`
    stored: int | str                   # what assigned the left side: an entry of `where`, by its index, or the
                                        # earlier member of the family, by its full name
    given: int                          # the entry that assigned the right side
    routes: tuple[str, str] | None      # the two paths by which one entry assigned both sides
    equation: str

    @property
    def key(self) -> str:
        """Its key among the obligations (§7): `carrier: {0..} = UNIV`."""
        return f"{self.component}: {self.equation}"

    @classmethod
    def of_wire(cls, wire: Any) -> Equality:
        def text(s: str) -> str:
            return IsaTerm.from_isabelle(s).unicode
        component, stored, given, routes, equation = wire
        return cls(text(component), text(stored) if isinstance(stored, str) else stored, given,
                   (text(routes[0]), text(routes[1])) if routes is not None else None, text(equation))

    @classmethod
    def of_image(cls, image: dict[str, Any]) -> Equality:
        routes = image["routes"]
        return cls(**{**image, "routes": tuple(routes) if routes is not None else None})


class ConceptInstance_Proof_Job(Proof_Job):
    """`ConceptInstance`'s proof construction (§7): `Proof_Job`'s, but for the
    header of a failure under the node, which names the assignments that may
    disagree, or the instance; the notification names the node."""

    def failure_header(self, failure):
        if super().failure_header(failure) is None:
            return None                                                          # no longer owed
        node = self.node
        assert isinstance(node, ConceptInstance) and node.full_name is not None   # a goal was opened, here or on
                                                                                 # the node the outcome comes from
        if (equality := node.failed_equality()) is not None:
            return f"{node.disagreement(equality)}:"
        if node.failed_obligation not in (None, AXIOMS):
            return None                                                          # an equality dropped before the amend
        if failure.kind == REFUTE:
            return f"{node.refutation_sentence(node.full_name)}:"
        return f"Failed to prove that `{node.full_name}` satisfies the concept:"


@TAT_node
class ConceptInstance(With_Proof_Obligations, Leaf):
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
    construction_job_class = ConceptInstance_Proof_Job
    id_head = "instance"                                                    # `instance_int_group` (§4)
    valid_word, invalid_word = "valid instance", "invalid instance"         # the mark's words (§7) ...
    unverified_word = "unverified instance"                                 # ... while a proof is owed

    english: str
    written_name: str                       # the field `name` as authored: `int`, or `int.group` (§4)
    declared_name: str                      # the constant or the family: `int`
    concept: IsaTerm
    parameters: tuple[Variable, ...]
    conditions: tuple[Any_Premise, ...]
    where: tuple[Component_Spec, ...] | None        # None: `inherit from family`
    full_name: str | None                   # recorded by every evaluation that goes through (§6): `int.group`, `zmod`
                                            # or `group.sub`
    equalities: tuple[Equality, ...] | None     # with it: what the first command leaves to be proved before the axioms
    failed_obligation: str | None           # recorded by the construction (§7): the obligation its last run did not prove
    equalities_state: Isar_State_Slot       # the two goal slots (§6), each written while the node is `ready`: the goal of
    axioms_state: Isar_State_Slot           # the equalities, empty where there are none, and that of the axioms

    def __init__(self, parent, state, english: str, written_name: str, concept: IsaTerm,
                 parameters: tuple[Variable, ...], conditions: tuple[Any_Premise, ...],
                 where: tuple[Component_Spec, ...] | None, full_name: str | None = None,
                 equalities: tuple[Equality, ...] | None = None, failed_obligation: str | None = None):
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
        self.equalities = equalities
        self.failed_obligation = failed_obligation
        self.equalities_state = Isar_State_Slot.assign(state.conversation)      # as `Proof_Obligation` mints `goal_state`
        self.axioms_state = Isar_State_Slot.assign(state.conversation)

    @classmethod
    async def gen(cls, config, raw: ConceptInstance_RawAST):
        """§4: `concept` ending with a name, then `name`; the rest read
        normalised.  On an amend, `full_name`, `equalities` and
        `failed_obligation` come from the replaced node exactly when the
        commit carries its outcome, whose failure block they write (§7)."""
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
            node.full_name, node.equalities = old.full_name, old.equalities
            node.failed_obligation = old.failed_obligation
        return node

    def check_fields(self):
        """§4's field check, in its order: `concept` holding no `_`; the
        parameters; the conditions; each entry of `where`, its path, then its
        term, not blank."""
        check_no_dummy_type(self.concept, "concept")
        check_variables(self.parameters, "parameters")
        check_premises(self.conditions, "conditions")
        for i, w in enumerate(self.where or ()):
            check_dotted_name(w.component, f"where[{i}].component", (), "component")
            if not w.term.ascii:
                raise InvalidField(f"where[{i}].term", "must not be blank")

    def cannot_stand_under(self, ancestor, depth) -> str | None:
        """§6: not in a `LiftingContext`, an unnamed context to Isabelle, where
        the command is refused."""
        return MOVE_IT_OUT if isinstance(ancestor, LiftingContext) else None

    # --- the store (§1): the authored fields in the `unicode` spelling, the construct's shape, `name` as written,
    #     `where` None for the string, and the recorded ones; every row read with `get`, so that a missing one is
    #     refused at start

    def _fields_to_store(self, rows):
        rows.put("english", self.english)
        rows.put("name", self.written_name)
        rows.put("concept", self.concept.unicode)
        rows.put("parameters", [v.image() for v in self.parameters])
        rows.put("conditions", [c.image() for c in self.conditions])
        rows.put("where", [w.image() for w in self.where] if self.where is not None else None)
        rows.put("full_name", self.full_name)
        rows.put("equalities", [asdict(e) for e in self.equalities] if self.equalities is not None else None)
        rows.put("failed_obligation", self.failed_obligation)

    @classmethod
    def _fields_from_store(cls, config, rows):
        where: list[ComponentSpec_RawAST] | None = rows.get("where")
        equalities = rows.get("equalities")
        return cls(config.parent, config.state, rows.get("english"), rows.get("name"),
                   IsaTerm.from_agent(rows.get("concept")), variables_of(rows.get("parameters")),
                   premises_of(rows.get("conditions")),
                   tuple(Component_Spec.of_image(w) for w in where) if where is not None else None,
                   rows.get("full_name"),
                   tuple(Equality.of_image(e) for e in equalities) if equalities is not None else None,
                   rows.get("failed_obligation"))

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

    def _states_inside(self, out=None):
        out = super()._states_inside(out)
        out += [self.equalities_state, self.axioms_state]
        return out

    def _slots_written_by(self, operation):
        return (self.equalities_state, self.axioms_state)

    def _opr_call(self):
        """The callback with the input slot, the two goal slots, the resulting
        slot and `message()` (§6)."""
        return Operation_Call(
            "TAT.ConceptInstance.evaluate",
            (self.state.to_msgpack(), self.equalities_state.to_msgpack(), self.axioms_state.to_msgpack(),
             self.resulting_state().to_msgpack(), self.message()))

    def _opr_answer(self, answer):
        """The messages make the node an obstacle, the records untouched; none
        records the instance's name in Isabelle, the equalities and the
        hashes of the goals owed, and the `Ready` carries the notices (§6):
        those of what is read as no structure's, as they come; that of what
        was defined; and, where there are any, that of the conditions in
        which no parameter occurs."""
        messages, what = answer
        if messages:
            return status_of_errors(messages)
        (unmarked, closed), equalities, (full_name, constant, shared), hashes = what
        stored = self.open_obligations()
        self.full_name = full_name
        self.equalities = tuple(Equality.of_wire(e) for e in equalities)
        self._record_goal_hashes(stored, hashes)
        notices = [instance_notice(constant, shared)]
        if closed:
            notices.append(closed_notice([IsaTerm.from_isabelle(n).unicode for n in closed]))
        return Ready((*map(IsaTerm.from_isabelle, unmarked), *map(IsaTerm.from_agent, notices)))

    # --- the obligations (§7)

    def open_obligations(self):
        """Each equality by its key, then the axioms, where a hash is recorded
        for them, their goal then having a subgoal; None before any
        evaluation."""
        if self.equalities is None or self.goal_hashes is None:
            return None
        keys = [e.key for e in self.equalities]
        return [*keys, AXIOMS] if len(self.goal_hashes) > len(keys) else keys

    def _goal_slots(self) -> tuple[Any, Any]:
        """The two goal slots as the jobs' callbacks read them, the first None
        where there are no equalities."""
        return (self.equalities_state.to_msgpack() if self.equalities else None, self.axioms_state.to_msgpack())

    def construct_call(self):
        """§7: the two goal slots, from which the callback takes the goals."""
        return "TAT.ConceptInstance.construct", self._goal_slots()

    def check_call(self, proofs):
        """§7: the same, and the goals' proofs."""
        return "TAT.ConceptInstance.check", (self._goal_slots(), proofs)

    def failed_equality(self) -> Equality | None:
        """The recorded equality the last construction did not prove; None
        where it was the axioms, where the failure names no obligation, or
        where an evaluation has dropped the equality."""
        return next((e for e in self.equalities or () if e.key == self.failed_obligation), None)

    def disagreement(self, equality: Equality) -> str:
        """§7's sentence on an equality not proven, without the colon: the
        entries of `where` that assigned its two sides, as written."""
        def assignment(i: int) -> str:
            assert self.where is not None           # an equality comes of an entry
            return f"`{self.where[i].component.unicode} = {self.where[i].term.unicode}`"
        if equality.routes is not None:
            first, second = equality.routes
            sentence = (f"The assignment {assignment(equality.given)} may violate the concept"
                        f" `{concept_predicate(self.concept.unicode)}`, which requires `{first}` and `{second}`"
                        " to be the same")
        elif isinstance(equality.stored, str):
            sentence = (f"The assignment {assignment(equality.given)} may disagree with `{equality.stored}`"
                        f" on the component `{equality.component}`")
        else:
            sentence = (f"The assignments {assignment(equality.stored)} and {assignment(equality.given)}"
                        f" may disagree on the component `{equality.component}`")
        return f"{sentence}. Cannot prove `{equality.equation}`"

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

    def _proof_lines(self, out: Tree_Output) -> list[str]:
        """The proofs after the clauses (§5): the axioms'; where there are
        equalities, first theirs, under `subgoal` when there are several, and
        the command that states the axioms."""
        assert self.equalities is not None          # a node written is one an evaluation recorded (`can_emit`)
        proofs = [self.proof_text(out, e.key) for e in self.equalities]
        if len(proofs) > 1:
            proofs = [*(f"subgoal {p}" for p in proofs), "done"]
        return [*(f"  {p}" for p in proofs), *(["satisfies_concept_axioms"] if proofs else []),
                f"  {self.proof_text(out, AXIOMS)}"]

    def emit(self, indent, out):
        """§5: the `text` line; the command, the clauses `where`, `if` and `for`
        each when there are any, one entry of `where` and one condition a
        line, every piece of Isabelle text but an entry's path through the
        theory's `print_name`; the proofs."""
        write = self.enclosing(Theory).print_name
        clauses = [w.text(write) + ("" if w.transparent is False else " (transparent)") for w in self.where or ()]
        lines = [f"{self.kind} {write(self.declared_name)}: {write(self.concept)}",
                 *(("  where " if i == 0 else "    ") + c for i, c in enumerate(clauses)),
                 *(("  if " if i == 0 else "    and ") + c
                   for i, c in enumerate(self._condition_texts(write, "(structure)"))),
                 *(["  for " + variables_text(self.parameters, write)] if self.parameters else []),
                 *self._proof_lines(out)]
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

    def _opr_call(self):
        """`TAT.ConceptFamily.evaluate`, one transition."""
        return Operation_Call("TAT.ConceptFamily.evaluate",
                              (self.state.to_msgpack(), self.resulting_state().to_msgpack(), self.name))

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
