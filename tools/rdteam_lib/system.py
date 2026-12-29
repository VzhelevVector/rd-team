"""Everything the launcher asks from the operating system; tests replace it with tests/fakes.py."""
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime

from . import budget, notify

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

    def run(self, argv, cwd=None, timeout=60):
        """(exit code, output) of a finished program; the error text when it failed."""
        try:
            result = subprocess.run([shutil.which(argv[0]) or argv[0], *argv[1:]], cwd=cwd, timeout=timeout,
                                    stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace")
        except (OSError, subprocess.TimeoutExpired) as error:
            return 127, str(error)
        return result.returncode, result.stdout if result.returncode == 0 else result.stderr or result.stdout

    def credits_used(self):
        """AI credits of this billing cycle, or None when GitHub does not tell."""
        code, output = self.run(["gh", "api", "/copilot_internal/user"])
        try:
            return budget.parse_credits(json.loads(output)) if code == 0 else None
        except ValueError:
            return None

    def notify(self, title, text):
        notify.show(title, text)

    def now(self):
        return datetime.now()

    def monotonic(self):
        return time.monotonic()

    def sleep(self, seconds):
        time.sleep(seconds)
