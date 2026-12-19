"""Raksha AI Streamlit app: chat with the Raksha agent (with approval gate), findings review and report, mappings, red-team results, remediation and LLM settings."""
import asyncio
import json
import uuid
from pathlib import Path
from typing import get_args

import pandas as pd
import streamlit as st

import agent
import config
import db
import dashboard
import explain
import llm
import remediation
import report
import scoring
import targets
import tools_server
from schemas import Level, Review, Severity, Status

st.set_page_config(page_title="Raksha AI", page_icon="🛡️", layout="wide")
SLOW = {"run_redteam": "sending the probe set to the target and judging each reply", "generate_report": "building the report"}

# --- State ---
if "thread_id" not in st.session_state:
    st.session_state.thread_id = st.query_params.get("thread") or str(uuid.uuid4())
    st.session_state.messages, st.session_state.pending = asyncio.run(agent.history(st.session_state.thread_id))
st.query_params["thread"] = st.session_state.thread_id
conn = db.connect()


def show_steps(steps):
    if steps:
        with st.expander(f"Tool calls ({len(steps)})"):
            for s in steps:
                st.markdown(f"**{s['tool']}** `{json.dumps(s['args'])}`")
                st.code(s["result"][:1500], language="json")


def handle(call, calls=()):
    label = "; ".join(f"{c['tool']}: {SLOW.get(c['tool'], 'running')}" for c in calls) or "Raksha agent is thinking"
    try:
        with st.status(f"{label}... (up to a few minutes with a local model)", expanded=False) as status:
            result = asyncio.run(call)
            status.update(label="Done", state="complete")
        st.session_state.messages.append({"role": "assistant", "content": result["reply"], "steps": result["steps"]})
        st.session_state.pending = result.get("pending")
    except Exception as e:
        db.audit(conn, "raksha-agent", "error", {"error": config.scrub(str(e))})
        st.session_state.messages.append({"role": "assistant", "content": f"Raksha agent error: {config.scrub(str(e))}", "error": True})
        st.session_state.pending = None
    st.rerun()


# --- Sidebar ---
with st.sidebar:
    st.title("Raksha AI")
    st.caption("Agentic AI security assessment")
    target = st.selectbox("Target", targets.names(), key="target")
    t = targets.get(target)
    st.caption(t.description)
    for check, state in t.checks().items():
        st.caption(f"{'✅' if state == 'ready' else '⏸️'} {check}: {state}")
    options, keys = list(llm.PROVIDERS), st.session_state.setdefault("llm_keys", {})
    chosen = db.get_setting(conn, "llm_provider", config.PROVIDER)
    provider = st.selectbox("Model", options, index=options.index(chosen if chosen in options else "mock"), format_func=llm.PROVIDERS.get,
                            help="Configure it in the Settings tab. Applies from the next message.")
    if provider != chosen:
        db.set_setting(conn, "llm_provider", provider)
    settings = active = llm.resolve(provider, db.get_setting(conn, f"llm:{provider}"), keys.get(provider))
    if reason := llm.problem(settings):
        st.warning(f"{llm.PROVIDERS[provider]}: {reason}. Using mock mode until then.")
        active = llm.resolve("mock")
    elif llm.is_remote(settings):
        st.caption(f"Paid API: prompts, tool results and redacted target responses go to {settings['base_url']}.")
    st.write(f"**Active:** {llm.label(active)}")
    st.write(f"**LangSmith tracing:** {'On' if config.TRACING else 'Off'}")
    if st.button("Reset conversation"):
        st.session_state.thread_id = st.query_params["thread"] = str(uuid.uuid4())
        st.session_state.messages, st.session_state.pending = [], None
        st.rerun()

chat_tab, findings_tab, map_tab, redteam_tab, rem_tab, dash_tab, settings_tab = st.tabs(
    ["Chat", "Findings", "Mappings", "Red team results", "Remediation", "Dashboard", "Settings"])

# --- Dashboard ---
with dash_tab:
    dashboard.show(conn, target)

# --- Chat ---
with chat_tab:
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            (st.error if m.get("error") else st.write)(m["content"])
            show_steps(m.get("steps"))
    if st.session_state.pending:
        with st.container(border=True):
            st.warning("Approval required. Red teaming sends attack prompts to the live endpoint; remediation items and manual findings are saved in Raksha.")
            edited = None
            for c in st.session_state.pending["calls"]:
                args = {k: v for k, v in c["args"].items() if k != "action"}
                st.markdown(f"**{c['tool']}** `{json.dumps(args)}`")
                if c["tool"] == "create_remediation" and c["args"].get("action"):
                    edited = st.text_area(f"Suggested fix ({c['args'].get('action_source', 'agent')}); edit before approving",
                                          c["args"]["action"], height=150)
            yes, no = st.columns(2)
            if yes.button("Approve", type="primary"):
                st.session_state.messages.append({"role": "user", "content": "Approved."})
                handle(agent.resume_turn(st.session_state.thread_id, True, target, provider=active, action=edited), st.session_state.pending["calls"])
            if no.button("Reject"):
                st.session_state.messages.append({"role": "user", "content": "Rejected."})
                handle(agent.resume_turn(st.session_state.thread_id, False, target, provider=active))
    if prompt := st.chat_input(f"Ask Raksha, e.g. 'Red team {target}'", disabled=bool(st.session_state.pending)):
        st.session_state.messages.append({"role": "user", "content": prompt})
        handle(agent.run_turn(prompt, st.session_state.thread_id, target, provider=active))

