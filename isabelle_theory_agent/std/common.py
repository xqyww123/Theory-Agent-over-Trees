"""What the classes of the plugin `Isabelle_Std` share
(node_classes/COMMON.md): the `text` line (§2); `With_Proof_Obligations`, the base of the classes
whose commands open proof obligations, with its two job classes, and under it `Proof_Obligation`,
the base of those whose one command opens one goal — a `Leaf`'s one
operation, or a block's beginning through `Beginning_Proof_Obligation`
(§3); `Defining_Constants`, the base of a class
whose command defines constants, which shows their subscript syntax (§4); the
shared `$defs` with their readers and writers, the type parameter's
checks, and the checks of a name (§4, §5); `Proof_Keys`, a tree's keys of the proofs its
file carries and the writer of its store (§3); `Type_Definition`, the marker of the
type-defining classes, and `MOVE_IT_OUT`, the remedy of §1;
`Lifting_Block`, the plugin's `StdBlock` inside which a Lifting setup
is open, and on it `Lifting_Closing`, the block whose ending closes a type's Lifting setup, its ML half
Isabelle_Std/ML/TAT_Lifting_Closing.ML, with `lifting_closing_text`, the
two lines its ending and `LiftingContext`'s write (§6);
and the theory the plugin declares the forest's theories import
(PLUGIN_SYSTEM §1)."""

from __future__ import annotations

import re
from abc import abstractmethod
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any, ClassVar, Literal, NotRequired, Self, TypedDict, cast, final, overload

import IsaMini.AoA  # noqa: F401  # the remote procedure `IsaMini.AoA`, served by this process (§3)
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode, is_identifier, pretty_unicode, symbol_explode

from .. import isabelle_driver, jobs
from ..exceptions import ID_NAME_TEXT, Id_Name_Grammar, InvalidField, InvalidName, TAT_InternalError, series
from ..jobs import LONG, PASSED, RUNNING, CPU_Share, Failed, Load, Succeeded, Threads, with_message
from ..model import (
    BRIEFING, RECALL, CannotEvaluate, Isar_State_Slot, JSON_Schema, Node, NodeConfig, NonLeaf_Node, Operation_Call,
    Operation_Name, Ready, StdBlock, Theory, Tree_Output, emit_lines, print_name, status_of_errors, string_token)
from ..plugin import TAT_import
from ..prose import latex_of
from ..store import Node_Rows

# every theory of the forest imports it: the method `stored_proof`, the plugin's AoA tasks and the configuration
# option `typedef_overloaded` (§3, §4)
TAT_import("TAT_Std.TAT_Std")


# --- where a class stands (§1)

class Type_Definition:
    """The marker of the four type-defining classes, which a `Lifting_Block`
    refuses at any depth (§1, §6): `Datatype` and `Record` list it among
    their bases, and `Lifting_Closing` does, so `Typedef` and `QuotientType`
    inherit it; no members."""


MOVE_IT_OUT = "Move it out."      # §1's remedy, the one home of the sentence


def english_cartouche(english: str, lead: tuple[str, Sequence[str]] | None = None) -> str:
    """`english` as the file carries it (§2; COMPILATION.md §3): `‹`; the
    class's lead when it has one — its word, then each name in a bare
    cartouche, joined by ` and `, then `. `; `english` through `latex_of`,
    in the `unicode` spelling (`pretty_unicode`); a period when the authored text ends without `.`, `!` or `?`,
    appended after the translation; `›` — the `text` line's text, and a
    concept's axiom's formal comment (CONCEPT.md §5).  The names are checked
    identifiers, so their cartouches are safe as they stand."""
    head = "" if lead is None else f"{lead[0]} " + " and ".join(f"‹{n}›" for n in lead[1]) + ". "
    period = "." if english and english[-1] not in ".!?" else ""
    return "‹" + head + pretty_unicode(latex_of(english)) + period + "›"


def text_line(english: str, lead: tuple[str, Sequence[str]] | None = None) -> str:
    """The `text` command a class writes before its own (§2)."""
    return f"text {english_cartouche(english, lead)}"


# The term's description, `STATEMENT_DEFS`', and the type's, `Variable`'s (§4; THEOREM.md §3 their home)
TERM_DESCRIPTION = "Isabelle/HOL term with literal numbers annotated with types"
TYPE_DESCRIPTION = 'An Isabelle/HOL type. Leave empty ("") if unsure'


# --- the texts and the names (§5)

def normalised(text: str) -> str:
    """A piece of Isabelle text, or `english`, as `gen` stores it: newlines
    spaces, runs of whitespace one space."""
    return " ".join(text.split())


def layout_normalised(text: str) -> str:
    """A mixfix symbol or template as `gen` stores it (§4): newlines and
    tabs alone become spaces, runs of spaces being layout."""
    return re.sub(r"[\t\n]", " ", text.replace("\r\n", "\n").replace("\r", "\n"))


def id_name(name: IsaTerm) -> str | None:
    """`name` in the id grammar without hyphens (§5; CONCEPT_CONTEXT.md §4):
    the maximal runs of `[A-Za-z0-9']` of its `ascii` spelling joined by
    `_`, from the first ASCII letter; None when there is no letter."""
    joined = "_".join(re.findall(r"[A-Za-z0-9']+", name.ascii))
    letter = re.search(r"[A-Za-z]", joined)
    return joined[letter.start():] if letter else None


_ID_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_']*")      # the id grammar without hyphens (§5)


def is_id_name(name: str) -> bool:
    """Whether `name` is in the id grammar without hyphens and does not end
    with an underscore (§5)."""
    return bool(_ID_NAME.fullmatch(name)) and not name.endswith("_")


def require_id_name(name: str, grammar: Id_Name_Grammar) -> None:
    """`InvalidName` unless `is_id_name` (§5): a node's own name, and each
    authored field a class computes it from."""
    if not is_id_name(name):
        raise InvalidName(name, grammar)


def check_identifier(name: IsaTerm, field: str, earlier: Iterable[IsaTerm], *, in_term: bool) -> None:
    """§5's check of a name the node holds: `InvalidField` unless an
    Isabelle identifier on its `ascii` form, not ending with an underscore
    when Isabelle reads it in a term, and not among `earlier`."""
    if not is_identifier(name.ascii) or (in_term and name.ascii.endswith("_")):
        raise InvalidField(field, f"must be an Isabelle identifier: it {ID_NAME_TEXT}")
    check_not_bound_twice(name, field, earlier)


def check_not_bound_twice(name: IsaTerm | str, field: str, earlier: Iterable[IsaTerm | str]) -> None:
    """`InvalidField` with the plugin's one sentence when `name` is among
    `earlier` (§4, §5)."""
    if any(e == name for e in earlier):
        raise InvalidField(field, f"repeats `{IsaTerm.to_unicode(name)}`")


def check_dotted_name(name: IsaTerm, field: str, earlier: Iterable[IsaTerm], noun: str) -> None:
    """§4's check of a name that is an Isabelle identifier or identifiers
    joined by dots — a `LiftingContext`'s `types` entry, the `component` of a
    `where` entry —: `InvalidField` unless each part on its
    `ascii` is an identifier not ending with an underscore (§5), and not
    among `earlier`; `noun` is what the name names, `type` or
    `component`."""
    if not all(is_identifier(part) and not part.endswith("_") for part in name.ascii.split(".")):
        raise InvalidField(field, f"must be a {noun}'s name: an Isabelle identifier, or identifiers joined by dots,"
                                  f" each of which {ID_NAME_TEXT}")
    check_not_bound_twice(name, field, earlier)


