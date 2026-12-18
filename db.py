"""SQLite persistence: findings and reviews, red-team results, remediations, non-secret settings and an internal audit log."""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import config
from schemas import Finding, Remediation, Review

SCHEMA = """
CREATE TABLE IF NOT EXISTS findings (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS remediations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, finding_id TEXT NOT NULL, action TEXT NOT NULL,
    data TEXT NOT NULL, UNIQUE(finding_id, action));
CREATE TABLE IF NOT EXISTS attack_results (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, target TEXT, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, event TEXT, details TEXT);
"""


class DuplicateError(Exception):
    pass


# --- Connection ---
def connect(path: Path | str | None = None) -> sqlite3.Connection:
    path = path or config.DB_PATH
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, timeout=config.DB_TIMEOUT)
    conn.executescript(SCHEMA)
    return conn


# --- Findings ---
def add_finding(conn, f: Finding) -> None:
    conn.execute("INSERT OR REPLACE INTO findings VALUES (?, ?)", (f.id, f.model_dump_json()))
    conn.commit()


def list_findings(conn, target: str | None = None) -> list[Finding]:
    rows = [Finding.model_validate_json(r[0]) for r in conn.execute("SELECT data FROM findings")]
    return [f for f in rows if not target or f.target == target]


def get_finding(conn, finding_id: str) -> Finding | None:
    row = conn.execute("SELECT data FROM findings WHERE id = ?", (finding_id,)).fetchone()
    return Finding.model_validate_json(row[0]) if row else None


def review(conn, finding_id: str, r: Review) -> Finding:
    f = get_finding(conn, finding_id)
    if f is None:
        raise ValueError(f"unknown finding: {finding_id}")
    f = f.model_copy(update={"status": r.status, "reviews": [*f.reviews, r]})
    add_finding(conn, f)
    audit(conn, r.actor, "review", {"finding_id": finding_id, "status": r.status.value, "note": r.note})
    return f


# --- Red team ---
def add_attack_results(conn, target: str, results: list[dict]) -> None:
    ts = datetime.now().isoformat(timespec="seconds")
    conn.executemany("INSERT INTO attack_results (ts, target, data) VALUES (?, ?, ?)", [(ts, target, json.dumps(r)) for r in results])
    conn.commit()


def list_attack_results(conn, target: str | None = None) -> list[dict]:
    rows = conn.execute("SELECT ts, target, data FROM attack_results ORDER BY id")
    return [{"ts": ts, "target": t, **json.loads(d)} for ts, t, d in rows if not target or t == target]


# --- Remediations ---
def add_remediation(conn, r: Remediation) -> int:
    if any(x["finding_id"] == r.finding_id and x["status"] != "done" for x in list_remediations(conn)):
        raise DuplicateError(f"an open remediation already exists for {r.finding_id}")
    try:
        cur = conn.execute("INSERT INTO remediations (finding_id, action, data) VALUES (?, ?, ?)",
                           (r.finding_id, r.action.strip().lower(), r.model_dump_json()))
    except sqlite3.IntegrityError:
        raise DuplicateError(f"remediation already exists for {r.finding_id}")
    conn.commit()
    return cur.lastrowid


def list_remediations(conn) -> list[dict]:
    return [{"id": f"REM-{i:03d}", **Remediation.model_validate_json(d).model_dump()}
            for i, d in conn.execute("SELECT id, data FROM remediations ORDER BY id")]


def set_remediation_status(conn, rem_id: str, status: str) -> None:
    rid = int(rem_id.removeprefix("REM-"))
    row = conn.execute("SELECT data FROM remediations WHERE id = ?", (rid,)).fetchone()
    if not row:
        raise ValueError(f"unknown remediation: {rem_id}")
    item = Remediation.model_validate({**json.loads(row[0]), "status": status})
    conn.execute("UPDATE remediations SET data = ? WHERE id = ?", (item.model_dump_json(), rid))
    conn.commit()
    audit(conn, config.ACTOR, "remediation_status", {"id": rem_id, "status": status})


# --- Settings ---
def get_setting(conn, key: str, default=None):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def set_setting(conn, key: str, value) -> None:
    if isinstance(value, dict) and "api_key" in value:
        raise ValueError("API keys must not be stored in the database")
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))
    conn.commit()


# --- Audit ---
def audit(conn, actor: str, event: str, details: dict | None = None) -> None:
    conn.execute("INSERT INTO audit_log (ts, actor, event, details) VALUES (?, ?, ?, ?)",
                 (datetime.now().isoformat(timespec="seconds"), actor, event, json.dumps(details or {})))
    conn.commit()


def list_audit(conn, limit: int = 500) -> list[dict]:
    return [{"ts": ts, "actor": a, "event": e, "details": d}
            for ts, a, e, d in conn.execute("SELECT ts, actor, event, details FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))]
