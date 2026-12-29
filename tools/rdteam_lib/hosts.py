"""The AI command line tools that can run the team."""
from . import claude_cli, copilot_cli

ADAPTERS = {"copilot": copilot_cli, "claude": claude_cli}
SETTINGS = ("auto", *ADAPTERS)


def adapter(name):
    return ADAPTERS[name]


def current(setting, env, which):
    """The tool the team runs in: the one of the calling team session, the configured one, or the one of this chat."""
    if env.get("RDTEAM_HOST"):
        return env["RDTEAM_HOST"]
    if setting != "auto":
        return setting
    if env.get("CLAUDECODE"):
        return "claude"
    return "claude" if which("claude") and not which("copilot") else "copilot"


def child_environment(env):
    """The environment for a new session, without the marks of the session that starts it."""
    return {name: value for name, value in env.items() if name not in claude_cli.SESSION_VARIABLES}