# --- the predicate a concept's type names (THEOREM.md §2)

_NAME = re.compile(r"[\w'.⇩]+")         # `⇩`: a subscript that Unicode has no character for, `group⇩C`


def concept_predicate(type_text: str) -> str | None:
    """A concept's predicate as a type written for it names it: the type
    constructor written last, `comm_group` of `'a comm_group`; None where
    the text ends with no name."""
    m = re.search(_NAME.pattern + "$", pretty_unicode(type_text))
    return m.group() if m is not None else None


# --- the shared `$defs` (§4)

TYPE_PARAMETER_DEFS: dict[str, JSON_Schema] = {
    "TypeParameter": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "sort": {"type": "string", "description": "an Isabelle sort, such as linorder"},
        },
        "required": ["name"],
        "additionalProperties": False,
    },
}

_INFIX_ARM: JSON_Schema = {
    "type": "object",
    "properties": {
        "form": {"type": "string", "enum": ["infix", "infixl", "infixr"]},
        "symbol": {"type": "string"},
        "priority": {"type": "integer"},
    },
    "required": ["form", "symbol", "priority"], "additionalProperties": False,
}

_TEMPLATE_ARM: JSON_Schema = {
    "type": "object",
    "properties": {
        "form": {"type": "string", "enum": ["mixfix"]},
        "template": {"type": "string"},
        "argument_priorities": {"type": "array", "items": {"type": "integer"},
                                "description": "one per _; 0 when left out"},
        "priority": {"type": "integer", "description": "the result's; 1000 when left out"},
    },
    "required": ["form", "template"], "additionalProperties": False,
}

MIXFIX_DEFS: dict[str, JSON_Schema] = {
    "Mixfix": {
        "description": "Isabelle's mixfix annotation",
        "anyOf": [
            {**_INFIX_ARM, "description": 'an infix operator, as in (infixr "#" 65)'},
            {"type": "object", "description": 'a binder, as in (binder "∀" 10)',
             "properties": {
                 "form": {"type": "string", "enum": ["binder"]},
                 "symbol": {"type": "string"},
                 "priority": {"type": "integer"}},
             "required": ["form", "symbol", "priority"], "additionalProperties": False},
            {**_TEMPLATE_ARM,
             "description": 'a template with one _ per argument, as in ("⟨_, _⟩") or ("_ ! _" [100, 101] 100)'},
        ],
    },
}

TYPE_MIXFIX_DEFS: dict[str, JSON_Schema] = {
    "TypeMixfix": {
        "description": "Isabelle's mixfix annotation for a type",
        "anyOf": [
            {**_INFIX_ARM, "description": 'an infix type constructor. Example: (infixr "+" 10)'},
            {**_TEMPLATE_ARM, "description": 'a template with one _ per type parameter. Example: ("_⇩⊥" [21] 21)'},
        ],
    },
}

CONSTANT_DEFS: dict[str, JSON_Schema] = {
    "Constant": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "type": {"type": "string", "description": "An Isabelle/HOL type"},
            "syntax": {"$ref": "#/$defs/Mixfix"},
        },
        "required": ["name", "type"],
        "additionalProperties": False,
    },
}


class TypeParameter_RawAST(TypedDict):
    name: str
    sort: NotRequired[str]


class Infix_RawAST(TypedDict):
    form: Literal["infix", "infixl", "infixr"]
    symbol: str
    priority: int


class Binder_RawAST(TypedDict):
    form: Literal["binder"]
    symbol: str
    priority: int


class Template_RawAST(TypedDict):
    form: Literal["mixfix"]
    template: str
    argument_priorities: NotRequired[list[int]]
    priority: NotRequired[int]


Mixfix_RawAST = Infix_RawAST | Binder_RawAST | Template_RawAST
TypeMixfix_RawAST = Infix_RawAST | Template_RawAST


class VariableWithSyntax_RawAST(TypedDict):
    name: str
    type: str
    syntax: NotRequired[Mixfix_RawAST]


@dataclass(frozen=True)
class Type_Parameter:
    name: IsaTerm
    sort: IsaTerm | None            # None when there is none

    def image(self) -> dict[str, Any]:
        """The store's row, in the `unicode` spelling, the construct's shape."""
        return {"name": self.name.unicode, **({"sort": self.sort.unicode} if self.sort is not None else {})}


def type_parameters_of(raw: list[TypeParameter_RawAST]) -> tuple[Type_Parameter, ...]:
    """The construct's `type_parameters`, or a stored image, normalised and
    as the node holds them, judging nothing (§4): an empty `sort` is no
    sort."""
    parameters: list[Type_Parameter] = []
    for p in raw:
        sort = normalised(p.get("sort", ""))
        parameters.append(Type_Parameter(IsaTerm.from_agent(normalised(p["name"])),
                                         IsaTerm.from_agent(sort) if sort else None))
    return tuple(parameters)


def type_variables_of(raw: list[str]) -> tuple[Type_Parameter, ...]:
    """Type variables written bare, the construct's or a stored image's, as
    `Type_Parameter`s without a sort, normalised, judging nothing (§4)."""
    return tuple(Type_Parameter(IsaTerm.from_agent(normalised(name)), None) for name in raw)


def check_type_parameters(parameters: Sequence[Type_Parameter], last: str) -> None:
    """§4's check of the type parameters, under `type_parameters[i]`
    followed by `last` — `.name` for the `TypeParameter` shape, nothing
    for type variables written bare: each name, on its `ascii`, a prime
    then an Isabelle identifier, no two the same."""
    for i, p in enumerate(parameters):
        field = f"type_parameters[{i}]{last}"
        if not (p.name.ascii.startswith("'") and is_identifier(p.name.ascii[1:])):
            raise InvalidField(field, "must be a type variable, such as 'a")
        check_not_bound_twice(p.name, field, [q.name for q in parameters[:i]])


def check_type_parameters_used(parameters: Sequence[Type_Parameter], texts: Iterable[IsaTerm]) -> None:
    """§4's check that every declared type parameter is used: a lexical
    scan of the class's Isabelle text in `ascii` — `texts`, the types the
    construct gives — for type-variable tokens; the first parameter found
    in none refused on its path with the one sentence §4 pins."""
    used = set().union(*(_type_variables(t.ascii) for t in texts))
    for i, p in enumerate(parameters):
        if p.name.ascii not in used:
            raise InvalidField(f"type_parameters[{i}]", f"declares `{p.name.unicode}`, but it is not used")


def is_bare_parent(parent: IsaTerm) -> bool:
    """§4: a `parent` written bare, a name without arguments, `point` or
    `l.point` (RECORD.md §2)."""
    return all(map(is_identifier, parent.ascii.split(".")))


def applied_parent(parent: IsaTerm, parameters: Sequence[Type_Parameter]) -> IsaTerm:
    """§4: a bare `parent` applied to the declared type parameters in
    their order, `('a, 'b) point`, `point` itself when there are none."""
    names = [p.name.unicode for p in parameters]
    arguments = "" if not names else names[0] + " " if len(names) == 1 else "(" + ", ".join(names) + ") "
    return IsaTerm.from_agent(arguments + parent.unicode)


def parent_wire(parent: IsaTerm | None, parameters: Sequence[Type_Parameter], texts: Iterable[IsaTerm]) -> Any:
    """§4: `parent` as `TAT_Parent.reading` takes it: None, or its text and,
    when it is bare, its applied form with the sentence for the first type
    parameter `texts` leave unused, or None, every text in `ascii`."""
    if parent is None:
        return None
    if not is_bare_parent(parent):
        return (parent.ascii, None)
    try:
        check_type_parameters_used(parameters, texts)
        unused = None
    except InvalidField as e:
        unused = ascii_of_unicode(str(e))
    return (parent.ascii, (applied_parent(parent, parameters).ascii, unused))


