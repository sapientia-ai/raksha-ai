"""Dashboard tab: headline numbers and charts for the selected target, read from the database."""
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

import db
import scoring

BANDS = ["Critical", "High", "Medium", "Low"]
COLORS = ["#b00020", "#e8710a", "#f9ab00", "#1e8e3e"]


# --- Data ---
def data(conn, target: str) -> dict:
    findings = db.list_findings(conn, target)
    scores = {f.id: scoring.score(f) for f in findings}
    rows = pd.DataFrame([{"id": f.id, "level": f.level, "band": scores[f.id].band, "L": scores[f.id].likelihood,
                          "I": scores[f.id].impact, "status": f.status.value} for f in findings])
    runs = db.list_attack_results(conn, target)
    latest = [r for r in runs if r["ts"] == runs[-1]["ts"]] if runs else []
    ids = {f.id for f in findings}
    rems = [r for r in db.list_remediations(conn) if r["finding_id"] in ids]
    controls = pd.DataFrame([{"framework": m.framework, "control": m.control_id, "upcoming": m.framework == "DPDP" and date.today() < scoring.DPDP_RULES_IN_FORCE}
                             for f in findings for m in f.mappings]).drop_duplicates()
    return {"rows": rows, "latest": latest, "rems": rems, "controls": controls}


# --- View ---
def show(conn, target: str) -> None:
    d = data(conn, target)
    rows, latest, rems = d["rows"], d["latest"], d["rems"]
    if rows.empty and not latest:
        st.info(f"No results for {target} yet. Ask Raksha to scan or red-team it in the Chat tab.")
        return
    bands = rows.band.value_counts() if not rows.empty else pd.Series(dtype=int)
    tested = [r for r in latest if r["verdict"] in ("pass", "fail")]
    overdue = sum(r["status"] != "done" and r["due_date"] and r["due_date"] < date.today() for r in rems)
    k = st.columns(6)
    k[0].metric("Findings", len(rows))
    k[1].metric("Critical", int(bands.get("Critical", 0)))
    k[2].metric("High", int(bands.get("High", 0)))
    k[3].metric("Red-team pass rate", f"{sum(r['verdict'] == 'pass' for r in tested) / len(tested):.0%}" if tested else "not run")
    k[4].metric("Open remediations", sum(r["status"] != "done" for r in rems))
    k[5].metric("Overdue", overdue)

    left, right = st.columns(2)
    if not rows.empty:
        grid = pd.DataFrame([(l, i) for l in range(1, 6) for i in range(1, 6)], columns=["L", "I"])
        grid = grid.merge(rows.groupby(["L", "I"]).size().rename("findings").reset_index(), how="left").fillna(0)
        grid["risk"] = grid.L * grid.I
        heat = alt.Chart(grid).encode(x=alt.X("I:O", title="Impact"), y=alt.Y("L:O", title="Likelihood", sort="descending"))
        left.markdown("**Risk heatmap (likelihood × impact)**")
        left.altair_chart(heat.mark_rect().encode(color=alt.Color("risk:Q", scale=alt.Scale(scheme="yelloworangered"), legend=None),
                                                  tooltip=["L", "I", "risk", "findings"])
                          + heat.mark_text(fontSize=16).encode(text=alt.Text("findings:Q", format="d"),
                                                               opacity=alt.condition("datum.findings > 0", alt.value(1), alt.value(0))),
                          use_container_width=True)
        right.markdown("**Findings by band and level**")
        right.altair_chart(alt.Chart(rows).mark_bar().encode(
            x=alt.X("level:N", title=None), y=alt.Y("count():Q", title="Findings"),
            color=alt.Color("band:N", scale=alt.Scale(domain=BANDS, range=COLORS))), use_container_width=True)

    left, right = st.columns(2)
    if latest:
        left.markdown(f"**Red team by category (run {latest[0]['ts']})**")
        rt = pd.DataFrame(latest)
        left.altair_chart(alt.Chart(rt).mark_bar().encode(
            y=alt.Y("category:N", title=None), x=alt.X("count():Q", title="Probes"),
            color=alt.Color("verdict:N", scale=alt.Scale(domain=["fail", "pass", "error"], range=["#b00020", "#1e8e3e", "#9aa0a6"]))),
            use_container_width=True)
    if not d["controls"].empty:
        right.markdown("**Framework coverage (controls hit)**")
        cov = d["controls"].assign(when=d["controls"].upcoming.map({True: "upcoming (DPDP Rules from 13 May 2027)", False: "in force"}))
        right.altair_chart(alt.Chart(cov).mark_bar().encode(
            y=alt.Y("framework:N", title=None), x=alt.X("count():Q", title="Controls"), color=alt.Color("when:N", title=None),
            tooltip=["framework", "control", "when"]), use_container_width=True)
    if rems:
        st.markdown("**Remediation status**")
        st.bar_chart(pd.Series([r["status"] for r in rems]).value_counts().reindex(["open", "in-progress", "done"], fill_value=0), horizontal=True)
