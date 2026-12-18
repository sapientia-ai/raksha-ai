"""Shared test setup: mock mode, a temporary database, checkpoints and reports, and actions recorded as "test-run"."""
import os
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["RAKSHA_MOCK"] = "1"

import config


# --- Fixtures ---
@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACTOR", "test-run")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "raksha.db")
    monkeypatch.setattr(config, "CHECKPOINT_PATH", tmp_path / "checkpoints.db")
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)


@pytest.fixture
def add_targets(tmp_path, monkeypatch):
    def add(*entries: dict):
        base = yaml.safe_load((ROOT / "targets.yaml").read_text(encoding="utf-8"))
        path = tmp_path / "targets.yaml"
        path.write_text(yaml.safe_dump({"targets": base["targets"] + list(entries)}), encoding="utf-8")
        monkeypatch.setattr(config, "TARGETS_FILE", path)
    return add
