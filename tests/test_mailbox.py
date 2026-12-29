import subprocess
import sys

import pytest

from fakes import Team, filled_handoff
from rdteam_lib import notify
from rdteam_lib.errors import Refused
from rdteam_lib.mailbox import Mailbox
from rdteam_lib.memory import LAUNCHER

WRITER = """
import sys
sys.path.insert(0, sys.argv[1])
from datetime import datetime
from rdteam_lib.mailbox import Mailbox
for i in range(10):
    Mailbox(sys.argv[2]).send("human", "lead", f"{sys.argv[3]}-{i}", datetime.now())
"""


@pytest.fixture
def team(tmp_path):
    return Team(tmp_path)


def test_concurrent_writers_lose_no_message(tmp_path):
    writers = [subprocess.Popen([sys.executable, "-c", WRITER, str(LAUNCHER.parent), str(tmp_path), str(n)])
               for n in range(4)]
    assert [writer.wait(timeout=120) for writer in writers] == [0] * 4
    messages = Mailbox(tmp_path).all()
    assert {m["text"] for m in messages} == {f"{n}-{i}" for n in range(4) for i in range(10)}
    assert len({m["id"] for m in messages}) == 40


def test_question_reaches_the_human_and_the_answer_reaches_lead(team):
    assert team.rdteam("ask-human", "Which port?", "--blocking", "--default", "8080", env=team.env("builder")) == 0
    assert "O-1" in team.text
    assert any("Which port?" in text for _, text in team.system.notifications)

    team.rdteam("status")
    assert "O-1" in team.text and "Which port?" in team.text
    team.rdteam("inbox")
    assert "Which port?" in team.text and "8080" in team.text and "builder" in team.text

    assert team.rdteam("answer", "O-1", "9090") == 0
    team.rdteam("inbox", env=team.env("lead"))
    assert "9090" in team.text and "Which port?" in team.text and "builder" in team.text
    team.rdteam("inbox", env=team.env("lead"))
    assert "9090" not in team.text


@pytest.mark.parametrize("reference", ["O-9", "I-1", "port"])
def test_answer_without_reference_is_rejected(team, reference):
    team.rdteam("ask-human", "Which port?", "--blocking", env=team.env("lead"))
    team.rdteam("send", "lead", "hello")
    assert team.rdteam("answer", reference, "9090") != 0
    assert "O-1" in team.text, "the refusal names the questions that can be answered"


def test_blocking_question_blocks_until_answered(team):
    box = Mailbox(team.root / ".team")
    team.rdteam("ask-human", "Delete the old data?", "--blocking", env=team.env("lead"))
    team.rdteam("ask-human", "Which color?", "--default", "blue", env=team.env("lead"))
    assert [q["id"] for q in box.open_questions(blocking=True)] == ["O-1"]
    assert team.rdteam("answer", "O-1", "yes", env=team.env("lead")) != 0, "the team must not answer itself"
    assert team.rdteam("answer", "O-1", "yes") == 0
    assert box.open_questions(blocking=True) == []
    assert team.rdteam("answer", "O-1", "no") != 0


def test_nonblocking_question_uses_default(team):
    assert team.rdteam("ask-human", "Which color?", env=team.env("lead")) != 0 and "--default" in team.text
    assert team.rdteam("ask-human", "Which color?", "--default", "blue", env=team.env("lead")) == 0
    assert "Continue with: blue" in team.text
    assert team.system.notifications == []
    assert team.rdteam("answer", "O-1", "red") == 0
    team.rdteam("inbox", env=team.env("lead"))
    assert "red" in team.text


def test_wait_ends_with_the_first_message(team):
    team.system.on_sleep = lambda: team.system.elapsed > 9 and Mailbox(team.root / ".team").send(
        "human", "lead", "please hurry", team.system.now())
    assert team.rdteam("wait", env=team.env("lead")) == 0
    assert "please hurry" in team.text and team.system.elapsed >= 9


def test_wait_of_lead_follows_stop_and_resume(team):
    team.rdteam("pause")
    team.system.on_sleep = lambda: team.system.elapsed > 9 and team.lifecycle.resume()
    team.rdteam("wait", env=team.env("lead"))
    assert "RESUME" in team.text and team.system.elapsed >= 9

    team.system.on_sleep = lambda: team.lifecycle._set(team.lifecycle.stop_flag)
    team.rdteam("wait", env=team.env("lead"))
    assert "STOP" in team.text


def test_wait_ends_when_its_chat_is_closed(team):
    team.system.add(501, parent=1, created=110, name="copilot")
    team.system.add(503, parent=501, created=130, name="python")
    team.system.own_pid = 503
    team.system.on_sleep = lambda: team.system.processes.pop(501, None)
    assert team.rdteam("wait") != 0


def test_message_is_repeated_until_a_handoff_covers_it(team, tmp_path):
    team.rdteam("start")
    lead = team.live()["lead"]
    env = {"RDTEAM_ROLE": "lead", "RDTEAM_RUN": lead["id"]}
    team.rdteam("send", "lead", "use the new API")
    team.rdteam("inbox", env=env)
    memory = team.lifecycle.memory
    assert "use the new API" in memory.start_context(lead), "Lead may have crashed before it acted on it"

    team.system.sleep(60)
    draft = tmp_path / "draft.md"
    draft.write_text(filled_handoff(), encoding="utf-8")
    team.rdteam("handoff", str(draft), env=env)
    assert "use the new API" not in memory.start_context(lead)


def test_only_known_receivers(team):
    assert team.rdteam("send", "builder", "hi") != 0
    with pytest.raises(Refused):
        Mailbox(team.root / ".team").send("human", "nobody", "hi", team.system.now())


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_notification_text_is_never_part_of_the_script(platform):
    text = "it's \"quoted\" $(calc) `n"
    argv, env = notify.command("rd-team", text, platform)
    scripts = [part for part in argv if "\n" in part or part.startswith(("on run", "display", "end run"))]
    assert scripts and not any("calc" in script for script in scripts)
    assert text in argv or text in env.values()


def test_message_reminds_of_open_questions(team):
    """A question that is settled by an ordinary message would stay open and block the merge."""
    team.rdteam("send", "lead", "hello")
    assert "O-1" not in team.text
    team.rdteam("ask-human", "Goals approved?", "--blocking", env=team.env("lead"))
    team.rdteam("send", "lead", "the goals are approved")
    assert "O-1" in team.text and "rdteam answer" in team.text
    team.rdteam("send", "human", "news", env=team.env("lead"))
    assert "O-1" not in team.text
