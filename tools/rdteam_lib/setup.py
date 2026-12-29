"""The init command: detects the project type and creates .team/."""
import json
from pathlib import Path

from .config import CONFIG_NAME, TEAM_DIR, TEMPLATES, Project, find_project, validate
from .errors import Refused
from .files import read_json, write_json, write_text


def detect(folder, system):
    """(type, project root) of the version control around this folder, or None."""
    folder = Path(folder).resolve()
    code, output = system.run(["git", "rev-parse", "--show-toplevel"], cwd=folder)
    if code == 0:
        return "git", Path(output.strip()).resolve()
    code, output = system.run(["p4", "-ztag", "-F", "%clientRoot%", "info"], cwd=folder, timeout=20)
    if code == 0 and output.strip() not in ("", "null"):
        client_root = Path(output.strip()).resolve()
        if client_root in (folder, *folder.parents):
            return "perforce", folder
    return None


def default_sdd_dir(vcs, name):
    """Inside a Git repository, outside a Perforce workspace so that nothing is added to the depot."""
    return "docs/sdd" if vcs == "git" else f"~/SDD/{name}"


def init(folder, system, vcs=None, sdd_dir=None, build=(), test=(), vectorworks_roles=()):
    """Returns (project, created)."""
    existing = find_project(folder)
    if existing:
        return existing, False
    found = detect(folder, system)
    if not found and not vcs:
        raise Refused("This folder is in neither a Git repository nor a Perforce workspace. "
                      "Run 'git init' first, or name the type with --vcs git|perforce.")
    detected_vcs, root = found or (vcs, Path(folder).resolve())
    vcs = vcs or detected_vcs
    path = root / TEAM_DIR / CONFIG_NAME
    config = validate({
        **read_json(TEMPLATES / CONFIG_NAME), "project": root.name or "project", "vcs": vcs,
        "sdd_dir": sdd_dir or default_sdd_dir(vcs, root.name), "auto_merge": vcs == "git",
        "build": list(build), "test": list(test), "vectorworks_roles": list(vectorworks_roles)}, path)
    # The folder ignores itself, so no file that the project tracks has to change.
    for name in (".gitignore", ".p4ignore"):
        write_text(root / TEAM_DIR / name, "*\n")
    write_json(path, config)
    return Project(root, config), True


def context_tools_enabled(env):
    """Whether Copilot sessions may read their context size and restart with a clean one; None if unknown."""
    path = Path(env.get("COPILOT_HOME") or Path.home() / ".copilot") / "settings.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("contextManagementTools") is True
    except (OSError, ValueError, AttributeError):
        return None
