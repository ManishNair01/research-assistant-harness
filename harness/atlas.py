"""Atlas: ML map of a run's notes for the Constellation view. Stage `map` (after verify).

verified notes -> embed -> cosine kNN edges -> clusters (concepts) -> names -> PCA 3D -> graph.json

- Embeds ONLY note content (claim + quote). Never author names, affiliations or countries, so the
  map cannot cluster by identity (bias guardrail; see tests/test_atlas.py).
- Embedder: fastembed BAAI/bge-small-en-v1.5 (ONNX, CPU). Fallback: TF-IDF(1-2) -> SVD(64).
  Force the fallback with ATLAS_EMBED=tfidf.
- Notes excluded: those whose only verifier verdicts are `unsupported`. Every saved note already
  passed the verbatim-quote check in save_note.
- Under 4 notes: no map ("too_few"), never padded with fake points.
- Every edge carries a weight and a human-readable reason. random_state=0 everywhere.

CLI: py -m harness.atlas runs/<id> [more dirs] [-o out.json] [--no-llm]
"""
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from harness.graph import load_run, _verdicts

MIN_NOTES = 4
K, SIM_THR = 3, 0.55
REL_THR = 0.5
SCALE = 200
_MODEL = None


# ---------------- embedding ----------------
def embed(texts):
    global _MODEL
    if os.getenv("ATLAS_EMBED", "").lower() != "tfidf":
        try:
            from fastembed import TextEmbedding
            if _MODEL is None:
                _MODEL = TextEmbedding("BAAI/bge-small-en-v1.5")
            X = np.array(list(_MODEL.embed(texts)), dtype=float)
            return _norm(X), "bge-small-en-v1.5"
        except Exception as e:  # download blocked, no onnxruntime, ...
            print(f"  [map] fastembed unavailable ({type(e).__name__}); using TF-IDF fallback")
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
    tf = TfidfVectorizer(ngram_range=(1, 2), stop_words="english").fit_transform(texts)
    k = max(2, min(64, tf.shape[1] - 1, len(texts) - 1))
    X = TruncatedSVD(k, random_state=0).fit_transform(tf)
    return _norm(X), "tfidf-svd (fallback)"


def _norm(X):
    return X / np.linalg.norm(X, axis=1, keepdims=True).clip(1e-9)


# ---------------- terms (for reasons + keywords) ----------------
def _vectorizer():
    from sklearn.feature_extraction.text import TfidfVectorizer
    return TfidfVectorizer(ngram_range=(1, 2), stop_words="english", token_pattern=r"(?u)\b[A-Za-z][A-Za-z\-]+\b")


def note_terms(texts, top=25):
    v = _vectorizer()
    M = v.fit_transform(texts).toarray()
    vocab = v.get_feature_names_out()
    return [[vocab[j] for j in np.argsort(-row)[:top] if row[j] > 0] for row in M]


def ctfidf(texts, labels, top=5):
    """Class-based TF-IDF: per-cluster term frequency x log(1 + avg words per class / term freq)."""
    from sklearn.feature_extraction.text import CountVectorizer
    ks = sorted(set(labels))
    docs = [" ".join(t for t, l in zip(texts, labels) if l == k) for k in ks]
    cv = CountVectorizer(ngram_range=(1, 2), stop_words="english", token_pattern=r"(?u)\b[A-Za-z][A-Za-z\-]+\b")
    C = cv.fit_transform(docs).toarray().astype(float)
    tf = C / C.sum(axis=1, keepdims=True).clip(1)
    idf = np.log(1 + C.sum(axis=1).mean() / C.sum(axis=0).clip(1))
    W = tf * idf
    vocab = cv.get_feature_names_out()
    out = {}
    for i, k in enumerate(ks):
        words = []
        for j in np.argsort(-W[i]):
            w = vocab[j]
            if W[i, j] <= 0 or len(words) >= top:
                break
            if any(w in x.split() or x in w.split() or w[:6] == x[:6] for x in words):
                continue  # skip "rag" after "rag systems", "retrieved" after "retrieval"
            words.append(w)
        out[k] = words
    return out


# ---------------- graph pieces ----------------
def knn_edges(X, notes, terms, k=K, thr=SIM_THR):
    S = X @ X.T
    np.fill_diagonal(S, -1)
    pairs = {}
    for i in range(len(X)):
        for j in np.argsort(-S[i])[:k]:
            if S[i, j] >= thr:
                a, b = sorted((i, int(j)))
                pairs[(a, b)] = float(S[a, b])
    links = []
    for (a, b), w in sorted(pairs.items()):
        shared = [t for t in terms[a] if t in terms[b]][:3]
        cross = notes[a]["source_url"] != notes[b]["source_url"]
        links.append({"source": notes[a]["_nid"], "target": notes[b]["_nid"], "type": "similar",
                      "weight": round(w, 2), "cross_source": cross,
                      "reason": f"similarity {w:.2f}" + (f" · shared: {', '.join(shared)}" if shared else "")
                                + (" · different sources" if cross else " · same source")})
    return links


