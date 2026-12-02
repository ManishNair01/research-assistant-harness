"""Verify stage logic: a SEPARATE model call per cited sentence judges whether the
cited notes' verbatim quotes actually support that sentence.

supported   -> kept as is
partial     -> kept, marked with a warning
unsupported -> removed from the final report
unverified  -> verifier failed twice (bad JSON / error); kept, marked, NOT counted as supported
"""
import json, re
from concurrent.futures import ThreadPoolExecutor
from harness.llm import ask

CITE = re.compile(r"\[(note-\d+)\]")
# sentence boundary: end punctuation, whitespace, then something that starts a sentence
_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\*\(])")

SYSTEM = ("You are a strict citation verifier. You get ONE sentence from a report and the "
          "verbatim quotes of the notes it cites. Decide whether the quotes, taken together, "
          "support everything the sentence asserts (numbers, direction of effect, scope, "
          "hedging). Use only the quotes; ignore your own knowledge. "
          "supported = every assertion is backed. partial = some of it is backed, or it "
          "overstates/generalises beyond the quote. unsupported = not backed or contradicted. "
          "Reply with JSON only: {\"verdict\": \"supported|partial|unsupported\", "
          "\"reason\": \"<one short sentence>\"}")

SCHEMA = {"type": "json_schema", "json_schema": {
    "name": "verdict", "strict": True,
    "schema": {"type": "object", "additionalProperties": False,
               "required": ["verdict", "reason"],
               "properties": {"verdict": {"type": "string",
                                          "enum": ["supported", "partial", "unsupported"]},
                              "reason": {"type": "string"}}}}}


def _units(draft):
    """(line_index, sentence_or_None, raw_line). Headings/blank lines pass through whole."""
    for i, line in enumerate(draft.splitlines()):
        if not line.strip() or line.lstrip().startswith("#"):
            yield i, None, line
            continue
        for s in _SPLIT.split(line):
            yield i, s, None


def _judge(sentence, cited, notes_by_id):
    quotes = "\n".join(f"[{c}] \"{notes_by_id[c]['quote']}\"" for c in cited)
    user = f"Sentence:\n{sentence}\n\nCited quotes:\n{quotes}"
    last = None
    for budget in (1500, 4000):  # one retry on bad JSON / cutoff, with a bigger budget
        try:
            d = json.loads(ask(SYSTEM, user, max_tokens=budget, temperature=0.2,
                               response_format=SCHEMA))
            if d.get("verdict") in ("supported", "partial", "unsupported"):
                return {"verdict": d["verdict"], "reason": str(d.get("reason", ""))}
            last = f"bad verdict {d.get('verdict')!r}"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    return {"verdict": "unverified", "reason": f"verifier failed: {last}"}


def verify_draft(draft, notes, judge=_judge):
    """Returns (final_text, results, stats). `judge` is injectable for tests."""
    notes_by_id = {n["id"]: n for n in notes}
    items = list(_units(draft))
    jobs = {}
    for k, (_, s, _) in enumerate(items):
        if s is None:
            continue
        cited = list(dict.fromkeys(CITE.findall(s)))
        if cited:
            jobs[k] = cited

    def run_one(k):
        s, cited = items[k][1], jobs[k]
        missing = [c for c in cited if c not in notes_by_id]
        if missing:  # citing a note that does not exist is fabrication; no LLM needed
            return {"verdict": "unsupported",
                    "reason": f"cites unknown note(s): {', '.join(missing)}"}
        return judge(s, cited, notes_by_id)

    with ThreadPoolExecutor(max_workers=6) as pool:
        verdicts = dict(zip(jobs, pool.map(run_one, jobs)))

    kept, results, uncited = {}, [], []
    for k, (i, s, raw) in enumerate(items):
        if s is None:
            kept[i] = [raw]
            continue
        v = verdicts.get(k)
        if v is None:  # no citation: keep, but record substantive uncited claims
            if len(s.split()) > 8 and not s.lstrip("-* ").lower().startswith(
                    ("the notes do not", "no note")):
                uncited.append(s)
            kept.setdefault(i, []).append(s)
            continue
        results.append({"sentence": s, "cited": jobs[k], **v})
        kept.setdefault(i, [])
        if v["verdict"] == "unsupported":
            continue  # removed
        mark = {"partial": " ⚠️ _(partially supported)_",
                "unverified": " ⚠️ _(unverified)_"}.get(v["verdict"], "")
        kept[i].append(s + mark)

    # a line whose sentences were all removed disappears entirely
    final = "\n".join(" ".join(kept[i]) for i in sorted(kept) if kept[i])

    cited_ids = sorted({c for r in results if r["verdict"] != "unsupported"
                        for c in r["cited"] if c in notes_by_id},
                       key=lambda x: int(x.split("-")[1]))
    if cited_ids:
        final += "\n\n## Sources\n" + "\n".join(
            f"- [{c}] {notes_by_id[c]['source_title']} - {notes_by_id[c]['source_url']}"
            for c in cited_ids)

    count = lambda v: sum(r["verdict"] == v for r in results)
    stats = {"total": len(results), "supported": count("supported"),
             "partial": count("partial"), "unsupported": count("unsupported"),
             "unverified": count("unverified"), "uncited_claims": len(uncited)}
    stats["trust"] = f"{stats['supported']}/{stats['total']} cited claims fully verified"
    final += (f"\n\n> Verification: {stats['trust']}; {stats['partial']} partial, "
              f"{stats['unsupported']} removed, {stats['unverified']} unverified.")
    return final, results, stats
