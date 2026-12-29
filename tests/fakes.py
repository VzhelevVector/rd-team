"""Replacements for the outside world: no real processes, tabs, clock or credits."""
from datetime import datetime, timedelta

from rdteam_lib import lifecycle
from rdteam_lib.cli import Context, main
from rdteam_lib.config import TEMPLATES, find_project
from rdteam_lib.files import write_json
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


class Team:
    """One project with a fake system; a new tab comes up at once, like a working terminal."""

    def __init__(self, folder, system=None):
        self.root = folder / "project"
        self.home = folder / "home"
        self.system = system or FakeSystem()
        self.root.mkdir()
        write_json(self.root / ".team" / "team.json", {"project": "demo", "vcs": "git"})
        self.lines = []
        self.sessions = {}
        self.next_pid = 1000
        self.system.on_open_tab = self.tab_opens

    @property
    def lifecycle(self):
        return lifecycle.Lifecycle(find_project(self.root), self.system, self.home)

    def tab_opens(self, argv):
        self.next_pid += 1
        self.lifecycle.records.claim(argv[-1], self.system.add(self.next_pid))

    def rdteam(self, *argv, env=None):
        self.lines.clear()
        ctx = Context(system=self.system, cwd=self.root, home=self.home, env=env or {}, out=self.lines.append)
        return main(list(argv), ctx)

    @property
    def text(self):
        return "\n".join(self.lines)

    def env(self, role):
        """Environment of a running session of this role; always the same session."""
        if role not in self.sessions:
            self.sessions[role] = self.add_worker(role)["id"]
        return {"RDTEAM_ROLE": role, "RDTEAM_RUN": self.sessions[role]}

    def live(self):
        return {rec["role"]: rec for rec in self.lifecycle.records.live(self.system)}

    def add_worker(self, role="builder", task=None):
        rec = self.lifecycle.records.create(role, self.system, task=task)
        self.next_pid += 1
        return self.lifecycle.records.claim(rec["id"], self.system.add(self.next_pid))


def filled_handoff():
    return (TEMPLATES / "handoff.md").read_text(encoding="utf-8").replace("<", "").replace(">", "")
