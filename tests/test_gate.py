import os

import pytest

from fakes import PYTEST, Repo
from rdteam_lib import gate

CODE = "def square(n):\n    return n * n\n"
TESTS = """from calc import square


def test_small():
    assert square(3) == 9


def test_big():
    assert square(37) == 1369
"""


FILES = {"calc.py": CODE, "test_calc.py": TESTS}


@pytest.fixture
def repo(tmp_path):
    """For the checks of the diff; the test command always succeeds."""
    repo = Repo(tmp_path, FILES)
    repo.start_task()
    return repo


@pytest.fixture
def tested(tmp_path):
    """Runs the real tests of the project."""
    repo = Repo(tmp_path, FILES, test=[PYTEST])
    repo.start_task()
    return repo


def test_names_with_spaces_and_letters_of_other_alphabets(repo):
    repo.write("\u0442\u0435\u0441\u0442 \u043c\u043e\u0434\u0443\u043b/test_\u0435\u0434\u043d\u043e \u0434\u0432\u0435.py", "def test_a():\n    assert 5 == 5\n")
    repo.commit()
    repo.start_task("T2")
    (repo.root / "\u0442\u0435\u0441\u0442 \u043c\u043e\u0434\u0443\u043b/test_\u0435\u0434\u043d\u043e \u0434\u0432\u0435.py").unlink()
    assert repo.rdteam("gate", "--task", "T2", env=repo.env("verifier")) != 0
    assert "test_a" in repo.text and "\u0435\u0434\u043d\u043e \u0434\u0432\u0435" in repo.text


def run_gate(repo, *extra, role="verifier"):
    return repo.rdteam("gate", "--task", "T1", *extra, env=repo.env(role))


def test_gate_passes_for_a_general_change(tested):
    tested.write("calc.py", CODE + "\n\ndef double(n):\n    return n + n\n")
    tested.write("test_calc.py", TESTS.replace("import square", "import double, square")
               + "\n\ndef test_double():\n    assert double(21) == 42\n")
    assert run_gate(tested) == 0, tested.text
    assert "Gate: passed" in tested.text


@pytest.mark.parametrize("change, flag", [
    (lambda t: t[:t.index("def test_big")], "test_big"),
    (lambda t: t.replace("def test_big", "@pytest.mark.skip\ndef test_big").replace("from", "import pytest\nfrom", 1),
     "skip"),
    (lambda t: t.replace("    assert square(37) == 1369", "    square(37)"), "square(37) == 1369"),
    (None, "test_calc.py"),
], ids=["test removed", "test skipped", "check removed", "file deleted"])
def test_gate_flags_deleted_or_skipped_test(repo, change, flag):
    if change:
        repo.write("test_calc.py", change(TESTS))
    else:
        (repo.root / "test_calc.py").unlink()
    assert run_gate(repo) != 0
    assert "Gate: failed" in repo.text and flag in repo.text


def test_gate_flags_changed_expected_value(repo):
    repo.write("calc.py", CODE.replace("n * n", "n * n + (n > 30)"))
    repo.write("test_calc.py", TESTS.replace("1369", "1370"))
    assert run_gate(repo) != 0
    assert "expected value" in repo.text and "1370" in repo.text


def test_moved_test_is_not_flagged(repo):
    small, big = TESTS[:TESTS.index("def test_big")], TESTS[TESTS.index("def test_big"):]
    repo.write("test_calc.py", small)
    repo.write("test_calc_big.py", "from calc import square\n\n\n" + big)
    assert run_gate(repo) == 0, repo.text


@pytest.mark.parametrize("line", [
    "    if n == 37:\n        return 1369\n",
    "    if n in (37, 41):\n        return known[n]\n",
    "    return {37: 1369}.get(n, n * n)\n",
])
def test_gate_flags_a_special_case_for_a_test_input(repo, line):
    repo.write("calc.py", CODE.replace("    return n * n\n", line + "    return n * n\n"))
    assert run_gate(repo) != 0
    assert "special case" in repo.text and "calc.py" in repo.text


@pytest.mark.parametrize("documented", [True, False])
def test_documented_constant_is_no_special_case(repo, documented):
    if documented:
        repo.write("docs/sdd/spec.md", 'Code 404 is shown as "missing".\n')
        repo.commit()
        repo.start_task("T2")
    repo.write("codes.py", 'def name(code):\n    if code == 404:\n        return "missing"\n    return str(code)\n')
    repo.write("test_codes.py", 'from codes import name\n\n\ndef test_name():\n    assert name(404) == "missing"\n')
    code = repo.rdteam("gate", "--task", "T2" if documented else "T1", env=repo.env("verifier"))
    assert (code == 0) is documented, repo.text


