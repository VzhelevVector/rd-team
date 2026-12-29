"""Project settings in .team/team.json and the goals file."""
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import Refused
from .files import read_json, read_text, write_json
from .roles import TEMPLATES, check_known

TEAM_DIR = ".team"
CONFIG_NAME = "team.json"


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _text_list(value):
    return isinstance(value, list) and all(_text(item) for item in value)


def _flag(value):
    return isinstance(value, bool)


def _percent(value):
    return _count(value) and value <= 100


def _text_map(value):
    return isinstance(value, dict) and all(_text(item) for item in value.values())


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


FIELDS = {
    "project": (_text, "a name"),
    "vcs": (lambda value: value in ("git", "perforce"), '"git" or "perforce"'),
    "host": (lambda value: value in ("auto", "copilot", "claude"), '"auto", "copilot" or "claude"'),
    "sdd_dir": (_text, "a folder, relative to the project or absolute"),
    "build": (_text_list, "a list of commands"),
    "test": (_text_list, "a list of commands"),
    "on_demand_roles": (_text_list, "a list of role names"),
    "vectorworks_roles": (_text_list, "a list of role names"),
    "models": (_text_map, 'model names by role, for example {"builder": "claude-opus-5.5"}'),
    "auto_merge": (_flag, "true or false"),
    "protected_paths": (_text_list, "a list of paths"),
    "review_rounds": (_count, "a number from 1"),
    "advisor_calls": (_count, "a number from 1"),
    "keep_handoffs": (_count, "a number from 1"),
    "refresh_at": (_percent, "a percentage from 1 to 100"),
}

ROLE_FIELDS = ("on_demand_roles", "vectorworks_roles", "models")


def validate(data, path):
    for field, value in data.items():
        if field not in FIELDS:
            raise Refused(f"{path}: unknown field '{field}'. Known fields: {', '.join(FIELDS)}.")
        is_valid, expected = FIELDS[field]
        if not is_valid(value):
            raise Refused(f"{path}: '{field}' must be {expected}, not {value!r}.")
        if field in ROLE_FIELDS:
            check_known(value, f"{path}: '{field}'")
    return data


def load(path):
    try:
        data = read_json(path)
    except ValueError as error:
        raise Refused(f"{path} is not valid JSON: {error}.") from None
    if not isinstance(data, dict):
        raise Refused(f"{path} must contain a JSON object.")
    return validate({**read_json(TEMPLATES / CONFIG_NAME), **data}, path)


@dataclass(frozen=True)
class Project:
    root: Path
    config: dict

    def set(self, field, value):
        """Change one field in team.json."""
        path = self.root / TEAM_DIR / CONFIG_NAME
        write_json(path, validate({**read_json(path), field: value}, path))
        self.config[field] = value

    @property
    def team_dir(self):
        return self.root / TEAM_DIR

    @property
    def sdd_dir(self):
        return self.root / Path(self.config["sdd_dir"]).expanduser()

    @property
    def goals_path(self):
        return self.sdd_dir / "GOALS.md"


def find_project(folder):
    """The project that contains this folder, or None. Worktrees below .team/ belong to the project around them."""
    folder = Path(folder).resolve()
    for root in (folder, *folder.parents):
        path = root / TEAM_DIR / CONFIG_NAME
        if path.exists():
            return Project(root, load(path))
    return None


def goals_state(path):
    if not Path(path).exists():
        return "missing"
    return "approved" if re.search(r"(?mi)^Status:\s*approved\b", read_text(path)) else "draft"
