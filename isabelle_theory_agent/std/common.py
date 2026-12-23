"""What the classes of the plugin `Isabelle_Std` share
(node_classes/COMMON.md): the `text` line (§2); `With_Proof_Obligations`, the base of the classes
whose commands open proof obligations, and under it `Proof_Obligation`,
the base of those whose one command opens one goal — a `Leaf`'s one
operation, or a block's beginning through `Beginning_Proof_Obligation`
— with its two job classes (§3); `Defining_Constants`, the base of a class
whose command defines constants, which shows their subscript syntax (§4); the
shared `$defs` with their readers and writers, the type parameter's
checks, and the checks of a name (§4, §5); the package's compile hook for AoA's proof
stores (§3; COMPILATION.md §5); `Type_Definition`, the marker of the
type-defining classes, and `MOVE_IT_OUT`, the remedy of §1;
`Lifting_Block`, the plugin's `StdBlock` inside which a Lifting setup
is open, and on it `Lifting_Closing`, the block whose ending closes a type's Lifting setup, its ML half
Isabelle_Std/ML/TAT_Lifting_Closing.ML, with `lifting_closing_text`, the
two lines its ending and `LiftingContext`'s write (§6);
and the theory the plugin declares the forest's theories import
(PLUGIN_SYSTEM §1)."""

from __future__ import annotations

import json
import re
from abc import abstractmethod
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Literal, NotRequired, TypedDict, cast, final, overload

import IsaMini.AoA  # noqa: F401  # the remote procedure `IsaMini.AoA`, served by this process (§3)
from Isabelle_RPC_Host.unicode import IsaTerm, ascii_of_unicode, is_identifier, pretty_unicode, symbol_explode

from .. import isabelle_driver, jobs
from ..compile import identity, paths
from ..exceptions import ID_NAME_TEXT, Id_Name_Grammar, InvalidField, InvalidName, TAT_InternalError, series
from ..jobs import PASSED, RUNNING, Failed, Succeeded, with_message
from ..model import (
    BRIEFING, RECALL, CannotEvaluate, Forest, Isar_State_Slot, JSON_Schema, Node, NonLeaf_Node, Ready, StdBlock, Theory,
    emit_lines, print_name, status_of_errors, string_token)
from ..plugin import TAT_compile_hook, TAT_import
from ..prose import latex_of

# every theory of the forest imports it: the `aoa` method, the plugin's AoA tasks and the configuration option
# `typedef_overloaded` (§3, §4)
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


# --- the structure mark in a term the agent submits (§4)

_MARK = re.compile(r"⟦\s*structure\s*(⟧|:)")
# A binder: one of these symbols or words, or what every dotted binder shares, a name or `)` and then a `.`
# that no name continues (`∀x. `, `{x. `, `εx. `, `λ(a, b). `; not `Group.group`, `{1..n}`, `1.5`)
_BINDER = re.compile(r"[∀∃∄λ⋀∑∏⋃⋂%]|\b(?:ALL|EX|THE|SOME|LEAST|GREATEST|case|let)\b|[\w')]\.(?![\w'.])")
_NAME = re.compile(r"[\w'.⇩]+")         # `⇩`: a subscript that Unicode has no character for, `group⇩C`


def concept_predicate(type_text: str) -> str | None:
    """A concept's predicate as a type written for it names it: the type
    constructor written last, `comm_group` of `'a comm_group`; None where
    the text ends with no name."""
    m = re.search(_NAME.pattern + "$", pretty_unicode(type_text))
    return m.group() if m is not None else None


def _name_ending_at(text: str, end: int) -> int | None:
    """Where the name that ends at `end`, whitespace before `end` skipped,
    starts; None where none ends there."""
    i = end
    while i > 0 and text[i - 1].isspace():
        i -= 1
    j = i
    while j > 0 and _NAME.fullmatch(text[j - 1]):
        j -= 1
    return j if j < i and text[j].isalpha() else None


def _argument_ending_at(text: str, end: int) -> tuple[str, int] | None:
    """The argument that ends at `end`, whitespace skipped: a name, or a
    parenthesised term given with the parentheses; and where it starts."""
    i = end
    while i > 0 and text[i - 1].isspace():
        i -= 1
    if i > 0 and text[i - 1] == ")":
        depth = 0
        for j in range(i - 1, -1, -1):
            depth += {")": 1, "(": -1}.get(text[j], 0)
            if depth == 0:
                return text[j:i], j
        return None
    j = _name_ending_at(text, i)
    return (text[j:i], j) if j is not None else None


