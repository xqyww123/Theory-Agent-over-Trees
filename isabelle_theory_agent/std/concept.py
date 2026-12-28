"""`Concept`, the node class of the plugin `Isabelle_Std` for the concept
mechanism's command (node_classes/CONCEPT.md): `concept … begin`, a
concept declared from the concept it extends, its components and the
axioms on them, and the block that holds the declarations developed under
the concept's structure; its ending is `end`.  No proof obligation, no
jobs."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal, NotRequired, TypedDict, cast

from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode

from ..exceptions import InvalidField, series
from ..model import (
    INDENT, JSON_Schema, Operation_Call, Operation_Name, Ready, StdBlock, Theory, emit_lines, print_name,
    status_of_errors, string_token)
from ..plugin import TAT_node
from .common import (
    CONSTANT_DEFS, MIXFIX_DEFS, MOVE_IT_OUT, TYPE_PARAMETER_DEFS, Type_Parameter, TypeParameter_RawAST,
    Variable_With_Syntax, VariableWithSyntax_RawAST, applied_parent, check_dotted_name, check_identifier,
    check_no_dummy_type, check_type_parameters, check_type_parameters_used, english_cartouche, fixes_text,
    is_bare_parent, mixfix_wire, normalised, parent_wire, require_id_name, text_line, type_parameters_of,
    type_parameters_text, type_parameters_wire)
from .lift_definition import LiftDefinition
from .lifting_context import LiftingContext
from .quotient_type import QuotientType
from .section import Section
from .statement import (
    ABBREVIATION_SCHEMA, ATTRIBUTES_DEFS, STATEMENT_DEFS, Abbreviation, Abbreviation_RawAST, Attributes,
    Attributes_RawAST, Premise, Statement, Statement_RawAST, Variable, abbreviations_of, abbrevs_text,
    check_abbreviations, check_statement, concept_fields, statement_of)
from .typedef import Typedef

KINDS = ("concept",)

# The examples of the class's description, the first two the guide's too (§3, §10): one text for both
EXAMPLES = (
    "`concept 'a group = 'a monoid + inv :: \"'a ⇒ 'a\" (\"_\\<inverse>\" [1000] 999) + assumes l_inv:"
    " \"x ∈ carrier ⟹ x\\<inverse> * x = one\" and ...`",
    "`concept 'a ring = 'a monoid + add: 'a comm_group where carrier = carrier⇘\\<S>⇙ + assumes distrib: \"...\"`",
    "`concept ('a,'b) group_hom = ('a,'b) monoid_hom + GA: 'a group where monoid = MA⇘\\<S>⇙ + GB: 'b group where"
    " monoid = MB⇘\\<S>⇙ + assumes ...`")

# The guide every agent is given (§10), registered by the package with `TAT_instructions`
GUIDE = f"""### Concept

TAT uses Gottlob Frege's **concept** to formalize abstract structures such as groups and lattices.
Examples:
{EXAMPLES[0]}
{EXAMPLES[1]}

A concept definition usually introduces an HOL type (e.g. `'a group`, `('a,'b) group_hom`) for the instances of the concept. Example: a group structure is a term of type `'a group`, where the type parameter `'a` is the type used to represent the group's elements, like `int_add.group :: int group`.
For a concept that extends its parent without adding a component, you can decide whether to define a new type or to reuse its parent's. Example: `concept 'a comm_group = 'a group + assumes ...` is better reusing the type `'a group`, while `concept 'a topology = 'a set carrier_struct + assumes ...` is better with a new type `'a topology`.

Every concept definition introduces a predicate (`group :: 'a group ⇒ bool`, `comm_group :: 'a group ⇒ bool`) that tells which terms of that type are valid instances.
Convention: any lemma about an instance G should assume the predicate of G. Example: `lemma "x *⇘G⇙ y = y *⇘G⇙ x" if "comm_group G" and "x ∈ carrier⇘G⇙" and "y ∈ carrier⇘G⇙"`

Every concept has one or more components. For each of them a projection function `{{concept}}.{{name}}` is provided as an HOL constant. Example: `semigroup.mult :: 'a semigroup ⇒ 'a ⇒ 'a ⇒ 'a` and `ring.add :: 'a ring ⇒ 'a comm_group`.
A concept with a type of its own also has the projection to its parent, e.g. `group.monoid :: 'a group ⇒ 'a monoid`, and abbreviations for parents further up: `group.semigroup G` stands for `monoid.semigroup (group.monoid G)`.

#### Concept-parameterized syntax

