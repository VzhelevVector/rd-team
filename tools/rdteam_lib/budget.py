"""Monthly AI-credit budget, shared by all projects of this user."""
from dataclasses import dataclass
from pathlib import Path

from .errors import Refused
from .files import read_json, write_json
from .locks import file_lock

WARN_AT = (80_000, 90_000)
STOP_AT = 100_000
MIN_SESSION_CREDITS = 30  # smallest limit the Copilot CLI accepts for one session


@dataclass(frozen=True)
class Status:
    level: str  # ok | warn | stop | unknown
    used: float | None
    stop_at: int
    crossed: int | None = None

    @property
    def remaining(self):
        return None if self.used is None else self.stop_at - self.used

    def line(self):
        if self.used is None:
            return f"AI credits used this month: unknown (stop at {self.stop_at:,})"
        return f"AI credits used this month: {self.used:,.0f} of {self.stop_at:,}"


def parse_credits(answer):
    """Credits used in this billing cycle from the answer of GET /copilot_internal/user, or None."""
    snapshots = answer.get("quota_snapshots") if isinstance(answer, dict) else None
    if not isinstance(snapshots, dict):
        return None
    used = [s["credits_used"] for s in snapshots.values()
            if isinstance(s, dict) and isinstance(s.get("credits_used"), (int, float))]
    return sum(used) if used else None


def _state_path(home):
    return Path(home) / "budget.json"


def _load_state(home):
    path = _state_path(home)
    return read_json(path) if path.exists() else {}


def _guard(home):
    return file_lock(Path(home) / "budget.lock")


def read_status(system, home):
    used = system.credits_used()
    stop_at = _load_state(home).get("stop_at", STOP_AT)
    if used is None:
        return Status("unknown", None, stop_at)
    crossed = max((limit for limit in WARN_AT if used >= limit), default=None)
    if stop_at - used < MIN_SESSION_CREDITS:
        level = "stop"
    else:
        level = "warn" if crossed else "ok"
    return Status(level, used, stop_at, crossed)


def _alarm_once(status, system, home):
    """One notification per level and month, no matter which project notices it first."""
    level = "stop" if status.level == "stop" else status.crossed
    month = f"{system.now():%Y-%m}"
    with _guard(home):
        state = _load_state(home)
        alarmed = state.get("alarmed", []) if state.get("month") == month else []
        if level in alarmed:
            return
        write_json(_state_path(home), {**state, "month": month, "alarmed": [*alarmed, level]})
    system.notify("rd-team budget", status.line())


def check(system, home, unknown_ok=False):
    """Called before every new session."""
    status = read_status(system, home)
    if status.level in ("warn", "stop"):
        _alarm_once(status, system, home)
    if status.level == "stop":
        raise Refused(f"The AI-credit budget is reached. {status.line()}. "
                      "Only the human can raise it: rdteam budget --stop-at <credits>.")
    if status.level == "unknown" and not unknown_ok:
        raise Refused("The AI credits used this month could not be read. Check 'gh auth status'. "
                      "The human can start anyway with --budget-unknown-ok.")
    return status


def set_stop(home, credits):
    with _guard(home):
        write_json(_state_path(home), {**_load_state(home), "stop_at": credits})
