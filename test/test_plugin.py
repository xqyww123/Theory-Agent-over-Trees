"""The loader (PLUGIN_SYSTEM.md): registration and its checks, the
process-wide registry and the conversation's kind table selected from it,
assembly of the `edit` schema's `$defs`; the check of a tool call, and
the input layer's repair of its strings — by hand, and through the
harness against Isabelle's own reading of test/yxml_corpus.py.
Run: python -m pytest test/test_plugin.py
"""

import importlib
import json
import sys
import unicodedata
from typing import Annotated, Literal, NotRequired, Required, TypedDict, get_args, get_type_hints

import jsonschema
import pytest

import yxml_corpus
from ml_process import ml_process, ml_string
from yxml_corpus import FRAMED, POSITION_CASES, X, Y, element, positioned

from isabelle_theory_agent import jobs, mcp, model as M, plugin
from isabelle_theory_agent.exceptions import (
    InvalidField, MissingField, TAT_InternalError, TAT_StartupError, UnexpectedField)
from isabelle_theory_agent.model import NON_EMPTY
from isabelle_theory_agent.mcp_server import CODEX_SCHEMA_MAX_BYTES
from isabelle_theory_agent.plugin import CannotLoadPlugin

# The classes TAT ships, captured before the fixture below empties the list
# for each test: `test_a_construct_of_every_shipped_kind_validates` holds
# them to the plan's §7 step 2 requirement.
SHIPPED = list(M.FRAMEWORK_NODE_CLASSES)


@pytest.fixture(autouse=True)
def fresh_registry(monkeypatch):
    monkeypatch.setattr(plugin, "registry", {})
    monkeypatch.setattr(plugin, "compile_hooks", {})
    monkeypatch.setattr(plugin, "tools", [])
    monkeypatch.setattr(plugin, "instructions", [])
    monkeypatch.setattr(plugin, "skills", [])
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [])


def registered():
    """Every class in the registry, for the assembly and schema tests."""
    return list(plugin.registry)


# --- classes to register ----------------------------------------------------

STATEMENT = {"Statement": {"type": "object",
                           "properties": {"text": {"type": "string"}},
                           "required": ["text"], "additionalProperties": False}}


def leaf_schema(kinds, fields=None, required=(), defs=None):
    props = {"kind": {"type": "string", "enum": list(kinds)}}
    props.update(fields or {})
    schema = {"type": "object", "properties": props,
              "required": ["kind", *required], "additionalProperties": False}
    if defs is not None:
        schema["$defs"] = defs
    return schema


class Persisted:
    """The three methods every class must override (PLUGIN_SYSTEM §5);
    nothing here is ever built or stored."""
    @classmethod
    async def gen(cls, config, raw): raise NotImplementedError
    def to_store(self, rows): raise NotImplementedError
    @classmethod
    def from_store(cls, config, rows): raise NotImplementedError


class Thm_Statement(TypedDict):
    text: str

class Thm_RawAST(TypedDict):
    kind: Literal["lemma", "theorem"]
    statement: Thm_Statement
    tags: NotRequired[list[str]]


class Thm(Persisted, M.Leaf):
    construct_schema = leaf_schema(
        ["lemma", "theorem"],
        {"statement": {"$ref": "#/$defs/Statement"},
         "tags": {"type": "array", "items": {"type": "string"}}},
        required=["statement"], defs=STATEMENT)
    argument_schema = Thm_RawAST
    def _opr_call(self): return None


class Sec_RawAST(TypedDict):
    title: str


class Sec(Persisted, M.StdBlock):
    construct_schema = {
        "type": "object",
        "properties": {
            "kind": {"const": "section"},
            "title": {"type": "string"},
            "children": {"type": "array", "items": {"$ref": "#/$defs/Construct"}},
        },
        "required": ["kind", "title"], "additionalProperties": False}
    argument_schema = Sec_RawAST
    def _beginning_opr_call(self): return None


class Part_Layout(TypedDict):                 # fields named `children` below the class's top, ordinary fields
    children: list[str]


class Part_RawAST(TypedDict):
    layout: Part_Layout
    frame: NotRequired[Part_Layout]


class Part(Persisted, M.StdBlock):
    construct_schema = {
        "type": "object",
        "properties": {
            "kind": {"const": "part"},
            "layout": {"$ref": "#/$defs/Layout"},
            "frame": {"type": "object", "properties": {"children": {"type": "array", "items": {"type": "string"}}},
                      "required": ["children"], "additionalProperties": False},
            "children": {"type": "array", "items": {"$ref": "#/$defs/Construct"}, "description": "The part's sections"},
        },
        "required": ["kind", "layout"], "additionalProperties": False,
        "$defs": {"Layout": {"type": "object", "properties": {"children": {"type": "array", "items": {"type": "string"}}},
                             "required": ["children"], "additionalProperties": False}}}
    argument_schema = Part_RawAST
    def _beginning_opr_call(self): return None


class Empty(TypedDict):
    pass


class S_RawAST(TypedDict):
    s: str


class Tree_RawAST(TypedDict):                 # nests itself, at module level where Python resolves the name: refused
    sub: NotRequired[list["Tree_RawAST"]]


class Leak_First(TypedDict):                  # declared first: typing caches its union …
    v: NotRequired[Thm_Statement | str]


class Leak_Second(TypedDict):                 # … and hands it back for the same union written the other way
    v: NotRequired[str | Thm_Statement]


class Infix_RawAST(TypedDict):
    form: Literal["infix", "infixl"]
    symbol: str


class Binder_RawAST(TypedDict):
    form: Literal["binder"]
    symbol: str
    priority: NotRequired[int]


def leaf(name, kinds, **overrides):
    """A fresh Leaf class with a minimal, valid declaration."""
    body = {"construct_schema": leaf_schema(kinds), "argument_schema": Empty,
            "_opr_call": Thm._opr_call, "__module__": __name__}
    body.update(overrides)
    return type(name, (Persisted, M.Leaf), body)


def block(name, children, defs=None):
    """A fresh StdBlock class declaring `children` as given."""
    schema = dict(Sec.construct_schema)
    schema["properties"] = dict(schema["properties"]) | {
        "kind": {"const": name.lower()}, "children": children}
    if defs is not None:
        schema["$defs"] = defs
    return type(name, (Persisted, M.StdBlock), {
        "construct_schema": schema, "argument_schema": Sec_RawAST,
        "_beginning_opr_call": Sec._beginning_opr_call, "__module__": __name__})


def refused(cls, match):
    with pytest.raises(CannotLoadPlugin, match=match) as e:
        plugin.TAT_node(cls)
    assert isinstance(e.value, TAT_StartupError)
    assert (e.value.package, e.value.node_class) == (__name__, cls.__name__)
    return e.value


def refused_at_assembly(cls, match):
    with pytest.raises(CannotLoadPlugin, match=match) as e:
        plugin.assemble(registered())
    assert (e.value.package, e.value.node_class) == (__name__, cls.__name__)


class Whole(jobs.Construction_Job):
    """A complete construction job class, as the loader accepts one."""
    @classmethod
    def title(cls, plural=False): return "wholes" if plural else "whole"
    def failure_header(self, failure): return None
    async def _run(self): return jobs.Succeeded(None)


class Check(jobs.Evaluation_Job):
    """A complete evaluation job class, as the loader accepts one."""
    @classmethod
    def title(cls, plural=False): return "checks" if plural else "check"
    @classmethod
    def failure_header(cls, failure): return None
    @classmethod
    def failure_notification(cls, ids, automatic): return "failed"
    async def _start(self): pass


# --- registration ------------------------------------------------------------

def test_a_class_registers_every_kind_its_schema_names_in_order():
    assert plugin.TAT_node(Thm) is Thm
    plugin.TAT_node(Sec)
    assert plugin.registry == {Thm: ["lemma", "theorem"], Sec: ["section"]}
    assert registered() == [Thm, Sec]


def test_the_schema_must_be_a_well_formed_object_schema():
    refused(leaf("A", ["a"], construct_schema=None), "must be a dict")
    refused(leaf("B", ["b"], construct_schema={"type": "object", "properties": 7}),
            "not a well-formed JSON schema")
    refused(leaf("C", ["c"], construct_schema=leaf_schema(["c"]) | {"type": "string"}),
            "object schema")
    open_ = leaf_schema(["d"]); del open_["additionalProperties"]
    refused(leaf("D", ["d"], construct_schema=open_), "additionalProperties")


def test_kind_is_read_from_the_schema_and_must_be_sound():
    no_kind = leaf_schema(["e"]); del no_kind["properties"]["kind"]
    refused(leaf("E", ["e"], construct_schema=no_kind), "no `properties.kind`")
    not_object = leaf_schema(["e2"]); not_object["properties"]["kind"] = True
    refused(leaf("E2", ["e2"], construct_schema=not_object), "`properties.kind` is not an object")
    loose = leaf_schema(["f"]); loose["properties"]["kind"] = {"type": "string"}
    refused(leaf("F", ["f"], construct_schema=loose), "neither `enum` nor `const`")
    numbers = leaf_schema(["g"]); numbers["properties"]["kind"] = {"enum": [1]}
    refused(leaf("G", ["g"], construct_schema=numbers), "one or more strings")
    none = leaf_schema(["g2"]); none["properties"]["kind"] = {"enum": []}
    refused(leaf("G2", ["g2"], construct_schema=none), "one or more strings")
    optional = leaf_schema(["h"]); optional["required"] = []
    refused(leaf("H", ["h"], construct_schema=optional), "`kind` must be in `required`")


def test_a_kind_and_a_class_name_are_taken_once():
    plugin.TAT_node(Thm)
    refused(leaf("Other", ["lemma"]), "kind `lemma` is already registered by Thm")
    refused(leaf("Thm", ["corollary"]), "another node class has this name")
    # a kind heads every id component, so it keeps to the name grammar
    for bad in ("my.leaf", "my leaf", "1st", "leaf_"):
        refused(leaf("Odd", [bad]), f"kind `{bad}` is outside the name grammar")
    assert plugin.registry == {Thm: ["lemma", "theorem"]}   # nothing half-registered
    plugin.TAT_node(leaf("Hyphenated", ["my-leaf"]))        # an interior hyphen is within it


def test_an_id_head_heads_the_id_components_and_is_taken_once():
    """`id_head` (MCP_SPECIFICATION §2): in place of the kind in the id
    component, within the name grammar, and no class's head another's —
    a kind is the head of a class that sets none."""
    plugin.TAT_node(Thm)
    Inst = leaf("Inst", ["concept_instance"], id_head="instance", emit=lambda self, indent, out: 0)
    plugin.TAT_node(Inst)
    node = object.__new__(Inst)
    node.kind, node.name = "concept_instance", "int_group"
    assert node.id_component() == "instance_int_group"
    refused(leaf("Clash", ["clash"], id_head="lemma"), "id head `lemma` is already taken by Thm")
    refused(leaf("Instance", ["instance"]), "id head `instance` is already taken by Inst")
    for bad in ("a.b", "1st", "head_"):
        refused(leaf("Odd", ["odd"], id_head=bad), f"id_head `{bad}` is outside the name grammar")
    assert plugin.registry == {Thm: ["lemma", "theorem"], Inst: ["concept_instance"]}


def test_children_only_on_a_nesting_class_and_only_as_refs():
    with_children = leaf_schema(["i"])
    with_children["properties"]["children"] = {
        "type": "array", "items": {"$ref": "#/$defs/Construct"}}
    refused(leaf("I", ["i"], construct_schema=with_children), "a Leaf declares no `children`")
    refused(block("J", {"type": "array", "items": {"type": "string"}}), "`children` must be")
    refused(block("K", {"type": "object"}), "`children` must be")
    refused(block("K2", {"type": "array", "items": {"anyOf": [
        {"$ref": "#/$defs/Construct"}, {"type": "string"}]}}), "`children` must be")
    plugin.TAT_node(block("L", {"type": "array", "items": {
        "anyOf": [{"$ref": "#/$defs/Thm"}, {"$ref": "#/$defs/Construct"}]}}))
    # a `$ref`, or an `anyOf` of `$ref`s, and at most a `description` beside it
    refused(block("K3", {"type": "array", "items": {"$ref": "#/$defs/Construct", "type": "object",
                                                    "required": ["foo"]}}), "`children` must be")
    refused(block("K4", {"type": "array", "items": {"anyOf": [{"$ref": "#/$defs/Construct"}], "type": "object"}}),
            "`children` must be")
    refused(block("K5", {"type": "array", "items": {"anyOf": [{"$ref": "#/$defs/Construct", "const": "x"}]}}),
            "`children` must be")
    plugin.TAT_node(block("M", {"type": "array", "items": {"$ref": "#/$defs/Construct", "description": "the contents"}}))


def test_children_must_point_at_construct_or_a_node_class():
    class Sec_With_Statement(TypedDict):
        title: str
        s: Thm_Statement
    own = block("Own", {"type": "array", "items": {"$ref": "#/$defs/Statement"}}, defs=STATEMENT)
    own.construct_schema["properties"]["s"] = {"$ref": "#/$defs/Statement"}     # reached by a field: what
    own.construct_schema["required"] = ["kind", "title", "s"]                     # `children` points at is
    own.argument_schema = Sec_With_Statement                                      # assembly's to refuse
    plugin.TAT_node(own)
    refused_at_assembly(own, "`children` must be an array of `\\$ref`s to `Construct` or to"
                             " node classes, not to `#/\\$defs/Statement`")


def test_children_is_an_array_of_refs_and_nothing_more_and_never_required():
    """PLUGIN_SYSTEM §5: `children` is `{"type": "array", "items": X}` and
    nothing else but a `description`; and it is never required — no
    construct must carry it, and an amend's may not."""
    refused(block("Aside", {"type": "array", "prefixItems": [{"$ref": "#/$defs/Statement"}],
                            "items": {"$ref": "#/$defs/Construct"}}, defs=STATEMENT),
            "`children` carries a keyword besides")
    described = block("Described", {"type": "array", "items": {"$ref": "#/$defs/Construct"},
                                    "description": "the contents"})
    plugin.TAT_node(described)
    needy = block("Needy", {"type": "array", "items": {"$ref": "#/$defs/Construct"}})
    needy.construct_schema["required"] = ["kind", "title", "children"]
    refused(needy, "`children` is never required")


def test_output_omissible_but_input_compulsory_is_refused():
    refused(leaf("Bad", ["bad"], output_omissible=True), "omissible on output")
    plugin.TAT_node(leaf("Fine", ["fine"], output_omissible=True, input_omissible=True))
    plugin.TAT_node(leaf("AlsoFine", ["also_fine"], input_omissible=True))


