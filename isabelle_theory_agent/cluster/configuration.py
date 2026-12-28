"""A cluster's configuration file (CLUSTER.md): `read` finds the one that
`TAT_CLUSTER` names, reads it as YAML 1.2, and has it checked by the settings
type of the driver it selects."""

from __future__ import annotations

import importlib
import re
from collections.abc import Hashable, Iterable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

import yaml
from Isabelle_RPC_Host.paths import resolve_isabelle_var
from pydantic import BaseModel, ConfigDict, ValidationError

from ..exceptions import TAT_StartupError
from .cluster_driver import Cluster_Driver, selectable
from .job_driver import cannot_use
from .local import Local_Driver
from .settings import Cluster_Settings

FILE = "TAT_cluster.yaml"               # in `$ISABELLE_HOME_USER/etc`: the file when `TAT_CLUSTER` is unset
NONE = "none"                           # the value of `TAT_CLUSTER` that names no file


class Cluster(NamedTuple):
    """A conversation's cluster."""
    driver: type[Cluster_Driver[Any]]
    settings: Cluster_Settings
    file: Path | None                   # None: no configuration

    def line(self) -> str:
        """What the user is told of it at the start."""
        if self.file is None:
            return "No cluster configured"
        return f"Cluster: {', '.join(filter(None, [self.driver.cluster, self.driver.summary(self.settings)]))} ({self.file})"


class Core_Schema_Loader(yaml.SafeLoader):
    """YAML 1.2's core schema, where PyYAML reads YAML 1.1: `yes`, `010` and
    `24:00:00` are a text, ten and a text.  A key given twice is refused."""
    yaml_implicit_resolvers: Mapping[str, Any] = {}

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        mapping = super().construct_mapping(node, deep)
        given = set[Hashable]()
        for key_node, _ in node.value:
            key = self.construct_object(key_node)
            if key in given:
                raise yaml.constructor.ConstructorError(None, None, f"found duplicate key {key}", key_node.start_mark)
            given.add(key)
        return mapping


def _integer(loader: Core_Schema_Loader, node: yaml.ScalarNode) -> int:
    return int(loader.construct_scalar(node))


for tag, form, first in (
        ("null", r"~|null|Null|NULL|", ["~", "n", "N", ""]),
        ("bool", r"true|True|TRUE|false|False|FALSE", list("tTfF")),
        ("int", r"[-+]?[0-9]+", list("-+0123456789")),
        ("float", r"[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?|[-+]?\.(inf|Inf|INF)|\.(nan|NaN|NAN)",
         list("-+0123456789."))):
    Core_Schema_Loader.add_implicit_resolver(f"tag:yaml.org,2002:{tag}", re.compile(f"^(?:{form})$"), first)
Core_Schema_Loader.add_constructor("tag:yaml.org,2002:int", _integer)


class _Selection(BaseModel):
    """What selects the driver; the rest is the driver's settings."""
    model_config = ConfigDict(strict=True, extra="ignore")
    cluster: str
    module: str | None = None


def _reasons(refusal: ValidationError) -> Iterable[str]:
    for error in refusal.errors():
        location = ".".join(map(str, error["loc"])) or "the top level"
        match error["type"]:
            case "extra_forbidden":
                yield f"unknown key {location}"
            case "missing":
                yield f"missing key {location}"
            case "model_type":
                yield f"{location}: Input should be a mapping"
            case _:
                yield f"{location}: {error['msg']}"


def _cannot_read(path: Path, *reasons: str) -> TAT_StartupError:
    return TAT_StartupError(f"TAT cannot read the cluster configuration {path}: {'; '.join(reasons)}")


def _tree(path: Path) -> Any:
    """What the file holds, as YAML reads it."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise TAT_StartupError(f"TAT_CLUSTER names {path}, which does not exist") from None
    except OSError as e:
        raise _cannot_read(path, str(e.strerror)) from e
    except UnicodeDecodeError as e:
        raise _cannot_read(path, str(e)) from e

    def invalid(line: int, column: int, message: str | None) -> TAT_StartupError:
        return _cannot_read(path, f"invalid YAML at line {line}, column {column}: {message}")
    try:
        return yaml.load(text, Core_Schema_Loader)
    except yaml.reader.ReaderError as e:        # a character that YAML does not allow
        before = text[:e.position].split("\n")
        raise invalid(len(before), len(before[-1]) + 1, e.reason) from e
    except yaml.MarkedYAMLError as e:
        mark = e.problem_mark
        assert mark is not None
        raise invalid(mark.line + 1, mark.column + 1, e.problem) from e


def read(named: str | None) -> Cluster:
    """The cluster of the file that `named`, the value of `TAT_CLUSTER`,
    names; the cluster `local` with its defaults when there is none.  A
    `TAT_StartupError` refuses a file that is not there or not right."""
    if named is None:
        home = resolve_isabelle_var("ISABELLE_HOME_USER")
        path = Path(home, "etc", FILE)
        if not home or not path.exists():
            named = NONE
    else:
        path = Path(named).absolute()
    if named == NONE:
        return Cluster(Local_Driver, Local_Driver.settings_type(), None)
    tree = _tree(path)
    if tree is None:                    # an empty file
        tree = {}
    try:
        selection = _Selection.model_validate(tree)
        if selection.module is not None:
            try:
                importlib.import_module(selection.module)
            except Exception as e:
                raise cannot_use(selection.cluster, f"cannot load {selection.module}: {e}") from e
        driver = selectable.get(selection.cluster)
        if driver is None:
            raise _cannot_read(path, f"unknown cluster type {selection.cluster} (known: {', '.join(sorted(selectable))})")
        settings = driver.settings_type.model_validate(
            {key: value for key, value in tree.items() if key not in _Selection.model_fields})
    except ValidationError as refusal:
        raise _cannot_read(path, *_reasons(refusal)) from refusal
    return Cluster(driver, settings, path)
