"""How a role is started in Claude Code."""
from pathlib import Path

PROGRAM = "claude"
TRACKS_CREDITS = False  # there is no way to ask for the usage of the account
PLUGIN_ROOT = Path(__file__).resolve().parents[2]
# Set for everything that runs inside a session; a new session that sees them refuses to start.
SESSION_VARIABLES = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")


def _plugin(env):
    """An installed plugin is loaded by itself; a development copy has to be named."""
    home = Path(env.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").resolve()
    return [] if home in PLUGIN_ROOT.parents else ["--plugin-dir", str(PLUGIN_ROOT)]


def build_ask_argv(title, prompt, env):
    """An ordinary chat of the human: own model, own permissions."""
    return [PROGRAM, "--name", title, *_plugin(env), prompt]


def build_argv(role, settings, prompt, *, interactive, title, usage_file, max_credits, env):
    """usage_file and max_credits exist only in the Copilot CLI."""
    argv = [PROGRAM, "--agent", f"rd-team:team-{role}", "--model", settings["model"], "--effort", settings["effort"],
            "--permission-mode", "bypassPermissions", "--name", title, *_plugin(env)]
    return argv + ([prompt] if interactive else ["-p", prompt])
