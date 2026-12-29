"""Reviews, merging of pull requests and descriptions of Perforce changelists."""
import json
import re

from .config import TEMPLATES
from .errors import Refused
from .files import read_text, write_text
from .tasks import last_event

PR_FIELDS = "number,title,url,state,isDraft,baseRefName,headRefOid,files,statusCheckRollup"
GREEN = ("SUCCESS", "NEUTRAL", "SKIPPED")
FAILED = ("FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE")
REVIEWERS = ("reviewer", "security")


def check_review(verdict, text):
    """An approval must answer the question whether the change is general."""
    answer = re.search(r"(?mi)^\W*General solution\W+(yes|no)\b", text)
    if not answer:
        raise Refused("The review must answer in one line: \"General solution: yes|no - <why>\".")
    if verdict == "approve" and answer.group(1).lower() == "no":
        raise Refused("A test-specific patch is a blocking finding. Use 'rdteam review block'.")


def merge_blockers(pull_request, default_branch, task, config, questions, has_ci):
    """Every reason why this pull request must not be merged without the human."""
    blockers = []
    if not config["auto_merge"]:
        blockers.append("auto-merge is switched off")
    if pull_request["state"] != "OPEN":
        blockers.append(f"the pull request is {pull_request['state']}")
    if pull_request["isDraft"]:
        blockers.append("the pull request is a draft")
    if pull_request["baseRefName"] != default_branch:
        blockers.append(f"it goes into {pull_request['baseRefName']}, not into {default_branch}")
    protected = [f["path"] for f in pull_request["files"] if f["path"].startswith(tuple(config["protected_paths"]))]
    if protected:
        blockers.append(f"it changes protected paths: {', '.join(protected)}")
    checks = pull_request["statusCheckRollup"] or []
    not_green = [check.get("name") or check.get("context") for check in checks
                 if (check.get("conclusion") or check.get("state")) not in GREEN]
    if not_green:
        blockers.append(f"CI is not green: {', '.join(not_green)}")
    elif has_ci and not checks:
        blockers.append("CI has not reported yet")
    return blockers + _missing_evidence(task, pull_request["headRefOid"]) + (
        [f"blocking questions are open: {', '.join(q['id'] for q in questions)}"] if questions else [])


def _missing_evidence(task, head):
    """Gate and review count only for exactly the revision that would be merged."""
    missing = []
    gate = last_event(task, "gate", expect_fail=False)
    if not gate or not gate["passed"]:
        missing.append("the gate has not passed")
    elif not gate["clean"]:
        missing.append("the gate ran with uncommitted changes")
    elif gate["head"] != head:
        missing.append("the gate ran on another revision")
    review = last_event(task, "review", role="reviewer")
    if not review:
        missing.append("there is no review")
    elif review["verdict"] != "approve":
        missing.append("the last review has blocking findings")
    elif review["head"] != head:
        missing.append("the review is about another revision")
    security = last_event(task, "review", role="security")
    if security and security["verdict"] != "approve":
        missing.append("the security review has blocking findings")
    return missing


class Delivery:
    def __init__(self, project, system, tasks, mailbox):
        self.project = project
        self.system = system
        self.tasks = tasks
        self.mailbox = mailbox

    def review(self, name, role, verdict, text, head):
        if role not in REVIEWERS:
            raise Refused("Only Reviewer and Security submit reviews: nobody approves the work of the own side.")
        task = self.tasks.load(name)
        check_review(verdict, text)
        number = 1 + sum(event["kind"] == "review" for event in task["events"])
        path = self.project.team_dir / "logs" / f"review-{name}-{number}.md"
        write_text(path, text)
        return self.tasks.add_event(name, "review", self.system.now(), role=role, verdict=verdict, head=head,
                                    file=str(path))

    def _gh(self, *argv):
        code, output = self.system.run(["gh", *argv], cwd=self.project.root, timeout=120)
        if code != 0:
            raise Refused(f"gh {' '.join(argv[:2])} failed: {output.strip()}")
        return output

    def merge(self, number, name):
        if self.project.config["vcs"] != "git":
            raise Refused("In Perforce projects the human submits. Prepare the text with 'rdteam cl-description'.")
        task = self.tasks.load(name)
        pull_request = json.loads(self._gh("pr", "view", str(number), "--json", PR_FIELDS))
        default = json.loads(self._gh("repo", "view", "--json", "defaultBranchRef"))["defaultBranchRef"]["name"]
        blockers = merge_blockers(pull_request, default, task, self.project.config,
                                  self.mailbox.open_questions(blocking=True),
                                  any((self.project.root / ".github" / "workflows").glob("*.y*ml")))
        self._note_ci_failure(task, pull_request)
        if blockers:
            raise Refused(f"Pull request {number} is not merged: {'; '.join(blockers)}.")
        self._gh("pr", "comment", str(number), "--body-file", last_event(task, "review", role="reviewer")["file"])
        self._gh("pr", "merge", str(number), "--squash", "--delete-branch", "--match-head-commit",
                 pull_request["headRefOid"])
        self.tasks.add_event(name, "merged", self.system.now(), number=number)
        self.mailbox.send("lead", "human", f"Merged pull request {number}: {pull_request['title']} "
                          f"({pull_request['url']})", self.system.now())
        return pull_request

    def _note_ci_failure(self, task, pull_request):
        """For the metrics, once per revision."""
        head = pull_request["headRefOid"]
        failed = any((check.get("conclusion") or check.get("state")) in FAILED
                     for check in pull_request["statusCheckRollup"] or [])
        if failed and not last_event(task, "CI failure", head=head):
            self.tasks.add_event(task["id"], "CI failure", self.system.now(), head=head)

    def cl_description(self, name):
        """Text for the human's submit. A project can have its own form in .team/cl-description.md."""
        task = self.tasks.load(name)
        own = self.project.team_dir / "cl-description.md"
        text = read_text(own if own.exists() else TEMPLATES / "cl-description.md")
        gate = last_event(task, "gate", expect_fail=False)
        tests = "; ".join(f"{c['command']} (exit code {c['exit_code']})" for c in gate["commands"]) if gate else "not run"
        for key, value in {"task": task["id"], "title": task["title"], "goal": task["goal"], "tests": tests}.items():
            text = text.replace("{" + key + "}", value)
        path = self.project.team_dir / "logs" / f"{name}.cl.txt"
        write_text(path, text)
        return text, path
