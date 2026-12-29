"""The quality gate: runs build and tests and looks for changes that only make tests pass."""
import hashlib
import re
from dataclasses import dataclass

from .errors import Refused

TEST_FILE = re.compile(r"(?i)(^|/)(\w*tests?|specs?|__tests__)/|(^|/)test_[^/]*$|[._-](test|spec)s?\.\w+$|Tests?\.\w+$")
NO_CODE = re.compile(r"(?i)\.(md|txt|rst|json|ya?ml|toml|ini|cfg|lock|csv|xml|html?|css|svg)$|(^|/)\.gitignore$")
TEST_NAMES = [
    re.compile(r"\bdef (test\w*)"),
    re.compile(r"\b(?:it|test)(?:\.\w+)?\(\s*['\"`](.+?)['\"`]"),
    re.compile(r"\b(?:\w*TEST(?:_F|_P|_CASE)?)\(\s*([^)]+?)\s*\)"),
    re.compile(r"\bfunc (Test\w+)"),
    re.compile(r"\bvoid (\w*[Tt]est\w*)\s*\("),
]
SKIP = re.compile(r"mark\.(skip|xfail)|\bskipTest\b|pytest\.skip|\.skip\(|\bx(it|describe)\(|@(Ignore|Disabled)\b"
                  r"|\bGTEST_SKIP\b|\bDISABLED_|\bt\.Skip|\[Ignore")
CHECK = re.compile(r"\b(assert\w*|Assert|expect|EXPECT_\w+|ASSERT_\w+|REQUIRE\w*|CHECK\w*|should\w*)\b")
STRING = r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'"
VALUE = rf"(?:{STRING}|-?\d+(?:\.\d+)?)"
LITERAL = re.compile(rf"{STRING}|(?<![\w.])-?\d+(?:\.\d+)?(?![\w.]*\w)")
NAMED_VALUE = re.compile(r"\b(True|False|None|true|false|null|nullptr)\b")
EQUALITY = re.compile(r"[=!]==?|\bin\b|\bis\b|\bcase\b|\bwhen\b|\.equals\(|\b(starts|ends)_?[wW]ith\(")
RETURNS_VALUE = re.compile(rf"\breturn\s+{VALUE}\s*;?\s*$")
MAPS_VALUE = re.compile(rf"{VALUE}\s*(?::|=>|->)\s*{VALUE}")
TRIVIAL = {"0", "1", "-1", "0.0", "1.0", ""}
FAILURES = [
    re.compile(r"(?m)^(?:FAILED|ERROR) (\S+\.py(?:::.+?)?)(?: - .*)?$"),
    re.compile(r"(?m)^\[  FAILED  \] ([\w/]+\.[\w/]+)"),
    re.compile(r"(?m)^\s*--- FAIL: (\S+)"),
    re.compile(r"(?m)^(?:FAIL|ERROR): (\S+) \("),
    re.compile(r"(?m)^\s*\u25cf (.+?)\s*$"),
    re.compile(r"(?m)^\s*Failed (\S+) \["),
    re.compile(r"(?m)^\s*\d+ - (.+) \(Failed\)"),
]
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
SHOWN_LINES = 40


@dataclass(frozen=True)
class Flag:
    kind: str
    path: str
    text: str

    @property
    def id(self):
        """Stays the same in the next run, so that an accepted flag stays accepted."""
        return "F-" + hashlib.sha1(f"{self.kind}|{self.path}|{self.text}".encode()).hexdigest()[:6]

    def __str__(self):
        return f"[{self.id}] {self.kind} in {self.path}: {self.text}"


def is_test_file(path):
    return bool(TEST_FILE.search(path)) and not re.search(r"(?i)\.(md|txt|rst)$", path)


def failing_tests(output):
    output = ANSI.sub("", output)
    return list(dict.fromkeys(name for pattern in FAILURES for name in pattern.findall(output)))


def names_of_tests(line):
    return [name for pattern in TEST_NAMES for name in pattern.findall(line)]


def literals(line):
    """Values in a line of code, strings without their quotes."""
    return [value.strip("\"'") for value in LITERAL.findall(line)]


def _shape(line):
    """The line without its values: a check with another expected value keeps its shape."""
    return NAMED_VALUE.sub("_", LITERAL.sub("_", line.strip()))


def weakened_tests(changes):
    """Tests that were removed, skipped or weakened. A test that only moved is none of these."""
    tests = [change for change in changes if is_test_file(change.path)]
    kept_names = {name for change in tests for line in change.added for name in names_of_tests(line)}
    kept_lines = {line.strip() for change in tests for line in change.added}
    flags = []
    for change in tests:
        if change.status == "deleted" and not any(names_of_tests(line) for line in change.removed):
            flags.append(Flag("test file deleted", change.path, "whole file"))
        for removed, _ in change.hunks:
            in_removed_test = False
            for line in removed:
                names = names_of_tests(line)
                if names:
                    gone = [name for name in names if name not in kept_names]
                    in_removed_test = bool(gone)
                    flags += [Flag("test removed", change.path, name) for name in gone]
                elif CHECK.search(line) and not in_removed_test and line.strip() not in kept_lines:
                    flags.append(_changed_check(change, line.strip()))
        old = {line.strip() for line in change.removed}
        flags += [Flag("test skipped", change.path, line.strip()) for line in change.added
                  if SKIP.search(line) and line.strip() not in old]
    return flags


