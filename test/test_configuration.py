"""TAT's configuration (CONFIGURATION.md): its parameters against the
document and TAT's `etc/settings`; `read` — values, defaults, the
variables passed over, every refusal, pinned to the document's examples;
the cluster's file (CLUSTER.md) — which one is read, YAML's values, every
refusal; a refused start touching nothing; a plugin's guidance offered by
the configuration (PLUGIN_SYSTEM §1).  Nothing here crosses the wire.
Run: python -m pytest test/test_configuration.py
"""

import asyncio
import dataclasses
import functools
import re
import sys
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

import stand_ins
from baselines import DOCS, fenced_blocks
from isabelle_theory_agent import configuration, plugin, toplevel
from isabelle_theory_agent.cluster import cluster_driver, configuration as cluster_configuration
from isabelle_theory_agent.cluster.cluster_driver import ROUNDING
from isabelle_theory_agent.cluster.configuration import Cluster, Core_Schema_Loader
from isabelle_theory_agent.cluster.configuration import read as read_cluster
from isabelle_theory_agent.cluster.local import Local_Driver
from isabelle_theory_agent.cluster.settings import Cluster_Settings, Major_Settings
from isabelle_theory_agent.configuration import PASSED_OVER, Configuration, read
from isabelle_theory_agent.exceptions import TAT_StartupError
from isabelle_theory_agent.launcher import Launch
from isabelle_theory_agent.std.common import With_Proof_Obligations

CONFIGURATION = DOCS / "CONFIGURATION.md"
CLUSTER = DOCS / "CLUSTER.md"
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
    assert read([("TAT_CLUSTER", "my cluster.yaml"), ("TAT_READ_EXPERIENCE", "true"),
                 ("TAT_WRITE_EXPERIENCE", "false"), ("TAT_HOME", "/anywhere"),
                 ("TAT_LAUNCH", "{}"), ("TAT_WORKER_PLACE", "tat-0/local/1")]) == \
        Configuration("my cluster.yaml", True, False)
    assert read([("TAT_CLUSTER", ""), ("TAT_WRITE_EXPERIENCE", "")]) == Configuration()
    assert read([("TAT_READ_EXPERIENCE", "false"), ("TAT_WRITE_EXPERIENCE", "false")]) == \
        Configuration(None, False, False)


def test_every_refusal_is_the_documents():
    """§2's three examples of the variables, each exactly; one refusal holds
    every fault, the unknown names first, whatever order the pairs came in."""
    every, one_unknown, combination = fenced_blocks(CONFIGURATION, "2.")
    assert refusal(("TAT_WRITE_EXPERIENCE", "yes"), ("TAT_READ_EXPERIENCES", "true"), ("TAT_READ_EXPERIENCE", "1"),
                   ("TAT_MAX_JOBS", "4")) == every
    assert refusal(("TAT_MAX_JOBS", "4"), ("TAT_HOME", "/anywhere")) == one_unknown
    assert refusal(("TAT_READ_EXPERIENCE", "false")) == combination      # writing unset: on
    assert refusal(("TAT_MAX_JOBS", "4"), ("TAT_READ_EXPERIENCE", "false")) == one_unknown + combination


@pytest.mark.parametrize("text", ["True", "1", "yes", "on", " true"])
def test_a_switch_is_true_or_false(text):
    assert refusal(("TAT_READ_EXPERIENCE", text)) == [
        f"TAT requires TAT_READ_EXPERIENCE to be true or false, but it is {text}"]


# -- the cluster's file ------------------------------------------------------------

def cluster_file(tmp_path, text: str):
    file = tmp_path / "cluster.yaml"
    file.write_text(text)
    return file


def cluster_refusal(tmp_path, text: str) -> str:
    """The reasons for which the file is refused."""
    file = cluster_file(tmp_path, text)
    with pytest.raises(TAT_StartupError) as refused:
        read_cluster(str(file))
    head = f"TAT cannot read the cluster configuration {file}: "
    assert str(refused.value).startswith(head), refused.value
    return str(refused.value).removeprefix(head)


