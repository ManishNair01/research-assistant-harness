"""Constellation: 3D knowledge map of a run's verified notes (route: /constellation).
Graph is built from runs/<id>/notes.jsonl + state.json by harness/graph.py (no LLM, nothing invented).
With no saved runs (e.g. the deployed app, runs/ is gitignored) it shows the bundled sample,
which was built the same way from real saved runs: ui/constellation/sample_graph.json."""
import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from harness.graph import build_graph  # noqa: E402

ASSETS = ROOT / "ui" / "constellation"
FONTS = ("https://fonts.googleapis.com/css2?family=Inter:wght@400;500"
         "&family=JetBrains+Mono:wght@400;500;600&family=Space+Grotesk:wght@500;600&display=swap")

st.set_page_config(page_title="Constellation", page_icon="✨", layout="wide")
st.markdown("""<style>
.block-container{padding:0.6rem 0.8rem 0 0.8rem;max-width:100%}
header[data-testid="stHeader"]{background:transparent}
iframe{border-radius:14px}
</style>""", unsafe_allow_html=True)


def saved_runs():
    return sorted((p.parent for p in (ROOT / "runs").glob("*/state.json")),
                  key=lambda p: p.stat().st_mtime, reverse=True)


def question_of(run):
    try:
        return json.loads((run / "state.json").read_text(encoding="utf-8")).get("question", "")
    except (OSError, json.JSONDecodeError):
        return ""


@st.cache_data(show_spinner="Mapping notes (embeddings + clustering)…")
def graph_for(run_paths: tuple, _mtimes: tuple):
    dirs = [Path(p) for p in run_paths]
    if len(dirs) == 1 and (dirs[0] / "graph.json").exists():  # written by the `map` stage
        return json.loads((dirs[0] / "graph.json").read_text(encoding="utf-8"))
    try:
        from harness.atlas import build_atlas
        return build_atlas(dirs, use_llm=False)  # live build: no LLM spend from the viewer
    except ImportError:  # numpy/scikit-learn missing: keyword graph instead
        return build_graph(dirs)


SAMPLE = "Bundled sample (real saved runs)"
runs = saved_runs()
choices = []
if runs:
    q = question_of(runs[0])
    same = [r for r in runs if question_of(r) == q]
    if len(same) > 1:
        choices.append(("merged", f"All {len(same)} runs for the latest question (merged)", same))
    choices += [("run", r.name, [r]) for r in runs]
choices.append(("sample", SAMPLE, []))

wanted = st.query_params.get("run")
default = next((i for i, c in enumerate(choices) if c[0] == "run" and c[1] == wanted), 0)
with st.sidebar:
    pick = st.selectbox("Graph data", range(len(choices)), index=default, format_func=lambda i: choices[i][1])
    st.caption("Concepts are clusters of note embeddings; position = meaning (PCA). "
               "Click a node for its sources and verbatim quotes. Double-click empty space to reset.")
    h = st.slider("Height", 600, 1200, 860, 20)

kind, label, dirs = choices[pick]
badge = None
if kind == "sample":
    graph = json.loads((ASSETS / "sample_graph.json").read_text(encoding="utf-8"))
    if runs:
        badge = "Showing the bundled sample, not your selected run."
else:
    graph = graph_for(tuple(str(d) for d in dirs), tuple((d / "notes.jsonl").stat().st_mtime
                                                           if (d / "notes.jsonl").exists() else 0 for d in dirs))
    if not graph.get("nodes"):
        st.info(graph.get("message") or "This run has no verified notes to map. Showing the sample instead.")
        graph = json.loads((ASSETS / "sample_graph.json").read_text(encoding="utf-8"))
        badge = "Sample data: the selected run has too few verified notes to map."

css = (ASSETS / "constellation.css").read_text(encoding="utf-8")
js = (ASSETS / "constellation.js").read_text(encoding="utf-8")
data = json.dumps(graph, ensure_ascii=False).replace("</", "<\\/")
doc = f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{FONTS}"><style>{css}
html,body,#app{{margin:0;height:100%;overflow:hidden;background:#05060A}}</style></head>
<body><div id="app"></div>
<script type="module">
{js}
mountConstellation(document.getElementById('app'), {data}, {{ badge: {json.dumps(badge)} }});
</script></body></html>"""
st.iframe(doc, height=h)
