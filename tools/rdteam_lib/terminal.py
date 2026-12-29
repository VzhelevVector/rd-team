"""Opens a visible terminal tab that runs one command."""
import os
import shlex
import shutil
import subprocess
import sys

from .errors import Refused

PERMISSION_TIMEOUT_SECONDS = 120  # the first time macOS asks the human
# The command line reaches the scripts as an argument, so nothing in it can change the script.
ITERM = """on run argv
tell application "iTerm"
activate
if (count of windows) = 0 then
create window with default profile
else
tell current window to create tab with default profile
end if
tell current session of current window to write text (item 1 of argv)
end tell
end run"""
MAC_TERMINAL = """on run argv
tell application "Terminal"
activate
do script (item 1 of argv)
end tell
end run"""


def _shell_line(title, cwd, argv):
    """exec: the shell of the tab is replaced, so the tab ends together with the command."""
    set_title = "printf '\\033]0;%s\\007' " + shlex.quote(title)
    return f"cd {shlex.quote(str(cwd))} && {set_title} && exec {shlex.join(argv)}"


def tab_command(title, cwd, argv, platform, env, has_wt):
    """The command line that opens the tab. Without Windows Terminal it is the command itself, in a new window."""
    if platform == "win32":
        if not has_wt:
            return list(argv)
        # wt reads ";" as the start of its next own command.
        parts = ["-w", "0", "new-tab", "--title", title, "--suppressApplicationTitle", "-d", str(cwd), *argv]
        return ["wt.exe", *(part.replace(";", r"\;") for part in parts)]
    if platform == "darwin":
        script = ITERM if env.get("TERM_PROGRAM") == "iTerm.app" else MAC_TERMINAL
        lines = [part for line in script.splitlines() for part in ("-e", line)]
        return ["osascript", *lines, _shell_line(title, cwd, argv)]
    raise Refused(f"rd-team cannot open a terminal tab on {platform}.")


def open_tab(title, cwd, argv, platform=sys.platform):
    has_wt = platform == "win32" and bool(shutil.which("wt.exe"))
    command = tab_command(title, cwd, argv, platform, os.environ, has_wt)
    if platform == "win32":
        subprocess.Popen(command, cwd=cwd, creationflags=0 if has_wt else subprocess.CREATE_NEW_CONSOLE)
        return
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=PERMISSION_TIMEOUT_SECONDS)
        problem = result.stderr.strip() if result.returncode else None
    except subprocess.TimeoutExpired:
        problem = "no answer to the permission request"
    if problem:
        raise Refused(f"The terminal did not open a tab: {problem}. Allow it in System Settings > Privacy & Security > "
                      "Automation: your terminal application must be allowed to control Terminal or iTerm.")
