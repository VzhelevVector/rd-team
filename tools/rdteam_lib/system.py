"""Everything the launcher asks from the operating system; tests replace it with tests/fakes.py."""
import json
import os
import shutil
import subprocess
import time
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime

from . import budget, notify, terminal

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

    @property
    def own_pid(self):
        return os.getpid()

    def which(self, program):
        """Full path: a new terminal tab may have another PATH than the chat that opens it."""
        return shutil.which(program)

    def start(self, argv, cwd, env, output_file=None):
        """A child process that shares our terminal, or writes to a file."""
        argv = [shutil.which(argv[0]) or argv[0], *argv[1:]]
        if output_file is None:
            return subprocess.Popen(argv, cwd=cwd, env=env)
        with open(output_file, "wb") as stream:
            return subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream)

    def open_tab(self, title, cwd, argv):
        terminal.open_tab(title, cwd, argv)

    def keep_awake(self, mode):
        """Context manager: "system" prevents sleep, "display" also keeps the screen on, None changes nothing."""
        return backend.keep_awake(mode == "display") if mode else nullcontext()

    def run_shell(self, command, cwd, log):
        """Exit code of a command line of the project; its output goes to the log file."""
        # Without compiled copies a Python project can never be judged by code from before the last edit.
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        with open(log, "wb") as stream:
            return subprocess.run(command, shell=True, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=stream,
                                  stderr=subprocess.STDOUT).returncode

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