The operators and components of a concept, and constants defined in its context, take the structure they belong to as a subscript: in `x *⇘G⇙ y` and `carrier⇘G⇙`, the subscript `⇘G⇙` says that `*` and `carrier` are those of G.
The subscript can be a compound term, like `x *⇘ring.add R⇙ y`, the operation of the additive group of the ring R.

You can leave the subscript out by declaring *implicit structures*. Example: `lemma "x * y = y * x" if "comm_group G" (structure) and ...`
An operator without a subscript is resolved by the types of its operands. Example: `lemma "f (x * y) = f x * f y" if "group G" (structure) and "group H" (structure) for G :: "'a group" and H :: "'b group" and f :: "'a ⇒ 'b"` abbreviates `f (x *⇘G⇙ y) = f x *⇘H⇙ f y`.
When the types alone cannot tell which operator is meant (e.g. several implicit structures have the same type), you must write the subscript explicitly: `x *⇘G⇙ y` for the structure G, and `m *⇩∅ n` for Isabelle's ordinary operator `(*) :: 'a::times ⇒ 'a ⇒ 'a`.
Call `concept_syntax` to check how operators are resolved at a location.

#### Block

In the block of a `concept` node, a special variable `𝒮` is fixed (also written `\\<S>`), representing an arbitrary instance of the concept. The axiom `concept_predicate 𝒮` is assumed, and `𝒮` is an implicit structure. So `⇘𝒮⇙` can be left out, as above.

#### Inference

Isabelle can reason incompletely about whether a given structure belongs to a given concept. Mark rules with attribute `concept_rule` to strengthen this automation, e.g. `group G ⟹ comm_group (center G)` or `subgroup H G ⟹ group H`.

#### Instances and Families

You can only define an instance of a concept by `concept_instance`.

Instances can form a family along the lattice of concepts, defined from general to specific. Example: `int.semigroup`, `int.monoid`, `int.group`. Name convention: `{{family name}}.{{concept name}}`.

### Simplify by relations

Isabelle's simplifier is extended to support an arbitrary equivalence relation `R` other than HOL.eq, if you first prove `equivp R` and then provide congruence rules `R' x x' ⟹ R'' y y' ⟹ R (f x y) (f x' y')`, to simplify the arguments of `f` by potentially different relations `R'`, `R''`. To provide the rules, mark `equivp R` and each congruence rule with attribute `cong_rule`."""
CHILDREN_HEADER = "concept context"       # §8 (PRINT.md §2)
SCRIPT_S = "\\<S>"                         # the structure of the concept's block, `𝒮`, in `ascii`


class ComponentSpec_RawAST(TypedDict):
    component: str
    term: str
    transparent: NotRequired[bool]


class Structure_Spec_RawAST(TypedDict):
    name: str
    concept: str
    where: NotRequired[list[ComponentSpec_RawAST]]


class Axiom_RawAST(TypedDict):
    name: str
    statement: Statement_RawAST
    attributes: NotRequired[Attributes_RawAST]


class Concept_RawAST(TypedDict):
    kind: Literal["concept"]
    english: str
    name: str
    type_parameters: NotRequired[list[TypeParameter_RawAST]]
    parent: NotRequired[str]
    defining_type: bool
    components: NotRequired[list[VariableWithSyntax_RawAST | Structure_Spec_RawAST]]
    abbrevs: NotRequired[list[Abbreviation_RawAST]]
    assumes: NotRequired[list[Axiom_RawAST]]


# An entry of `where`, a component's (§2) and an instance's (CONCEPT_INSTANCE.md §2)
COMPONENT_SPEC_DEFS: dict[str, JSON_Schema] = {
    "ComponentSpec": {
        "type": "object",
        "properties": {
            "component": {"type": "string",
                          "description": "a path to the component specified, not a term: e.g. `carrier`; `add.mult` in"
                                         " `R: 'a ring where add.mult = ...`; or the name of a parent concept for that"
                                         " whole part, as `monoid` in `cm: 'a comm_monoid where monoid = group.monoid"
                                         " \\<S>`"},
            "term": {"type": "string",
                     "description": "the right-hand side: an Isabelle/HOL term with all literal numbers annotated with"
                                    " types. For a parent part, the whole structure may be given: `cm: 'a comm_monoid"
                                    " where monoid = \\<S>` takes the monoid part of `\\<S>`."},
            "transparent": {"type": "boolean",
                            "description": "false to keep the components abstract (opaque), hiding their concrete"
                                           " constructions"},
        },
        "required": ["component", "term"],
        "additionalProperties": False,
    },
}