def _changed_check(change, line):
    for new in change.added:
        if _shape(new) == _shape(line):
            return Flag("expected value changed", change.path, f"{line}  ->  {new.strip()}")
    return Flag("check removed", change.path, line)


def special_cases(changes, test_values, is_known):
    """New product code that compares with, returns or maps a value which only the tests know."""
    flags = []
    for change in changes:
        if is_test_file(change.path) or NO_CODE.search(change.path):
            continue
        for line in change.added:
            if not (EQUALITY.search(LITERAL.sub("_", line)) or RETURNS_VALUE.search(line) or MAPS_VALUE.search(line)):
                continue
            only_in_tests = [value for value in dict.fromkeys(literals(line))
                             if value not in TRIVIAL and value in test_values and not is_known(value)]
            if only_in_tests:
                flags.append(Flag("possible special case for a test", change.path,
                                  f"{line.strip()}  (only the tests know {', '.join(only_in_tests)})"))
    return flags


def find_flags(repository, base):
    changes = repository.changes(base)
    test_values = set()
    for name in repository.files():
        if is_test_file(name) and (repository.root / name).is_file():
            text = (repository.root / name).read_text(encoding="utf-8", errors="replace")
            test_values.update(value for line in text.splitlines() for value in literals(line))
    known = {}

    def is_known(value):
        """The project or its documents used this value before the task, so it means something outside the tests."""
        if value not in known:
            known[value] = any(not is_test_file(name) for name in repository.files_with(value, base))
        return known[value]

    return weakened_tests(changes) + special_cases(changes, test_values, is_known)


class Gate:
    def __init__(self, project, system, tasks):
        self.project = project
        self.system = system
        self.tasks = tasks

    def run(self, name, repository, role, expect_fail=False):
        """Run build and tests, record the result in the task. Returns (passed, lines to show)."""
        config = self.project.config
        if not config["test"]:
            raise Refused("There is no test command. Add it to \"test\" in .team/team.json.")
        task = self.tasks.load(name)
        head, clean, fingerprint = repository.head(), repository.is_clean(), repository.fingerprint()
        if not expect_fail:
            self.tasks.check_attempt(task, fingerprint)
        commands, failing, lines = self._run_commands(task, repository.root)
        flags = find_flags(repository, task["base"])
        accepted = {event["flag"]: event["reason"] for event in task["events"] if event["kind"] == "accepted flag"}
        lines += [f"{flag}" + (f"  ACCEPTED: {accepted[flag.id]}" if flag.id in accepted else "") for flag in flags]
        open_flags = [flag.id for flag in flags if flag.id not in accepted]
        if expect_fail:
            codes = {kind: [c["exit_code"] for c in commands if c["kind"] == kind] for kind in ("build", "test")}
            passed = not any(codes["build"]) and any(codes["test"])
        else:
            passed = not failing and not open_flags
        task = self.tasks.add_event(
            name, "gate", self.system.now(), {"tests_failed_first": True} if expect_fail and passed else None,
            role=role, head=head, clean=clean, fingerprint=fingerprint,
            expect_fail=expect_fail, passed=passed, failing=failing, commands=commands,
            flags=[str(flag) for flag in flags])
        if expect_fail:
            lines.append("The new tests fail, as they must before the change exists." if passed else
                         "Gate: failed. The build is broken or no test fails, so the new tests prove nothing yet.")
            return passed, lines
        lines.append(f"Gate: {'passed' if passed else 'failed'}")
        if not clean:
            lines.append("There are uncommitted changes. For the merge only a gate of the committed revision counts: "
                         "commit, then run the gate again.")
        if open_flags:
            lines.append("A flag needs a fix. If the change is right as it is, Verifier or Lead documents why: "
                         f"rdteam accept-flag <F-...> --task {name} --reason \"...\".")
        if self.tasks.repeated_failures(task):
            lines.append(f"The same test failed twice. {self.tasks.next_help(task)}")
        return passed, lines

    def _run_commands(self, task, folder):
        number = 1 + sum(event["kind"] == "gate" for event in task["events"])
        logs = self.project.team_dir / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        commands, failing, lines = [], [], []
        todo = [(kind, command) for kind in ("build", "test") for command in self.project.config[kind]]
        for index, (kind, command) in enumerate(todo, 1):
            log = logs / f"gate-{task['id']}-{number}-{index}.log"
            code = self.system.run_shell(command, folder, log)
            commands.append({"kind": kind, "command": command, "exit_code": code, "log": str(log)})
            lines.append(f"{kind}: {command} -> exit code {code}")
            if code != 0:
                output = ANSI.sub("", log.read_text(encoding="utf-8", errors="replace"))
                failing += failing_tests(output) or [command]
                lines += [f"  | {line}" for line in output.strip().splitlines()[-SHOWN_LINES:]]
                lines.append(f"  full output: {log}")
                if kind == "build":
                    break
        return commands, failing, lines
