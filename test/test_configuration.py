"""TAT's configuration (CONFIGURATION.md): its parameters against the
document and TAT's `etc/settings`; `read` — values, defaults, the
variables passed over, every refusal, pinned to the document's examples;
a refused start touching nothing; a plugin's guidance offered by the
configuration (PLUGIN_SYSTEM §1).  Nothing here crosses the wire.
Run: python -m pytest test/test_configuration.py
"""

import asyncio
import dataclasses
import re
import sys
from typing import Any, cast

import pytest

import stand_ins
from baselines import DOCS, fenced_blocks
from isabelle_theory_agent import configuration, plugin, toplevel
from isabelle_theory_agent.configuration import PASSED_OVER, Configuration, read
from isabelle_theory_agent.exceptions import TAT_StartupError

CONFIGURATION = DOCS / "CONFIGURATION.md"
SETTINGS = DOCS.parent / "etc" / "settings"
VARIABLES = [configuration.variable(parameter) for parameter in dataclasses.fields(Configuration)]


def refusal(*pairs: tuple[str, str]) -> list[str]:
    with pytest.raises(TAT_StartupError) as refused:
        read(pairs)
    return str(refused.value).splitlines()


def test_the_parameters_are_the_documents_and_the_settings_files():
    """§1's table names every parameter and nothing else; so do the
    commented-out lines of TAT's `etc/settings`; the variables passed over
    are named beside the table."""
    text = CONFIGURATION.read_text()
    section = text[text.index("## 1."):text.index("## 2.")]
    table = re.findall(r"^\| `(TAT_\w+)` \|", section, re.MULTILINE)
    assert table == VARIABLES
    assert re.findall(r"^#(TAT_\w+)=", SETTINGS.read_text(), re.MULTILINE) == VARIABLES
    rest = section[section.index("Every `TAT_` variable"):]
    assert sorted(re.findall(r"`(TAT_\w+)`", rest)) == sorted(PASSED_OVER)


def test_values_are_read_and_unset_or_empty_ones_are_the_defaults():
    assert read([]) == Configuration() == Configuration(None, True, True)
    assert read([("TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS", "3"), ("TAT_READ_EXPERIENCE", "true"),
                 ("TAT_WRITE_EXPERIENCE", "false"), ("TAT_HOME", "/anywhere"),
                 ("TAT_LAUNCH", "{}"), ("TAT_WORKER_PLACE", "tat-0/local/1")]) == Configuration(3, True, False)
    assert read([("TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS", ""), ("TAT_WRITE_EXPERIENCE", "")]) == Configuration()
    assert read([("TAT_READ_EXPERIENCE", "false"), ("TAT_WRITE_EXPERIENCE", "false")]) == \
        Configuration(None, False, False)


def test_every_refusal_is_the_documents():
    """§2's three examples, each exactly; one refusal holds every fault,
    the unknown names first, whatever order the pairs came in."""
    every, one_unknown, combination = fenced_blocks(CONFIGURATION, "2.")
    assert refusal(("TAT_WRITE_EXPERIENCE", "yes"), ("TAT_READ_EXPERIENCES", "true"),
                   ("TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS", "0"), ("TAT_MAX_JOBS", "4")) == every
    assert refusal(("TAT_MAX_JOBS", "4"), ("TAT_HOME", "/anywhere")) == one_unknown
    assert refusal(("TAT_READ_EXPERIENCE", "false")) == combination      # writing unset: on
    assert refusal(("TAT_MAX_JOBS", "4"), ("TAT_READ_EXPERIENCE", "false")) == one_unknown + combination


@pytest.mark.parametrize("text", ["0", "-1", "abc", "3.0", " 3", "+3", "٣"])
def test_the_bound_is_a_positive_integer(text):
    assert refusal(("TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS", text)) == [
        f"TAT requires TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS to be a positive integer, but it is {text}"]


