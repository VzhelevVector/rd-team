"""Locks between processes: short file locks and the machine-wide Vectorworks lock."""
import os
import time
from contextlib import contextmanager
from pathlib import Path

from .errors import Refused
from .files import read_json, write_json
from .process import is_alive

LOCK_TIMEOUT_SECONDS = 5
LOCK_POLL_SECONDS = 0.05

if os.name == "nt":
    import msvcrt

    def _try_lock(fd):
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(fd):
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(fd):
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def _unlock(fd):
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def file_lock(path, timeout=LOCK_TIMEOUT_SECONDS):
    """One owner at a time, also between processes. The system releases it when the owner ends, also after a crash."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT)
    try:
        deadline = time.monotonic() + timeout
        while not _try_lock(fd):
            if time.monotonic() >= deadline:
                raise Refused(f"{path} is locked by another process. Try again.")
            time.sleep(LOCK_POLL_SECONDS)
        try:
            yield
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


def team_home(env=os.environ):
    """Folder shared by all projects of this user."""
    return Path(env.get("RDTEAM_HOME") or Path.home() / ".rd-team")


class VwLock:
    """Only one Vectorworks session on the machine, across all projects."""

    def __init__(self, home):
        self.path = Path(home) / "vectorworks.json"
        self.guard = Path(home) / "vectorworks.lock"

    def holder(self, system):
        """The session that uses Vectorworks now; an owner whose processes are gone does not count."""
        if not self.path.exists():
            return None
        owner = read_json(self.path)
        return owner if any(is_alive(p, system) for p in owner["processes"]) else None

    def acquire(self, run_id, project, role, processes, system):
        with file_lock(self.guard):
            owner = self.holder(system)
            if owner and owner["run_id"] != run_id:
                raise Refused(f"Vectorworks is used by {owner['role']} in {owner['project']} "
                              f"(session {owner['run_id']}). Only one Vectorworks session may run at a time.")
            write_json(self.path, {"run_id": run_id, "project": str(project), "role": role, "processes": processes})

    def release(self, run_id):
        with file_lock(self.guard):
            if self.path.exists() and read_json(self.path)["run_id"] == run_id:
                self.path.unlink()