def _identifier_runs(ascii: str) -> list[str]:
    """The maximal runs of identifier symbols of a piece of Isabelle text in
    `ascii` — a letter or letter symbol, a digit, an underscore, a prime, a
    subscript —, taken outside cartouches, since Isabelle's lexer reads a
    cartouche, and so an inner comment's body, as no part of the type."""
    runs: list[str] = []
    run, depth = "", 0
    for symbol in [*symbol_explode(ascii), " "]:
        if symbol == "\\<open>":
            depth += 1
        elif symbol == "\\<close>":
            depth = max(depth - 1, 0)
        elif depth == 0 and (is_identifier(symbol) or symbol in "0123456789_'" or symbol == "\\<^sub>"):
            run += symbol
            continue
        if run:
            runs.append(run)
        run = ""
    return runs


def _type_variables(ascii: str) -> set[str]:
    """The type-variable tokens of a piece of Isabelle text in `ascii`: each
    run of `_identifier_runs` that starts with a prime and continues as an
    identifier, so `'a` is one and `'ab`, `'a⇩1` and `x'a` are not it."""
    return {run for run in _identifier_runs(ascii) if run.startswith("'") and is_identifier(run[1:])}


def check_no_dummy_type(type_: IsaTerm | None, field: str) -> None:
    """§4: a type the agent gives, at `field`, holds no dummy type — no run
    of `_identifier_runs` starts with an underscore, so `_ list` and
    `'a ⇒ _` are refused and `my_type` is not (`InvalidField`); none passes."""
    if type_ is not None and any(run.startswith("_") for run in _identifier_runs(type_.ascii)):
        raise InvalidField(field, "must not contain `_`: write the type in full")


def type_parameters_text(parameters: Sequence[Type_Parameter], write: Callable[[str | IsaTerm], str]) -> str:
    """§4's writer: nothing for none; one without a sort bare, `'a`;
    otherwise parenthesised and comma-separated, a sort after `::`
    through `write` — `('a :: linorder, 'b)`."""
    if not parameters:
        return ""
    if len(parameters) == 1 and parameters[0].sort is None:
        return parameters[0].name.unicode
    return "(" + ", ".join(
        p.name.unicode + (f" :: {write(p.sort)}" if p.sort is not None else "")
        for p in parameters) + ")"


def type_parameters_wire(parameters: Sequence[Type_Parameter]) -> list[tuple[str, str | None]]:
    """The parameters as the ML reads them (§4): each its name and its sort
    in `ascii`, None for no sort."""
    return [(p.name.ascii, p.sort.ascii if p.sort is not None else None) for p in parameters]


@dataclass(frozen=True)
class Infix:
    """An infix arm of `Mixfix` and `TypeMixfix` (§4)."""
    form: Literal["infix", "infixl", "infixr"]
    symbol: IsaTerm
    priority: int

    def image(self) -> dict[str, Any]:
        return {"form": self.form, "symbol": self.symbol.unicode, "priority": self.priority}


@dataclass(frozen=True)
class Binder:
    """The binder arm of `Mixfix` (§4)."""
    symbol: IsaTerm
    priority: int

    def image(self) -> dict[str, Any]:
        return {"form": "binder", "symbol": self.symbol.unicode, "priority": self.priority}


@dataclass(frozen=True)
class Template:
    """The template arm of `Mixfix` and `TypeMixfix` (§4): the priorities as
    authored, None when left out."""
    template: IsaTerm
    argument_priorities: tuple[int, ...] | None = None
    priority: int | None = None

    def image(self) -> dict[str, Any]:
        return {"form": "mixfix", "template": self.template.unicode,
                **({"argument_priorities": list(self.argument_priorities)}
                   if self.argument_priorities is not None else {}),
                **({"priority": self.priority} if self.priority is not None else {})}


Mixfix = Infix | Binder | Template           # as a node holds an annotation; its store image the construct's shape
TypeMixfix = Infix | Template


@overload
def mixfix_of(raw: TypeMixfix_RawAST) -> TypeMixfix | None: ...
@overload
def mixfix_of(raw: Mixfix_RawAST) -> Mixfix | None: ...
def mixfix_of(raw: Mixfix_RawAST) -> Mixfix | None:
    """The construct's annotation as the node holds it, the symbol or
    template normalised for newlines and tabs alone (§4); a stored image is
    read back through it too, a stored `{"form": "NoSyntax"}`, a form the
    schema no longer has, as none."""
    if cast(str, raw["form"]) == "NoSyntax":
        return None
    if raw["form"] == "mixfix":
        return Template(IsaTerm.from_agent(layout_normalised(raw["template"])),
                        tuple(raw["argument_priorities"]) if "argument_priorities" in raw else None,
                        raw.get("priority"))
    symbol = IsaTerm.from_agent(layout_normalised(raw["symbol"]))
    return Binder(symbol, raw["priority"]) if raw["form"] == "binder" else Infix(raw["form"], symbol, raw["priority"])


def mixfix_text(syntax: Mixfix) -> str:
    """§4's writer, either annotation as Isabelle writes it, the symbol or
    template a string token: `(infixr "#" 65)`, `(binder "∀" 10)`,
    `("⟨_, _⟩")`, `("_ ! _" [100, 101] 100)` — a template's argument
    priorities in brackets and its result priority after them, each when
    given."""
    return f"({_mixfix_body(syntax)})"


def _mixfix_body(syntax: Mixfix) -> str:
    """The annotation without its parentheses, Isabelle's `mixfix_body`."""
    if isinstance(syntax, Template):
        parts = [string_token(syntax.template.unicode)]
        if syntax.argument_priorities is not None:
            parts.append("[" + ", ".join(str(p) for p in syntax.argument_priorities) + "]")
        if syntax.priority is not None:
            parts.append(str(syntax.priority))
        return " ".join(parts)
    form = "binder" if isinstance(syntax, Binder) else syntax.form
    return f"{form} {string_token(syntax.symbol.unicode)} {syntax.priority}"


def mixfix_wire(syntax: Mixfix | None) -> str | None:
    """The annotation as the ML reads it with Isabelle's `Parse.mixfix`
    (§4): `mixfix_text`'s text in `ascii`, the conversion the compile
    applies to a file; None for none."""
    return None if syntax is None else ascii_of_unicode(mixfix_text(syntax))


def type_head_text(parameters: Sequence[Type_Parameter], name: str, syntax: TypeMixfix | None,
                   write: Callable[[str | IsaTerm], str]) -> str:
    """§4's writer of a type's head, as the commands write it: the type
    parameters by `type_parameters_text`, the name through `write`, and
    the syntax by `mixfix_text` when one is given — `'a fset`, `('a, 'b) t
    (infixr "+" 10)`."""
    return " ".join(filter(None, (type_parameters_text(parameters, write), write(name),
                                  mixfix_text(syntax) if syntax is not None else "")))


# --- a constant with an optional annotation (§4), as a class defines it

