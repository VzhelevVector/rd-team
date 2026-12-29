import json
import os
import subprocess
import sys

import pytest

from fakes import Team, filled_handoff
from rdteam_lib import lifecycle
from rdteam_lib.files import write_text
from rdteam_lib.memory import LAUNCHER
from rdteam_lib.records import Records


@pytest.fixture
def team(tmp_path):
    return Team(tmp_path)


def env_of(rec):
    return {"RDTEAM_ROLE": rec["role"], "RDTEAM_RUN": rec["id"]}


def hand_off(team, rec, marker="nothing special"):
    draft = team.root / "draft.md"
    draft.write_text(filled_handoff().replace("## Goals", f"{marker}\n\n## Goals"), encoding="utf-8")
    assert team.rdteam("handoff", str(draft), env=env_of(rec)) == 0


def context(team, rec):
    return team.lifecycle.memory.start_context(rec)


def test_hook_loads_goals_state_and_latest_handoff(team):
    team.rdteam("start")
    lead = team.live()["lead"]
    hand_off(team, lead, "OLD HANDOFF")
    team.system.sleep(1)
    hand_off(team, lead, "NEW HANDOFF")
    write_text(team.root / "docs/sdd/GOALS.md", "Status: approved by the human\nG1. ship it")
    write_text(team.lifecycle.memory.state_path(lead), "Doing: the import")

    env = {**os.environ, **env_of(lead), "RDTEAM_PROJECT": str(team.root), "COPILOT_PLUGIN_ROOT": "x"}
    result = subprocess.run([sys.executable, str(LAUNCHER), "hook", "session-start"], input="{}", env=env,
                            capture_output=True, text=True, encoding="utf-8", check=True)
    text = json.loads(result.stdout)["additionalContext"]
    for expected in ("G1. ship it", "Doing: the import", "NEW HANDOFF", lead["id"], str(LAUNCHER)):
        assert expected in text
    assert "OLD HANDOFF" not in text and "{" not in text


def test_draft_goals_do_not_count(team):
    write_text(team.root / "docs/sdd/GOALS.md", "Status: draft\nG1. maybe")
    text = context(team, team.add_worker())
    assert "G1. maybe" not in text and "no work starts" in text


def test_worker_gets_only_the_handoff_of_its_own_task(team):
    records = team.lifecycle.records
    first = team.add_worker(task="T1")
    write_text(team.lifecycle.memory.state_path(first), "Doing: half of T1")
    hand_off(team, first, "HANDOFF OF T1")
    same, other, none = (records.create("builder", team.system, task=task) for task in ("T1", "T2", None))
    assert "HANDOFF OF T1" in context(team, same) and "half of T1" in context(team, same)
    for rec in (other, none):
        assert "T1" not in context(team, rec)


def test_parallel_workers_have_their_own_state(team):
    memory = team.lifecycle.memory
    assert memory.state_path(team.add_worker()) != memory.state_path(team.add_worker())


def test_refresh_closes_old_only_after_new_is_alive(team):
    team.rdteam("start")
    old = team.live()["lead"]
    assert team.rdteam("refresh", env=env_of(old)) != 0 and "handoff" in team.text
    hand_off(team, old)

    team.system.on_open_tab = lambda argv: None
    assert team.rdteam("refresh", env=env_of(old)) != 0
    assert "close_requested" not in team.lifecycle.records.load(old["id"]), "without a new Lead the old one stays"

    def tab_opens(argv):
        assert "close_requested" not in team.lifecycle.records.load(old["id"])
        team.tab_opens(argv)

    team.system.on_open_tab = tab_opens
    assert team.rdteam("refresh", env=env_of(old)) == 0
    assert team.lifecycle.records.load(old["id"])["close_requested"]
    assert team.live()["lead"]["id"] != old["id"]


def test_refresh_waits_for_running_workers(team):
    team.rdteam("start")
    lead = team.live()["lead"]
    hand_off(team, lead)
    team.add_worker()
    assert team.rdteam("refresh", env=env_of(lead)) != 0 and "builder" in team.text
    assert len(team.system.tabs) == 1