def _structure_and_type(argument: str) -> tuple[str, str | None]:
    """A marked application's argument as the structure, a type written on
    it taken off: `(G :: T)` gives `G` and `T`, `(quotient N)` gives
    `quotient N`."""
    if not argument.startswith("("):
        return argument, None
    inner, depth = argument[1:-1], 0
    for k, c in enumerate(inner):
        depth += {"(": 1, ")": -1}.get(c, 0)
        if depth == 0 and inner.startswith("::", k):
            return inner[:k].strip(), inner[k + 2:].strip()
    return inner.strip(), None


def _marked_application(text: str, mark: re.Match[str]) -> tuple[str, str | None, int] | None:
    """The structure and the concept a mark gives (§4), and where its
    application starts: the predicate and its one argument right before
    `⟦structure⟧`, or alone after `structure:`, with nothing before the
    predicate that it could be an argument of; the concept only from a type
    written on the structure whose constructor is the predicate's name.
    None where it cannot be read, a binder standing earlier included."""
    if _BINDER.search(text[:mark.start()]):
        return None
    if mark.group(1) == "⟧":
        argument = _argument_ending_at(text, mark.start())
        if argument is None:
            return None
        start = _name_ending_at(text, argument[1])
        if start is None:
            return None
        k = start
        while k > 0 and text[k - 1].isspace():
            k -= 1
        if k > 0 and (_NAME.fullmatch(text[k - 1]) or text[k - 1] in ")]}"):
            return None
        predicate, written = text[start:argument[1]].strip(), argument[0]
    else:
        close = text.find("⟧", mark.end())
        m = re.fullmatch(rf"\s*({_NAME.pattern})\s+(\([^⟧]*\)|{_NAME.pattern})\s*",
                         text[mark.end():close if close >= 0 else None])
        if m is None or not m.group(1)[0].isalpha():
            return None
        predicate, written, start = m.group(1), m.group(2), mark.start()
    structure, type_ = _structure_and_type(written)
    concept = type_ if type_ is not None and concept_predicate(type_) == predicate else None
    return structure, concept, start


def check_structure_marks(term: IsaTerm, field: str, place: Literal["premise", "statement", "elsewhere"]) -> None:
    """§4's refusal of a term that writes the structure mark, in either
    spelling, with the remedy for where it stands: a premise's `term` that
    is the marked application alone, a statement's other terms, a term
    where no statement is.  What the remedy holds is read from the text,
    `...` for what cannot be."""
    text = pretty_unicode(term.ascii)          # either spelling of the mark, `\<lbrakk>structure` too
    mark = _MARK.search(text)
    if mark is None:
        return
    read = _marked_application(text, mark)
    structure, concept = (read[0], read[1]) if read is not None else (None, None)

    def value(v: str | None) -> str:
        return json.dumps(v, ensure_ascii=False) if v is not None else "..."
    premise = '{"structure": ' + value(structure) + ', "concept": ' + value(concept) + "}"
    if place == "elsewhere":
        remedy = f"write the subscript, e.g. `x *⇘{structure if structure is not None else '...'}⇙ y`"
    elif place == "premise" and read is not None and mark.group(1) == "⟧" and \
            text[:read[2]].strip() == "" and text[mark.end():].strip() == "":
        remedy = f"give this premise as `{premise}`"
    else:
        remedy = f"add a premise `{premise}`"
    raise InvalidField(field, f"must not use `⟦structure⟧`: {remedy}")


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


