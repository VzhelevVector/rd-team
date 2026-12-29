import json
import subprocess

import pytest

from fakes import FakeSystem
from rdteam_lib import config
from rdteam_lib.cli import Context, main
from rdteam_lib.errors import Refused
from rdteam_lib.system import System


def run(folder, home, *argv, system=None, env=None):
    lines = []
    ctx = Context(system=system or System(), cwd=folder, home=home, env=env or {}, out=lines.append)
    return main(list(argv), ctx), "\n".join(lines)


def perforce_system(client_root):
    system = FakeSystem()
    system.commands["git"] = (128, "not a git repository")
    system.commands["p4"] = (0, f"{client_root}\n")
    return system


def test_init_git_defaults(tmp_path):
    project = tmp_path / "shop"
    (project / "src").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)

    code, _ = run(project / "src", tmp_path / "home", "init", "--test", "python -m pytest")

    assert code == 0
    found = config.find_project(project / "src")
    assert found.root == project.resolve()
    assert found.config["vcs"] == "git" and found.config["auto_merge"] is True
    assert found.config["test"] == ["python -m pytest"]
    assert found.sdd_dir == project.resolve() / "docs" / "sdd"
    status = subprocess.run(["git", "status", "--porcelain"], cwd=project, capture_output=True, text=True)
    assert status.stdout == "", "init must not change anything the project tracks"


def test_init_perforce_defaults(tmp_path):
    project = tmp_path / "depot" / "tool"
    project.mkdir(parents=True)

    code, _ = run(project, tmp_path / "home", "init", system=perforce_system(tmp_path / "depot"))

    assert code == 0
    found = config.find_project(project)
    assert found.config["vcs"] == "perforce" and found.config["auto_merge"] is False
    assert found.config["sdd_dir"] == "~/SDD/tool"
    assert project not in found.sdd_dir.parents


def test_init_outside_version_control_asks_for_the_type(tmp_path):
    system = perforce_system(tmp_path / "other-client")
    code, text = run(tmp_path, tmp_path / "home", "init", system=system)
    assert code != 0 and "--vcs" in text
    assert config.find_project(tmp_path) is None


def test_init_keeps_existing_config(tmp_path):
    system = perforce_system(tmp_path)
    run(tmp_path, tmp_path / "home", "init", "--test", "first", system=system)
    before = (tmp_path / ".team" / "team.json").read_text(encoding="utf-8")
    code, text = run(tmp_path, tmp_path / "home", "init", "--test", "second", system=system)
    assert code == 0 and "already" in text
    assert (tmp_path / ".team" / "team.json").read_text(encoding="utf-8") == before


def test_init_reports_missing_context_tools(tmp_path):
    copilot_home = tmp_path / "copilot"
    copilot_home.mkdir()
    env = {"COPILOT_HOME": str(copilot_home)}
    settings = copilot_home / "settings.json"
    settings.write_text('{"contextManagementTools": true}', encoding="utf-8")
    _, text = run(tmp_path, tmp_path / "home", "init", system=perforce_system(tmp_path), env=env)
    assert "contextManagementTools" not in text
    settings.write_text("{}", encoding="utf-8")
    _, text = run(tmp_path, tmp_path / "home", "init", system=perforce_system(tmp_path), env=env)
    assert "/settings contextManagementTools on" in text


@pytest.mark.parametrize("field, value", [
    ("vcs", "svn"),
    ("auto_merge", "yes"),
    ("test", "python -m pytest"),
    ("protected_paths", [1]),
    ("review_rounds", 0),
    ("review_rounds", True),
    ("sdd_dir", ""),
    ("auto_merg", True),
])
def test_invalid_config_names_the_field(tmp_path, field, value):
    path = tmp_path / ".team" / "team.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"project": "x", "vcs": "git", "sdd_dir": "docs/sdd", field: value}), encoding="utf-8")
    with pytest.raises(Refused, match=f"'{field}'"):
        config.find_project(tmp_path)


@pytest.mark.parametrize("text, state", [
    (None, "missing"),
    ("template", "draft"),
    ("# Goals\nStatus: approved by the human (2026-12-29)\n", "approved"),
])
def test_goals_count_only_after_approval(tmp_path, text, state):
    path = tmp_path / "GOALS.md"
    if text == "template":
        text = (config.TEMPLATES / "GOALS.md").read_text(encoding="utf-8")
    if text:
        path.write_text(text, encoding="utf-8")
    assert config.goals_state(path) == state
