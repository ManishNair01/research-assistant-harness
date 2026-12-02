"""Tools the gather agent can call. One real tool now: Semantic Scholar search."""
import os, time
import httpx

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
    "description": ("Save one grounded finding. 'quote' must be copied VERBATIM "
                    "from the source text you were shown. Never save a claim "
                    "you can't quote."),
    "input_schema": {"type": "object", "properties": {
        "claim": {"type": "string"}, "quote": {"type": "string"},
        "source_url": {"type": "string"}, "source_title": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]}},
        "required": ["claim", "quote", "source_url", "source_title", "confidence"]},
}


def search_papers(query, max_results=5):
    """Semantic Scholar Graph API. Optional S2_API_KEY env var raises rate limits."""
    headers = {"x-api-key": os.environ["S2_API_KEY"]} if os.getenv("S2_API_KEY") else {}
    for attempt in range(5):
        try:
            r = httpx.get("https://api.semanticscholar.org/graph/v1/paper/search",
                          headers=headers, timeout=30,
                          params={"query": query, "limit": max_results,
                                  "fields": "title,abstract,year,url,authors,venue,citationCount"})
        except httpx.TransportError:  # S2 sometimes resets connections when throttling
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 429:  # unauthenticated rate limit: back off and retry
            time.sleep(3 * (attempt + 1))
            continue
        r.raise_for_status()
        break
    else:
        return "ERROR: rate limited by Semantic Scholar, try again later"
    out = []
    for p in r.json().get("data", []):
        if not p.get("abstract"):
            continue  # nothing quotable
        authors = ", ".join(a["name"] for a in p.get("authors", [])[:5])
        out.append(f"TITLE: {p['title']}\nURL: {p['url']}\n"
                   f"YEAR: {p.get('year')} VENUE: {p.get('venue')} "
                   f"CITATIONS: {p.get('citationCount')}\n"
                   f"AUTHORS: {authors}\nABSTRACT: {p['abstract']}")
    return "\n\n".join(out) or "no results"

# TODO: fetch_paper(url) -> full text (PDF) so quotes can come from the body, not just abstracts.
# TODO: web_search / fetch_page for products mode.


def build_gather_tools(run):
    """Returns (schemas, handlers) bound to this run."""
    def save_note(**kw):
        # TODO(grounding): reject if quote isn't a substring of text we actually fetched.
        n = run.add_note(**kw)
        return f"saved {n['id']}"
    return [SEARCH_PAPERS, SAVE_NOTE], {"search_papers": search_papers, "save_note": save_note}