def _type_variables(ascii: str) -> set[str]:
    """The type-variable tokens of a piece of Isabelle text in `ascii`: each
    maximal run of identifier symbols — a letter or letter symbol, a
    digit, an underscore, a prime, a subscript — that starts with a prime
    and continues as an identifier, so `'a` is one and `'ab`, `'a⇩1` and
    `x'a` are not it; taken outside cartouches, since Isabelle's lexer
    reads a cartouche, and so an inner comment's body, as no part of the
    type."""
    found: set[str] = set()
    run, depth = "", 0
    for symbol in [*symbol_explode(ascii), " "]:
        if symbol == "\\<open>":
            depth += 1
        elif symbol == "\\<close>":
            depth = max(depth - 1, 0)
        elif depth == 0 and (is_identifier(symbol) or symbol in "0123456789_'" or symbol == "\\<^sub>"):
            run += symbol
            continue
        if run.startswith("'") and is_identifier(run[1:]):
            found.add(run)
        run = ""
    return found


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
    the same, then no type blank (`InvalidField`)."""
    for i, c in enumerate(constants):
        check_not_bound_twice(c.name, f"constants[{i}].name", [x.name for x in constants[:i]])
    for i, c in enumerate(constants):
        if c.type is None:
            raise InvalidField(f"constants[{i}].type", "must not be blank")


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


# --- Proof_Obligation and its jobs (§3)

_PRODUCT = ("text", "thread_cpu", "wall")    # the proof as stored (§3); on the wire, a triple in this order

# The setup of one call of `TAT.Proof_Obligation.construct` (§3; DEFINE.md
# §7), a quadruple on the wire: the task — its name and its payload — or
# None for AoA's `usual`; the goal hint — its text and its `whole_prop`
# patterns — or None; the tactic whitelist, each a method name and its
# interpretation; whether the goal is kept as it stands, AoA's automatic
# Intro not inserted on it.  The hint, the whitelist and the goal kept are
# declared in the goal's proof context for the call alone.
Construction_Setup = tuple[tuple[str, Any] | None, tuple[str, list[str]] | None, list[tuple[str, str]], bool]
NO_SETUP: Construction_Setup = (None, None, [], False)


def proof_wire(product: Any) -> tuple[Any, ...]:
    """A stored proof as `TAT.Proof_Obligation.check` reads it (§3)."""
    return tuple(product[k] for k in _PRODUCT)


def proof_from_wire(product: Any) -> dict[str, Any]:
    """A proof as `TAT.Proof_Obligation.construct` reports it, stored (§3)."""
    return dict(zip(_PRODUCT, product))


REFUTE = "refute"       # AoA's reason for a refutation, the kind of failure with sentences of its own (§3)


def construction_from_wire(errors: list[str], product: Any) -> dict[str, Any] | Failed:
    """What a call of `TAT.Proof_Obligation.construct` reports (§3), from
    `forked`'s errors and product: the proof, stored, or the failure — the
    errors joined, or the agent's give-up, its message under AoA's reason
    as the kind."""
    if errors:
        return Failed("\n".join(errors))
    match product:
        case ["proof", proof]:
            return proof_from_wire(proof)
        case ["gave_up", [str(reason), str(message)]]:
            return Failed(message, reason)
        case _:
            raise TAT_InternalError(f"not a construction's report: {product!r}")


def constructions_from_wire(errors: list[str], product: Any) -> tuple[list[dict[str, Any]] | Failed, int | None]:
    """What `TAT_Proof_Obligation`'s construction loop reports (§3), from
    `forked`'s errors and product, with the index of the goal the run failed
    on, None when it failed on none: one proof per goal in order, stored;
    the agent's give-up on a goal, its message under AoA's reason as the
    kind; or the errors joined."""
    if errors:
        return Failed("\n".join(errors)), None
    match product:
        case ["proofs", list(proofs)]:
            return [proof_from_wire(p) for p in proofs], None
        case ["gave_up", [int(index), str(reason), str(message)]]:
            return Failed(message, reason), index
        case _:
            raise TAT_InternalError(f"not a construction loop's report: {product!r}")


class Proof_Job(jobs.Construction_Job):
    """`Proof_Obligation`'s proof construction (§3): one call of AoA's
    standard entry on the goal `goal_state` holds, forked by
    `TAT.Proof_Obligation.construct`; the product the proof — the method
    text with the two times of its replay — and the node's check
    `Proof_Check.passed` from the run's settlement."""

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

    async def _construct(self, slot: Isar_State_Slot, setup: Construction_Setup = NO_SETUP) -> dict[str, Any] | Failed:
        """One call of `TAT.Proof_Obligation.construct` (§3) on the goal
        `slot` holds, under `setup` and the switches, and what it reports."""
        return construction_from_wire(*await self.forked("TAT.Proof_Obligation.construct",
                                                         (slot.to_msgpack(), setup, self._switches())))

    async def _run(self):
        node = self.node
        assert isinstance(node, Proof_Obligation)
        construction = await self._construct(node.goal_state)
        if isinstance(construction, Failed):
            return construction
        node.attach_evaluation_job(Proof_Check.passed(node))
        return Succeeded(construction)