def test_is_finished_is_the_frameworks():
    refused(leaf("Done", ["done"], is_finished=lambda self: True), "overrides `is_finished`")
    plugin.TAT_node(leaf("Owing", ["owing"], _unfinished=lambda self: None))


def test_the_readiness_and_the_line_are_the_frameworks_and_rendering_is_synchronous():
    refused(leaf("Ready", ["ready"], _operations_ready=lambda self: True),
            "overrides `_operations_ready`")
    refused(leaf("Own", ["own"], _own_statuses=lambda self: []), "overrides `_own_statuses`")
    misbased = type("Misbased", (Persisted, M.NonLeaf_Node), {      # none of the three bases: `Node`'s `_own_statuses`
        "construct_schema": leaf_schema(["misbased"]), "argument_schema": Empty, "__module__": __name__})
    refused(misbased, "overrides `_own_statuses`")
    refused(leaf("Liner", ["liner"], print=lambda self, i, o, m, d: None),
            "overrides `print`; `print_fields`, `owing_line`, `mark` and `caption` are the override points, and `caption_joiner`, `shows_every_field` and `children_header` the class attributes")

    async def fields(self, indent, out, mode, depth): ...
    async def mark(self, mode, depth): ...
    refused(leaf("Slow", ["slow"], print_fields=fields), "`print_fields` is a coroutine")
    refused(leaf("Slower", ["slower"], mark=mark), "`mark` is a coroutine")
    plugin.TAT_node(leaf("Marked", ["marked"], mark=lambda self, m, d: "marked",
                         print_fields=lambda self, i, o, m, d: None))


def test_job_operation_is_an_operation_of_the_class_and_no_plugin_class_is_a_container():
    """PLUGIN_SYSTEM §5 (CONSTRUCT_INTERACTION §3.1): a `Leaf` or `StdBlock`
    class's `job_operation` is among its `_operation_names()`; a plugin
    class does not derive from `Unchained_Node`, whatever job classes it
    names; `job_operation_status` is the framework's."""
    children = {"type": "array", "items": {"$ref": "#/$defs/Construct"}}
    refused(leaf("Opening_Leaf", ["opening_leaf"], job_operation=M.Operation_Name.BEGINNING),
            "`job_operation` is Operation_Name.BEGINNING, not an operation of the class: Operation_Name.THE_OPERATION")
    bare = block("Bare", children)
    bare.job_operation = M.Operation_Name.THE_OPERATION
    refused(bare, "`job_operation` is Operation_Name.THE_OPERATION, not an operation of the class:"
                  " Operation_Name.BEGINNING, Operation_Name.ENDING")
    middle = block("Middle", children)
    middle.job_operation = "middle"
    refused(middle, "`job_operation` is middle, not an operation of the class:"
                    " Operation_Name.BEGINNING, Operation_Name.ENDING")
    opening = block("Opening", children)
    opening.job_operation = M.Operation_Name.BEGINNING
    plugin.TAT_node(opening)
    plugin.TAT_node(leaf("Closing", ["closing"], job_operation=M.Operation_Name.THE_OPERATION))

    def container(name, **body):
        schema = dict(Sec.construct_schema)
        schema["properties"] = dict(schema["properties"]) | {"kind": {"const": name.lower()}}
        return type(name, (Persisted, M.Unchained_Node), {
            "construct_schema": schema, "argument_schema": Sec_RawAST, "__module__": __name__, **body})
    for body in ({}, {"construction_job_class": Whole}, {"evaluation_job_class": Check}):
        refused(container("Container", **body), "derives from `Unchained_Node`, which only the framework's classes do")
    refused(leaf("Seeing", ["seeing"], job_operation_status=lambda self: M.READY_CLEAN),
            "overrides `job_operation_status`, which is the framework's")


def test_a_plugin_class_leaves_evaluate_to_the_framework(monkeypatch):
    """PLUGIN_SYSTEM §5: a plugin class does not override `_evaluate`, on a
    leaf or a block, so that no node of a plugin's class skips `_placed`;
    the framework's classes are exempt."""
    async def own_evaluate(self, ev, mode): ...
    refused(leaf("Own_Leaf", ["own_leaf"], _evaluate=own_evaluate), "overrides `_evaluate`, which is the framework's")
    children = {"type": "array", "items": {"$ref": "#/$defs/Construct"}}
    refused(type("Own_Block", (block("Plain_Block", children),), {"_evaluate": own_evaluate, "__module__": __name__}),
            "overrides `_evaluate`, which is the framework's")
    exempt = leaf("Exempt", ["exempt"], _evaluate=own_evaluate)
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [exempt])
    plugin.TAT_node(exempt)


def test_the_placement_check_s_three_methods_are_plain():
    """PLUGIN_SYSTEM §5: `cannot_hold`, `cannot_stand_under` and
    `refuses_children` are synchronous, like every method they stand
    beside; an `async def` is refused."""
    async def coroutine(self, *args): ...
    children = {"type": "array", "items": {"$ref": "#/$defs/Construct"}}
    refused(leaf("Async_Stand", ["async_stand"], cannot_stand_under=coroutine),
            "`cannot_stand_under` is a coroutine; the method it overrides is not")
    for method in ("cannot_hold", "refuses_children"):
        refused(type("Async_Hold", (block("Plain_Hold", children),), {method: coroutine, "__module__": __name__}),
                f"`{method}` is a coroutine; the method it overrides is not")
    plugin.TAT_node(type("Plain", (block("Plain_Plain", children),), {
        "cannot_hold": lambda self, descendant, depth: None, "refuses_children": lambda self: False,
        "cannot_stand_under": lambda self, ancestor, depth: None, "__module__": __name__}))


def test_the_descent_is_the_frameworks_for_leaves_and_nesting_classes_alike():
    """`NonLeaf_Node` defines `_children_to_print` itself, so a plain
    nesting class must still register while an override in a plugin is
    refused, whichever hierarchy class it descends from."""
    descent = lambda self, mode, depth: []            # noqa: E731
    refused(leaf("Flat", ["flat"], _children_to_print=descent), "overrides `_children_to_print`")
    rogue = block("Rogue", {"type": "array", "items": {"$ref": "#/$defs/Construct"}})
    rogue._children_to_print = descent                # type: ignore[method-assign]
    refused(rogue, "overrides `_children_to_print`")
    plugin.TAT_node(block("Plain", {"type": "array", "items": {"$ref": "#/$defs/Construct"}}))


def test_emission_is_the_frameworks_to_place_and_an_override_keeps_its_methods_kind():
    """COMPILATION.md §3's three rules: a `StdBlock` class does not
    override `emit`; it overrides `_ending_opr_call` exactly when it
    overrides `emit_ending`; an override is a coroutine function exactly
    when the method it overrides is."""
    children = {"type": "array", "items": {"$ref": "#/$defs/Construct"}}
    plain = lambda self, indent, out: indent          # noqa: E731
    ending = lambda self: None                        # noqa: E731

    placing = block("Placing", children)
    placing.emit = plain                              # type: ignore[method-assign]
    refused(placing, "overrides `emit`")
    runs_an_ending = block("Runs", children)
    runs_an_ending._ending_opr_call = ending          # type: ignore[method-assign]
    refused(runs_an_ending, "one of `_ending_opr_call` and `emit_ending` without the other")
    writes_an_ending = block("Writes", children)
    writes_an_ending.emit_ending = plain              # type: ignore[method-assign]
    refused(writes_an_ending, "one of `_ending_opr_call` and `emit_ending` without the other")
    both = block("Both", children)
    both._ending_opr_call, both.emit_ending = ending, plain   # type: ignore[method-assign]
    plugin.TAT_node(both)

    async def can_emit(self): return True             # would answer a coroutine object, which is true
    async def emit(self, indent, out): return indent
    async def invalidated(self, operation): ...
    async def call(self): return None
    refused(leaf("Eager", ["eager"], can_emit=can_emit), "`can_emit` is a coroutine")
    refused(leaf("Awaited", ["awaited"], emit=emit), "`emit` is a coroutine")
    refused(leaf("Hooked", ["hooked"], on_invalidated=invalidated), "`on_invalidated` is a coroutine")
    refused(leaf("Asked", ["asked"], _opr_call=call), "`_opr_call` is a coroutine")
    refused(leaf("Lazy", ["lazy"], gen=classmethod(lambda cls, config, raw: None)), "`gen` is not a coroutine")
    plugin.TAT_node(leaf("Emits", ["emits"], emit=plain, can_emit=lambda self: True))

    # the rule reads the class's whole ancestry: a method inherited from a
    # mixin overrides the framework's as one in the class's own body does
    class Eager_Mixin:
        async def can_emit(self): return True
    class Lazy_Mixin:
        @classmethod
        def gen(cls, config, raw): return None
    def inheriting(name, mixin, **body):
        return type(name, (mixin, Persisted, M.Leaf), {
            "construct_schema": leaf_schema([name.lower()]), "argument_schema": Empty,
            "__module__": __name__, **body})
    refused(inheriting("Inherits_Eager", Eager_Mixin, _opr_call=Thm._opr_call),
            "`can_emit` is a coroutine")
    refused(inheriting("Inherits_Lazy", Lazy_Mixin), "`gen` is not a coroutine")


def test_a_node_is_equal_to_and_hashed_as_itself_alone():
    """Nodes live in sets and in lists compared with `==` (PRINT.md §2,
    `Forest.id_of`): a class defining `__eq__` or `__hash__` is refused —
    `__eq__` alone, which drops `__hash__`; `__hash__` alone; and `__eq__`
    beside `__hash__ = object.__hash__`, CPython's idiom for staying
    hashable."""
    equal = lambda self, other: True                  # noqa: E731
    refused(leaf("Equal", ["equal"], __eq__=equal), "defines `__eq__` or `__hash__`")
    refused(leaf("Hashed", ["hashed"], __hash__=lambda self: 0), "defines `__eq__` or `__hash__`")
    refused(leaf("Both", ["both"], __eq__=equal, __hash__=object.__hash__),
            "defines `__eq__` or `__hash__`")
    plugin.TAT_node(leaf("Hashable", ["hashable"]))


def test_gen_and_both_persistence_methods_must_be_overridden():
    methods = ("gen", "to_store", "from_store")
    for missing in methods:
        cls = type("No_" + missing, (M.Leaf,), {         # not Persisted: one method short
            "construct_schema": leaf_schema(["no_" + missing]), "argument_schema": Empty,
            "_opr_call": Thm._opr_call, "__module__": __name__,
            **{m: Persisted.__dict__[m] for m in methods if m != missing}})
        refused(cls, f"does not override `{missing}`")


def test_the_argument_schema_is_compulsory_and_within_the_grammar():
    refused(leaf("NoTD", ["notd"], argument_schema=None), "argument_schema: .*not a TypedDict")
    class Wide(TypedDict):
        x: dict
    wide = leaf_schema(["wide"], {"x": {"type": "object"}}, required=["x"])
    refused(leaf("Wide", ["wide"], construct_schema=wide, argument_schema=Wide),
            "outside the argument schema grammar")


def test_the_two_schemas_must_agree():
    class Named(TypedDict):
        name: str
    refused(leaf("M1", ["m1"], argument_schema=Named),
            r"disagree at `construct_schema`: the fields \[\] against \['name'\]")
    named = leaf_schema(["m2"], {"name": {"type": "string"}})     # not required in the schema
    refused(leaf("M2", ["m2"], construct_schema=named, argument_schema=Named),
            r"the required fields \[\] against \['name'\]")
    class Optional_(TypedDict):
        name: NotRequired[str]
    plugin.TAT_node(leaf("M3", ["m3"],
                         construct_schema=leaf_schema(["m3"], {"name": {"type": "string"}}),
                         argument_schema=Optional_))
    refused(leaf("M6", ["m6"], argument_schema=Optional_,       # required in the schema alone
                 construct_schema=leaf_schema(["m6"], {"name": {"type": "string"}}, required=["name"])),
            r"the required fields \['name'\] against \[\]")
    # `Required` inside a `total=False` declaration is read off the annotation too
    class Mostly_Optional(TypedDict, total=False):
        name: Required[str]
        note: str
    fields = {"name": {"type": "string"}, "note": {"type": "string"}}
    plugin.TAT_node(leaf("M4", ["m4"], argument_schema=Mostly_Optional,
                         construct_schema=leaf_schema(["m4"], fields, required=["name"])))
    refused(leaf("M5", ["m5"], argument_schema=Mostly_Optional,
                 construct_schema=leaf_schema(["m5"], fields)),
            r"the required fields \[\] against \['name'\]")


def declaring(name, fields, td, required=(), defs=None):
    """A leaf class of kind `<name>` declaring `fields` and typed by `td`."""
    return leaf(name, [name.lower()], argument_schema=td,
                construct_schema=leaf_schema([name.lower()], fields, required=required, defs=defs))