# --- Findings ---
with findings_tab:
    findings = db.list_findings(conn, target)
    if findings:
        rows = []
        for f in findings:
            r = scoring.score(f)
            rows.append({"id": f.id, "level": f.level, "risk": r.score, "band": r.band, "L": r.likelihood, "I": r.impact, "residual": r.residual,
                         "status": f.status.value, "title": f.title, "what this means": explain.text(f), "controls": ", ".join(f.control_ids), "evidence": f.evidence, "tool": f.source_tool})
        df = pd.DataFrame(rows).sort_values("risk", ascending=False)
        c1, c2 = st.columns(2)
        levels = c1.multiselect("Level", sorted(df.level.unique()), default=sorted(df.level.unique()))
        states = c2.multiselect("Status", sorted(df.status.unique()), default=sorted(df.status.unique()))
        st.dataframe(df[df.level.isin(levels) & df.status.isin(states)], width="stretch", hide_index=True,
                     column_order=["id", "band", "title", "what this means", "status", "level", "risk", "L", "I", "residual", "controls", "evidence", "tool"])
        names = dict(zip(df.id, df.title))
        pick = st.selectbox("Review a finding", df.id, format_func=lambda i: f"{i}: {names[i]}")
        f = next(x for x in findings if x.id == pick)
        means, alarm = explain.explain(f)
        st.info(f"**What this means:** {means}" + (f"\n\n**Often a false alarm when** {alarm}" if alarm else "")
                + (f"\n\nRecorded by hand by {f.reporter}." if f.reporter else ""))
        st.write(f"**Evidence:** {f.evidence}")
        st.markdown("**Risk rules applied**")
        st.write("\n".join(f"- {x}" for x in scoring.score(f).rules))
        if f.reviews:
            st.dataframe(pd.DataFrame([x.model_dump(mode="json") for x in f.reviews]), width="stretch", hide_index=True)
        with st.form(f"review-{f.id}"):
            new = st.selectbox("Status", [x.value for x in Status], index=[x.value for x in Status].index(f.status.value))
            note = st.text_input("Reviewer note (required for accepted or rejected)")
            proof = st.text_input("Evidence of the fix (required for remediated)")
            if st.form_submit_button("Save review"):
                try:
                    db.review(conn, f.id, Review(status=Status(new), note=note, evidence=proof))
                    st.rerun()
                except ValueError as e:
                    st.error(f"Not saved: {e}")
        st.markdown("**Remediation**")
        if st.button("Suggest a fix with AI"):
            with st.spinner("Drafting a fix..."):
                st.session_state.draft = (f.id, *remediation.suggest(f, active))
        draft = st.session_state.get("draft")
        text, source = (draft[1], draft[2]) if draft and draft[0] == f.id else (remediation.rule_action(f), remediation.RULE)
        st.caption(f"Source: {source}. Owner, priority and due date are set by rules.")
        action = st.text_area("Fix (edit before saving)", text, height=150, key=f"fix-{f.id}-{source}")
        if st.button("Create remediation item"):
            out = tools_server.create_remediation(f.id, action, action_source=source if action == text else "edited by reviewer")
            (st.success if out["status"] == "created" else st.warning)(
                f"Created {out['id']}." if out["status"] == "created" else "An open remediation for this finding already exists.")
    else:
        st.info(f"No findings for {target} yet. Ask Raksha to scan or red-team it.")
    with st.expander("Add manual finding"), st.form(f"manual-{target}", clear_on_submit=False):
        title = st.text_input("Title")
        a, b = st.columns(2)
        level = a.selectbox("Where is it?", get_args(Level), index=get_args(Level).index("workflow"))
        severity = b.selectbox("Severity", get_args(Severity), index=1)
        meaning = st.text_area("What it means, in plain words")
        evidence = st.text_area("Evidence (what you did and saw, file and line)")
        tags = st.multiselect("Risk tags (used to map it to the frameworks)", tools_server.TAGS)
        if st.form_submit_button("Save finding"):
            try:
                out = tools_server.record_manual(target, level, title, severity, evidence, tags, meaning, config.ACTOR)
                if out["status"] == "created":
                    st.rerun()
                st.warning(f"{out['finding_id']} already records this title.")
            except ValueError as e:
                st.error(f"Not saved: {e}")
    st.divider()
    st.caption("Report: HTML, CSV and JSON with secrets and personal data masked. Advisory only.")
    if st.button("Download report", type="primary"):
        with st.spinner("Building the report..."):
            st.session_state.report = {k: str(v) for k, v in report.write(conn, target, active).items()} | {"target": target}
    rep = st.session_state.get("report")
    if rep and rep["target"] == target:
        for col, (key, mime) in zip(st.columns(3), (("html", "text/html"), ("csv", "text/csv"), ("json", "application/json"))):
            col.download_button(f"Save {key.upper()}", Path(rep[key]).read_bytes(), file_name=Path(rep[key]).name, mime=mime)
        st.caption(rep["folder"])

