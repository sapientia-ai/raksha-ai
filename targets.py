"""Fixed target list read from targets.yaml; disabled entries are hidden."""
import logging

import yaml

import config
from schemas import Target

log = logging.getLogger("raksha.targets")


# --- Load ---
def load(path=None) -> list[Target]:
    raw = yaml.safe_load((path or config.TARGETS_FILE).read_text(encoding="utf-8")) or {}
    out = []
    for item in raw.get("targets", []):
        if not item.get("enabled", True):
            continue
        try:
            out.append(Target.model_validate(item))
        except ValueError as e:
            log.warning("skipping invalid target %s: %s", item.get("name"), e)
    return out


def names() -> list[str]:
    return [t.name for t in load()]


def get(name: str) -> Target:
    for t in load():
        if t.name == name:
            return t
    raise ValueError(f"unknown target '{name}'. Available: {names()}")
