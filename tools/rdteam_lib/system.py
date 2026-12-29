"""Everything the launcher asks from the operating system; tests replace it with tests/fakes.py."""
import os
import time
from dataclasses import dataclass
from datetime import datetime

if os.name == "nt":
    from . import os_windows as backend
else:
    from . import os_posix as backend


@dataclass(frozen=True)
class Process:
    pid: int
    parent: int
    name: str
    created: int | None


class System:
    def table(self):
        """All processes of one snapshot; the creation time is None when it cannot be read."""
        return [Process(*row) for row in backend.table()]

    def created(self, pid):
        """Creation time of a running process, or None. With the PID it identifies one process for good."""
        return backend.created(pid)

    def terminate(self, pid, created, force=False):
        """End the process only if it still has this creation time."""
        return backend.terminate(pid, created, force)

    def now(self):
        return datetime.now()

    def monotonic(self):
        return time.monotonic()

    def sleep(self, seconds):
        time.sleep(seconds)
