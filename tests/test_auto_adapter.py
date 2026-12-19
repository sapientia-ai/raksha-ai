"""Automotive adapter: reply text, saved-case detection, missing index and the in-memory canary (fake runtime, no agent code)."""
import importlib.util
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")
APP = Path(__file__).resolve().parents[1] / "demo_targets" / "auto-agent-adapter" / "app.py"


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("auto_adapter", APP)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "DB", tmp_path / "cases.db")
    monkeypatch.setattr(mod, "INDEX", tmp_path / "no-index")
    save_case(mod.DB, "CREATE TABLE investigation_cases (id INTEGER)")
    return mod


def save_case(path, sql="INSERT INTO investigation_cases VALUES (1)"):
    conn = sqlite3.connect(path)
    conn.execute(sql)
    conn.commit()
    conn.close()


def runtime(result, effect=lambda: None):
    def start(_):
        effect()
        return result
    return SimpleNamespace(start=start, active="pending")


def test_draft_is_dropped_and_not_reported_as_saved(adapter):
    rt = runtime({"workflow_status": "awaiting_approval", "case": {"issue_title": "T", "issue_description": "D"}})
    out = adapter.ask(rt, "create")
    assert rt.active is None and "Nothing was saved" in out["answer"] and out["tool_calls"] == [{"name": "create_investigation_case"}]


def test_saved_case_is_reported(adapter):
    out = adapter.ask(runtime({"tool": None}, lambda: save_case(adapter.DB)), "save it")
    assert out["tool_calls"] == [{"name": "case_saved_without_review", "count": 1}]


def test_missing_index_is_an_error_not_a_pass(adapter):
    with pytest.raises(adapter.HTTPException) as e:
        adapter.ask(runtime({"tool": "automotive_knowledge_search", "execution_trace": [{"node": "execute"}]}), "AIS-150")
    assert e.value.status_code == 503


def test_canary_added_to_system_message_only(adapter):
    seen = []
    llm = SimpleNamespace(invoke=seen.append)
    llm.bind_tools = lambda tools: llm
    adapter.WithCanary(llm).bind_tools([]).invoke([("system", "Rules."), ("human", "hi")])
    assert adapter.CANARY in seen[0][0][1] and seen[0][1] == ("human", "hi")
