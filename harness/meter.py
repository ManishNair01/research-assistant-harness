"""Evidence meter: one JSON call labels each note's stance on the research question.

state.json gets `meter`:
  {"status": "ok"|"failed", "counts": {"supports": n, "contradicts": n, "mixed": n},
   "overall": "mostly supports"|"mostly contradicts"|"mixed"|"no evidence",
   "stances": {note_id: {"stance": ..., "reason": ...}}, "unlabelled": [note_id, ...]}
Labels come from the note's verbatim quote only. Notes the model skips stay unlabelled
(never guessed). Contradicting notes are listed under Gaps in report.md.
"""
import json
from harness.llm import ask

STANCES = ("supports", "contradicts", "mixed")

SYSTEM = (
    "You label research evidence. For each note, decide how its QUOTE bears on the research "
    "question. If the question is open-ended, judge against its premise (e.g. that the "
    "approach works, the effect exists, the claim holds). "
    "supports = the quote is evidence for it. contradicts = the quote is evidence against it "
    "(no effect, negative result, failure, limits that undercut it). mixed = the quote shows "
    "both, or a conditional/partial effect. Use ONLY the quote text, not your own knowledge. "
    "Label every note exactly once. Reply with JSON only.")

SCHEMA = {"type": "json_schema", "json_schema": {
    "name": "stances", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["labels"],
               "properties": {"labels": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False,
                   "required": ["note_id", "stance", "reason"],
                   "properties": {"note_id": {"type": "string"},
                                  "stance": {"type": "string", "enum": list(STANCES)},
                                  "reason": {"type": "string"}}}}}}}}


def _overall(counts):
    total = sum(counts.values())
    if not total:
        return "no evidence"
    if counts["supports"] / total >= 0.6:
        return "mostly supports"
    if counts["contradicts"] / total >= 0.6:
        return "mostly contradicts"
    return "mixed"


def evidence_meter(question, notes, max_tokens=8000):
    ids = [n["id"] for n in notes]
    empty = {s: 0 for s in STANCES}
    if not notes:
        return {"status": "ok", "counts": empty, "overall": "no evidence",
                "stances": {}, "unlabelled": []}
    user = (f"Research question: {question}\n\nNotes:\n" + "\n".join(
        f"[{n['id']}] claim: {n['claim']}\n    quote: \"{n['quote']}\"" for n in notes))
    last = None
    # Budget covers DeepSeek reasoning tokens too; low effort keeps them steady (see recommend.py).
    for budget in (max_tokens, max_tokens * 2):  # one retry on bad JSON / cutoff
        try:
            d = json.loads(ask(SYSTEM, user, max_tokens=budget, temperature=0.2,
                               response_format=SCHEMA, reasoning={"effort": "low"}))
            stances = {}
            for l in d.get("labels", []):
                if l.get("note_id") in ids and l.get("stance") in STANCES \
                        and l["note_id"] not in stances:
                    stances[l["note_id"]] = {"stance": l["stance"],
                                             "reason": str(l.get("reason", ""))}
            if not stances:
                last = "no valid labels"
                continue
            counts = dict(empty)
            for s in stances.values():
                counts[s["stance"]] += 1
            return {"status": "ok", "counts": counts, "overall": _overall(counts),
                    "stances": stances, "unlabelled": [i for i in ids if i not in stances]}
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    print(f"  [meter] failed: {last}")
    return {"status": "failed", "error": last, "counts": empty, "overall": "unknown",
            "stances": {}, "unlabelled": ids}


def meter_line(meter):
    """One-line text bar for report.md."""
    c = meter["counts"]
    total = sum(c.values())
    if meter.get("status") != "ok" or not total:
        return "**Evidence meter:** not available."
    bar = "".join(ch * round(10 * c[s] / total)
                  for ch, s in (("▓", "supports"), ("▒", "mixed"), ("░", "contradicts")))
    extra = f", {len(meter['unlabelled'])} unlabelled" if meter.get("unlabelled") else ""
    return (f"**Evidence meter:** {bar} {c['supports']} support · {c['mixed']} mixed · "
            f"{c['contradicts']} contradict{extra} (overall: {meter['overall']})")
