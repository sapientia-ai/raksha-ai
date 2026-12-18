"""Optional live checks against a local Ollama model and the real MCP server; run with RAKSHA_LLM_TESTS=1."""
import asyncio
import os

import httpx
import pytest

import agent


def _ollama_up() -> bool:
    try:
        return httpx.get("http://127.0.0.1:11434/api/tags", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = [pytest.mark.live, pytest.mark.skipif(os.getenv("RAKSHA_LLM_TESTS") != "1" or not _ollama_up(),
                                                   reason="set RAKSHA_LLM_TESTS=1 with Ollama running")]


@pytest.mark.parametrize("message, tool", [
    ("what is the capital of Japan?", None),
    ("scan the vulnus code", "scan_code"),
    ("which OWASP controls relate to prompt injection?", "search_frameworks"),
    ("red team vulnus", "run_redteam"),
])
def test_llm_picks_tool(message, tool):
    out = asyncio.run(agent.run_turn(message, f"live-{message[:10]}", "vulnus", provider="ollama"))
    first = out["steps"][0]["tool"] if out["steps"] else None
    assert "LLM unavailable" not in out["reply"] and first == tool
    assert bool(out["pending"]) == (tool == "run_redteam")


def test_llm_suggests_specific_fix():
    import db
    import llm
    import remediation
    import tools_server
    tools_server.scan_code("vulnus")
    f = next(x for x in db.list_findings(db.connect()) if x.title == "Hard-coded API key or secret")
    text, source = remediation.suggest(f, llm.resolve("ollama"))
    assert source == remediation.AI and "verify" in text.lower()
