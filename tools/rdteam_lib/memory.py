"""What a session knows when it starts, and the handoff it leaves behind."""
import re
import sys
from datetime import datetime
from pathlib import Path

from .config import TEMPLATES, goals_state
from .errors import Refused
from .files import read_text, write_text
from .mailbox import Mailbox, format_message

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

    def state_path(self, role):
        return self.project.team_dir / "state" / f"{role}.md"

    def handoff_dir(self, role):
        return self.project.team_dir / "handoffs" / role

    def latest_handoff(self, role):
        return max(self.handoff_dir(role).glob("*.md"), key=lambda p: p.name, default=None)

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

    def is_current(self, role, handoff):
        """False when the role worked on after it wrote the handoff."""
        state = self.state_path(role)
        return not state.exists() or state.stat().st_mtime <= Path(handoff).stat().st_mtime

    def start_context(self, role, run_id):
        """Rules, goals, state and last handoff for a new team session."""
        project = self.project
        rules = read_text(TEMPLATES / "session-rules.md")
        values = {"role": role, "run": run_id or "-", "root": project.root, "documents": project.sdd_dir,
                  "team": project.team_dir, "state": self.state_path(role), "templates": TEMPLATES,
                  "command": f'"{sys.executable}" "{LAUNCHER}"'}
        for name, value in values.items():
            rules = rules.replace("{" + name + "}", str(value))
        parts = [rules]
        goals = goals_state(project.goals_path)
        if goals == "approved":
            parts.append(_excerpt("Goals", project.goals_path))
        else:
            parts.append(f"# Goals\nGOALS.md is {goals}: no work starts before the human approves the goals.")
        if self.state_path(role).exists():
            parts.append(_excerpt("Your last state", self.state_path(role)))
        handoff = self.latest_handoff(role)
        if handoff:
            parts.append(_excerpt("Your last handoff", handoff))
        if role == "lead":
            # A message is settled only when a later handoff covers it; Lead may have ended before it acted on it.
            saved = datetime.strptime(handoff.stem, HANDOFF_TIME).isoformat() if handoff else None
            messages = self.mailbox.since("lead", saved)
            if messages:
                parts.append("# Messages since your last handoff\n" + "\n".join(map(format_message, messages)))
        return "\n\n".join(parts)


def _excerpt(title, path):
    text = read_text(path).strip()
    if len(text) > MAX_INJECTED_CHARS:
        text = text[:MAX_INJECTED_CHARS] + f"\n[shortened, read the rest in {path}]"
    return f"# {title} ({path})\n{text}"
