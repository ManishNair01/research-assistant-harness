"""Streamlit viewer for saved runs: py -m streamlit run app.py
Reads runs/<id>/state.json + notes.jsonl (written by main.py). Styling/animation patterns are
adapted from MedEvolv Mentor (see ui/). Shows only what a run actually contains."""
import json
from pathlib import Path

import streamlit as st
import html as _html

from harness.recommend import CITE
from ui import theme, widgets

esc = _html.escape


def show(doc, height):
    st.iframe(doc, height=height)


ORDER = ["scope", "plan", "gather", "synthesize", "verify", "map", "panel", "recommend"]

st.set_page_config(page_title="Research harness", page_icon="🔬", layout="wide")
st.markdown(f"<style>{theme.PAGE_CSS}</style>", unsafe_allow_html=True)


def list_runs():
    return sorted((p.parent for p in Path("runs").glob("*/state.json")), reverse=True)


def load(run_dir):
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    np = run_dir / "notes.jsonl"
    notes = [json.loads(l) for l in np.read_text(encoding="utf-8").splitlines() if l] if np.exists() else []
    return state, notes


runs = list_runs()
st.title("Research harness")
st.caption("scope -> plan -> gather -> synthesize -> verify -> panel -> recommend")
if not runs:
    st.info("No runs yet. Run `py main.py \"<question>\" papers` first, then reload.")
    st.stop()

with st.sidebar:
    choice = st.selectbox("Saved run", runs, format_func=lambda p: p.name)
state, notes = load(choice)
ids = [n["id"] for n in notes]
final = state.get("final") or state.get("draft") or ""
stats = state.get("trust") if isinstance(state.get("trust"), dict) else None
rec = state.get("recommendation") if isinstance(state.get("recommendation"), dict) else None

st.subheader(state["question"])
st.caption(f"mode: {state['mode']} · {len(notes)} saved notes · stages done: {len(state['done'])}/{len(ORDER)}")

tabs = st.tabs(["Run", "Evidence", "Report", "Panel", "Decision"])

with tabs[0]:
    c1, c2 = st.columns([1, 1])
    with c1:
        detail = {"gather": f"{len(notes)} grounded notes saved",
                  "plan": f"{len(state.get('queries', []))} search queries",
                  "scope": f"{len(state.get('subquestions', []))} sub-questions"}
        if stats:
            detail["verify"] = stats["trust"]
        show(widgets.timeline(ORDER, set(state["done"]), detail=detail), height=470)
    with c2:
        if stats:
            show(widgets.trust_meter(stats), height=150)
        else:
            st.caption("No verification stats in this run (it predates the verify stage output).")
        for a in state.get("approvals", []):
            st.markdown(f"- **{a['stage']}**: {a['decision']}")

with tabs[1]:
    if not notes:
        st.warning("No notes were saved. The agent abstains rather than inventing evidence.")
    else:
        cited = set(CITE.findall(final))
        st.caption("Each paper is a large node; its notes hang off it. Ringed notes are cited in the report. "
                   "Drag nodes, hover for the claim.")
        show(widgets.evidence_graph(notes, cited), height=400)
        for n in notes:
            st.markdown(
                f'<div class="note-card"><span class="cite-chip">{n["id"].split("-")[1]}</span> '
                f'<b>{esc(n["claim"])}</b><br><q>{esc(n["quote"])}</q><br>'
                f'<a href="{esc(n["source_url"])}">{esc(n["source_title"])}</a> · {esc(n["confidence"])} confidence</div>',
                unsafe_allow_html=True)

with tabs[2]:
    if stats:
        show(widgets.trust_meter(stats), height=150)
    st.markdown(widgets.cite_chips(final, ids), unsafe_allow_html=True)
    if state.get("sources"):  # built in verify by harness/report.py (older runs: inside final)
        st.markdown(state["sources"])
    if (choice / "report.md").exists():
        st.download_button("Download report.md", (choice / "report.md").read_bytes(), "report.md")

with tabs[3]:
    if state.get("critiques") and state.get("directions"):
        win = rec["direction"]["id"] if rec and "direction" in rec else None
        show(widgets.score_heatmap(state["directions"], state["critiques"],
                                              state["totals"], win), height=80 + 62 * len(state["directions"]))
        for c in state["critiques"]:
            with st.expander(c["persona"]):
                for r in c["reviews"]:
                    st.markdown(f"**Direction {r['direction']} — {r['score']}/5**  \n"
                                f"Objection: {r['objection']}  \nStrength: {r['strength']}")
        for f in state.get("failed_personas", []):
            st.warning(f"{f['persona']} failed: {f['error']}")
    else:
        st.info("This run has no panel output.")

with tabs[4]:
    if rec and rec.get("status") in ("ok", "partial"):
        st.markdown(f"### {rec['direction']['title']}")
        st.caption(f"panel score {rec['total']}/{rec.get('max_total', '?')}")
        st.write(rec["direction"]["rationale"])
        for title, key in (("Why", "reasons"), ("Objections addressed", "objections_overcome"),
                           ("What to do next", "next_steps"), ("Caveats", "caveats")):
            if rec.get(key):
                st.markdown(f"**{title}**")
                st.markdown("\n".join(f"- {widgets.cite_chips(x, ids)}" for x in rec[key]),
                            unsafe_allow_html=True)
        if rec.get("message"):
            st.warning(rec["message"])
    else:
        st.info((rec or {}).get("message", "This run has no recommendation."))
