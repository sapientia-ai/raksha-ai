"""Personal data in files: emails, Indian phone numbers and Aadhaar-like numbers in data files, Word files and SQLite databases."""
import re
import sqlite3
import zipfile
from pathlib import Path

from scanners import finding_id, rel
from schemas import Finding, Target, workspace_path

TEXT = {".json", ".jsonl", ".csv", ".txt", ".md", ".yaml", ".yml", ".xml", ".html"}
DATABASE = {".db", ".sqlite", ".sqlite3"}
SKIP_DIRS = {".venv", "venv", "__pycache__", ".git", "node_modules"}
MAX_BYTES = 50 * 1024 * 1024
MAX_ROWS = 5000
SOURCE = "raksha-privacy"
PATTERNS = {
    "email addresses": re.compile(r"(?<![\w.+-])[A-Za-z0-9][\w.+-]{0,63}@(?:[A-Za-z0-9-]{1,63}\.){1,5}[A-Za-z]{2,24}\b"),
    "phone numbers": re.compile(r"(?:\+91[\s-]?|(?:phone|mobile|whatsapp|contact)[\w ]{0,12}\W{1,6})[6-9]\d{4}[\s-]?\d{5}(?![\w/-]|\.\d)", re.I),
    "Aadhaar-like numbers": re.compile(r"(?<![\w.+/-])[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?![\w/-]|\.\d)"),
}
RESERVED = re.compile(r"@(?:.+\.)?(?:example\.(?:com|org|net)|example|test|invalid|localhost)$", re.I)
D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
     [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1], [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
     [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
     [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1], [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


# --- Checks ---
def verhoeff(number: str) -> bool:
    c = 0
    for i, n in enumerate(reversed(re.sub(r"\D", "", number))):
        c = D[c][P[i % 8][int(n)]]
    return c == 0


def mask(kind: str, value: str) -> str:
    if kind == "email addresses":
        user, domain = value.split("@")
        return f"{user[0]}***@{domain[0]}***.{domain.rsplit('.', 1)[1]}"
    return "*" * 8 + re.sub(r"\D", "", value)[-2:]


def detect(text: str) -> dict[str, list[str]]:
    hits = {kind: [m.group() for m in pattern.finditer(text)] for kind, pattern in PATTERNS.items()}
    hits["email addresses"] = [v.lower() for v in hits["email addresses"] if not RESERVED.search(v)]
    hits["phone numbers"] = [re.sub(r"\D", "", v)[-10:] for v in hits["phone numbers"]]
    hits["Aadhaar-like numbers"] = [re.sub(r"\D", "", v) for v in hits["Aadhaar-like numbers"] if verhoeff(v)]
    return {k: v for k, v in hits.items() if v}


# --- Readers ---
def _database(path: Path) -> str:
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        rows = [r for t in tables for r in conn.execute('SELECT * FROM "{}" LIMIT ?'.format(t.replace('"', '""')), (MAX_ROWS,))]  # nosec B608
    finally:
        conn.close()
    return "\n".join(v for r in rows for v in r if isinstance(v, str))


def _word(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        info = z.getinfo("word/document.xml")
        if info.file_size > MAX_BYTES:
            raise ValueError("document too large")
        xml = z.read(info).decode("utf-8", errors="ignore")
    return re.sub(r"<[^>]+>", "", re.sub(r"</w:p>|<w:tab/>|<w:br/>", "\n", xml))


def read(path: Path) -> str:
    if path.suffix.lower() in DATABASE:
        return _database(path)
    return _word(path) if path.suffix.lower() == ".docx" else path.read_text(encoding="utf-8", errors="ignore")


# --- Scan ---
def _severity(kind: str, different: int) -> str:
    return "high" if kind.startswith("Aadhaar") else "medium" if different >= 10 else "low"


def scan(t: Target) -> tuple[list[Finding], dict]:
    roots = [p for p in map(workspace_path, t.data_paths or [t.code_path]) if p.is_dir()]
    files = [p for root in roots for p in root.rglob("*")
             if p.suffix.lower() in TEXT | DATABASE | {".docx"} and p.is_file() and not SKIP_DIRS & set(p.relative_to(root).parts)]
    findings, skipped = [], []
    for p in files:
        try:
            if p.stat().st_size > MAX_BYTES:
                raise ValueError("over 50 MB")
            hits = detect(read(p))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, sqlite3.Error) as e:
            skipped.append(f"{rel(p)} ({type(e).__name__})")
            continue
        for kind, values in hits.items():
            unique = sorted(set(values))
            findings.append(Finding(
                id=finding_id("privacy", rel(p), kind), level="code", source_tool=SOURCE, severity=_severity(kind, len(unique)),
                title=f"Personal data in a file: {kind}", risk_tags=["personal_data", "security_safeguards", "data_retention"],
                evidence=f"{rel(p)}: {len(values)} found, {len(unique)} different, e.g. {', '.join(mask(kind, v) for v in unique[:2])}"))
    return findings, {"data_files_scanned": len(files), "data_notes": [f"not read: {s}" for s in skipped]}
