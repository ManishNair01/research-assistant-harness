"""Quote grounding: a note is only saved if its quote is text we actually fetched.

search_papers logs every abstract it shows the model to runs/<id>/fetched.jsonl.
save_note calls check_quote(); a rejection goes back to the model as text so it retries.
"""
import json, re, unicodedata

MIN_QUOTE_CHARS = 25  # shorter "quotes" ("the model", "results show") match anything

_TRANSLATE = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "`": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    " ": " ", " ": " ", " ": " ", "­": None, "​": None,
})


def _normalise_map(text):
    """(normalised, idx) where idx[k] is the position in `text` that normalised char k
    came from. Lets us map a match back to the source's exact wording."""
    out, idx = [], []
    prev_space = True  # drops leading whitespace
    for i, ch in enumerate(text or ""):
        for c in unicodedata.normalize("NFKC", ch).translate(_TRANSLATE).lower():
            if c.isspace():
                if prev_space:
                    continue
                c, prev_space = " ", True
            else:
                prev_space = False
            out.append(c)
            idx.append(i)
    if out and out[-1] == " ":
        out.pop(); idx.pop()
    return "".join(out), idx


def normalise(text):
    """Make formatting differences irrelevant, keep the words exact: unicode form,
    curly quotes/dashes, whitespace runs, case."""
    return _normalise_map(text)[0]


def source_span(nq, text):
    """The exact substring of `text` whose normalised form is `nq`, or None."""
    norm, idx = _normalise_map(text)
    k = norm.find(nq)
    if k < 0:
        return None
    return text[idx[k]: idx[k + len(nq) - 1] + 1]


def _strip_wrapping(q):
    """Models often wrap quotes in quote marks or trailing ellipses; drop those."""
    q = q.strip()
    marks = "\"'‘’“”„`"
    q = re.sub(rf'^(?:\.\.\.|…|[{marks}])+\s*', "", q)
    q = re.sub(rf'\s*(?:\.\.\.|…|[{marks}])+$', "", q)
    return q.strip()


def log_fetched(run, papers):
    """Append each paper's quotable text to fetched.jsonl (deduped by url+text)."""
    path = run.dir / "fetched.jsonl"
    seen = {(d["url"], d["text"]) for d in load_fetched(run)}
    with path.open("a", encoding="utf-8") as f:
        for p in papers:
            if not p.get("abstract"):
                continue
            rec = {"url": p.get("url") or "", "title": p.get("title") or "",
                   "year": p.get("year"), "text": p["abstract"]}
            if (rec["url"], rec["text"]) not in seen:
                seen.add((rec["url"], rec["text"]))
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_fetched(run):
    path = run.dir / "fetched.jsonl"
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _same_source(a, b, title_a="", title_b=""):
    na, nb = (a or "").rstrip("/").lower(), (b or "").rstrip("/").lower()
    if na and na == nb:
        return True
    return bool(title_a) and normalise(title_a) == normalise(title_b)


def check_quote(run, quote, source_url, source_title=""):
    """Returns (ok, message). message is shown to the model on rejection."""
    q = _strip_wrapping(quote)
    nq = normalise(q)
    if "..." in q or "…" in q:
        return False, ("quote contains an ellipsis. Quote ONE contiguous span copied exactly "
                       "from the abstract; save separate notes for separate spans.")
    if len(nq) < MIN_QUOTE_CHARS:
        return False, (f"quote is too short to be checkable (<{MIN_QUOTE_CHARS} chars). "
                       "Quote the full sentence or clause that supports the claim.")
    fetched = load_fetched(run)
    if not fetched:
        return False, "no source text has been fetched yet. Call search_papers first."
    hits = [d for d in fetched if nq in normalise(d["text"])]
    if not hits:
        return False, ("quote not found in any fetched abstract. Copy the words EXACTLY as "
                       "they appear in the ABSTRACT text (no paraphrasing, no merging "
                       "sentences), or drop this note.")
    same = [h for h in hits if _same_source(source_url, h["url"], source_title, h["title"])]
    if not same:
        h = hits[0]
        return False, (f"quote was found, but in a different paper: '{h['title']}' ({h['url']}). "
                       "Save it again with that paper's source_url and source_title.")
    # store the source's exact wording, not the model's copy of it
    return True, source_span(nq, same[0]["text"]) or q