@pytest.mark.parametrize("used, refresh_at, expected", [(49, None, False), (50, None, True), (10, 10, True)])
def test_context_limit_asks_for_a_fresh_session(team, used, refresh_at, expected):
    if refresh_at:
        path = team.root / ".team/team.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "refresh_at": refresh_at}))
    team.rdteam("start")
    lead = team.live()["lead"]
    team.rdteam("context", str(used), env=env_of(lead))
    assert ("REFRESH" in team.text) is expected
    team.rdteam("status")
    assert f"{used} % context" in team.text


def test_start_recovers_dead_lead(team):
    team.rdteam("start")
    crashed = team.live()["lead"]
    write_text(team.lifecycle.memory.state_path(crashed), "Done: tests written")
    builder = team.add_worker(task="T7")
    for rec in (crashed, builder):
        for process in team.lifecycle.records.load(rec["id"])["processes"]:
            del team.system.processes[process["pid"]]
    orphan = team.add_worker("verifier", task="T8")
    team.rdteam("status")
    assert "ended unexpectedly" in team.text

    assert team.rdteam("start") == 0
    lead = team.live()["lead"]
    assert lead["id"] != crashed["id"]
    brief = team.lifecycle.brief_path(lead["id"]).read_text(encoding="utf-8")
    assert "T7" in brief and builder["id"] in brief, "Lead must know which step was interrupted"
    assert "T8" in brief and orphan["id"] in brief, "and which one still runs"
    assert "tests written" in context(team, lead)
    assert "ended unexpectedly" not in team.text
    assert team.lifecycle.records.load(crashed["id"])["status"] == "lost"


def test_normal_start_tells_nothing_about_a_crash(team):
    team.rdteam("start")
    brief = team.lifecycle.brief_path(team.live()["lead"]["id"]).read_text(encoding="utf-8")
    assert "unexpectedly" not in brief


@pytest.mark.parametrize("documents", ["docs/sdd", ".team/logs", ".team/handoffs/lead"])
def test_cleanup_never_deletes_decisions_or_progress(team, documents):
    kept = [team.root / documents / name for name in ("decisions.md", "progress.md", "feature/progress.md")]
    for path in kept:
        write_text(path, "important")
    team.rdteam("start")
    for number in range(8):
        team.system.sleep(1)
        hand_off(team, team.live()["lead"], f"handoff {number}")
    team.rdteam("stop", "--now")
    team.system.sleep(30 * 24 * 3600)
    assert team.rdteam("cleanup") == 0
    assert all(path.read_text(encoding="utf-8") == "important" for path in kept)
    assert "handoff 7" in team.lifecycle.memory.latest_handoff("lead").read_text(encoding="utf-8")


def test_cleanup_removes_old_sessions_and_archives_handoffs(team):
    team.rdteam("start")
    lead = team.live()["lead"]
    for number in range(8):
        team.system.sleep(1)
        hand_off(team, lead, f"handoff {number}")
    old = team.add_worker()
    team.lifecycle.records.update(old["id"], status="ended")
    write_text(team.lifecycle.report_path(old["id"]), "report")
    team.system.sleep(30 * 24 * 3600)
    recent = team.add_worker()
    team.lifecycle.records.update(recent["id"], status="ended")

    assert team.rdteam("cleanup") == 0
    assert {rec["id"] for rec in Records(team.root / ".team").all()} == {lead["id"], recent["id"]}
    assert not team.lifecycle.report_path(old["id"]).exists()
    memory = team.lifecycle.memory
    assert len(list(memory.handoff_dir("lead").glob("*.md"))) == 5
    assert "handoff 7" in memory.latest_handoff("lead").read_text(encoding="utf-8")
    assert len(list((team.root / ".team/archive").rglob("*.md"))) == 3


def test_only_working_roles_keep_the_machine_awake():
    assert lifecycle.awake_mode({"role": "lead", "vectorworks": False}) is None, "Lead may wait for days"
    assert lifecycle.awake_mode({"role": "builder", "vectorworks": False}) == "system"
    assert lifecycle.awake_mode({"role": "domain-qa", "vectorworks": True}) == "display"


