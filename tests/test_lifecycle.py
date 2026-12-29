import os
import sys

import pytest

from fakes import FakeSystem
from rdteam_lib import copilot_cli, lifecycle, memory, roles, terminal
from rdteam_lib.cli import Context, main
from rdteam_lib.config import TEMPLATES, find_project
from rdteam_lib.errors import Refused
from rdteam_lib.files import write_json
from rdteam_lib.system import System


class Team:
    """One project with a fake system; a new tab comes up at once, like a working terminal."""

    def __init__(self, folder, system=None):
        self.root = folder / "project"
        self.home = folder / "home"
        self.system = system or FakeSystem()
        self.root.mkdir()
        write_json(self.root / ".team" / "team.json", {"project": "demo", "vcs": "git"})
        self.lines = []
        self.next_pid = 1000
        self.system.on_open_tab = self.tab_opens

    @property
    def lifecycle(self):
        return lifecycle.Lifecycle(find_project(self.root), self.system, self.home)

    def tab_opens(self, argv):
        self.next_pid += 1
        self.lifecycle.records.claim(argv[-1], self.system.add(self.next_pid))

    def rdteam(self, *argv, env=None):
        self.lines.clear()
        ctx = Context(system=self.system, cwd=self.root, home=self.home, env=env or {}, out=self.lines.append)
        return main(list(argv), ctx)

    @property
    def text(self):
        return "\n".join(self.lines)

    def live(self):
        return {rec["role"]: rec for rec in self.lifecycle.records.live(self.system)}

    def add_worker(self, role="builder"):
        rec = self.lifecycle.records.create(role, self.system)
        self.next_pid += 1
        return self.lifecycle.records.claim(rec["id"], self.system.add(self.next_pid))


@pytest.fixture
def team(tmp_path):
    return Team(tmp_path)


def filled_handoff():
    return (TEMPLATES / "handoff.md").read_text(encoding="utf-8").replace("<", "").replace(">", "")


def test_start_twice_opens_nothing(team):
    assert team.rdteam("start") == 0
    assert len(team.system.tabs) == 1 and set(team.live()) == {"lead"}
    assert team.rdteam("start") == 0
    assert len(team.system.tabs) == 1
    assert "already runs" in team.text


def test_start_checks_run_before_any_tab(team, tmp_path):
    team.system.credits = 100_000
    assert team.rdteam("start") != 0 and "budget" in team.text
    team.system.credits = None
    assert team.rdteam("start") != 0
    (tmp_path / "empty").mkdir()
    ctx = Context(system=team.system, cwd=tmp_path / "empty", home=team.home, env={}, out=team.lines.append)
    assert main(["start"], ctx) != 0 and "rdteam init" in team.text
    assert team.system.tabs == [] and team.lifecycle.records.all() == []


def test_tab_that_comes_up_too_late_starts_no_second_lead(team):
    team.system.on_open_tab = lambda argv: None
    assert team.rdteam("start") != 0
    late = team.system.tabs[0][-1]
    with pytest.raises(Refused):
        team.lifecycle.records.claim(late, team.system.add(77))
    assert team.live() == {}


def test_start_after_a_crash_opens_a_new_lead(team):
    team.rdteam("start")
    team.system.processes.clear()
    assert team.rdteam("start") == 0
    assert len(team.system.tabs) == 2 and set(team.live()) == {"lead"}


def test_chat_becomes_product_and_is_never_killed(team):
    team.system.add(500, parent=1, created=100, name="WindowsTerminal.exe")
    team.system.add(501, parent=500, created=110, name="copilot.exe")
    team.system.add(502, parent=501, created=120, name="pwsh.exe")
    team.system.add(503, parent=502, created=130, name="python.exe")
    team.system.own_pid = 503
    team.rdteam("start")
    assert set(team.live()) == {"lead", "product"}
    assert team.live()["product"]["processes"] == [{"pid": 501, "created": 110}]

    team.rdteam("status")
    assert "lead" in team.text and "product" in team.text

    assert team.rdteam("stop", "--now") == 0
    assert {500, 501, 502, 503} <= set(team.system.processes)
    assert team.live() == {}


def test_stop_now_kills_only_team(team):
    team.rdteam("start")
    team.add_worker()
    team.system.add(9, name="copilot")
    assert team.rdteam("stop", "--now") == 0
    assert list(team.system.processes) == [9]


