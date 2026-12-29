"""Text and JSON files that several processes read and write at the same time."""
import json
import os
import tempfile
import time
from pathlib import Path

RETRIES = 20
RETRY_SECONDS = 0.1


def retry_locked(action):
    """On Windows a file that a reader or a virus scanner holds open for a moment fails with PermissionError."""
    for _ in range(RETRIES - 1):
        try:
            return action()
        except PermissionError:
            time.sleep(RETRY_SECONDS)
    return action()


def read_text(path):
    return retry_locked(lambda: Path(path).read_text(encoding="utf-8"))


def write_text(path, text):
    """Replace the file in one step: readers see the old or the new text, also after a crash."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        retry_locked(lambda: os.replace(temp, path))
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def read_json(path):
    return json.loads(read_text(path))


def write_json(path, data):
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
