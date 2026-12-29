"""Session-start hook: gives team sessions their role context and leaves all other sessions alone."""
import json
from pathlib import Path

from .config import find_project
from .errors import Refused
from .memory import Memory
from .roles import check_known


def session_start(env, payload):
    """Text for the hook's stdout, or an empty string for a session that is not part of the team."""
    role = env.get("RDTEAM_ROLE")
    if not role:
        return ""
    try:
        project = find_project(env.get("RDTEAM_PROJECT") or Path.cwd())
        check_known([role], "RDTEAM_ROLE")
        context = _team_context(project, role, env.get("RDTEAM_RUN")) if project else None
    except Refused as problem:
        context = f"rd-team session. Your role: {role}. The team files have a problem: {problem}"
    return render(context or f"rd-team session. Your role: {role}. This folder has no .team/team.json.", env)


def _team_context(project, role, run_id):
    memory = Memory(project)
    return memory.start_context(memory.records.load(run_id) if run_id else {"id": "-", "role": role})


def render(context, env):
    """Copilot reads JSON with additionalContext; Claude Code adds plain text to the context."""
    if env.get("COPILOT_PLUGIN_ROOT"):
        return json.dumps({"additionalContext": context})
    return context
