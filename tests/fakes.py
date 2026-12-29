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
