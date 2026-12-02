"""Offline test: Constellation graph contains only real data. Run: py -m tests.test_graph"""
import json
import tempfile
from pathlib import Path

from harness.graph import build_graph

NOTES = [
    {"id": "note-1", "claim": "Credit scoring with gradient boosting beats logistic regression.",
     "quote": "Gradient boosting improved credit scoring AUC.", "source_url": "https://a.org/1",
     "source_title": "Credit Scoring with Gradient Boosting", "confidence": "high"},
    {"id": "note-2", "claim": "Explainability matters for credit scoring adoption.",
     "quote": "Explainability remains a barrier for credit scoring.", "source_url": "https://b.org/2",
     "source_title": "Explainability in Credit Risk", "confidence": "medium"},
    {"id": "note-3", "claim": "Gradient boosting needs explainability tooling.",
     "quote": "Gradient boosting models require explainability tools.", "source_url": "https://b.org/2",
     "source_title": "Explainability in Credit Risk", "confidence": "medium"},
]
STATE = {"question": "How is ML used in credit risk?", "mode": "papers",
         "verdicts": [{"sentence": "s", "cited": ["note-1"], "verdict": "supported"}],
         "meter": {"stances": {"note-1": {"stance": "supports"}, "note-2": {"stance": "contradicts"},
                               "note-3": {"stance": "contradicts"}}}}


def main():
    with tempfile.TemporaryDirectory() as d:
        run = Path(d) / "r1"
        run.mkdir()
        (run / "state.json").write_text(json.dumps(STATE), encoding="utf-8")
        (run / "notes.jsonl").write_text("\n".join(json.dumps(n) for n in NOTES), encoding="utf-8")
        g = build_graph(run)

    by = {n["id"]: n for n in g["nodes"]}
    notes = [n for n in g["nodes"] if n["type"] == "note"]
    sources = [n for n in g["nodes"] if n["type"] == "source"]
    concepts = [n for n in g["nodes"] if n["type"] == "concept"]
    assert g["stats"] == {"notes": 3, "concepts": len(concepts), "sources": 2}, g["stats"]
    # every note node is a saved note, quote verbatim
    assert sorted(n["quote"] for n in notes) == sorted(n["quote"] for n in NOTES)
    assert {s["url"] for s in sources} == {"https://a.org/1", "https://b.org/2"}
    # every concept literally occurs in text from >= 2 sources
    text = {n["source_url"]: "" for n in NOTES}
    for n in NOTES:
        text[n["source_url"]] += " " + " ".join([n["claim"], n["quote"], n["source_title"]]).lower()
    for c in concepts:
        words = c["label"].lower().split()
        hits = sum(all(w.rstrip("s") in t for w in words) for t in text.values())
        assert hits >= 2, (c["label"], hits)
    labels = {c["label"].lower() for c in concepts}
    assert "credit scoring" in labels and "gradient boosting" in labels, labels
    # every link endpoint exists
    for l in g["links"]:
        assert l["source"] in by and l["target"] in by, l
    # verdict + stance carried from state, never guessed
    v = {n["quote"]: n["verdict"] for n in notes}
    assert v[NOTES[0]["quote"]] == "supported" and v[NOTES[1]["quote"]] == "not cited"
    st = {s["url"]: s["stance"] for s in sources}
    assert st == {"https://a.org/1": "supports", "https://b.org/2": "contradicts"}, st
    print("test_graph: all checks passed")


if __name__ == "__main__":
    main()