def test_a_long_bound_is_parsed_or_refused_with_the_other_faults():
    name = "TAT_MAX_CONCURRENT_CONSTRUCTION_JOBS"
    assert read([(name, "0" * 5000 + "2")]).max_concurrent_construction_jobs == 2
    if limit := sys.get_int_max_str_digits():
        text = "1" * (limit + 1)
        assert refusal((name, text), ("TAT_WRITE_EXPERIENCE", "yes")) == [
            f"TAT requires {name} to be a positive integer, but it is {text}",
            "TAT requires TAT_WRITE_EXPERIENCE to be true or false, but it is yes"]


@pytest.mark.parametrize("text", ["True", "1", "yes", "on", " true"])
def test_a_switch_is_true_or_false(text):
    assert refusal(("TAT_READ_EXPERIENCE", text)) == [
        f"TAT requires TAT_READ_EXPERIENCE to be true or false, but it is {text}"]


def test_a_refused_start_touches_nothing(tmp_path):
    """MODULE_STRUCTURE §4.6: the configuration is read before the lock, so
    a refused conversation or compile leaves the directory empty."""
    async def scenario():
        with pytest.raises(TAT_StartupError, match="TAT_MAX_JOBS"):
            await toplevel.launch_TAT(cast(Any, ([], str(tmp_path), 0, "claude-code", [["TAT_MAX_JOBS", "4"]], 4)),
                                      stand_ins.Recorder())
        with pytest.raises(TAT_StartupError, match="TAT_MAX_JOBS"):
            await toplevel.compile_TAT(cast(Any, ([], str(tmp_path), [["TAT_MAX_JOBS", "4"]])),
                                       stand_ins.Recorder())
    asyncio.run(scenario())
    assert list(tmp_path.iterdir()) == []


def test_guidance_registered_with_when_is_offered_by_the_configuration(tmp_path, monkeypatch):
    """PLUGIN_SYSTEM §1: a text and a skill registered with `when` are
    offered when it holds of the configuration `load` is given, asked at
    every load; one without `when` always; a conversation's start gives
    `load` the configuration its variables set."""
    skill = tmp_path / "reading"
    skill.mkdir()
    (skill / "SKILL.md").write_text("---\nname: reading\ndescription: d\n---\nThe body.\n")
    (tmp_path / "switched_pkg.py").write_text(
        "from isabelle_theory_agent import plugin\n"
        "plugin.TAT_instructions('always')\n"
        "plugin.TAT_instructions('reading', when=lambda c: c.read_experience)\n"
        "plugin.TAT_instructions('writing', when=lambda c: c.write_experience)\n"
        f"plugin.TAT_skill({str(skill)!r}, when=lambda c: c.read_experience)\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(plugin, "instructions", [])
    monkeypatch.setattr(plugin, "skills", [])
    monkeypatch.delitem(sys.modules, "switched_pkg", raising=False)
    on = plugin.load(["switched_pkg"])
    assert on.guidance.instructions[-3:] == ("always", "reading", "writing") and "reading" in on.guidance.skills
    off = plugin.load(["switched_pkg"], Configuration(read_experience=False, write_experience=False))
    assert "reading" not in off.guidance.instructions and "writing" not in off.guidance.instructions
    assert off.guidance.instructions[-1] == "always" and "reading" not in off.guidance.skills
    assert plugin.load(["switched_pkg"], Configuration(write_experience=False)).guidance.instructions[-2:] == \
        ("always", "reading")

    async def started() -> plugin.Guidance:
        directory = tmp_path / "w"
        directory.mkdir()
        async with stand_ins.served(directory, stand_ins.Recorder(), python_packages=["switched_pkg"],
                                    environment=[("TAT_READ_EXPERIENCE", "false"),
                                                 ("TAT_WRITE_EXPERIENCE", "false")]) as (_, loaded, _):
            return loaded.guidance
    guidance = asyncio.run(started())
    assert guidance.instructions[-1] == "always" and "reading" not in guidance.skills
    assert "reading" not in guidance.instructions and "writing" not in guidance.instructions