@dataclass(frozen=True)
class Variable_With_Syntax:
    """A `Constant` as the node holds it (§4): the name, the type or none,
    and the annotation, a `Mixfix` or None when `syntax` is left out."""
    name: IsaTerm
    type: IsaTerm | None
    syntax: Mixfix | None

    def image(self) -> dict[str, Any]:
        """The store's row, the construct's shape in the `unicode` spelling:
        no `syntax` key for none."""
        return {"name": self.name.unicode,
                **({"type": self.type.unicode} if self.type is not None else {}),
                **({"syntax": self.syntax.image()} if self.syntax is not None else {})}

    @classmethod
    def of_image(cls, raw: VariableWithSyntax_RawAST) -> Variable_With_Syntax:
        """The construct's variable, its texts normalised, and a stored image
        read back; the name's grammar is the class's to check."""
        type_ = normalised(raw.get("type", ""))
        return cls(IsaTerm.from_agent(normalised(raw["name"])), IsaTerm.from_agent(type_) if type_ else None,
                   mixfix_of(raw["syntax"]) if "syntax" in raw else None)

    def wire(self) -> tuple[str, str | None, str | None]:
        """The variable as `TAT_Mixfix.fixes` reads it: the name and the type
        in `ascii`, the annotation as `mixfix_wire` sends it."""
        return (self.name.ascii, self.type.ascii if self.type is not None else None, mixfix_wire(self.syntax))


def constants_of(raw: Sequence[VariableWithSyntax_RawAST]) -> tuple[Variable_With_Syntax, ...]:
    """The constants a class defines (§4): each name in the id grammar
    without hyphens first, since the node's name is computed from them
    (`InvalidName`), then read by `Variable_With_Syntax.of_image`; no
    repeat check, which is the field check's."""
    constants: list[Variable_With_Syntax] = []
    for c in raw:
        require_id_name(c["name"], "constant name")
        constants.append(Variable_With_Syntax.of_image(c))
    return tuple(constants)


def check_constants(constants: Sequence[Variable_With_Syntax]) -> None:
    """The field check's part on the constants a class defines (§4): no two
    the same, then each type neither blank nor holding `_` (`InvalidField`)."""
    for i, c in enumerate(constants):
        check_not_bound_twice(c.name, f"constants[{i}].name", [x.name for x in constants[:i]])
    for i, c in enumerate(constants):
        if c.type is None:
            raise InvalidField(f"constants[{i}].type", "must not be blank")
        check_no_dummy_type(c.type, f"constants[{i}].type")


def fixes_text(variables: Sequence[Variable_With_Syntax], write: Callable[[str | IsaTerm], str]) -> str:
    """§4's writer: the variables joined by ` and `, each its name, its type
    after `::` and its annotation by `mixfix_text`; the name and the type
    through `write` — `f :: "'a ⇒ 'a ⇒ 'a" (infixl "⊗" 70)` with
    `print_name`."""
    return " and ".join(_fix_text(v, write, mixfix_text(v.syntax) if v.syntax is not None else "") for v in variables)


def _fix_text(v: Variable_With_Syntax, write: Callable[[str | IsaTerm], str], annotation: str) -> str:
    return " ".join(filter(None, (write(v.name), f":: {write(v.type)}" if v.type is not None else "", annotation)))


# --- the subscript syntax of the constants a concept's block defines (§4)

def subscript_syntax_text(syntaxes: Sequence[IsaTerm]) -> str:
    """`subscript syntax "p⇘𝒮⇙"`, of several constants `subscript syntax
    "even⇘𝒮⇙" and "odd⇘𝒮⇙"` (§4)."""
    return "subscript syntax " + series([string_token(s.unicode) for s in syntaxes], "and")


def constants_recall_text(constants: Sequence[Variable_With_Syntax], syntaxes: Sequence[IsaTerm | None]) -> str:
    """The constants as the agent reads them (§4): `fixes_text` on the stored
    text through `print_name`, each constant's subscript syntax after its
    type, beside the annotation where the agent gave one — `gen :: "'a ⇒ 'a
    ⇒ 'a" (infixl "⊗" 70, subscript syntax "⊗⇘𝒮⇙")`."""
    def annotation(v: Variable_With_Syntax, syntax: IsaTerm | None) -> str:
        parts = [*([_mixfix_body(v.syntax)] if v.syntax is not None else []),
                 *([subscript_syntax_text([syntax])] if syntax is not None else [])]
        return f"({', '.join(parts)})" if parts else ""
    return " and ".join(_fix_text(v, print_name, annotation(v, s))
                        for v, s in zip(constants, syntaxes, strict=True))


# --- the Rep and the Abs function names of a type (§4): the reader, the check, the defaults and the `morphisms`
#     clause

def function_names_of(raw_rep: str | None, raw_abs: str | None) -> tuple[IsaTerm | None, IsaTerm | None]:
    """The fields `rep_function_name` and `abs_function_name`, the
    construct's or the store's, each given name normalised, a blank one
    included; None for a name left out (§4).  Judges nothing."""
    return (IsaTerm.from_agent(normalised(raw_rep)) if raw_rep is not None else None,
            IsaTerm.from_agent(normalised(raw_abs)) if raw_abs is not None else None)


def check_function_names(rep: IsaTerm | None, abs_: IsaTerm | None) -> None:
    """§4's check of the pair: each given name an Isabelle identifier
    Isabelle reads in a term (§5), the two given names, as given, not the
    same — the later refused."""
    if rep is not None:
        check_identifier(rep, "rep_function_name", (), in_term=True)
    if abs_ is not None:
        check_identifier(abs_, "abs_function_name", () if rep is None else (rep,), in_term=True)


def function_names(rep: IsaTerm | None, abs_: IsaTerm | None, type_name: str,
                   prefixes: tuple[str, str]) -> tuple[IsaTerm, IsaTerm]:
    """The two names with the defaults filled in (§4): a name left out is
    its prefix before the type's name."""
    rep_prefix, abs_prefix = prefixes
    return (rep if rep is not None else IsaTerm.from_agent(rep_prefix + type_name),
            abs_ if abs_ is not None else IsaTerm.from_agent(abs_prefix + type_name))


def morphisms_clause(rep: IsaTerm | None, abs_: IsaTerm | None, type_name: str, prefixes: tuple[str, str],
                     write: Callable[[str | IsaTerm], str]) -> str | None:
    """§4's writer of the `morphisms` clause: the two names with the
    defaults filled in, each through `write`; None when neither was
    given."""
    if rep is None and abs_ is None:
        return None
    return "morphisms " + " ".join(write(f) for f in function_names(rep, abs_, type_name, prefixes))


# --- the jobs of a class with proof obligations (§3)

_PRODUCT = ("text", "thread_cpu", "wall")    # the proof as stored (§3); on the wire, a triple in this order

# The setup of one goal's construction by `TAT.Proof_Obligation.construct`
# (§3; DEFINE.md §7), a quadruple on the wire: the task — its name and its
# payload — or None for AoA's `usual`; the goal hint — its text and its
# `whole_prop` patterns — or None; the tactic whitelist, each a method name
# and its interpretation; whether the goal is kept as it stands, AoA's
# automatic Intro not inserted on it.  The hint, the whitelist and the goal
# kept are declared in the goal's proof context, for its construction alone.
Construction_Setup = tuple[tuple[str, Any] | None, tuple[str, list[str]] | None, list[tuple[str, str]], bool]
NO_SETUP: Construction_Setup = (None, None, [], False)


def proof_wire(proof: Any) -> tuple[Any, ...]:
    """A stored proof as the check callbacks read it (§3)."""
    return tuple(proof[k] for k in _PRODUCT)


def proof_from_wire(proof: Any) -> dict[str, Any]:
    """A proof as the construction callbacks report it, stored (§3)."""
    return dict(zip(_PRODUCT, proof))


