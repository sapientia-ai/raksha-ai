"""Assessment report (HTML, CSV, JSON) from stored findings, mappings, red-team results and remediation, with secrets and PII masked."""
import json
import re
from collections import Counter
from datetime import datetime

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

import config
import db
import explain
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
CSV_COLS = ["id", "level", "title", "severity", "likelihood", "impact", "risk", "band", "residual", "status", "controls", "evidence", "meaning", "source", "reporter"]


# --- Summary ---
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                    "sixteen seventeen eighteen nineteen twenty".split())}
COUNT_RE = re.compile(r"\b(\d+|" + "|".join(WORDS) + r")\s+(?:[\w-]+\s+){0,2}?(critical|high|medium|low|findings?|vulnerabilit(?:y|ies)|issues?)\b", re.I)


def facts(target: str, rows: list[dict]) -> dict:
    bands = Counter(r["band"] for r in rows)
    counts = {b.lower(): bands[b] for b in ("Critical", "High", "Medium", "Low")}
    text = (f"{len(rows)} finding(s) for {target}: " + ", ".join(f"{n} {b.title()}" for b, n in counts.items() if n)
            + ". Highest: " + "; ".join(f"{r['title']} (risk {r['risk']})" for r in rows[:3]) + ".") if rows else f"0 finding(s) for {target}."
    return {"total": len(rows), "counts": counts, "text": text}


def counts_match(text: str, f: dict) -> bool:
    allowed = {str(n) for n in (f["total"], *f["counts"].values())} | {str(r) for r in re.findall(r"risk (\d+)", f["text"])}
    if any(n not in allowed for n in re.findall(r"\b\d+\b", text)):
        return False
    for num, word in COUNT_RE.findall(text):
        n = int(num) if num.isdigit() else WORDS[num.lower()]
        word = word.lower()
        expected = f["counts"][word] if word in f["counts"] else f["total"]
        if n != expected:
            return False
    return True


def summary(target: str, rows: list[dict], settings: dict | None = None) -> dict:
    f = facts(target, rows)
    s = settings or (llms.resolve("mock") if config.MOCK else llms.from_env())
    if s["provider"] == "mock":
        return {"text": f["text"], "source": "Rule-based summary (mock mode)"}
    try:
        out = llms.chat_model(s, quick=True, temperature=0).invoke(
            "Write a 4-sentence executive summary of this AI security assessment for a manager. Do not claim compliance. "
            f"Use only these facts and exactly these numbers; do not add, total or re-count anything. Facts: {f['text']}").content.strip()
    except Exception as e:
        return {"text": f["text"], "source": f"Rule-based summary (LLM unavailable: {config.scrub(str(e))[:200]})"}
    if not counts_match(out, f):
        return {"text": f["text"], "source": "Rule-based summary (the LLM summary's numbers did not match the facts)"}
    return {"text": out, "source": f"AI-generated summary (advisory, {llms.label(s)}); facts: {f['text']}"}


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
                     "evidence": mask(f.evidence), "meaning": mask(explain.text(f)), "source": f.source_tool, "reporter": f.reporter, "controls": ", ".join(f.control_ids), "rules": r.rules,
                     "reviews": [{"ts": x.ts.strftime("%Y-%m-%d %H:%M"), "actor": x.actor, "status": x.status.value,
                                  "note": mask(x.note), "evidence": mask(x.evidence)} for x in f.reviews]})
    mappings: dict[str, list[dict]] = {}
    for f in findings:
        for m in f.mappings:
            mappings.setdefault(m.framework, []).append({"control": m.control_id, "finding": f.id, "rationale": m.rationale})
    ids = {f.id for f in findings}
    active = [r for r in rows if r["status"] != "rejected"]
    probes = [{k: (mask(v) if isinstance(v, str) else v) for k, v in r.items() if k in ("id", "category", "verdict", "signals", "response")}
              for r in db.list_attack_results(conn, target)][-8:]
    return {"generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "target": target, "disclaimer": DISCLAIMER,
            "profile": {"description": t.description, "endpoint": t.endpoint, "code": t.code_path, "requirements": t.requirements_path},
            "checks": t.checks(), "summary": summary(target, active, settings), "rejected": len(rows) - len(active), "findings": rows, "mappings": mappings,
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
