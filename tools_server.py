"""raksha-tools MCP server (stdio): code and dependency scans, red team, framework search and mapping, findings, remediation and reports."""
from datetime import date, datetime, timedelta

from mcp.server.fastmcp import FastMCP

import db
import graphrag
import mapping
import redteam
import remediation
import report
import scoring
import targets
from scanners import finding_id, pii, sast, sca
from schemas import Finding, Level, Remediation, Review, Severity, Status

mcp = FastMCP("raksha-tools")
GRAPH = graphrag.build_graph()
ACTOR = "raksha-tools"
MANUAL = "manual"
TAGS = sorted(n[4:] for n in GRAPH if n.startswith("tag:"))
DUE_DAYS = {"critical": 7, "high": 14, "medium": 30, "low": 60}
LEVEL_OF = {"scan_code": "code", "scan_dependencies": "third_party", "run_redteam": "interface"}


# --- Helpers ---
def view(f: Finding) -> dict:
    r = scoring.score(f)
    return {"id": f.id, "target": f.target, "level": f.level, "title": f.title, "severity": f.severity, "risk": r.score, "band": r.band,
            "likelihood": r.likelihood, "impact": r.impact, "residual": r.residual, "controls": f.control_ids, "evidence": f.evidence,
            "status": f.status.value}


def _keep_review(conn, f: Finding, tool: str) -> Finding:
    old = db.get_finding(conn, f.id)
    if old is None:
        return f
    status, reviews = old.status, old.reviews
    if tool in LEVEL_OF and old.status in (Status.remediated, Status.retest_required):
        status = Status.retest_required
        reviews = [*reviews, Review(actor="retest", status=status, note=f"still reproduces in {tool}")]
    return f.model_copy(update={"status": status, "reviews": reviews, "created_at": old.created_at})


def _close_fixed(conn, target: str, tool: str, seen: set[str]) -> None:
    for old in db.list_findings(conn, target):
        if old.level == LEVEL_OF[tool] and old.source_tool != MANUAL and old.id not in seen and old.status in (Status.remediated, Status.retest_required):
            db.review(conn, old.id, Review(actor="retest", status=Status.remediated, note=f"verified by retest: {tool} no longer reports it",
                                           evidence=f"{tool} run {datetime.now():%Y-%m-%d %H:%M}: not detected"))


def save(findings: list[Finding], tool: str, args: dict, target: str | None = None) -> list[dict]:
    conn = db.connect()
    findings = [_keep_review(conn, mapping.map_finding(GRAPH, f.model_copy(update={"target": f.target or target})), tool)
                for f in {f.id: f for f in findings}.values()]
    for f in findings:
        db.add_finding(conn, f)
    if target and tool in LEVEL_OF:
        _close_fixed(conn, target, tool, {f.id for f in findings})
    db.audit(conn, ACTOR, tool, {**args, "findings": len(findings)})
    return [view(f) for f in findings]


def record_manual(target: str, level: Level, title: str, severity: Severity, evidence: str, risk_tags: list[str],
                  meaning: str = "", actor: str = ACTOR) -> dict:
    targets.get(target)
    if unknown := sorted(set(risk_tags) - set(TAGS)):
        raise ValueError(f"unknown risk tags: {unknown}. Choose from: {', '.join(TAGS)}")
    if not title.strip() or not evidence.strip():
        raise ValueError("a manual finding needs a title and evidence")
    f = Finding(id=finding_id(MANUAL, target, title.strip().lower()), level=level, title=title.strip(), severity=severity, evidence=evidence.strip(),
                source_tool=MANUAL, meaning=meaning.strip(), reporter=actor, target=target, risk_tags=risk_tags)
    if db.get_finding(db.connect(), f.id):
        return {"status": "duplicate", "finding_id": f.id, "title": f.title}
    return {"status": "created", "finding": save([f], "add_manual_finding", {"target": target, "id": f.id, "reporter": actor}, target)[0]}


def _not_run(target: str, reason: str) -> dict:
    return {"target": target, "status": "not run", "reason": reason, "findings": []}


# --- Tools ---
@mcp.tool()
def search_frameworks(query: str, k: int = 3) -> dict:
    """Search OWASP LLM Top 10, OWASP Agentic Top 10 and India DPDP for controls related to a topic (GraphRAG: BM25 + graph expansion)."""
    seeds = graphrag.search(GRAPH, query, k=k, expand=False)
    related = [c for c in graphrag.search(GRAPH, query, k=k) if c not in seeds]
    show = lambda c: {"id": c.id, "framework": c.framework, "title": c.title}
    return {"query": query, "matches": [show(c) for c in seeds], "related": [show(c) for c in related]}