# `where`'s description on a component (§3)
WHERE_DESCRIPTION = (
    "defines all or some of its components and leaves the rest free. Example: `concept 'a ring = 'a monoid + add: 'a"
    " comm_group where carrier = carrier⇘\\<S>⇙` defines the carrier of the group `add` to be the carrier of the ring"
    " (inherited from the monoid). As usual, `⇘\\<S>⇙` can be left out here. Always prefer `where` to an equivalent"
    " assumption such as `assumes add_carrier: \"carrier⇘add⇙ = carrier⇘\\<S>⇙\"`: TAT's automation works better with it.")


class Nothing_To_Extend(InvalidField):
    """§4's refusal of a concept with neither a parent nor a component:
    one sentence of its own, not a field's predicate."""

    def __init__(self):
        super().__init__("components", "")

    def _cause(self) -> str:
        return "The concept needs a `parent` or at least one component in `components`."


@dataclass(frozen=True)
class Component_Spec:
    """A `ComponentSpec` as a node holds it (§2): the path, written bare, the
    term, and `transparent` as authored, None when left out."""
    component: IsaTerm
    term: IsaTerm
    transparent: bool | None = None

    @classmethod
    def of_image(cls, raw: ComponentSpec_RawAST) -> Component_Spec:
        """An entry, the construct's or a stored image's, its texts normalised.
        Judges nothing."""
        return cls(IsaTerm.from_agent(normalised(raw["component"])), IsaTerm.from_agent(normalised(raw["term"])),
                   raw.get("transparent"))

    def image(self) -> ComponentSpec_RawAST:
        """The store's row, the construct's shape in the `unicode` spelling."""
        image: ComponentSpec_RawAST = {"component": self.component.unicode, "term": self.term.unicode}
        if self.transparent is not None:
            image["transparent"] = self.transparent
        return image

    def text(self, write: Callable[[str | IsaTerm], str]) -> str:
        """The clause as the commands take it: the path bare, `=`, and the term
        through `write`."""
        return f"{self.component.unicode} = {write(self.term)}"


@dataclass(frozen=True)
class Structure_Spec:
    """A component that is a structure of a concept (§2): its name, the
    concept with its type arguments, and its `where` entries in order."""
    name: IsaTerm
    concept: IsaTerm
    where: tuple[Component_Spec, ...]

    def image(self) -> dict[str, Any]:
        return {"name": self.name.unicode, "concept": self.concept.unicode,
                **({"where": [w.image() for w in self.where]} if self.where else {})}


Component = Variable_With_Syntax | Structure_Spec


def component_of(raw: dict[str, Any]) -> Component:
    """A component, the construct's or a stored image's, told by `concept`
    (§2), every piece normalised; an entry's `transparent`, which is an
    instance's, dropped.  Judges nothing."""
    if "concept" not in raw:
        return Variable_With_Syntax.of_image(cast(VariableWithSyntax_RawAST, raw))
    return Structure_Spec(IsaTerm.from_agent(normalised(raw["name"])), IsaTerm.from_agent(normalised(raw["concept"])),
                          tuple(replace(Component_Spec.of_image(w), transparent=None) for w in raw.get("where", [])))


def component_text(component: Component, write: Callable[[str | IsaTerm], str]) -> str:
    """§5's writer of a component, the command's item: a constant as
    `fixes_text` writes it (COMMON.md §4); a structure its name, `::` and
    its concept through `write`, then its `where` entries, each its path
    bare, `=` and its term through `write` — `ord :: "'a order" where
    carrier = "carrier⇘𝒮⇙"`."""
    if isinstance(component, Variable_With_Syntax):
        return fixes_text([component], write)
    head = f"{write(component.name)} :: {write(component.concept)}"
    if not component.where:
        return head
    return head + " where " + " ".join(w.text(write) for w in component.where)


@dataclass(frozen=True)
class Axiom:
    """An axiom (§1): its name, its statement and its marks."""
    name: IsaTerm
    statement: Statement
    attributes: Attributes

    def image(self) -> dict[str, Any]:
        """The store's row: no `attributes` key without a mark."""
        attributes = self.attributes.image()
        return {"name": self.name.unicode, "statement": self.statement.image(),
                **({"attributes": attributes} if attributes is not None else {})}

    @classmethod
    def of_image(cls, raw: dict[str, Any]) -> Axiom:
        return cls(IsaTerm.from_agent(raw["name"]), Statement.of_image(raw["statement"]),
                   Attributes.of_image(raw.get("attributes")))

    def marks_wire(self) -> tuple[bool, str | None]:
        """The marks as `TAT.Concept.open` reads them (§6): whether `simp`,
        and `cong_rule`'s relation or None; `concept_rule`, ignored on an
        axiom, left out."""
        simp, _, cong_rule = self.attributes.wire()
        return (simp, cong_rule)


