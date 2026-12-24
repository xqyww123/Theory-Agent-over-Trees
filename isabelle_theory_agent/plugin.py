"""Loading node classes (PLUGIN_SYSTEM.md): registration under `@TAT_node`,
the table from `kind` to class that `edit` dispatches on, the `$defs` that
complete the `edit` tool's schema at start, the input layer's repair of
a tool call's strings, the one checker — of a tool call's arguments and
of a submitted construct, each against its schema (MODULE_STRUCTURE
§4.4) — and the argument schema grammar, what a class's TypedDict may
declare.

Importing a plugin's package is what registers its classes, into the
process-wide `registry`, and its compile hooks, imports and guidance, into
registries of their own; `load` imports every package `launch_TAT`
received, after the framework's own classes and guidance, and selects
this conversation's kind table and the rest from the registries
(MODULE_STRUCTURE §4.4), so a second conversation in the process
registers nothing again.  Every check
failure is a `CannotLoadPlugin` (EXCEPTIONS.md §1): a plugin's bug fails
the conversation start.
"""

from __future__ import annotations

import copy
import importlib
import inspect
import itertools
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import UnionType
from typing import (
    Annotated, Any, Literal, NamedTuple, NotRequired, Required, TypeAlias, TypeVar, Union, get_args,
    get_origin, get_type_hints, is_typeddict)

import jsoncomment
import jsonschema
import yaml
from mcp.shared.tool_name_validation import validate_tool_name

from . import model
from .configuration import Configuration
from .jobs import Construction_Job, Evaluation_Job
from .exceptions import (
    IncompatibleFields, InvalidField, MissingField, RawASTError, TAT_InternalError, TAT_StartupError,
    UnexpectedField)
from .model import (NON_EMPTY, Forest, JSON_Schema, Leaf, Node, NonLeaf_Node, StdBlock,
                    Unchained_Node, is_valid_name)
from .store import CONSTRUCT_FRAMEWORK_FIELDS, FRAMEWORK_FIELDS


class CannotLoadPlugin(TAT_StartupError):
    """A package would not import, or a node class or a registration failed
    a check of PLUGIN_SYSTEM §5; `node_class` is None when no class is
    named."""

    def __init__(self, package: str | None, node_class: str | None, reason: str):
        where = (f"{package}.{node_class}" if node_class
                 else package or "the assembled edit schema")
        super().__init__(f"cannot load {where}: {reason}")
        self.package = package
        self.node_class = node_class
        self.reason = reason


# The process-wide registry (PLUGIN_SYSTEM §1): every class registered in
# this process, in registration order, with the kinds its construct schema
# names.  A conversation's kind table is a selection from it, in this
# order — the order agent-facing lists of kinds render in (EXCEPTIONS.md
# §3, `UnknownKind`) and the order of the `Construct` union.
registry: dict[type[Node], list[str]] = {}

CONSTRUCT = "Construct"                        # the union's reserved `$defs` name
GIVEN_LATER = "GivenLater"                     # `children` given in later calls (MCP_SPECIFICATION §3.1)
GIVEN_LATER_ARM = {"type": "string", "enum": [GIVEN_LATER]}   # its arm beside a class's `children` array
_REF = re.compile(r"^#/\$defs/([^/]+)$")
TOOLS_DIRECTORY = Path(__file__).parent / "tools"
FRAMEWORK_TOOL_NAMES = frozenset(path.stem for path in TOOLS_DIRECTORY.glob("*.jsonc"))   # one schema file a tool


_N = TypeVar("_N", bound=Node)
_R = TypeVar("_R", bound=tuple[Any, ...])     # a registry's entry, its module first


def TAT_node(cls: type[_N]) -> type[_N]:
    """Class decorator: check the class (PLUGIN_SYSTEM §5) and register it
    under every kind its construct schema names; the class comes back as
    itself, so that `isinstance` narrows to it."""
    registry[cls] = _check_class(cls)            # nothing is written before the checks pass
    return cls


# A compile hook (COMPILATION.md §5): a function of the forest root, which
# a compile runs after it has written its files.
Compile_Hook: TypeAlias = Callable[[Forest], None]

# The process-wide registry of compile hooks, in registration order
# (PLUGIN_SYSTEM §1), each once; like `registry`, it holds a hook exactly
# while the module defining it is in `sys.modules`.
compile_hooks: dict[Compile_Hook, None] = {}


