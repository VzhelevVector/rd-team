import json

import pytest

from fakes import GOALS, Repo, Team
from rdteam_lib.delivery import merge_blockers
from rdteam_lib.files import write_json

APPROVAL = "General solution: yes - works for every input\nFindings: none\n"
FINDINGS = "General solution: no - only handles 37\nFindings:\nblocking | calc.py:2 | wrong for 38 | use n * n\n"


class PullRequest:
    """Answers of gh for one pull request."""

    def __init__(self, repo):
        self.repo, self.merged, self.comments = repo, None, []
        self.data = {"number": 7, "title": "Squares", "url": "https://example.com/7", "state": "OPEN", "isDraft": False,
                     "baseRefName": "main", "headRefOid": repo.git("rev-parse", "HEAD"), "files": [{"path": "calc.py"}],
                     "statusCheckRollup": [{"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}]}
        repo.system.commands["gh"] = self.gh

    def gh(self, argv):
        if argv[1:3] == ["pr", "view"]:
            return 0, json.dumps(self.data)
        if argv[1:3] == ["repo", "view"]:
            return 0, json.dumps({"defaultBranchRef": {"name": "main"}})
        if argv[1:3] == ["pr", "comment"]:
            self.comments.append(argv)
            return 0, ""
        if argv[1:3] == ["pr", "merge"]:
            self.merged = argv
            return 0, ""
        return 1, "unexpected: " + " ".join(argv)


def review(repo, verdict="approve", text=APPROVAL, role="reviewer"):
    path = repo.root / ".team" / "review.md"
    path.write_text(text, encoding="utf-8")
    return repo.rdteam("review", verdict, "--task", "T1", "--file", str(path), env=repo.env(role))


def merge(repo):
    return repo.rdteam("merge", "7", "--task", "T1", env=repo.env("lead"))


@pytest.fixture
def ready(tmp_path):
    """Everything is done: only 'rdteam merge' is missing."""
    repo = Repo(tmp_path, protected_paths=["deploy/"])
    repo.start_task()
    repo.write("calc.py", "def square(n):\n    return n * n\n")
    repo.commit()
    assert repo.rdteam("gate", "--task", "T1", env=repo.env("verifier")) == 0, repo.text
    assert review(repo) == 0, repo.text
    repo.pr = PullRequest(repo)
    return repo


def test_merge_with_all_conditions(ready):
    assert merge(ready) == 0, ready.text
    assert "--squash" in ready.pr.merged
    assert ready.pr.merged[ready.pr.merged.index("--match-head-commit") + 1] == ready.pr.data["headRefOid"]
    assert len(ready.pr.comments) == 1, "the review is visible in the pull request"


HEAD = "abc"


def state(**changes):
    """Arguments of merge_blockers for a pull request that may be merged, with some changes."""
    pull_request = {"state": "OPEN", "isDraft": False, "baseRefName": "main", "headRefOid": HEAD,
                    "files": [{"path": "calc.py"}], "statusCheckRollup": [{"name": "unit", "conclusion": "SUCCESS"}]}
    gate = {"kind": "gate", "expect_fail": False, "passed": True, "clean": True, "head": HEAD}
    review = {"kind": "review", "role": "reviewer", "verdict": "approve", "head": HEAD}
    task = {"events": [{**gate, **changes.pop("gate", {})}, {**review, **changes.pop("review", {})},
                       *changes.pop("events", [])]}
    config = {"auto_merge": changes.pop("auto_merge", True), "protected_paths": ["deploy/"]}
    questions, has_ci = changes.pop("questions", []), changes.pop("has_ci", True)
    return {**pull_request, **changes}, "main", task, config, questions, has_ci


@pytest.mark.parametrize("changes, reason", [
    ({"state": "CLOSED"}, "CLOSED"),
    ({"isDraft": True}, "draft"),
    ({"baseRefName": "release"}, "release"),
    ({"files": [{"path": "calc.py"}, {"path": "deploy/prod.yml"}]}, "deploy/prod.yml"),
    ({"statusCheckRollup": [{"name": "unit", "conclusion": "FAILURE"}]}, "CI is not green: unit"),
    ({"statusCheckRollup": [{"name": "unit", "status": "IN_PROGRESS", "conclusion": ""}]}, "CI is not green: unit"),
    ({"statusCheckRollup": [{"context": "old style", "state": "PENDING"}]}, "CI is not green: old style"),
    ({"statusCheckRollup": []}, "CI has not reported"),
    ({"gate": {"passed": False}}, "gate has not passed"),
    ({"gate": {"expect_fail": True}}, "gate has not passed"),
    ({"gate": {"clean": False}}, "uncommitted"),
    ({"gate": {"head": "old"}}, "gate ran on another revision"),
    ({"review": {"verdict": "block"}}, "last review"),
    ({"review": {"head": "old"}}, "review is about another revision"),
    ({"review": {"role": "security"}}, "no review"),
    ({"events": [{"kind": "review", "role": "security", "verdict": "block", "head": HEAD}]}, "security"),
    ({"questions": [{"id": "O-4"}]}, "O-4"),
    ({"auto_merge": False}, "auto-merge"),
], ids=lambda value: value if isinstance(value, str) else "")
def test_merge_blocked_by_each_condition(changes, reason):
    blockers = merge_blockers(*state(**changes))
    assert len(blockers) == 1 and reason in blockers[0]


def test_nothing_else_blocks_a_merge():
    assert merge_blockers(*state()) == []
    assert merge_blockers(*state(statusCheckRollup=[], has_ci=False)) == [], "without CI the gate is the proof"


def test_blocked_pull_request_is_not_merged(ready):
    ready.write("calc.py", "def square(n):\n    return 0\n")
    ready.pr.data["headRefOid"] = ready.commit()
    ready.rdteam("ask-human", "Really?", "--blocking", env=ready.env("lead"))
    assert merge(ready) != 0
    for reason in ("gate ran on another revision", "review is about another revision", "O-1"):
        assert reason in ready.text
    assert ready.pr.merged is None and ready.pr.comments == []


def test_only_the_human_switches_auto_merge(ready):
    assert ready.rdteam("auto-merge", "off", env=ready.env("lead")) != 0
    assert ready.lifecycle.project.config["auto_merge"] is True
    assert ready.rdteam("auto-merge", "off") == 0
    assert ready.lifecycle.project.config["auto_merge"] is False


@pytest.mark.parametrize("verdict, text, role", [
    ("approve", "Findings: none\n", "reviewer"),
    ("approve", FINDINGS, "reviewer"),
    ("approve", APPROVAL, "builder"),
    ("approve", APPROVAL, "lead"),
], ids=["question not answered", "test-specific patch", "own work", "by lead"])
def test_approval_needs_an_independent_general_solution(ready, verdict, text, role):
    assert review(ready, verdict, text, role) != 0


def test_review_round_limit_escalates(tmp_path):
    repo = Repo(tmp_path, review_rounds=2)
    repo.start_task()
    lead = repo.env("lead")
    review(repo, "block", FINDINGS)
    assert "limit" not in repo.text
    review(repo, "block", FINDINGS)
    assert "limit" in repo.text and "human" in repo.text
    assert repo.rdteam("run-role", "builder", "--task", "T1", "--brief", "again", env=lead) != 0
    assert "2 review rounds" in repo.text

    repo.rdteam("ask-human", "Two rounds were not enough. Continue?", "--blocking", "--task", "T1", env=lead)
    repo.system.sleep(60)
    repo.rdteam("answer", "O-1", "yes, but simplify it")
    repo.lifecycle.tasks.check_may_continue("T1")


def test_advisor_calls_are_limited(tmp_path):
    repo = Repo(tmp_path, advisor_calls=1)
    repo.start_task()
    repo.lifecycle.tasks.add_help("T1", "advisor", repo.system.now())
    assert repo.rdteam("run-role", "advisor", "--task", "T1", "--brief", "x", env=repo.env("lead")) != 0
    assert "human" in repo.text


@pytest.mark.parametrize("goals, goal, reason", [
    (GOALS, "G9", "G9"),
    (GOALS.replace("Status: approved", "Status: draft, not approved"), "G1", "approve"),
    (None, "G1", "approve"),
])
def test_task_needs_an_approved_goal(tmp_path, goals, goal, reason):
    team = Team(tmp_path)
    if goals:
        team.write("docs/sdd/GOALS.md", goals)
    assert team.rdteam("task", "start", "T1", "--title", "x", "--goal", goal, env=team.env("lead")) != 0
    assert reason in team.text


def test_work_needs_a_started_task(tmp_path):
    repo = Repo(tmp_path)
    for argv in (["--brief", "x"], ["--task", "T5", "--brief", "x"]):
        assert repo.rdteam("run-role", "builder", *argv, env=repo.env("lead")) != 0
        assert "task start" in repo.text


def test_perforce_never_submits(tmp_path):
    team = Team(tmp_path)
    write_json(team.root / ".team/team.json", {"project": "tool", "vcs": "perforce", "sdd_dir": "docs", "test": ["echo ok"],
                                               "auto_merge": True})
    team.write("docs/GOALS.md", GOALS)
    team.system.commands["p4"] = lambda argv: (0, "")
    team.system.run_shell = lambda command, cwd, log: (log.write_text("ok"), 0)[1]
    lead = team.env("lead")
    team.rdteam("task", "start", "VB-123", "--title", "Fix the import", "--goal", "G1", env=lead)
    team.rdteam("gate", "--task", "VB-123", env=team.env("verifier"))
    assert team.rdteam("merge", "7", "--task", "VB-123", env=lead) != 0 and "human" in team.text
    assert team.rdteam("cl-description", "VB-123", env=lead) == 0
    assert "VB-123 - Fix the import" in team.text and "echo ok" in team.text
    assert team.rdteam("worktree", "add", "x", env=lead) != 0
    words = {word for call in team.system.calls for word in call}
    assert "p4" in words and not words & {"submit", "gh"}


def test_project_has_its_own_cl_description(tmp_path):
    team = Team(tmp_path)
    write_json(team.root / ".team/team.json", {"project": "tool", "vcs": "perforce", "sdd_dir": "docs"})
    team.write("docs/GOALS.md", GOALS)
    team.system.commands["p4"] = (0, "")
    team.write(".team/cl-description.md", "{task}: {title}\nREVIEWED_BY\n")
    team.rdteam("task", "start", "VB-1", "--title", "Fix", "--goal", "G1", env=team.env("lead"))
    team.rdteam("cl-description", "VB-1", env=team.env("lead"))
    assert "VB-1: Fix\nREVIEWED_BY" in team.text


def test_worktree_is_removed_only_when_merged(tmp_path):
    repo = Repo(tmp_path)
    lead = repo.env("lead")
    assert repo.rdteam("worktree", "add", "import", env=lead) == 0, repo.text
    tree = repo.root / ".team/worktrees/import"
    assert (tree / "docs/sdd/GOALS.md").exists() and repo.git("status", "--porcelain") == ""
    (tree / "new.py").write_text("x = 1\n")
    assert repo.rdteam("worktree", "remove", "import", env=lead) != 0 and tree.exists()
    repo.git("-C", str(tree), "add", "-A")
    repo.git("-C", str(tree), "commit", "-q", "-m", "work")
    assert repo.rdteam("worktree", "remove", "import", env=lead) != 0 and tree.exists()
    repo.rdteam("cleanup")
    assert tree.exists()
    repo.git("merge", "-q", "team/import")
    assert repo.rdteam("cleanup") == 0
    assert not tree.exists() and "team/import" not in repo.git("branch", "--list")
