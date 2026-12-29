"""Messages between the human, Lead and the other roles, in .team/mailbox.json."""
from pathlib import Path

from .errors import Refused
from .files import read_json, write_json
from .locks import file_lock

RECEIVERS = ("lead", "human")  # the two that live long enough to read messages


class Mailbox:
    def __init__(self, team_dir):
        self.path = Path(team_dir) / "mailbox.json"
        self.guard = Path(team_dir) / "mailbox.lock"

    def all(self):
        return read_json(self.path) if self.path.exists() else []

    def _add(self, messages, sender, to, text, now, **fields):
        if to not in RECEIVERS:
            raise Refused(f"Messages can go to {' or '.join(RECEIVERS)}, not to '{to}'.")
        if not text.strip():
            raise Refused("The message is empty.")
        # O- goes out to the human, I- comes in to the team.
        prefix = "O-" if to == "human" else "I-"
        number = 1 + sum(m["id"].startswith(prefix) for m in messages)
        message = {"id": f"{prefix}{number}", "time": now.isoformat(), "from": sender, "to": to, "kind": "message",
                   "text": text.strip(), "delivered": None, **fields}
        messages.append(message)
        write_json(self.path, messages)
        return message

    def send(self, sender, to, text, now):
        with file_lock(self.guard):
            return self._add(self.all(), sender, to, text, now)

    def ask(self, sender, text, now, blocking=False, default=None, task=None):
        if not blocking and not default:
            raise Refused("A question that does not block needs --default: the team continues with it.")
        with file_lock(self.guard):
            return self._add(self.all(), sender, "human", text, now, kind="question", blocking=blocking,
                             default=default, answered=False, task=task)

    def answer(self, reference, text, now):
        """The answer goes to Lead: the role that asked may have ended meanwhile."""
        with file_lock(self.guard):
            messages = self.all()
            question = next((m for m in messages if m["id"] == reference and m["kind"] == "question"), None)
            if not question or question["answered"]:
                waiting = ", ".join(q["id"] for q in self._open(messages)) or "none"
                reason = "is already answered" if question else "is not a question"
                raise Refused(f"{reference} {reason}. Open questions: {waiting}.")
            question["answered"] = True
            return self._add(messages, "human", "lead", text, now, kind="answer", re=reference,
                             question=question["text"], asked_by=question["from"], task=question.get("task"))

    @staticmethod
    def _open(messages, blocking=None):
        return [m for m in messages if m["kind"] == "question" and not m["answered"]
                and (blocking is None or m["blocking"] == blocking)]

    def open_questions(self, blocking=None):
        return self._open(self.all(), blocking)

    def receive(self, reader, now):
        """New messages for this reader; they count as delivered from now on."""
        with file_lock(self.guard):
            messages = self.all()
            new = [m for m in messages if m["to"] == reader and not m["delivered"]]
            if new:
                for message in new:
                    message["delivered"] = now.isoformat()
                write_json(self.path, messages)
        return new

    def since(self, reader, moment):
        """Messages the reader has not seen, or saw only after this moment (ISO time, None = never)."""
        return [m for m in self.all() if m["to"] == reader
                and (not m["delivered"] or moment is None or m["delivered"] > moment)]


def format_message(message):
    head = f"{message['id']} from {message['from']}"
    if message["kind"] == "question":
        head += ", blocking question" if message["blocking"] else ", question (work continues with the default)"
        default = f"\n  Default: {message['default']}" if message["default"] else ""
        return f"{head}: {message['text']}{default}"
    if message["kind"] == "answer":
        return f"{head}, answer to {message['re']} ({message['asked_by']} asked: {message['question']}): {message['text']}"
    return f"{head}: {message['text']}"
