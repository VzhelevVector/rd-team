"""Own working folders for roles that write at the same time, in .team/worktrees/."""
import re

from .errors import Refused


class Worktrees:
    def __init__(self, project, system):
        self.project = project
        self.system = system
        self.dir = project.team_dir / "worktrees"

    def _run(self, *argv, cwd=None):
        return self.system.run(["git", *argv], cwd=cwd or self.project.root)

    def _git(self, *argv, cwd=None):
        code, output = self._run(*argv, cwd=cwd)
        if code != 0:
            raise Refused(f"git {argv[0]} failed: {output.strip()}")
        return output

    def path(self, name):
        if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", name):
            raise Refused("A worktree name consists of letters, digits, '.', '-' and '_'.")
        return self.dir / name

    def add(self, name):
        if self.project.config["vcs"] != "git":
            raise Refused("Perforce projects have no worktrees: the roles work one after the other.")
        path = self.path(name)
        self._git("worktree", "add", "-q", "-b", f"team/{name}", str(path))
        return path

    def remove(self, name):
        """Only when its work is committed and merged into the current branch of the project."""
        path, branch = self.path(name), f"team/{name}"
        if not path.exists():
            raise Refused(f"There is no worktree {name}.")
        if self._git("status", "--porcelain", cwd=path).strip():
            raise Refused(f"Worktree {name} has uncommitted changes.")
        if self._run("merge-base", "--is-ancestor", branch, "HEAD")[0] != 0:
            raise Refused(f"The branch {branch} is not merged yet.")
        self._git("worktree", "remove", str(path))
        self._git("branch", "-D", branch)

    def remove_merged(self):
        removed = []
        for path in sorted(self.dir.glob("*")):
            try:
                self.remove(path.name)
                removed.append(path.name)
            except Refused:
                continue
        return removed
