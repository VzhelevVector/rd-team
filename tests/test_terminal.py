import shlex
import subprocess
import sys

import pytest

from rdteam_lib import terminal
from rdteam_lib.config import TEMPLATES
from rdteam_lib.errors import Refused

ROOT = TEMPLATES.parent


def mac_tab(cwd="/Users/me/project", argv=("python3", "/x/rdteam.py", "session", "1"), env=None, title="demo - Lead"):
    return terminal.tab_command(title, cwd, list(argv), "darwin", env or {}, has_wt=False)


def script_of(command):
    """The AppleScript and its arguments from an osascript command line."""
    assert command[0] == "osascript"
    lines, rest = [], command[1:]
    while rest and rest[0] == "-e":
        lines.append(rest[1])
        rest = rest[2:]
    return "\n".join(lines), rest


@pytest.mark.parametrize("program, app", [
    ("iTerm.app", "iTerm"), ("Apple_Terminal", "Terminal"), ("vscode", "Terminal"), (None, "Terminal")])
def test_terminal_chosen_from_term_program(program, app):
    script, _ = script_of(mac_tab(env={"TERM_PROGRAM": program} if program else {}))
    assert f'tell application "{app}"' in script


@pytest.mark.parametrize("program", ["iTerm.app", "Apple_Terminal"])
def test_applescript_escapes_paths_and_prompts(program):
    folder = "/Users/me/it's \"my\" $HOME `id` \\ project"
    prompt = "say \"hi\"; rm -rf ~ & echo $(id) \u043f\u0440\u043e\u0431\u0430"
    script, arguments = script_of(mac_tab(folder, ["copilot", "-i", prompt], {"TERM_PROGRAM": program}))
    assert "item 1 of argv" in script and "my" not in script and "rm -rf" not in script, "data never becomes script"
    assert len(arguments) == 1
    words = shlex.split(arguments[0])
    assert words[:3] == ["cd", folder, "&&"]
    assert words[words.index("exec") + 1:] == ["copilot", "-i", prompt]


def test_tab_ends_together_with_the_session():
    _, arguments = script_of(mac_tab())
    assert " && exec python3 " in arguments[0], "without exec a shell would stay open in the tab"


def test_missing_permission_is_explained(monkeypatch):
    def run(argv, **_):
        return subprocess.CompletedProcess(argv, 1, "", "execution error: Not authorized to send Apple events (-1743)")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(Refused, match="Automation"):
        terminal.open_tab("t", "/tmp", ["x"], platform="darwin")


def test_other_systems_are_refused():
    with pytest.raises(Refused, match="linux"):
        terminal.tab_command("t", "/tmp", ["x"], "linux", {}, has_wt=False)


@pytest.mark.skipif(sys.platform != "darwin", reason="needs the AppleScript compiler of macOS")
def test_applescript_compiles(tmp_path):
    script, _ = script_of(mac_tab(env={"TERM_PROGRAM": "Apple_Terminal"}))
    source = tmp_path / "tab.applescript"
    source.write_text(script, encoding="utf-8")
    result = subprocess.run(["osacompile", "-o", str(tmp_path / "tab.scpt"), str(source)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(sys.platform != "darwin", reason="needs caffeinate of macOS")
def test_machine_stays_awake_while_a_role_works():
    from rdteam_lib.system import System
    with System().keep_awake("display"):
        running = subprocess.run(["pgrep", "-x", "caffeinate"], capture_output=True, text=True).stdout.split()
    assert running
    after = subprocess.run(["pgrep", "-x", "caffeinate"], capture_output=True, text=True).stdout.split()
    assert len(after) < len(running)


@pytest.mark.parametrize("skill", ["rd-team", "product"])
def test_skills_name_the_python_of_macos(skill):
    assert "python3" in (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
