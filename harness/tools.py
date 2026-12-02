"""Tools the gather agent can call. One real tool now: Semantic Scholar search."""
import os, time, json, hashlib, threading
from pathlib import Path
import httpx
from harness.grounding import check_quote, log_fetched

SEARCH_PAPERS = {
    "name": "search_papers",
    "description": "Search Semantic Scholar. Returns title, url, year, authors, abstract for each hit.",
    "input_schema": {"type": "object", "properties": {
        "query": {"type": "string"},
        "max_results": {"type": "integer", "default": 5}},
        "required": ["query"]},
}
SAVE_NOTE = {
    "name": "save_note",
    "description": ("Save one grounded finding. 'quote' must be ONE contiguous span "
                    "(a full sentence or clause, no ellipses) copied VERBATIM from the "
                    "ABSTRACT of the paper named in source_url/source_title. Quotes are "
                    "checked against the fetched text and rejected if not found. Never "
                    "save a claim you can't quote."),
    "input_schema": {"type": "object", "properties": {
        "claim": {"type": "string"}, "quote": {"type": "string"},
        "source_url": {"type": "string"}, "source_title": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]}},
        "required": ["claim", "quote", "source_url", "source_title", "confidence"]},
}


CACHE_DIR = Path(".cache/search")
_s2_disabled_until = 0.0
_s2_lock = threading.Lock()
_s2_last_call = 0.0
S2_MIN_INTERVAL = 1.2  # S2 key limit is 1 req/s across all endpoints; stay safely under


def _s2_throttle():
    """Block until at least S2_MIN_INTERVAL has passed since the previous S2 request."""
    global _s2_last_call
    with _s2_lock:
        wait = _s2_last_call + S2_MIN_INTERVAL - time.time()
        if wait > 0:
            time.sleep(wait)
        _s2_last_call = time.time()


def _cache_path(query, n):
    key = hashlib.sha1(f"{query.strip().lower()}|{n}".encode()).hexdigest()[:16]
    return CACHE_DIR / f"{key}.json"


def _s2_search(query, n):
    """Semantic Scholar Graph API. Optional S2_API_KEY raises rate limits.
    Returns normalized papers, or raises RuntimeError after retries."""
    global _s2_disabled_until
    if time.time() < _s2_disabled_until:
        raise RuntimeError("Semantic Scholar temporarily skipped (recent rate limiting)")
    key = (os.getenv("S2_API_KEY") or "").strip()
    headers = {"x-api-key": key} if key else {}
    # Unauthenticated S2 is shared-pool and 429s constantly: one try, no sleeping.
    attempts = 6 if key else 1  # keyed S2 still 429s intermittently; back off and retry
    for attempt in range(attempts):
        _s2_throttle()  # applies to retries too
        try:
            r = httpx.get("https://api.semanticscholar.org/graph/v1/paper/search",
                          headers=headers, timeout=30,
                          params={"query": query, "limit": n,
                                  "fields": "title,abstract,year,url,authors,venue,citationCount"})
        except httpx.TransportError:  # S2 sometimes resets connections when throttling
            time.sleep(2 * (attempt + 1))
            continue
        if r.status_code == 429:
            time.sleep(min(2 * (attempt + 1), 8))
            continue
        r.raise_for_status()
        return [{"title": p["title"], "url": p["url"], "year": p.get("year"),
                 "venue": p.get("venue"), "citations": p.get("citationCount"),
                 "authors": [a["name"] for a in p.get("authors", [])[:5]],
                 "abstract": p.get("abstract"), "source": "semantic_scholar"}
                for p in r.json().get("data", [])]
    _s2_disabled_until = time.time() + 60  # circuit breaker: short, since OpenAlex may also be out
    raise RuntimeError("Semantic Scholar unavailable (rate limited or connection reset)")


def _openalex_abstract(inv):
    """OpenAlex stores abstracts as an inverted index {word: [positions]}."""
    if not inv:
        return None
    words = {}
    for w, positions in inv.items():
        for i in positions:
            words[i] = w
    return " ".join(words[i] for i in sorted(words))


def _openalex_search(query, n):
    for attempt in range(3):
        try:
            r = httpx.get("https://api.openalex.org/works", timeout=30, follow_redirects=True,
                          params={"search": query, "per-page": n})
            break
        except httpx.TransportError:  # intermittent connection resets
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    r.raise_for_status()
    out = []
    for w in r.json().get("results", []):
        loc = w.get("primary_location") or {}
        venue = (loc.get("source") or {}).get("display_name")
        out.append({"title": w.get("title"), "url": w.get("doi") or w.get("id"),
                    "year": w.get("publication_year"), "venue": venue,
                    "citations": w.get("cited_by_count"),
                    "authors": [a["author"]["display_name"] for a in w.get("authorships", [])[:5]],
                    "abstract": _openalex_abstract(w.get("abstract_inverted_index")),
                    "source": "openalex"})
    return out


def search_papers(query, max_results=5, on_fetch=None):
    """Disk cache -> Semantic Scholar -> OpenAlex fallback. Errors are never cached.
    on_fetch(papers) is called with every result list the model is shown (grounding log)."""
    cp = _cache_path(query, max_results)
    if cp.exists():
        papers = json.loads(cp.read_text(encoding="utf-8"))
    else:
        papers, errors = None, []
        for name, fn in (("semantic_scholar", _s2_search), ("openalex", _openalex_search)):
            try:
                papers = fn(query, max_results)
                break
            except Exception as e:
                errors.append(f"{name}: {type(e).__name__}")
                print(f"  [search] {name} failed, trying next source")
        if papers is None:
            return "ERROR: all paper sources failed (" + "; ".join(errors) + ")"
        if papers:  # don't cache empty results
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cp.write_text(json.dumps(papers, indent=1), encoding="utf-8")
    if on_fetch:
        on_fetch(papers)
    out = []
    for p in papers:
        if not p.get("abstract"):
            continue  # nothing quotable
        out.append(f"TITLE: {p['title']}\nURL: {p['url']}\n"
                   f"YEAR: {p['year']} VENUE: {p['venue']} CITATIONS: {p['citations']} "
                   f"(via {p['source']})\n"
                   f"AUTHORS: {', '.join(p['authors'])}\nABSTRACT: {p['abstract']}")
    return "\n\n".join(out) or "no results"

# TODO: fetch_paper(url) -> full text (PDF) so quotes can come from the body, not just abstracts.
# TODO: web_search / fetch_page for products mode.


def build_gather_tools(run):
    """Returns (schemas, handlers) bound to this run."""
    def search(query, max_results=5):
        return search_papers(query, max_results, on_fetch=lambda ps: log_fetched(run, ps))

    def save_note(**kw):
        ok, msg = check_quote(run, kw.get("quote", ""), kw.get("source_url", ""),
                              kw.get("source_title", ""))
        if not ok:
            run.data["quotes_rejected"] = run.data.get("quotes_rejected", 0) + 1
            with (run.dir / "rejected.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({**kw, "reason": msg}, ensure_ascii=False) + "\n")
            print(f"  [grounding] quote rejected ({run.data['quotes_rejected']} so far)")
            return f"REJECTED, note not saved: {msg}"
        n = run.add_note(**{**kw, "quote": msg})  # msg = exact wording from the source text
        return f"saved {n['id']}"
    return [SEARCH_PAPERS, SAVE_NOTE], {"search_papers": search, "save_note": save_note}
