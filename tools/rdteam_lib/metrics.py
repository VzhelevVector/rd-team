"""What a task cost and how smoothly it went, derived from its record."""
import json
from datetime import datetime

LABELS = [("minutes", "Minutes"), ("credits_roles", "Credits of its roles"),
          ("credits_account", "Credits of the account meanwhile"), ("review_rounds", "Review rounds"),
          ("gate_runs", "Gate runs"), ("gate_failures", "failed"), ("ci_failures", "CI failures"),
          ("advisor_calls", "Advisor calls"), ("human_interventions", "Answers by the human"),
          ("bugs_after_merge", "Bugs after the merge"), ("tests_failed_first", "Tests failed before the change")]


def session_credits(usage_file):
    """AI credits of one session from the usage file of the Copilot CLI; 0 when there is none (yet)."""
    try:
        return json.loads(usage_file.read_text(encoding="utf-8")).get("totalNanoAiu", 0) / 1e9
    except (OSError, ValueError):
        return 0


def measure(task, credits_roles, credits_now, now):
    """The numbers of one task. What was known at its end is kept there; bugs can still be added later."""
    events = task["events"]
    end = next((event for event in events if event["kind"] == "finished"), None)
    if end:
        credits_roles, credits_now = end["credits_roles"], end["credits_now"]
        now = datetime.fromisoformat(end["time"])
    before = task.get("credits_at_start")
    # A lower number means that a new billing month began.
    account = credits_now - before if None not in (before, credits_now) and credits_now >= before else None

    def count(kind, **match):
        return sum(event["kind"] == kind and all(event.get(k) == v for k, v in match.items()) for event in events)

    return {"task": task["id"], "title": task["title"], "goal": task["goal"], "level": task["level"],
            "minutes": round((now - datetime.fromisoformat(task["started"])).total_seconds() / 60),
            "credits_roles": None if credits_roles is None else round(credits_roles, 1), "credits_account": account,
            "review_rounds": count("review", role="reviewer"), "gate_runs": count("gate", expect_fail=False),
            "gate_failures": count("gate", expect_fail=False, passed=False), "ci_failures": count("CI failure"),
            "advisor_calls": count("advisor"), "human_interventions": count("human"),
            "bugs_after_merge": count("bug after merge"), "tests_failed_first": task["tests_failed_first"]}


def format_metrics(metrics):
    values = []
    for key, label in LABELS:
        value = metrics[key]
        text = "unknown" if value is None else {True: "yes", False: "no"}[value] if isinstance(value, bool) else value
        values.append(f"{label}: {text}")
    return f"{metrics['task']} ({metrics['goal']}, level {metrics['level']}) {metrics['title']}\n  " + ", ".join(values)
