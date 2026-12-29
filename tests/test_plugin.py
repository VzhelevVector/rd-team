import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_hook(**env):
    base = {k: v for k, v in os.environ.items() if k not in ("RDTEAM_ROLE", "COPILOT_PLUGIN_ROOT")}
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "rdteam.py"), "hook", "session-start"],
                            input="{}", capture_output=True, text=True, encoding="utf-8", env={**base, **env})
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_manifest_and_marketplace_names_match():
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    assert [p["name"] for p in market["plugins"]] == [plugin["name"]]
    # The skill must have the plugin's name to run as /rd-team.
    assert (ROOT / "skills" / plugin["name"] / "SKILL.md").exists()


def test_hook_silent_without_role():
    assert run_hook() == ""


def test_hook_injects_only_for_team_session():
    out = run_hook(RDTEAM_ROLE="lead", COPILOT_PLUGIN_ROOT="x")
    assert "lead" in json.loads(out)["additionalContext"]


def test_hook_plain_text_for_claude():
    assert run_hook(RDTEAM_ROLE="lead").startswith("rd-team session")
