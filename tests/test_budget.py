from datetime import datetime

import pytest

from fakes import FakeSystem
from rdteam_lib import budget
from rdteam_lib.cli import Context, main
from rdteam_lib.errors import Refused


def system_with(used):
    system = FakeSystem()
    system.credits = used
    return system


@pytest.mark.parametrize("used, level, crossed", [
    (79_999, "ok", None),
    (80_000, "warn", 80_000),
    (90_000, "warn", 90_000),
    (99_960, "warn", 90_000),
    (99_980, "stop", 90_000),  # less than one session needs
    (100_000, "stop", 90_000),
])
def test_budget_thresholds(tmp_path, used, level, crossed):
    status = budget.read_status(system_with(used), tmp_path)
    assert (status.level, status.crossed) == (level, crossed)


def test_reached_budget_blocks_with_the_numbers(tmp_path):
    with pytest.raises(Refused, match="100,000"):
        budget.check(system_with(100_500), tmp_path)
    assert budget.check(system_with(10), tmp_path).level == "ok"


def test_unknown_budget_blocks_without_override(tmp_path):
    with pytest.raises(Refused, match="gh auth status"):
        budget.check(system_with(None), tmp_path)
    assert budget.check(system_with(None), tmp_path, unknown_ok=True).level == "unknown"


def test_alarm_once_per_level_per_month(tmp_path):
    system = system_with(81_000)
    budget.check(system, tmp_path)
    budget.check(system, tmp_path)
    assert len(system.notifications) == 1
    system.credits = 91_000
    budget.check(system, tmp_path)
    assert len(system.notifications) == 2
    system.credits = 100_000
    for _ in range(2):
        with pytest.raises(Refused):
            budget.check(system, tmp_path)
    assert len(system.notifications) == 3
    system.start = datetime(2027, 1, 2)
    system.credits = 81_000
    budget.check(system, tmp_path)
    assert len(system.notifications) == 4


def test_only_the_human_raises_the_stop(tmp_path):
    system = system_with(100_000)

    def run(env):
        ctx = Context(system=system, cwd=tmp_path, home=tmp_path, env=env, out=lambda _: None)
        return main(["budget", "--stop-at", "120000"], ctx)

    assert run({"RDTEAM_ROLE": "lead"}) != 0
    assert budget.read_status(system, tmp_path).level == "stop"
    assert run({}) == 0
    assert budget.read_status(system, tmp_path).level == "warn"


@pytest.mark.parametrize("answer, used", [
    ({"quota_snapshots": {"chat": {"credits_used": 0}, "premium_interactions": {"credits_used": 55421}}}, 55421),
    ({"quota_snapshots": {"chat": {}}}, None),
    ({"quota_snapshots": None}, None),
    ([], None),
])
def test_credits_come_from_the_quota_snapshots(answer, used):
    assert budget.parse_credits(answer) == used
