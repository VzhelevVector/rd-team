import json
import re

import pytest
import yaml

from rdteam_lib import config, roles
from rdteam_lib.errors import Refused

ROOT = config.TEMPLATES.parent
AGENTS = sorted((ROOT / "agents").glob("*.md"))
SKILLS = sorted((ROOT / "skills").glob("*/SKILL.md"))
HANDOFF_FIELDS = ["Task", "Goals", "Base revision", "Acceptance criteria", "Decisions and rejected options",
                  "Files touched", "Test evidence", "Open questions", "Next action"]


def front_matter(path):
    head = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S).group(1)
    return yaml.safe_load(head)


@pytest.mark.parametrize("path", AGENTS, ids=lambda p: p.stem)
def test_every_agent_contains_core_principle(path):
    principle = (config.TEMPLATES / "core-principle.md").read_text(encoding="utf-8").strip()
    assert "general model of the problem" in principle
    assert principle in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", AGENTS, ids=lambda p: p.stem)
def test_file_name_equals_agent_name(path):
    header = front_matter(path)
    assert header["name"] == path.stem and header["description"]


@pytest.mark.parametrize("path", SKILLS, ids=lambda p: p.parent.name)
def test_folder_name_equals_skill_name(path):
    header = front_matter(path)
    assert header["name"] == path.parent.name and header["description"]


def test_roles_and_agents_match():
    assert {f"team-{name}" for name in roles.load_roles()} == {path.stem for path in AGENTS}


@pytest.mark.parametrize("host", ["copilot", "claude"])
def test_every_role_has_a_model_on_every_host(host):
    for role in roles.load_roles():
        assert roles.model_for(role, host)["model"]


@pytest.mark.parametrize("role", ["reviewer", "advisor"])
def test_reviewer_and_advisor_use_other_family(role):
    builder = roles.model_for("builder", "copilot")["model"]
    assert roles.family(roles.model_for(role, "copilot")["model"]) != roles.family(builder)
    assert roles.family_warning(role, "copilot") is None


def test_project_can_change_a_model_and_is_warned_about_the_same_family():
    overrides = {"reviewer": roles.model_for("builder", "copilot")["model"]}
    assert roles.model_for("reviewer", "copilot", overrides)["model"] == overrides["reviewer"]
    assert "reviewer" in roles.family_warning("reviewer", "copilot", overrides)


def test_unknown_model_family_is_an_error():
    with pytest.raises(Refused, match="mystery-1"):
        roles.family("mystery-1")


@pytest.mark.parametrize("field, value", [
    ("on_demand_roles", ["advisor", "wizard"]),
    ("vectorworks_roles", ["wizard"]),
    ("models", {"wizard": "claude-opus-5.5"}),
])
def test_config_rejects_unknown_roles(tmp_path, field, value):
    path = tmp_path / "team.json"
    path.write_text(json.dumps({"project": "x", field: value}), encoding="utf-8")
    with pytest.raises(Refused, match="wizard"):
        config.load(path)


def test_handoff_template_has_all_fields():
    text = (config.TEMPLATES / "handoff.md").read_text(encoding="utf-8")
    assert re.findall(r"(?m)^## (.+)$", text) == HANDOFF_FIELDS