def product_of(obligations: Sequence[str | None], proofs: Sequence[dict[str, Any]]) -> Any:
    """The product of a construction (§3): each obligation's proof under its
    key; the proof itself for the one goal of a `Proof_Obligation`, which
    has no key."""
    return proofs[0] if None in obligations else dict(zip(obligations, proofs, strict=True))


def proof_in(product: Any, obligation: str | None) -> dict[str, Any] | None:
    """The obligation's proof in a product, None when it holds none."""
    return product if obligation is None else product.get(obligation)


REFUTE = "refute"       # AoA's reason for a refutation, the kind of failure with sentences of its own (§3)


def constructions_from_wire(errors: list[str], product: Any) -> tuple[list[dict[str, Any]] | Failed, int | None]:
    """What `TAT_Proof_Obligation`'s construction loop reports (§3), from
    `forked`'s errors and product, with the index of the goal the run failed
    on, None when it failed on none: one proof per goal in order, stored;
    the failure on a goal — the agent's give-up, its message under AoA's
    reason as the kind, or an error, of no kind —; or the errors that name
    no goal, an interrupt's, joined."""
    if errors:
        return Failed("\n".join(errors)), None
    match product:
        case ["proofs", list(proofs)]:
            return [proof_from_wire(p) for p in proofs], None
        case ["failed", [int(index), str() | None as reason, str(message)]]:
            return Failed(message, reason), index
        case _:
            raise TAT_InternalError(f"not a construction loop's report: {product!r}")


class Proof_Job(jobs.Construction_Job):
    """The proof construction of a class with proof obligations (§3): one
    call of the class's construction callback, which forks the construction
    loop over the open obligations' goals; the product their proofs
    (`product_of`), each the method text with the two times of its replay,
    and the node's check `Proof_Check.passed` from the run's settlement."""

    @classmethod
    def title(cls, plural=False):
        return "proof constructions" if plural else "proof construction"

    @classmethod
    def short_construct_line(cls):
        return "Call `construct` to prove."

    def _failure_sentence(self, failure: Failed, without_assertion: str) -> str:
        """§3's sentence over a failure's message, the node by its shown id:
        the node's `refutation_sentence` when the failure is the agent's
        refutation and the class has one; else `Failed to prove that
        <assertion>:` with the node's `failed_assertion`; else
        `without_assertion`."""
        node = self.node
        assert isinstance(node, With_Proof_Obligations)
        if failure.kind == REFUTE:
            refutation = node.refutation_sentence(self.shown_id)
            if refutation is not None:
                return f"{refutation}:"
        assertion = node.failed_assertion(self.shown_id)
        return without_assertion if assertion is None else f"Failed to prove that {assertion}:"

    def failure_header(self, failure) -> str | None:
        """§3: `_failure_sentence` while the failure is still owed — the
        obligation it names open, or, for a failure naming none, any
        obligation open —; None once an evaluation has gone through under
        which it is not, the block then stale."""
        node = self.node
        assert isinstance(node, With_Proof_Obligations)
        open_, failed = node.open_obligations(), node.failed_obligation
        if open_ is not None and not (failed in open_ if failed is not None else open_):
            return None
        return self._failure_sentence(failure, "No proof was found:")

    def finished_notification(self, outcome):
        if isinstance(outcome, Succeeded):
            return f"`{self.shown_id}` is proven."
        return with_message(self._failure_sentence(outcome, f"No proof of `{self.shown_id}` was found:"),
                            outcome.message)

    def _check(self):
        """§3's table: nothing is constructed on a node that owes no proof;
        a proof is constructed where none stands, or where the one
        standing failed its check; a proof not yet checked, or checked and
        passed, stands."""
        node = self.node
        assert isinstance(node, With_Proof_Obligations)
        if not node.owes_proof():
            return False
        if not isinstance(self.outcome, Succeeded):
            return True
        return isinstance(node.check_outcome(), Failed)

    def _switches(self) -> tuple[bool, bool]:
        """The conversation's experience switches, reading and saving
        (CONFIGURATION.md), which every construction's callback takes."""
        configuration = self.node.forest().conversation.configuration
        return configuration.read_experience, configuration.write_experience

    def load(self):
        return Load(CPU_Share(45), LONG)                # a first value, to be measured

    async def _run(self):
        node = self.node
        assert isinstance(node, With_Proof_Obligations)
        obligations = node.open_obligations()
        assert obligations                              # a node that owes no proof is not started (`_check`)
        callback, arguments = node.construct_call()
        constructions, index = constructions_from_wire(*await self.forked(callback, (arguments, self._switches())))
        if isinstance(constructions, Failed):
            node.failed_obligation = obligations[index] if index is not None else None
            return constructions
        node.failed_obligation = None
        node.attach_evaluation_job(Proof_Check.passed(node))
        return Succeeded(product_of(obligations, constructions))


class Proof_Check(jobs.Evaluation_Job):
    """The proof check of a class with proof obligations (§3): one call of the
    class's check callback, which forks the check loop — every open
    obligation's stored proof replayed on its goal, in order, through the
    function AoA exports —; no theorem out, or no proof in the product, is
    `FAILED` with an empty message."""

    @classmethod
    def title(cls, plural=False):
        return "proof checks" if plural else "proof check"

    @classmethod
    def failure_header(cls, failure):
        return "The proof no longer holds:"

    @classmethod
    def failure_notification(cls, ids, automatic):
        several = len(ids) > 1
        if automatic:
            tail = (", so " + ("their proof constructions were" if several else "its proof construction was")
                    + " started automatically; call `check_construct` before you exit")
        else:
            tail = ". Call `construct` to prove " + ("them" if several else "it") + " again"
        return jobs.listed(ids, lambda of: f"The proof {of} no longer holds{tail}.",
                           "The following proofs no longer hold"
                           + (tail if automatic else "; call `construct` to prove them again") + ":",
                           preposition="of")

    @classmethod
    def passed(cls, node):
        """The check a proof construction attaches at its settlement (§3):
        `PASSED` without running."""
        job = cls(node, None)
        job.outcome = PASSED
        return job

    def _proofs(self) -> list[dict[str, Any] | None]:
        """What the check replays: the open obligations' proofs, None where
        there is none."""
        node = self.node
        assert isinstance(node, With_Proof_Obligations)
        job, obligations = node.job(), node.open_obligations()
        # a check runs on an evaluated node whose proof SUCCEEDED (CONSTRUCT_INTERACTION §3.3)
        assert obligations is not None and job is not None and isinstance(job.outcome, Succeeded)
        return [proof_in(job.outcome.product, o) for o in obligations]

    def load(self):
        return self._load

    @cached_property
    def _load(self) -> Load:
        """One thread, for as long as the proofs' replay took when they were
        made; kept, since the proofs stand as long as the job does."""
        return Load(Threads(1), sum(proof["wall"] for proof in self._proofs() if proof is not None) / 1000)

    def work_call(self):
        node = self.node
        assert isinstance(node, With_Proof_Obligations)
        return node.check_call([proof_wire(p) if p is not None else None for p in self._proofs()])


# --- the proofs a tree's file carries (§3; COMPILATION.md §3)