def proposition_text(statement: Statement, concept: str, parenthesised: bool) -> str:
    """§5's writer of an axiom's proposition, the text inside the string
    token, for the file and the evaluation's two forms: the premises, their
    names left out, inside `⟦` and `⟧` separated by `; ` and followed by
    ` ⟹ `, none when there is none, a premise of the second form as §2
    says (`concept` the name of the concept being declared); the
    conclusion, in parentheses when `parenthesised`.  The `for_any`
    variables are the clause's `for` (`for_text`)."""
    premises: list[str] = []
    for p in statement.premises:
        if isinstance(p, Premise):
            premises.append(p.term.unicode)
        elif p.structure.ascii != SCRIPT_S:
            premises.append(p.marked() if p.use_syntax else p.proposition().unicode)
        elif p.predicate() != concept:
            premises.append(f"{p.predicate()} {p.structure.unicode}")       # `𝒮` is implicit already
    conclusion = statement.conclusion.unicode
    return (f"⟦{'; '.join(premises)}⟧ ⟹ " if premises else "") + (f"({conclusion})" if parenthesised else conclusion)


def unmarked_premises(statement: Statement) -> list[tuple[str, str]]:
    """§6: the premises of the second form the file writes without the mark,
    `use_syntax` false and the structure not `𝒮`: each its `structure` and
    its `concept`, in `ascii`."""
    return [(p.structure.ascii, p.concept.ascii) for p in statement.premises
            if not isinstance(p, Premise) and not p.use_syntax and p.structure.ascii != SCRIPT_S]


def for_text(variables: Sequence[Variable], write: Callable[[str | IsaTerm], str]) -> str:
    """§5's `for` clause of an axiom, Isabelle's `Parse.for_fixes`: the
    variables in their order, a typed one `x :: "T"` with `and` on either
    side — `for x y z`, `for x and y :: "'a" and z` —; empty for none."""
    if not variables:
        return ""
    parts: list[str] = []
    for v in variables:
        if v.type is None:
            if parts and not parts[-1].endswith(" and"):
                parts[-1] += f" {write(v.name)}"
            else:
                parts.append(write(v.name))
        else:
            if parts and not parts[-1].endswith(" and"):
                parts[-1] += " and"
            parts.append(f"{write(v.name)} :: {write(v.type)} and")
    text = " ".join(parts)
    return "for " + (text[:-len(" and")] if text.endswith(" and") else text)


def constants_notice(constants: Sequence[tuple[str, str, str | None]]) -> list[str]:
    """§6's lines on the constants a command defined, each its full name, its
    type and the short way of writing it or None, every text in `ascii`; no
    line for none."""
    if not constants:
        return []
    lines = ["Defined constant:" if len(constants) == 1 else "Defined constants:"]
    for name, typ, short in constants:
        line = f"  {name} :: {string_token(IsaTerm.from_isabelle(typ).unicode)}"
        lines.append(line + (f" {IsaTerm.from_isabelle(short).unicode}" if short is not None else ""))
    return lines


def notice_lines(notice: Any) -> str:
    """§6's notice of a declaration from what `TAT.Concept.open` answers:
    whether the concept has a type of its own; its type, and the type it
    reuses or None; the predicate's name and type; the constants, each its
    full name, its type and the short way of writing it or None — every
    text in `ascii`."""
    owns, type_, reused, (predicate, predicate_type), constants = notice
    shown = [IsaTerm.from_isabelle(t).unicode for t in (type_, predicate_type)]
    head = (f"Defined type `{shown[0]}` and predicate `{predicate} :: {shown[1]}`." if owns else
            f"Reused type `{IsaTerm.from_isabelle(reused).unicode}`, abbreviated as `{shown[0]}`, and defined"
            f" predicate `{predicate} :: {shown[1]}`.")
    return "\n".join([head, *constants_notice(constants)])


