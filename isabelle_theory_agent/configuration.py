"""TAT's configuration (docs/CONFIGURATION.md): its parameters are Isabelle
environment variables named `TAT_…`, which the Isabelle side sends at the
start as `(name, value)` pairs, every `TAT_` variable of its environment;
`read` turns them into a `Configuration`, or refuses the start.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from .exceptions import TAT_StartupError, series


class Bad_Value(Exception):
    """A parser's refusal of a value: its sentence (docs/CONFIGURATION.md)."""


def _positive_integer(variable: str, text: str) -> int:
    digits = text.lstrip("0")
    if digits.isascii() and digits.isdecimal():
        try:
            return int(digits)
        except ValueError:  # Python's limit on decimal digits
            pass
    raise Bad_Value(f"TAT requires {variable} to be a positive integer, but it is {text}")


def _boolean(variable: str, text: str) -> bool:
    if text not in ("true", "false"):
        raise Bad_Value(f"TAT requires {variable} to be true or false, but it is {text}")
    return text == "true"


def _parameter(unset: Any, parse: Callable[[str, str], Any]) -> Any:
    """A parameter: its value when unset or empty, and its parser, from the
    variable's name and its text to the value."""
    return field(default=unset, metadata={"parse": parse})


@dataclass(frozen=True)
class Configuration:
    """The parameters, a plugin's included, each a field; its variable is
    `TAT_` and the field's name in upper case (`variable`)."""
    max_concurrent_construction_jobs: int | None = _parameter(None, _positive_integer)  # None: no bound
    read_experience: bool = _parameter(True, _boolean)
    write_experience: bool = _parameter(True, _boolean)


def variable(parameter: dataclasses.Field[Any]) -> str:
    """The environment variable that sets a parameter."""
    return "TAT_" + parameter.name.upper()


# The `TAT_` variables TAT sets for its own processes, which `read` passes over
PASSED_OVER = frozenset({
    "TAT_HOME",             # the component's home, its `etc/settings`'s
    "TAT_LAUNCH",           # how the user started TAT (MODULE_STRUCTURE §4.7)
    "TAT_WORKER_PLACE"})    # the place of a worker or of a watchdog (MODULE_STRUCTURE §4.7)


def _experience(configuration: Configuration) -> str | None:
    if not configuration.read_experience and configuration.write_experience:
        return ("TAT_READ_EXPERIENCE = false requires TAT_WRITE_EXPERIENCE = false: saving an experience"
                " shows the stored ones that overlap with it.")
    return None


# The checks over several parameters, run once every value has parsed:
# each a sentence refusing the configuration, or None
COMBINATIONS: tuple[Callable[[Configuration], str | None], ...] = (_experience,)


def read(environment: Iterable[tuple[str, str]]) -> Configuration:
    """The configuration the pairs set, an empty value counting as unset;
    or one `TAT_StartupError`, a line per fault — the unknown names, the
    bad values, then the combinations."""
    parameters = {variable(parameter): parameter for parameter in dataclasses.fields(Configuration)}
    unknown: list[str] = []
    lines: list[str] = []
    values: dict[str, Any] = {}
    for name, text in sorted(environment):
        if name in PASSED_OVER:
            continue
        parameter = parameters.get(name)
        if parameter is None:
            unknown.append(name)
        elif text != "":
            try:
                values[parameter.name] = parameter.metadata["parse"](name, text)
            except Bad_Value as refusal:
                lines.append(str(refusal))
    configuration = Configuration(**values)
    if not lines:
        lines = [line for check in COMBINATIONS if (line := check(configuration)) is not None]
    if unknown:
        noun = "environment variables" if len(unknown) > 1 else "environment variable"
        lines.insert(0, f"TAT does not know the {noun} {series(unknown, 'and')}.")
    if lines:
        raise TAT_StartupError("\n".join(lines))
    return configuration