def cluster(X):
    from sklearn.cluster import AgglomerativeClustering, KMeans
    n = len(X)
    lab = AgglomerativeClustering(metric="cosine", linkage="average", distance_threshold=0.6,
                                  n_clusters=None).fit_predict(X)
    if not 3 <= len(set(lab)) <= 10:
        k = max(2, min(8, round(n ** 0.5), n - 1))
        k = max(min(3, n - 1), k)
        lab = KMeans(k, n_init=10, random_state=0).fit_predict(X)
    # relabel by size (largest cluster = 0) so ids are stable
    order = [c for c, _ in Counter(lab).most_common()]
    return np.array([order.index(c) for c in lab])


def coords(X):
    from sklearn.decomposition import PCA
    P = PCA(n_components=min(3, X.shape[0], X.shape[1]), random_state=0).fit_transform(X)
    if P.shape[1] < 3:
        P = np.pad(P, ((0, 0), (0, 3 - P.shape[1])))
    return SCALE * P / (np.abs(P).max() or 1)


NAME_SYSTEM = ("You name clusters of research findings. For each cluster, give a 2-4 word topic name "
               "using ONLY the given keywords and example claims. No new facts, no hype. JSON only.")
NAME_SCHEMA = {"type": "json_schema", "json_schema": {
    "name": "cluster_names", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["names"],
               "properties": {"names": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False, "required": ["cluster", "name"],
                   "properties": {"cluster": {"type": "integer"}, "name": {"type": "string"}}}}}}}}


def _fallback_name(kw):
    words = kw[:2] or ["Topic"]
    return " · ".join(w[:1].upper() + w[1:] for w in words)


def name_clusters(question, keywords, examples, use_llm=True):
    names = {k: _fallback_name(kw) for k, kw in keywords.items()}
    if not use_llm:
        return names, "c-TF-IDF keywords"
    from harness.llm import ask
    user = f"Research question: {question}\n\n" + "\n\n".join(
        f"Cluster {k}\nkeywords: {', '.join(keywords[k])}\nexample claims:\n" +
        "\n".join(f"- {c}" for c in examples[k]) for k in sorted(keywords))
    for _ in range(2):  # one retry on bad JSON
        try:
            d = json.loads(ask(NAME_SYSTEM, user, max_tokens=3000, temperature=0.2, response_format=NAME_SCHEMA))
            got = {int(x["cluster"]): x["name"].strip() for x in d.get("names", [])
                   if int(x.get("cluster", -1)) in names and 1 <= len(str(x.get("name", "")).split()) <= 6}
            names.update(got)
            return names, "c-TF-IDF + LLM names"
        except Exception as e:
            print(f"  [map] cluster naming failed ({type(e).__name__}: {str(e)[:120]}); using keywords")
    return names, "c-TF-IDF keywords"


