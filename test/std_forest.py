"""A forest of the plugin `Isabelle_Std`'s classes against the fake state
slot table (not a pytest module): the kind table of the fake framework
classes and every class the plugin registers, and the nine helpers the
plugin's test modules share — `insert`, `forest`, `inv`, `refused`,
`field_check`, `reloaded`, `remove_row`,
`assert_a_missing_row_is_refused_at_start`, `assert_goal_hashes_stored`;
`CLEAN`, the callbacks of a case's bystanders, `HASH`, a goal's hash as
they answer it, and `A_HASH`, equal to any.  A new class of the
plugin adds its kinds here."""

import re

import pytest

import test_model as tm
import test_session_theory as ts
from invariants import assert_invariants, assert_store_mirrors
from isabelle_theory_agent import edit
from isabelle_theory_agent.exceptions import InvalidField, TAT_StartupError
from isabelle_theory_agent.std import (
    concept, concept_context, concept_instance, datatype, define, inductive, lift_definition, lifting_context, quotient_type, record,
    section, text, theorem, typedef)
from isabelle_theory_agent.store import Forest_Store
from test_model import locked, run
from test_session_theory import Forest_Under_Test, session, theory

KINDS = {**ts.KINDS,
         **{kind: theorem.Theorem for kind in theorem.KINDS},
         **{kind: datatype.Datatype for kind in datatype.KINDS},
         **{kind: record.Record for kind in record.KINDS},
         **{kind: define.Define for kind in define.KINDS},
         **{kind: typedef.Typedef for kind in typedef.KINDS},
         **{kind: lift_definition.LiftDefinition for kind in lift_definition.KINDS},
         **{kind: lifting_context.LiftingContext for kind in lifting_context.KINDS},
         **{kind: inductive.Inductive for kind in inductive.KINDS},
         **{kind: quotient_type.QuotientType for kind in quotient_type.KINDS},
         **{kind: section.Section for kind in section.KINDS},
         **{kind: text.Text for kind in text.KINDS},
         **{kind: concept.Concept for kind in concept.KINDS},
         **{kind: concept_context.ConceptContext for kind in concept_context.KINDS},
         **{kind: concept_instance.ConceptInstance for kind in concept_instance.KINDS},
         **{kind: concept_instance.ConceptFamily for kind in concept_instance.FAMILY_KINDS}}

# A goal's hash as the ML side answers it (COMMON.md §3): the hex of 64 bits
HASH = "0123456789abcdef"


class _A_Hash:
    """Equal to any goal's hash: what an Isabelle-backed case compares an
    answer's hash with."""
    def __eq__(self, other):
        return isinstance(other, str) and re.fullmatch(r"[0-9a-f]{16}", other) is not None

    def __repr__(self):
        return "A_HASH"


A_HASH = _A_Hash()

# What `stand_ins.callbacks` is given for the nodes a case is not about: each answers clean, with nothing to record
CLEAN = {"TAT.Theorem.evaluate": lambda args: [[], [HASH, [[None, None, None, []], None]]],
         "TAT.LiftDefinition.evaluate": lambda args: [[], [HASH, [False, None]]],
         "TAT.Lifting_Closing.close": lambda args: []}


def insert(f, parent, index, raws):
    return run(locked(f, edit.insert(parent, index, raws)))


def forest(*constructs, store=None, kinds=KINDS):
    """session_Arith > theory_X > the constructs; the forest and the theory."""
    f = Forest_Under_Test(store=store, kinds=kinds)
    (s,) = insert(f, f, 0, [session("Arith", theory("X") | {"children": list(constructs)})])
    return f, s.sub_nodes[0]


def inv(f):
    assert_invariants(f, tm.TABLE)
    assert_store_mirrors(f, shape=ts.shape)


def refused(f, parent, raws, cls):
    with pytest.raises(cls) as e:
        insert(f, parent, 0, raws)
    return e.value


def field_check(f, parent, raws) -> InvalidField | None:
    """The field check (PLUGIN_SYSTEM §2) of the one construct in `raws`,
    inserted at the front of `parent` — which the edit accepts — and
    deleted after: the `InvalidField` its `check_fields` raises, or None."""
    (node,) = insert(f, parent, 0, raws)
    try:
        node.check_fields()
    except InvalidField as e:
        return e
    finally:
        run(locked(f, edit.delete(node)))
    return None


def reloaded(path, *constructs, kinds=KINDS) -> tuple[list, list]:
    """The constructs inserted under `forest()`'s theory, stored at `path`,
    and the store reopened: the nodes inserted and the nodes loaded, in
    order."""
    f, x = forest(*constructs, store=Forest_Store(path, ts.stand_ins.log()), kinds=kinds)
    with f.store.transaction():
        for n in x.sub_nodes:
            f._store_node(n)
    f.store.close()
    f2 = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=kinds)
    f2.store.close()
    return x.sub_nodes, f2.sub_nodes[0].sub_nodes[0].sub_nodes


def remove_row(path, identity, field):
    """The node's row `field` removed from the store at `path`, as a store
    written before the field holds it: its value."""
    store = Forest_Store(path, ts.stand_ins.log())
    rows = store.fields(identity)
    with store.transaction():
        store.delete_node(identity)
        for name, value in rows.items():
            if name != field:
                store.put(identity, name, value)
    store.close()
    return rows[field]


def assert_a_missing_row_is_refused_at_start(path, identity, fields, kinds=KINDS):
    """A class's rows are read with `get`: the store at `path` reopened with
    one of the node's `fields` missing is refused at start with
    `TAT_StartupError` naming the row, each field in turn, the row put back
    after each."""
    for field in fields:
        value = remove_row(path, identity, field)
        with pytest.raises(TAT_StartupError, match=field):
            Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=kinds)
        store = Forest_Store(path, ts.stand_ins.log())
        with store.transaction():
            store.put(identity, field, value)
        store.close()


def assert_goal_hashes_stored(path, construct, hashes, kinds=KINDS):
    """COMMON.md §3: the one construct inserted under `forest()`'s theory,
    stored at `path` with `hashes` as its `goal_hashes`, loads with them;
    stored without the row, as before the field, it loads with None."""
    f, x = forest(construct, store=Forest_Store(path, ts.stand_ins.log()), kinds=kinds)
    (node,) = x.sub_nodes
    node.goal_hashes = tuple(hashes)
    with f.store.transaction():
        f._store_node(node)
    f.store.close()

    def loaded():
        f2 = Forest_Under_Test(store=Forest_Store(path, ts.stand_ins.log()), kinds=kinds)
        f2.store.close()
        return f2.sub_nodes[0].sub_nodes[0].sub_nodes[0]
    assert loaded().goal_hashes == tuple(hashes)
    remove_row(path, node.identity, "goal_hashes")
    assert loaded().goal_hashes is None
