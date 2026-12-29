"""Start, watch and stop the sessions of one project."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

from . import budget, hosts, process, roles
from .config import goals_state
from .delivery import Delivery
from .errors import Refused
from .files import write_text
from .gate import Gate
from .metrics import measure, session_credits
from .locks import VwLock, file_lock
from .mailbox import format_message
from .memory import LAUNCHER, Memory
from .records import LIVE_STATES
from .tasks import Tasks
from .vcs import open_repository
from .worktrees import Worktrees

TAB_TIMEOUT_SECONDS = 60
SETTLE_SECONDS = 3
CLOSE_GRACE_SECONDS = 15  # time for the last message after "rdteam leave"
POLL_SECONDS = 1
EARLY_SECONDS = 10  # the CLI starts its inner processes in this time; later changes are rare
LOOK_SECONDS = 10
MIN_CONTEXT_WORK = 10  # % of the context a refreshed session uses before it may refresh again
CLI_NAMES = ("copilot", "claude", "node")

LEAD_BRIEF = """The human started the team. Continue from your state and your last handoff, which you received at the
start of this session. If there is none, begin with "Before any work" in your instructions."""


def awake_mode(rec):
    """What must not sleep while this session runs. Lead may wait for days, so it keeps nothing awake."""
    if rec["vectorworks"]:
        return "display"
    return "system" if roles.is_headless(rec["role"]) else None


class Lifecycle:
    def __init__(self, project, system, home, host="copilot"):
        self.host = host
        self.project = project
        self.system = system
        self.home = Path(home)
        self.memory = Memory(project)
        self.records = self.memory.records
        self.mailbox = self.memory.mailbox
        self.tasks = Tasks(project)
        self.gate = Gate(project, system, self.tasks)
        self.delivery = Delivery(project, system, self.tasks, self.mailbox)
        self.worktrees = Worktrees(project, system)
        self.vectorworks = VwLock(home)
        self.stop_flag = project.team_dir / "STOP"
        self.pause_flag = project.team_dir / "PAUSE"

    def repository(self, folder):
        """Version control of the folder a role works in: the project itself or a worktree."""
        return open_repository(self.project, self.system, folder)

    def check_role_may_work(self, role, task):
        """The core roles work only on a started task that is not stuck."""
        if role == "retro":
            return
        if role == "advisor":
            if task and self.tasks.advisor_calls_left(self.tasks.load(task)) <= 0:
                raise Refused(self.tasks.next_help(self.tasks.load(task)))
        elif task or roles.load_roles()[role]["core"]:
            self.tasks.check_may_continue(task)

    def start_task(self, name, title, goal, level, head):
        self.tasks.start(name, title, goal, level, head, self.system.now(), self._account_credits())

    def finish_task(self, name):
        """The numbers are stored now, because cleanup removes the files they come from."""
        now = self.system.now()
        self.tasks.check_may_continue(name)
        self.tasks.add_event(name, "finished", now, {"finished": now.isoformat()},
                             credits_roles=self._credits_of_roles(name), credits_now=self._account_credits())

    def _account_credits(self):
        return self.system.credits_used() if hosts.adapter(self.host).TRACKS_CREDITS else None

    def _credits_of_roles(self, name):
        """None when a part of the work ran in a tool that does not report credits."""
        sessions = [rec for rec in self.records.all() if rec.get("task") == name]
        if not all(hosts.adapter(rec["host"]).TRACKS_CREDITS for rec in sessions if "host" in rec):
            return None
        return sum(session_credits(self.usage_path(rec["id"])) for rec in sessions)

    def metrics(self, name):
        task = self.tasks.load(name)
        credits_now = None if task["finished"] else self._account_credits()
        return measure(task, self._credits_of_roles(name), credits_now, self.system.now())

    def brief_path(self, run_id):
        return self.project.team_dir / "run" / f"{run_id}.brief.md"

    def report_path(self, run_id):
        return self.project.team_dir / "logs" / f"{run_id}.md"

    def usage_path(self, run_id):
        return self.project.team_dir / "logs" / f"{run_id}.usage.json"

    def live(self):
        """The newest working session of each role."""
        return {rec["role"]: rec for rec in self.records.live(self.system)
                if not self.records.is_orphaned(rec, self.system)}

    # --- one session

    def host_for(self, role, host):
        """(tool, warning) for a role. Reviewer and Advisor need a model of another maker, which Claude Code does not
        have; the Copilot CLI has one, if it is installed."""
        overrides = self.project.config["models"]
        if (role in roles.INDEPENDENT_ROLES and role not in overrides and host == "claude"
                and self.system.which(hosts.adapter("copilot").PROGRAM)):
            return "copilot", None
        return host, roles.family_warning(role, host, overrides)

    def create_session(self, role, brief, max_credits, cwd=None, host=None, task=None, **fields):
        host = host or self.host
        rec = self.records.create(role, self.system, task=task, cwd=str(cwd or self.project.root), host=host,
                                  program=self.system.which(hosts.adapter(host).PROGRAM), max_credits=max_credits,
                                  vectorworks=role in self.project.config["vectorworks_roles"], **fields)
        write_text(self.brief_path(rec["id"]), brief)
        return rec

    def run_session(self, run_id, env):
        """Run the CLI of a recorded session as a child of this process until it ends. Returns its exit code."""
        me = {"pid": self.system.own_pid, "created": self.system.created(self.system.own_pid)}
        rec = self.records.claim(run_id, me)
        role = rec["role"]
        interactive = not roles.is_headless(role)
        report = self.report_path(run_id)
        report.parent.mkdir(parents=True, exist_ok=True)
        child = code = None
        try:
            if rec["vectorworks"]:
                self.vectorworks.acquire(run_id, self.project.root, role, [me], self.system)
            # The prompt stays short and plain: a .cmd starter would change quotes and line breaks.
            argv = hosts.adapter(rec["host"]).build_argv(
                role, roles.model_for(role, rec["host"], self.project.config["models"]),
                f"Your brief is in the file {self.brief_path(run_id)} - read it and do it.", interactive=interactive,
                title=f"{self.project.config['project']} {role}", usage_file=self.usage_path(run_id),
                max_credits=rec["max_credits"], env=env)
            if rec["program"]:
                argv[0] = rec["program"]
            child_env = {**hosts.child_environment(env), "RDTEAM_HOST": rec["host"], "RDTEAM_ROLE": role, "RDTEAM_RUN": run_id, "RDTEAM_PROJECT": str(self.project.root),
                         "RDTEAM_TASK": rec["task"] or ""}
            child = self.system.start(argv, rec["cwd"], child_env, None if interactive else report)
            cli = {"pid": child.pid, "created": self.system.created(child.pid)}
            self._set_processes(rec, [me, cli])
            with self.system.keep_awake(awake_mode(rec)):
                code = self._wait(rec, child, [me, cli])
        finally:
            # After an error of the launcher the CLI may still run; then the session stays live in the records.
            if child is None or child.poll() is not None:
                if rec["vectorworks"]:
                    self.vectorworks.release(run_id)
                self.records.update(run_id, status="ended", exit_code=code, ended=self._now())
        return code

    def _set_processes(self, rec, processes):
        self.records.update(rec["id"], processes=processes)
        if rec["vectorworks"]:
            self.vectorworks.acquire(rec["id"], self.project.root, rec["role"], processes, self.system)

    def _wait(self, rec, child, processes):
        """Until the CLI ends or asks to be closed. Nothing of the CLI is left running afterwards."""
        started = look_at = self.system.monotonic()
        close_at = None
        while child.poll() is None:
            now = self.system.monotonic()
            if now >= look_at:
                look_at = now + (POLL_SECONDS if now - started < EARLY_SECONDS else LOOK_SECONDS)
                processes = self._look_for_cli_processes(rec, processes)
            if close_at is None and self.records.load(rec["id"]).get("close_requested"):
                close_at = now + CLOSE_GRACE_SECONDS
            if close_at is not None and now >= close_at:
                break
            self.system.sleep(POLL_SECONDS)
        closed_by_us = child.poll() is None
        process.kill([p for p in processes[1:] if p["created"]], self.system)
        code = child.wait()
        return 0 if closed_by_us else code

    def _look_for_cli_processes(self, rec, processes):
        """The launcher and the CLI processes that run now, without those of the roles this session started."""
        others = [other["processes"][0]["pid"] for other in self.records.live(self.system)
                  if other["id"] != rec["id"] and other["processes"] and not other.get("external")]
        first = (processes[1]["pid"], processes[1]["created"])
        tree = process.own_tree(processes[1:], self.system.table(), without=others)
        current = processes[:1] + [{"pid": p.pid, "created": p.created} for p in tree
                                   if (p.pid, p.created) == first or process.program(p) in CLI_NAMES]
        if current != processes and len(current) > 1:
            processes = current
            self._set_processes(rec, processes)
        return processes

    def _now(self):
        return self.system.now().isoformat(timespec="seconds")

    # --- the team

    def check_can_start(self, role, unknown_ok=False, host=None):
        """All reasons not to open a session, checked before anything is opened. Returns the credits it may use."""
        tracks_credits = hosts.adapter(host or self.host).TRACKS_CREDITS
        status = budget.check(self.system, self.home, unknown_ok) if tracks_credits else None
        if role in self.project.config["vectorworks_roles"]:
            holder = self.vectorworks.holder(self.system)
            if holder:
                raise Refused(f"Vectorworks is used by {holder['role']} in {holder['project']}.")
        return int(status.remaining) if status and status.remaining is not None else None

    def start(self, unknown_ok=False):
        """Open Lead if it does not run. Returns (Lead's record, True if it was opened now)."""
        with file_lock(self.project.team_dir / "start.lock"):
            lead = self.live().get("lead")
            if lead:
                return lead, False
            credits = self.check_can_start("lead", unknown_ok)
            for flag in (self.stop_flag, self.pause_flag):
                flag.unlink(missing_ok=True)
            return self.open_lead(credits, self._recover()), True

    def _recover(self):
        """After a crash or a reboot: close the records of dead sessions and tell Lead what was interrupted."""
        lost, running = [], []
        for rec in self.records.all():
            if rec.get("external") or rec["status"] not in LIVE_STATES:
                continue
            is_live = self.records.is_live(rec, self.system)
            if self.records.is_orphaned(rec, self.system):
                self.records.kill(rec["id"], self.system)
                is_live = False
            if not is_live:
                self.records.update(rec["id"], status="lost")
            (running if is_live else lost).append(
                f"- {rec['role']}, task {rec.get('task') or '-'}, session {rec['id']}, "
                f"brief {self.brief_path(rec['id'])}, report {self.report_path(rec['id'])}")
        text = ""
        if lost:
            text += "\n\nThese sessions ended unexpectedly. Check what is finished before you repeat a step:\n"
            text += "\n".join(lost)
        if running:
            text += "\n\nThese sessions still run. Wait for their reports, do not start them again:\n"
            text += "\n".join(running)
        return text

    def refresh(self, run_id):
        """Replace Lead by a fresh session. The old one is closed only after the new one runs."""
        old = self.records.load(run_id)
        if roles.is_headless(old["role"]):
            raise Refused("A headless role does not refresh itself: end with a report that says what is left. "
                          "Lead starts you again with your handoff.")
        self._check_handoff(old)
        workers = [rec["role"] for rec in self.records.live(self.system)
                   if rec["id"] != run_id and not rec.get("external")]
        if workers:
            raise Refused(f"Still running: {', '.join(workers)}. Refresh after their reports.")
        with file_lock(self.project.team_dir / "start.lock"):
            new = self.open_lead(self.check_can_start("lead"), refreshed_from=run_id)
            self.records.update(run_id, close_requested=self._now())
        return new

    def report_context(self, run_id, used):
        """True when the session should hand over to a fresh one."""
        rec = self.records.load(run_id)
        at_start = rec.get("context_at_start", used)
        self.records.update(run_id, context=used, context_at_start=at_start)
        limit = self.project.config["refresh_at"]
        if rec.get("refreshed_from"):
            limit = max(limit, at_start + MIN_CONTEXT_WORK)
        return used >= limit

    def open_lead(self, credits, news="", refreshed_from=None):
        rec = self.create_session("lead", LEAD_BRIEF + news, credits, refreshed_from=refreshed_from)
        try:
            self.system.open_tab(f"{self.project.config['project']} - Lead", self.project.root,
                                 [sys.executable, str(LAUNCHER), "session", rec["id"]])
        except (Refused, OSError):
            self.records.kill(rec["id"], self.system)
            raise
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
            for rec in self.records.live(self.system):
                if not rec.get("external") and self.records.is_orphaned(rec, self.system):
                    self.records.kill(rec["id"], self.system)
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
        self._check_handoff(self.records.load(run_id))
        self.records.update(run_id, close_requested=self._now())

    def _check_handoff(self, rec):
        if not self.memory.is_current(rec):
            raise Refused("Write a handoff about your latest state first: rdteam handoff <file>.")

    def cleanup(self, days):
        """Remove the files of sessions that ended long ago and archive old handoffs. Only names that rd-team gave
        itself are touched. Returns (removed sessions, archived handoffs)."""
        limit = self.system.now() - timedelta(days=days)
        removed = archived = 0
        for rec in self.records.all():
            if self.records.is_live(rec, self.system) or datetime.fromisoformat(rec["created"]) > limit:
                continue
            files = [self.brief_path(rec["id"]), self.report_path(rec["id"]), self.usage_path(rec["id"])]
            if roles.is_headless(rec["role"]):
                files.append(self.memory.state_path(rec))
            for path in (*files, self.records.path(rec["id"])):
                path.unlink(missing_ok=True)
            removed += 1
        for role in roles.load_roles():
            for path in self.memory.handoffs(role)[:-self.project.config["keep_handoffs"]]:
                target = self.project.team_dir / "archive" / role / path.name
                target.parent.mkdir(parents=True, exist_ok=True)
                path.replace(target)
                archived += 1
        if not any(roles.is_headless(rec["role"]) for rec in self.records.live(self.system)):
            self.worktrees.remove_merged()
        return removed, archived

    def open_question_tab(self, env):
        """A plain chat for side questions. It belongs to the human: no record, never closed by us."""
        name, tool = self.project.config["project"], hosts.adapter(self.host)
        argv = tool.build_ask_argv(
            f"{name} questions", "The human has side questions about this project. Read only, change no files. The state "
            f"of the AI team that works here: run python {LAUNCHER} status. Greet the human in one line.", env)
        self.system.open_tab(f"{name} - Ask", self.project.root,
                             [self.system.which(tool.PROGRAM) or argv[0], *argv[1:]])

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

    def check_still_ours(self, run_id):
        """A session that was replaced or given up must not go on beside its successor."""
        status = self.records.load(run_id)["status"]
        if status not in LIVE_STATES:
            raise Refused(f"This session no longer belongs to the team (it is recorded as {status}). Change nothing "
                          "more and end here.")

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
                context = f", {rec['context']} % context" if rec.get("context") is not None else ""
                lines.append(f"  {role}: runs since {since}{task}{context} ({where})")
            elif rec["status"] in LIVE_STATES and not rec.get("external"):
                lines.append(f"  {role}: ended unexpectedly (session {rec['id']}). 'rdteam start' continues.")
        holder = self.vectorworks.holder(self.system)
        if holder:
            lines.append(f"Vectorworks: used by {holder['role']} in {holder['project']}")
        questions = self.mailbox.open_questions()
        if questions:
            lines.append("Waiting for the human:")
            lines += [f"  {format_message(question)}" for question in questions]
        if hosts.adapter(self.host).TRACKS_CREDITS:
            lines.append(budget.read_status(self.system, self.home).line())
        else:
            lines.append("Credits: not tracked for Claude Code")
        return lines

    def _team_state(self, live):
        if not any(not rec.get("external") for rec in live.values()):
            return "not running"
        if self.stop_flag.exists():
            return "stopping"
        return "paused" if self.pause_flag.exists() else "running"
