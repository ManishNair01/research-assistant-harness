"""Skim: a finite, swipeable feed of verified findings, built only from grounded notes.

Cards come from notes that passed the quote check in save_note and were NOT judged
unsupported by the verifier. One batched LLM call writes a short hook per card; a hook
containing a number that is not in the quote falls back to the note's claim (or the quote).
Ordering uses relevance, stance variety and year only (never citations, venue, author or
country). The feed ends after MAX_CARDS: no autoplay, no endless refill.

Swipes (save / skip / deeper) go to runs/<id>/feed_actions.jsonl. Saved notes are "starred"
and weighted first when the decision card is (re)written: refresh_decision(run).
"""
import json, re, time
from harness.llm import ask
from harness.grounding import load_fetched

MAX_CARDS = 15
ACTIONS = ("save", "skip", "deeper")
_VERDICT_RANK = {"supported": 0, "grounded": 1, "partial": 2}  # lower = stronger
_CONF_RANK = {"high": 0, "medium": 1, "low": 2}
_NUM = re.compile(r"\d+(?:[.,]\d+)*")

SYSTEM = (
    "You turn verified research findings into short feed cards. For EACH card: "
    "`hook` = one plain-language takeaway of at most 20 words, written ONLY from that card's "
    "quote; add no facts, numbers, names or causal claims that are not in the quote; no "
    "clickbait. `stance` = how the quote bears on the research question: supports, "
    "contradicts, or mixed. `relevance` = 1-5, how directly it answers the question. "
    "Return one item per card_id given. Reply with JSON only.")

SCHEMA = {"type": "json_schema", "json_schema": {
    "name": "cards", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["cards"],
               "properties": {"cards": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False,
                   "required": ["card_id", "hook", "stance", "relevance"],
                   "properties": {
                       "card_id": {"type": "string"},
                       "hook": {"type": "string"},
                       "stance": {"type": "string",
                                  "enum": ["supports", "contradicts", "mixed"]},
                       "relevance": {"type": "integer"}}}}}}}}


# ------------------------------------------------------------------ helpers
def _numbers(text):
    return {n.replace(",", "") for n in _NUM.findall(text or "")}


def safe_hook(hook, note):
    """Guard: hook may only use numbers present in the quote; else fall back."""
    quote_nums = _numbers(note["quote"])
    hook = (hook or "").strip()
    if hook and _numbers(hook) <= quote_nums and len(hook.split()) <= 25:
        return hook, False
    claim = note.get("claim", "").strip()
    if claim and _numbers(claim) <= quote_nums:
        return claim, True
    return note["quote"], True


def note_verdicts(notes, verdict_results):
    """note_id -> supported | partial | grounded, or None if it must be dropped.

    A note's best non-unsupported verdict wins. Notes the report never cited are still
    quote-checked against the fetched abstract, so they count as 'grounded'. A note that
    was cited ONLY in sentences judged unsupported is dropped."""
    seen = {}
    for r in verdict_results or []:
        for nid in r.get("cited", []):
            seen.setdefault(nid, set()).add(r.get("verdict"))
    out = {}
    for n in notes:
        vs = seen.get(n["id"])
        if not vs:
            out[n["id"]] = "grounded"
        elif "supported" in vs:
            out[n["id"]] = "supported"
        elif vs & {"partial", "unverified"}:
            out[n["id"]] = "partial"
        else:
            out[n["id"]] = None  # only ever unsupported
    return out


def _strongest_per_source(notes, verdicts):
    best = {}
    for n in notes:
        v = verdicts.get(n["id"])
        if v is None:
            continue
        key = (n.get("source_url") or n.get("source_title") or n["id"]).rstrip("/").lower()
        rank = (_VERDICT_RANK[v], _CONF_RANK.get(n.get("confidence"), 3), int(n["id"].split("-")[1]))
        if key not in best or rank < best[key][0]:
            best[key] = (rank, n, v)
    return [(n, v) for _, n, v in sorted(best.values(), key=lambda x: x[0][2])]


def order_cards(cards):
    """Relevance tier first; inside a tier, round-robin across stances so contradicting
    cards are not buried; inside a stance, newest first. Deterministic."""
    out = []
    for rel in sorted({c["relevance"] for c in cards}, reverse=True):
        tier = [c for c in cards if c["relevance"] == rel]
        buckets = {}
        for c in sorted(tier, key=lambda c: (-(c.get("year") or 0), c["card_id"])):
            buckets.setdefault(c["stance"], []).append(c)
        order = sorted(buckets, key=lambda s: (-len(buckets[s]), s))
        while any(buckets.values()):
            for s in order:
                if buckets[s]:
                    out.append(buckets[s].pop(0))
    return out


def _write_hooks(question, items, ask_fn):
    """items: [(card_id, note)]. Returns {card_id: {hook, stance, relevance}} (may be {})."""
    user = f"Research question: {question}\n\nCards:\n" + "\n".join(
        f"- card_id: {cid}\n  quote: \"{n['quote']}\"" for cid, n in items)
    for budget in (3000, 6000):  # one retry on bad JSON / cutoff
        try:
            d = json.loads(ask_fn(SYSTEM, user, max_tokens=budget, temperature=0.2,
                                  response_format=SCHEMA))
            return {c["card_id"]: c for c in d["cards"]}
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    print(f"  [skim] hook generation failed ({last}); using note claims")
    return {}


