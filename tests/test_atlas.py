"""Offline test for the Constellation atlas (TF-IDF embedder, no LLM). Run: py -m tests.test_atlas"""
import json
import os
import tempfile
from pathlib import Path

os.environ["ATLAS_EMBED"] = "tfidf"  # offline + fast; same code path after embedding
from harness.atlas import build_atlas  # noqa: E402

TOPICS = {
    "credit": ["credit scoring default prediction gradient boosting", "credit default risk scoring model"],
    "volatility": ["volatility forecasting hedging options", "volatility hedging derivatives pricing"],
    "fraud": ["fraud detection transactions anomaly", "transaction fraud anomaly detection graph"],
}


def notes(author_a="Alice Smith", author_b="Rahul Verma"):
    out, i = [], 0
    for t, texts in TOPICS.items():
        for j, txt in enumerate(texts):
            for k in range(2):
                i += 1
                who = author_a if (i % 2) else author_b
                out.append({"id": f"note-{i}", "claim": f"{txt} finding {k}",
                            "quote": f"We show {txt} works (variant {k}).",
                            "source_url": f"https://x.org/{t}/{j}",
                            "source_title": f"{t.title()} paper {j} by {who}",  # identity lives only here
                            "confidence": "high"})
    return out


def run_dir(root, name, ns, state_extra=None):
    d = Path(root) / name
    d.mkdir()
    state = {"question": "How is ML used in finance?", "mode": "papers", **(state_extra or {})}
    (d / "state.json").write_text(json.dumps(state), encoding="utf-8")
    (d / "notes.jsonl").write_text("\n".join(json.dumps(n) for n in ns), encoding="utf-8")
    return d


def main():
    with tempfile.TemporaryDirectory() as tmp:
        ns = notes()
        g = build_atlas(run_dir(tmp, "a", ns), use_llm=False)
        assert g["status"] == "ok", g
        by = {n["id"]: n for n in g["nodes"]}
        kinds = {t: [n for n in g["nodes"] if n["type"] == t] for t in ("note", "source", "concept")}
        assert len(kinds["note"]) == 12 and len(kinds["source"]) == 6, g["stats"]
        assert 3 <= len(kinds["concept"]) <= 10, len(kinds["concept"])
        # every point is real: note quotes are saved quotes, every node has coordinates
        assert {n["quote"] for n in kinds["note"]} == {n["quote"] for n in ns}
        assert all(all(isinstance(n[a], float) for a in "xyz") for n in g["nodes"])
        # explainable links
        for l in g["links"]:
            assert l["source"] in by and l["target"] in by, l
            if l["type"] in ("similar", "related"):
                assert l.get("reason"), l
        sim = [l for l in g["links"] if l["type"] == "similar"]
        assert sim and all(l["weight"] >= 0.55 for l in sim)
        # clusters are pure: no concept mixes notes from different topics
        topics_in = {}
        for n in kinds["note"]:
            topic = next(t for t, texts in TOPICS.items() if any(x in n["label"] for x in texts))
            topics_in.setdefault(n["cluster"], set()).add(topic)
        assert all(len(v) == 1 for v in topics_in.values()), topics_in

        # bias: swapping author names (which are never embedded) leaves clusters + positions unchanged
        g2 = build_atlas(run_dir(tmp, "b", notes("Rahul Verma", "Alice Smith")), use_llm=False)
        key = lambda gr: sorted((n["quote"], n["cluster"], n["x"], n["y"], n["z"]) for n in gr["nodes"] if n["type"] == "note")
        assert key(g) == key(g2), "author names changed the map"
        # deterministic
        assert key(g) == key(build_atlas(Path(tmp) / "a", use_llm=False))

        # verifier-unsupported notes are excluded
        st = {"verdicts": [{"sentence": "s", "cited": ["note-1"], "verdict": "unsupported"}]}
        g3 = build_atlas(run_dir(tmp, "c", ns, st), use_llm=False)
        assert g3["stats"]["notes"] == 11 and g3["stats"]["excluded_unsupported"] == 1

        # too few notes: no map, no padding
        g4 = build_atlas(run_dir(tmp, "d", ns[:3]), use_llm=False)
        assert g4["status"] == "too_few" and g4["nodes"] == [] and g4["links"] == []
    print("test_atlas: all checks passed")


if __name__ == "__main__":
    main()