class Concept_Block(StdBlock):
    """The plugin's `StdBlock` of a concept or a concept instance, opened by
    `Concept` and by `ConceptContext` (CONCEPT.md): it stands at theory
    level, under `Section`s alone; refuses a `Typedef`, a `QuotientType`, a
    `LiftingContext` and a `LiftDefinition` at any depth; sets the children
    header; and ends with `end`.  `Concept_Package.block_of` answers only in
    a concept's block, not in an instance's context."""

    def cannot_stand_under(self, ancestor, depth) -> str | None:
        """§6: the theory and a `Section` admit; any other ancestor refuses
        with `MOVE_IT_OUT` alone."""
        return None if isinstance(ancestor, (Theory, Section)) else MOVE_IT_OUT

    def cannot_hold(self, descendant, depth) -> str | None:
        """§6: a `Typedef`, a `QuotientType`, a `LiftingContext` and a
        `LiftDefinition`, at any depth, with `MOVE_IT_OUT` alone."""
        return MOVE_IT_OUT if isinstance(descendant, (Typedef, QuotientType, LiftingContext, LiftDefinition)) else None

    children_header = CHILDREN_HEADER       # §8: `concept context` (PRINT.md §2)

    def _ending_opr_call(self):
        """`TAT.Concept.close` with the ending's two slots (§6): `end` as one
        operation."""
        input_slot, resulting_slot = self.operation_slots(Operation_Name.ENDING)
        return Operation_Call("TAT.Concept.close", (input_slot.to_msgpack(), resulting_slot.to_msgpack()))

    def emit_ending(self, indent, out):
        """§5: one empty line and `end` at the block's indent."""
        out.write("\n")
        emit_lines(indent, out, "end")
        return indent