def test_the_file_is_the_one_named_or_the_users_or_none(tmp_path, monkeypatch):
    monkeypatch.setenv("ISABELLE_HOME_USER", str(tmp_path / "home"))
    default = (Local_Driver, Cluster_Settings(), None)
    assert read_cluster(None) == default == read_cluster("none")
    assert read_cluster(None).line() == "No cluster configured"
    users = tmp_path / "home" / "etc" / "TAT_cluster.yaml"
    users.parent.mkdir(parents=True)
    users.write_text("cluster: local\nprefer: tightest")
    assert read_cluster(None) == (Local_Driver, Cluster_Settings(prefer="tightest"), users)
    assert read_cluster("none") == default
    named = cluster_file(tmp_path, "cluster: local\noverload: 0.35")
    monkeypatch.chdir(tmp_path)
    found = read_cluster("cluster.yaml")                    # from the directory TAT was started in
    assert found == (Local_Driver, Cluster_Settings(overload=0.35), named)
    assert found.line() == f"Cluster: local, no local servants ({named})"
    with pytest.raises(TAT_StartupError) as refused:
        read_cluster("nowhere.yaml")
    assert str(refused.value) == f"TAT_CLUSTER names {tmp_path / 'nowhere.yaml'}, which does not exist"


@pytest.mark.parametrize("text, value", [
    ("true", True), ("False", False), ("yes", "yes"), ("on", "on"), ("null", None), ("~", None), ("", None),
    ("12", 12), ("010", 10), ("-3", -3), ("0x1F", "0x1F"), ("1_000", "1_000"), ("1.5", 1.5), ("1e3", 1000.0),
    (".5", 0.5), ("24:00:00", "24:00:00"), ("2026-12-27", "2026-12-27"), ("0:30", "0:30"), ("'12'", "12"),
    ("[1, a]", [1, "a"]), ("{<<: {a: 1}}", {"<<": {"a": 1}})])
def test_a_value_is_read_as_yaml_1_2_does(text, value):
    read = yaml.load(f"key: {text}", Core_Schema_Loader)["key"]
    assert read == value and type(read) is type(value)


def test_the_settings_are_read_whole(tmp_path):
    settings = read_cluster(str(cluster_file(tmp_path, """
cluster: local
cores_per_node: 32
major: {cores: 8}
options: {timeout_scale: 2, document: false, browser_info: "", quick_and_dirty: true}
environment: {A: "1"}
restart_backoff: [5]
prover_time_limit: 60
"""))).settings
    assert settings == Cluster_Settings(
        cores_per_node=32, major=Major_Settings(cores=8), environment={"A": "1"},
        options={"timeout_scale": "2", "document": "false", "browser_info": "", "quick_and_dirty": "true"},
        restart_backoff=[5], prover_time_limit=60)


def test_a_file_is_refused_with_every_reason(tmp_path):
    refusal = functools.partial(cluster_refusal, tmp_path)
    assert refusal("") == "missing key cluster"
    assert refusal("cluster: [local") == \
        "invalid YAML at line 1, column 16: expected ',' or ']', but got '<stream end>'"
    assert refusal("cluster: local\nprefer: \x01") == \
        "invalid YAML at line 2, column 9: special characters are not allowed"
    assert refusal("cluster: local\nmajor: {cores: 12}\nmajor: {jobs: all}") == \
        "invalid YAML at line 3, column 1: found duplicate key major"
    assert refusal("cluster: slurm") == "unknown cluster type slurm (known: local)"
    assert refusal("cluster: 3") == "cluster: Input should be a valid string"
    assert refusal("- local") == "the top level: Input should be a mapping"
    assert refusal("""
cluster: local
margin: 180
prefer: fastest
overload: "0.35"
major: {cores: 0, threads: 4}
environment: {A: 1}
""") == ("prefer: Input should be 'idlest', 'tightest' or 'nearest'; overload: Input should be a valid number; "
          "environment.A: Input should be a valid string; major.cores: Input should be greater than or equal to 1; "
          "unknown key major.threads; unknown key margin")


def test_the_documents_keys_are_the_settings_with_their_defaults():
    """CLUSTER.md §2's tables, which leave out the keys that servants alone
    need, and the number of constructions that run at once."""
    text = CLUSTER.read_text()
    section = text[text.index("## 2."):text.index("## 3.")]
    told = {}
    for key, default in re.findall(r"^\| `([\w.]+)` \| (.*?) \|", section, re.MULTILINE):
        told[key] = yaml.load(default.strip("`"), Core_Schema_Loader) if default[0] == "`" else None
    settings = Cluster_Settings().model_dump()
    settings |= {f"major.{key}": value for key, value in settings.pop("major").items()}
    assert told.pop("major.cores") == "cores_per_node" and settings.pop("major.cores") is None
    for key in ("major.jobs", "prefer", "restart_backoff", "heartbeat_interval", "heartbeat_timeout"):
        del settings[key]
    assert told == settings
    share = With_Proof_Obligations.construction_job_class.load(cast(Any, None)).cpu.percent / 100
    assert f"counts as {share:.0%}".replace("%", " %") in section
    assert "So two constructions run at once, or three with an\n`overload` of `0.35`." in section
    assert [int((1 + overload) / share + ROUNDING) for overload in (0, 0.35)] == [2, 3]