def TAT_compile_hook(hook: Compile_Hook) -> Compile_Hook:
    """Function decorator: check the hook (PLUGIN_SYSTEM §5) — a plain
    function of one positional argument, neither a coroutine nor a
    generator, either of which a call would make and never run — and
    register it."""
    def refuse(reason: str) -> CannotLoadPlugin:
        return CannotLoadPlugin(getattr(hook, "__module__", None),
                                getattr(hook, "__name__", repr(hook)), reason)
    if not inspect.isfunction(hook):
        raise refuse("a compile hook is a plain function")
    if inspect.iscoroutinefunction(hook):
        raise refuse("a compile hook is not a coroutine; a compile is synchronous")
    if inspect.isgeneratorfunction(hook) or inspect.isasyncgenfunction(hook):
        raise refuse("a compile hook is not a generator")
    parameters = list(inspect.signature(hook).parameters.values())
    if len(parameters) != 1 or parameters[0].kind not in (
            inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
        raise refuse("a compile hook takes one positional argument, the forest root")
    compile_hooks[hook] = None
    return hook


# What the module-level calls below register (PLUGIN_SYSTEM §1), each
# entry with the module that registered it; like `registry`, an entry is
# kept while that module is in `sys.modules`.  A conditional entry ends with
# its `when`, None for always (`load`).
When = Callable[[Configuration], bool]
imports: list[tuple[str, str]] = []                 # the theories the forest's theories import besides the agent's
instructions: list[tuple[str, str, When | None]] = []        # texts every agent has in its context
skills: list[tuple[str, str, Path, When | None]] = []        # a skill's name and directory


@dataclass(frozen=True)
class Tool_Call:
    """One plugin call. The framework resolves and removes `location`.

    `mark_seen` marks an item this call's answer shows: `seen` at once
    within the call, and in the agent's later calls once the answer is
    returned, until the client gives up on the call or the agent's context
    is compacted.  `agent_state` keeps what holds whether or not the answer
    arrives; what holds only if the agent read it is `seen`'s to say."""
    arguments: dict[str, Any]
    conversation: model.Conversation
    slot: model.Isar_State_Slot
    seen: Callable[[str], bool]
    mark_seen: Callable[[str], None]
    agent_state: dict[str, Any]
    configuration: Configuration
    result_bound: int                  # UTF-8 bytes


Tool_Body: TypeAlias = Callable[[Tool_Call], Coroutine[Any, Any, str]]
Tool_Schema: TypeAlias = JSON_Schema | Callable[[model.Conversation, model.Isar_State_Slot, Configuration],
                                               Awaitable[JSON_Schema]]


@dataclass(frozen=True)
class Plugin_Tool:
    name: str
    description: str
    schema: Tool_Schema
    location: str | None
    body: Tool_Body


tools: list[tuple[str, Plugin_Tool, When | None]] = []


def TAT_tool(*, name: str, description: str, schema: Tool_Schema, location: str | None = None,
             when: When | None = None) -> Callable[[Tool_Body], Tool_Body]:
    """Register an async tool. `location` describes a required reading position."""
    def register(body: Tool_Body) -> Tool_Body:
        tools.append((body.__module__, Plugin_Tool(name, description, schema, location, body), when))
        return body
    return register


# The framework's modules that register its own guidance, selected for
# every conversation (PLUGIN_SYSTEM §1); none before its first text.
FRAMEWORK_GUIDANCE_MODULES: tuple[str, ...] = ()

SKILL_NAME = re.compile(r"(?=.{1,64}\Z)[a-z0-9]+(?:-[a-z0-9]+)*")   # both clients' own tools' shape


def _registering_module() -> str:
    """The module whose top level called the registration calling this."""
    return str(sys._getframe(2).f_globals.get("__name__"))


def TAT_import(theory: str) -> None:
    """Module-level call: declare a theory the forest's theories import, in
    the `imports` field's qualified shape, `<session>.<short name>`
    (PLUGIN_SYSTEM §1; node_classes/SESSION_AND_THEORY.md §2)."""
    module = _registering_module()
    if "." not in theory or not model.is_theory_name_item(theory):
        raise CannotLoadPlugin(module, None, f"`{theory}` is not a theory name of the shape `<session>.<short name>`")
    imports.append((module, theory))


def TAT_instructions(text: str, *, when: When | None = None) -> None:
    """Module-level call: a Markdown text every agent of a conversation
    listing the package has in its context — of a conversation whose
    configuration `when` holds of, when given (PLUGIN_SYSTEM §1)."""
    module = _registering_module()
    if not isinstance(text, str) or not text.strip():
        raise CannotLoadPlugin(module, None, "instructions are a string with something other than white space in it")
    instructions.append((module, text, when))


def TAT_skill(directory: str | os.PathLike[str], *, when: When | None = None) -> str:
    """Module-level call: a skill, the directory holding its `SKILL.md`
    and the files beside it in the clients' common format, checked as
    PLUGIN_SYSTEM §5 says, offered as `TAT_instructions` offers a text;
    the skill's name, its directory's."""
    module = _registering_module()
    skill_directory = Path(directory).absolute()
    def refuse(reason: str) -> CannotLoadPlugin:
        return CannotLoadPlugin(module, None, reason)
    if not skill_directory.is_dir():
        raise refuse(f"the skill directory {skill_directory} is not a directory")
    file = skill_directory / "SKILL.md"
    try:
        text = file.read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise refuse(f"the skill directory {skill_directory} holds no file SKILL.md") from None
    except OSError as e:
        raise refuse(f"cannot read {file}: {e.strerror}") from e
    except UnicodeDecodeError as e:
        raise refuse(f"{file} is not UTF-8: {e}") from e
    lines = re.split(r"\r?\n", text)
    if lines[0] != "---" or "---" not in lines[1:]:
        raise refuse(f"{file} does not open with a frontmatter block, the lines between a line `---` and the next")
    block = lines[1:lines.index("---", 1)]
    if any("---" in line for line in block):
        raise refuse(f"the frontmatter of {file} holds `---` inside it, where Claude Code ends the frontmatter")
    try:
        frontmatter = yaml.safe_load("\n".join(block))
    except yaml.YAMLError as e:
        raise refuse(f"the frontmatter of {file} does not parse: {e}") from e
    if not isinstance(frontmatter, dict):
        raise refuse(f"the frontmatter of {file} is not a mapping")
    name = skill_directory.name
    if not SKILL_NAME.fullmatch(name):
        raise refuse(f"the skill name `{name}`, its directory's, is not lowercase letters and digits "
                     f"in words joined by `-`, at most 64 characters")
    if frontmatter.get("name") != name:
        raise refuse(f"the frontmatter of {file} gives no `name` equal to the directory's, `{name}`")
    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        raise refuse(f"the frontmatter of {file} gives no `description` with something other than white space")
    for earlier, registered, *_ in skills:
        if registered == name:
            raise refuse(f"a skill named `{name}` is registered already, by {earlier}")
    skills.append((module, name, skill_directory, when))
    return name


@dataclass(frozen=True)
class Guidance:
    """What a conversation's agents are told beside the schemas and the
    refusals (PLUGIN_SYSTEM §1): the instructions, in order, and the
    skills, by name, each to its directory."""
    instructions: tuple[str, ...] = ()
    skills: Mapping[str, Path] = field(default_factory=dict)


@dataclass(frozen=True)
class Loaded:
    """What `load` hands the conversation, or the compile: its kind table —
    what `edit` dispatches on and `Forest` rebuilds nodes with — the `edit`
    tool's schema with its `$defs` filled in from the table's classes
    (PLUGIN_SYSTEM §4), and the compile hooks the listed packages define,
    in registration order."""
    kinds: dict[str, type[Node]]
    edit_schema: JSON_Schema
    compile_hooks: tuple[Compile_Hook, ...] = ()
    # the job classes the loaded classes name, each once, by title: what the
    # construct tools' existence and descriptions follow (CONSTRUCT_INTERACTION §3.1, §5)
    construction_job_classes: tuple[type[Construction_Job], ...] = ()
    evaluation_job_classes: tuple[type[Evaluation_Job], ...] = ()
    imports: tuple[str, ...] = ()             # the theories the listed packages declare (PLUGIN_SYSTEM §1)
    guidance: Guidance = Guidance()           # the framework's own, then the listed packages'
    tools: tuple[Plugin_Tool, ...] = ()


def load(python_packages: list[str], configuration: Configuration = Configuration()) -> Loaded:
    """Register the framework's classes and guidance unless an earlier
    load did, import every package — importing registers, and a package
    the process holds already registers nothing again — then select this
    conversation's classes and guidance: the framework's, and those
    defined in a listed package or a module under it, a tool, text or skill
    only when its `when`, given, holds of `configuration` — asked here at
    every load, since the registries outlive a conversation; each theory
    and each text once, at its first registration."""
    # a module a failed import dropped from sys.modules re-executes below;
    # what it registered before it failed goes with it
    for cls in [c for c in registry if c.__module__ not in sys.modules]:
        del registry[cls]
    for hook in [h for h in compile_hooks if h.__module__ not in sys.modules]:
        del compile_hooks[hook]
    def retain(entries: list[_R]) -> None:
        entries[:] = [r for r in entries if r[0] in sys.modules]
    retain(imports)
    retain(instructions)
    retain(skills)
    retain(tools)
    for cls in model.FRAMEWORK_NODE_CLASSES:
        if cls not in registry:
            TAT_node(cls)
    for module in FRAMEWORK_GUIDANCE_MODULES:
        importlib.import_module(module)
    for package in python_packages:
        try:
            importlib.import_module(package)
        except CannotLoadPlugin:
            raise
        except Exception as e:              # missing, or failing before any class registers
            raise CannotLoadPlugin(package, None, f"{type(e).__name__}: {e}") from e
    classes = [cls for cls in registry
               if cls in model.FRAMEWORK_NODE_CLASSES or _defined_in(cls, python_packages)]
    def selected(registrations: list[_R], *selections: list[str]) -> list[_R]:
        """The entries of the modules of each selection in turn."""
        return [r for packages in selections for r in registrations if _module_in(r[0], packages)]
    def offered(registrations: list[_R], *selections: list[str]) -> list[_R]:
        """The entries selected whose `when`, the entry's last, is
        None or holds of the configuration."""
        return [r for r in selected(registrations, *selections) if r[-1] is None or r[-1](configuration)]
    chosen: dict[str, Plugin_Tool] = {}
    for module, tool, _ in offered(tools, python_packages):
        if not validate_tool_name(tool.name).is_valid:
            raise CannotLoadPlugin(module, None, f"invalid MCP tool name {tool.name!r}")
        if tool.name in FRAMEWORK_TOOL_NAMES:
            raise CannotLoadPlugin(module, None, f"tool {tool.name!r} already defined by TAT")
        if tool.name in chosen:
            raise CannotLoadPlugin(module, None, f"tool {tool.name!r} registered twice")
        chosen[tool.name] = tool
    framework = list(FRAMEWORK_GUIDANCE_MODULES)
    return Loaded({kind: cls for cls in classes for kind in registry[cls]}, edit_schema(classes),
                  tuple(h for h in compile_hooks if _defined_in(h, python_packages)),
                  _job_classes(classes, lambda cls: cls.construction_job_class),
                  _job_classes(classes, lambda cls: cls.evaluation_job_class),
                  tuple(dict.fromkeys(theory for _, theory in selected(imports, python_packages))),
                  Guidance(tuple(dict.fromkeys(text for _, text, _ in offered(instructions, framework, python_packages))),
                           {name: directory for _, name, directory, _ in offered(skills, framework, python_packages)}),
                  tuple(chosen.values()))


def _job_classes(classes: list[type[Node]], named_by: Callable[[type[Node]], Any]) -> tuple[Any, ...]:
    """The job classes the node classes name, `named_by` reading the name
    off a class, each once, in the alphabetical order of their titles."""
    named = {job_class for cls in classes if (job_class := named_by(cls)) is not None}
    return tuple(sorted(named, key=lambda job_class: job_class.title()))


def _defined_in(defined: type | Compile_Hook, packages: list[str]) -> bool:
    """Whether a class or a hook belongs to one of `packages`."""
    return _module_in(defined.__module__, packages)


def _module_in(module: str, packages: list[str]) -> bool:
    """Whether `module` is one of `packages` or lies under one."""
    return any(module == p or module.startswith(p + ".") for p in packages)


# `edit`'s `auto_construct`, there when a loaded class names a construction
# job class (TOOL_SCHEMAS §1)
AUTO_CONSTRUCT_PROPERTY: JSON_Schema = {
    "type": "boolean",
    "description": "True turns the new nodes' automatic construction on; false leaves it off. Default: false."}


def edit_schema(classes: list[type[Node]]) -> JSON_Schema:
    """The `edit` tool's schema with its `$defs` filled in from `classes`
    (PLUGIN_SYSTEM §4), checked whole."""
    schema = jsoncomment.JsonComment().loads((TOOLS_DIRECTORY / "edit.jsonc").read_text())
    schema["$defs"] = assemble(classes)
    if any(cls.construction_job_class is not None for cls in classes):
        schema["properties"]["auto_construct"] = AUTO_CONSTRUCT_PROPERTY
    try:
        jsonschema.Draft202012Validator.check_schema(schema)
    except jsonschema.SchemaError as e:
        raise CannotLoadPlugin(None, None, f"not well-formed: {e.message}") from e
    return schema


# --- registration checks ---------------------------------------------------

def _refuse(cls: type, reason: str) -> CannotLoadPlugin:
    return CannotLoadPlugin(cls.__module__, cls.__name__, reason)


def _id_heads(cls: type[Node], kinds: list[str]) -> list[str]:
    """What heads the id components of a class answering to `kinds`: its
    `id_head`, else each kind (MCP_SPECIFICATION §2)."""
    return kinds if cls.id_head is None else [cls.id_head]


def _kinds_of(cls: type[Node]) -> list[str]:
    """The kinds `properties.kind` names, as an `enum` or a `const`, not
    both, with nothing else but `type` — `string` when present — and
    `description` (PLUGIN_SYSTEM §5)."""
    kind = _properties(cls).get("kind")
    if kind is None:
        raise _refuse(cls, "construct_schema has no `properties.kind`")
    if not isinstance(kind, dict):
        raise _refuse(cls, "`properties.kind` is not an object")
    if "enum" in kind and "const" in kind:
        raise _refuse(cls, "`properties.kind` has both `enum` and `const`")
    if "enum" in kind:
        values = kind["enum"]
    elif "const" in kind:
        values = [kind["const"]]
    else:
        raise _refuse(cls, "`properties.kind` has neither `enum` nor `const`")
    if not values or not all(isinstance(v, str) for v in values):
        raise _refuse(cls, "`properties.kind` must name one or more strings")
    extra = set(kind) - {"enum", "const", "type", "description"}
    if extra:
        raise _refuse(cls, f"`properties.kind` carries {sorted(extra)}")
    if kind.get("type", "string") != "string":
        raise _refuse(cls, "`properties.kind` is of a `type` other than `string`")
    return values


def _properties(cls: type[Node]) -> dict[str, Any]:     # unchecked plugin input
    assert cls.construct_schema is not None
    return cls.construct_schema.get("properties", {})


def _check_class(cls: type[Node]) -> list[str]:
    """Every registration check of PLUGIN_SYSTEM §5; returns the kinds the
    class answers to, so registration cannot happen without the checks."""
    schema = cls.construct_schema
    if not isinstance(schema, dict):
        raise _refuse(cls, "construct_schema must be a dict holding the construct's JSON schema")
    try:
        jsonschema.Draft202012Validator.check_schema(schema)
    except jsonschema.SchemaError as e:
        raise _refuse(cls, f"construct_schema is not a well-formed JSON schema: {e.message}") from e
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise _refuse(cls, "construct_schema must be an object schema with"
                           " `additionalProperties: false`")
    required = schema.get("required", [])
    own_kinds = _kinds_of(cls)
    for kind in own_kinds:
        if not is_valid_name(kind):
            # a kind heads the id component `<kind>_<name>` (MCP_SPECIFICATION §2)
            raise _refuse(cls, f"kind `{kind}` is outside the name grammar")
        for other, other_kinds in registry.items():
            if kind in other_kinds:
                raise _refuse(cls, f"kind `{kind}` is already registered by {other.__name__}")
    if cls.id_head is not None and not is_valid_name(cls.id_head):
        raise _refuse(cls, f"id_head `{cls.id_head}` is outside the name grammar")
    for other, other_kinds in registry.items():
        for head in _id_heads(cls, own_kinds):
            if head in _id_heads(other, other_kinds):
                raise _refuse(cls, f"id head `{head}` is already taken by {other.__name__}")
    if "kind" not in required:
        raise _refuse(cls, "`kind` must be in `required`")
    if any(c.__name__ == cls.__name__ for c in registry):
        raise _refuse(cls, "another node class has this name")
    properties = _properties(cls)
    for field in properties:                # such a class would fail at its first store
        if field in FRAMEWORK_FIELDS and field not in CONSTRUCT_FRAMEWORK_FIELDS:
            raise _refuse(cls, f"declares the field `{field}`, the name of a row the framework stores")
    if "children" in properties:
        if issubclass(cls, Leaf):
            raise _refuse(cls, "a Leaf declares no `children`")
        if not _is_construct_array(properties["children"]):
            raise _refuse(cls, "`children` must be an array of `#/$defs/<Name>` `$ref`s")
        if set(properties["children"]) - {"type", "items", "description"}:
            raise _refuse(cls, "`children` carries a keyword besides `type`, `items` and `description`")
        if "children" in required:      # no construct must carry it, and an amend's may not
            raise _refuse(cls, "`children` is never required")
    if cls.output_omissible and not cls.input_omissible:
        # TAT would print an id it then refuses to accept (MCP_SPECIFICATION §2.1).
        raise _refuse(cls, "omissible on output but compulsory on input")
    if _defined_by(cls, "is_finished") is not Node:
        raise _refuse(cls, "overrides `is_finished`; `_unfinished` is the override point")
    _check_job_class(cls)
    for member in ("_operations_ready", "job_operation_status"):
        if _defined_by(cls, member) is not Node:
            raise _refuse(cls, f"overrides `{member}`, which is the framework's")
    if _defined_by(cls, "_own_statuses") not in (Leaf, StdBlock, Unchained_Node):
        raise _refuse(cls, "overrides `_own_statuses`; a node's operations are its base class's")
    if issubclass(cls, Unchained_Node):                 # one of the three bases, by the check above
        if cls not in model.FRAMEWORK_NODE_CLASSES:
            raise _refuse(cls, "derives from `Unchained_Node`, which only the framework's classes do")
    elif cls.job_operation not in cls._operation_names():
        raise _refuse(cls, f"`job_operation` is {cls.job_operation!r}, not an operation of the class:"
                           f" {', '.join(repr(name) for name in cls._operation_names())}")
    if cls not in model.FRAMEWORK_NODE_CLASSES and _defined_by(cls, "_evaluate") not in (Leaf, StdBlock):
        raise _refuse(cls, "overrides `_evaluate`, which is the framework's")
    if _defined_by(cls, "print") is not Node:
        raise _refuse(cls, "overrides `print`; `print_fields`, `owing_line`, `mark` and `caption` are the"
                           " override points, and `caption_joiner`, `shows_every_field` and"
                           " `children_header` the class attributes")
    if _defined_by(cls, "_children_to_print") not in (Node, NonLeaf_Node):
        raise _refuse(cls, "overrides `_children_to_print`; the descent is the framework's")
    # nodes live in sets, and in lists compared with `==` (PRINT.md §2, `Forest.id_of`)
    if cls.__hash__ is not object.__hash__ or cls.__eq__ is not object.__eq__:
        raise _refuse(cls, "defines `__eq__` or `__hash__`; a node is equal to, and hashed as, itself alone")
    if issubclass(cls, StdBlock):
        if _defined_by(cls, "emit") is not StdBlock:
            # the children are the framework's to place (COMPILATION.md §3)
            raise _refuse(cls, "overrides `emit`; `emit_beginning` and `emit_ending` are the"
                               " override points")
        if (_defined_by(cls, "_eval_ending_opr") is StdBlock) != (_defined_by(cls, "emit_ending") is StdBlock):
            raise _refuse(cls, "overrides one of `_eval_ending_opr` and `emit_ending` without the"
                               " other; both say whether the class has an ending command")
    _check_coroutines(cls)
    for method in ("gen", "to_store", "from_store"):
        if _defined_by(cls, method) is Node:
            raise _refuse(cls, f"does not override `{method}`")
    try:
        validate_argument_schema(cls.argument_schema)
    except TAT_InternalError as e:
        raise _refuse(cls, f"argument_schema: {e}") from e
    _validate_construct_schema(cls)
    agreement = _Agreement(cls, schema.get("$defs", {}))
    agreement.object(schema, cls.argument_schema, "construct_schema", top=True)
    return own_kinds


def _check_job_class(cls: type[Node]) -> None:
    """The job classes a node class names (PLUGIN_SYSTEM §2, §5): each a
    subclass of its base with every abstract member implemented,
    overriding none of the framework's — the base's members marked
    `typing.final` — and each override a coroutine exactly when the
    member it overrides is."""
    for attribute, base in (("construction_job_class", Construction_Job),
                            ("evaluation_job_class", Evaluation_Job)):
        job_class = getattr(cls, attribute)
        if job_class is None:
            continue
        if not (isinstance(job_class, type) and issubclass(job_class, base)):
            raise _refuse(cls, f"`{attribute}` is not a subclass of `{base.__name__}`")
        if inspect.isabstract(job_class):
            missing = ", ".join(f"`{name}`" for name in sorted(job_class.__abstractmethods__))
            raise _refuse(cls, f"{job_class.__name__} does not implement {missing}")
        for member, framework in vars(base).items():
            if getattr(framework, "__final__", False) and _defined_by(job_class, member) is not base:
                raise _refuse(cls, f"{job_class.__name__} overrides `{member}`, which is the framework's")
            override = _function(getattr(job_class, member, None))
            if (callable(framework) and override is not None
                    and inspect.iscoroutinefunction(override) != inspect.iscoroutinefunction(_function(framework))):
                raise _refuse(cls, f"{job_class.__name__}.{member} is a coroutine exactly when the"
                                   " member it overrides is not")


def _check_coroutines(cls: type[Node]) -> None:
    """An override is a coroutine function exactly when the method it
    overrides is (PLUGIN_SYSTEM §5): rendering, emission and the event
    hooks are synchronous, the evaluation hooks and `gen` are coroutines.
    An `async def can_emit` would answer with a coroutine object, which
    is true."""
    mro = cls.__mro__
    for i, c in enumerate(mro):
        for name, own in c.__dict__.items():
            overridden = next((b.__dict__[name] for b in mro[i + 1:] if name in b.__dict__), None)
            f, g = _function(own), _function(overridden)
            if f is None or g is None:
                continue
            if inspect.iscoroutinefunction(f) and not inspect.iscoroutinefunction(g):
                raise _refuse(cls, f"`{name}` is a coroutine; the method it overrides is not")
            if inspect.iscoroutinefunction(g) and not inspect.iscoroutinefunction(f):
                raise _refuse(cls, f"`{name}` is not a coroutine; the method it overrides is")


def _function(attribute: Any) -> Any:
    """The function behind a class attribute — a plain function, or a
    classmethod's or a staticmethod's — or None for anything else."""
    if isinstance(attribute, (classmethod, staticmethod)):
        attribute = attribute.__func__
    return attribute if inspect.isfunction(attribute) else None


def _defined_by(cls: type, name: str) -> type:
    """The class in `cls`'s MRO whose body defines `name` — read off the
    class dicts, since a classmethod binds afresh on every access.  Each
    override check compares it with the framework class that defines the
    method: `Node` for most; `NonLeaf_Node` too for `_children_to_print`;
    `StdBlock` for `emit`, `_eval_ending_opr` and `emit_ending`; `Leaf`,
    `StdBlock` and `Unchained_Node` for `_own_statuses`.  A framework class
    a check does not name must not define that method itself, or the check
    goes blind for its subclasses."""
    return next(c for c in cls.__mro__ if name in c.__dict__)


def _is_construct_array(prop: Any) -> bool:
    """`{"type": "array", "items": X}` with X a `$ref` of the form
    `#/$defs/<Name>`, or an `anyOf` of such, each with at most a
    `description` beside it (PLUGIN_SYSTEM §5)."""
    if not isinstance(prop, dict) or prop.get("type") != "array" or "items" not in prop:
        return False
    items = prop["items"]
    if isinstance(items, dict) and "anyOf" in items:
        return set(items) <= {"anyOf", "description"} and all(_is_def_ref(i) for i in items["anyOf"])
    return _is_def_ref(items)


def _is_def_ref(x: Any) -> bool:
    return (isinstance(x, dict) and set(x) <= {"$ref", "description"}
            and isinstance(x.get("$ref"), str) and bool(_REF.match(x["$ref"])))


# --- the JSON types -----------------------------------------------------------
# What a value of each is in Python, and the phrase RENDER_BASELINES §2
# approves for it: the one vocabulary `check_call` renders in.

class _JSON_Type(NamedTuple):
    shape: type | tuple[type, ...]
    phrase: str

_NULL = type(None)

_JSON_TYPES = {"string": _JSON_Type(str, "a string"), "boolean": _JSON_Type(bool, "a boolean"),
               # a Python int: a JSON `1.0` is refused, since the same table types `gen`'s raw
               "integer": _JSON_Type(int, "an integer"), "number": _JSON_Type((int, float), "a number"),
               "array": _JSON_Type(list, "a list"), "object": _JSON_Type(Mapping, "an object"),
               # JSON null: an arm of a construct schema's `anyOf` alone (PLUGIN_SYSTEM §5), which the
               # `anyOf` walk admits itself — not in `_KEYWORDS`, so a bare `{"type": "null"}` is refused
               "null": _JSON_Type(_NULL, "null")}


def _fits(value: Any, json_type: str) -> bool:
    if isinstance(value, bool):            # a flag is not a number
        return json_type == "boolean"
    return isinstance(value, _JSON_TYPES[json_type].shape)


def _within_integer_range(value: Any) -> bool:
    """An integer — under `integer` or `number` — within `INTEGER_RANGE`;
    any other value passes."""
    return not isinstance(value, int) or INTEGER_RANGE[0] <= value <= INTEGER_RANGE[1]


# By the JSON type of the value, the keywords a schema may carry there
# besides `type` and `description`, each enforced by `check_call` — in a
# tool's schema and a construct's alike: `additionalProperties` by
# construction (it refuses an argument the `properties` do not name,
# always), which is why `_validate_node` demands the word be `false` —
# `true` would advertise a freedom the check does not grant.  A boolean has
# no `enum`: its values would render as Python's.
_KEYWORDS = {"string": {"enum"}, "boolean": set(), "integer": {"enum"}, "number": {"enum"},
             "array": {"items", "minItems"},
             "object": {"properties", "required", "additionalProperties"}}


def _validate_node(schema: Any, top: bool, grammar: str, refuse: Callable[[str], Exception]) -> str:
    """The rules a schema of one JSON type keeps in either grammar, the
    tool's or the construct's — what `check_call` reads unguarded: a type
    of `_KEYWORDS`; no keyword besides `type`, `description`, the type's
    own and `$defs` at the top; only `minItems: 1`; an `enum` of one or
    more values of the type; an object with `properties`,
    `additionalProperties: false` and a `required` within them.  Answers
    the JSON type; `refuse` makes the caller's exception from a reason."""
    json_type = schema.get("type") if isinstance(schema, dict) else None
    if not isinstance(json_type, str) or json_type not in _KEYWORDS:   # a well-formed `type` may be a list
        raise refuse(f"not of one JSON type of the {grammar} grammar")
    extra = set(schema) - {"type", "description", *_KEYWORDS[json_type]} - ({"$defs"} if top else set())
    if extra:
        raise refuse(f"{sorted(extra)} is outside the {grammar} grammar")
    if schema.get("minItems", 1) != 1:
        raise refuse("only `minItems: 1` has a sentence")
    if "enum" in schema and not (schema["enum"] and all(_fits(v, json_type) for v in schema["enum"])):
        raise refuse("an `enum` needs one or more values of its own type")
    if json_type == "object" and (schema.get("additionalProperties") is not False
                                  or not isinstance(schema.get("properties"), dict)
                                  or not set(schema.get("required", ())) <= set(schema["properties"])):
        raise refuse("an object schema needs `properties`, `additionalProperties: false`"
                     " and a `required` within its properties")
    return json_type


# --- the argument schema grammar (MODULE_STRUCTURE §4.4) ----------------------
# `str`, `bool`, `int`, `float`, `Literal[...]` of strings, `list[X]`, a
# non-empty list `Annotated[list[X], NON_EMPTY]`, a TypedDict, and unions of
# `str`, `bool`, `int`, `float`, `Literal[...]` of strings, `list[X]`,
# TypedDicts and `None` — no two of
# one JSON type (`int` and `float` both numbers), but TypedDicts told apart by
# a choosing field or by their fields (`_told_apart`) — each field
# optionally wrapped in `NotRequired[X]` or `Required[X]`.  Closed, so that
# every construct schema the agreement below admits is one `check_call`
# enforces and its sentences can say.  Validated once, at registration; a
# submitted construct is checked against the class's construct schema, not
# the declaration (`check_call`, MODULE_STRUCTURE §4.2).

_JSON_NAMES = {str: "string", bool: "boolean", int: "integer", float: "number"}   # the scalars


def _declared(td: Any) -> tuple[dict[str, Any], frozenset[str]]:
    """A TypedDict's fields — each annotation with its `Required` or
    `NotRequired` wrapper removed — and which of them are required.  The
    wrappers are read here rather than trusted to `__required_keys__`,
    which under postponed annotations (`from __future__ import
    annotations`) cannot see them and calls every key required."""
    hints = get_type_hints(td, include_extras=True)
    required = set()
    fields = {}
    for field, ann in hints.items():
        wrapper = get_origin(ann)
        if wrapper is Required or wrapper is NotRequired:
            fields[field] = get_args(ann)[0]
        else:
            fields[field] = ann
        if wrapper is Required or (wrapper is not NotRequired
                                   and field in td.__required_keys__):
            required.add(field)
    return fields, frozenset(required)


def validate_argument_schema(td: Any) -> None:
    """Refuse a declaration outside the grammar — loudly, at registration,
    where the class's author sees it (PLUGIN_SYSTEM §5).  A TypedDict is
    compulsory: an empty one for a class with no fields."""
    _validate_typeddict(td, top=True, enclosing=())


def _validate_typeddict(td: Any, top: bool, enclosing: tuple) -> None:
    if not is_typeddict(td):
        raise TAT_InternalError(f"argument schema {td!r} is not a TypedDict")
    if td in enclosing:                    # being validated above
        raise TAT_InternalError(f"{td.__name__} nests itself; recursion happens only at `children`")
    try:
        hints, _ = _declared(td)
    except NameError as e:
        raise TAT_InternalError(f"{td.__name__}: unresolvable annotation") from e
    if top and "children" in hints:
        raise TAT_InternalError(
            "`children` belongs to the framework, not an argument schema")
    for field, ann in hints.items():
        if top and field == "kind":        # the framework's; declared only
            continue                       # for the static checker
        _validate_annotation(ann, f"{td.__name__}.{field}", enclosing + (td,))


def _validate_annotation(ann: Any, where: str, enclosing: tuple) -> None:
    if ann in _JSON_NAMES:
        return
    if get_origin(ann) is Literal:
        if not get_args(ann) or not all(isinstance(v, str) for v in get_args(ann)):
            raise TAT_InternalError(f"{where}: a `Literal` is of one or more strings")
        return
    if (item := _list_item(ann)) is not None:
        _validate_annotation(item[0], where, enclosing)
        return
    if is_typeddict(ann):
        _validate_typeddict(ann, top=False, enclosing=enclosing)
        return
    if get_origin(ann) in (Union, UnionType):
        _validate_union(get_args(ann), where, enclosing)
        return
    raise TAT_InternalError(
        f"{where}: {ann!r} is outside the argument schema grammar")


def _validate_union(arms: tuple, where: str, enclosing: tuple) -> None:
    """A union's arms, no two of one JSON type but TypedDicts told apart
    (`_told_apart`); `None`, JSON null, is an arm and nothing else.  A
    non-empty list is never an arm: its refusal speaks for the whole field,
    and would be false where another arm accepts what it refuses.  A
    `Literal` is, the check's refusal naming every arm (`_must_be_arms`)."""
    for arm in arms:
        if (_list_item(arm) or (None, False))[1]:
            raise TAT_InternalError(f"{where}: a non-empty list is never an arm")
        if arm is not _NULL:
            _validate_annotation(arm, where, enclosing)
    types = [_arm_type(_json_type(arm)) for arm in arms]
    if any(types.count(t) > 1 for t in types if t != "object"):
        raise TAT_InternalError(f"{where}: two arms of one JSON type could not be told apart")
    if types.count("object") > 1:
        _told_apart([arm for arm in arms if is_typeddict(arm)], where)


# An object arm as `_could_choose` reads it: its required fields and, by
# declared field in declaration order, the field's `Literal` or `enum`
# values, None where it has none.
_Arm: TypeAlias = tuple[Collection[str], Mapping[str, Collection[Any] | None]]


def _could_choose(arms: list[_Arm]) -> list[str]:
    """The fields that could choose among object arms (MODULE_STRUCTURE
    §4.4), in the first arm's order: every arm requires the field with
    values, disjoint from every other arm's.  Exactly one is the choosing
    field; none, and the arms are told apart by their fields.  The one
    reading of registration, the agreement and the check."""
    def chooses(field: str) -> bool:
        values = [fields.get(field) for required, fields in arms if field in required]
        sets = [set(v) for v in values if v is not None]
        return len(sets) == len(arms) and len(set().union(*sets)) == sum(map(len, sets))
    return [field for field in arms[0][1] if chooses(field)]


def _typed_arm(td: Any) -> _Arm:
    hints, required = _declared(td)
    return required, {f: get_args(ann) if get_origin(ann) is Literal else None for f, ann in hints.items()}


def _schema_arm(arm: JSON_Schema) -> _Arm:
    """An object schema's arm: its required fields less those with a
    `default`, which an object completes without writing them; a
    property's `enum` as written, a `$ref` not followed."""
    properties = arm["properties"]
    return ([f for f in arm.get("required", ()) if "default" not in properties[f]],
            {f: p.get("enum") for f, p in properties.items()})


def _told_apart(tds: list[Any], where: str) -> str | None:
    """How a union's TypedDict arms are told apart, on both sides of the
    agreement: the choosing field, the one field that could choose; or
    None, by their fields — no field could choose, and of every two arms
    one requires a field the other does not declare, so that no object's
    fields are two arms', and a field both declare has one annotation in
    both, so that what the arm checked says of it every arm declaring it
    says."""
    choosing = _could_choose([_typed_arm(td) for td in tds])
    if len(choosing) == 1:
        return choosing[0]
    if choosing:
        raise TAT_InternalError(f"{where}: TypedDict arms are told apart by one required `Literal` field of"
                                f" disjoint values, not by several: {', '.join(f'`{f}`' for f in choosing)}")
    for a, b in itertools.combinations(tds, 2):
        (hints_a, required_a), (hints_b, required_b) = _declared(a), _declared(b)
        if not (required_a - hints_b.keys() or required_b - hints_a.keys()):
            why = "neither of the two requires a field the other does not declare"
        else:
            differing = [f for f, ann in hints_a.items() if f in hints_b and ann != hints_b[f]]
            if not differing:
                continue
            why = f"they declare `{differing[0]}` differently"
        raise TAT_InternalError(f"{where}: `{a.__name__}` and `{b.__name__}` cannot be told apart: no required"
                                " `Literal` field of disjoint values chooses among the arms, and " + why)
    return None


def _list_item(ann: Any) -> tuple[Any, bool] | None:
    """`(X, non_empty)` for `list[X]` or `Annotated[list[X], NON_EMPTY]`;
    None for anything else."""
    non_empty = False
    if get_origin(ann) is Annotated:
        inner, *marks = get_args(ann)
        if marks != [NON_EMPTY]:
            return None
        ann, non_empty = inner, True
    if get_origin(ann) is list and len(get_args(ann)) == 1:
        return get_args(ann)[0], non_empty
    return None


def _arm_type(json_type: str) -> str:
    """The JSON type by which a union's arms are told apart: an integer is
    a number, so `int` and `float` are both numbers."""
    return "number" if json_type == "integer" else json_type


def _json_type(ann: Any) -> str:
    """The JSON type of an annotation of the grammar, `None`'s — an arm of
    a union alone — `null`."""
    if ann is _NULL:
        return "null"
    if ann in _JSON_NAMES:
        return _JSON_NAMES[ann]
    if get_origin(ann) is Literal:
        return "string"
    if _list_item(ann) is not None:
        return "array"
    if is_typeddict(ann):
        return "object"
    raise TAT_InternalError(f"{ann!r} is outside the argument schema grammar")


# --- the construct schema's own rules, and the agreement (PLUGIN_SYSTEM §5) ----

def _validate_construct_schema(cls: type[Node]) -> None:
    """The construct schema on its own (PLUGIN_SYSTEM §5): `$defs` keys
    identifiers, every entry a schema and none a bare `$ref`; every `$ref`
    outside the top-level `children` of the form `#/$defs/<Name>` naming
    an own entry; no `anyOf` arm, its `$ref` followed, an `anyOf`;
    `{"type": "null"}`, JSON null, an arm of an `anyOf` and nothing else;
    no keyword besides the grammar's, `description`, a required
    property's `default`, and `$defs` at the top alone; every entry reached by a `$ref` outside the top-level
    `children`, and none reaching itself — recursion happens only at
    `children`.  `kind` and `children` have rules of their own
    (`_kinds_of`, `_check_class`)."""
    schema = cls.construct_schema
    assert schema is not None
    defs = schema.get("$defs", {})
    for name, entry in defs.items():
        if not name.isidentifier():
            raise _refuse(cls, f"`$defs` key `{name}` is not a Python identifier")
        if not isinstance(entry, dict):
            raise _refuse(cls, f"$defs.{name}: not a schema")
        if "$ref" in entry:
            raise _refuse(cls, f"`$defs` entry `{name}` is a bare `$ref`")

    def allowed(s: dict, keywords: set[str], where: str) -> None:
        extra = set(s) - keywords - {"description"}
        if extra:
            raise _refuse(cls, f"{where}: {sorted(extra)} is outside the construct schema grammar")

    reached: set[str] = set()
    path: list[str] = []                    # the entries being walked, outermost first

    def walk(s: Any, where: str, top: bool = False) -> None:
        if isinstance(s, dict) and "$ref" in s:
            allowed(s, {"$ref"}, where)
            m = _REF.match(s["$ref"]) if isinstance(s["$ref"], str) else None
            if m is None:
                raise _refuse(cls, f"`$ref` `{s['$ref']}` is not of the form `#/$defs/<Name>`")
            name = m.group(1)
            if name not in defs:
                raise _refuse(cls, f"`$ref` `{s['$ref']}` names no `$defs` entry of the class")
            if name in path:
                raise _refuse(cls, f"`$defs` entry `{name}` refers back to itself;"
                                   " recursion happens only at `children`")
            if name not in reached:
                reached.add(name)
                path.append(name)
                walk(defs[name], f"$defs.{name}")
                path.pop()
            return
        if isinstance(s, dict) and "anyOf" in s:
            allowed(s, {"anyOf"}, where)
            for i, arm in enumerate(s["anyOf"]):
                if isinstance(arm, dict) and arm.get("type") == "null":     # JSON null: an arm of an `anyOf`, and nothing else
                    allowed(arm, {"type"}, f"{where}<{i}>")
                    continue
                walk(arm, f"{where}<{i}>")             # a schema, its `$ref` naming an own entry
                if "anyOf" in _resolved(arm, defs):
                    raise _refuse(cls, f"{where}: an `anyOf` arm is itself an `anyOf`")
            return
        def refuse(what: str) -> CannotLoadPlugin:
            return _refuse(cls, f"{where}: {what}")
        json_type = _validate_node(s, top, "construct schema", refuse)
        if json_type == "object":
            required = s.get("required", ())
            for field, property in s["properties"].items():
                if not (top and field in CONSTRUCT_FRAMEWORK_FIELDS):
                    walk(_without_default(property, field in required, refuse), f"{where}.{field}")
                    _check_default(_Check(defs, True, NESTING_LEVELS, {}), property, field, refuse)
        elif json_type == "array":
            walk(s.get("items"), f"{where}[]")

    walk(schema, "construct_schema", top=True)
    unreached = sorted(set(defs) - reached)
    if unreached:
        raise _refuse(cls, f"`$defs` entry `{unreached[0]}` is reached by no `$ref` outside the"
                           " top-level `children`")


@dataclass(frozen=True)
class _Agreement:
    """The two schemas held to each other at every depth (PLUGIN_SYSTEM §5),
    a `$ref` followed into `$defs`; neither side recurses, so the walk
    ends.  Values, fields and arms are compared as sets, never by
    position: typing's cache hands one union's arms, or one `Literal`'s
    values, to an equal one written in another order."""
    cls: type[Node]
    defs: Mapping[str, Any]

    def disagree(self, where: str, what: str) -> CannotLoadPlugin:
        return _refuse(self.cls, f"construct_schema and argument_schema disagree at `{where}`: {what}")

    def agree(self, schema: JSON_Schema, ann: Any, where: str) -> None:
        if "$ref" in schema:
            schema = self.defs[_def_name(schema["$ref"])]
        if "anyOf" in schema:
            self.union(schema["anyOf"], ann, where)
            return
        json_type = schema["type"]
        if json_type == "object":
            if not is_typeddict(ann):
                raise self.disagree(where, f"an object against {ann!r}")
            self.object(schema, ann, where, top=False)
        elif json_type == "array":
            item = _list_item(ann)
            if item is None:
                raise self.disagree(where, f"an array against {ann!r}")
            if ("minItems" in schema) != item[1]:
                raise self.disagree(where, "`minItems: 1` is `Annotated[list[X], NON_EMPTY]`, and only that")
            self.agree(schema["items"], item[0], where + "[]")
        elif "enum" in schema:                 # a `Literal` of the grammar is of strings: a non-string `enum` disagrees
            if get_origin(ann) is not Literal or set(get_args(ann)) != set(schema["enum"]):
                raise self.disagree(where, f"an `enum` of {schema['enum']} against {ann!r}")
        elif json_type == "null":              # reached as a union's arm alone
            if ann is not _NULL:
                raise self.disagree(where, f"null against {ann!r}")
        elif _JSON_NAMES.get(ann) != json_type:
            raise self.disagree(where, f"{_JSON_TYPES[json_type].phrase} against {ann!r}")

    def object(self, schema: JSON_Schema, td: Any, where: str, top: bool) -> None:
        """`properties` are the TypedDict's keys and `required` its required
        keys — at the top, `kind` and `children` set aside on the schema's
        side and `kind` on the TypedDict's — and each field agrees."""
        hints, required = _declared(td)
        aside_schema = set(CONSTRUCT_FRAMEWORK_FIELDS) if top else set()
        aside_td = {"kind"} if top else set()
        fields, typed = set(schema["properties"]) - aside_schema, set(hints) - aside_td
        if fields != typed:
            raise self.disagree(where, f"the fields {sorted(fields)} against {sorted(typed)}")
        needs, typed_needs = set(schema.get("required", ())) - aside_schema, required - aside_td
        if needs != typed_needs:
            raise self.disagree(where, f"the required fields {sorted(needs)} against {sorted(typed_needs)}")
        for field, property in schema["properties"].items():
            if field not in aside_schema:
                self.agree(property, hints[field], f"{where}.{field}")

    def union(self, arms: list[JSON_Schema], ann: Any, where: str) -> None:
        """The `anyOf`'s arms and the union's pair one for one: by JSON
        type, as many of each on both sides, and objects as they are told
        apart (`told_apart`)."""
        if get_origin(ann) not in (Union, UnionType):
            raise self.disagree(where, f"an `anyOf` against {ann!r}")
        by_type: dict[str, list[JSON_Schema]] = {}
        for arm in arms:
            by_type.setdefault(_arm_type(_resolved(arm, self.defs)["type"]), []).append(arm)
        typed_by_type: dict[str, list[Any]] = {}
        for typed in get_args(ann):
            typed_by_type.setdefault(_arm_type(_json_type(typed)), []).append(typed)
        if set(by_type) != set(typed_by_type):
            raise self.disagree(where, f"the `anyOf`'s JSON types {sorted(by_type)} against the"
                                       f" union's {sorted(typed_by_type)}")
        for json_type, schema_arms in by_type.items():
            typed_arms = typed_by_type[json_type]
            if len(schema_arms) != len(typed_arms):
                raise self.disagree(where, f"{len(schema_arms)} `anyOf` arms of JSON type {json_type}"
                                           f" against {len(typed_arms)} of the union's")
            if len(schema_arms) == 1:
                self.agree(schema_arms[0], typed_arms[0], f"{where}<{json_type}>")
            else:
                self.told_apart(schema_arms, typed_arms, where)

    def told_apart(self, arms: list[JSON_Schema], typed_arms: list[Any], where: str) -> None:
        """Objects among objects: the fields that could choose are the same
        on both sides, so that the check reads the schema as registration
        read the TypedDicts; then the arms pair one for one — told apart
        by a choosing field, by its value sets; by their fields, by the
        sets of fields they declare."""
        field = _told_apart(typed_arms, where)
        resolved = [_resolved(arm, self.defs) for arm in arms]
        if field and any("default" in r["properties"].get(field, {}) for r in resolved):
            raise self.disagree(where, f"`{field}` tells the arms apart and carries a `default`")
        if not field:
            def told(needs_a: Collection[str], a: JSON_Schema, needs_b: Collection[str], b: JSON_Schema) -> bool:
                return bool(set(needs_a) - b["properties"].keys() or set(needs_b) - a["properties"].keys())
            for a, b in itertools.combinations(resolved, 2):
                if (told(a.get("required", ()), a, b.get("required", ()), b)
                        and not told(_schema_arm(a)[0], a, _schema_arm(b)[0], b)):
                    raise self.disagree(where, "arms told apart by their fields only through a field with a"
                                               " `default`")
        choosing = _could_choose([_schema_arm(r) for r in resolved])
        if choosing != ([field] if field else []):
            raise self.disagree(where, f"the `anyOf`'s objects are told apart by {choosing},"
                                       f" the union's TypedDicts by {f'`{field}`' if field else 'their fields'}")
        if field:
            what = f"`{field}` values"
            keys = [frozenset(r["properties"][field]["enum"]) for r in resolved]
            typed = {frozenset(get_args(_declared(td)[0][field])): td for td in typed_arms}
            labels = [f"{field}={'|'.join(sorted(key))}" for key in keys]
        else:
            what = "fields"
            keys = [frozenset(r["properties"]) for r in resolved]
            typed = {frozenset(_declared(td)[0]): td for td in typed_arms}
            labels = [",".join(r["properties"]) for r in resolved]
        if Counter(keys) != Counter(typed.keys()):
            shown = sorted(sorted(map(str, key)) for key in keys)
            raise self.disagree(where, f"the `anyOf` arms' {what} {shown} against the"
                                       f" union's {sorted(sorted(key) for key in typed)}")
        for arm, key, label in zip(arms, keys, labels):
            self.agree(arm, typed[key], f"{where}<{label}>")


# --- the input layer (MODULE_STRUCTURE §4.4) ------------------------------------
# Every string of a tool call, repaired before the call is checked: a lone
# UTF-16 surrogate, which `json.loads` admits and no UTF-8 encoder writes,
# becomes U+FFFD; a string holding YXML's markup characters that Isabelle's
# inner-syntax reader reads as source text (syntax.ML `parse_input`) becomes
# that text.  The check refuses a string still holding either character.

_X, _Y = "\x05", "\x06"                                     # YXML's markup characters (yxml.ML)
_SURROGATE = re.compile("[\ud800-\udfff]")                  # after `json.loads`, every one is lone
_INTEGER = re.compile("-?[0-9]+")                           # value.ML `parse_int`
_POSITION = ("line", "offset", "end_offset", "end_line")    # position.ML `range_of_properties`


def agent_arguments(arguments: Mapping[str, Any]) -> dict[str, Any]:
    """A tool call's arguments, every string through `agent_string`, in new
    containers; an argument nested deeper than `NESTING_LEVELS` as it is,
    for the check to refuse next."""
    return {name: value if _nested_deeper_than(value, NESTING_LEVELS) else _repaired(value)
            for name, value in arguments.items()}


def _repaired(value: Any) -> Any:
    if isinstance(value, str):
        return agent_string(value)
    if isinstance(value, Mapping):
        return {k: _repaired(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_repaired(v) for v in value]
    return value


def agent_string(text: str) -> str:
    """One string of a tool call as TAT keeps it: a lone surrogate U+FFFD;
    a string holding a markup character that `parse_input` reads as source
    text — a body of one text node, or of one `input` element whose
    position reads — its text content; any other unchanged."""
    text = _SURROGATE.sub("\ufffd", text)
    if _X not in text and _Y not in text:
        return text
    try:
        body = _parse_body(text)
    except _Malformed:
        return text
    match body:
        case [str() as source]:
            return source
        case [_Elem("input", attributes, _)] if _position_reads(attributes):
            return _content(body)
        case _:
            return text


class _Elem(NamedTuple):
    name: str
    attributes: list[tuple[str, str]]
    body: list[_Elem | str]          # a `str` is a text node


class _Malformed(Exception):
    """yxml.ML's `Malformed YXML`."""


def _parse_body(text: str) -> list[_Elem | str]:
    """yxml.ML `parse_body`: a stack of open elements, each with its body."""
    pending = [_Elem("", [], [])]
    for chunk in filter(None, text.split(_X)):
        fields = chunk.split(_Y)
        if fields == ["", ""]:                                  # X Y X closes an element
            if len(pending) == 1:
                raise _Malformed
            closed = pending.pop()
            pending[-1].body.append(closed)
        elif fields[0] == "":                                   # X Y name Y att=val … X opens one
            if not fields[1]:
                raise _Malformed
            pending.append(_Elem(fields[1], [_attribute(a) for a in fields[2:]], []))
        else:
            pending[-1].body.extend(fields)
    if len(pending) > 1:
        raise _Malformed
    return pending[0].body


def _attribute(text: str) -> tuple[str, str]:
    name, equals, value = text.partition("=")
    if not equals or not name:
        raise _Malformed
    return name, value


def _content(body: list[_Elem | str]) -> str:
    """xml0.ML `content_of`, an explicit stack in place of its recursion,
    since the agent sets the depth."""
    out, stack = [], [iter(body)]
    while stack:
        for tree in stack[-1]:
            if isinstance(tree, str):
                out.append(tree)
            else:
                stack.append(iter(tree.body[1:] if _wraps(tree) else tree.body))
                break
        else:
            stack.pop()
    return "".join(out)


def _wraps(tree: _Elem) -> bool:
    """xml0.ML `unwrap_elem_body`'s test: an `xml_elem` whose first
    attribute is `xml_name` and whose first child is a bare `xml_body`, a
    child `content_of` skips."""
    match tree:
        case _Elem("xml_elem", [("xml_name", _), *_], [_Elem("xml_body", [], _), *_]):
            return True
        case _:
            return False


def _position_reads(attributes: list[tuple[str, str]]) -> bool:
    """Whether Isabelle reads an `input` element's position: each position
    property present first given as an integer (properties.ML `get_int`)."""
    first = dict(reversed(attributes))          # a name's first occurrence wins, as `get_int` reads it
    return all(_INTEGER.fullmatch(first[name]) for name in _POSITION if name in first)


def _holds_markup(value: Any) -> bool:
    """A string still holding a markup character, which the check refuses."""
    return isinstance(value, str) and (_X in value or _Y in value)


# --- the check (MODULE_STRUCTURE §4.4) ------------------------------------------
# One checker: of a tool call's own arguments against the tool's schema
# (TOOL_SCHEMAS.md §4), the one it advertises less its defaults, and of each
# submitted construct against its class's construct schema, so that what the
# agent is told and what it is held to are one object, but for the defaults
# the check fills in.  Its sentences stay within
# RENDER_BASELINES §2's vocabulary — the JSON types' phrases, `must be one
# of`, `must not be empty`, `must be a 64-bit integer`, `cannot hold
# Isabelle's internal markup (U+0005 or U+0006)`, the nesting bound — each
# held once here.

NESTING_LEVELS = 100      # a tool call's argument nests no deeper, each object or array a level
INTEGER_RANGE = (-2**63, 2**63 - 1)   # a JSON integer lies within it: the signed 64-bit range, which
                                      # MessagePack holds on the wire and in the store


def check_call(schema: JSON_Schema, holder: str, arguments: Mapping[str, Any], *,
               construct: bool = False, levels: int = NESTING_LEVELS,
               recovered: dict[str, str] | None = None) -> dict[str, Any]:
    """A tool call's own arguments against the tool's schema — the one it
    advertises, with the defaults it does not show; one
    `validate_call_schema` has passed, whose keywords the check therefore
    reads unguarded —, the holder the tool's name: an argument
    nested deeper than `NESTING_LEVELS` refused before anything else, and
    every refusal marked the call's on its way out, so that its sentence
    says tool and argument (EXCEPTIONS.md §3).  Or, with `construct`, a
    submitted construct against its class's construct schema, handed by
    `edit.py` (§4.2), the holder the kind: `kind` passed over unread — the
    kind table chose the class from it —, `kind` and `children` left out
    of what the kind "takes", nothing marked.  Answers the arguments as
    read, each object and array it checked a new one, what the schema
    refuses as written recovered
    where it can be (MODULE_STRUCTURE §4.4); `levels`, how deep a value
    read from a string may nest; `recovered` gains each recovered value's
    path and how it was read."""
    check = _Check(schema.get("$defs", {}) if construct else {}, construct, levels,
                   recovered if recovered is not None else {})
    if construct:
        return check.object(schema, holder, arguments, prefix="")
    try:
        for argument, value in arguments.items():
            if _nested_deeper_than(value, NESTING_LEVELS):
                raise InvalidField(argument, f"must not be nested deeper than {NESTING_LEVELS} levels")
        return check.object(schema, holder, arguments, prefix="")
    except RawASTError as e:
        e._mark_of_tool()
        raise


def _nested_deeper_than(value: Any, levels: int) -> bool:
    """Whether an object or array lies more than `levels` levels down in
    `value`, each object or array a level; the descent stops there, so no
    depth of input exhausts the stack."""
    if not isinstance(value, (Mapping, list)):
        return False
    if levels == 0:
        return True
    members = value.values() if isinstance(value, Mapping) else value
    return any(_nested_deeper_than(m, levels - 1) for m in members)


def decoded(value: Any, levels: int) -> Any:
    """A string holding the JSON text of a boolean, a number, an array or an
    object nesting no deeper than `levels`, as that value, its strings
    repaired (`agent_string`); anything else as it is.  JSON's own
    spellings alone: no `NaN` or `Infinity`."""
    if not isinstance(value, str) or levels < 0:
        return value
    try:
        read = json.loads(value, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        return value
    if read is None or isinstance(read, str) or _nested_deeper_than(read, levels):
        return value
    return _repaired(read)


def _no_constant(name: str) -> Any:
    raise ValueError(name)


@dataclass(frozen=True)
class _Check:
    """One check's standing knowledge: the `$defs` its `$ref`s are followed
    into — a construct schema's own; a tool's none, since a tool's one
    `$ref` names the constructs, which are edit.py's —, whether the
    top-level object is a construct, how deep a value read from a string
    may nest, and the record of what was recovered."""
    defs: Mapping[str, Any]
    construct: bool
    levels: int
    recovered: dict[str, str]

    def holds_constructs(self, items: JSON_Schema) -> bool:
        """Whether an `items` names `Construct` or a node class: a `$ref`,
        or an `anyOf` of `$ref`s, the check holds no definition for — no
        `$defs` entry of a class bears their names (PLUGIN_SYSTEM §5)."""
        arms = items["anyOf"] if "anyOf" in items else [items]
        return all("$ref" in arm and _def_name(arm["$ref"]) not in self.defs for arm in arms)

    def admits_null(self, schema: JSON_Schema) -> bool:
        schema = _resolved(schema, self.defs)
        return "anyOf" in schema and any(_resolved(arm, self.defs)["type"] == "null" for arm in schema["anyOf"])

    def object(self, schema: JSON_Schema, holder: str, mapping: Mapping[str, Any], prefix: str) -> dict[str, Any]:
        """An object's fields against its `properties`, read in order: a
        name the schema does not declare refused; a field written null
        whose property admits no null taken as not written; a required
        field not written given its `default`, else refused; each value
        read.  At a construct's top, `kind` passed over."""
        properties = schema["properties"]
        top = self.construct and not prefix
        unlisted = CONSTRUCT_FRAMEWORK_FIELDS if top else ()
        _check_names(properties, (), holder, mapping, prefix, unlisted)
        written = {}
        for field, value in mapping.items():
            if value is None and not (top and field == "kind") and not self.admits_null(properties[field]):
                self.recovered[prefix + field] = "null"
            else:
                written[field] = value
        for field in schema.get("required", ()):
            if field not in written and "default" in properties[field]:
                written[field] = copy.deepcopy(properties[field]["default"])
                self.recovered[prefix + field] = "default"
        _check_names(properties, schema.get("required", ()), holder, written, prefix, unlisted)
        return {field: value if top and field == "kind" else
                self.value(value, properties[field], holder, prefix + field)
                for field, value in written.items()}

    def value(self, value: Any, schema: JSON_Schema, holder: str, path: str) -> Any:
        """One value against its schema, answered as read — a string no arm
        takes as a string read as JSON (`decoded`) where an arm takes what
        it holds; its JSON type, an integer's range, a string's markup
        characters, its `enum`, an empty list against `minItems` —,
        descending so that the field reported is the innermost at fault:
        an object's field by its name, a typed `items`' element by its
        index, an `anyOf` by the arm the value is for.  The constructs are
        opaque here, `edit.py`'s to check."""
        schema = _resolved(schema, self.defs)
        arms = [_resolved(arm, self.defs) for arm in schema["anyOf"]] if "anyOf" in schema else None
        value = self.read(value, arms or [schema], path)
        if arms is not None:
            if isinstance(value, Mapping):
                value = self.unwritten(value, [arm for arm in arms if arm["type"] == "object"], path)
            schema = self.arm(value, arms, holder, path)
        json_type = schema["type"]
        if not _fits(value, json_type):
            raise InvalidField(path, _must_be([json_type]))
        if not _within_integer_range(value):
            raise InvalidField(path, "must be a 64-bit integer")
        if _holds_markup(value):
            raise InvalidField(path, "cannot hold Isabelle's internal markup (U+0005 or U+0006)")
        if "enum" in schema and value not in schema["enum"]:
            raise InvalidField(path, _one_of(schema["enum"]) if arms is None else _must_be_arms(arms))
        if "minItems" in schema and not value:
            raise InvalidField(path, "must not be empty")
        if json_type == "object" and not _is_bare_object(schema):     # a bare object is "an object", no more
            return self.object(schema, holder, value, path + ".")
        if json_type == "array" and not self.holds_constructs(schema["items"]):
            return [self.value(v, schema["items"], holder, f"{path}[{i}]") for i, v in enumerate(value)]
        return value

    def read(self, value: Any, arms: list[JSON_Schema], path: str) -> Any:
        """`value`, or, a string no arm takes as a string, what it holds
        where an arm is of that JSON type (MODULE_STRUCTURE §4.4)."""
        if not isinstance(value, str) or any(
                arm["type"] == "string" and ("enum" not in arm or value in arm["enum"]) for arm in arms):
            return value
        read = decoded(value, self.levels)
        if read is value or not any(_fits(read, arm["type"]) for arm in arms):
            return value
        self.recovered[path] = "string"
        return read

    def unwritten(self, value: Mapping[str, Any], arms: list[JSON_Schema], path: str) -> Mapping[str, Any]:
        """An object of a union, its fields written null that some arm
        declares and none admits as null taken as not written, before the
        arm is chosen: such a field neither chooses nor excludes an arm."""
        def dropped(field: str, v: Any) -> bool:
            declaring = [arm["properties"][field] for arm in arms if field in arm["properties"]]
            return v is None and bool(declaring) and not any(map(self.admits_null, declaring))
        gone = [field for field, v in value.items() if dropped(field, v)]
        for field in gone:
            self.recovered[f"{path}.{field}"] = "null"
        return {field: v for field, v in value.items() if field not in gone}

    def arm(self, value: Any, arms: list[JSON_Schema], holder: str, path: str) -> JSON_Schema:
        """The arm of an `anyOf` the value is checked against: by its JSON
        type — of no arm's, `must be` the arms (`_must_be_arms`); among
        objects, a field none of them declares first, `UnexpectedField`
        over all their fields in the order they first appear; then, told
        apart by a choosing field, that field missing, then its value
        outside every arm, `must be one of` all their values; told apart
        by their fields, `_arm_by_fields`."""
        fitting = [arm for arm in arms if _fits(value, arm["type"])]
        if not fitting:
            raise InvalidField(path, _must_be_arms(arms))
        if len(fitting) == 1:
            return fitting[0]
        declared = list(dict.fromkeys(field for arm in fitting for field in arm["properties"]))
        _check_names(declared, (), holder, value, path + ".")
        could_choose = _could_choose([_schema_arm(arm) for arm in fitting])
        if not could_choose:
            return _arm_by_fields(value, fitting, holder, path)
        choosing, = could_choose
        if choosing not in value:
            raise MissingField(holder, f"{path}.{choosing}")
        for arm in fitting:
            if value[choosing] in arm["properties"][choosing]["enum"]:
                return arm
        raise InvalidField(f"{path}.{choosing}",
                           _one_of([v for arm in fitting for v in arm["properties"][choosing]["enum"]]))


def _arm_by_fields(value: Mapping[str, Any], arms: list[JSON_Schema], holder: str, path: str) -> JSON_Schema:
    """The arm an object is checked against among arms told apart by their
    fields (MODULE_STRUCTURE §4.4), every field it carries declared by some
    arm: of the arms declaring all of them, the one whose required fields
    it carries all, but those with a `default` — at most one.  No arm
    declaring them all, `IncompatibleFields` over fields of the object no arm declares
    together, none of them to spare; none complete, `MissingField` for the
    first required field without a `default` each of those arms lacks,
    each once."""
    def declaring(fields: Iterable[str]) -> list[JSON_Schema]:
        return [arm for arm in arms if all(f in arm["properties"] for f in fields)]
    taken = declaring(value)
    if not taken:
        together = list(value)
        for field in reversed(list(value)):
            rest = [f for f in together if f != field]
            if not declaring(rest):
                together = rest
        raise IncompatibleFields(path, together)
    lacking = []
    for arm in taken:
        lacks = [f for f, p in arm["properties"].items()
                 if f in arm.get("required", ()) and f not in value and "default" not in p]
        if not lacks:
            return arm
        lacking.append(f"{path}.{lacks[0]}")
    field, *alternatives = dict.fromkeys(lacking)
    raise MissingField(holder, field, alternatives)


def _check_names(declared: Collection[str], required: Collection[str], holder: str,
                 mapping: Mapping[str, Any], prefix: str, unlisted: Collection[str] = ()) -> None:
    """The names a mapping carries against those declared for it: one the
    declaration does not name first — a typo beats its own hole — then a
    required one missing, in declaration order.  `unlisted` are the
    declared fields the holder does not "take" (RENDER_BASELINES §2)."""
    for field in mapping:
        if field not in declared:
            raise UnexpectedField(prefix[:-1] if prefix else holder, field,
                                  [f for f in declared if f not in unlisted], holder_is_top=not prefix)
    for field in declared:
        if field in required and field not in mapping:
            raise MissingField(holder, prefix + field)


def _def_name(ref: str) -> str:
    """`<Name>` of a `$ref` `#/$defs/<Name>`, the one form the loader admits."""
    return ref.removeprefix("#/$defs/")


def _resolved(schema: JSON_Schema, defs: Mapping[str, Any]) -> JSON_Schema:
    """`schema`, its `$ref` followed one step into `defs`."""
    return defs[_def_name(schema["$ref"])] if "$ref" in schema else schema


def _must_be(json_types: Iterable[str]) -> str:
    """`must be` the types' phrases, each once, in the order given, joined by `or`."""
    return "must be " + " or ".join(dict.fromkeys(_JSON_TYPES[t].phrase for t in json_types))


def _one_of(values: Iterable[Any]) -> str:
    return "must be one of " + ", ".join(f"`{v}`" for v in values)


def _must_be_arms(arms: list[JSON_Schema]) -> str:
    """`must be` an `anyOf`'s arms, each once, in the schema's order, joined
    by `or`: an arm with an `enum` by its values, any other by its JSON
    type's phrase — what a value outside every arm, or outside the `enum`
    of the one arm of its JSON type, is told."""
    def phrase(arm: JSON_Schema) -> str:
        if "enum" not in arm:
            return _JSON_TYPES[arm["type"]].phrase
        values = [f"`{v}`" for v in arm["enum"]]
        return values[0] if len(values) == 1 else "one of " + ", ".join(values)
    return "must be " + " or ".join(dict.fromkeys(phrase(arm) for arm in arms))


# --- the tool schema grammar (TOOL_SCHEMAS.md §4) ------------------------------
# `_KEYWORDS`, with a required property's `default` (`_without_default`), is
# the whole of what a tool's schema may say — closed like the
# argument schema grammar above, so that every rendering stays within
# RENDER_BASELINES §2's vocabulary; `validate_call_schema` refuses a schema
# saying anything more.
# `items` the check leaves to `edit.py`, and the one argument that has it
_CONSTRUCTS = {"$ref": f"#/$defs/{CONSTRUCT}"}
_CONSTRUCTS_ARGUMENT = "edit.constructs"


def validate_call_schema(schema: JSON_Schema, where: str) -> None:
    """Refuse a tool schema saying anything `check_call` does not enforce,
    or its sentences cannot say, or too little for the check to read —
    where the tools are built (MODULE_STRUCTURE §4.6), so that what the
    agent is told and what it is held to cannot drift apart.  `where`
    names the schema in the refusal."""
    try:
        jsonschema.Draft202012Validator.check_schema(schema)
    except jsonschema.SchemaError as e:
        raise TAT_InternalError(f"{where}: not a well-formed JSON schema: {e.message}") from e
    _validate_schema(schema, where, top=True)


# The one property the grammar admits as a bare `object` (MODULE_STRUCTURE
# §4.4): the tool's name and the property's.
_BARE_OBJECTS = {("answer", "answer")}


def _validate_schema(schema: Any, where: str, top: bool) -> None:
    def refuse(what: str) -> TAT_InternalError:
        return TAT_InternalError(f"{where}: {what}")
    json_type = _validate_node(schema, top, "tool schema", refuse)
    if top and json_type != "object":
        raise refuse("a tool takes an object of arguments")
    if json_type == "array" and not (where == _CONSTRUCTS_ARGUMENT and schema.get("items") == _CONSTRUCTS):
        _validate_schema(schema.get("items"), where + "[]", top=False)
    if json_type == "object":
        required = schema.get("required", ())
        for field, property in schema["properties"].items():
            if top and (where, field) in _BARE_OBJECTS and _is_bare_object(property):
                continue
            _validate_schema(_without_default(property, field in required, refuse), f"{where}.{field}", top=False)
            _check_default(_Check({}, False, NESTING_LEVELS, {}), property, field, refuse)


def _without_default(property: Any, required: bool, refuse: Callable[[str], Exception]) -> Any:
    """A property's entry, its `default` set aside: a default stands on a
    required property alone, in the entry itself (PLUGIN_SYSTEM §5); one
    anywhere else is a keyword outside the grammar."""
    if not isinstance(property, dict) or "default" not in property:
        return property
    if not required:
        raise refuse("a `default` stands only on a required property")
    return {k: v for k, v in property.items() if k != "default"}


def _check_default(check: _Check, property: Any, field: str, refuse: Callable[[str], Exception]) -> None:
    """A property's `default` is a value the property accepts as written,
    so that none needs recovering itself."""
    if not isinstance(property, dict) or "default" not in property:
        return
    try:
        read = check.value(property["default"], property, "default", field)
    except RawASTError as e:
        raise refuse(f"the `default` of `{field}` is refused: {e}") from e
    if check.recovered:
        raise refuse(f"the `default` of `{field}` is not written in full as the property accepts it")


def _is_bare_object(schema: Any) -> bool:
    """`{"type": "object"}` with at most a `description`."""
    return isinstance(schema, dict) and schema.get("type") == "object" and set(schema) <= {"type", "description"}


def as_shown(schema: JSON_Schema) -> JSON_Schema:
    """A schema as the agent is shown it: every `default` left out, at any
    depth, `$defs` included (PLUGIN_SYSTEM §4); a property named `default`
    kept."""
    shown = {k: v for k, v in schema.items() if k != "default"}
    if "properties" in shown:
        shown["properties"] = {f: as_shown(p) for f, p in shown["properties"].items()}
    if isinstance(shown.get("items"), dict):
        shown["items"] = as_shown(shown["items"])
    if "anyOf" in shown:
        shown["anyOf"] = [as_shown(arm) for arm in shown["anyOf"]]
    if "$defs" in shown:
        shown["$defs"] = {name: as_shown(entry) for name, entry in shown["$defs"].items()}
    return shown


# --- assembly ----------------------------------------------------------------

def assemble(classes: list[type[Node]]) -> dict[str, JSON_Schema]:
    """The `$defs` of the `edit` schema (PLUGIN_SYSTEM §4): each class under
    its name, less its own `$defs`, which are merged at the top level, and
    its top-level `children`, where declared, an `anyOf` of the class's
    array and `GIVEN_LATER`, the description on the `anyOf`
    (MCP_SPECIFICATION §3.1); then `Construct`, the union of the classes.
    References are kept, never inlined."""
    names = {c.__name__ for c in classes}
    reserved = names | {CONSTRUCT}
    defs: dict[str, JSON_Schema] = {}
    shared: dict[str, tuple[type, Any]] = {}
    for cls in classes:
        # A deep copy: the assembled schema shares nothing with the class's
        # declaration, so neither can be changed through the other.
        assert cls.construct_schema is not None      # registration checked it
        schema = copy.deepcopy(cls.construct_schema)
        own = schema.pop("$defs", {})
        for name in own:
            if name in reserved:
                raise _refuse(cls, f"`$defs` uses the reserved name `{name}`")
        for ref in _refs(schema.get("properties", {}).get("children")):
            if _def_name(ref) not in reserved:                       # only judgeable now
                raise _refuse(cls, f"`children` must be an array of `$ref`s to `{CONSTRUCT}`"
                                   f" or to node classes, not to `{ref}`")
        for name, definition in own.items():
            if name in shared and shared[name][1] != definition:
                raise _refuse(cls, f"defines `$defs` `{name}` differently from"
                                   f" {shared[name][0].__name__}")
            shared.setdefault(name, (cls, definition))
        properties = schema["properties"]
        if "children" in properties:
            array = properties["children"]
            description = array.pop("description", None)
            properties["children"] = {**({"description": description} if description is not None else {}),
                                      "anyOf": [array, copy.deepcopy(GIVEN_LATER_ARM)]}
        defs[cls.__name__] = schema
    for name, (_, definition) in shared.items():
        defs[name] = definition
    defs[CONSTRUCT] = {"anyOf": [{"$ref": f"#/$defs/{c.__name__}"} for c in classes]}
    return defs


def given_later_only(schema: JSON_Schema) -> JSON_Schema:
    """`edit`'s assembled schema as Codex is shown it (PLUGIN_SYSTEM §4):
    a copy in which each class `Construct` names takes `GIVEN_LATER_ARM`
    alone as its top-level `children`, the description kept, so that no
    cycle is left (recursion happens only there, §3)."""
    schema = copy.deepcopy(schema)
    defs = schema["$defs"]
    for arm in defs[CONSTRUCT]["anyOf"]:
        children = defs[_def_name(arm["$ref"])]["properties"].get("children")
        if children is not None:
            del children["anyOf"]
            children.update(copy.deepcopy(GIVEN_LATER_ARM))
    return schema


def _refs(x: Any) -> list[str]:
    """Every `$ref` value under `x`, in document order."""
    if isinstance(x, dict):
        return ([x["$ref"]] if isinstance(x.get("$ref"), str) else []) + [
            r for v in x.values() for r in _refs(v)]
    if isinstance(x, list):
        return [r for v in x for r in _refs(v)]
    return []