@TAT_node
class Concept(Concept_Block):
    construct_schema = {
        "type": "object",
        "description": "Defines a concept. Examples:\n" + "\n".join(EXAMPLES),
        "properties": {
            "kind": {"const": "concept"},
            "english": {"type": "string", "description": "what is defined, in English"},
            "name": {"type": "string", "description": "Example: group or group_hom"},
            "type_parameters": {"type": "array", "items": {"$ref": "#/$defs/TypeParameter"},
                                "description": "the concept's type parameters. Example: 'a in the group example; 'a"
                                               " and 'b in the group_hom example"},
            "parent": {"type": "string",
                       "description": "the parent concept this one extends. The parent is also a component of the"
                                      " concept. Examples: 'a monoid in the group example, and the first item after ="
                                      " in the other examples; the type arguments are required"},
            "defining_type": {"type": "boolean",
                              "description": "whether to define a new type to represent the instances. Must be true"
                                             " if the concept introduces its own component"},
            "components": {"type": "array",
                           "items": {"anyOf": [
                               {"$ref": "#/$defs/Constant"},
                               {"type": "object", "description": "an instance of another concept",
                                "properties": {
                                    "name": {"type": "string"},
                                    "concept": {"type": "string",
                                                "description": "with its type arguments, e.g. `'a comm_group`"},
                                    "where": {"type": "array", "items": {"$ref": "#/$defs/ComponentSpec"},
                                              "description": WHERE_DESCRIPTION}},
                                "required": ["name", "concept"], "additionalProperties": False}]},
                           "description": "the concept's components besides its parent. Each component is either a"
                                          " constant (e.g. the group multiplication operator and the carrier set) or"
                                          " an instance of another concept (e.g. the commutative group of a ring)"},
            "abbrevs": {"type": "array", "items": ABBREVIATION_SCHEMA,
                        "description": "introducing term abbreviations, effective in the axioms and throughout the"
                                       " concept's context, including when it is reopened with a `concept_context`"
                                       " node; multiple abbrevs are parallel and cannot depend on each other"},
            "assumes": {"type": "array",
                        "items": {"type": "object",
                                  "properties": {"name": {"type": "string"},
                                                 "statement": {"$ref": "#/$defs/Statement"},
                                                 "attributes": {"$ref": "#/$defs/Attributes"}},
                                  "required": ["name", "statement"], "additionalProperties": False},
                        "description": "the axioms of the structure"},
            "children": {"type": "array", "items": {"$ref": "#/$defs/Construct"},
                         "description": "declarations in the concept's context, under the axioms. Reopen it later"
                                        " with a `concept_context` node to add more"},
        },
        "required": ["kind", "english", "name", "defining_type"],
        "additionalProperties": False,
        "$defs": {**TYPE_PARAMETER_DEFS, **CONSTANT_DEFS, **COMPONENT_SPEC_DEFS, **STATEMENT_DEFS, **ATTRIBUTES_DEFS,
                  **MIXFIX_DEFS},
    }
    argument_schema = Concept_RawAST

    english: str
    name: str                                       # in the id grammar without hyphens (§1)
    type_parameters: tuple[Type_Parameter, ...]
    parent_concept: IsaTerm | None                  # the field `parent`; `parent` is the node's place in the tree
    defining_type: bool
    components: tuple[Component, ...]
    abbrevs: tuple[Abbreviation, ...]
    assumes: tuple[Axiom, ...]
    # recorded by every beginning that goes through (§1, §6); None until one has
    parenthesised_conclusions: tuple[bool, ...] | None       # one per axiom: the file's parentheses
    rule_attributes: tuple[str | None, ...] | None           # one per axiom: the attribute text TAT added, or none

    def __init__(self, parent, state, english: str, name: str, type_parameters: tuple[Type_Parameter, ...],
                 parent_concept: IsaTerm | None, defining_type: bool, components: tuple[Component, ...],
                 abbrevs: tuple[Abbreviation, ...], assumes: tuple[Axiom, ...],
                 parenthesised_conclusions: tuple[bool, ...] | None = None,
                 rule_attributes: tuple[str | None, ...] | None = None):
        super().__init__(parent, state)
        self.english = english
        self.name = name
        self.type_parameters = type_parameters
        self.parent_concept = parent_concept
        self.defining_type = defining_type
        self.components = components
        self.abbrevs = abbrevs
        self.assumes = assumes
        self.parenthesised_conclusions = parenthesised_conclusions
        self.rule_attributes = rule_attributes

    @classmethod
    async def gen(cls, config, raw: Concept_RawAST):
        """§4: `name` against §1's grammar; the rest read normalised, a
        blank `parent` no parent (§2)."""
        require_id_name(raw["name"], "concept name")
        parent = normalised(raw.get("parent", ""))
        return cls(config.parent, config.state, normalised(raw["english"]), raw["name"],
                   type_parameters_of(raw.get("type_parameters", [])),
                   IsaTerm.from_agent(parent) if parent else None, raw["defining_type"],
                   tuple(component_of(dict(c)) for c in raw.get("components", [])),
                   abbreviations_of(raw.get("abbrevs", [])),
                   tuple(Axiom(IsaTerm.from_agent(normalised(a["name"])), statement_of(a["statement"]),
                               Attributes.of_image(a.get("attributes")))
                         for a in raw.get("assumes", [])))

    def check_fields(self):
        """§4's field check in its order; every type parameter used in
        `parent` or a component, the evaluation's to judge while `parent`
        is bare (§6)."""
        check_type_parameters(self.type_parameters, ".name")
        check_no_dummy_type(self.parent_concept, "parent")
        for n, c in enumerate(self.components):
            if isinstance(c, Variable_With_Syntax):
                check_no_dummy_type(c.type, f"components[{n}].type")
            else:
                check_no_dummy_type(c.concept, f"components[{n}].concept")
        parent = self.parent_concept
        if parent is None or not is_bare_parent(parent):
            check_type_parameters_used(self.type_parameters, [*([parent] if parent is not None else []),
                                                              *self._component_types()])
        for n, c in enumerate(self.components):
            check_identifier(c.name, f"components[{n}].name", [x.name for x in self.components[:n]], in_term=True)
        for n, c in enumerate(self.components):
            if isinstance(c, Variable_With_Syntax):
                if c.type is None:
                    raise InvalidField(f"components[{n}].type", "must not be blank")
                continue
            if not c.concept.ascii:
                raise InvalidField(f"components[{n}].concept", "must not be blank")
            for m, w in enumerate(c.where):
                check_dotted_name(w.component, f"components[{n}].where[{m}].component",
                                  [x.component for x in c.where[:m]], "component")
                if not w.term.ascii:
                    raise InvalidField(f"components[{n}].where[{m}].term", "must not be blank")
        check_abbreviations(self.abbrevs, "abbrevs")
        for n, a in enumerate(self.assumes):
            check_identifier(a.name, f"assumes[{n}].name", [x.name for x in self.assumes[:n]], in_term=False)
            check_statement(a.statement, f"assumes[{n}].statement")
        names = {c.name for c in self.components}
        for n, a in enumerate(self.assumes):
            for m, v in enumerate(a.statement.for_any):
                if v.name in names:
                    raise InvalidField(f"assumes[{n}].statement.for_any[{m}].name",
                                       f"declares `{v.name.unicode}`, which is already declared in `components`: a"
                                       " variable declared in `components` must not be declared again in `for_any`")
        if self.parent_concept is None and not self.components:
            raise Nothing_To_Extend()
        if not self.defining_type:
            introduced = [c.name.unicode for c in self.components if isinstance(c, Variable_With_Syntax)]
            if introduced:
                noun = "component" if len(introduced) == 1 else "components"
                raise InvalidField("defining_type", f"must be true: the concept introduces the {noun} "
                                                    + series([f"`{x}`" for x in introduced], "and"))
            if self.parent_concept is None:
                raise InvalidField("defining_type", "must be true: the concept has no parent")

    # --- the store (§1): the authored fields in the `unicode` spelling, the construct's shape, and the recorded
    #     ones, None-valued until recorded; every row but `abbrevs` read with `get`, so that a missing one is
    #     refused at start

    def to_store(self, rows):
        rows.put("english", self.english)
        rows.put("name", self.name)
        rows.put("type_parameters", [p.image() for p in self.type_parameters])
        rows.put("parent", self.parent_concept.unicode if self.parent_concept is not None else None)
        rows.put("defining_type", self.defining_type)
        rows.put("components", [c.image() for c in self.components])
        rows.put("abbrevs", [a.image() for a in self.abbrevs])
        rows.put("assumes", [a.image() for a in self.assumes])
        rows.put("parenthesised_conclusions",
                 list(self.parenthesised_conclusions) if self.parenthesised_conclusions is not None else None)
        rows.put("rule_attributes", list(self.rule_attributes) if self.rule_attributes is not None else None)

    @classmethod
    def from_store(cls, config, rows):
        parent: str | None = rows.get("parent")
        parenthesised: list[bool] | None = rows.get("parenthesised_conclusions")
        rule_attributes: list[str | None] | None = rows.get("rule_attributes")
        return cls(config.parent, config.state, rows.get("english"), rows.get("name"),
                   type_parameters_of(rows.get("type_parameters")),
                   IsaTerm.from_agent(parent) if parent is not None else None, rows.get("defining_type"),
                   tuple(component_of(c) for c in rows.get("components")),
                   abbreviations_of(rows.fields().get("abbrevs", [])),   # a store from before the field: none
                   tuple(Axiom.of_image(a) for a in rows.get("assumes")),
                   tuple(parenthesised) if parenthesised is not None else None,
                   tuple(rule_attributes) if rule_attributes is not None else None)

    # --- evaluation (§6)

    def may_reuse_type(self) -> bool:
        """§5, §8: whether the concept may reuse its parent's type, so that
        `defining_type` decides: a parent, and no constant among the
        components."""
        return self.parent_concept is not None and not any(isinstance(c, Variable_With_Syntax) for c in self.components)

    def no_type_reuse(self) -> bool:
        """§5: whether the command carries `(no_type_reuse)`: `defining_type`
        true where it decides."""
        return self.defining_type and self.may_reuse_type()

    def _component_types(self) -> list[IsaTerm]:
        """The components' types and concepts, a blank type left out."""
        types = [c.type if isinstance(c, Variable_With_Syntax) else c.concept for c in self.components]
        return [t for t in types if t is not None]

    def declaration_wire(self) -> Any:
        """§6: the header as `TAT.Concept.open` reads it — whether it carries
        `(no_type_reuse)`; the type parameters, each its name and sort or
        None; the name; `parent` (`parent_wire`); the components, each its name,
        whether it is a structure, its type or concept, its annotation's text
        or None and its `where` entries, each the path and the term; the
        concept's own abbreviations, each the schematic variable and the
        term; the axioms, each its name, the
        proposition as the file writes it, its `for` variables, the form
        with the conclusion bare, its marks, whether `simp` and
        `cong_rule`'s relation or None (`Attributes.wire`), its
        abbreviations, each the schematic variable and the term, its
        premises' `concept` fields to check (`concept_fields`), one naming
        the concept being declared left out, and its premises the file
        writes without the mark (`unmarked_premises`); whether
        `defining_type` is false — every text in `ascii`."""
        def component(c: Component) -> Any:
            if isinstance(c, Variable_With_Syntax):
                return (c.name.ascii, False, c.type.ascii if c.type is not None else "", mixfix_wire(c.syntax), [])
            return (c.name.ascii, True, c.concept.ascii, None, [(w.component.ascii, w.term.ascii) for w in c.where])
        return (self.no_type_reuse(), type_parameters_wire(self.type_parameters), self.name,
                parent_wire(self.parent_concept, self.type_parameters, self._component_types()),
                [component(c) for c in self.components],
                [ab.wire() for ab in self.abbrevs],
                [(a.name.ascii, ascii_of_unicode(proposition_text(a.statement, self.name, True)),
                  [v.wire() for v in a.statement.for_any],
                  ascii_of_unicode(proposition_text(a.statement, self.name, False)), a.marks_wire(),
                  [ab.wire() for ab in a.statement.abbrevs],
                  concept_fields(a.statement.premises, f"assumes[{k}].statement.premises", self.name),
                  unmarked_premises(a.statement))
                 for k, a in enumerate(self.assumes)],
                not self.defining_type)

    def _beginning_opr_call(self):
        """`TAT.Concept.open` with the beginning's two slots and the header
        (§6)."""
        input_slot, resulting_slot = self.operation_slots(Operation_Name.BEGINNING)
        return Operation_Call("TAT.Concept.open",
                              (input_slot.to_msgpack(), resulting_slot.to_msgpack(), self.declaration_wire()))

    def _beginning_opr_answer(self, answer):
        """The messages make the beginning an obstacle, the records
        untouched; none records `parenthesised_conclusions` and
        `rule_attributes`, the latter in the `unicode` spelling, corrects a
        bare `parent` the command took applied to that form, every agent
        shown the node anew, and the status is `Ready` with the messages on
        what no structure reads (THEOREM.md §6), then the notice of the
        declaration."""
        messages, records, notice, applied, structures = answer
        if messages:
            return status_of_errors(messages)
        if applied:
            assert self.parent_concept is not None
            self.parent_concept = applied_parent(self.parent_concept, self.type_parameters)
            self.forest().conversation.forget_node(self.identity)
        parenthesised, rule_attributes = records
        self.parenthesised_conclusions = tuple(parenthesised)
        self.rule_attributes = tuple(IsaTerm.from_isabelle(t).unicode if t is not None else None
                                     for t in rule_attributes)
        return Ready((*(IsaTerm.from_isabelle(m) for m in structures), IsaTerm.from_agent(notice_lines(notice))))

    # --- what it prints (§8)

    shows_every_field = True                # §8: the declaration whole at a quickview's focus too

    def print_fields(self, indent, out, mode, depth):
        """At a quickview's focus and under `Recall` at depths 0 and 1 (§8):
        `english`, then one keyed line per authored field in the schema's
        order, the field's name the key, `defining_type` where it decides,
        the others where they hold something, each axiom as
        `Statement.recalled` writes it with its marks; every piece through
        `print_name` against no keyword."""
        lines = [self.english]
        if self.type_parameters:
            lines.append("type_parameters: " + type_parameters_text(self.type_parameters, print_name))
        if self.parent_concept is not None:
            lines.append("parent: " + print_name(self.parent_concept))
        if self.may_reuse_type():
            lines.append(f"defining_type: {'true' if self.defining_type else 'false'}")
        if self.components:
            lines += ["components:", *(INDENT + component_text(c, print_name) for c in self.components)]
        if self.abbrevs:
            lines.append("abbrevs: " + abbrevs_text(self.abbrevs, print_name))
        if self.assumes:
            lines += ["assumes:", *(INDENT + line for a in self.assumes
                                    for line in a.statement.recalled(a.name, a.attributes.text()))]
        emit_lines(indent, out, "\n".join(lines))
        return True

    # --- emission (§5)

    def emit_beginning(self, indent, out):
        """§5: the `text` line; `concept`, `(no_type_reuse)` where it can
        decide, the type parameters, the name and `=`, the parent on the same
        line; each component, the concept's own abbreviations as one `abbrevs`
        and each axiom on a line of its own after ` + `
        — the first component without it where there is no parent —, an
        axiom's attributes after its name, `simp` where the mark is set and
        then what `rule_attributes` records, its `for` clause and then its
        abbreviations as `where` after its proposition, and its `english` as
        a formal comment under it; `begin`;
        one empty line when the block has children."""
        assert self.parenthesised_conclusions is not None and self.rule_attributes is not None  # recorded (`can_emit`)
        write: Callable[[str | IsaTerm], str] = self.enclosing(Theory).print_name
        emit_lines(indent, out, text_line(self.english))
        head = " ".join(filter(None, ("concept", "(no_type_reuse)" if self.no_type_reuse() else "",
                                      type_parameters_text(self.type_parameters, write), write(self.name), "=",
                                      write(self.parent_concept) if self.parent_concept is not None else "")))
        lines = [head]
        for n, c in enumerate(self.components):
            lines.append(("  " if n == 0 and self.parent_concept is None else "  + ") + component_text(c, write))
        if self.abbrevs:
            lines.append(f"  + abbrevs {abbrevs_text(self.abbrevs, write)}")
        for a, parenthesised, added in zip(self.assumes, self.parenthesised_conclusions, self.rule_attributes):
            written = [*(["simp"] if a.attributes.simp else []), *([added] if added is not None else [])]
            attributes = f" [{', '.join(written)}]" if written else ""
            proposition = write(IsaTerm.from_agent(proposition_text(a.statement, self.name, parenthesised)))
            clauses = [for_text(a.statement.for_any, write),
                       f"where {abbrevs_text(a.statement.abbrevs, write)}" if a.statement.abbrevs else ""]
            lines.append(" ".join(filter(None, (f"  + assumes {write(a.name)}{attributes}: {proposition}", *clauses))))
            lines.append(f"      ―{english_cartouche(a.statement.english)}")
        lines.append("begin")
        emit_lines(indent, out, "\n".join(lines))
        if self.sub_nodes:
            out.write("\n")
        return indent