def test_product_is_woken_when_lead_dies(team):
    team.rdteam("start")
    pid = team.live()["lead"]["processes"][0]["pid"]
    team.system.on_sleep = lambda: team.system.elapsed > 20 and team.system.processes.pop(pid, None)
    assert team.rdteam("wait") == 0
    assert "Lead ended unexpectedly" in team.text and team.system.elapsed > 20


def crash_leaving_the_inner_cli(team):
    """The Copilot CLI is an outer process that starts an inner one; here only the inner one survives."""
    team.rdteam("start")
    lead = team.live()["lead"]
    wrapper = lead["processes"][0]
    outer, inner = team.system.add(71, wrapper["pid"], 210), team.system.add(72, 71, 220)
    team.lifecycle.records.update(lead["id"], processes=[wrapper, outer, inner])
    del team.system.processes[wrapper["pid"]], team.system.processes[71]
    return lead


def test_leftover_of_a_crashed_lead_is_ended_before_a_new_one_starts(team):
    crashed = crash_leaving_the_inner_cli(team)
    team.rdteam("status")
    assert "ended unexpectedly" in team.text
    team.system.on_open_tab = lambda argv: (team.tab_opens(argv), team.system.processes.get(72) and pytest.fail(
        "two Leads at the same time"))
    assert team.rdteam("start") == 0
    assert team.system.terminated == [72]
    assert team.live()["lead"]["id"] != crashed["id"]
    assert crashed["id"] in team.lifecycle.brief_path(team.live()["lead"]["id"]).read_text(encoding="utf-8")


def test_stop_ends_a_leftover_that_can_no_longer_answer(team):
    crash_leaving_the_inner_cli(team)
    assert team.rdteam("stop", "--timeout", "10") == 0
    assert 72 not in team.system.processes


def test_replaced_session_can_no_longer_act(team):
    crashed = crash_leaving_the_inner_cli(team)
    assert team.rdteam("send", "human", "still here", env=env_of(crashed)) == 0
    team.rdteam("start")
    assert team.rdteam("send", "human", "still here", env=env_of(crashed)) != 0
    assert "no longer" in team.text


def test_fresh_session_does_not_refresh_again_at_once(team):
    """A new session already starts with a part of its context used; a low limit must not cause an endless chain."""
    path = team.root / ".team/team.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "refresh_at": 20}))
    team.rdteam("start")
    first = team.live()["lead"]
    team.rdteam("context", "25", env=env_of(first))
    assert "REFRESH" in team.text
    hand_off(team, first)
    team.rdteam("refresh", env=env_of(first))
    second = team.live()["lead"]
    for used, expected in ((25, False), (30, False), (35, True)):
        team.rdteam("context", str(used), env=env_of(second))
        assert ("REFRESH" in team.text) is expected, used


def test_worker_is_no_part_of_the_lead_that_started_it(team):
    """The processes of a worker are below Lead's. Lead may crash and the worker goes on."""
    team.rdteam("start")
    lead = team.live()["lead"]
    wrapper = lead["processes"][0]
    cli = team.system.add(71, wrapper["pid"], 210)
    team.system.add(72, 71, 220)
    team.system.add(73, 72, 230, name="pwsh")
    worker = team.lifecycle.records.create("builder", team.system, task="T1")
    team.lifecycle.records.claim(worker["id"], team.system.add(80, 73, 240, name="python"))
    team.system.add(81, 80, 250)
    seen = team.lifecycle._look_for_cli_processes(lead, [wrapper, cli])
    assert [p["pid"] for p in seen] == [wrapper["pid"], 71, 72]


def test_ended_processes_leave_the_record(team):
    """A session of many days starts and ends many processes."""
    team.rdteam("start")
    lead = team.live()["lead"]
    wrapper = lead["processes"][0]
    cli, old = team.system.add(71, wrapper["pid"], 210), team.system.add(72, 71, 220)
    del team.system.processes[72]
    team.system.add(74, 71, 260)
    seen = team.lifecycle._look_for_cli_processes(lead, [wrapper, cli, old])
    assert [p["pid"] for p in seen] == [wrapper["pid"], 71, 74]
    assert team.lifecycle.records.load(lead["id"])["processes"] == seen
