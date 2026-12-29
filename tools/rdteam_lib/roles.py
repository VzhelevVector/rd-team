"""Which roles exist and which model each of them uses."""
from functools import lru_cache
from pathlib import Path

from .errors import Refused
from .files import read_json

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
INDEPENDENT_ROLES = ("reviewer", "advisor")  # they must not share the blind spots of Builder's model


@lru_cache(maxsize=None)
def load_roles():
    return read_json(TEMPLATES / "roles.json")


@lru_cache(maxsize=None)
def _models():
    return read_json(TEMPLATES / "models.json")


def is_headless(role):
    return load_roles()[role]["launch"] == "headless"


def check_known(names, where):
    unknown = [name for name in names if name not in load_roles()]
    if unknown:
        raise Refused(f"{where}: unknown role {', '.join(unknown)}. Known roles: {', '.join(load_roles())}.")


def model_for(role, host, overrides=None):
    """{"model", "effort"} of a role; the project may name another model."""
    settings = dict(_models()[host][role])
    if overrides and role in overrides:
        settings["model"] = overrides[role]
    return settings


def family(model):
    for prefix, name in _models()["families"].items():
        if model.startswith(prefix):
            return name
    raise Refused(f"The maker of model '{model}' is unknown. Add it to \"families\" in {TEMPLATES / 'models.json'}.")


def family_warning(role, host, overrides=None):
    """Text for the human when an independent role runs on a model of Builder's family, otherwise None."""
    if role not in INDEPENDENT_ROLES:
        return None
    model = model_for(role, host, overrides)["model"]
    builder = model_for("builder", host, overrides)["model"]
    if family(model) != family(builder):
        return None
    return (f"Warning: {role} runs on {model}, from the same maker as Builder's {builder}. "
            "It may miss the same mistakes.")