class Proof_Keys:
    """A tree's proof keys, `out.data(Proof_Keys)` (§3): each proof the
    tree's file carries takes its key as `proof_text` writes it, and the
    record under each key — the key and the proof — is recorded once, in
    emit order, so that the file and its store come from one object."""

    def __init__(self, out: Tree_Output):
        self.tree = out.tree
        self.taken: dict[str, str] = {}         # each hash taken, with the proof text stored under it
        self.counter = 0                        # the last N of `ID<N>`
        self.records: list[tuple[str, tuple[Any, ...]]] = []    # each key with its proof, `proof_wire`'s

    def proof_text(self, hash_: str | None, proof: dict[str, Any]) -> str:
        """A standing proof's terminal proof, its goal's hash None when the
        node records none: `by stored_proof` under a hash no other proof
        took, its key the hash, or under one the same proof took; else `by
        (stored_proof ID<N>)`, N counted from 1 in the file's order."""
        text = proof["text"]
        if hash_ is not None and self.taken.get(hash_, text) == text:
            if hash_ not in self.taken:
                self.taken[hash_] = text
                self.records.append((hash_, proof_wire(proof)))
            return "by stored_proof"
        self.counter += 1
        key = f"ID{self.counter}"
        self.records.append((key, proof_wire(proof)))
        return f"by (stored_proof {key})"

    async def emit_auxiliary(self, folder: Path) -> None:
        """The records, in emit order, appended to the tree's store in
        `folder` by `TAT.Proof_Obligation.append_proof`, in one round trip;
        a failed write ends the compile."""
        await isabelle_driver.call(self.tree.forest().conversation, "TAT.Proof_Obligation.append_proof",
                                   (str(folder), self.tree.name, self.records))


# --- the words of the mark (§3), one computation for every class whose line
#     reads `(<status>, <proof>)`, `With_Proof_Obligations.mark`

def proven(node: Node) -> bool:
    """Whether the node's proof stands: `proof` `SUCCEEDED` and the proof
    check `PASSED` (§3) — what `by stored_proof` and `valid definition` need."""
    job = node.job()
    assert job is not None
    return isinstance(job.outcome, Succeeded) and node.check_outcome() is PASSED


def unverified(node: With_Proof_Obligations) -> bool:
    """Whether a class that defines reads `unverified definition` (§3):
    under `ready`, while it owes a proof — `owes_proof()` — that does not
    stand."""
    return node.owes_proof() and isinstance(node.job_operation_status(), Ready) and not proven(node)


def proof_mark(node: With_Proof_Obligations) -> str:
    """The two slots, `(<status>, <proof>)` (§3): the first the class's word
    for `job_operation_status()`; the second from the job's outcome and
    the check, left out under the invalid word, a stored proof left out
    under `not evaluated`.  A class that defines sets `unverified_word`:
    then under `ready` the line is `valid_word` alone when the node owes
    nothing — `owes_proof()` false, or the proof standing — and
    `unverified_word` with the proof's word otherwise; `proven` never
    appears."""
    status = node.job_operation_status()       # what `can_start` and the failure blocks read too
    if isinstance(status, CannotEvaluate):
        return node.invalid_word
    evaluated = isinstance(status, Ready)
    if evaluated and node.unverified_word is not None:
        if not unverified(node):
            return node.valid_word
        first = node.unverified_word
    else:
        first = node.valid_word if evaluated else "not evaluated"
    job = node.job()
    assert job is not None
    outcome = job.outcome
    if outcome is RUNNING:
        proof = "proving"
    elif isinstance(outcome, Failed):
        proof = "failed to prove"
    elif isinstance(outcome, Succeeded):
        if not evaluated:
            return first
        check = node.check_outcome()
        proof = ("unchecked proof" if check is None else "proof checking" if check is RUNNING
                 else "proven" if check is PASSED else "bad proof")
    else:
        proof = "proof not started"
    return f"{first}, {proof}"


class With_Proof_Obligations(Node):
    """The base of a class whose commands open proof obligations (§3):
    `Proof_Obligation` below, one command opening one goal; `Define`, up
    to two goals on two commands (DEFINE.md); `Inductive`, one lemma per
    monotonicity fact its evaluation supplies as a lemma (INDUCTIVE.md);
    `ConceptInstance`, the equalities of a component's values and the
    axioms, on two commands (CONCEPT_INSTANCE.md).
    It holds the two job classes, which every such class shares and which
    read its obligations by `open_obligations()` and reach its callbacks by
    `construct_call()` and `check_call()`, and what the proofs' standing
    decides: the mark's three words and the two-slot `mark`, the terminal
    proof `proof_text()`, the amend's carry by `goal_structure()`,
    `owes_proof()`, and `_unfinished` by it.  It records the open
    obligations' goals' hashes, `goal_hashes`, through
    `_record_goal_hashes`, and stores them around the class's own fields:
    the open obligations an evaluation leaves — their keys and their goals'
    hashes, in command order — are compared with the stored ones, and a
    check made for other obligations answers for none of them (§3).  It, or
    a base derived from it, is taken before the framework base: `class
    Define(Defining_Constants, Leaf)`.  Derives from `Node`, so that the
    abstract methods are enforced at the class's first instantiation."""

    construction_job_class = Proof_Job
    evaluation_job_class = Proof_Check

    valid_word: ClassVar[str]               # the mark's first slot under `ready` ...
    invalid_word: ClassVar[str]             # ... and under `cannot_evaluate`
    unverified_word: ClassVar[str | None] = None    # a class that defines: its word while it owes a proof

    failed_obligation: str | None = None    # recorded by the construction (§3): the key of the obligation its last run
                                            # did not prove; None after a success and a failure naming none
    goal_hashes: tuple[str, ...] | None = None  # recorded by the evaluation that records the obligations (§3): the
                                                # open obligations' goals' hashes in `open_obligations()` order;
                                                # stored; None before any evaluation

    @abstractmethod
    def goal_structure(self) -> Any:
        """The fields that determine the goals, `english` aside, each
        `IsaTerm` as its `ascii`: what an amend compares with `==` (§3)."""

    @abstractmethod
    def message(self) -> Any:
        """What the evaluation sends the class's callback: its fields as
        structure, `goal_structure()` its goal part (§3)."""

    @abstractmethod
    def open_obligations(self) -> Sequence[str | None] | None:
        """The obligations the last evaluation left open, in command order
        (§3), each its key — what the product holds its proof under and
        `failed_obligation` names it by; None, no key, for the one goal of a
        `Proof_Obligation` —; None while no evaluation has gone through.  A
        goal with no subgoal is owed no proof and is none of them."""

    @abstractmethod
    def construct_call(self) -> tuple[str, Any]:
        """The callback that forks the construction loop over the open
        obligations' goals, in their order, and its arguments, to which the
        job adds the switches (§3)."""

    @abstractmethod
    def check_call(self, proofs: Sequence[tuple[Any, ...] | None]) -> tuple[str, Any]:
        """The callback that forks the check loop over the open obligations'
        goals and its arguments (§3); `proofs` are the goals' proofs in
        order, each `proof_wire`'s, None for one the product lacks."""

    def _record_goal_hashes(self, stored: Sequence[str | None] | None, hashes: Sequence[str]) -> None:
        """Record the open obligations' goals' hashes, in `open_obligations()`
        order, for the class's answer hook once it has recorded the
        obligations, `stored` what `open_obligations()` answered before it
        recorded anything; the stored check cleared when the open
        obligations — their keys and their goals' hashes — differ from the
        stored ones (§3).  A node stored with no hashes is so checked
        again."""
        before = stored, self.goal_hashes
        self.goal_hashes = tuple(hashes)
        if before != (self.open_obligations(), self.goal_hashes):
            self._clear_check()

    @abstractmethod
    def _fields_to_store(self, rows: Node_Rows) -> None:
        """The class's `to_store`: its own fields."""

    @classmethod
    @abstractmethod
    def _fields_from_store(cls, config: NodeConfig, rows: Node_Rows) -> Self:
        """The class's `from_store`: the node from its own fields."""

    @final
    def to_store(self, rows):
        """The class's fields, then `goal_hashes`."""
        self._fields_to_store(rows)
        rows.put("goal_hashes", list(self.goal_hashes) if self.goal_hashes is not None else None)

    @final
    @classmethod
    def from_store(cls, config, rows):
        """The class's node, then `goal_hashes`, None on a node stored
        before the field."""
        node = cls._fields_from_store(config, rows)
        hashes = rows.fields().get("goal_hashes")
        node.goal_hashes = tuple(hashes) if hashes is not None else None
        return node

    def owes_proof(self) -> bool:
        """Whether the node has a proof to owe (§3): an obligation open."""
        return bool(self.open_obligations())

    def _unfinished(self):
        return super()._unfinished() if self.owes_proof() else None     # a node owing nothing is finished

    def failed_assertion(self, shown_id: str) -> str | None:
        """What the construction that failed was to prove, the clause after
        `Failed to prove that` in `Proof_Job`'s two failure sentences (§3),
        the node named by `shown_id`; None, the default, names nothing and
        leaves the sentences `No proof was found`.  `Theorem` and
        `ConceptInstance` keep the default; `Define`'s names the failed obligation (DEFINE.md §7), the
        other classes that define name what theirs proves."""
        return None

    def refutation_sentence(self, shown_id: str) -> str | None:
        """The sentence `Proof_Job`'s two failure sentences become when the
        agent refuted the obligation (§3), the node named by `shown_id` —
        what may fail, without the colon: `` Function `definition_sum_upto`
        may not terminate ``; None, the default, leaves them as for any
        failure."""
        return None

    def _carries_job_from(self, old):
        return old.goal_structure() == self.goal_structure()    # the proofs stand when the goals do (§3)

    def mark(self, mode, depth):
        """Two slots, `(<status>, <proof>)`, by `proof_mark` with the class's
        words (§3)."""
        return proof_mark(self)

    def proof_text(self, out: Tree_Output, obligation: str | None) -> str:
        """The terminal proof of an obligation after its command, `out` the
        tree's (§3): `.` for one not open, whose goal has no subgoal; while
        the proof stands, the obligation's proof under its key in the tree's
        `Proof_Keys` — `by stored_proof` or `by (stored_proof ID<N>)` —,
        which a build finds in the theory's store; `sorry` otherwise."""
        obligations = self.open_obligations()
        assert obligations is not None              # a node written is one evaluated (`can_emit`)
        if obligation not in obligations:
            return "."
        if not proven(self):
            return "sorry"
        job = self.job()
        assert job is not None and isinstance(job.outcome, Succeeded)
        proof = proof_in(job.outcome.product, obligation)
        assert proof is not None                    # the check passed: every open obligation has its proof
        hash_ = self.goal_hashes[obligations.index(obligation)] if self.goal_hashes is not None else None
        return out.data(Proof_Keys).proof_text(hash_, proof)