class Proof_Check(jobs.Evaluation_Job):
    """`Proof_Obligation`'s proof check (§3): the stored product replayed on
    the goal `goal_state` holds, through the function AoA exports, forked
    by `TAT.Proof_Obligation.check` — which replays a list of goals, each
    with its proof, one here; no theorem out is `FAILED` with an empty
    message."""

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

    async def _start(self):
        node = self.node
        assert isinstance(node, Proof_Obligation)
        job = node.job()
        assert job is not None and isinstance(job.outcome, Succeeded)   # a check runs on a node whose proof
                                                                        # SUCCEEDED (CONSTRUCT_INTERACTION §3.3)
        await isabelle_driver.call(self.conversation, "TAT.Proof_Obligation.check",
                                   ([(node.goal_state.to_msgpack(), proof_wire(job.outcome.product))], self.id))


# --- the words of the mark (§3), one computation for every class whose line
#     reads `(<status>, <proof>)`, `With_Proof_Obligations.mark`

def proven(node: Node) -> bool:
    """Whether the node's proof stands: `proof` `SUCCEEDED` and the proof
    check `PASSED` (§3) — what `by aoa` and `valid definition` need."""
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
    monotonicity fact its evaluation supplies as a lemma (INDUCTIVE.md).
    What the proofs' standing decides for every such class: the mark's
    three words and the two-slot `mark`, the terminal proof `proof_text()`,
    the amend's carry by `goal_structure()`, `owes_proof()`, and
    `_unfinished` by it.  A class whose evaluation records its obligations
    clears the stored check when it records other ones (§3).  It, or a base
    derived from it, is taken before the
    framework base: `class Define(Defining_Constants, Leaf)`.  Derives from
    `Node`, so that the abstract methods are enforced at the class's first
    instantiation."""

    valid_word: ClassVar[str]               # the mark's first slot under `ready` ...
    invalid_word: ClassVar[str]             # ... and under `cannot_evaluate`
    unverified_word: ClassVar[str | None] = None    # a class that defines: its word while it owes a proof

    @abstractmethod
    def goal_structure(self) -> Any:
        """The fields that determine the goals, `english` aside, each
        `IsaTerm` as its `ascii`: what an amend compares with `==` (§3)."""

    @abstractmethod
    def message(self) -> Any:
        """What the evaluation sends the class's callback: its fields as
        structure, `goal_structure()` its goal part (§3)."""

    def owes_proof(self) -> bool:
        """Whether the node has a proof to owe (§3): always, the default —
        `Proof_Obligation`'s one goal —; `Define` answers whether an
        obligation is open (DEFINE.md §7), `Inductive` whether its `monos`
        records a lemma (INDUCTIVE.md §7)."""
        return True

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

    def proof_text(self) -> str:
        """The terminal proof after the class's command (§3): `by aoa` when
        the proof stands, `sorry` otherwise; a build finds the proof in the
        theory's proof store."""
        return "by aoa" if proven(self) else "sorry"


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
    the proof, the proof check replays it, and the file carries `by aoa`."""

    construction_job_class = Proof_Job
    evaluation_job_class = Proof_Check
    job_operation = None                    # a Leaf's one operation, which `_eval_opr` runs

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
        return (self.goal_state,) if operation == type(self).job_operation else ()

    def record_from_evaluation(self, what: Any) -> tuple[IsaTerm, ...]:
        """What the two steps yielded, `[a, b]` on the wire, recorded on the
        node; answers the messages the `Ready` carries (§3).  The default
        records nothing and answers `()`."""
        return ()

    @final
    async def _eval_goal(self) -> Ready | CannotEvaluate:
        """The class's callback (§3) with `job_operation`'s input slot,
        `goal_state`, its resulting slot and `message()`: the goal opened
        into `goal_state`, admitted into the resulting slot with the
        class's commands after the admission.  Its answer is the messages
        and, when there are none, what the two steps yielded: the messages
        make the operation an obstacle; none is `Ready` carrying what
        `record_from_evaluation` answers.  What the hook of the class that
        sets `job_operation` runs."""
        input_slot, resulting_slot = self.operation_slots(type(self).job_operation)
        messages, what = await isabelle_driver.call(
            self.forest().conversation, type(self).evaluation_callback,
            (input_slot.to_msgpack(), self.goal_state.to_msgpack(), resulting_slot.to_msgpack(), self.message()))
        if messages:
            return status_of_errors(messages)
        return Ready(self.record_from_evaluation(what))

    @final
    async def _eval_opr(self):
        return await self._eval_goal()


class Beginning_Proof_Obligation(Proof_Obligation):
    """`Proof_Obligation` whose goal opens on a `StdBlock`'s beginning (§3):
    `class QuotientType(Beginning_Proof_Obligation, Lifting_Closing)`,
    `class Typedef(Beginning_Proof_Obligation, Lifting_Closing)`.  The
    jobs depend on the beginning alone, so the children and the class's
    own ending leave the proof standing."""

    job_operation = "beginning"

    @final
    async def _eval_beginning_opr(self):
        return await self._eval_goal()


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
    t.lifting`, `t` the node's `name`.  It defines the ending's two hooks
    together (PLUGIN_SYSTEM §5); a class on it writes neither.  While
    `is_lifting_setup_made()` answers false the block refuses children and
    its ending runs nothing and writes nothing.  A class takes it as its
    framework base, after the class that sets its `job_operation`: `class
    QuotientType(Beginning_Proof_Obligation, Lifting_Closing)`; listed
    before that class, it puts `StdBlock`'s abstract `_eval_beginning_opr`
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
    def proof_text(self) -> str:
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

    def _command_lines(self, write: Callable[[str | IsaTerm], str]) -> list[str]:
        """The class's §5: the command, the `morphisms` line when given, the
        terminal proof."""
        head, body, morphisms = self._definition(write)
        return [f"{self.kind} {head} = {body}", *([f"  {morphisms}"] if morphisms is not None else []),
                f"  {self.proof_text()}"]

    @final
    def emit_beginning(self, indent, out):
        """The class's §5: the `text` line, the command's lines; one empty
        line when the block has children — the framework writes the empty
        lines between siblings."""
        emit_lines(indent, out, text_line(self.english))
        emit_lines(indent, out, "\n".join(self._command_lines(self.enclosing(Theory).print_name)))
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
    async def _eval_ending_opr(self):
        """`TAT.Lifting_Closing.close` with the ending's two slots and the
        type's name, the two transitions as one operation into the
        resulting slot (§6): its messages make the ending an obstacle,
        none is `Ready`; with no setup made, `StdBlock`'s copy."""
        if not self.is_lifting_setup_made():
            return await super()._eval_ending_opr()
        input_slot, resulting_slot = self.operation_slots("ending")
        messages = await isabelle_driver.call(
            self.forest().conversation, "TAT.Lifting_Closing.close",
            (input_slot.to_msgpack(), resulting_slot.to_msgpack(), self.name))
        return status_of_errors(messages)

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


# --- the compile hook (§3; COMPILATION.md §5)

_PROOF_STORE = re.compile(r"(.+?)\.proof-store(?:\..*)?", re.DOTALL)   # `<T>.proof-store`, `<T>.proof-store.*`


@TAT_compile_hook
def remove_proof_stores_of_no_tree(forest: Forest) -> None:
    """The package's compile hook (§3; COMPILATION.md §5): AoA keeps a
    theory's proofs in `<T>.proof-store` beside its file, with
    `<T>.proof-store.*` — its lock and temporary files among them.  Each
    such entry the path listing yields, not a folder, whose folder and `T`
    are no tree's is removed, and nothing else; the folder by its identity,
    as the compile knows its own, since its spelling on disk may differ
    from the session's."""
    directory = forest.conversation.working_directory
    trees = {(identity(directory / tree.file_path().parent), tree.name) for tree in forest.trees()}
    for entry in list(paths(directory)):
        if (entry.kind != "folder" and (found := _PROOF_STORE.fullmatch(entry.path.name))
                and (identity(directory / entry.path.parent), found[1]) not in trees):
            (directory / entry.path).unlink()
