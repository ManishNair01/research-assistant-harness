"""Panel stage logic: propose 3 research directions from the VERIFIED report, then each
persona (from the mode YAML) critiques all 3 and scores each 1-5.

Personas are defined by their professional lens only (mode YAML `panel`). No demographic
attributes ever enter these prompts, so scores cannot vary by them (see evals/bias_test.py).
"""
import json
from harness.llm import ask

N_DIRECTIONS = 3

DIRECTIONS_SYSTEM = (
    "You read a verified research report and propose exactly 3 distinct, concrete next "
    "directions (what to research or build next). Base them ONLY on the report and its "
    "Gaps; do not invent findings. Cite supporting note ids like [note-3] in `rationale` "
    "only if they appear in the report. Reply with JSON only.")

DIRECTIONS_SCHEMA = {"type": "json_schema", "json_schema": {
    "name": "directions", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["directions"],
               "properties": {"directions": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False,
                   "required": ["title", "rationale"],
                   "properties": {"title": {"type": "string"},
                                  "rationale": {"type": "string"}}}}}}}}

CRITIQUE_SCHEMA = {"type": "json_schema", "json_schema": {
    "name": "critique", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["reviews"],
               "properties": {"reviews": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False,
                   "required": ["direction", "score", "objection", "strength"],
                   "properties": {"direction": {"type": "integer"},
                                  "score": {"type": "integer"},
                                  "objection": {"type": "string"},
                                  "strength": {"type": "string"}}}}}}}}


def _json(system, user, schema, validate, ask_fn=ask):
    """One call + one retry (bigger budget) on bad JSON / failed validation."""
    last = None
    # budgets include DeepSeek reasoning tokens, which count against max_tokens (seen up to ~3.3k)
    for budget in (8000, 16000):
        try:
            d = json.loads(ask_fn(system, user, max_tokens=budget, temperature=0.2,
                                  response_format=schema))
            validate(d)
            return d
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    raise RuntimeError(last)


def _check_directions(d):
    ds = d["directions"]
    if len(ds) != N_DIRECTIONS or not all(x["title"].strip() for x in ds):
        raise ValueError(f"need exactly {N_DIRECTIONS} directions, got {len(ds)}")


def _ctx(context):
    """Optional extra line; used only by the bias test to vary a requester profile."""
    return f"\n\nRequester profile: {context}" if context else ""


def propose_directions(report, question, ask_fn=ask, context=None):
    d = _json(DIRECTIONS_SYSTEM, f"Question: {question}\n\nVerified report:\n{report}" + _ctx(context),
              DIRECTIONS_SCHEMA, _check_directions, ask_fn)
    return [{"id": i + 1, "title": x["title"].strip(), "rationale": x["rationale"].strip()}
            for i, x in enumerate(d["directions"])]


def _check_reviews(d):
    rs = d["reviews"]
    if sorted(r["direction"] for r in rs) != list(range(1, N_DIRECTIONS + 1)):
        raise ValueError("reviews must cover each direction 1-3 exactly once")
    if not all(1 <= r["score"] <= 5 for r in rs):
        raise ValueError("score must be 1-5")
    if not all(isinstance(r.get(k), str) for r in rs for k in ("objection", "strength")):
        raise ValueError("every review needs an objection and a strength")


def critique(persona, report, directions, ask_fn=ask, context=None):
    """One persona scores every direction. Returns {persona, reviews:[{direction,score,...}]}."""
    system = (f"You are a member of a review panel: {persona['name']}. {persona['brief']} "
              "Judge ONLY on the evidence in the report and your professional lens. "
              "For each numbered direction give an integer score 1 (poor) to 5 (excellent), "
              "the strongest objection, and its main strength. Be specific and concise. "
              "Reply with JSON only.")
    dirs = "\n".join(f"{d['id']}. {d['title']} - {d['rationale']}" for d in directions)
    d = _json(system, f"Verified report:\n{report}\n\nDirections:\n{dirs}" + _ctx(context),
              CRITIQUE_SCHEMA, _check_reviews, ask_fn)
    return {"persona": persona["name"],
            "reviews": sorted(d["reviews"], key=lambda r: r["direction"])}


def run_panel(report, question, personas, ask_fn=ask, context=None, directions=None):
    """Returns {directions, critiques, totals} (totals: direction id -> sum of scores).
    `context` / `directions` are for the bias test only (vary the requester, fix the options)."""
    critiques, failed = [], []
    try:
        directions = directions or propose_directions(report, question, ask_fn, context)
    except Exception as e:  # no directions: the verified report must still be written
        print(f"  [panel] could not propose directions: {e}")
        return {"directions": [], "critiques": [], "totals": {},
                "failed_personas": [{"persona": "(directions)", "error": str(e)}]}
    for p in personas:
        try:
            critiques.append(critique(p, report, directions, ask_fn, context))
        except Exception as e:  # one failed persona must not sink the run
            failed.append({"persona": p["name"], "error": str(e)})
    totals = {d["id"]: sum(r["score"] for c in critiques for r in c["reviews"]
                           if r["direction"] == d["id"]) for d in directions}
    return {"directions": directions, "critiques": critiques, "totals": totals,
            "failed_personas": failed}
