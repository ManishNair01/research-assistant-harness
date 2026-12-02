"""Build graph.json (Constellation view) from a run's saved notes. Deterministic, no LLM.

Every node and edge comes from saved data:
  source  = a distinct source_url among the notes (title, year from fetched.jsonl if present)
  note    = a saved note (verbatim quote; verdict from the verify stage)
  concept = a 1-3 word phrase that literally occurs in the notes/titles of >= 2 sources
Edges: note->source, source->concept (weight = that source's notes mentioning it),
concept<->concept (weight = number of sources where both occur).

CLI: py -m harness.graph runs/<id> [more run dirs...]  -> writes graph.json into the first dir.
Several dirs answering the same question are merged (duplicate quotes dropped).
"""
import json
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

STOP = set("""a an the and or but if of to in on for with by from as at into over under than then
that this these those it its is are was were be been being has have had do does did not no can
could may might will would should shall our we they their them he she his her you your i me my
which who whom whose what when where why how all any both each few more most other some such only
own same so too very just also via per vs versus about across after against among around before
between during within without while up down out off again further once here there whether either
neither nor one two three four five six seven eight ten using used use uses based show shows
shown showed find finds found finding findings result results study studies paper approach approaches
method methods work works propose proposed present presents new novel high low higher lower better
worse significantly significant compared compare comparison relative across existing several many
much well even still yet however thus hence therefore e.g i.e et al including include includes
achieve achieves achieved improve improves improved improvement improvements reduce reduces reduced
reduction increase increases increased performance evaluate evaluated evaluation experiments
experimental task tasks data set sets model models system systems framework analysis case cases
different various particular specific general overall first second third rate rates level levels
large small number numbers score scores while whereas among although though since because due
demonstrate demonstrates demonstrated comprehensive retrieved retrieve retrieves answer answers
quality effective effectiveness provide provides provided enable enables enabled introduce introduces
introduced address addresses addressed outperform outperforms outperformed achieving including
real world existing current recent key main important across like""".split())


def _stem(w):
    """Merge simple plurals: hallucinations -> hallucination, llms -> llm."""
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "is", "us")):
        return w[:-1]
    return w

WORD = re.compile(r"[A-Za-z][A-Za-z0-9\-]+")


def _phrases(text):
    """Lower-cased 1-3 word phrases with no stopword at either end; also maps phrase -> surface form."""
    words = WORD.findall(text)
    out = {}
    for n in (1, 2, 3):
        for i in range(len(words) - n + 1):
            gram = words[i:i + n]
            lo = [w.lower() for w in gram]
            if lo[0] in STOP or lo[-1] in STOP or any(len(w) < 3 for w in lo):
                continue
            if n == 1 and (lo[0] in STOP or len(lo[0]) < 4 and not gram[0].isupper()):
                continue
            key = " ".join(_stem(w) for w in lo)
            out.setdefault(key, " ".join(gram))
    return out


def _verdicts(state):
    """note_id -> best verdict across report sentences that cite it."""
    rank = {"supported": 3, "partial": 2, "unsupported": 1}
    best = {}
    for v in state.get("verdicts") or []:
        for nid in v.get("cited", []):
            if rank.get(v.get("verdict"), 0) > rank.get(best.get(nid), 0):
                best[nid] = v["verdict"]
    return best


def load_run(run_dir):
    run_dir = Path(run_dir)
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    p = run_dir / "notes.jsonl"
    notes = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []
    years = {}
    f = run_dir / "fetched.jsonl"
    if f.exists():
        for l in f.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(l)
                if d.get("url") and d.get("year"):
                    years[d["url"]] = d["year"]
            except json.JSONDecodeError:
                pass
    return state, notes, years


