"""Recommend stage logic: pick the winning direction from panel scores (deterministic, no LLM),
then one call writes the "What to do next" card from the verified report and the panel's
objections. Note ids the model cites must exist; unknown ids are stripped.
"""
import json, re
from harness.llm import ask

CITE = re.compile(r"\[(note-\d+)\]")

SYSTEM = (
    "You write a decision card for the chosen research direction. Use ONLY the verified "
    "report and the panel feedback given; do not invent findings, numbers or sources. "
    "Cite supporting evidence as [note-id] only if that id appears in the report. "
    "`reasons`: 2-4 evidence-based reasons this direction wins. `objections_overcome`: for "
    "the panel objections raised against it, how the direction addresses each (or say it "
    "does not). `next_steps`: 2-4 concrete actions. `caveats`: honest remaining risks. "
    "Every item is ONE sentence of at most 35 words; this is a card, not an essay. "
    "Reply with JSON only.")

_STR_LIST = {"type": "array", "items": {"type": "string"}}
SCHEMA = {"type": "json_schema", "json_schema": {
    "name": "decision", "strict": True,
    "schema": {"type": "object", "additionalProperties": False,
               "required": ["reasons", "objections_overcome", "next_steps", "caveats"],
               "properties": {"reasons": _STR_LIST, "objections_overcome": _STR_LIST,
                              "next_steps": _STR_LIST, "caveats": _STR_LIST}}}}


def pick_winner(directions, critiques, totals):
    """Highest total score; ties -> higher worst-case score, then lowest id. Deterministic."""
    totals = {str(k): v for k, v in totals.items()}  # state.json round-trip makes keys str

    def key(d):
        scores = [r["score"] for c in critiques for r in c["reviews"] if r["direction"] == d["id"]]
        return (-totals.get(str(d["id"]), 0), -(min(scores) if scores else 0), d["id"])
    return min(directions, key=key)


def _clean(items, valid_ids):
    """Strip citations to notes that don't exist; drop empty strings."""
    out = []
    for s in items:
        s = CITE.sub(lambda m: m.group(0) if m.group(1) in valid_ids else "", str(s)).strip()
        if s:
            out.append(s)
    return out


def recommend_next(report, question, panel, note_ids, ask_fn=ask, context=None, starred=None):
    """panel = the checkpointed panel output. starred = notes the user saved in Skim;
    they are weighted first in the write-up (not in the score-based winner pick).
    Returns the recommendation dict."""
    directions, critiques = panel.get("directions", []), panel.get("critiques", [])
    if not directions or not critiques:
        return {"status": "insufficient",
                "message": "No panel feedback available, so no recommendation was made."}
    totals = {str(k): v for k, v in panel.get("totals", {}).items()}
    win = pick_winner(directions, critiques, totals)
    feedback = "\n".join(
        f"- {c['persona']} scored {r['score']}/5. Objection: {r['objection']} Strength: {r['strength']}"
        for c in critiques for r in c["reviews"] if r["direction"] == win["id"])
    user = (f"Question: {question}\n\nChosen direction: {win['title']} - {win['rationale']}\n\n"
            f"Panel feedback on it:\n{feedback}\n\nVerified report:\n{report}"
            + (f"\n\nRequester profile: {context}" if context else "")
            + ("\n\nFindings the user starred (weigh these FIRST; you may cite these ids, "
               "and if one cuts against the chosen direction, say so in caveats):\n"
               + "\n".join(f"[{n['id']}] \"{n['quote']}\" ({n.get('source_title', '')})"
                           for n in starred) if starred else ""))
    last = None
    # Budgets cover reasoning tokens too (they count against max_tokens and vary widely);
    # low effort keeps reasoning steady (~1.5k) without changing what the card may say.
    for budget in (8000, 16000):
        try:
            d = json.loads(ask_fn(SYSTEM, user, max_tokens=budget, temperature=0.2,
                                  response_format=SCHEMA, reasoning={"effort": "low"}))
            card = {k: _clean(d[k], note_ids) for k in
                    ("reasons", "objections_overcome", "next_steps", "caveats")}
            if not card["reasons"] or not card["next_steps"]:
                raise ValueError("empty reasons or next_steps")
            break
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    else:  # card generation failed: still report the winner, honestly
        return {"status": "partial", "direction": win, "total": totals[str(win["id"])],
                "message": f"Winner chosen by panel score, but the write-up failed ({last})."}
    return {"status": "ok", "direction": win, "total": totals[str(win["id"])],
            "max_total": 5 * len(critiques), **card,
            "starred": [n["id"] for n in starred or []]}


def format_recommendation(rec):
    """Markdown for report.md."""
    if rec["status"] == "insufficient":
        return rec["message"]
    out = [f"**Next direction: {rec['direction']['title']}**  "
           f"(panel score {rec['total']}/{rec.get('max_total', '?')})", "",
           rec["direction"]["rationale"]]
    if rec["status"] == "partial":
        return "\n".join(out + ["", f"> {rec['message']}"])
    for title, key in (("Why", "reasons"), ("Objections addressed", "objections_overcome"),
                       ("What to do next", "next_steps"), ("Caveats", "caveats")):
        if rec[key]:
            out += ["", f"### {title}"] + [f"- {x}" for x in rec[key]]
    return "\n".join(out)
