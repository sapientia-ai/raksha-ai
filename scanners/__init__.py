"""Scanners: SAST (code) and SCA (dependencies)."""
import hashlib
from pathlib import Path

import config


# --- Helpers ---
def finding_id(*parts) -> str:
    return "F-" + hashlib.sha1("|".join(map(str, parts)).encode(), usedforsecurity=False).hexdigest()[:8]


def rel(path: Path) -> str:
    for root in (config.ROOT, config.WORKSPACE):
        if path.is_relative_to(root):
            return path.relative_to(root).as_posix()
    return path.name