# ---------------- build ----------------
def build_atlas(run_dirs, use_llm=True):
    run_dirs = [Path(d) for d in ([run_dirs] if isinstance(run_dirs, (str, Path)) else run_dirs)]
    question, mode, notes, years, seen = None, "papers", [], {}, set()
    excluded = 0
    for d in run_dirs:
        state, ns, ys = load_run(d)
        question = question or state.get("question", "")
        mode = state.get("mode", mode)
        years.update(ys)
        ver = _verdicts(state)
        stances = (state.get("meter") or {}).get("stances", {})
        for n in ns:
            v = ver.get(n["id"], "not cited")
            if v == "unsupported":
                excluded += 1
                continue
            if n["quote"] in seen:
                continue
            seen.add(n["quote"])
            uid = f"{d.name}/{n['id']}" if len(run_dirs) > 1 else n["id"]
            notes.append({**n, "_verdict": v, "_stance": (stances.get(n["id"]) or {}).get("stance"),
                          "_nid": "n:" + uid})
    base = {"question": question, "mode": mode, "runs": [d.name for d in run_dirs]}
    if len(notes) < MIN_NOTES:
        return {**base, "status": "too_few",
                "message": f"Only {len(notes)} verified note(s): too few to map honestly, so no map was drawn.",
                "stats": {"notes": len(notes), "concepts": 0, "sources": 0, "cross_source_links": 0},
                "nodes": [], "links": []}

    texts = [f"{n['claim']} {n['quote']}" for n in notes]  # content only, never authors/affiliations
    X, emb = embed(texts)
    lab = cluster(X)
    P = coords(X)
    terms = note_terms(texts)
    kws = ctfidf(texts, lab)
    examples = {k: [notes[i]["claim"] for i in np.where(lab == k)[0][:3]] for k in kws}
    names, naming = name_clusters(question, kws, examples, use_llm)

    kind = "product" if mode == "products" else "paper"
    srcs = {}
    for i, n in enumerate(notes):
        key = n.get("source_url") or n.get("source_title")
        s = srcs.setdefault(key, {"id": f"s:{len(srcs) + 1}", "title": n.get("source_title") or key,
                                  "url": n.get("source_url", ""), "idx": [], "stances": Counter()})
        s["idx"].append(i)
        n["_sid"] = s["id"]
        if n["_stance"]:
            s["stances"][n["_stance"]] += 1

    xyz = lambda v: {"x": round(float(v[0]), 1), "y": round(float(v[1]), 1), "z": round(float(v[2]), 1)}
    nodes, links = [], []
    cent = {}
    for k in sorted(kws):
        idx = np.where(lab == k)[0]
        c = X[idx].mean(axis=0)
        cent[k] = c / (np.linalg.norm(c) or 1)
        nsrc = len({notes[i]["_sid"] for i in idx})
        nodes.append({"id": f"c:{k}", "type": "concept", "label": names[k], "keywords": kws[k],
                      "weight": nsrc, "notes": int(len(idx)), **xyz(P[idx].mean(axis=0))})
    for key, s in srcs.items():
        st = s["stances"]
        top = st.most_common(2)
        stance = top[0][0] if top else None
        if len(top) > 1 and top[0][1] == top[1][1]:
            stance = "mixed"
        yr = years.get(s["url"])
        nodes.append({"id": s["id"], "type": "source", "label": s["title"] + (f" ({yr})" if yr else ""),
                      "title": s["title"], "year": yr, "kind": kind, "url": s["url"], "stance": stance,
                      "notes": len(s["idx"]), **xyz(P[s["idx"]].mean(axis=0))})
    for i, n in enumerate(notes):
        nodes.append({"id": n["_nid"], "type": "note", "label": n["claim"], "quote": n["quote"],
                      "source": n["_sid"], "cluster": f"c:{lab[i]}", "verdict": n["_verdict"],
                      "stance": n["_stance"], "confidence": n.get("confidence"), **xyz(P[i])})
        links.append({"source": n["_sid"], "target": n["_nid"], "type": "from_source", "weight": 1})
        links.append({"source": n["_nid"], "target": f"c:{lab[i]}", "type": "in_concept", "weight": 1})
    sim = knn_edges(X, notes, terms)
    links += sim
    srcs_of = {k: {notes[i]["_sid"] for i in np.where(lab == k)[0]} for k in kws}
    ks = sorted(kws)
    for a in range(len(ks)):
        for b in range(a + 1, len(ks)):
            ca, cb = ks[a], ks[b]
            s = float(cent[ca] @ cent[cb])
            shared = len(srcs_of[ca] & srcs_of[cb])
            if s >= REL_THR or shared:
                why = f"centroid similarity {s:.2f}" + (f" · {shared} shared source{'s' * (shared > 1)}" if shared else "")
                links.append({"source": f"c:{ca}", "target": f"c:{cb}", "type": "related",
                              "weight": round(max(s, 0.0), 2), "reason": why})
    n_cross = sum(1 for l in sim if l["cross_source"])
    return {**base, "status": "ok",
            "method": f"{emb} embeddings · cosine kNN (k={K}, ≥{SIM_THR}) · agglomerative clustering · PCA-3D · {naming}",
            "stats": {"notes": len(notes), "concepts": len(kws), "sources": len(srcs),
                      "cross_source_links": n_cross, "excluded_unsupported": excluded},
            "nodes": nodes, "links": links}


def write_atlas(run_dirs, out=None, use_llm=True):
    g = build_atlas(run_dirs, use_llm=use_llm)
    first = Path(run_dirs[0] if isinstance(run_dirs, (list, tuple)) else run_dirs)
    out = Path(out) if out else first / "graph.json"
    out.write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    return out, g


if __name__ == "__main__":
    from harness.console import safe_output
    safe_output()
    args = sys.argv[1:]
    use_llm = "--no-llm" not in args
    args = [a for a in args if a != "--no-llm"]
    out = None
    if "-o" in args:
        i = args.index("-o")
        out = args[i + 1]
        args = args[:i] + args[i + 2:]
    if not args:
        sys.exit("usage: py -m harness.atlas runs/<id> [runs/<id2> ...] [-o out.json] [--no-llm]")
    if use_llm:
        from dotenv import load_dotenv
        load_dotenv()
    path, g = write_atlas(args, out, use_llm)
    print(f"wrote {path}: {g['stats']}")
    print(g.get("method") or g.get("message"))
    for n in g["nodes"]:
        if n["type"] == "concept":
            print(f"  {n['id']} {n['label']!r} notes={n['notes']} sources={n['weight']} kw={n['keywords']}")
