"""Metadata-only local audit. No prompts, case descriptions or approval hashes."""
import json
from pathlib import Path
from threading import Lock
from datetime import datetime, timezone
LOCK=Lock()
def audit(state,event,outcome):
    record=dict(timestamp=datetime.now(timezone.utc).isoformat(),request_id=state['request_id'],event=event,outcome=outcome,tool=state.get('selected_tool'),error_code=state.get('error_code'))
    path=Path(__file__).resolve().parents[1]/'data'/'evaluation'/'agent_audit.jsonl'
    with LOCK:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('a',encoding='utf-8') as f: f.write(json.dumps(record)+'\n')
