"""In-memory replacement of rdteam_lib.system.System: no real processes, no real clock."""
from datetime import datetime, timedelta

from rdteam_lib.system import Process


class FakeSystem:
    def __init__(self, *processes):
        self.processes = {p.pid: p for p in processes}
        self.terminated = []
        self.unkillable = set()
        self.elapsed = 0.0
        self.start = datetime(2026, 12, 29, 12, 0, 0)
        self.credits = 1000
        self.notifications = []
        self.commands = {}  # program name -> (exit code, output)
        self.tabs = []
        self.on_open_tab = lambda argv: None
        self.on_sleep = lambda: None
        self.own_pid = 0

    def run(self, argv, cwd=None, timeout=60):
        return self.commands.get(argv[0], (127, f"{argv[0]} not found"))

    def which(self, program):
        return program

    def open_tab(self, title, cwd, argv):
        self.tabs.append(argv)
        self.on_open_tab(argv)

    def notify(self, title, text):
        self.notifications.append((title, text))

    def credits_used(self):
        return self.credits

    def add(self, pid, parent=1, created=100, name="copilot"):
        self.processes[pid] = Process(pid, parent, name, created)
        return {"pid": pid, "created": created}

    def table(self):
        return list(self.processes.values())

    def created(self, pid):
        process = self.processes.get(pid)
        return process.created if process else None

    def terminate(self, pid, created, force=False):
        if self.created(pid) != created:
            return False
        self.terminated.append(pid)
        if pid not in self.unkillable:
            del self.processes[pid]
        return True

    def now(self):
        return self.start + timedelta(seconds=self.elapsed)

    def monotonic(self):
        return self.elapsed

    def sleep(self, seconds):
        self.elapsed += seconds
        self.on_sleep()
