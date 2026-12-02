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
    # Newest first by last checkpoint, so the default is the latest run whatever its name.
    files = sorted(Path("runs").glob("*/state.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    return [f.parent for f in files]


def load(run_dir):
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    np = run_dir / "notes.jsonl"
    notes = [json.loads(l) for l in np.read_text(encoding="utf-8").splitlines() if l] if np.exists() else []
    return state, notes


runs = list_runs()
st.markdown('<div class="q-meta">Research harness · cited answers, verified before you read them</div>',
            unsafe_allow_html=True)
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

run_key = choice.name
n_done = len(set(state["done"]) & set(ORDER))
st.markdown(widgets.headline(state["question"],
                             f'Mode <span class="num">{esc(state["mode"])}</span>, '
                             f'<span class="num">{n_done}/{len(ORDER)}</span> stages complete'),
            unsafe_allow_html=True)
rejected = state.get("quotes_rejected", 0)
rejected = len(rejected) if isinstance(rejected, list) else int(rejected or 0)
meter = state.get("meter") if isinstance(state.get("meter"), dict) else {}
contra = (meter.get("counts") or {}).get("contradicts")
counter_items = [("Notes found", len(notes), ""),
                 ("Quotes rejected", rejected, "warn" if rejected else "quiet")]
if contra is not None:
    counter_items.append(("Contradicting notes", int(contra), "warn" if contra else "quiet"))
counter_items.append(("Trust score, % verified",
                      round(100 * stats.get("supported", 0) / max(stats.get("total", 0), 1)) if stats else "n/a",
                      "" if stats else "quiet"))
st.markdown(widgets.counters(counter_items), unsafe_allow_html=True)

tabs = st.tabs(["Run", "Evidence", "Report", "Panel", "Decision"])

with tabs[0]:
    c1, c2 = st.columns([1, 1])
    with c1:
        detail = {"gather": f"{len(notes)} grounded notes saved",
                  "plan": f"{len(state.get('queries', []))} search queries",
                  "scope": f"{len(state.get('subquestions', []))} sub-questions"}
        if stats:
            detail["verify"] = stats["trust"]
        show(widgets.timeline(ORDER, set(state["done"]), detail=detail, key=run_key), height=470)
    with c2:
        if stats:
            show(widgets.trust_meter(stats, key=run_key + ":run"), height=150)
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
        stances = meter.get("stances") or {}
        for n in notes:
            stance = (stances.get(n["id"]) or {}).get("stance", "")
            tag = f'<span class="tag">{esc(stance)}</span>' if stance else ""
            st.markdown(
                f'<div class="note-card spot {esc(stance)}"><span class="cite-chip">{n["id"].split("-")[1]}</span> '
                f'<b>{esc(n["claim"])}</b>{tag}<q>{esc(n["quote"])}</q>'
                f'<div class="src"><a href="{esc(n["source_url"])}">{esc(n["source_title"])}</a> · '
                f'{esc(n["confidence"])} confidence</div></div>',
                unsafe_allow_html=True)

with tabs[2]:
    if stats:
        show(widgets.trust_meter(stats, key=run_key + ":report"), height=150)
    st.markdown(widgets.cite_chips(final, ids), unsafe_allow_html=True)
    if state.get("sources"):  # built in verify by harness/report.py (older runs: inside final)
        st.markdown(state["sources"])
    if (choice / "report.md").exists():
        st.download_button("Download report.md", (choice / "report.md").read_bytes(), "report.md")

with tabs[3]:
    if state.get("critiques") and state.get("directions"):
        win = rec["direction"]["id"] if rec and "direction" in rec else None
        show(widgets.score_heatmap(state["directions"], state["critiques"],
                                              state["totals"], win), height=150 + 52 * len(state["directions"]))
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
        parts = [f'<div class="score">Panel score {esc(str(rec["total"]))}/{esc(str(rec.get("max_total", "?")))}</div>',
                 f'<h3>{esc(rec["direction"]["title"])}</h3>',
                 f'<p>{widgets.cite_chips(rec["direction"].get("rationale", ""), ids)}</p>']
        for title, key in (("Why", "reasons"), ("Objections addressed", "objections_overcome"),
                           ("What to do next", "next_steps"), ("Caveats", "caveats")):
            if rec.get(key):
                items = "".join(f"<li>{widgets.cite_chips(x, ids)}</li>" for x in rec[key])
                cls = ' class="caveat"' if key == "caveats" else ""
                parts.append(f"<h4>{title}</h4><ul{cls}>{items}</ul>")
        st.markdown(f'<div class="star spot"><div class="in">{"".join(parts)}</div></div>',
                    unsafe_allow_html=True)
        if rec.get("message"):
            st.warning(rec["message"])
    else:
        st.info((rec or {}).get("message", "This run has no recommendation."))