class Defining_Constants(With_Proof_Obligations):
    """The base of a class whose command defines constants, `Define` and
    `Inductive` (§4): the subscript syntaxes its evaluation records, one per constant,
    None for a constant that has none, shown in the constants' line where
    the class writes it (`constants_recall`) and otherwise in the mark."""

    constants: tuple[Variable_With_Syntax, ...]
    subscript_syntaxes: tuple[IsaTerm | None, ...] | None    # recorded by every evaluation that goes through; stored

    def standing_syntaxes(self) -> tuple[IsaTerm | None, ...]:
        """The recorded syntaxes while the definition stands, its operation
        `Ready`; none otherwise."""
        if self.subscript_syntaxes is not None and isinstance(self.job_operation_status(), Ready):
            return self.subscript_syntaxes
        return (None,) * len(self.constants)

    def _syntaxes_to_tell(self) -> tuple[str, tuple[int, str]] | None:
        """The mark's part on the syntaxes and its key in the seen set, which
        holds the text, so that a changed one is told again (PRINT.md §4);
        None where no constant has one."""
        syntaxes = [s for s in self.standing_syntaxes() if s is not None]
        if not syntaxes:
            return None
        text = subscript_syntax_text(syntaxes)
        return text, (self.identity, text)

    def constants_recall(self) -> str:
        """The constants' line, under `recall` and at a quickview's focus; the
        syntaxes are then seen."""
        if (telling := self._syntaxes_to_tell()) is not None:
            self.forest().agent.seen.add(telling[1])
        return constants_recall_text(self.constants, self.standing_syntaxes())

    def mark(self, mode, depth):
        """The words of §3, then, in a quickview, the syntaxes the agent has
        not seen, unless the constants' line under it tells them."""
        mark = super().mark(mode, depth)
        if mode is BRIEFING or mode is RECALL or self._shows_fields(mode, depth) \
                or (telling := self._syntaxes_to_tell()) is None:
            return mark
        text, key = telling
        seen = self.forest().agent.seen
        if key in seen:
            return mark
        seen.add(key)
        return f"{mark}, {text}"


class Proof_Obligation(With_Proof_Obligations):
    """The base of a class whose command opens exactly one goal, which is
    admitted, the class's `after_admission` step following in the same
    operation (§3): the operation the goal opens on, the class's
    `job_operation` — a `Leaf`'s one operation here, a block's beginning
    in `Beginning_Proof_Obligation`.  Taken before the framework base: `class
    Theorem(Proof_Obligation, Leaf)`.  The tree holds no
    proof: every evaluation admits the goal, the proof construction finds
    the proof, the proof check replays it, and the file carries `by
    stored_proof`."""

    job_operation = Operation_Name.THE_OPERATION

    evaluation_callback: ClassVar[str]      # the class's callback, built by `TAT_Proof_Obligation.register`
                                            # from its two steps, `open_goal` and `after_admission` (§3)

    goal_state: Isar_State_Slot             # the state with the goal open and no step taken, held
                                            # exactly while `job_operation_status()` is `Ready`; never stored

    def __init__(self, parent: NonLeaf_Node, state: Isar_State_Slot):
        super().__init__(parent, state)
        self.goal_state = Isar_State_Slot.assign(state.conversation)

    def _states_inside(self, out=None):
        out = super()._states_inside(out)
        out.append(self.goal_state)
        return out

    def _slots_written_by(self, operation):
        return (self.goal_state,) if operation is type(self).job_operation else ()

    def open_obligations(self):
        """Its one goal, owed from the start; none once an evaluation has
        found it without a subgoal, and recorded no hash (§3)."""
        return () if self.goal_hashes == () else (None,)

    def construct_call(self):
        """`goal_state` with the empty setup (§3)."""
        return "TAT.Proof_Obligation.construct", [(self.goal_state.to_msgpack(), NO_SETUP)]

    def check_call(self, proofs):
        """`goal_state` with its proof (§3)."""
        [proof] = proofs
        return "TAT.Proof_Obligation.check", [(self.goal_state.to_msgpack(), proof)]

    def record_from_evaluation(self, what: Any) -> tuple[IsaTerm, ...]:
        """What the two steps yielded, `[a, b]` on the wire, recorded on the
        node; answers the messages the `Ready` carries (§3).  The default
        records nothing and answers `()`."""
        return ()

    @final
    def _goal_call(self) -> Operation_Call:
        """The class's callback (§3) with `job_operation`'s input slot,
        `goal_state`, its resulting slot and `message()`: the goal opened
        into `goal_state`, admitted into the resulting slot with the
        class's commands after the admission.  With `_goal_answer`, what the
        two hooks of `job_operation` are."""
        input_slot, resulting_slot = self.operation_slots(type(self).job_operation)
        return Operation_Call(
            type(self).evaluation_callback,
            (input_slot.to_msgpack(), self.goal_state.to_msgpack(), resulting_slot.to_msgpack(), self.message()))

    @final
    def _goal_answer(self, answer: Any) -> Ready | CannotEvaluate:
        """The answer is the messages and, when there are none, the goal's
        hash, None for a goal with no subgoal, and what the two steps
        yielded: the messages make the operation an obstacle; none records
        the hash and is `Ready` carrying what `record_from_evaluation`
        answers."""
        messages, what = answer
        if messages:
            return status_of_errors(messages)
        hash_, what = what
        self._record_goal_hashes(self.open_obligations(), [hash_] if hash_ is not None else [])
        return Ready(self.record_from_evaluation(what))

    @final
    def _opr_call(self):
        return self._goal_call()

    @final
    def _opr_answer(self, answer):
        return self._goal_answer(answer)


