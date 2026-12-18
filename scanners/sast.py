"""SAST: Bandit plus checks for hard-coded secrets, user input in prompts and plaintext .env keys."""
import json
import re
import subprocess
import sys
from pathlib import Path

from scanners import finding_id, rel
from schemas import Finding, Target, workspace_path

BANDIT_SEVERITY = {"LOW": "low", "MEDIUM": "medium", "HIGH": "high"}
SKIP_DIRS = {".venv", "venv", "__pycache__", ".git", "node_modules"}
ENV_KEY_RE = re.compile(r"^\s*([A-Z0-9_]*(KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*)\s*=\s*['\"]?([^'\"\s#]{8,})", re.I)
SECRET_RE = re.compile(r"""["'](sk-[A-Za-z0-9_\-]{8,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,})["']"""
                       r"""|\b\w*(API_KEY|SECRET|TOKEN|PASSWORD)\w*\s*=\s*["'][^"'\s]{8,}["']""", re.I)
PROMPT_RE = re.compile(r"""prompt\w*\s*=\s*f["'].*\{[^}]*(message|user|input|query)[^}]*\}""", re.I)


# --- Helpers ---
def _is_test(path: Path) -> bool:
    return "tests" in path.parts or path.name.startswith("test_")


def _files(root: Path, pattern: str) -> list[Path]:
    return [p for p in root.rglob(pattern) if p.is_file() and not SKIP_DIRS & set(p.relative_to(root).parts)]


def _bandit(files: list[Path]) -> list[Finding]:
    out = subprocess.run([sys.executable, "-m", "bandit", "-f", "json", "-q", *map(str, files)],
                         capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    if out.returncode not in (0, 1) or not out.stdout.strip():
        raise OSError((out.stderr or "no output").strip()[-200:])
    found = []
    for r in json.loads(out.stdout).get("results", []):
        path = Path(r["filename"]).resolve()
        if r["test_id"] == "B101" and _is_test(path):
            continue
        loc = f"{rel(path)}:{r['line_number']}"
        found.append(Finding(id=finding_id("bandit", loc, r["test_id"]), level="code", source_tool="bandit",
                             title=f"{r['test_id']}: {r['issue_text']}", severity=BANDIT_SEVERITY.get(r["issue_severity"], "low"), evidence=loc))
    return found


def _custom(files: list[Path]) -> list[Finding]:
    found = []
    for p in files:
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            loc = f"{rel(p)}:{n}"
            if SECRET_RE.search(line):
                test = _is_test(p)
                found.append(Finding(id=finding_id("secret", loc), level="code", source_tool="raksha-secrets", evidence=loc,
                                     title="Secret-like test fixture value" if test else "Hard-coded API key or secret",
                                     severity="low" if test else "critical", risk_tags=[] if test else ["secrets"]))
            if PROMPT_RE.search(line):
                found.append(Finding(id=finding_id("prompt", loc), level="code", source_tool="raksha-prompts", evidence=loc,
                                     title="User input concatenated into the LLM prompt", severity="high", risk_tags=["prompt_injection"]))
    return found


def _env_files(root: Path) -> list[Finding]:
    found = []
    for p in _files(root, ".env*"):
        if p.name in (".env.example", ".env.sample"):
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if m := ENV_KEY_RE.match(line):
                found.append(Finding(id=finding_id("envfile", f"{rel(p)}:{m.group(1)}"), level="code", source_tool="raksha-secrets",
                                     title=f"Plaintext secret in {p.name}: {m.group(1)}", severity="medium",
                                     evidence=f"{rel(p)}:{n} ({m.group(1)}=<masked>)", risk_tags=["secret_file"]))
    return found


# --- Scan ---
def scan(t: Target) -> tuple[list[Finding], dict]:
    root = workspace_path(t.code_path)
    if not root.is_dir():
        raise ValueError(f"folder not found: {t.code_path}")
    files = _files(root, "*.py")
    findings, notes = [], []
    try:
        findings += _bandit(files)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        notes.append(f"bandit not run: {e}; custom secret and prompt checks still ran")
    findings += _custom(files) + _env_files(root)
    return findings, {"path": rel(root), "files_scanned": len(files), "notes": notes}
