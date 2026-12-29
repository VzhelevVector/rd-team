import argparse
import json
import re
import subprocess
import sys

import pytest

from fakes import GOALS, Repo, Team
from rdteam_lib import cli, config, roles
from rdteam_lib.config import TEMPLATES

ROOT = TEMPLATES.parent
INSTRUCTIONS = [*sorted((ROOT / "agents").glob("*.md")), *sorted((ROOT / "skills").glob("*/SKILL.md")),
                *sorted((ROOT / "templates").glob("*.md"))]


def commands():
    """Command name -> its parser."""
    parser = cli.build_parser()
    return next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction)).choices


def used_commands(text):
    """Every 'rdteam <command> ...' in an instruction, inside backticks or quotes."""
    text = re.sub(r"\s+", " ", text)
    return re.findall(r"[`'\"]rdteam ([a-z][a-z-]*)([^`']*)", text) + re.findall(r": rdteam ([a-z][a-z-]*)([^`']*)", text)


def test_every_cli_command_is_in_help_and_skill(tmp_path):
    team = Team(tmp_path)
    assert team.rdteam("help") == 0
    skill = (ROOT / "skills/rd-team/SKILL.md").read_text(encoding="utf-8")
    for name in commands():
        if cli.GROUPS[name] is None:
            assert not re.search(rf"(?m)^  {name}\b", team.text), f"{name} is internal"
            continue
        assert re.search(rf"(?m)^  {name}\b", team.text), f"{name} is missing in help"
        if cli.GROUPS[name] != cli.ROLE_COMMANDS:
            assert re.search(rf"\| `{name}\b", skill), f"{name} is missing in the skill"


@pytest.mark.parametrize("path", INSTRUCTIONS, ids=lambda p: p.stem if p.stem != "SKILL" else f"skill-{p.parent.name}")
def test_instructions_name_only_commands_that_exist(path):
    known = commands()
    for name, arguments in used_commands(path.read_text(encoding="utf-8")):
        assert name in known, f"rdteam {name}"
        options = {option for action in known[name]._actions for option in action.option_strings}
        for option in re.findall(r"(?<!\w)--[a-z][a-z-]*", arguments):
            assert option in options, f"rdteam {name} {option}"


def test_the_check_of_the_instructions_sees_the_commands():
    lead = (ROOT / "agents/team-lead.md").read_text(encoding="utf-8")
    assert {"task", "run-role", "merge", "wait"} <= {name for name, _ in used_commands(lead)}
    assert used_commands("`rdteam fly --high`") == [("fly", " --high")]


def test_metrics_record_has_all_fields(tmp_path):
    repo = Repo(tmp_path)
    repo.start_task()
    lead, verifier = repo.env("lead"), repo.env("verifier")
    repo.system.credits = 1500
    worker = repo.add_worker("builder", task="T1")
    usage = repo.lifecycle.usage_path(worker["id"])
    usage.parent.mkdir(parents=True, exist_ok=True)
    usage.write_text('{"totalNanoAiu": 33700000000}', encoding="utf-8")
    tasks, now = repo.lifecycle.tasks, repo.system.now()
    repo.rdteam("gate", "--task", "T1", env=verifier)
    for verdict in ("block", "approve"):
        tasks.add_event("T1", "review", now, role="reviewer", verdict=verdict, head="x", file="x")
    tasks.add_help("T1", "advisor", now)
    repo.rdteam("ask-human", "ok?", "--blocking", "--task", "T1", env=lead)
    repo.rdteam("answer", "O-1", "yes")
    tasks.add_event("T1", "CI failure", now, head="x")
    repo.system.sleep(90 * 60)
    assert repo.rdteam("task", "finish", "T1", env=lead) == 0
    assert "retro" in repo.text, "the next step is Retro"
    usage.unlink()  # cleanup removes old files, the numbers stay
    repo.rdteam("task", "bug", "T1", env=lead)

    assert repo.lifecycle.metrics("T1") == {
        "task": "T1", "title": "Squares", "goal": "G1", "level": "M", "minutes": 90, "credits_roles": 33.7,
        "credits_account": 500, "review_rounds": 2, "gate_runs": 1, "gate_failures": 0, "ci_failures": 1,
        "advisor_calls": 1, "human_interventions": 1, "bugs_after_merge": 1, "tests_failed_first": False}
    assert repo.rdteam("metrics") == 0
    assert "T1" in repo.text and "33.7" in repo.text


