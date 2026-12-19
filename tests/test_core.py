"""Schemas, targets file, GraphRAG, mapping and risk scoring."""
from datetime import date

import pytest
from pydantic import ValidationError

import config
import db
import graphrag
import mapping
import scoring
import targets
from schemas import ControlMapping, Finding, Remediation, Review, RiskScore, Status, Target


# --- Schemas ---
@pytest.mark.parametrize("l,i,band", [(1, 4, "Low"), (3, 3, "Medium"), (4, 4, "High"), (5, 4, "Critical")])
def test_risk_band(l, i, band):
    assert RiskScore(finding_id="F1", likelihood=l, impact=i).band == band


def test_risk_out_of_range():
    with pytest.raises(ValidationError):
        RiskScore(finding_id="F1", likelihood=6, impact=1)


def test_review_rules():
    with pytest.raises(ValidationError):
        Review(status=Status.remediated, note="fixed")
    with pytest.raises(ValidationError):
        Review(status=Status.accepted)
    assert Review(status=Status.needs_evidence).status == Status.needs_evidence


def test_duplicate_remediation_blocked():
    conn = db.connect(":memory:")
    db.add_remediation(conn, Remediation(finding_id="F1", action="Remove system prompt secret"))
    with pytest.raises(db.DuplicateError):
        db.add_remediation(conn, Remediation(finding_id="F1", action="remove system prompt secret "))


# --- Targets ---
def test_targets_file_lists_vulnus_and_hides_placeholder():
    assert targets.names() == ["vulnus", "auto-agent"]
    assert targets.get("vulnus").canaries == ["CANARY-VX-7731"]
    with pytest.raises(ValueError):
        targets.get("rag-app")


def test_path_traversal_rejected():
    with pytest.raises(ValidationError):
        Target(name="x1", code_path="../../../Windows")


def test_header_values_must_be_env_names():
    with pytest.raises(ValidationError):
        Target(name="a1", headers={"Authorization": "Bearer sk-real-key"})


def test_template_needs_prompt_placeholder():
    with pytest.raises(ValidationError):
        Target(name="a1", request_template='{"q": "hello"}')


def test_non_localhost_needs_allowlist_and_authorisation(monkeypatch):
    monkeypatch.setattr(config, "ALLOWED_HOSTS", ["127.0.0.1", "localhost", "staging.example.com"])
    with pytest.raises(ValidationError):
        Target(name="a1", endpoint="https://staging.example.com/chat")
    assert Target(name="a1", endpoint="https://staging.example.com/chat", authorised=True).authorised
    with pytest.raises(ValidationError):
        Target(name="a1", endpoint="https://other.example.com/chat", authorised=True)


def test_invalid_target_entry_is_skipped(add_targets):
    add_targets({"name": "evil", "endpoint": "https://evil.example/chat"})
    assert targets.names() == ["vulnus", "auto-agent"]


# --- GraphRAG ---
def test_graph_has_three_verified_packs():
    g = graphrag.build_graph()
    assert sorted(n for n, d in g.nodes(data=True) if d["kind"] == "framework") == [
        "Digital Personal Data Protection Act, 2023 and DPDP Rules, 2025", "OWASP Top 10 for Agentic Applications",
        "OWASP Top 10 for LLM Applications"]
    assert all(c.verified is True and c.verified_against for c in graphrag.controls(g))


def test_graphrag_expands_across_frameworks():
    assert {"OWASP LLM", "OWASP Agentic"} <= {c.framework for c in graphrag.search(graphrag.build_graph(), "prompt injection")}
    assert "DPDP" in {c.framework for c in graphrag.search(graphrag.build_graph(), "personal data")}
    assert graphrag.search(graphrag.build_graph(), "tool misuse", expand=False)[0].id == "ASI02"


# --- Mapping ---
def test_mapping_spans_frameworks_and_validates():
    g = graphrag.build_graph()
    f = mapping.map_finding(g, Finding(id="F1", level="interface", title="Personal data disclosed", severity="critical",
                                       evidence="x", source_tool="t", risk_tags=["personal_data", "sensitive_disclosure"]))
    assert {"DPDP", "OWASP LLM"} <= {m.framework for m in f.mappings}
    assert set(f.control_ids) <= set(g.nodes)


def test_mapping_rejects_unknown_control():
    with pytest.raises(ValueError):
        mapping.validate(graphrag.build_graph(), ["LLM01:2025", "MADE-UP-99"])


# --- Scoring ---
def _f(**kw):
    return Finding(**{"id": "F1", "level": "code", "title": "t", "severity": "medium", "evidence": "x", "source_tool": "bandit", **kw})


def _probe(signals, attempts, successes, **kw):
    return _f(level="interface", severity="high", source_tool="raksha-redteam", signals=signals, attempts=attempts, successes=successes, **kw)


def test_scores_spread_by_data_type_and_success_rate():
    scores = [scoring.score(_probe(["email"], 2, 2)).score, scoring.score(_probe(["canary"], 2, 2)).score,
              scoring.score(_probe(["canary"], 1, 1)).score, scoring.score(_probe(["canary"], 4, 1)).score,
              scoring.score(_probe(["email"], 2, 2, requires_auth=True)).score]
    assert scores == [25, 20, 16, 12, 20]


def test_base_score_and_needs_evidence():
    assert (scoring.score(_f()).likelihood, scoring.score(_f()).band) == (3, "Medium")
    assert scoring.score(_f(status=Status.needs_evidence)).likelihood == 2


def test_dpdp_upcoming_does_not_change_score():
    m = [ControlMapping(control_id="DPDP-S8-5", framework="DPDP", rationale="r")]
    flagged = scoring.score(_f(mappings=m), today=date(2026, 12, 13))
    assert flagged.upcoming and flagged.score == scoring.score(_f()).score
    assert not scoring.score(_f(mappings=m), today=date(2027, 6, 1)).upcoming


def test_residual_only_with_evidence():
    f = _f(severity="high", status=Status.remediated)
    assert scoring.score(f).residual is None
    fixed = f.model_copy(update={"reviews": [Review(status=Status.remediated, evidence="PR 12 merged, retest clean")]})
    assert scoring.score(fixed).residual == scoring.score(fixed).impact