def test_the_agreement_holds_at_every_depth():
    """PLUGIN_SYSTEM §5: a `$ref` is followed into `$defs`; a string with
    an `enum` is a `Literal` of those values, as sets; `minItems: 1` is
    the non-empty list and only that; an `anyOf` pairs with a union by
    JSON type, objects by the choosing field's values or, told apart by
    their fields, by the fields they declare; the field at fault is named
    by its path."""
    class Wrong_Statement(TypedDict):
        text: int
    class Holds(TypedDict):
        statement: Wrong_Statement
    refused(declaring("D1", {"statement": {"$ref": "#/$defs/Statement"}}, Holds,
                      required=["statement"], defs=STATEMENT),
            r"disagree at `construct_schema.statement.text`: a string against <class 'int'>")
    class Lit(TypedDict):
        level: Literal["high", "low"]                 # the other way round
    class Plain(TypedDict):
        level: str
    class Other_Lit(TypedDict):
        level: Literal["low", "mid"]
    level = {"level": {"type": "string", "enum": ["low", "high"]}}
    plugin.TAT_node(declaring("D2", level, Lit, required=["level"]))
    refused(declaring("D3", level, Plain, required=["level"]), "an `enum` of")
    refused(declaring("D4", level, Other_Lit, required=["level"]), "an `enum` of")
    class Some(TypedDict):
        xs: Annotated[list[str], NON_EMPTY]
    class Maybe(TypedDict):
        xs: list[str]
    class Ints(TypedDict):
        xs: list[int]
    non_empty = {"xs": {"type": "array", "items": {"type": "string"}, "minItems": 1}}
    maybe = {"xs": {"type": "array", "items": {"type": "string"}}}
    plugin.TAT_node(declaring("D5", non_empty, Some, required=["xs"]))
    plugin.TAT_node(declaring("D6", maybe, Maybe, required=["xs"]))
    refused(declaring("D7", non_empty, Maybe, required=["xs"]), "`minItems: 1` is `Annotated")
    refused(declaring("D8", maybe, Some, required=["xs"]), "`minItems: 1` is `Annotated")
    refused(declaring("D9", maybe, Ints, required=["xs"]),
            r"disagree at `construct_schema.xs\[\]`: a string against <class 'int'>")
    # a flat mixed union, its arms in another order than the `anyOf`'s
    class Mixed(TypedDict):
        v: str | int | list[str] | Thm_Statement
    class Fewer(TypedDict):
        v: str | int
    class Not_A_Union(TypedDict):
        v: str
    mixed = {"v": {"anyOf": [{"type": "integer"}, {"type": "array", "items": {"type": "string"}},
                             {"$ref": "#/$defs/Statement"}, {"type": "string"}]}}
    plugin.TAT_node(declaring("D10", mixed, Mixed, required=["v"], defs=STATEMENT))
    refused(declaring("D11", mixed, Fewer, required=["v"], defs=STATEMENT), "JSON types")
    refused(declaring("D12", mixed, Not_A_Union, required=["v"], defs=STATEMENT), "an `anyOf` against")
    # objects told apart by `form`, paired by its values, whatever the order
    syntax = {"syntax": {"anyOf": [
        {"type": "object", "required": ["form", "symbol"], "additionalProperties": False,
         "properties": {"form": {"type": "string", "enum": ["infix", "infixl"]}, "symbol": {"type": "string"}}},
        {"type": "object", "required": ["form", "symbol"], "additionalProperties": False,
         "properties": {"form": {"type": "string", "enum": ["binder"]}, "symbol": {"type": "string"},
                        "priority": {"type": "integer"}}}]}}
    class Syntax(TypedDict):
        syntax: Binder_RawAST | Infix_RawAST
    class Postfix_RawAST(TypedDict):
        form: Literal["postfix"]
        symbol: str
    class Other_Syntax(TypedDict):
        syntax: Infix_RawAST | Postfix_RawAST
    class Binder_Priority_Str(TypedDict):
        form: Literal["binder"]
        symbol: str
        priority: NotRequired[str]
    class Syntax_2(TypedDict):
        syntax: Infix_RawAST | Binder_Priority_Str
    plugin.TAT_node(declaring("D13", syntax, Syntax, required=["syntax"]))
    refused(declaring("D14", syntax, Other_Syntax, required=["syntax"]),
            r"the `anyOf` arms' `form` values \[\['binder'\], \['infix', 'infixl'\]\] against the union's"
            r" \[\['infix', 'infixl'\], \['postfix'\]\]")
    # one for one: two arms of one value set, among which `form` cannot choose, and as many arms of a type as the
    # union has
    doubled = {"syntax": {"anyOf": [syntax["syntax"]["anyOf"][0], syntax["syntax"]["anyOf"][0]]}}
    refused(declaring("D14b", doubled, Syntax, required=["syntax"]),
            r"told apart by \[\], the union's TypedDicts by `form`")
    class No_Literal(TypedDict):
        x: str
    class One_Object(TypedDict):
        syntax: str | No_Literal
    refused(declaring("D14c", {"syntax": {"anyOf": [*syntax["syntax"]["anyOf"], {"type": "string"}]}},
                      One_Object, required=["syntax"]),
            "2 `anyOf` arms of JSON type object against 1 of the union's")
    refused(declaring("D15", syntax, Syntax_2, required=["syntax"]),
            r"disagree at `construct_schema.syntax<form=binder>.priority`: an integer against <class 'str'>")
    # the `anyOf`'s objects are told apart by the very field the TypedDicts are, and that one alone
    two_fields = {"syntax": {"anyOf": [
        {**arm, "required": [*arm["required"], "mode"],
         "properties": {**arm["properties"],
                        "mode": {"type": "string", "enum": [arm["properties"]["form"]["enum"][0]]}}}
        for arm in syntax["syntax"]["anyOf"]]}}
    class Infix_Mode(TypedDict):
        form: Literal["infix", "infixl"]
        symbol: str
        mode: str
    class Binder_Mode(TypedDict):
        form: Literal["binder"]
        symbol: str
        priority: NotRequired[int]
        mode: str
    class Two(TypedDict):
        syntax: Infix_Mode | Binder_Mode
    refused(declaring("D16", two_fields, Two, required=["syntax"]),
            r"told apart by \['form', 'mode'\], the union's TypedDicts by `form`")
    # an optional `enum` field the arms share chooses nothing: the class registers
    class Styled_A(TypedDict):
        form: Literal["a"]
        style: NotRequired[Literal["x", "y"]]
    class Styled_B(TypedDict):
        form: Literal["b"]
        style: NotRequired[Literal["x", "y"]]
    class Styled(TypedDict):
        s: Styled_A | Styled_B
    style = {"type": "string", "enum": ["x", "y"]}
    plugin.TAT_node(declaring("D16b", {"s": {"anyOf": [
        {"type": "object", "required": ["form"], "additionalProperties": False,
         "properties": {"form": {"type": "string", "enum": ["a"]}, "style": style}},
        {"type": "object", "required": ["form"], "additionalProperties": False,
         "properties": {"form": {"type": "string", "enum": ["b"]}, "style": style}}]}}, Styled, required=["s"]))
    # a choosing field is read as the check reads it, its `enum` as written: one behind a `$ref` chooses nothing
    forms = {"Infix_Form": {"type": "string", "enum": ["infix", "infixl"]},
             "Binder_Form": {"type": "string", "enum": ["binder"]}}
    behind_refs = {"syntax": {"anyOf": [
        {**arm, "properties": {**arm["properties"], "form": {"$ref": f"#/$defs/{name}"}}}
        for arm, name in zip(syntax["syntax"]["anyOf"], forms)]}}
    refused(declaring("D16c", behind_refs, Syntax, required=["syntax"], defs=forms),
            r"told apart by \[\], the union's TypedDicts by `form`")
    # one field chooses beside another every arm requires, whose values overlap
    class Mode_A(TypedDict):
        form: Literal["a"]
        mode: Literal["x", "y"]
    class Mode_B(TypedDict):
        form: Literal["b"]
        mode: Literal["y", "z"]
    class Modes(TypedDict):
        s: Mode_B | Mode_A
    def mode_arm(form, modes):
        return {"type": "object", "required": ["form", "mode"], "additionalProperties": False,
                "properties": {"form": {"type": "string", "enum": [form]}, "mode": {"type": "string", "enum": modes}}}
    plugin.TAT_node(declaring("D16d", {"s": {"anyOf": [mode_arm("a", ["x", "y"]), mode_arm("b", ["y", "z"])]}},
                              Modes, required=["s"]))
    refused(declaring("D16e", {"s": {"anyOf": [mode_arm("a", ["x", "y"]), mode_arm("b", ["x", "z"])]}},
                      Modes, required=["s"]),
            r"disagree at `construct_schema.s<form=b>.mode`: an `enum` of \['x', 'z'\]")
    # objects told apart by their fields pair by the fields they declare, whatever the order
    class Variable_RawAST(TypedDict):
        name: str
        type: NotRequired[str]
    class Structure_RawAST(TypedDict):
        name: str
        concept: str
        where: NotRequired[list[str]]
    class Components(TypedDict):
        components: list[Structure_RawAST | Variable_RawAST]
    variable = {"type": "object", "required": ["name"], "additionalProperties": False,
                "properties": {"name": {"type": "string"}, "type": {"type": "string"}}}
    structure = {"type": "object", "required": ["name", "concept"], "additionalProperties": False,
                 "properties": {"name": {"type": "string"}, "concept": {"type": "string"},
                                "where": {"type": "array", "items": {"type": "string"}}}}
    def components(*arms, **defs):
        return declaring(f"D{next(numbers)}", {"components": {"type": "array", "items": {"anyOf": list(arms)}}},
                         Components, required=["components"], defs=defs or None)
    numbers = iter(range(30, 40))
    plugin.TAT_node(components(variable, structure))
    plugin.TAT_node(components({"$ref": "#/$defs/Structure"}, {"$ref": "#/$defs/Variable"},
                               Variable=variable, Structure=structure))
    def less(arm, field):
        return {**arm, "properties": {f: p for f, p in arm["properties"].items() if f != field}}
    refused(components(variable, less(structure, "where")),            # a set of fields on one side only
            r"the `anyOf` arms' fields \[\['concept', 'name'\], \['name', 'type'\]\] against the union's"
            r" \[\['concept', 'name', 'where'\], \['name', 'type'\]\]")
    refused(components(variable, variable),                            # one for one
            r"the `anyOf` arms' fields \[\['name', 'type'\], \['name', 'type'\]\] against the union's")
    refused(components({**variable, "required": ["name", "type"]}, structure),     # inside a pair: the arm's fields
            r"disagree at `construct_schema.components\[\]<name,type>`: the required fields \['name', 'type'\]"
            r" against \['name'\]")
    refused(components(variable, {**structure, "properties": {**structure["properties"],
                                                             "concept": {"type": "integer"}}}),
            r"disagree at `construct_schema.components\[\]<name,concept,where>.concept`: an integer against"
            r" <class 'str'>")
    # the fields that could choose are the same on both sides: a choosing field on the schema's alone
    def kinded(arm, kind):
        return {**arm, "required": ["is", *arm["required"]],
                "properties": {"is": {"type": "string", "enum": [kind]}, **arm["properties"]}}
    refused(components(kinded(variable, "variable"), kinded(structure, "structure")),
            r"told apart by \['is'\], the union's TypedDicts by their fields")
    # a `Literal` every arm requires with the same values chooses nothing, on either side
    class Vis_A(TypedDict):
        vis: Literal["p", "q"]
        a: str
    class Vis_B(TypedDict):
        vis: Literal["q", "p"]
        b: str
    class Vis(TypedDict):
        s: Vis_A | Vis_B
    def vis_arm(field):
        return {"type": "object", "required": ["vis", field], "additionalProperties": False,
                "properties": {"vis": {"type": "string", "enum": ["p", "q"]}, field: {"type": "string"}}}
    plugin.TAT_node(declaring("D40", {"s": {"anyOf": [vis_arm("b"), vis_arm("a")]}}, Vis, required=["s"]))
    # a `$ref` met again with another annotation is followed again
    class Twice(TypedDict):
        a: Thm_Statement
        b: Wrong_Statement
    refused(declaring("D17", {"a": {"$ref": "#/$defs/Statement"}, "b": {"$ref": "#/$defs/Statement"}},
                      Twice, required=["a", "b"], defs=STATEMENT),
            r"disagree at `construct_schema.b.text`")
    # `kind` and `children` are set aside at the top alone
    class Inner_Kind(TypedDict):
        kind: str
    class Nested_Kind(TypedDict):
        inner: Inner_Kind
    inner = {"type": "object", "properties": {"kind": {"type": "string"}}, "required": ["kind"],
             "additionalProperties": False}
    plugin.TAT_node(declaring("D18", {"inner": inner}, Nested_Kind, required=["inner"]))
    class Inner_Plain(TypedDict):
        pass
    class Nested_Plain(TypedDict):
        inner: Inner_Plain
    refused(declaring("D19", {"inner": inner}, Nested_Plain, required=["inner"]),
            r"disagree at `construct_schema.inner`: the fields \['kind'\] against \[\]")
    # the memo is by definition and annotation: another definition met with the same annotation is followed
    other = {"type": "object", "properties": {"text": {"type": "integer"}}, "required": ["text"],
             "additionalProperties": False}
    class Twice_Same(TypedDict):
        a: Thm_Statement
        b: Thm_Statement
    refused(declaring("D20", {"a": {"$ref": "#/$defs/Statement"}, "b": {"$ref": "#/$defs/Other"}},
                      Twice_Same, required=["a", "b"], defs={**STATEMENT, "Other": other}),
            r"disagree at `construct_schema.b.text`: an integer against <class 'str'>")
    # an integer is not a float, a number not an int
    class Float_N(TypedDict):
        n: float
    class Int_N(TypedDict):
        n: int
    refused(declaring("D21", {"n": {"type": "integer"}}, Float_N, required=["n"]), "an integer against <class 'float'>")
    refused(declaring("D22", {"n": {"type": "number"}}, Int_N, required=["n"]), "a number against <class 'int'>")
    class Int_Or_Str(TypedDict):
        v: int | str
    refused(declaring("D23", {"v": {"anyOf": [{"type": "integer"}, {"type": "number"}, {"type": "string"}]}},
                      Int_Or_Str, required=["v"]), "2 `anyOf` arms of JSON type number against 1 of the union's")


def test_arms_are_paired_as_sets_since_typing_hands_a_union_back_in_another_order():
    """MODULE_STRUCTURE §4.4: `NotRequired[str | Thm_Statement]`, written
    after `NotRequired[Thm_Statement | str]`, comes back from typing's
    cache with the first's arms; the agreement pairs arms by JSON type,
    never by position, so the class loads."""
    (union,) = get_args(get_type_hints(Leak_Second, include_extras=True)["v"])
    assert get_args(union) == (Thm_Statement, str), "typing no longer leaks the order; revisit this case"
    schema = leaf_schema(["leak"], {"v": {"anyOf": [{"type": "string"}, {"$ref": "#/$defs/Statement"}]}},
                         defs=STATEMENT)
    plugin.TAT_node(leaf("Leak", ["leak"], construct_schema=schema, argument_schema=Leak_Second))


