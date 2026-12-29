import subprocess
import sys

import pytest

from fakes import FakeSystem
from rdteam_lib import os_posix, process
from rdteam_lib.errors import Refused
from rdteam_lib.system import System


def test_reused_pid_is_not_alive():
    system = FakeSystem()
    session = system.add(10, created=100)
    assert process.is_alive(session, system)
    system.add(10, created=200)
    assert not process.is_alive(session, system)


def test_kill_refuses_record_without_creation_time():
    system = FakeSystem()
    known = system.add(10)
    system.add(11)
    with pytest.raises(Refused, match="11"):
        process.kill([known, {"pid": 11, "created": None}], system)
    assert system.terminated == []


def test_kill_only_touches_own_tree():
    system = FakeSystem()
    session = system.add(10, parent=1, created=100)
    system.add(11, parent=10, created=110)
    system.add(12, parent=11, created=120)
    system.add(20, parent=1, created=100)
    system.add(21, parent=20, created=110)
    # Its parent had PID 10 before our session got that PID.
    system.add(30, parent=10, created=50)
    assert process.kill([session], system) == []
    assert sorted(system.terminated) == [10, 11, 12]


def test_kill_leaves_the_new_owner_of_a_reused_pid_alone():
    system = FakeSystem()
    system.add(10, created=200)
    system.add(11, parent=10, created=210)
    assert process.kill([{"pid": 10, "created": 100}], system) == []
    assert system.terminated == []


def test_kill_reports_what_survived():
    system = FakeSystem()
    session = system.add(10)
    system.add(11, parent=10, created=110)
    system.unkillable.add(11)
    assert [p.pid for p in process.kill([session], system)] == [11]


PARENT = """
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
print(child.pid, flush=True)
time.sleep(120)
"""


def test_real_process_tree_is_started_and_killed():
    system = System()
    unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    parent = subprocess.Popen([sys.executable, "-c", PARENT], stdout=subprocess.PIPE, text=True)
    try:
        child_pid = int(parent.stdout.readline())
        session = {"pid": parent.pid, "created": system.created(parent.pid)}
        child = {"pid": child_pid, "created": system.created(child_pid)}
        assert process.is_alive(session, system) and process.is_alive(child, system)

        assert process.kill([session], system) == []

        assert not process.is_alive(session, system)
        assert not process.is_alive(child, system)
        assert unrelated.poll() is None
    finally:
        for started in (parent, unrelated):
            started.kill()
            started.wait()
        parent.stdout.close()


def test_ps_output_is_read_without_ended_processes():
    text = ("  501     1 Ss   Tue Dec 29 16:06:36 2026 /Applications/My App.app/Contents/MacOS/My App\n"
            "  777   501 Z    Tue Dec 29 16:06:40 2026 (node)\n")
    assert os_posix.parse_ps(text) == [(501, 1, "My App", 1798560396)]
