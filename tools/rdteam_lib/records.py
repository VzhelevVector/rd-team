"""One JSON file per session that rd-team started, in .team/run/.

"processes" of a session starts with its launcher process (for the human's chat: the chat itself), followed by the
processes of the CLI. A CLI may consist of several: the Copilot CLI is an outer process that starts an inner one."""
from datetime import datetime
from pathlib import Path

from . import process
from .errors import Refused
from .files import read_json, write_json
from .locks import file_lock

STARTING_GRACE_SECONDS = 120
LIVE_STATES = ("starting", "running", "kill_failed")


class Records:
    def __init__(self, team_dir):
        self.dir = Path(team_dir) / "run"
        self.guard = self.dir / "records.lock"

    def path(self, run_id):
        return self.dir / f"{run_id}.json"

    def create(self, role, system, **fields):
        """A new session that has no process yet; its terminal tab records the processes itself."""
        now = system.now()
        base = f"{now:%Y%m%d-%H%M%S}-{role}"
        with file_lock(self.guard):
            run_id, number = base, 1
            while self.path(run_id).exists():
                number += 1
                run_id = f"{base}-{number}"
            rec = {**fields, "id": run_id, "role": role, "status": "starting", "processes": [],
                   "created": now.isoformat(timespec="seconds")}
            write_json(self.path(run_id), rec)
        return rec

    def load(self, run_id):
        path = self.path(run_id)
        try:
            return read_json(path)
        except FileNotFoundError:
            raise Refused(f"There is no session {run_id}.") from None
        except ValueError:
            raise Refused(f"The session record {path} is damaged. Close that session by hand and delete the file.") \
                from None

    def update(self, run_id, **changes):
        with file_lock(self.guard):
            rec = {**self.load(run_id), **changes}
            write_json(self.path(run_id), rec)
        return rec

    def claim(self, run_id, process):
        """The new process of a session takes over its record, unless the start was given up meanwhile."""
        with file_lock(self.guard):
            rec = self.load(run_id)
            if rec["status"] != "starting":
                raise Refused(f"Session {run_id} was cancelled before it came up.")
            rec.update(status="running", processes=[process])
            write_json(self.path(run_id), rec)
        return rec

    def all(self):
        """All sessions, oldest first."""
        return sorted((self.load(p.stem) for p in self.dir.glob("*.json")), key=lambda r: (r["created"], r["id"]))

    def is_live(self, rec, system):
        if rec["status"] not in LIVE_STATES:
            return False
        if rec["status"] == "starting" and not rec["processes"]:
            age = system.now() - datetime.fromisoformat(rec["created"])
            return age.total_seconds() < STARTING_GRACE_SECONDS
        return any(process.is_alive(p, system) for p in rec["processes"])

    def is_orphaned(self, rec, system):
        """The launcher process of the session is gone, but a part of its CLI still runs, out of anyone's control."""
        return (self.is_live(rec, system) and bool(rec["processes"])
                and not process.is_alive(rec["processes"][0], system))

    def live(self, system):
        return [rec for rec in self.all() if self.is_live(rec, system)]

    def kill(self, run_id, system):
        """End the session. What survives stays recorded, so the session counts as live and can be killed again."""
        left = process.kill(self.load(run_id)["processes"], system)
        if left:
            self.update(run_id, status="kill_failed", processes=[{"pid": p.pid, "created": p.created} for p in left])
            names = ", ".join(f"{p.name} (PID {p.pid})" for p in left)
            raise Refused(f"Session {run_id} could not be ended completely. Still running: {names}.")
        return self.update(run_id, status="killed")