def test_the_construct_schema_keeps_to_its_grammar():
    """PLUGIN_SYSTEM §5: `$defs` keys are identifiers; no keyword besides
    the grammar's, `description`, and `$defs` at the top alone; an `enum`
    is a string's; only `minItems: 1`; no `anyOf` arm an `anyOf`; `kind`
    an `enum` or a `const`, not both, with nothing else but a `type` of
    `string` and a `description`."""
    def refused_schema(fields, match, defs=None, **top):
        refused(leaf("G", ["g"], construct_schema=leaf_schema(["g"], fields, defs=defs) | top), match)
    refused_schema({}, "not a Python identifier", defs={"not-an-identifier": {"type": "string"}})
    refused_schema({"s": {"type": "string", "pattern": "x"}}, r"\['pattern'\] is outside")
    refused_schema({"s": {"type": "string", "$defs": {}}}, r"\['\$defs'\] is outside")
    refused_schema({}, r"\['title'\] is outside", title="t")
    refused_schema({"s": {"type": "string", "enum": []}}, "an `enum` needs one or more values of its own type")
    refused_schema({"xs": {"type": "array", "items": {"type": "string"}, "minItems": 2}}, "only `minItems: 1`")
    refused_schema({"xs": {"type": "array"}}, r"construct_schema.xs\[\]: not of one JSON type")
    refused_schema({"o": {"type": "object"}}, "an object schema needs")
    refused_schema({"o": {"type": "object", "properties": {}}}, "an object schema needs")
    refused_schema({"v": {"anyOf": [{"anyOf": [{"type": "string"}]}, {"type": "integer"}]}},
                   "an `anyOf` arm is itself an `anyOf`")
    refused_schema({"v": {"anyOf": [{"$ref": "#/$defs/U"}, {"type": "integer"}]}},
                   "an `anyOf` arm is itself an `anyOf`", defs={"U": {"anyOf": [{"type": "string"}]}})
    refused_schema({"v": {"anyOf": [{"$ref": "#/$defs/B"}, {"type": "integer"}]}},
                   r"\$defs\.B: not a schema", defs={"B": True})
    refused_schema({"v": {"anyOf": [{"$ref": "#/$defs/Nope"}, {"type": "integer"}]}},   # the arm walked first
                   r"names no `\$defs` entry")
    class Ints(TypedDict):
        n: int
    refused(declaring("G", {"n": {"type": "integer", "enum": [1]}}, Ints, required=["n"]),    # an `enum` is a `Literal`'s
            r"an `enum` of \[1\] against <class 'int'>")
    refused_schema({"s": {"$ref": "#/$defs/Statement", "pattern": "x"}}, r"\['pattern'\] is outside",
                   defs=STATEMENT)
    for kind, match in [({"enum": ["g"], "const": "g"}, "both `enum` and `const`"),
                        ({"const": "g", "type": "integer"}, "a `type` other than `string`"),
                        ({"const": "g", "pattern": "g"}, "`properties.kind` carries")]:
        schema = leaf_schema(["g"]); schema["properties"]["kind"] = kind
        refused(leaf("G", ["g"], construct_schema=schema), match)
    fine = leaf_schema(["g"]); fine["properties"]["kind"] = {"const": "g", "type": "string", "description": "the kind"}
    plugin.TAT_node(leaf("G", ["g"], construct_schema=fine))


def test_a_ref_names_an_own_def_in_the_one_form_judged_at_registration():
    """PLUGIN_SYSTEM §5: every `$ref` outside the top-level `children` has
    the form `#/$defs/<Name>` and names a key of the class's own `$defs`
    — inside an own entry too; a `$ref` to another class lives under
    `children` alone."""
    refused(declaring("P", {"s": {"$ref": "#/$defs/Nowhere"}}, S_RawAST, required=["s"]),
            r"names no `\$defs` entry")
    wrap = {"Wrap": {"type": "array", "items": {"$ref": "#/$defs/Nowhere"}}}
    refused(declaring("P2", {"s": {"$ref": "#/$defs/Wrap"}}, S_RawAST, required=["s"], defs=wrap),
            r"names no `\$defs` entry")
    refused(declaring("Q", {"s": {"$ref": "https://example.org/s"}}, S_RawAST, required=["s"]),
            "not of the form")
    plugin.TAT_node(Thm)
    class Holds_Thm(TypedDict):
        inner: Thm_Statement
    refused(declaring("U", {"inner": {"$ref": "#/$defs/Thm"}}, Holds_Thm, required=["inner"]),
            r"names no `\$defs` entry")


def test_every_def_is_reached_by_a_ref_of_the_schema():
    """PLUGIN_SYSTEM §5: a `$defs` entry no `$ref` reaches, directly or
    through other entries, is refused by the construct schema's walk,
    naming the key; one reached only through another entry is admitted."""
    class Holds_Statement(TypedDict):
        s: Thm_Statement

    class Outer_TD(TypedDict):
        inner: Thm_Statement

    class Holds_Outer(TypedDict):
        s: Outer_TD
    unused = {**STATEMENT, "Unused": {"type": "string"}}
    refused(declaring("P", {"s": {"$ref": "#/$defs/Statement"}}, Holds_Statement, required=["s"], defs=unused),
            r"`\$defs` entry `Unused` is reached by no `\$ref` outside the top-level `children`")
    outer = {"Outer": {"type": "object", "properties": {"inner": {"$ref": "#/$defs/Statement"}},
                       "required": ["inner"], "additionalProperties": False}, **STATEMENT}
    plugin.TAT_node(declaring("Q", {"s": {"$ref": "#/$defs/Outer"}}, Holds_Outer, required=["s"], defs=outer))
    loop = {"Loop": {"type": "object", "properties": {"next": {"$ref": "#/$defs/Loop"}}, "additionalProperties": False}}
    refused(declaring("R", {}, Empty, defs=loop), r"`\$defs` entry `Loop` is reached by no `\$ref`")   # reaching itself alone
    # the natural mistake: an own entry pointed at by `children` alone, which the agreement sets aside
    refused(block("Own_Children", {"type": "array", "items": {"$ref": "#/$defs/Statement"}}, defs=STATEMENT),
            r"`\$defs` entry `Statement` is reached by no `\$ref` outside the top-level `children`")


def test_recursion_happens_only_at_children():
    """PLUGIN_SYSTEM §3, §5: a TypedDict that nests itself is refused, at
    module level as inside a function; so is a `$defs` entry a `$ref`
    reaches that refers back to itself, directly or through other entries;
    a bare `$ref` entry is refused."""
    tree = {"Tree": {"type": "object", "additionalProperties": False,
                     "properties": {"sub": {"type": "array", "items": {"$ref": "#/$defs/Tree"}}}}}
    class Forest_RawAST(TypedDict):
        more: NotRequired[list[Tree_RawAST]]
    refused(declaring("U", {"more": {"type": "array", "items": {"$ref": "#/$defs/Tree"}}},
                      Forest_RawAST, defs=tree), "Tree_RawAST nests itself; recursion happens only at `children`")
    class Strings(TypedDict):
        more: list[str]
    loop = {"Loop": {"type": "array", "items": {"$ref": "#/$defs/Loop"}}}
    refused(declaring("V", {"more": {"$ref": "#/$defs/Loop"}}, Strings, required=["more"], defs=loop),
            r"`\$defs` entry `Loop` refers back to itself; recursion happens only at `children`")
    two_step = {"A": {"type": "array", "items": {"$ref": "#/$defs/B"}},
                "B": {"anyOf": [{"$ref": "#/$defs/A"}, {"type": "string"}]}}
    refused(declaring("V2", {"more": {"$ref": "#/$defs/A"}}, Strings, required=["more"], defs=two_step),
            r"`\$defs` entry `A` refers back to itself")
    bare = {"Alias": {"$ref": "#/$defs/Statement"}, **STATEMENT}
    refused(declaring("V3", {"more": {"$ref": "#/$defs/Alias"}}, Strings, required=["more"], defs=bare),
            r"`\$defs` entry `Alias` is a bare `\$ref`")
    class Local_Tree(TypedDict):
        sub: NotRequired[list["Local_Tree"]]
    class Local_Forest(TypedDict):
        more: NotRequired[list[Local_Tree]]
    refused(declaring("W", {"more": {"type": "array", "items": {"$ref": "#/$defs/Tree"}}},
                      Local_Forest, defs=tree), "unresolvable annotation")


def test_a_field_may_not_take_the_name_of_a_row_the_framework_stores():
    """A construct's two framework fields are `kind` and `children`; a
    class declaring a field under the name of another row the framework
    stores would load and then fail at its first store."""
    class Statuses(TypedDict):
        last_evaluation_statuses: NotRequired[str]
    schema = leaf_schema(["st"], {"last_evaluation_statuses": {"type": "string"}})
    refused(leaf("St", ["st"], construct_schema=schema, argument_schema=Statuses),
            "declares the field `last_evaluation_statuses`, the name of a row the framework stores")


# --- a tool call's arguments against its schema (TOOL_SCHEMAS.md §4) ---------

def call_schema(properties, **more):
    return {"type": "object", "additionalProperties": False, "properties": properties, **more}


CALL = call_schema({
    "names": {"type": "array", "minItems": 1, "items": {"type": "string"}},
    "at": call_schema({"row": {"type": "number"},
                       "tag": {"type": "string", "enum": ["a", "b"]},
                       "line": {"type": "integer", "enum": [1, 2, 3]}}, required=["row"]),
    "constructs": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/Construct"}},
    "flag": {"type": "boolean"},
}, required=["names", "at"], **{"$defs": {                    # as the assembled `edit` schema's (PLUGIN_SYSTEM §4)
    "Construct": {"anyOf": [{"$ref": "#/$defs/Thm"}]},
    "Thm": {"type": "object", "properties": {"kind": {"const": "lemma"}},
            "required": ["kind"], "additionalProperties": False}}})


def test_a_call_is_checked_against_its_schema_down_to_the_innermost_argument():
    """Every shape `check_call` reads, on one schema: the arguments the tool
    takes and requires, each JSON type, an `enum`, `minItems`, an object's
    fields, a typed `items`' elements — and the constructs, left alone
    though `$defs` holds `Construct`, as the assembled `edit` schema's does."""
    plugin.validate_call_schema(CALL, "edit")                     # whose `constructs` alone are left so
    plugin.check_call(CALL, "t", {"names": ["x"], "at": {"row": 1.5, "tag": "a", "line": 3},
                                  "constructs": [5, "not a construct"], "flag": True})

    def refused(cls, arguments):
        with pytest.raises(cls) as e:
            plugin.check_call(CALL, "t", arguments)
        assert e.value.of_tool
        return e.value

    e = refused(UnexpectedField, {"names": ["x"], "at": {"row": 1}, "x": 0})
    assert (e.holder, e.field, e.takes, e.holder_is_top) == (
        "t", "x", ["names", "at", "constructs", "flag"], True)
    assert refused(UnexpectedField, {"x": 0}).field == "x"        # a typo beats its own hole
    e = refused(MissingField, {"names": ["x"]})
    assert (e.holder, e.field) == ("t", "at")
    e = refused(MissingField, {"names": ["x"], "at": {}})
    assert (e.holder, e.field) == ("t", "at.row")
    e = refused(UnexpectedField, {"names": ["x"], "at": {"row": 1, "col": 2}})
    assert (e.holder, e.field, e.takes, e.holder_is_top) == ("at", "col", ["row", "tag", "line"], False)
    for arguments, field, reason in [
        ({"names": "x", "at": {"row": 1}}, "names", "must be a list"),
        ({"names": [], "at": {"row": 1}}, "names", "must not be empty"),
        ({"names": ["x", 2], "at": {"row": 1}}, "names[1]", "must be a string"),
        ({"names": ["x"], "at": 5}, "at", "must be an object"),
        ({"names": ["x"], "at": {"row": True}}, "at.row", "must be a number"),
        ({"names": ["x"], "at": {"row": "one"}}, "at.row", "must be a number"),
        ({"names": ["x"], "at": {"row": 1, "tag": 1}}, "at.tag", "must be a string"),
        ({"names": ["x"], "at": {"row": 1, "tag": "c"}}, "at.tag", "must be one of `a`, `b`"),
        ({"names": ["x"], "at": {"row": 1, "line": 1.5}}, "at.line", "must be an integer"),
        ({"names": ["x"], "at": {"row": 1, "line": 1.0}}, "at.line", "must be an integer"),
        ({"names": ["x"], "at": {"row": 1, "line": True}}, "at.line", "must be an integer"),
        # an enum is read whatever the type, as `_KEYWORDS` says
        ({"names": ["x"], "at": {"row": 1, "line": 4}}, "at.line", "must be one of `1`, `2`, `3`"),
        ({"names": ["x"], "at": {"row": 1}, "flag": 1}, "flag", "must be a boolean"),
        # falsy and not a list: the type's sentence, not `minItems`'s
        ({"names": ["x"], "at": {"row": 1}, "constructs": {}}, "constructs", "must be a list"),
        ({"names": ["x"], "at": {"row": 1}, "constructs": []}, "constructs", "must not be empty"),
    ]:
        e = refused(InvalidField, arguments)
        assert (e.field, e.reason) == (field, reason), arguments


def test_a_tool_schema_may_say_nothing_the_check_does_not_enforce():
    """`validate_call_schema`: a schema that is not well formed, a top
    that is not an object, a keyword the check does not read, a JSON type
    it has no phrase for, a `minItems` its sentence cannot say, an `items`
    neither typed nor the constructs, an object without its three
    keywords, `$defs` below the top — each refused where the tools are
    built, naming the schema at fault."""
    def refused(schema, match):
        with pytest.raises(TAT_InternalError, match=match):
            plugin.validate_call_schema(schema, "t")

    plugin.validate_call_schema(call_schema({}), "t")
    refused(call_schema({}, required="z"), "t: not a well-formed JSON schema")
    refused(call_schema({"n": {"type": "string", "enum": 3}}), "t: not a well-formed JSON schema")
    refused({"type": "string"}, "t: a tool takes an object")
    refused({"type": "object", "properties": {}}, "t: an object schema needs")
    refused(call_schema({}, required=["z"]), "t: an object schema needs")
    refused(call_schema({}, maxProperties=1), r"t: \['maxProperties'\] is outside")
    refused(call_schema({"n": {"type": "null"}}), "t.n: not of one JSON type")
    refused(call_schema({"n": {"type": ["string", "null"]}}), "t.n: not of one JSON type")
    refused(call_schema({"n": {"type": "boolean", "enum": [True]}}), r"t.n: \['enum'\] is outside")
    for json_type, values in [("string", []), ("string", ["a", None]), ("integer", [1, True]),
                              ("number", [0.5, "half"])]:
        refused(call_schema({"n": {"type": json_type, "enum": values}}),
                "t.n: an `enum` needs one or more values of its own type")
    refused(call_schema({"s": {"type": "string", "pattern": "x"}}), r"t.s: \['pattern'\] is outside")
    refused(call_schema({"xs": {"type": "array"}}), r"t.xs\[\]: not of one JSON type")
    refused(call_schema({"xs": {"type": "array", "items": {"$ref": "#/$defs/Other"}}}),
            r"t.xs\[\]: not of one JSON type")
    refused(call_schema({"xs": {"type": "array", "items": {"type": "string"}, "minItems": 2}}),
            "t.xs: only `minItems: 1`")
    refused(call_schema({"o": call_schema({"z": {"type": "string", "x": 1}})}), r"t.o.z: \['x'\] is outside")
    refused(call_schema({"o": {**call_schema({}), "$defs": {}}}), r"t.o: \['\$defs'\] is outside")


