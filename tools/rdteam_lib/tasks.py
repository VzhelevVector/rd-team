"""One record per task: what happened to it, in order. The limits for retries and reviews are derived from it."""
import re

from .config import goals_state
from .errors import Refused
from .files import read_json, read_text, write_json
from .locks import file_lock

NAME = re.compile(r"[A-Za-z0-9][\w.-]*")
ASK = "Ask the human: rdteam ask-human \"...\" --blocking --task {task}. The answer allows the next attempt."


class Tasks:
    def __init__(self, project):
        self.project = project
        self.dir = project.team_dir / "tasks"
        self.guard = self.dir / "tasks.lock"

    def path(self, name):
        return self.dir / f"{name}.json"

    def names(self):
        return [task["id"] for task in sorted(map(read_json, self.dir.glob("*.json")), key=lambda t: t["started"])]

    def load(self, name):
        if not name:
            raise Refused("Name the task with --task <id>. A new one begins with 'rdteam task start <id>'.")
        if not NAME.fullmatch(name) or not self.path(name).exists():
            raise Refused(f"There is no task '{name}'. Begin it with 'rdteam task start {name} --title ... --goal G1'.")
        return read_json(self.path(name))

    def check_goal(self, goal):
        """Whether to do work that serves no approved goal is the human's decision."""
        goals = self.project.goals_path
        if goals_state(goals) != "approved":
            raise Refused(f"No work starts before the human approves the goals in {goals}.")
        if not re.search(rf"\b{re.escape(goal)}\b", read_text(goals)):
            raise Refused(f"There is no goal {goal} in {goals}. If the task serves no goal, ask the human first.")

    def start(self, name, title, goal, level, base, now, credits=None):
        self.check_goal(goal)
        if not NAME.fullmatch(name):
            raise Refused("A task id consists of letters, digits, '.', '-' and '_'.")
        with file_lock(self.guard):
            if self.path(name).exists():
                raise Refused(f"Task {name} exists already.")
            task = {"id": name, "title": title, "goal": goal, "level": level, "base": base, "started": now.isoformat(),
                    "finished": None, "tests_failed_first": False, "credits_at_start": credits, "events": []}
            write_json(self.path(name), task)
        return task

    def add_event(self, name, kind, now, changes=None, **data):
        with file_lock(self.guard):
            task = {**self.load(name), **(changes or {})}
            task["events"].append({"kind": kind, "time": now.isoformat(), **data})
            write_json(self.path(name), task)
        return task

    def add_help(self, name, kind, now):
        """Help from outside ("advisor" or "human") allows new attempts."""
        return self.add_event(name, kind, now)

    @staticmethod
    def _since(task, *kinds):
        events = task["events"]
        last = max((i for i, event in enumerate(events) if event["kind"] in kinds), default=-1)
        return events[last + 1:]

    def repeated_failures(self, task):
        """Tests that failed in both of the last two attempts since somebody helped."""
        attempts = {}
        for event in self._since(task, "advisor", "human"):
            if event["kind"] == "gate" and not event["expect_fail"]:
                attempts.pop(event["fingerprint"], None)  # the same code again is the same attempt
                attempts[event["fingerprint"]] = event["failing"]
        last_two = list(attempts.values())[-2:]
        return [name for name in last_two[0] if name in last_two[1]] if len(last_two) == 2 else []

    def advisor_calls_left(self, task):
        used = sum(event["kind"] == "advisor" for event in self._since(task, "human"))
        return self.project.config["advisor_calls"] - used

    def next_help(self, task):
        """Who has to be asked when a task is stuck."""
        if self.advisor_calls_left(task) > 0:
            return (f"Ask Advisor first: rdteam run-role advisor --task {task['id']} --brief "
                    "\"goal; what was tried; what fails\".")
        return "The Advisor calls are used up. " + ASK.format(task=task["id"])

    def check_attempt(self, task, fingerprint):
        """Before a run with changed code: the third attempt at the same test needs a new idea."""
        last = last_event(task, "gate")
        repeated = self.repeated_failures(task)
        if repeated and last["fingerprint"] != fingerprint:
            raise Refused(f"Failed twice in a row: {', '.join(repeated)}. {self.next_help(task)}")

    def review_rounds(self, task):
        return [event for event in self._since(task, "human")
                if event["kind"] == "review" and event["role"] == "reviewer"]

    def review_limit_reached(self, task):
        rounds = self.review_rounds(task)
        return bool(rounds) and rounds[-1]["verdict"] == "block" and len(rounds) >= self.project.config["review_rounds"]

    def check_may_continue(self, name):
        task = self.load(name)
        if task["finished"]:
            raise Refused(f"Task {name} is finished. Begin a new one with 'rdteam task start'.")
        if self.review_limit_reached(task):
            raise Refused(f"{len(self.review_rounds(task))} review rounds did not settle task {name}. "
                          + ASK.format(task=name))
        return task


def last_event(task, kind, **match):
    return next((event for event in reversed(task["events"])
                 if event["kind"] == kind and all(event.get(key) == value for key, value in match.items())), None)
