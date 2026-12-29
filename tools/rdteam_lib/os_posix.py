"""Process access on macOS through ps (there is no /proc)."""
import calendar
import os
import signal
import subprocess
import time
from contextlib import contextmanager

COLUMNS = "pid=,ppid=,stat=,lstart=,comm="


def parse_ps(text):
    """Rows of (pid, parent, name, creation time in seconds since 1970); ended but unreaped processes are left out."""
    rows = []
    for line in text.splitlines():
        fields = line.split(None, 8)
        if len(fields) < 9 or fields[2].startswith("Z"):
            continue
        started = calendar.timegm(time.strptime(" ".join(fields[3:8]), "%a %b %d %H:%M:%S %Y"))
        rows.append((int(fields[0]), int(fields[1]), os.path.basename(fields[8].strip()), started))
    return rows


def _ps(*selection):
    # Fixed language and time zone: the creation time must not change when the human changes theirs.
    env = {**os.environ, "LC_ALL": "C", "TZ": "UTC"}
    result = subprocess.run(["ps", *selection, "-o", COLUMNS], capture_output=True, text=True, env=env)
    return parse_ps(result.stdout)


def created(pid):
    rows = _ps("-p", str(pid))
    return rows[0][3] if rows else None


def table():
    return _ps("-ax")


def terminate(pid, expected_created, force=False):
    if created(pid) != expected_created:
        return False
    try:
        os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
    except OSError:
        return False
    return True


@contextmanager
def keep_awake(display):
    # -w: caffeinate also ends when this process is killed.
    try:
        helper = subprocess.Popen(["caffeinate", "-di" if display else "-i", "-w", str(os.getpid())])
    except OSError:
        yield
        return
    try:
        yield
    finally:
        helper.terminate()
        helper.wait()