def test_stop_waits_for_handoff(team, tmp_path):
    team.rdteam("start")
    lead = team.live()["lead"]
    env = {"RDTEAM_ROLE": "lead", "RDTEAM_RUN": lead["id"]}
    assert team.rdteam("leave", env=env) != 0 and "handoff" in team.text
    assert "close_requested" not in team.lifecycle.records.load(lead["id"])

    assert team.rdteam("stop", "--timeout", "10") != 0
    assert "lead" in team.text and team.system.terminated == []
    team.rdteam("status", env=env)
    assert "STOP" in team.text

    draft = tmp_path / "draft.md"
    draft.write_text(filled_handoff(), encoding="utf-8")
    assert team.rdteam("handoff", str(draft), env=env) == 0
    assert team.rdteam("leave", env=env) == 0
    assert team.lifecycle.records.load(lead["id"])["close_requested"]

    team.system.on_sleep = team.system.processes.clear
    assert team.rdteam("stop", "--timeout", "10") == 0


def test_pause_keeps_new_roles_from_starting(team):
    team.rdteam("start")
    env = {"RDTEAM_ROLE": "lead", "RDTEAM_RUN": team.live()["lead"]["id"]}
    team.rdteam("pause")
    assert team.rdteam("run-role", "builder", "--brief", "x", env=env) != 0 and "paused" in team.text
    team.rdteam("status", env=env)
    assert "PAUSE" in team.text
    team.rdteam("resume")
    team.rdteam("status", env=env)
    assert "PAUSE" not in team.text


@pytest.mark.parametrize("missing", ["## Next action", "## Test evidence"])
def test_incomplete_handoff_is_rejected(team, missing):
    for text in (filled_handoff().replace(missing, "## Other"), (TEMPLATES / "handoff.md").read_text("utf-8")):
        with pytest.raises(Refused, match=missing[3:]):
            memory.check_handoff(text)


@pytest.mark.parametrize("role", list(roles.load_roles()))
def test_copilot_argv_for_each_role(role, tmp_path):
    settings = roles.model_for(role, "copilot")
    interactive = roles.load_roles()[role]["launch"] != "headless"
    argv = copilot_cli.build_argv(role, settings, "Read the brief.", interactive=interactive, title="demo",
                                  usage_file=tmp_path / "u.json", max_credits=500, env={})
    assert argv[argv.index("--agent") + 1] == f"rd-team:team-{role}"
    assert argv[argv.index("--model") + 1] == settings["model"]
    assert argv[argv.index("--max-ai-credits") + 1] == "500"
    assert ("-i" in argv, "-p" in argv, "--no-ask-user" in argv) == (interactive, not interactive, not interactive)


def test_plugin_folder_is_passed_only_when_not_installed(tmp_path):
    root = str(TEMPLATES.parent)

    def argv(env):
        return copilot_cli.build_argv("lead", roles.model_for("lead", "copilot"), "x", interactive=True, title="t",
                                      usage_file="u", max_credits=None, env=env)

    assert root in argv({"COPILOT_HOME": str(tmp_path)})
    assert root not in argv({"COPILOT_HOME": str(TEMPLATES.parent.parent)})


def test_windows_tab_keeps_semicolons_in_paths():
    argv = terminal.tab_command("demo; lead", r"C:\a;b", ["python", r"C:\a;b\rdteam.py"], "win32", {}, has_wt=True)
    assert argv[0] == "wt.exe" and argv[-1] == r"C:\a\;b\rdteam.py"
    assert not any(";" in part.replace(r"\;", "") for part in argv)


CHILD = """
import os, pathlib, sys, time
pathlib.Path(sys.argv[1]).write_text(os.environ["RDTEAM_ROLE"] + " " + os.environ["RDTEAM_RUN"])
print("my report", flush=True)
time.sleep(float(sys.argv[2]))
sys.exit(3)
"""


@pytest.mark.parametrize("seconds, closes", [("0", False), ("120", True)])
def test_real_session_is_recorded_and_closed_on_request(tmp_path, monkeypatch, seconds, closes):
    team = Team(tmp_path, System.__new__(System))
    monkeypatch.setattr(lifecycle, "CLOSE_GRACE_SECONDS", 0)
    seen = tmp_path / "seen.txt"
    monkeypatch.setattr(copilot_cli, "build_argv", lambda *a, **k: [sys.executable, "-c", CHILD, str(seen), seconds])
    life = team.lifecycle
    rec = life.create_session("builder", "do it", max_credits=None)
    if closes:
        life.records.update(rec["id"], close_requested="now")
    code = life.run_session(rec["id"], dict(os.environ))
    done = life.records.load(rec["id"])
    assert done["status"] == "ended" and len(done["processes"]) == 2
    assert not life.records.is_live({**done, "status": "running", "processes": done["processes"][1:]}, life.system)
    if not closes:
        assert code == 3 and done["exit_code"] == 3
        assert seen.read_text() == f"builder {rec['id']}"
        assert life.report_path(rec["id"]).read_text(encoding="utf-8").strip() == "my report"
    else:
        assert code == 0