def test_the_one_bare_object_the_grammar_admits():
    """MODULE_STRUCTURE §4.4: a property declared as a bare `object` passes
    in one place, `answer`'s `answer` — the grammar's own fact, nothing a
    builder passes — with at most a `description` on it and at the top
    alone; the check reads it as "an object" and no deeper."""
    bare = {"type": "object", "description": "the answer"}
    schema = call_schema({"node_id": {"type": "string"}, "answer": bare}, required=["node_id", "answer"])
    with pytest.raises(TAT_InternalError, match="t.answer: an object schema needs"):
        plugin.validate_call_schema(schema, "t")                       # another tool's `answer`
    plugin.validate_call_schema(schema, "answer")
    plugin.check_call(schema, "answer", {"node_id": "x", "answer": {"anything": [1, 2]}})
    with pytest.raises(InvalidField) as e:
        plugin.check_call(schema, "answer", {"node_id": "x", "answer": "yes"})
    assert (e.value.field, e.value.reason) == ("answer", "must be an object")
    for wrong, where in [({**bare, "required": []}, "answer.answer"),
                         (call_schema({"o": bare}, required=["o"]), "answer.answer.o")]:
        with pytest.raises(TAT_InternalError, match=f"{where}: an object schema needs"):
            plugin.validate_call_schema(call_schema({"answer": wrong}), "answer")
    with pytest.raises(TAT_InternalError, match="answer.node_id: an object schema needs"):
        plugin.validate_call_schema(call_schema({"node_id": bare}), "answer")   # another property of the tool's


# --- the input layer (MODULE_STRUCTURE §4.4) ---------------------------------

def test_the_input_layer_repairs_what_isabelle_reads_and_the_check_refuses_the_rest():
    """`agent_string` on strings as `json.loads` decodes them: a lone
    surrogate U+FFFD, a valid pair kept; a string holding a markup
    character that Isabelle reads as source text — one text node, one
    `input` element whose position reads — that text; any other
    unchanged, and then refused by the check."""
    for given, kept in [(r'"\ud800"', "\ufffd"), (r'"x\udc00"', "x\ufffd"), (r'"\ude00\ud83d"', "\ufffd\ufffd"),
                        (r'"\ud800x"', "\ufffdx"),              # not `?x`, a schematic variable
                        (r'"\ud83d\ude00"', "\U0001f600")]:
        assert plugin.agent_string(json.loads(given)) == kept, given
    assert plugin.agent_string(element("input", [], "f x")) == "f x"
    assert plugin.agent_string(X + "ab") == "ab"
    # inside an `input` element, Isabelle's `content_of`: a wrapping's `xml_body` skipped, near misses read whole
    assert [plugin.agent_string(s) for s in FRAMED[:4]] == ["shown", "", "hiddenshown", "thidden"]
    text = call_schema({"text": {"type": "string"}})
    for given in ["a" + X + "b",                                 # two text nodes
                  element("b", [], "f x"),                       # a term framed by another element
                  element("1", ["0=x"], ""),                     # Term_XML's `Free ("x", dummyT)`
                  element("input", [], "f x")[:-3],              # malformed: the element left open
                  FRAMED[-1],                                    # malformed: an element with no name
                  X]:                                            # the empty body
        assert plugin.agent_string(given) == given, repr(given)
        with pytest.raises(InvalidField) as e:
            plugin.check_call(text, "t", {"text": given})
        assert (e.value.field, e.value.reason) == ("text", "cannot hold Isabelle's internal markup (U+0005 or U+0006)")
    for properties, reads in POSITION_CASES:
        given = positioned(properties)
        assert plugin.agent_string(given) == ("x" if reads else given), properties


def test_the_repair_reaches_as_deep_as_the_check_admits():
    """`agent_arguments`: a lone surrogate at the leaf of an argument 100
    levels deep repaired, every container on the way new; arguments 101
    and thousands of levels deep handed back as they are, for the check
    to refuse, with no `RecursionError`; the request's own left alone;
    the keys as received, for the check to judge."""
    def nested(levels):
        value = "\ud800"
        for i in range(levels):
            value = [value] if i % 2 else {"k": value}
        return value
    arguments = {"a": nested(100), "b": nested(101), "c": nested(5000)}
    repaired = plugin.agent_arguments(arguments)
    assert repaired is not arguments and repaired["b"] is arguments["b"] and repaired["c"] is arguments["c"]
    old, new = arguments["a"], repaired["a"]
    while not isinstance(old, str):
        assert new is not old
        old, new = (old[0], new[0]) if isinstance(old, list) else (old["k"], new["k"])
    assert (old, new) == ("\ud800", "\ufffd")
    assert plugin.agent_arguments({X + "k": {X + "j": "v"}}) == {X + "k": {X + "j": "v"}}


# Each string asked of `Syntax.parse_input` on Pure: `S` and the hex of the
# source text it reads, or `-` where it decodes the body or refuses it.
PARSE_INPUT = """
  val ctxt = Proof_Context.init_global (Theory.get_pure ());
  fun hex s = String.translate (fn c => StringCvt.padLeft #"0" 2 (Int.fmt StringCvt.HEX (Char.ord c))) s;
  fun read i s =
    writeln ("READ " ^ string_of_int i ^ " " ^
      (case Exn.result (Syntax.parse_input ctxt (K NONE) (K Markup.empty) (SOME o Symbol_Pos.content o #1)) s of
        Exn.Res (SOME text) => "S" ^ hex text
      | _ => "-"));
"""


@pytest.mark.isabelle(deadline=300)
async def test_the_input_layer_reads_as_isabelle_does(harness, tmp_path):
    """Every string of test/yxml_corpus.py, asked of Isabelle on each run:
    where `parse_input` reads source text from a string holding a markup
    character, `agent_string` gives that text; every other string comes
    back unchanged."""
    strings = yxml_corpus.corpus()
    cases = tmp_path / "parse_input.ML"
    cases.write_text(PARSE_INPUT + "".join(f"val _ = read {i} {ml_string(s)};\n" for i, s in enumerate(strings)))
    r = await ml_process(harness, f"val _ = in_theory thy0 [{ml_string(str(cases))}];", logic="Pure", base="Pure")
    read = dict(line.split(" ")[1:] for line in r.stdout.splitlines() if line.startswith("READ "))
    assert r.returncode == 0 and len(read) == len(strings), (r.stdout[-2000:], r.stderr[-2000:])
    for i, s in enumerate(strings):
        reads = read[str(i)]
        source = bytes.fromhex(reads[1:]).decode() if reads.startswith("S") and (X in s or Y in s) else s
        assert plugin.agent_string(s) == source, (s, reads)


# --- assembly ----------------------------------------------------------------

def test_assembly_hoists_defs_offers_given_later_and_builds_the_union():
    """PLUGIN_SYSTEM §4: each class under its name, its `$defs` hoisted, its
    top-level `children` an `anyOf` of its array and `GivenLater`, the
    description on the `anyOf`; a field named `children` below a class's
    top level is an ordinary field; nothing else changes, and the class's
    own declaration shares nothing with the result."""
    for cls in (Thm, Sec, Part):
        plugin.TAT_node(cls)
    defs = plugin.assemble([Thm, Sec, Part])
    assert list(defs) == ["Thm", "Sec", "Part", "Statement", "Layout", "Construct"]
    assert defs["Thm"] == {k: v for k, v in Thm.construct_schema.items() if k != "$defs"}
    given_later = {"type": "string", "enum": ["GivenLater"]}
    constructs = {"type": "array", "items": {"$ref": "#/$defs/Construct"}}
    assert defs["Sec"] == {**Sec.construct_schema, "properties": {
        **Sec.construct_schema["properties"], "children": {"anyOf": [constructs, given_later]}}}
    assert defs["Part"] == {
        **{k: v for k, v in Part.construct_schema.items() if k != "$defs"},
        "properties": {**Part.construct_schema["properties"],
                       "children": {"description": "The part's sections", "anyOf": [constructs, given_later]}}}
    assert defs["Statement"] == STATEMENT["Statement"]
    assert defs["Layout"] == Part.construct_schema["$defs"]["Layout"]
    assert defs["Construct"] == {"anyOf": [{"$ref": "#/$defs/Thm"}, {"$ref": "#/$defs/Sec"}, {"$ref": "#/$defs/Part"}]}
    # the class's declaration is untouched and shares nothing with the result
    assert "$defs" in Thm.construct_schema
    assert Sec.construct_schema["properties"]["children"] == constructs
    defs["Thm"]["properties"]["tags"]["items"]["type"] = "number"
    defs["Part"]["properties"]["children"]["anyOf"][0]["items"]["$ref"] = "#/$defs/Thm"
    assert Thm.construct_schema["properties"]["tags"]["items"]["type"] == "string"
    assert Part.construct_schema["properties"]["children"]["items"] == {"$ref": "#/$defs/Construct"}


def test_codex_is_shown_given_later_alone_at_each_class_s_children():
    """PLUGIN_SYSTEM §4: `given_later_only` turns the top-level `children`
    of each class `Construct` names into `GivenLater` alone, the
    description kept; `Part`'s `frame.children` and its definition
    `Layout` stay as they are; no cycle is left; its input is untouched."""
    for cls in (Thm, Sec, Part):
        plugin.TAT_node(cls)
    schema = {"type": "object", "$defs": plugin.assemble([Thm, Sec, Part])}
    before = json.loads(json.dumps(schema))
    shown = plugin.given_later_only(schema)
    assert schema == before
    defs = before["$defs"]
    defs["Sec"]["properties"]["children"] = plugin.GIVEN_LATER_ARM
    defs["Part"]["properties"]["children"] = {"description": "The part's sections", **plugin.GIVEN_LATER_ARM}
    assert shown == before
    def reached(name, seen=()):
        refs = {plugin._def_name(r) for r in plugin._refs(shown["$defs"][name])}
        return refs | {n for r in refs - set(seen) for n in reached(r, (*seen, name))}
    assert [name for name in shown["$defs"] if name in reached(name)] == []


def test_shared_defs_must_be_equal():
    plugin.TAT_node(Thm)
    other = leaf_schema(["other"], {"s": {"$ref": "#/$defs/Statement"}}, required=["s"],
                        defs={"Statement": {"type": "string"}})
    class Other_RawAST(TypedDict):
        s: str
    other = plugin.TAT_node(leaf("Other", ["other"], construct_schema=other,
                                 argument_schema=Other_RawAST))
    refused_at_assembly(other, "defines `\\$defs` `Statement` differently from Thm")


class Uses_C(TypedDict):          # the own entry reached by a field, so that assembly judges its name
    c: str


def test_own_defs_may_not_take_construct_or_a_class_name():
    r = plugin.TAT_node(leaf("R", ["r"], argument_schema=Uses_C, construct_schema=leaf_schema(
        ["r"], {"c": {"$ref": "#/$defs/Construct"}}, required=["c"], defs={"Construct": {"type": "string"}})))
    refused_at_assembly(r, "reserved name `Construct`")


def test_own_defs_may_not_take_another_class_name():
    plugin.TAT_node(Thm)
    s = plugin.TAT_node(leaf("S", ["s"], argument_schema=Uses_C, construct_schema=leaf_schema(
        ["s"], {"c": {"$ref": "#/$defs/Thm"}}, required=["c"], defs={"Thm": {"type": "string"}})))
    refused_at_assembly(s, "reserved name `Thm`")


# --- the edit schema, loading and the conversation's table -----------------

def envelope(*constructs):
    return {"action": "append", "target_id": "theory_X", "evaluate": False,
            "constructs": list(constructs)}


def test_the_completed_edit_schema_validates_constructs():
    plugin.TAT_node(Thm)
    plugin.TAT_node(Sec)
    plugin.TAT_node(block("Thms", {"type": "array", "items": {"$ref": "#/$defs/Thm"}}))
    schema = plugin.edit_schema(registered())
    assert schema["properties"]["constructs"]["items"] == {"$ref": "#/$defs/Construct"}
    validator = jsonschema.Draft202012Validator(schema)
    lemma = {"kind": "lemma", "statement": {"text": "P"}, "tags": ["easy"]}
    validator.validate(envelope(
        {"kind": "section", "title": "Basics", "children": [lemma]},
        {"kind": "theorem", "statement": {"text": "Q"}},
        {"kind": "thms", "title": "Only theorems", "children": [lemma]}))
    for bad in (
        {"kind": "lemma"},                                   # statement missing
        {"kind": "lemna", "statement": {"text": "P"}},       # unknown kind
        {"kind": "lemma", "statement": {"text": "P"}, "proof": "by simp"},   # extra field
        {"kind": "section", "title": "T", "children": [{"kind": "section"}]},  # nested, incomplete
        {"kind": "thms", "title": "T", "children": [{"kind": "section", "title": "S"}]},  # narrowed
    ):
        assert not validator.is_valid(envelope(bad)), bad
    # the envelope itself (TOOL_SCHEMAS §1)
    good = envelope(lemma)
    for bad_envelope in (
        {},
        good | {"action": "replace"},
        {k: v for k, v in good.items() if k != "evaluate"},
        good | {"constructs": []},
        good | {"dry_run": True},
    ):
        assert not validator.is_valid(bad_envelope), bad_envelope


# One construct of every kind TAT ships, validated against the assembled
# schema (the plan's §7 step 2): a class registering a kind without an
# example here fails this test.
SHIPPED_EXAMPLES: dict[str, dict] = {
    "session": {"kind": "session", "name": "Arith", "parent_session": "HOL",
                "options": [{"name": "document", "value": "pdf"}],
                "description": "Arithmetic, from scratch",
                "children": [{"kind": "theory", "name": "X", "imports": ["Main"]}]},
    "theory": {"kind": "theory", "name": "Y",
               "imports": ["Arith.X", "HOL-Library.Multiset"]},
}


def test_a_construct_of_every_shipped_kind_validates(monkeypatch):
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", SHIPPED)
    for cls in SHIPPED:
        plugin.TAT_node(cls)
    assert set(SHIPPED_EXAMPLES) == {k for kinds in plugin.registry.values() for k in kinds}
    if SHIPPED:
        validator = jsonschema.Draft202012Validator(plugin.edit_schema(SHIPPED))
        for kind, construct in SHIPPED_EXAMPLES.items():
            assert construct["kind"] == kind
            validator.validate(envelope(construct))


