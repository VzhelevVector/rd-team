import os
import threading

import pytest

from fakes import FakeSystem
from rdteam_lib.errors import Refused
from rdteam_lib.records import STARTING_GRACE_SECONDS, Records


def test_interrupted_write_keeps_old_record(tmp_path, monkeypatch):
    records = Records(tmp_path)
    rec = records.create("lead", FakeSystem())

    def power_loss(*_):
        raise OSError("power loss")

    monkeypatch.setattr(os, "replace", power_loss)
    with pytest.raises(OSError, match="power loss"):
        records.update(rec["id"], status="running")
    monkeypatch.undo()
    assert records.load(rec["id"])["status"] == "starting"
    assert [r["id"] for r in records.all()] == [rec["id"]]


def test_two_sessions_of_one_role_in_the_same_second_get_own_records(tmp_path):
    records, system = Records(tmp_path), FakeSystem()
    first, second = records.create("builder", system), records.create("builder", system)
    assert first["id"] != second["id"]
    assert len(records.all()) == 2


def test_concurrent_updates_keep_every_field(tmp_path):
    records = Records(tmp_path)
    rec = records.create("lead", FakeSystem())
    threads = [threading.Thread(target=records.update, args=(rec["id"],), kwargs={f"field{i}": i}) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    saved = records.load(rec["id"])
    assert {f"field{i}" for i in range(8)} <= saved.keys()


def test_new_tab_counts_as_live_only_for_a_moment(tmp_path):
    records, system = Records(tmp_path), FakeSystem()
    records.create("lead", system)
    assert len(records.live(system)) == 1
    system.sleep(STARTING_GRACE_SECONDS + 1)
    assert records.live(system) == []


def test_session_is_live_while_any_of_its_processes_runs(tmp_path):
    records, system = Records(tmp_path), FakeSystem()
    rec = records.create("lead", system)
    wrapper, cli = system.add(10), system.add(11, parent=10, created=110)
    records.update(rec["id"], status="running", processes=[wrapper, cli])
    del system.processes[10]
    assert len(records.live(system)) == 1
    del system.processes[11]
    assert records.live(system) == []


def test_failed_kill_stays_live_and_can_be_repeated(tmp_path):
    records, system = Records(tmp_path), FakeSystem()
    rec = records.create("lead", system)
    records.update(rec["id"], status="running", processes=[system.add(10)])
    system.add(11, parent=10, created=110)
    system.unkillable.add(11)
    with pytest.raises(Refused, match="11"):
        records.kill(rec["id"], system)
    assert len(records.live(system)) == 1

    system.unkillable.clear()
    records.kill(rec["id"], system)
    assert records.live(system) == []
    assert records.load(rec["id"])["status"] == "killed"


def test_damaged_record_is_named(tmp_path):
    records = Records(tmp_path)
    rec = records.create("lead", FakeSystem())
    records.path(rec["id"]).write_text("{", encoding="utf-8")
    with pytest.raises(Refused, match=rec["id"]):
        records.all()
