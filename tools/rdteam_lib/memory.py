"""What a session knows when it starts, and the handoff it leaves behind."""
import re
import sys
from datetime import datetime
from pathlib import Path

from .config import TEMPLATES, goals_state
from .errors import Refused
from .files import read_text, write_text
from .mailbox import Mailbox, format_message
from .records import Records
from .roles import is_headless

MAX_INJECTED_CHARS = 6000
HANDOFF_TIME = "%Y%m%d-%H%M%S-%f"  # file names sort by age
LAUNCHER = Path(__file__).resolve().parents[1] / "rdteam.py"


def _sections(text):
    parts = re.split(r"(?m)^## (.+)$", text)
    return {title.strip(): body.strip() for title, body in zip(parts[1::2], parts[2::2])}


def check_handoff(text):
    """Refuse a handoff the next session could not continue from."""
    template, found = _sections(read_text(TEMPLATES / "handoff.md")), _sections(text)
    missing = [title for title, hint in template.items() if found.get(title, "") in ("", hint)]
    if missing:
        raise Refused(f"The handoff is incomplete. Fill in: {', '.join(missing)}.")
    if len(re.findall(r"(?m)^\s*(?:[-*]|\d+\.) ", found["Next action"])) > 1:
        raise Refused("The handoff names several next actions. Name exactly one.")


class Memory:
    def __init__(self, project):
        self.project = project
        self.mailbox = Mailbox(project.team_dir)
        self.records = Records(project.team_dir)

    def state_path(self, rec):
        """Lead has one state for good; headless roles have one per session, because several may run in parallel."""
        name = rec["id"] if is_headless(rec["role"]) else rec["role"]
        return self.project.team_dir / "state" / f"{name}.md"

    def rules_path(self, name):
        return self.project.team_dir / "rules" / f"{name}.md"

    def add_rule(self, name, text):
        """An improvement the human agreed to; every new session of the role receives it."""
        path = self.rules_path(name)
        write_text(path, (read_text(path) if path.exists() else "") + f"- {' '.join(text.split())}\n")

    def handoff_dir(self, role):
        return self.project.team_dir / "handoffs" / role

    def latest_handoff(self, role):
        return max(self.handoffs(role), default=None)

    def handoffs(self, role):
        return sorted(self.handoff_dir(role).glob("[0-9]*.md"), key=lambda p: p.name)

    def earlier_work(self, rec):
        """(state file, handoff) this session continues from. A headless role continues only its own task."""
        if not is_headless(rec["role"]):
            return self.state_path(rec), self.latest_handoff(rec["role"])
        same_task = [r for r in self.records.all() if rec.get("task") and r["role"] == rec["role"]
                     and r.get("task") == rec["task"] and r["id"] != rec["id"]]
        if not same_task:
            return None, None
        return self.state_path(same_task[-1]), same_task[-1].get("handoff")

    def save_handoff(self, role, draft, now):
        """Check the draft and move it to the handoffs of the role."""
        draft = Path(draft)
        if not draft.is_file():
            raise Refused(f"There is no file {draft}.")
        text = read_text(draft)
        check_handoff(text)
        path = self.handoff_dir(role) / f"{now.strftime(HANDOFF_TIME)}.md"
        write_text(path, text)
        draft.unlink()
        return path

    def is_current(self, rec):
        """Whether the session wrote a handoff and did not work on afterwards."""
        if not rec.get("handoff"):
            return False
        return not _is_newer(self.state_path(rec), rec["handoff"])

    def start_context(self, rec):
        """Rules, goals, state and last handoff for a new team session."""
        project, role = self.project, rec["role"]
        rules = read_text(TEMPLATES / "session-rules.md")
        values = {"role": role, "run": rec["id"], "root": project.root, "documents": project.sdd_dir,
                  "team": project.team_dir, "state": self.state_path(rec), "templates": TEMPLATES,
                  "command": f'"{sys.executable}" "{LAUNCHER}"'}
        for name, value in values.items():
            rules = rules.replace("{" + name + "}", str(value))
        parts = [rules]
        goals = goals_state(project.goals_path)
        if goals == "approved":
            parts.append(_excerpt("Goals", project.goals_path))
        else:
            parts.append(f"# Goals\nGOALS.md is {goals}: no work starts before the human approves the goals.")
        for name in ("all", role):
            if self.rules_path(name).exists():
                parts.append(_excerpt("Rules of this project", self.rules_path(name)))
        state, handoff = self.earlier_work(rec)
        if handoff:
            parts.append(_excerpt("Your last handoff", handoff))
        if state and state.exists():
            parts.append(_excerpt("Your last state", state))
            if handoff and _is_newer(state, handoff):
                parts.append("The state is newer than the handoff: do not repeat the steps it lists as done.")
        if role == "lead":
            # A message is settled only when a later handoff covers it; Lead may have ended before it acted on it.
            saved = datetime.strptime(handoff.stem, HANDOFF_TIME).isoformat() if handoff else None
            messages = self.mailbox.since("lead", saved)
            if messages:
                parts.append("# Messages since your last handoff\n" + "\n".join(map(format_message, messages)))
        return "\n\n".join(parts)


def _is_newer(path, than):
    return path.exists() and path.stat().st_mtime > Path(than).stat().st_mtime


def _excerpt(title, path):
    text = read_text(path).strip()
    if len(text) > MAX_INJECTED_CHARS:
        text = text[:MAX_INJECTED_CHARS] + f"\n[shortened, read the rest in {path}]"
    return f"# {title} ({path})\n{text}"
