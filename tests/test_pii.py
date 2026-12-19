"""Personal data in files: detection, masking, Verhoeff check, readers and no raw values stored."""
import json
import sqlite3
import zipfile

import pytest

import config
import db
import tools_server as tools
from scanners import pii

EMAIL, PHONE, AADHAAR = "ravi.kumar@acme.co.in", "+91 98765 43210", "2341 2341 2346"


@pytest.fixture
def app(tmp_path, monkeypatch, add_targets):
    folder = tmp_path / "ws" / "agentx"
    folder.mkdir(parents=True)
    monkeypatch.setattr(config, "WORKSPACE", tmp_path / "ws")
    add_targets({"name": "agentx", "code_path": "agentx", "data_paths": ["agentx", "missing"]})
    return folder


# --- Detection ---
def test_verhoeff():
    assert pii.verhoeff(AADHAAR) and not pii.verhoeff("2341 2341 2347")


def test_detects_each_kind_and_skips_lookalikes():
    assert set(pii.detect(f"{EMAIL}; {PHONE}; {AADHAAR}")) == set(pii.PATTERNS)
    assert pii.detect("a@example.com b@shop.test 2341 2341 2347 id-9876543210 19876543210 98765.43210 v1@2.0 total_duration_ns: 9876543200") == {}
    assert pii.detect('{"phone_number": "9876543210"}') == {"phone numbers": ["9876543210"]}


def test_mask_hides_values():
    assert pii.mask("email addresses", EMAIL) == "r***@a***.in"
    assert pii.mask("phone numbers", "9876543210") == "********10"


def test_severity_by_type_and_amount():
    assert [pii._severity(k, n) for k, n in (("Aadhaar-like numbers", 1), ("email addresses", 10), ("phone numbers", 9))] == ["high", "medium", "low"]


# --- Scan ---
def test_text_word_and_database_are_read_and_raw_values_never_stored(app):
    (app / "a.jsonl").write_text(json.dumps({"text": f"{EMAIL} {PHONE}"}), encoding="utf-8")
    with zipfile.ZipFile(app / "b.docx", "w") as z:
        z.writestr("word/document.xml", "<w:p><w:t>ravi.kumar</w:t><w:t>@acme.co.in</w:t></w:p>")
    conn = sqlite3.connect(app / "c.db")
    conn.execute("CREATE TABLE people (id INTEGER, uid TEXT)")
    conn.execute("INSERT INTO people VALUES (1, ?)", (AADHAAR,))
    conn.commit()
    conn.close()
    (app / "bad.docx").write_text("not a zip")
    (app / ".venv").mkdir()
    (app / ".venv" / "x.txt").write_text(EMAIL)
    out = tools.scan_code("agentx")
    found = [f for f in out["findings"] if f["title"].startswith("Personal data in a file")]
    assert len(found) == 4 and out["data_files_scanned"] == 4 and "bad.docx" in out["data_notes"][0]
    assert {f["band"] for f in found} == {"Low", "High"}
    assert all({"DPDP-S8-5", "DPDP-S8-7", "LLM02:2025"} == set(f["controls"]) for f in found)
    stored = json.dumps(out) + "".join(r[0] for r in db.connect().execute("SELECT data FROM findings"))
    assert not any(raw in stored for raw in (EMAIL, "ravi", "98765", "43210", "2341"))


def test_outside_workspace_rejected(add_targets):
    add_targets({"name": "agentx", "data_paths": ["../../elsewhere"]})
    with pytest.raises(ValueError):
        tools.scan_code("agentx")