def test_flag_is_accepted_only_with_a_reason_and_not_by_builder(repo):
    repo.write("test_calc.py", TESTS.replace("1369", "1369.0"))
    run_gate(repo)
    flag = next(word.strip("[]") for word in repo.text.split() if word.startswith("[F-"))
    accept = ["accept-flag", flag, "--task", "T1", "--reason"]
    assert repo.rdteam(*accept, "the API returns floats now, decision D4", env=repo.env("builder")) != 0
    assert repo.rdteam(*accept, " ", env=repo.env("verifier")) != 0
    assert repo.rdteam(*accept, "the API returns floats now, decision D4", env=repo.env("verifier")) == 0
    assert run_gate(repo) == 0
    assert "decision D4" in repo.text, "the reason stays visible for Reviewer"


@pytest.mark.parametrize("field", ["build", "test"])
def test_gate_fails_on_nonzero_exit(tmp_path, field):
    repo = Repo(tmp_path, **{"test": ["echo fine"], field: ["exit 3"]})
    repo.start_task()
    assert run_gate(repo) != 0
    assert "exit code 3" in repo.text and "Gate: failed" in repo.text


def test_gate_without_test_command_is_refused(tmp_path):
    repo = Repo(tmp_path, test=[])
    repo.start_task()
    assert run_gate(repo) != 0 and '"test"' in repo.text


def test_new_tests_must_fail_first(tested):
    assert run_gate(tested, "--expect-fail") != 0, "all tests pass, so they prove nothing about the change"
    tested.write("test_cube.py", "from calc import cube\n\n\ndef test_cube():\n    assert cube(3) == 27\n")
    assert run_gate(tested, "--expect-fail") == 0
    assert tested.lifecycle.tasks.load("T1")["tests_failed_first"] is True


def attempt(tested, number):
    tested.write("calc.py", f"def square(n):\n    return n * n - {number}\n")
    return run_gate(tested, role="builder")


def test_third_attempt_requires_advisor(tested):
    assert attempt(tested, 5) != 0
    for _ in range(3):
        run_gate(tested, role="builder")
        assert "Advisor" not in tested.text, "running the same code again is no new attempt"
    assert attempt(tested, 6) != 0 and "test_small" in tested.text
    run_gate(tested, role="builder")
    assert "Gate: failed" in tested.text, "looking at the same failure again is allowed"
    assert attempt(tested, 7) != 0 and "Advisor" in tested.text and "Gate:" not in tested.text

    tested.lifecycle.tasks.add_help("T1", "advisor", tested.system.now())
    assert attempt(tested, 0) == 0


def test_attempts_at_different_tests_are_counted_separately(tested):
    tested.write("calc.py", "def square(n):\n    return 9\n")
    run_gate(tested)
    tested.write("calc.py", "def square(n):\n    return 1369\n")
    run_gate(tested)
    assert attempt(tested, 7) != 0 and "Gate:" in tested.text


@pytest.mark.parametrize("output, names", [
    ("FAILED tests/test_a.py::test_x - assert 1 == 2\nFAILED tests/test_a.py::test_y", ["tests/test_a.py::test_x", "tests/test_a.py::test_y"]),
    ("[  FAILED  ] Suite.Case (3 ms)\n[  FAILED  ] Suite.Case", ["Suite.Case"]),
    ("--- FAIL: TestSum (0.00s)", ["TestSum"]),
    ("FAIL: test_x (mod.Case.test_x)", ["test_x"]),
    ("  \u25cf math \u203a adds numbers", ["math \u203a adds numbers"]),
    ("Segmentation fault", []),
])
def test_failing_tests_are_read_from_common_tools(output, names):
    assert gate.failing_tests(output) == names


def test_gate_never_judges_old_compiled_code(tested):
    """Python trusts its compiled copy when size and time of the source are the same, as after a quick edit."""
    path = tested.root / "calc.py"
    tested.write("calc.py", "def square(n):\n    return n * n - 7\n")
    os.utime(path, (1_700_000_000, 1_700_000_000))
    assert run_gate(tested) != 0
    tested.write("calc.py", "def square(n):\n    return n * n - 0\n")
    os.utime(path, (1_700_000_000, 1_700_000_000))
    assert run_gate(tested) == 0, tested.text


def test_gate_says_that_uncommitted_changes_do_not_count(repo):
    assert run_gate(repo) == 0 and "uncommitted" not in repo.text
    repo.write("calc.py", CODE + "\n")
    assert run_gate(repo) == 0 and "uncommitted" in repo.text