def test_failed_ci_is_counted_once_per_revision(tmp_path):
    from test_delivery import PullRequest
    repo = Repo(tmp_path)
    repo.start_task()
    pr = PullRequest(repo)
    pr.data["statusCheckRollup"] = [{"name": "unit", "status": "IN_PROGRESS", "conclusion": ""}]
    repo.rdteam("merge", "7", "--task", "T1", env=repo.env("lead"))
    assert repo.lifecycle.metrics("T1")["ci_failures"] == 0
    pr.data["statusCheckRollup"] = [{"name": "unit", "status": "COMPLETED", "conclusion": "FAILURE"}]
    for _ in range(2):
        repo.rdteam("merge", "7", "--task", "T1", env=repo.env("lead"))
    assert repo.lifecycle.metrics("T1")["ci_failures"] == 1


def test_retro_may_look_at_a_finished_task(tmp_path):
    repo = Repo(tmp_path)
    repo.start_task()
    repo.rdteam("task", "finish", "T1", env=repo.env("lead"))
    repo.lifecycle.check_role_may_work("retro", "T1")
    with pytest.raises(cli.Refused):
        repo.lifecycle.check_role_may_work("builder", "T1")


def test_improvements_apply_only_after_the_human_agreed(tmp_path):
    team = Team(tmp_path)
    rule = "Run the slow import test only in the last gate."
    assert team.rdteam("add-rule", "verifier", rule, env=team.env("lead")) != 0
    assert team.rdteam("add-rule", "wizard", rule) != 0
    builder, verifier = team.add_worker("builder"), team.add_worker("verifier")
    memory = team.lifecycle.memory
    assert rule not in memory.start_context(verifier)
    assert team.rdteam("add-rule", "verifier", rule) == 0
    assert rule in memory.start_context(verifier) and rule not in memory.start_context(builder)
    assert team.rdteam("add-rule", "all", "Answer in Bulgarian.") == 0
    assert "Answer in Bulgarian." in memory.start_context(builder)


def test_ask_opens_a_tab_that_does_not_belong_to_the_team(tmp_path):
    team = Team(tmp_path)
    team.system.on_open_tab = lambda argv: None
    assert team.rdteam("ask") == 0
    assert len(team.system.tabs) == 1 and "--allow-all" not in team.system.tabs[0]
    assert team.lifecycle.records.all() == []


def test_advise_needs_no_task(tmp_path, monkeypatch):
    team = Team(tmp_path)
    seen = {}

    def run_session(self, run_id, env):
        seen["role"] = self.records.load(run_id)["role"]
        seen["brief"] = self.brief_path(run_id).read_text(encoding="utf-8")
        self.report_path(run_id).parent.mkdir(parents=True, exist_ok=True)
        self.report_path(run_id).write_text("Try this first: measure.", encoding="utf-8")
        return 0

    monkeypatch.setattr("rdteam_lib.lifecycle.Lifecycle.run_session", run_session)
    assert team.rdteam("advise", "The import is slow. What now?") == 0
    assert seen == {"role": "advisor", "brief": "The import is slow. What now?"}
    assert "Try this first" in team.text


def test_menu_shows_the_state_and_the_common_commands(tmp_path):
    team = Team(tmp_path)
    assert team.rdteam() == 0
    assert "not running" in team.text and "start" in team.text and "help" in team.text


def test_roles_in_help_are_complete(tmp_path):
    team = Team(tmp_path)
    team.write("docs/sdd/GOALS.md", GOALS)
    team.rdteam("help")
    for name in roles.load_roles():
        assert name in team.text


def test_quickstart_is_one_page():
    text = (ROOT / "QUICKSTART.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 45
    assert all(len(line) <= 120 for line in text.splitlines())
    for needed in ("plugin install", "/rd-team start", "/rd-team stop", "fix the formula"):
        assert needed in text, needed
    for name, role in roles.load_roles().items():
        assert not role["core"] or name in text.lower(), name


def test_readme_lists_every_command():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for name, group in cli.GROUPS.items():
        assert group is None or re.search(rf"\| `{name}\b", text), name


def test_readme_explains_every_setting_and_role():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in [*config.FIELDS, *roles.load_roles()]:
        assert f"| `{name}` |" in text, name


def test_changelog_knows_the_current_version():
    version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    assert f"## {version}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_demo_project_is_ready_for_its_first_phase():
    """The demo starts without goals and without the feature, and its own tests pass."""
    demo = ROOT / "tests/demo/project"
    assert not list(demo.rglob("GOALS.md"))
    assert "Phase 1" in (demo / "docs/sdd/plan.md").read_text(encoding="utf-8")
    result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v"], cwd=demo, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
