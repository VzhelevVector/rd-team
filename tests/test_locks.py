import subprocess
import sys
from pathlib import Path

import pytest

from fakes import FakeSystem
from rdteam_lib.errors import Refused
from rdteam_lib.locks import VwLock, file_lock

TOOLS = Path(__file__).resolve().parents[1] / "tools"

HOLDER = """
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from rdteam_lib.locks import file_lock
with file_lock(Path(sys.argv[2])):
    print("locked", flush=True)
    sys.stdin.readline()
"""


def test_vw_lock_blocks_second_project(tmp_path):
    system = FakeSystem()
    lock = VwLock(tmp_path)
    lock.acquire("run-1", "C:/project-a", "domain-qa", [system.add(10)], system)
    with pytest.raises(Refused, match="project-a"):
        lock.acquire("run-2", "C:/project-b", "domain-qa", [system.add(20)], system)

    lock.release("run-2")
    assert lock.holder(system)["run_id"] == "run-1"
    lock.release("run-1")
    lock.acquire("run-2", "C:/project-b", "domain-qa", [system.add(20)], system)
    assert lock.holder(system)["run_id"] == "run-2"


def test_stale_vw_lock_is_released(tmp_path):
    system = FakeSystem()
    lock = VwLock(tmp_path)
    lock.acquire("run-1", "C:/project-a", "domain-qa", [system.add(10, created=100)], system)
    system.add(10, created=999)
    assert lock.holder(system) is None
    lock.acquire("run-2", "C:/project-b", "domain-qa", [system.add(20)], system)
    assert lock.holder(system)["run_id"] == "run-2"


def test_file_lock_excludes_other_processes_and_ends_with_its_owner(tmp_path):
    path = tmp_path / "box.lock"
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(TOOLS), str(path)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "locked"
        with pytest.raises(Refused, match="box.lock"):
            with file_lock(path, timeout=0.2):
                pass
        holder.communicate("\n", timeout=30)
        with file_lock(path, timeout=5):
            pass
    finally:
        holder.kill()
        holder.wait()