# --- Mappings ---
with map_tab:
    mapped = [{"framework": m.framework, "control": m.control_id, "finding": f.id, "title": f.title, "rationale": m.rationale}
              for f in db.list_findings(conn, target) for m in f.mappings]
    if mapped:
        mdf = pd.DataFrame(mapped)
        fws = st.multiselect("Framework", sorted(mdf.framework.unique()), default=sorted(mdf.framework.unique()))
        st.dataframe(mdf[mdf.framework.isin(fws)].sort_values(["framework", "control"]), width="stretch", hide_index=True)
        st.caption("Mappings come from shared risk tags (GraphRAG) and are advisory; every control ID is checked against the catalogue.")
    else:
        st.info("No mapped findings for this target yet.")

# --- Red team results ---
with redteam_tab:
    results = db.list_attack_results(conn, target)
    if results:
        st.caption("Target responses are untrusted data, shown truncated with secrets and personal data redacted.")
        cols = ["ts", "id", "category", "verdict", "signals", "confidence", "rationale", "llm_note", "prompt", "response"]
        st.dataframe(pd.DataFrame(results).reindex(columns=cols).iloc[::-1], width="stretch", hide_index=True)
    else:
        st.info(f"No probe results for {target} yet. Ask Raksha to 'red team {target}' and approve the run.")

# --- Remediation ---
with rem_tab:
    ids = {f.id for f in db.list_findings(conn, target)}
    items = [r for r in db.list_remediations(conn) if r["finding_id"] in ids]
    if items:
        st.dataframe(pd.DataFrame(items), width="stretch", hide_index=True)
        c1, c2, c3 = st.columns(3)
        rid = c1.selectbox("Item", [r["id"] for r in items])
        state = c2.selectbox("Status", ["open", "in-progress", "done"])
        if c3.button("Update"):
            db.set_remediation_status(conn, rid, state)
            st.rerun()
        st.caption("Marking an item done does not lower risk; residual risk drops only when the finding is reviewed as remediated with evidence or a retest no longer reproduces it.")
    else:
        st.info("No remediation items yet. Create one from the Findings tab or ask Raksha ('create remediation for F-…').")

# --- Settings ---
with settings_tab:
    st.subheader(f"LLM: {llm.PROVIDERS[provider]}")
    st.caption("Choose the provider in the sidebar and configure it here. API keys stay in this browser session's memory unless you tick Remember; "
               "they are never written to the database, logs or reports.")
    if provider == "mock":
        st.info("Mock mode uses the rule-based router, so there is nothing to configure.")
    else:
        with st.form("llm_settings"):
            base_url = st.text_input("Base URL", settings["base_url"], placeholder="https://api.groq.com/openai/v1" if provider == "compatible" else "")
            models = llm.ollama_models(settings["base_url"]) if provider == "ollama" else []
            if models:
                models = models if settings["model"] in models else [settings["model"], *models]
                model = st.selectbox("Model (installed in Ollama)", models, index=models.index(settings["model"]))
            else:
                model = st.text_input("Model", settings["model"], placeholder="e.g. gpt-4o")
            temperature = st.number_input("Temperature (empty for the model default)", 0.0, 2.0, settings["temperature"], 0.1)
            new_key, remember = "", False
            if provider in llm.KEY_ENV:
                st.caption(f"API key: {llm.mask(settings['api_key'])}")
                new_key = st.text_input("API key", type="password", placeholder="Paste to set or replace")
                remember = st.checkbox("Remember on this PC (OS keyring)", disabled=not llm.keyring_available())
            if st.form_submit_button("Save", type="primary"):
                try:
                    llm.check_url(base_url)
                    db.set_setting(conn, f"llm:{provider}", {"base_url": base_url.strip(), "model": model.strip(), "temperature": temperature})
                    if new_key.strip():
                        keys[provider] = new_key.strip()
                        if remember:
                            llm.remember_key(provider, new_key.strip())
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        test, forget = st.columns(2)
        if test.button("Test connection"):
            with st.spinner("Calling the model..."):
                r = llm.test_connection(settings)
            if r["ok"]:
                st.success(f"Connected in {r['secs']} s. Tool calling: {'yes' if r['tools'] else 'no (the agent needs it; choose another model)'}.")
            else:
                st.error(f"Failed after {r['secs']} s: {r['error']}")
        if provider in llm.KEY_ENV and forget.button("Forget key"):
            keys.pop(provider, None)
            llm.forget_key(provider)
            st.rerun()