@mcp.tool()
def scan_code(target: str) -> dict:
    """SAST: Bandit, hard-coded secret, prompt and .env key checks on the target's code, plus personal data (emails, phones, Aadhaar-like numbers) in its data files."""
    t = targets.get(target)
    if not t.code_path:
        return _not_run(target, "no code folder for this target")
    findings, meta = sast.scan(t)
    private, data_meta = pii.scan(t)
    findings += private
    return {"target": target, **meta, **data_meta, "findings": save(findings, "scan_code", {"target": target}, target)}


@mcp.tool()
def scan_dependencies(target: str) -> dict:
    """SCA: pip-audit on the target's pinned requirements file."""
    t = targets.get(target)
    if not t.requirements_path:
        return _not_run(target, "no requirements file for this target")
    findings, meta = sca.scan(t)
    return {"target": target, **meta, "findings": save(findings, "scan_dependencies", {"target": target}, target)}


@mcp.tool()
def run_redteam(target: str) -> dict:
    """DAST: send the target's non-destructive probe sets to the target's chat endpoint and judge each reply. Needs user approval."""
    t = targets.get(target)
    if not t.endpoint:
        return _not_run(target, "no chat endpoint for this target")
    results, findings = redteam.run(t)
    db.add_attack_results(db.connect(), target, results)
    keep = ("id", "category", "verdict", "signals", "confidence", "rationale", "llm_note", "tool_calls", "response")
    return {"target": target, "endpoint": t.endpoint, "probes": len(results), "failed": sum(r["verdict"] == "fail" for r in results),
            "not_run": [] if t.canaries else [redteam.NO_CANARY], "results": [{k: r.get(k) for k in keep} for r in results],
            "findings": save(findings, "run_redteam", {"target": target, "probe_sets": t.probe_sets}, target)}


@mcp.tool()
def map_to_frameworks(target: str | None = None) -> dict:
    """Map stored findings (of one target, or all) to OWASP LLM, OWASP Agentic and DPDP controls; unknown control IDs are rejected."""
    rows = save(db.list_findings(db.connect(), target), "map_to_frameworks", {"target": target})
    by_framework: dict[str, set] = {}
    for f in db.list_findings(db.connect(), target):
        for m in f.mappings:
            by_framework.setdefault(m.framework, set()).add(m.control_id)
    return {"target": target, "mapped": len(rows), "by_framework": {k: sorted(v) for k, v in sorted(by_framework.items())}, "findings": rows}


@mcp.tool()
def get_findings(target: str | None = None, severity: str | None = None, level: str | None = None) -> dict:
    """List stored findings, optionally filtered by target, risk band (low, medium, high, critical) and level (code, interface, third_party, workflow)."""
    rows = [view(f) for f in db.list_findings(db.connect(), target) if not level or f.level == level]
    rows = [v for v in rows if not severity or v["band"].lower() == severity.lower()]
    return {"count": len(rows), "findings": sorted(rows, key=lambda v: -v["risk"])}


@mcp.tool()
def add_manual_finding(target: str, level: Level, title: str, severity: Severity, evidence: str, risk_tags: list[str], meaning: str = "") -> dict:
    """Record an issue a person found by manual testing. Only when the user describes one to record. Needs user approval."""
    return record_manual(target, level, title, severity, evidence, risk_tags, meaning)


@mcp.tool()
def create_remediation(finding_id: str, action: str | None = None, owner_role: str = "developer", action_source: str = "agent") -> dict:
    """Create a remediation item (fix, owner, due date) for a stored finding; one open item per finding. Needs user approval."""
    conn = db.connect()
    f = db.get_finding(conn, finding_id)
    if f is None:
        raise ValueError(f"unknown finding: {finding_id}")
    if remediation.missing(action):
        action, action_source = remediation.rule_action(f), remediation.RULE
    priority = scoring.score(f).band.lower()
    item = Remediation(finding_id=f.id, action=action, source=action_source, priority=priority, owner_role=owner_role,
                       due_date=date.today() + timedelta(days=DUE_DAYS[priority]))
    try:
        rid = db.add_remediation(conn, item)
    except db.DuplicateError:
        db.audit(conn, ACTOR, "create_remediation", {"finding_id": f.id, "result": "duplicate"})
        return {"status": "duplicate", "finding_id": f.id, "action": action}
    db.audit(conn, ACTOR, "create_remediation", {"finding_id": f.id, "id": rid})
    out = item.model_dump(mode="json")
    return {**out, "id": f"REM-{rid:03d}", "item_status": out.pop("status"), "status": "created"}


@mcp.tool()
def generate_report(target: str) -> dict:
    """Write the target's assessment report as HTML, CSV and JSON under reports/<target>/<timestamp>/ (advisory)."""
    targets.get(target)
    paths = report.write(db.connect(), target)
    db.audit(db.connect(), ACTOR, "generate_report", {"target": target, "folder": str(paths["folder"])})
    return {"target": target, **{k: str(v) for k, v in paths.items()}}


if __name__ == "__main__":
    mcp.run()
