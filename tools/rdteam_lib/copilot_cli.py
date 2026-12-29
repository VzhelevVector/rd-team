"""How a role is started in the GitHub Copilot CLI."""
from pathlib import Path

PROGRAM = "copilot"
TRACKS_CREDITS = True
PLUGIN_ROOT = Path(__file__).resolve().parents[2]


def is_installed(env):
    """An installed plugin is loaded by itself; a development copy has to be named."""
    home = Path(env.get("COPILOT_HOME") or Path.home() / ".copilot").resolve()
    return home in PLUGIN_ROOT.parents


def _plugin(env):
    return [] if is_installed(env) else ["--plugin-dir", str(PLUGIN_ROOT)]


def build_ask_argv(title, prompt, env):
    """An ordinary chat of the human: own model, own permissions."""
    return [PROGRAM, "--name", title, *_plugin(env), "-i", prompt]


def build_argv(role, settings, prompt, *, interactive, title, usage_file, max_credits, env):
    argv = [PROGRAM, "--agent", f"rd-team:team-{role}", "--model", settings["model"],
            "--reasoning-effort", settings["effort"], "--context", "default", "--allow-all", "--name", title,
            "--usage-output-file", str(usage_file), *_plugin(env)]
    if max_credits is not None:
        argv += ["--max-ai-credits", str(max_credits)]
    return argv + (["-i", prompt] if interactive else ["-p", prompt, "--no-ask-user", "-s"])
