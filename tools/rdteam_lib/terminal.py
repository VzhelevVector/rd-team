"""Opens a visible terminal tab that runs one command."""
import os
import shutil
import subprocess
import sys

from .errors import Refused


def tab_command(title, cwd, argv, platform, env, has_wt):
    """The command line that opens the tab. Without Windows Terminal it is the command itself, in a new window."""
    if platform == "win32":
        if not has_wt:
            return list(argv)
        # wt reads ";" as the start of its next own command.
        parts = ["-w", "0", "new-tab", "--title", title, "--suppressApplicationTitle", "-d", str(cwd), *argv]
        return ["wt.exe", *(part.replace(";", r"\;") for part in parts)]
    raise Refused(f"rd-team cannot open a terminal tab on {platform} yet.")


def open_tab(title, cwd, argv):
    has_wt = bool(shutil.which("wt.exe"))
    command = tab_command(title, cwd, argv, sys.platform, os.environ, has_wt)
    flags = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" and not has_wt else 0
    subprocess.Popen(command, cwd=cwd, creationflags=flags)