def build_graph(run_dirs, max_concepts=16):
    run_dirs = [Path(d) for d in ([run_dirs] if isinstance(run_dirs, (str, Path)) else run_dirs)]
    question, mode = None, "papers"
    notes, years, seen = [], {}, set()
    for d in run_dirs:
        state, ns, ys = load_run(d)
        question = question or state.get("question", "")
        mode = state.get("mode", mode)
        years.update(ys)
        ver = _verdicts(state)
        stances = (state.get("meter") or {}).get("stances", {})
        for n in ns:
            if n["quote"] in seen:
                continue
            seen.add(n["quote"])
            notes.append({**n, "_verdict": ver.get(n["id"], "not cited"),
                          "_stance": (stances.get(n["id"]) or {}).get("stance"),
                          "_uid": f"{d.name}/{n['id']}" if len(run_dirs) > 1 else n["id"]})

    kind = "product" if mode == "products" else "paper"
    sources = {}  # url -> info
    for n in notes:
        key = n.get("source_url") or n.get("source_title")
        s = sources.setdefault(key, {"id": f"s:{len(sources) + 1}", "title": n.get("source_title") or key,
                                     "url": n.get("source_url", ""), "notes": [], "stances": Counter()})
        s["notes"].append(n)
        if n["_stance"]:
            s["stances"][n["_stance"]] += 1

    # concept candidates: phrase -> set of sources; per-source note counts
    src_of = defaultdict(set)
    per_src = defaultdict(Counter)
    surface = defaultdict(Counter)
    for key, s in sources.items():
        title_ph = _phrases(s["title"])
        for ph, form in title_ph.items():
            src_of[ph].add(key)
            surface[ph][form] += 1
        for n in s["notes"]:
            ph = _phrases(f"{n['claim']} {n['quote']}")
            for p, form in ph.items():
                src_of[p].add(key)
                per_src[key][p] += 1
                surface[p][form] += 1
            for p in title_ph:
                if p not in ph:
                    per_src[key][p] += 0
    cands = [(p, len(ss)) for p, ss in src_of.items() if len(ss) >= 2]
    # prefer multi-word phrases; drop a phrase subsumed by a chosen one with similar reach
    cands.sort(key=lambda x: (x[1] * (1 + 0.6 * (x[0].count(" "))), x[0].count(" ")), reverse=True)
    chosen = []
    for p, df in cands:
        if len(chosen) >= max_concepts:
            break
        if any((p in c.split(" ") or f" {p} " in f" {c} ") and len(src_of[c]) >= df * 0.6 for c, _ in chosen) or \
           any(c in p.split(" ") for c, _ in chosen if " " not in c and df <= len(src_of[c])):
            continue
        chosen.append((p, df))

    def label(p):
        form = surface[p].most_common(1)[0][0]
        if any(sum(ch.isupper() for ch in w) >= 2 for w in form.split()):
            return form
        return form[:1].upper() + form[1:].lower()

    cid = {p: "c:" + re.sub(r"[^a-z0-9]+", "-", p) for p, _ in chosen}
    nodes, links = [], []
    for p, df in chosen:
        nodes.append({"id": cid[p], "type": "concept", "label": label(p), "weight": df})
    for key, s in sources.items():
        st = s["stances"]
        stance = st.most_common(1)[0][0] if st else None
        if st and len(st) > 1 and st.most_common(2)[0][1] == st.most_common(2)[1][1]:
            stance = "mixed"
        yr = years.get(s["url"])
        nodes.append({"id": s["id"], "type": "source", "label": s["title"] + (f" ({yr})" if yr else ""),
                      "title": s["title"], "year": yr, "kind": kind, "url": s["url"], "stance": stance,
                      "notes": len(s["notes"])})
        for n in s["notes"]:
            nid = "n:" + n["_uid"]
            nodes.append({"id": nid, "type": "note", "label": n["claim"], "quote": n["quote"],
                          "source": s["id"], "verdict": n["_verdict"], "stance": n["_stance"],
                          "confidence": n.get("confidence")})
            links.append({"source": nid, "target": s["id"], "weight": 1})
        for p, _ in chosen:
            if key in src_of[p]:
                links.append({"source": s["id"], "target": cid[p], "weight": max(1, per_src[key][p])})
    co = Counter()
    for key in sources:
        present = [p for p, _ in chosen if key in src_of[p]]
        for a, b in combinations(sorted(present), 2):
            co[(a, b)] += 1
    for (a, b), w in co.items():
        if w >= 2:  # co-occur in at least two sources
            links.append({"source": cid[a], "target": cid[b], "weight": w})

    return {"question": question, "mode": mode,
            "runs": [d.name for d in run_dirs],
            "stats": {"notes": len(notes), "concepts": len(chosen), "sources": len(sources)},
            "nodes": nodes, "links": links}


def write_graph(run_dirs, out=None):
    g = build_graph(run_dirs)
    first = Path(run_dirs[0] if isinstance(run_dirs, (list, tuple)) else run_dirs)
    out = Path(out) if out else first / "graph.json"
    out.write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    return out, g


if __name__ == "__main__":
    args = sys.argv[1:]
    out = None
    if "-o" in args:
        i = args.index("-o")
        out = args[i + 1]
        args = args[:i] + args[i + 2:]
    if not args:
        sys.exit("usage: py -m harness.graph runs/<id> [runs/<id2> ...] [-o out.json]")
    path, g = write_graph(args, out)
    print(f"wrote {path}: {g['stats']}")
    print("concepts:", ", ".join(n["label"] for n in g["nodes"] if n["type"] == "concept"))