def _make_cards(question, pairs, years, start, ask_fn):
    items = [(f"card-{start + i}", n) for i, (n, _) in enumerate(pairs)]
    gen = _write_hooks(question, items, ask_fn) if items else {}
    cards = []
    for (cid, n), (_, v) in zip(items, pairs):
        g = gen.get(cid, {})
        hook, fell_back = safe_hook(g.get("hook"), n)
        rel = g.get("relevance")
        cards.append({
            "card_id": cid, "note_id": n["id"], "kind": "paper",
            "hook": hook, "hook_fallback": fell_back,
            "quote": n["quote"], "source_title": n.get("source_title", ""),
            "source_url": n.get("source_url", ""),
            "year": years.get((n.get("source_url") or "").rstrip("/").lower()),
            "verdict": v,
            "stance": g.get("stance") if g.get("stance") in ("supports", "contradicts", "mixed")
            else "unclear",
            "relevance": rel if isinstance(rel, int) and 1 <= rel <= 5 else 3,
            "persona_take": None})
    return cards


def _years(run):
    return {(d.get("url") or "").rstrip("/").lower(): d.get("year") for d in load_fetched(run)}


def _save(run, feed):
    (run.dir / "feed.json").write_text(json.dumps(feed, indent=2, ensure_ascii=False),
                                       encoding="utf-8")


def load_feed(run):
    p = run.dir / "feed.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


# ------------------------------------------------------------------ public API
def build_feed(run, mode=None, ask_fn=ask):
    """Build runs/<id>/feed.json. Returns the feed dict."""
    kind = (mode or {}).get("feed_kind", "product" if run.mode == "products" else "paper")
    notes = run.notes()
    verdicts = note_verdicts(notes, run.data.get("verdicts"))
    pairs = _strongest_per_source(notes, verdicts)
    cards = order_cards(_make_cards(run.question, pairs, _years(run), 1, ask_fn))
    for c in cards:
        c["kind"] = kind
    dropped = sum(v is None for v in verdicts.values())
    feed = {"question": run.question, "cards": cards[:MAX_CARDS], "max_cards": MAX_CARDS,
            "total_grounded_sources": len(cards), "dropped_unsupported_notes": dropped,
            "end_card": (f"You've seen all {min(len(cards), MAX_CARDS)} verified findings "
                         "→ view the decision.")}
    _save(run, feed)
    return feed


def record_action(run, card_id, action):
    """save / skip / deeper. Appends to feed_actions.jsonl; save stars the card's note."""
    if action not in ACTIONS:
        return f"ERROR: unknown action {action!r}; use one of {ACTIONS}"
    feed = load_feed(run) or {"cards": []}
    card = next((c for c in feed["cards"] if c["card_id"] == card_id), None)
    if card is None:
        return f"ERROR: no card {card_id}"
    with (run.dir / "feed_actions.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "card_id": card_id,
                            "note_id": card["note_id"], "action": action}) + "\n")
    starred = run.data.setdefault("starred", [])
    if action == "save" and card["note_id"] not in starred:
        starred.append(card["note_id"])
        run.save()
    return "ok"


def starred_notes(run):
    ids = run.data.get("starred", [])
    return [n for n in run.notes() if n["id"] in ids]


def refresh_decision(run):
    """Rewrite the decision card with starred notes weighted first. Returns the rec dict."""
    from harness.recommend import recommend_next
    rec = recommend_next(run.data.get("final", ""), run.question, run.data,
                         {n["id"] for n in run.notes()}, starred=starred_notes(run))
    run.data["recommendation"] = rec
    run.save()
    return rec


def go_deeper(run, card_id, max_steps=6, ask_fn=ask, agent_fn=None):
    """Stretch: search around one card's paper, save new quote-checked notes, append cards.
    Only runs because the user asked; appended cards may exceed MAX_CARDS."""
    from harness.llm import run_agent
    from harness.tools import build_gather_tools
    feed = load_feed(run)
    card = next((c for c in (feed or {}).get("cards", []) if c["card_id"] == card_id), None)
    if card is None:
        return []
    record_action(run, card_id, "deeper")
    before = {n["id"] for n in run.notes()}
    tools, handlers = build_gather_tools(run)
    system = ("You dig one level deeper on a single finding. Run 1-2 search_papers queries on "
              "its topic (not the same paper), then save_note for at most 3 new findings, each "
              "with a verbatim quote from an abstract. Then say DONE.")
    user = (f"Research question: {run.question}\nFinding: {card['hook']}\n"
            f"Quote: \"{card['quote']}\"\nPaper: {card['source_title']}")
    (agent_fn or run_agent)(system, user, tools, handlers, max_steps=max_steps)
    seen_urls = {(c["source_url"] or "").rstrip("/").lower() for c in feed["cards"]}
    new = [n for n in run.notes() if n["id"] not in before
           and (n.get("source_url") or "").rstrip("/").lower() not in seen_urls]
    pairs = _strongest_per_source(new, {n["id"]: "grounded" for n in new})
    start = max(int(c["card_id"].split("-")[1]) for c in feed["cards"]) + 1
    cards = _make_cards(run.question, pairs, _years(run), start, ask_fn)
    for c in cards:
        c["kind"], c["from_card"] = card["kind"], card_id
    feed["cards"] += cards
    _save(run, feed)
    return cards
