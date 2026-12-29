"""What changed since the start of a task, from Git or Perforce."""
import hashlib
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from .errors import Refused

HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")


@dataclass
class FileChange:
    path: str  # relative to the repository, with forward slashes
    status: str = "changed"  # added | changed | deleted
    hunks: list = field(default_factory=list)  # (removed lines, added lines)

    @property
    def removed(self):
        return [line for removed, _ in self.hunks for line in removed]

    @property
    def added(self):
        return [line for _, added in self.hunks for line in added]


def _read_hunk(lines, old_left, new_left):
    removed, added = [], []
    while old_left > 0 or new_left > 0:
        line = next(lines, None)
        if line is None:
            break
        if line.startswith("-"):
            removed.append(line[1:])
            old_left -= 1
        elif line.startswith("+"):
            added.append(line[1:])
            new_left -= 1
        elif not line.startswith("\\"):
            old_left -= 1
            new_left -= 1
    return removed, added


def parse_diff(text):
    """File changes from a unified diff. The hunk headers say how many lines follow, so code that looks like a diff
    header is not mistaken for one."""
    changes, old = [], None
    lines = iter(text.split("\n"))
    for line in lines:
        hunk = HUNK.match(line)
        if hunk and changes:
            counts = [int(count) if count is not None else 1 for count in hunk.groups()]
            changes[-1].hunks.append(_read_hunk(lines, *counts))
        elif line.startswith("--- "):
            old = line[4:].split("\t")[0]
        elif line.startswith("+++ "):
            new = line[4:].split("\t")[0]
            status = "deleted" if new == "/dev/null" else "added" if old == "/dev/null" else "changed"
            changes.append(FileChange(old if status == "deleted" else new, status))
    return changes


def _whole_file(path, status, text):
    lines = text.splitlines()
    return FileChange(path, status, [(lines, []) if status == "deleted" else ([], lines)])


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""  # binary or gone: nothing to check line by line


def _digest(parts):
    return hashlib.sha1("\0".join(parts).encode("utf-8", "replace")).hexdigest()


class Git:
    """The state of a working folder at the moment of the first question; ask a new object after a change."""

    def __init__(self, system, folder):
        self.system = system
        self.root = Path(folder)
        self.root = Path(self._git("rev-parse", "--show-toplevel").strip())

    def _git(self, *argv):
        code, output = self.system.run(["git", "-c", "core.quotepath=off", *argv], cwd=self.root)
        if code != 0:
            raise Refused(f"git {argv[0]} failed: {output.strip()}")
        return output

    @cached_property
    def _status(self):
        """(revision, new files, whether something is not committed) with one call: starting Git is slow on Windows."""
        rows = self._git("status", "--porcelain=v2", "--branch", "--untracked-files=all", "--no-renames", "-z").split("\0")
        head = next(row.split()[-1] for row in rows if row.startswith("# branch.oid"))
        if head == "(initial)":
            raise Refused("The repository has no commit yet. Make a first commit, the team compares with it.")
        return head, [row[2:] for row in rows if row.startswith("? ")], any(row and row[0] != "#" for row in rows)

    def head(self):
        return self._status[0]

    def is_clean(self):
        return not self._status[2]

    def _untracked(self):
        return self._status[1]

    def fingerprint(self):
        """Stays the same as long as no file of the project changes."""
        untracked = [f"{name}\n{_read(self.root / name)}" for name in self._untracked()]
        return _digest([self.head(), "" if self.is_clean() else self._git("diff", "HEAD"), *untracked])

    def changes(self, base):
        text = self._git("diff", "--no-color", "--no-ext-diff", "--no-renames", "--unified=0", "--src-prefix=",
                         "--dst-prefix=", base)
        return parse_diff(text) + [_whole_file(name, "added", _read(self.root / name)) for name in self._untracked()]

    def files(self):
        return [name for name in self._git("ls-files", "-z").split("\0") if name] + self._untracked()

    def files_with(self, word, base):
        """Files that contained this word when the task started."""
        code, output = self.system.run(["git", "grep", "-l", "-F", "-w", "-I", "-e", word, base], cwd=self.root)
        return [line.split(":", 1)[1] for line in output.splitlines()] if code == 0 else []


class Perforce:
    def __init__(self, system, folder):
        self.system = system
        self.root = Path(folder)

    def _p4(self, *argv):
        code, output = self.system.run(["p4", *argv], cwd=self.root)
        if code != 0:
            raise Refused(f"p4 {' '.join(argv)} failed: {output.strip()}")
        return output

    def head(self):
        return self._p4("-ztag", "-F", "%change%", "changes", "-m1", "./...#have").strip()

    def is_clean(self):
        return True  # the open files are the change itself

    def _opened(self):
        rows = self._p4("-ztag", "-F", "%action%|%clientFile%", "fstat", "-Ro", "./...").splitlines()
        return [row.split("|", 1) for row in rows if row.strip("| ")]

    def _relative(self, path):
        path = Path(path)
        return (path.relative_to(self.root) if path.is_relative_to(self.root) else path).as_posix()

    def fingerprint(self):
        opened = [f"{action} {path}\n{_read(path)}" for action, path in self._opened()]
        return _digest([self.head(), *opened])

    def changes(self, base):
        changes = parse_diff(self._p4("diff", "-du0", "./..."))
        for change in changes:
            change.path = self._relative(change.path)
        for action, path in self._opened():
            if "add" in action:
                changes.append(_whole_file(self._relative(path), "added", _read(path)))
            elif "delete" in action:
                changes.append(_whole_file(self._relative(path), "deleted", self._p4("print", "-q", f"{path}#have")))
        return changes

    def files(self):
        rows = self._p4("-ztag", "-F", "%clientFile%", "fstat", "-Rh", "./...").splitlines()
        return [self._relative(row) for row in rows if row.strip()]

    def files_with(self, word, base):
        code, output = self.system.run(["p4", "grep", "-l", "-F", "-e", word, "./...#have"], cwd=self.root)
        return output.splitlines() if code == 0 else []


def open_repository(project, system, folder):
    return (Git if project.config["vcs"] == "git" else Perforce)(system, folder)