def test_the_documents_examples_are_right(tmp_path, monkeypatch):
    """CLUSTER.md: the file of §1; the driver and the file of §3; the lines
    of §4."""
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(cluster_driver, "selectable", selectable := dict(cluster_driver.selectable))
    monkeypatch.setattr(cluster_configuration, "selectable", selectable)
    (file,), (module, selection) = fenced_blocks(CLUSTER, "1."), fenced_blocks(CLUSTER, "3.")
    assert read_cluster(str(cluster_file(tmp_path, "\n".join(file)))).settings == \
        Cluster_Settings(major=Major_Settings(cores=12), overload=0.35)
    (tmp_path / "my_cluster.py").write_text("\n".join(module))
    cluster = read_cluster(str(cluster_file(tmp_path, "\n".join(selection))))
    assert issubclass(cluster.driver, Local_Driver) and cluster.driver.cluster == "constructions-first"

    configured, none, missing, unreadable, unusable = ("\n".join(block) for block in fenced_blocks(CLUSTER, "4."))
    users = Path("/home/me/.isabelle/etc/TAT_cluster.yaml")
    assert Cluster(Local_Driver, Cluster_Settings(), users).line() == configured
    assert Cluster(Local_Driver, Cluster_Settings(), None).line() == none
    with pytest.raises(TAT_StartupError) as refused:
        read_cluster("/home/me/cluster.yaml")
    assert str(refused.value) == missing
    named = cluster_file(tmp_path, "cluster: local\nmajor: {cores: 0}\nmargin: 180")
    with pytest.raises(TAT_StartupError) as refused:
        read_cluster(str(named))
    assert str(refused.value) == unreadable.replace("/home/me/cluster.yaml", str(named))
    with pytest.raises(TAT_StartupError) as refused:
        asyncio.run(Local_Driver.check(Cluster_Settings(major=Major_Settings(cores=16)),
                                       Launch("", 0, "claude-code", 8, "HOL", [], [], [])))
    assert str(refused.value) == unusable


def test_a_module_defines_a_driver_of_the_users_own(tmp_path, monkeypatch):
    """§3: imported first, its class selected by the name it gives, with the
    settings type it derives with."""
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(cluster_driver, "selectable", selectable := dict(cluster_driver.selectable))
    monkeypatch.setattr(cluster_configuration, "selectable", selectable)
    (tmp_path / "racks.py").write_text("""
from isabelle_theory_agent.cluster.local import Local_Driver
from isabelle_theory_agent.cluster.settings import Cluster_Settings
class My_Settings(Cluster_Settings):
    rack: int
class My_Driver(Local_Driver):
    cluster = "mine"
    settings_type = My_Settings
    @classmethod
    def summary(cls, settings):
        return f"rack {settings.rack}"
""")
    file = cluster_file(tmp_path, "cluster: mine\nmodule: racks\nrack: 7")
    assert read_cluster(str(file)).line() == f"Cluster: mine, rack 7 ({file})"
    assert cluster_refusal(tmp_path, "cluster: mine\nmodule: racks") == "missing key rack"
    cluster_file(tmp_path, "cluster: mine\nmodule: no_such_module")
    with pytest.raises(TAT_StartupError) as refused:
        read_cluster(str(file))
    assert str(refused.value) == \
        "TAT cannot use the mine cluster: cannot load no_such_module: No module named 'no_such_module'"


@pytest.mark.parametrize("settings, refusal", [
    ("major: {jobs: short_only}",
     "No construction job can run: major.jobs is short_only but no servant machine can be started"),
    ("major: {jobs: none}", "nothing could ever run: major.jobs is none and no servant can be started"),
    ("major: {cores: 9}",
     "major.cores (9) is too high: cores_per_node is 8, and the machine's 1 worker needs a core"),
    ("major: {cores: 9}\ncores_per_node: 9", None), ("major: {cores: 8}", None)])
def test_a_local_cluster_that_cannot_work_is_refused(tmp_path, settings, refusal):
    cluster = read_cluster(str(cluster_file(tmp_path, f"cluster: local\n{settings}")))
    launch = Launch("", 0, "claude-code", 8, "HOL", [], [], [])
    checked = cluster.driver.check(cluster.settings, launch)
    if refusal is None:
        asyncio.run(checked)
        return
    with pytest.raises(TAT_StartupError) as refused:
        asyncio.run(checked)
    assert str(refused.value) == f"TAT cannot use the local cluster: {refusal}"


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