# The classes TAT's package registers, loaded before the fixture above
# empties the registry for each test: their `edit` schema and their table.
STD_LOADED = plugin.load(["isabelle_theory_agent.std"])
STD_EDIT_SCHEMA = STD_LOADED.edit_schema


def test_the_assembled_schema_admits_what_the_server_accepts():
    """MCP_SPECIFICATION §3.1: over the classes TAT ships, the assembled
    schema admits every example, bare, as given and, on a class declaring
    `children`, with a child its `items` admit and with `GivenLater` there;
    it refuses `GivenLater` elsewhere and a misspelt one in its place; it
    stays far under the bound Codex is given (CLIENT_HOOKS.md §3)."""
    from test_common import EXAMPLES
    text = json.dumps(STD_EDIT_SCHEMA, separators=(",", ":"))
    assert len(text.encode()) < CODEX_SCHEMA_MAX_BYTES // 10
    validator = jsonschema.Draft202012Validator(STD_EDIT_SCHEMA)
    child = {"Session": SHIPPED_EXAMPLES["theory"]}       # what Session's `items` admit; the others take any construct
    for example in [*SHIPPED_EXAMPLES.values(), *EXAMPLES.values()]:
        bare = {k: v for k, v in example.items() if k != "children"}
        validator.validate(envelope(bare))
        validator.validate(envelope(example))
        cls = STD_LOADED.kinds[example["kind"]]
        if "children" in cls.construct_schema["properties"]:   # the classes declaring it
            validator.validate(envelope({**bare, "children": [child.get(cls.__name__, EXAMPLES["text"])]}))
            validator.validate(envelope({**bare, "children": plugin.GIVEN_LATER}))
            assert not validator.is_valid(envelope({**bare, "children": "Givenlater"}))
        else:
            assert not validator.is_valid(envelope({**bare, "children": plugin.GIVEN_LATER}))


def test_what_the_tools_advertise_is_unchanged_by_nfkc():
    """TOOL_SCHEMAS.md: Claude Code gives the model a tool's name, its
    description and every string of its schema in NFKC form; over the
    classes TAT ships, each of them is its own NFKC form."""
    import std_forest
    from test_session_theory import Forest_Under_Test
    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for key, item in value.items():
                yield key
                yield from strings(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                yield from strings(item)
    tools = mcp.framework_tools(Forest_Under_Test(kinds=std_forest.KINDS), STD_LOADED)
    assert [s for tool in tools for s in strings([tool.name, tool.description, tool.input_schema])
            if unicodedata.normalize("NFKC", s) != s] == []


def test_a_definition_a_text_names_carries_its_name_in_its_description():
    """PLUGIN_SYSTEM §3: wherever a text TAT ships for the agent — a tool's
    description, any description of its schema, an instruction, a skill's
    files — names a `$defs` definition in a code span, that definition's
    own description ends with the name in parentheses: Codex's model is
    never shown a `$defs` name (CLIENT_HOOKS.md §3)."""
    import re
    import std_forest
    from test_descriptions import descriptions
    from test_session_theory import Forest_Under_Test
    tools = mcp.framework_tools(Forest_Under_Test(kinds=std_forest.KINDS), STD_LOADED)
    skill_texts = [path.read_text(encoding="utf-8") for directory in STD_LOADED.guidance.skills.values()
                   for path in sorted(directory.rglob("*")) if path.is_file()]
    texts = [*(tool.description for tool in tools), *(d for tool in tools for d in descriptions(tool.input_schema)),
             *STD_LOADED.guidance.instructions, *skill_texts]
    defs = STD_EDIT_SCHEMA["$defs"]
    named = {span for text in texts for span in re.findall(r"`([^`]*)`", text) if span in defs}
    assert [name for name in sorted(named)
            if not defs[name].get("description", "").endswith(f"({name})")] == []


def test_isabelle_std_tells_every_agent_to_annotate_literal_numbers_and_gives_the_concept_guide():
    """MODULE_STRUCTURE §4.5: the plugin's instructions (PLUGIN_SYSTEM §1),
    the general one, the concept guide (node_classes/CONCEPT.md §10) and,
    as `TAT_WRITE_EXPERIENCE` is unset, the guidance of `write_experience`
    (WRITE_EXPERIENCE.md §5)."""
    from isabelle_theory_agent.std import concept, write_experience
    assert STD_LOADED.guidance.instructions == (
        "In every Isabelle/HOL term, annotate each literal number with its type, e.g. `n + (1::nat)`.", concept.GUIDE,
        write_experience.GUIDE)


def a_leaf_module(name, kind):
    """The source of a module defining one registered Leaf class."""
    return ("from typing import TypedDict\n"
            "from isabelle_theory_agent import model, plugin\n"
            "class Empty(TypedDict): pass\n"
            "@plugin.TAT_node\n"
            f"class {name}(model.Leaf):\n"
            "    construct_schema = {'type': 'object', 'additionalProperties': False,\n"
            f"        'properties': {{'kind': {{'const': '{kind}'}}}}, 'required': ['kind']}}\n"
            "    argument_schema = Empty\n"
            "    @classmethod\n"
            "    async def gen(cls, config, raw): raise NotImplementedError\n"
            "    def to_store(self, rows): raise NotImplementedError\n"
            "    @classmethod\n"
            "    def from_store(cls, config, rows): raise NotImplementedError\n"
            "    def _opr_call(self): return None\n")


@pytest.fixture
def two_packages(tmp_path, monkeypatch):
    """`fake_tat_pkg`, a package whose class lives in a submodule, and
    `other_tat_pkg`, a module that imports it and defines a class of its
    own — importing `other_tat_pkg` registers both classes."""
    pkg = tmp_path / "fake_tat_pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("from . import nodes\n")
    (pkg / "nodes.py").write_text(a_leaf_module("Fake", "fake"))
    (tmp_path / "other_tat_pkg.py").write_text(
        "import fake_tat_pkg\n" + a_leaf_module("Other", "other"))
    monkeypatch.syspath_prepend(str(tmp_path))
    for module in ("fake_tat_pkg", "fake_tat_pkg.nodes", "other_tat_pkg"):
        monkeypatch.delitem(sys.modules, module, raising=False)


def test_load_registers_the_framework_first_then_imports_then_selects(two_packages, monkeypatch):
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [Sec])
    loaded = plugin.load(["fake_tat_pkg"])
    assert list(loaded.kinds) == ["section", "fake"]        # the submodule's class counts
    assert list(loaded.edit_schema["$defs"]) == ["Sec", "Fake", "Construct"]
    assert [c.__name__ for c in registered()] == ["Sec", "Fake"]


def test_a_second_load_in_the_process_registers_nothing_again(two_packages, monkeypatch):
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [Sec])
    first = plugin.load(["fake_tat_pkg"])
    before = dict(plugin.registry)
    again = plugin.load(["fake_tat_pkg"])
    assert again.kinds == first.kinds and plugin.registry == before
    # a class registering after a load joins the registry, not that load's table
    plugin.TAT_node(Thm)
    assert "lemma" not in first.kinds and Thm in plugin.registry


def test_the_table_holds_the_listed_packages_classes_only(two_packages, monkeypatch):
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [Sec])
    # importing other_tat_pkg registers Fake too, but Fake's package is not listed
    loaded = plugin.load(["other_tat_pkg"])
    assert list(loaded.kinds) == ["section", "other"]
    assert [c.__name__ for c in registered()] == ["Sec", "Fake", "Other"]
    # and a conversation listing both, in either order, gets both in registration order
    assert list(plugin.load(["fake_tat_pkg", "other_tat_pkg"]).kinds) == ["section", "fake", "other"]
    assert list(plugin.load(["other_tat_pkg", "fake_tat_pkg"]).kinds) == ["section", "fake", "other"]
    assert list(plugin.load([]).kinds) == ["section"]


def test_a_compile_hook_is_checked_and_registered_at_import_and_returned_by_load(tmp_path, monkeypatch):
    """PLUGIN_SYSTEM §1, §5: a module-level function under
    `@TAT_compile_hook` — a plain function of one positional argument, not
    a coroutine — joins `compile_hooks` in registration order when its
    module is imported; `load` returns those the listed packages define,
    and sweeps the hooks of a module that is gone."""
    def hook_module(*names):
        return ("from isabelle_theory_agent import plugin\n"
                + "".join(f"@plugin.TAT_compile_hook\ndef {n}(forest): return None\n" for n in names))
    pkg = tmp_path / "hooked_tat_pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("from . import hooks\n" + hook_module("tidy"))
    (pkg / "hooks.py").write_text(hook_module("first", "second"))
    (tmp_path / "other_hooks_pkg.py").write_text(hook_module("elsewhere"))
    monkeypatch.syspath_prepend(str(tmp_path))
    for module in ("hooked_tat_pkg", "hooked_tat_pkg.hooks", "other_hooks_pkg"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [Sec])

    loaded = plugin.load(["other_hooks_pkg", "hooked_tat_pkg"])
    names = lambda hooks: [h.__name__ for h in hooks]         # noqa: E731
    assert names(plugin.compile_hooks) == ["elsewhere", "first", "second", "tidy"]   # as imported
    assert names(loaded.compile_hooks) == ["elsewhere", "first", "second", "tidy"]
    assert names(plugin.load(["hooked_tat_pkg"]).compile_hooks) == ["first", "second", "tidy"]
    assert plugin.load([]).compile_hooks == () and len(plugin.compile_hooks) == 4    # nothing twice
    monkeypatch.delitem(sys.modules, "other_hooks_pkg")                 # the module is gone
    assert names(plugin.load(["hooked_tat_pkg"]).compile_hooks) == ["first", "second", "tidy"]
    assert names(plugin.compile_hooks) == ["first", "second", "tidy"]

    async def awaited(forest): ...
    def yielding(forest): yield
    async def yielding_awaited(forest): yield
    def two(forest, more): ...
    def keyword(*, forest): ...
    for hook, reason in ((awaited, "not a coroutine"), (yielding, "not a generator"),
                         (yielding_awaited, "not a generator"), (two, "one positional argument"),
                         (keyword, "one positional argument"), (print, "a plain function")):
        with pytest.raises(CannotLoadPlugin, match=reason) as e:
            plugin.TAT_compile_hook(hook)
        assert isinstance(e.value, TAT_StartupError)
    assert names(plugin.compile_hooks) == ["first", "second", "tidy"]    # a refused hook registers nothing


