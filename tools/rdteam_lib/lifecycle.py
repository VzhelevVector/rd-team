"""Start, watch and stop the sessions of one project."""
import sys
from datetime import datetime
from pathlib import Path

from . import budget, copilot_cli, process, roles
from .config import goals_state
from .errors import Refused
from .files import write_text
from .locks import VwLock, file_lock
from .mailbox import format_message
from .memory import LAUNCHER, Memory
from .records import Records

TAB_TIMEOUT_SECONDS = 60
SETTLE_SECONDS = 3
CLOSE_GRACE_SECONDS = 15  # time for the last message after "rdteam leave"
POLL_SECONDS = 1
CLI_NAMES = ("copilot", "claude", "node")
HOST = "copilot"

LEAD_BRIEF = """The human started the team. Continue from your state and your last handoff, which you received at the
start of this session. If there is none, begin with "Before any work" in your instructions."""


class Lifecycle:
    def __init__(self, project, system, home):
        self.project = project
        self.system = system
        self.home = Path(home)
        self.records = Records(project.team_dir)
        self.memory = Memory(project)
        self.mailbox = self.memory.mailbox
        self.vectorworks = VwLock(home)
        self.stop_flag = project.team_dir / "STOP"
        self.pause_flag = project.team_dir / "PAUSE"

    def brief_path(self, run_id):
        return self.project.team_dir / "run" / f"{run_id}.brief.md"

    def report_path(self, run_id):
        return self.project.team_dir / "logs" / f"{run_id}.md"

    def usage_path(self, run_id):
        return self.project.team_dir / "logs" / f"{run_id}.usage.json"

    def live(self):
        """The newest live session of each role."""
        return {rec["role"]: rec for rec in self.records.live(self.system)}

    # --- one session

    def create_session(self, role, brief, max_credits, cwd=None, program=None, task=None):
        rec = self.records.create(role, self.system, task=task, cwd=str(cwd or self.project.root), program=program,
                                  max_credits=max_credits,
                                  vectorworks=role in self.project.config["vectorworks_roles"])
        write_text(self.brief_path(rec["id"]), brief)
        return rec

    def run_session(self, run_id, env):
        """Run the CLI of a recorded session as a child of this process until it ends. Returns its exit code."""
        me = {"pid": self.system.own_pid, "created": self.system.created(self.system.own_pid)}
        rec = self.records.claim(run_id, me)
        role = rec["role"]
        interactive = roles.load_roles()[role]["launch"] != "headless"
        report = self.report_path(run_id)
        report.parent.mkdir(parents=True, exist_ok=True)
        child = code = None
        try:
            if rec["vectorworks"]:
                self.vectorworks.acquire(run_id, self.project.root, role, [me], self.system)
            # The prompt stays short and plain: a .cmd starter would change quotes and line breaks.
            argv = copilot_cli.build_argv(
                role, roles.model_for(role, HOST, self.project.config["models"]),
                f"Your brief is in the file {self.brief_path(run_id)} - read it and do it.", interactive=interactive,
                title=f"{self.project.config['project']} {role}", usage_file=self.usage_path(run_id),
                max_credits=rec["max_credits"], env=env)
            if rec["program"]:
                argv[0] = rec["program"]
            child_env = {**env, "RDTEAM_ROLE": role, "RDTEAM_RUN": run_id, "RDTEAM_PROJECT": str(self.project.root)}
            child = self.system.start(argv, rec["cwd"], child_env, None if interactive else report)
            cli = {"pid": child.pid, "created": self.system.created(child.pid)}
            self.records.update(run_id, processes=[me, cli])
            if rec["vectorworks"]:
                self.vectorworks.acquire(run_id, self.project.root, role, [me, cli], self.system)
            code = self._wait(run_id, child, cli)
        finally:
            # After an error of the launcher the CLI may still run; then the session stays live in the records.
            if child is None or child.poll() is not None:
                if rec["vectorworks"]:
                    self.vectorworks.release(run_id)
                self.records.update(run_id, status="ended", exit_code=code, ended=self._now())
        return code

    def _wait(self, run_id, child, cli):
        close_at = None
        while child.poll() is None:
            if close_at is None and self.records.load(run_id).get("close_requested"):
                close_at = self.system.monotonic() + CLOSE_GRACE_SECONDS
            if close_at is not None and self.system.monotonic() >= close_at:
                if cli["created"]:
                    process.kill([cli], self.system)
                child.wait()
                return 0
            self.system.sleep(POLL_SECONDS)
        return child.wait()

    def _now(self):
        return self.system.now().isoformat(timespec="seconds")

    # --- the team

    def check_can_start(self, role, unknown_ok=False):
        """All reasons not to open a session, checked before anything is opened. Returns the credits it may use."""
        status = budget.check(self.system, self.home, unknown_ok)
        if role in self.project.config["vectorworks_roles"]:
            holder = self.vectorworks.holder(self.system)
            if holder:
                raise Refused(f"Vectorworks is used by {holder['role']} in {holder['project']}.")
        return None if status.remaining is None else int(status.remaining)

    def start(self, unknown_ok=False):
        """Open Lead if it does not run. Returns (Lead's record, True if it was opened now)."""
        with file_lock(self.project.team_dir / "start.lock"):
            lead = self.live().get("lead")
            if lead:
                return lead, False
            credits = self.check_can_start("lead", unknown_ok)
            for flag in (self.stop_flag, self.pause_flag):
                flag.unlink(missing_ok=True)
            return self.open_lead(credits), True

    def open_lead(self, credits):
        rec = self.create_session("lead", LEAD_BRIEF, credits, program=self.system.which(copilot_cli.PROGRAM))
        self.system.open_tab(f"{self.project.config['project']} - Lead", self.project.root,
                             [sys.executable, str(LAUNCHER), "session", rec["id"]])
        deadline = self.system.monotonic() + TAB_TIMEOUT_SECONDS
        while self.records.load(rec["id"])["status"] == "starting":
            if self.system.monotonic() >= deadline:
                self.records.kill(rec["id"], self.system)
                raise Refused(f"The tab for Lead did not come up within {TAB_TIMEOUT_SECONDS} s. Nothing runs now.")
            self.system.sleep(POLL_SECONDS)
        self.system.sleep(SETTLE_SECONDS)
        rec = self.records.load(rec["id"])
        if not self.records.is_live(rec, self.system):
            raise Refused(f"Lead ended right after the start (exit code {rec.get('exit_code')}). "
                          "The reason is in its tab.")
        return rec

    def register_product(self):
        """Remember the chat that called us as Product. It belongs to the human, so it is never closed by us.
        Returns True when this chat is Product."""
        chat = process.ancestor(self.system.own_pid, CLI_NAMES, self.system.table())
        if not chat:
            return False
        chat = {"pid": chat.pid, "created": chat.created}
        product = self.live().get("product")
        if product:
            return chat in product["processes"]
        rec = self.records.create("product", self.system, external=True)
        self.records.claim(rec["id"], chat)
        return True

    def stop_now(self):
        """End all sessions at once, workers before the Lead that started them."""
        self._set(self.stop_flag)
        failures = []
        for rec in reversed(self.records.live(self.system)):
            if rec.get("external"):
                self.records.update(rec["id"], status="ended")
                continue
            try:
                self.records.kill(rec["id"], self.system)
            except Refused as problem:
                failures.append(str(problem))
        if failures:
            raise Refused("\n".join(failures))

    def stop(self, timeout):
        """Ask all sessions to finish. Returns the roles that still run after the timeout."""
        self._set(self.stop_flag)
        deadline = self.system.monotonic() + timeout
        while True:
            live = self.records.live(self.system)
            working = [rec["role"] for rec in live if not rec.get("external")]
            if not working:
                for rec in live:
                    self.records.update(rec["id"], status="ended")
                return []
            if self.system.monotonic() >= deadline:
                return working
            self.system.sleep(POLL_SECONDS)

    def leave(self, run_id):
        """The session asks its launcher to close it. Only with a handoff, so that nothing is lost."""
        rec = self.records.load(run_id)
        handoff = rec.get("handoff")
        if not handoff or not self.memory.is_current(rec["role"], handoff):
            raise Refused("Write a handoff about your latest state first: rdteam handoff <file>.")
        self.records.update(run_id, close_requested=self._now())

    def pause(self):
        self._set(self.pause_flag)

    def resume(self):
        self.pause_flag.unlink(missing_ok=True)

    def _set(self, flag):
        write_text(flag, self._now() + "\n")

    def check_not_paused(self):
        if self.stop_flag.exists():
            raise Refused("The team is stopping. No new session is opened.")
        if self.pause_flag.exists():
            raise Refused("The team is paused by the human. No new session is opened.")

    def signal(self, role):
        """What a team session has to do now because the human said so, or None."""
        leave = "then run 'rdteam leave'" if role == "lead" else "then end with your report"
        if self.stop_flag.exists():
            return f"STOP: the human stops the team. Finish the current step, write state and handoff, {leave}."
        if self.pause_flag.exists():
            wait = "then run 'rdteam wait'" if role == "lead" else "then end with your report"
            return f"PAUSE: the human pauses the team. Finish the current step, write state and handoff, {wait}."
        return None

    # --- status

    def status_lines(self):
        config, live = self.project.config, self.live()
        lines = [f"Project: {config['project']} ({config['vcs']}), documents: {self.project.sdd_dir}",
                 f"Goals: {goals_state(self.project.goals_path)}", f"Team: {self._team_state(live)}"]
        newest = {rec["role"]: rec for rec in self.records.all()}
        for role, rec in newest.items():
            since = f"{datetime.fromisoformat(rec['created']):%Y-%m-%d %H:%M}"
            if role in live:
                task = f", task {live[role]['task']}" if live[role].get("task") else ""
                where = "a chat of the human" if rec.get("external") else f"session {live[role]['id']}"
                lines.append(f"  {role}: runs since {since}{task} ({where})")
            elif rec["status"] in ("starting", "running", "kill_failed") and not rec.get("external"):
                lines.append(f"  {role}: ended unexpectedly (session {rec['id']}). 'rdteam start' continues.")
        holder = self.vectorworks.holder(self.system)
        if holder:
            lines.append(f"Vectorworks: used by {holder['role']} in {holder['project']}")
        questions = self.mailbox.open_questions()
        if questions:
            lines.append("Waiting for the human:")
            lines += [f"  {format_message(question)}" for question in questions]
        lines.append(budget.read_status(self.system, self.home).line())
        return lines

    def _team_state(self, live):
        if not any(not rec.get("external") for rec in live.values()):
            return "not running"
        if self.stop_flag.exists():
            return "stopping"
        return "paused" if self.pause_flag.exists() else "running"