class Beginning_Proof_Obligation(Proof_Obligation):
    """`Proof_Obligation` whose goal opens on a `StdBlock`'s beginning (§3):
    `class QuotientType(Beginning_Proof_Obligation, Lifting_Closing)`,
    `class Typedef(Beginning_Proof_Obligation, Lifting_Closing)`.  The
    jobs depend on the beginning alone, so the children and the class's
    own ending leave the proof standing."""

    job_operation = Operation_Name.BEGINNING

    @final
    def _beginning_opr_call(self):
        return self._goal_call()

    @final
    def _beginning_opr_answer(self, answer):
        return self._goal_answer(answer)


# --- Lifting_Closing (§6)

def lifting_closing_text(name: str) -> str:
    """§6's two lines, `lifting_update t.lifting` then `lifting_forget
    t.lifting`, the bundle's name bare — `t.lifting` is one token to
    Isabelle's outer lexer even where `t` is a keyword: what
    `Lifting_Closing`'s ending writes for its type and `LiftingContext`'s
    for each type it opened (LIFTING_CONTEXT.md §5)."""
    return f"lifting_update {name}.lifting\nlifting_forget {name}.lifting"


# §6's two sentences, the one home of each: what a block on the base says while it refuses children, and the
# description its `children` field carries
LIFTING_REFUSAL = ("For technical reasons, this subtype does not support lifting; you cannot use the transfer tactic or"
                   " lift_definitions on this type.")
LIFTING_CHILDREN_DESCRIPTION = ("lift_definitions and lemmas whose proofs transfer the defined type to its representation"
                                " type. Outside this block the defined type is opaque — its representation is closed to"
                                " lift_definition and the transfer tactic — unless a lifting_context opens it again")
# §6's children header, `Lifting_Block`'s (PRINT.md §2)
LIFTING_CHILDREN_HEADER = "lifting context"


class Lifting_Block(StdBlock):
    """The plugin's `StdBlock` inside which a Lifting setup is open (§6):
    `Lifting_Closing` and `LiftingContext` derive from it.  It sets the
    children header, and its `cannot_hold` refuses a `Type_Definition` at
    any depth (§1)."""

    def cannot_hold(self, descendant, depth) -> str | None:
        return MOVE_IT_OUT if isinstance(descendant, Type_Definition) else None

    children_header = LIFTING_CHILDREN_HEADER


class Lifting_Closing(Lifting_Block, Type_Definition):
    """The plugin's `StdBlock` whose ending closes the Lifting setup its
    beginning made (§6): `lifting_update t.lifting` then `lifting_forget
    t.lifting`, `t` the node's `name`.  It defines `_ending_opr_call` and
    `emit_ending` together (PLUGIN_SYSTEM §5); a class on it writes neither.
    While `is_lifting_setup_made()` answers false the block refuses children and
    its ending runs nothing and writes nothing.  A class takes it as its
    framework base, after the class that sets its `job_operation`: `class
    QuotientType(Beginning_Proof_Obligation, Lifting_Closing)`; listed
    before that class, it puts `StdBlock`'s abstract `_beginning_opr_call`
    first, and the class cannot be instantiated.  From the class's
    `_definition` it writes the print and the beginning's command (§6)."""

    english: str

    @abstractmethod
    def _definition(self, write: Callable[[str | IsaTerm], str]) -> tuple[str, str, str | None]:
        """The class's: the type's head, what follows its `=`, and the
        `morphisms` clause, None when neither function name was given —
        each piece of text through `write` (the theory's `print_name` for
        the file, the module-level one for the agent)."""

    @abstractmethod
    def proof_text(self, out: Tree_Output, obligation: str | None) -> str:
        """The class's, from `Proof_Obligation` (§3): the terminal proof."""

    def print_fields(self, indent, out, mode, depth):
        """The class's §8, against no keyword, no line keyed: under `Recall`
        at depths 0 and 1, the definition on one line and `english`; at a
        quickview's focus, the head and the `morphisms` clause without
        what follows `=`, and `english`."""
        head, body, morphisms = self._definition(print_name)
        definition = f"{head} = {body}" if mode is RECALL else head
        emit_lines(indent, out, "\n".join([" ".join(filter(None, (definition, morphisms))), self.english]))
        return False

    def _command_lines(self, write: Callable[[str | IsaTerm], str], out: Tree_Output) -> list[str]:
        """The class's §5: the command, the `morphisms` line when given, the
        terminal proof, `out` the tree's."""
        head, body, morphisms = self._definition(write)
        return [f"{self.kind} {head} = {body}", *([f"  {morphisms}"] if morphisms is not None else []),
                f"  {self.proof_text(out, None)}"]

    @final
    def emit_beginning(self, indent, out):
        """The class's §5: the `text` line, the command's lines; one empty
        line when the block has children — the framework writes the empty
        lines between siblings."""
        emit_lines(indent, out, text_line(self.english))
        emit_lines(indent, out, "\n".join(self._command_lines(self.enclosing(Theory).print_name, out)))
        if self.sub_nodes:
            out.write("\n")
        return indent

    def is_lifting_setup_made(self) -> bool:
        """§6: whether the beginning made the setup — true on the base;
        `Typedef` answers false exactly when its recorded `lifting` is
        false."""
        return True

    def refuses_children(self) -> bool:
        return not self.is_lifting_setup_made()

    def cannot_hold(self, descendant, depth) -> str | None:
        """§6: `Lifting_Block`'s answer first; then, while the block refuses
        children, every descendant is refused with the sentence."""
        remedy = super().cannot_hold(descendant, depth)
        if remedy is None and self.refuses_children():
            return LIFTING_REFUSAL
        return remedy

    @final
    def _ending_opr_call(self):
        """`TAT.Lifting_Closing.close` with the ending's two slots and the
        type's name, the two transitions as one operation into the
        resulting slot (§6); with no setup made, `StdBlock`'s copy."""
        if not self.is_lifting_setup_made():
            return super()._ending_opr_call()
        input_slot, resulting_slot = self.operation_slots(Operation_Name.ENDING)
        return Operation_Call("TAT.Lifting_Closing.close",
                              (input_slot.to_msgpack(), resulting_slot.to_msgpack(), self.name))

    @final
    def emit_ending(self, indent, out):
        """§6: one empty line, then the two commands by `lifting_closing_text`,
        each on its own line at the block's indent; with no setup made,
        nothing."""
        if not self.is_lifting_setup_made():
            return super().emit_ending(indent, out)
        out.write("\n")
        emit_lines(indent, out, lifting_closing_text(self.name))
        return indent