def test_a_package_that_fails_its_checks_fails_the_load(tmp_path, monkeypatch):
    (tmp_path / "broken_tat_pkg.py").write_text(
        "from isabelle_theory_agent import model, plugin\n"
        "@plugin.TAT_node\n"
        "class Broken(model.Leaf):\n"
        "    construct_schema = {'type': 'object'}\n"
        "    def _opr_call(self): return None\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "broken_tat_pkg", raising=False)
    with pytest.raises(CannotLoadPlugin) as e:
        plugin.load(["broken_tat_pkg"])
    assert (e.value.package, e.value.node_class) == ("broken_tat_pkg", "Broken")
    assert plugin.registry == {}


def test_a_failed_load_does_not_poison_the_retry(tmp_path, monkeypatch):
    """A package whose second class fails its checks: the first is
    registered by then, and the failed import drops the module.  Once the
    author has fixed the package, the next load must take it."""
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [Sec])
    package = tmp_path / "halfbroken_pkg.py"
    good = a_leaf_module("Good", "good")
    package.write_text(good + "\n@plugin.TAT_node\nclass Broken(model.Leaf):\n"
                       "    construct_schema = {'type': 'object'}\n"
                       "    def _opr_call(self): return None\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "halfbroken_pkg", raising=False)
    with pytest.raises(CannotLoadPlugin) as e:
        plugin.load(["halfbroken_pkg"])
    assert e.value.node_class == "Broken"
    package.write_text(good + "\n# the broken class removed\n")   # another size: no stale bytecode
    loaded = plugin.load(["halfbroken_pkg"])
    assert list(loaded.kinds) == ["section", "good"] and [c.__name__ for c in registered()] == ["Sec", "Good"]


def test_a_package_that_cannot_be_imported_fails_the_load_the_same_way():
    with pytest.raises(CannotLoadPlugin) as e:
        plugin.load(["no_such_tat_pkg"])
    assert (e.value.package, e.value.node_class) == ("no_such_tat_pkg", None)
    assert str(e.value) == \
        "cannot load no_such_tat_pkg: ModuleNotFoundError: No module named 'no_such_tat_pkg'"
    assert isinstance(e.value.__cause__, ModuleNotFoundError)


def test_an_empty_table_cannot_complete_the_edit_schema():
    with pytest.raises(CannotLoadPlugin, match="cannot load the assembled edit schema") as e:
        plugin.edit_schema([])
    assert e.value.node_class is None and e.value.package is None


def test_a_construction_job_class_is_checked():
    """PLUGIN_SYSTEM §5: a `Construction_Job` subclass, complete, overriding
    none of the framework's members."""
    class Half(jobs.Construction_Job):
        @classmethod
        def title(cls, plural=False): return "halves" if plural else "half"

    class Overriding(Whole):
        def start(self, owner): pass

    refused(leaf("Odd", ["odd"], construction_job_class=object), "not a subclass of `Construction_Job`")
    refused(leaf("Partial", ["partial"], construction_job_class=Half),
            "Half does not implement `_run`, `failure_header`")
    refused(leaf("Framework", ["framework"], construction_job_class=Overriding),
            "Overriding overrides `start`, which is the framework's")
    plugin.TAT_node(leaf("Constructed", ["constructed"], construction_job_class=Whole))

    class Half_Check(jobs.Evaluation_Job):
        @classmethod
        def title(cls, plural=False): return "checks" if plural else "check"
        async def _start(self): pass

    class Reporting(Check):
        def _report(self, errors, product=None): pass

    refused(leaf("Odd_Check", ["odd_check"], evaluation_job_class=Whole), "not a subclass of `Evaluation_Job`")
    refused(leaf("Partial_Check", ["partial_check"], evaluation_job_class=Half_Check),
            "Half_Check does not implement `failure_header`, `failure_notification`")
    refused(leaf("Reporting_Check", ["reporting_check"], evaluation_job_class=Reporting),
            "Reporting overrides `_report`, which is the framework's")
    plugin.TAT_node(leaf("Checked", ["checked"], evaluation_job_class=Check))


def test_edit_takes_auto_construct_when_a_class_names_a_construction_job_class_inherited_or_not():
    """TOOL_SCHEMAS §1: `edit`'s `auto_construct` is there when a loaded
    class names a construction job class — one it inherits included — and
    absent otherwise."""
    plain = leaf("Plain", ["plain"])
    constructed = leaf("Constructed", ["constructed"], construction_job_class=Whole)
    inheriting = type("Inheriting", (constructed,), {"construct_schema": leaf_schema(["inheriting"]),
                                                       "__module__": __name__})
    for cls in (plain, constructed, inheriting):
        plugin.TAT_node(cls)
    assert "auto_construct" not in plugin.edit_schema([plain])["properties"]
    for classes in ([plain, constructed], [plain, inheriting]):
        assert plugin.edit_schema(classes)["properties"]["auto_construct"] is plugin.AUTO_CONSTRUCT_PROPERTY


def test_a_package_declares_the_theories_the_forests_theories_import(monkeypatch):
    """PLUGIN_SYSTEM §1: `TAT_import(<session>.<short name>)` at import,
    registered as a compile hook is and returned by `load` for the listed
    packages; a name outside the shape is refused."""
    monkeypatch.setattr(plugin, "imports", [])
    plugin.TAT_import("Minilang_AoA.Minilang_AoA")
    assert plugin.imports == [(__name__, "Minilang_AoA.Minilang_AoA")]
    for bad in ("Minilang_AoA", "S..A", 'S."A"', ""):
        with pytest.raises(CannotLoadPlugin, match="is not a theory name of the shape"):
            plugin.TAT_import(bad)


def a_skill(directory, name, frontmatter=None, body="The body.\n"):
    """A skill's directory `directory/name` holding `SKILL.md`, with
    `frontmatter` or one naming it and describing it."""
    (directory / name).mkdir(parents=True)
    if frontmatter is None:
        frontmatter = f"name: {name}\ndescription: What {name} is for.\n"
    (directory / name / "SKILL.md").write_text(f"---\n{frontmatter}---\n{body}")
    return directory / name


def test_guidance_is_registered_at_import_and_selected_by_load(tmp_path, monkeypatch):
    """PLUGIN_SYSTEM §1: `TAT_instructions` and `TAT_skill` at import, each
    entry with its module; `load` selects the framework's own first, a
    submodule's included, then the listed packages', each text and theory
    once at its first registration, and sweeps what a failed import left."""
    def module(*lines):
        return "from isabelle_theory_agent import plugin\n" + "".join(line + "\n" for line in lines)
    skills = tmp_path / "skills"
    for name in ("fw", "alpha", "gamma", "half"):
        a_skill(skills, name)
    framework = tmp_path / "tat_framework_guidance"
    framework.mkdir()
    (framework / "__init__.py").write_text(module("plugin.TAT_instructions('F1')", "from . import sub"))
    (framework / "sub.py").write_text(module("plugin.TAT_instructions('F2')", "plugin.TAT_skill('skills/fw')"))
    pkg = tmp_path / "guided_tat_pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text(module(
        "plugin.TAT_instructions('A')", "from . import more", "ALPHA = plugin.TAT_skill('skills/alpha')"))
    (pkg / "more.py").write_text(module("plugin.TAT_instructions('B')", "plugin.TAT_import('S.T')"))
    (tmp_path / "other_guided_pkg.py").write_text(module(
        "plugin.TAT_instructions('C')", "plugin.TAT_instructions('A')",
        "plugin.TAT_import('S.T')", "plugin.TAT_import('S.T')", "plugin.TAT_skill('skills/gamma')"))
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.chdir(tmp_path)                                     # a relative directory, kept absolute
    for name in ("tat_framework_guidance", "tat_framework_guidance.sub", "guided_tat_pkg",
                 "guided_tat_pkg.more", "other_guided_pkg", "halfguided_pkg"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setattr(plugin, "imports", [])
    monkeypatch.setattr(plugin, "FRAMEWORK_GUIDANCE_MODULES", ("tat_framework_guidance",))
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [Sec])
    fw, alpha, gamma, half_skill = (skills / name for name in ("fw", "alpha", "gamma", "half"))

    importlib.import_module("other_guided_pkg")                     # registered before the framework's
    loaded = plugin.load(["guided_tat_pkg"])
    assert loaded.guidance == plugin.Guidance(("F1", "F2", "A", "B"), {"fw": fw, "alpha": alpha})
    assert loaded.imports == ("S.T",) and sys.modules["guided_tat_pkg"].ALPHA == "alpha"
    other = plugin.load(["other_guided_pkg"])
    assert other.guidance == plugin.Guidance(("F1", "F2", "C", "A"), {"fw": fw, "gamma": gamma})
    assert other.imports == ("S.T",)                                # declared by a later module too
    both = plugin.load(["guided_tat_pkg", "other_guided_pkg"])
    assert both.guidance == plugin.Guidance(("F1", "F2", "C", "A", "B"), {"fw": fw, "gamma": gamma, "alpha": alpha})
    assert list(both.guidance.skills) == ["fw", "gamma", "alpha"] and both.imports == ("S.T",)
    assert plugin.load([]).guidance == plugin.Guidance(("F1", "F2"), {"fw": fw})
    assert [text for _, text, _ in plugin.instructions] == ["C", "A", "F1", "F2", "A", "B"]   # each registration

    half = tmp_path / "halfguided_pkg.py"
    half.write_text(module("plugin.TAT_instructions('H')", "plugin.TAT_skill('skills/half')",
                           "plugin.TAT_import('S.U')", "raise RuntimeError('broken')"))
    with pytest.raises(CannotLoadPlugin):
        plugin.load(["halfguided_pkg"])
    half.write_text(module("plugin.TAT_instructions('H')", "plugin.TAT_skill('skills/half')",
                           "# mended"))                             # another size: no stale bytecode
    mended = plugin.load(["halfguided_pkg"])
    assert mended.guidance == plugin.Guidance(("F1", "F2", "H"), {"fw": fw, "half": half_skill})
    assert mended.imports == () and [text for _, text, _ in plugin.instructions].count("H") == 1


def test_a_registration_of_guidance_is_checked(tmp_path):
    """PLUGIN_SYSTEM §5: each refusal of `TAT_instructions` and `TAT_skill`
    is a `CannotLoadPlugin` naming the module, and registers nothing; what
    both clients' own tools accept passes."""
    def refused(call, argument, reason):
        with pytest.raises(CannotLoadPlugin, match=reason) as e:
            call(argument)
        assert e.value.package == __name__
    for text in (None, 3, "", " \n\t"):
        refused(plugin.TAT_instructions, text, "instructions are a string with something other than white space")
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "a-file").write_text("")
    (skills / "empty").mkdir()
    refused(plugin.TAT_skill, skills / "absent", "is not a directory")
    refused(plugin.TAT_skill, skills / "a-file", "is not a directory")
    refused(plugin.TAT_skill, skills / "empty", "holds no file SKILL.md")
    (skills / "latin").mkdir()
    (skills / "latin" / "SKILL.md").write_bytes(b"---\nname: latin\ndescription: caf\xe9\n---\n")
    refused(plugin.TAT_skill, skills / "latin", "is not UTF-8")
    (skills / "marked").mkdir()
    (skills / "marked" / "SKILL.md").write_bytes("﻿---\nname: marked\ndescription: d\n---\n".encode())
    refused(plugin.TAT_skill, skills / "marked", "does not open with a frontmatter block")
    unopened = a_skill(skills, "unopened")
    (unopened / "SKILL.md").write_text("A body alone.\n")
    refused(plugin.TAT_skill, unopened, "does not open with a frontmatter block")
    unclosed = a_skill(skills, "unclosed")
    (unclosed / "SKILL.md").write_text("---\nname: unclosed\ndescription: d\n")
    refused(plugin.TAT_skill, unclosed, "does not open with a frontmatter block")
    for name, frontmatter, reason in (
            ("unparsed", "name: [unparsed\n", "does not parse"),
            ("dashed", "name: dashed\ndescription: A --- B\n", "holds `---` inside it, where Claude Code ends"),
            ("quoted-dashed", 'name: quoted-dashed\ndescription: "A --- B"\n', "holds `---` inside it"),
            ("spaced", "name: spaced\n--- \ndescription: d\n", "holds `---` inside it"),
            ("listed", "- name\n- description\n", "is not a mapping"),
            ("nameless", "description: d\n", "gives no `name` equal to the directory's, `nameless`"),
            ("misnamed", "name: other\ndescription: d\n", "gives no `name` equal to the directory's"),
            ("undescribed", "name: undescribed\n", "gives no `description`"),
            ("empty-described", "name: empty-described\ndescription: ''\n", "gives no `description`"),
            ("blank-described", "name: blank-described\ndescription: '  '\n", "gives no `description`"),
            ("aliased", "name: aliased\ndescription: *x\n", "does not parse"),
            ("commented", "name: commented\ndescription: #x\n", "gives no `description`"),
            ("escaped", 'name: escaped\ndescription: "a \\< b"\n', "does not parse"),
            ("typed", "name: typed\ndescription: x :: 'a\n", "does not parse"),
            ("Upper", "name: Upper\ndescription: d\n", "is not lowercase letters and digits"),
            ("under_score", "name: under_score\ndescription: d\n", "is not lowercase letters and digits"),
            ("double--dash", "name: double--dash\ndescription: d\n", "is not lowercase letters and digits"),
            ("-led", "name: -led\ndescription: d\n", "is not lowercase letters and digits"),
            ("a" * 65, f"name: {'a' * 65}\ndescription: d\n", "is not lowercase letters and digits")):
        refused(plugin.TAT_skill, a_skill(skills, name, frontmatter), reason)
    assert plugin.instructions == [] and plugin.skills == []

    accepted = {"quoted": "name: 'quoted'\ndescription: d\n",
                "folded": "name: folded\ndescription: >\n  folded\n  text\n",
                "next-line": "name: next-line\ndescription:\n  on the next line\n",
                "typed-quoted": "name: typed-quoted\ndescription: \"x :: 'a\"\n",
                "a" * 64: f"name: {'a' * 64}\ndescription: d\n"}
    for name, frontmatter in accepted.items():
        assert plugin.TAT_skill(a_skill(skills, name, frontmatter)) == name
    crlf = skills / "crlf"
    crlf.mkdir()
    (crlf / "SKILL.md").write_bytes(b"---\r\nname: crlf\r\ndescription: d\r\n---\r\nThe body.\r\n")
    assert plugin.TAT_skill(crlf) == "crlf"
    assert plugin.TAT_skill(a_skill(skills, "ruled", body="Before.\n---\nAfter a rule.\n")) == "ruled"
    refused(plugin.TAT_skill, crlf, "a skill named `crlf` is registered already, by " + __name__)
    elsewhere = {"__name__": "another_tat_module", "plugin": plugin, "directory": a_skill(tmp_path, "crlf")}
    with pytest.raises(CannotLoadPlugin, match="registered already, by " + __name__) as e:
        exec("plugin.TAT_skill(directory)", elsewhere)
    assert e.value.package == "another_tat_module"
    assert [name for _, name, _, _ in plugin.skills] == [*accepted, "crlf", "ruled"]


def test_json_null_is_an_arm_of_an_any_of_and_nothing_else():
    """PLUGIN_SYSTEM §5, MODULE_STRUCTURE §4.4: `{"type": "null"}` is admitted
    as an arm of a construct schema's `anyOf`, paired with `None` in the
    union, and nowhere else — not a bare property, not through a `$defs`
    entry, not a bare annotation, not in a tool schema; `check_call` reads
    the arm, its phrase `null` (RENDER_BASELINES §2)."""
    class Nullable(TypedDict):
        v: str | None
    nullable = {"v": {"anyOf": [{"type": "string"}, {"type": "null", "description": "none at all"}]}}
    cls = plugin.TAT_node(declaring("N1", nullable, Nullable, required=["v"]))
    schema = cls.construct_schema
    assert schema is not None
    for value in (None, "x"):
        plugin.check_call(schema, "n1", {"kind": "n1", "v": value}, construct=True)
    with pytest.raises(InvalidField) as e:
        plugin.check_call(schema, "n1", {"kind": "n1", "v": 1}, construct=True)
    assert (e.value.field, e.value.reason) == ("v", "must be a string or null")
    with pytest.raises(InvalidField) as e:
        plugin.check_call(schema, "n1", {"kind": "n1", "v": False}, construct=True)
    assert e.value.reason == "must be a string or null"

    class Plain(TypedDict):
        v: str
    refused(declaring("N2", nullable, Plain, required=["v"]), "an `anyOf` against <class 'str'>")
    class Int_Or_None(TypedDict):
        v: int | None
    refused(declaring("N3", nullable, Int_Or_None, required=["v"]),
            r"the `anyOf`'s JSON types \['null', 'string'\] against the union's \['null', 'number'\]")
    class Bare(TypedDict):
        v: None
    refused(declaring("N4", nullable, Bare, required=["v"]), "outside the argument schema grammar")
    refused(declaring("N5", {"v": {"type": "null"}}, Plain, required=["v"]),
            "construct_schema.v: not of one JSON type of the construct schema grammar")
    refused(declaring("N6", {"v": {"anyOf": [{"type": "string"}, {"$ref": "#/$defs/Nil"}]}}, Nullable,
                      required=["v"], defs={"Nil": {"type": "null"}}),
            r"\$defs\.Nil: not of one JSON type of the construct schema grammar")
    refused(declaring("N7", {"v": {"anyOf": [{"type": "string"}, {"type": "null", "enum": [None]}]}}, Nullable,
                      required=["v"]),
            r"construct_schema\.v<1>: \['enum'\] is outside the construct schema grammar")      # a keyword on the null arm
    refused(declaring("N8", {"v": {"anyOf": [{"type": "string"}, {"type": "null"}, {"type": "null"}]}}, Nullable,
                      required=["v"]), "2 `anyOf` arms of JSON type null against 1 of the union's")
    with pytest.raises(TAT_InternalError, match="not of one JSON type of the tool schema grammar"):
        plugin.validate_call_schema({"type": "object", "properties": {"v": {"type": "null"}}, "required": [],
                                     "additionalProperties": False}, "t")


