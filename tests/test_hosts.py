import json
import os
import subprocess
import sys

import pytest

from fakes import GOALS, Team, filled_handoff
from rdteam_lib import claude_cli, copilot_cli, hosts, roles
from rdteam_lib.config import TEMPLATES
from rdteam_lib.files import write_text
from rdteam_lib.memory import LAUNCHER

CLAUDE = {"CLAUDECODE": "1"}


@pytest.fixture
def team(tmp_path):
    team = Team(tmp_path)
    team.programs = {"claude", "copilot"}
    team.system.which = lambda program: f"/bin/{program}" if program in team.programs else None
    return team


@pytest.mark.parametrize("role", list(roles.load_roles()))
def test_claude_argv_for_each_role(role, tmp_path):
    settings = roles.model_for(role, "claude")
    interactive = not roles.is_headless(role)
    argv = claude_cli.build_argv(role, settings, "Read the brief.", interactive=interactive, title="demo",
                                 usage_file=tmp_path / "u.json", max_credits=500, env={})
    assert argv[:3] == ["claude", "--agent", f"rd-team:team-{role}"]
    assert argv[argv.index("--model") + 1] == settings["model"]
    assert argv[argv.index("--permission-mode") + 1] == "bypassPermissions"
    assert ("-p" in argv) is not interactive and argv[-1] == "Read the brief."
    assert not any("credits" in part for part in argv), "a flag of the Copilot CLI"


def test_plugin_folder_of_an_installed_plugin_is_not_passed_to_claude(tmp_path):
    root = str(TEMPLATES.parent)

    def argv(env):
        return claude_cli.build_argv("lead", roles.model_for("lead", "claude"), "x", interactive=True, title="t",
                                     usage_file="u", max_credits=None, env=env)

    assert root in argv({"CLAUDE_CONFIG_DIR": str(tmp_path)})
    assert root not in argv({"CLAUDE_CONFIG_DIR": str(TEMPLATES.parent.parent)})


@pytest.mark.parametrize("setting, env, programs, expected", [
    ("auto", {}, {"copilot", "claude"}, "copilot"),
    ("auto", CLAUDE, {"copilot", "claude"}, "claude"),
    ("auto", {}, {"claude"}, "claude"),
    ("auto", {**CLAUDE, "RDTEAM_HOST": "copilot"}, {"copilot", "claude"}, "copilot"),
    ("claude", {}, {"copilot", "claude"}, "claude"),
])
def test_team_runs_in_the_cli_it_was_started_from(team, setting, env, programs, expected):
    team.programs = programs
    assert hosts.current(setting, env, team.system.which) == expected


def test_start_from_claude_code_needs_no_credits(team):
    team.system.credits = None  # the budget counts Copilot credits only
    assert team.rdteam("start", env=CLAUDE) == 0, team.text
    lead = team.live()["lead"]
    assert (lead["host"], lead["program"]) == ("claude", "/bin/claude")
    assert "not tracked" in team.text


def test_reviewer_uses_copilot_for_another_maker(team):
    host, warning = team.lifecycle.host_for("reviewer", "claude")
    assert (host, warning) == ("copilot", None)
    assert team.lifecycle.host_for("builder", "claude") == ("claude", None)


def test_reviewer_falls_back_with_warning(team):
    team.programs = {"claude"}
    host, warning = team.lifecycle.host_for("reviewer", "claude")
    assert host == "claude" and "same maker" in warning
    assert roles.model_for("reviewer", "claude")["model"] != roles.model_for("builder", "claude")["model"]


def test_child_session_is_not_mistaken_for_a_nested_one(team, monkeypatch):
    """Claude Code refuses to start when the environment says that it already runs inside Claude Code."""
    seen = {}

    def start(argv, cwd, env, output):
        seen.update(env)
        raise OSError("enough")

    team.system.start = start
    rec = team.lifecycle.create_session("builder", "x", None, host="claude", task="T1")
    with pytest.raises(OSError):
        team.lifecycle.run_session(rec["id"], {**CLAUDE, "CLAUDE_CODE_SESSION_ID": "1", "PATH": "p"})
    assert seen["PATH"] == "p" and seen["RDTEAM_HOST"] == "claude"
    assert not {"CLAUDECODE", "CLAUDE_CODE_SESSION_ID"} & seen.keys()
    assert team.lifecycle.records.load(rec["id"])["status"] == "ended"


def test_metrics_do_not_invent_credits_for_claude(team):
    team.write("docs/sdd/GOALS.md", GOALS)
    team.lifecycle.tasks.start("T1", "x", "G1", "M", "-", team.system.now())
    team.lifecycle.create_session("builder", "x", None, host="claude", task="T1")
    assert team.lifecycle.metrics("T1")["credits_roles"] is None


def hook_output(team, host_env):
    lead = team.live()["lead"]
    env = {k: v for k, v in os.environ.items() if k != "COPILOT_PLUGIN_ROOT"}
    env.update(host_env, RDTEAM_ROLE="lead", RDTEAM_RUN=lead["id"], RDTEAM_PROJECT=str(team.root))
    result = subprocess.run([sys.executable, str(LAUNCHER), "hook", "session-start"], input="{}", env=env,
                            capture_output=True, text=True, encoding="utf-8", check=True)
    return result.stdout


def test_hook_output_per_host(team):
    team.rdteam("start")
    text = hook_output(team, CLAUDE)
    assert text.startswith("rd-team session")
    assert json.loads(hook_output(team, {"COPILOT_PLUGIN_ROOT": "x"}))["additionalContext"].strip() == text.strip()


def test_long_files_leave_room_for_each_other(team):
    """Claude Code cuts the output of a hook at 10,000 characters; the end of the handoff must not get lost there."""
    team.rdteam("start")
    lead = team.live()["lead"]
    write_text(team.root / "docs/sdd/GOALS.md", GOALS + "goal text\n" * 2000)
    draft = team.root / "draft.md"
    draft.write_text(filled_handoff().replace("## Goals", "long story\n" * 2000 + "\n## Goals"), encoding="utf-8")
    team.rdteam("handoff", str(draft), env={"RDTEAM_ROLE": "lead", "RDTEAM_RUN": lead["id"]})
    write_text(team.lifecycle.memory.state_path(lead), "Doing: the import")
    text = hook_output(team, CLAUDE)
    assert len(text) <= 10_000
    assert "Doing: the import" in text and "G1. A correct calculator." in text
    assert "## Next action" in text, "the most important part of a handoff is its end"
    assert text.count("shortened") == 2


def test_ask_tab_uses_the_same_cli(team):
    team.system.on_open_tab = lambda argv: None
    team.rdteam("ask", env=CLAUDE)
    assert team.system.tabs[0][0] == "/bin/claude"


def test_both_adapters_offer_the_same(team):
    assert {hosts.adapter(name) for name in ("copilot", "claude")} == {copilot_cli, claude_cli}
    for name in ("PROGRAM", "TRACKS_CREDITS", "build_argv", "build_ask_argv"):
        assert hasattr(copilot_cli, name) and hasattr(claude_cli, name)
