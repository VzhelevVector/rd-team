"""Session-start hook: gives team sessions their role context and leaves all other sessions alone."""
import json


def session_start(env, payload):
    """Text for the hook's stdout, or an empty string for a session that is not part of the team."""
    role = env.get("RDTEAM_ROLE")
    if not role:
        return ""
    context = f"rd-team session. Your role: {role}."
    return render(context, env)


def render(context, env):
    """Copilot reads JSON with additionalContext; Claude Code adds plain text to the context."""
    if env.get("COPILOT_PLUGIN_ROOT"):
        return json.dumps({"additionalContext": context})
    return context
