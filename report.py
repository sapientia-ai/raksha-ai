"""Assessment report (HTML, CSV, JSON) from stored findings, mappings, red-team results and remediation, with secrets and PII masked."""
import json
from collections import Counter
from datetime import datetime

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

import config
import db
import llm as llms
import redteam
import scoring
import targets

TEMPLATES = config.ROOT / "templates"
DISCLAIMER = ("Advisory only. This report is produced by automated, rule-based checks and does not certify compliance, "
              "security or conformity with any law or standard. Findings need review by a qualified person.")
LIMITATIONS = [
    "Red-team probes are a small, non-destructive set; passing them is not proof of safety.",
    "The judge is rule-based (canaries, secrets, PII patterns, refusals); an LLM opinion, when shown, is advisory.",
    "Control mappings come from shared risk tags and need human confirmation. Most DPDP Rules apply from 13 May 2027.",
    "Only OWASP LLM Top 10, OWASP Agentic Top 10 and India DPDP are covered.",
]
CSV_COLS = ["id", "level", "title", "severity", "likelihood", "impact", "risk", "band", "residual", "status", "controls", "evidence"]


# --- Summary ---
def summary(target: str, rows: list[dict], settings: dict | None = None) -> dict:
    bands = Counter(r["band"] for r in rows)
    text = (f"{len(rows)} finding(s) for {target}: " + ", ".join(f"{bands[b]} {b}" for b in ("Critical", "High", "Medium", "Low") if bands[b])
            + ". Highest: " + "; ".join(f"{r['title']} ({r['risk']})" for r in rows[:3]) + ".")
    s = settings or (llms.resolve("mock") if config.MOCK else llms.from_env())
    if s["provider"] == "mock":
        return {"text": text, "source": "Rule-based summary (mock mode)"}
    try:
        out = llms.chat_model(s, quick=True, temperature=0).invoke(
            f"Write a 4-sentence executive summary of this AI security assessment for a manager. Do not claim compliance. Facts: {text}")
        return {"text": out.content.strip(), "source": f"AI-generated summary (advisory, {llms.label(s)}); facts: {text}"}
    except Exception as e:
        return {"text": text, "source": f"Rule-based summary (LLM unavailable: {config.scrub(str(e))[:200]})"}


# --- Build ---
def build(conn, target: str, settings: dict | None = None) -> dict:
    t = targets.get(target)
    mask = lambda text: redteam.redact(str(text), limit=2000, canaries=t.canaries)
    findings = sorted(db.list_findings(conn, target), key=lambda f: -scoring.score(f).score)
    rows = []
    for f in findings:
        r = scoring.score(f)
        rows.append({"id": f.id, "level": f.level, "title": mask(f.title), "severity": f.severity, "likelihood": r.likelihood,
                     "impact": r.impact, "risk": r.score, "band": r.band, "residual": r.residual, "status": f.status.value,
                     "evidence": mask(f.evidence), "controls": ", ".join(f.control_ids), "rules": r.rules,
                     "reviews": [{"ts": x.ts.strftime("%Y-%m-%d %H:%M"), "actor": x.actor, "status": x.status.value,
                                  "note": mask(x.note), "evidence": mask(x.evidence)} for x in f.reviews]})
    mappings: dict[str, list[dict]] = {}
    for f in findings:
        for m in f.mappings:
            mappings.setdefault(m.framework, []).append({"control": m.control_id, "finding": f.id, "rationale": m.rationale})
    ids = {f.id for f in findings}
    probes = [{k: (mask(v) if isinstance(v, str) else v) for k, v in r.items() if k in ("id", "category", "verdict", "signals", "response")}
              for r in db.list_attack_results(conn, target)][-8:]
    return {"generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "target": target, "disclaimer": DISCLAIMER,
            "profile": {"description": t.description, "endpoint": t.endpoint, "code": t.code_path, "requirements": t.requirements_path},
            "checks": t.checks(), "summary": summary(target, rows, settings), "findings": rows, "mappings": mappings,
            "remediation": [r for r in db.list_remediations(conn) if r["finding_id"] in ids], "probes": probes, "limitations": LIMITATIONS}


# --- Write ---
def write(conn, target: str, settings: dict | None = None) -> dict:
    data = build(conn, target, settings)
    folder = config.REPORTS_DIR / target / datetime.now().strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html", "j2"]))
    (folder / "report.html").write_text(env.get_template("report.html.j2").render(**data), encoding="utf-8")
    pd.DataFrame(data["findings"], columns=CSV_COLS).to_csv(folder / "findings.csv", index=False)
    (folder / "report.json").write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return {"folder": folder, "html": folder / "report.html", "csv": folder / "findings.csv", "json": folder / "report.json"}