def test_a_literal_is_an_arm_beside_arms_of_other_json_types():
    """PLUGIN_SYSTEM §5, MODULE_STRUCTURE §4.4: a string `enum` arm, paired
    with a `Literal`, beside an array arm; a value of no arm's JSON type
    and a string outside the `enum` are both told every arm, the `enum`'s
    by its values (RENDER_BASELINES §2)."""
    class Where(TypedDict):
        where: list[str] | Literal["inherit from family"]
    where = {"where": {"anyOf": [{"type": "array", "items": {"type": "string"}},
                                 {"type": "string", "enum": ["inherit from family"]}]}}
    cls = plugin.TAT_node(declaring("W1", where, Where, required=["where"]))
    schema = cls.construct_schema
    assert schema is not None
    for value in ([], ["x"], "inherit from family"):
        plugin.check_call(schema, "w1", {"kind": "w1", "where": value}, construct=True)
    for value in ("inherit", 3, "[1"):
        with pytest.raises(InvalidField) as e:
            plugin.check_call(schema, "w1", {"kind": "w1", "where": value}, construct=True)
        assert (e.value.field, e.value.reason) == ("where", "must be a list or `inherit from family`")
    assert str(e.value) == "The field `where` must be a list or `inherit from family`."
    with pytest.raises(MissingField):                       # null: not written (MODULE_STRUCTURE §4.4)
        plugin.check_call(schema, "w1", {"kind": "w1", "where": None}, construct=True)
    two = {"where": {"anyOf": [{"type": "array", "items": {"type": "string"}},
                               {"type": "string", "enum": ["a", "b"]}]}}
    class Two(TypedDict):
        where: list[str] | Literal["a", "b"]
    cls = plugin.TAT_node(declaring("W2", two, Two, required=["where"]))
    assert cls.construct_schema is not None
    with pytest.raises(InvalidField) as e:
        plugin.check_call(cls.construct_schema, "w2", {"kind": "w2", "where": "c"}, construct=True)
    assert e.value.reason == "must be a list or one of `a`, `b`"
    class Other(TypedDict):
        where: list[str] | Literal["other"]
    refused(declaring("W3", where, Other, required=["where"]),
            r"an `enum` of \['inherit from family'\] against typing.Literal\['other'\]")


# --- lenient reading (MODULE_STRUCTURE §4.4; ai-artifacts/LENIENT_PARSING_FABLE_DECISION.md) ---

LENIENT = call_schema({
    "flag": {"type": "boolean"}, "count": {"type": "integer"}, "ratio": {"type": "number"},
    "text": {"type": "string"}, "names": {"type": "array", "items": {"type": "string"}},
    "at": call_schema({"row": {"type": "integer"}, "use": {"type": "boolean", "default": False}},
                      required=["row", "use"]),
    "mode": {"type": "boolean", "default": True},
}, required=["mode"])


def read(arguments, schema=LENIENT, **options):
    recovered = {}
    return plugin.check_call(schema, "t", arguments, recovered=recovered, **options), recovered


def test_a_default_stands_on_a_required_property_and_is_checked_at_load():
    """PLUGIN_SYSTEM §5: `default` on a required property, beside `type`,
    `anyOf` or `$ref`, in a construct schema and a tool schema; nowhere
    else; written in full as the property accepts it; never on a field
    that tells object arms apart."""
    plugin.validate_call_schema(LENIENT, "t")
    ok = {"flag": {"type": "boolean", "default": False},
          "where": {"anyOf": [{"type": "array", "items": {"type": "string"}},
                              {"type": "string", "enum": ["all"]}], "default": []},
          "statement": {"$ref": "#/$defs/Statement", "default": {"text": "x"}}}
    class Typed(TypedDict):
        flag: bool
        where: list[str] | Literal["all"]
        statement: Thm_Statement
    plugin.TAT_node(declaring("L1", ok, Typed, required=["flag", "where", "statement"], defs=STATEMENT))
    for i, (fields, required, match) in enumerate([
            ({"flag": {"type": "boolean", "default": False}}, [], "only on a required property"),
            ({"names": {"type": "array", "items": {"type": "string", "default": "x"}}}, ["names"], "outside"),
            ({"flag": {"type": "boolean", "default": "true"}}, ["flag"], "not written in full"),
            ({"flag": {"type": "boolean", "default": 1}}, ["flag"], "`default` of `flag` is refused"),
            ({"flag": {"type": "string", "enum": ["a"], "default": "b"}}, ["flag"], "`default` of `flag` is refused"),
            ({"names": {"type": "array", "minItems": 1, "items": {"type": "string"}, "default": []}}, ["names"],
             "`default` of `names` is refused")]):
        td = TypedDict("Td", {f: (bool if "flag" in fields else Annotated[list[str], NON_EMPTY]
                                  if "minItems" in fields["names"] else list[str]) for f in fields})
        if "enum" in fields.get("flag", {}):
            td = TypedDict("Td", {"flag": Literal["a"]})
        refused(declaring(f"L{i + 2}", fields, td, required=required), match)
    refused(leaf("L9", ["l9"], argument_schema=Sec_RawAST,
                 construct_schema={**leaf_schema(["l9"]), "default": {}}), "outside")
    with pytest.raises(TAT_InternalError, match="only on a required property"):
        plugin.validate_call_schema(call_schema({"x": {"type": "string", "default": "y"}}), "t")
    class Arm_A(TypedDict):
        tag: Literal["a"]
        x: str
    class Arm_B(TypedDict):
        tag: Literal["b"]
        y: str
    class Union_Of(TypedDict):
        u: Arm_A | Arm_B
    arms = {"u": {"anyOf": [call_schema({"tag": {"type": "string", "enum": ["a"], "default": "a"},
                                         "x": {"type": "string"}}, required=["tag", "x"]),
                            call_schema({"tag": {"type": "string", "enum": ["b"]}, "y": {"type": "string"}},
                                        required=["tag", "y"])]}}
    refused(declaring("L10", arms, Union_Of, required=["u"]), "tells the arms apart and carries a `default`")
    class Arm_C(TypedDict):
        x: str
        y: str
    class Arm_D(TypedDict):
        y: str
    class By_Fields(TypedDict):
        u: Arm_C | Arm_D
    by_fields = {"u": {"anyOf": [call_schema({"x": {"type": "string", "default": "x"}, "y": {"type": "string"}},
                                             required=["x", "y"]),
                                 call_schema({"y": {"type": "string"}}, required=["y"])]}}
    refused(declaring("L11", by_fields, By_Fields, required=["u"]),
            "told apart by their fields only through a field with a `default`")
    class Some(TypedDict):
        u: str | list[str]
    on_arm = {"u": {"anyOf": [{"type": "string", "default": "x"}, {"type": "array", "items": {"type": "string"}}]}}
    refused(declaring("L12", on_arm, Some, required=["u"]), "outside")
    class Holder(TypedDict):
        s: Thm_Statement
    on_entry = {key: {**entry, "default": {"text": "x"}} for key, entry in STATEMENT.items()}
    refused(declaring("L13", {"s": {"$ref": "#/$defs/Statement"}}, Holder, required=["s"], defs=on_entry),
            "outside")


def test_the_check_reads_what_it_refuses_as_written():
    """MODULE_STRUCTURE §4.4: a value accepted as written is read as
    written; a missing required field takes its default; null where no
    null is admitted is not written; a string no arm takes as a string is
    read as JSON where an arm takes what it holds — each recovery
    recorded by its path."""
    assert read({"flag": True, "mode": False}) == ({"flag": True, "mode": False}, {})
    assert read({}) == ({"mode": True}, {"mode": "default"})
    assert read({"mode": None}) == ({"mode": True}, {"mode": "default"})
    assert read({"flag": None}) == ({"mode": True}, {"flag": "null", "mode": "default"})
    assert read({"flag": " true ", "count": "3", "ratio": "1.5", "at": '{"row": "2"}'}) == (
        {"flag": True, "count": 3, "ratio": 1.5, "at": {"row": 2, "use": False}, "mode": True},
        {"flag": "string", "count": "string", "ratio": "string", "at": "string", "at.row": "string",
         "at.use": "default", "mode": "default"})
    assert read({"names": '["a", "[1]"]', "text": "[]"})[0] == {"names": ["a", "[1]"], "text": "[]", "mode": True}
    assert read({"text": "true"})[0]["text"] == "true"                  # a string property takes any string
    for arguments, field, reason in [
            ({"count": "3.0"}, "count", "must be an integer"),
            ({"count": "1e3"}, "count", "must be an integer"),
            ({"count": str(2**63)}, "count", "must be a 64-bit integer"),
            ({"flag": "True"}, "flag", "must be a boolean"),
            ({"flag": "yes"}, "flag", "must be a boolean"),
            ({"ratio": "NaN"}, "ratio", "must be a number"),
            ({"ratio": "Infinity"}, "ratio", "must be a number"),
            ({"names": "null"}, "names", "must be a list"),
            ({"names": json.dumps(json.dumps(["a"]))}, "names", "must be a list"),    # a JSON string literal
            ({"names": [None]}, "names[0]", "must be a string"),
            ({"names": '["a", 1]'}, "names[1]", "must be a string"),
            ({"names": '["a\\u0006b"]'}, "names[0]", "cannot hold Isabelle's internal markup (U+0005 or U+0006)"),
            ({"names": "[" * 101 + "]" * 101}, "names", "must be a list"),
            ({"names": "[" * 100000}, "names", "must be a list")]:
        with pytest.raises(InvalidField) as e:
            read(arguments)
        assert (e.value.field, e.value.reason) == (field, reason), arguments
    assert read({"names": '["a\\ud800"]'})[0]["names"] == ["a\ufffd"]          # repaired as any string
    with pytest.raises(UnexpectedField):
        read({"other": None})
    with pytest.raises(MissingField):
        read({"at": {"row": None}})
    arguments = {"flag": "true", "at": {"row": 1}}
    first, _ = read(arguments)
    assert arguments == {"flag": "true", "at": {"row": 1}}                     # the input untouched
    assert read(first) == (first, {})                                          # reading twice is reading once
    defaulted = call_schema({"names": {"type": "array", "items": {"type": "string"}, "default": []}},
                            required=["names"])
    a, b = read({}, defaulted)[0], read({}, defaulted)[0]
    assert a == b == {"names": []} and a["names"] is not b["names"]


def test_a_union_reads_nulls_before_its_arm_is_chosen_and_counts_no_default_as_lacking():
    """MODULE_STRUCTURE §4.4: in a union of objects a null field neither
    chooses nor excludes an arm; a required field with a default is not
    lacking; null stays where an arm admits it."""
    class Long(TypedDict):
        name: str
        size: int
    class Short(TypedDict):
        label: str
        flag: bool
    class Holds(TypedDict):
        u: Long | Short
        v: str | None
    fields = {"u": {"anyOf": [call_schema({"name": {"type": "string"}, "size": {"type": "integer", "default": 1}},
                                          required=["name", "size"]),
                              call_schema({"label": {"type": "string"}, "flag": {"type": "boolean"}},
                                          required=["label", "flag"])]},
              "v": {"anyOf": [{"type": "string"}, {"type": "null"}]}}
    cls = plugin.TAT_node(declaring("U1", fields, Holds, required=["u", "v"]))
    schema = cls.construct_schema
    assert schema is not None
    recovered = {}
    assert plugin.check_call(schema, "u1", {"kind": "u1", "u": {"name": "n", "label": None, "flag": None}, "v": None},
                             construct=True, recovered=recovered) == {"kind": "u1", "u": {"name": "n", "size": 1},
                                                                       "v": None}
    assert recovered == {"u.label": "null", "u.flag": "null", "u.size": "default"}
    with pytest.raises(MissingField) as e:
        plugin.check_call(schema, "u1", {"kind": "u1", "u": {}, "v": "x"}, construct=True)
    assert (e.value.field, e.value.alternatives) == ("u.name", ["u.label"])


def test_the_agent_is_shown_no_default():
    """PLUGIN_SYSTEM §4: `as_shown` leaves out every `default`, `$defs`,
    arms and items included, keeps a property named `default`, and
    changes nothing of its input."""
    schema = call_schema({"default": {"type": "string", "default": "x"},
                          "u": {"anyOf": [{"$ref": "#/$defs/D"}, {"type": "null"}], "default": None},
                          "l": {"type": "array", "items": call_schema({"y": {"type": "integer", "default": 1}},
                                                                      required=["y"]), "default": []}},
                         required=["default", "u", "l"], **{"$defs": {"D": call_schema(
                             {"z": {"type": "boolean", "default": False}}, required=["z"])}})
    before = json.dumps(schema)
    shown = plugin.as_shown(schema)
    assert '"default": ' not in json.dumps(shown).replace('"default": {"type"', "")
    assert set(shown["properties"]) == {"default", "u", "l"} and json.dumps(schema) == before


def test_plugin_tools_are_selected_per_load_and_checked_by_mcp_name(monkeypatch):
    monkeypatch.setattr(M, "FRAMEWORK_NODE_CLASSES", [Sec])
    schema = {"type": "object", "properties": {}, "additionalProperties": False}

    @plugin.TAT_tool(name="one", description="One", schema=schema, when=lambda c: c.write_experience)
    @plugin.TAT_tool(name="two.test-1", description="Two", schema=schema)
    async def body(call):
        return "done"

    assert not plugin.load([]).tools
    assert [t.name for t in plugin.load([__name__]).tools] == ["two.test-1", "one"]
    off = plugin.Configuration(write_experience=False)
    assert [t.name for t in plugin.load([__name__], off).tools] == ["two.test-1"]
    plugin.TAT_tool(name="one", description="Again", schema=schema)(body)
    with pytest.raises(CannotLoadPlugin, match="one"):
        plugin.load([__name__])
    assert len(plugin.load([__name__], off).tools) == 2
    for name in ["not valid", *plugin.FRAMEWORK_TOOL_NAMES]:
        plugin.TAT_tool(name=name, description="Bad", schema=schema)(body)
        with pytest.raises(CannotLoadPlugin, match=name):
            plugin.load([__name__], off)
        plugin.tools.pop()


def test_only_edits_constructs_are_left_to_edit():
    def schema(argument):
        return {"type": "object", "properties": {argument: {"type": "array", "items": {"$ref": "#/$defs/Construct"}}},
                "additionalProperties": False}
    plugin.validate_call_schema(schema("constructs"), "edit")
    for tool, argument in [("lookup", "constructs"), ("edit", "entries")]:
        with pytest.raises(TAT_InternalError, match=rf"{tool}\.{argument}\[\]: not of one JSON type"):
            plugin.validate_call_schema(schema(argument), tool)
