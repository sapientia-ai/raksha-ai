"""SCA: pip-audit on a target's pinned requirements, with a clearly labelled cached result if pip-audit cannot run."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import config
from scanners import finding_id, rel
from schemas import Finding, Target, workspace_path

FIXTURES = config.ROOT / "fixtures"
LIVE, CACHED = "pip-audit (live)", "CACHED fixture (pip-audit unavailable)"


# --- pip-audit ---
def _audit(pinned: list[str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        pins = Path(tmp) / "requirements.txt"
        pins.write_text("\n".join(pinned), encoding="utf-8")
        out = subprocess.run([sys.executable, "-m", "pip_audit", "-r", str(pins), "--no-deps", "--disable-pip", "--format", "json",
                              "--progress-spinner", "off"], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    if not out.stdout.strip():
        raise OSError((out.stderr or "no output").strip()[-200:])
    return json.loads(out.stdout)


def read_requirements(path: Path) -> str:
    raw = path.read_bytes()
    return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")


# --- Scan ---
def scan(t: Target) -> tuple[list[Finding], dict]:
    req = workspace_path(t.requirements_path)
    if not req.is_file():
        raise ValueError(f"file not found: {t.requirements_path}")
    lines = [l.strip() for l in read_requirements(req).splitlines() if l.strip() and not l.startswith("#")]
    pinned = [l for l in lines if "==" in l]
    meta = {"file": rel(req), "source": LIVE, "notes": [f"not pinned, skipped: {l}" for l in lines if "==" not in l]}
    if not pinned:
        return [], meta
    try:
        report = _audit(pinned)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        cached = FIXTURES / f"pip_audit_{t.name}_cached.json"
        if not cached.is_file():
            raise RuntimeError(f"pip-audit failed: {e}")
        meta["source"] = CACHED
        meta["notes"].append(f"pip-audit failed: {e}")
        report = json.loads(cached.read_text(encoding="utf-8"))
    findings = [Finding(id=finding_id("sca", d["name"], d["version"], v["id"]), level="third_party", source_tool=meta["source"],
                        title=f"{d['name']} {d['version']}: {v['id']} ({', '.join(v.get('aliases', []))})", severity="high",
                        evidence=f"{meta['file']}; fix: {', '.join(v.get('fix_versions', [])) or 'none'}", risk_tags=["supply_chain"])
                for d in report.get("dependencies", []) for v in d.get("vulns", [])]
    return findings, meta
