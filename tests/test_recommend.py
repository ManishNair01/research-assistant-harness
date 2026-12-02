"""Offline test for recommend logic with a fake LLM. Run: py -m tests.test_recommend"""
import json
from harness.recommend import recommend_next, pick_winner

D = [{"id": i, "title": f"D{i}", "rationale": "r"} for i in (1, 2, 3)]


def crit(name, scores):
    return {"persona": name, "reviews": [{"direction": i, "score": s, "objection": "o", "strength": "s"}
                                         for i, s in zip((1, 2, 3), scores)]}


C = [crit("A", [3, 5, 2]), crit("B", [3, 4, 2])]
panel = {"directions": D, "critiques": C, "totals": {1: 6, 2: 9, 3: 4}}


def fake(system, user, **kw):
    assert "D2" in user and "Chosen direction: D2" in user
    return json.dumps({"reasons": ["Strong evidence [note-1] and made-up [note-99]"],
                       "objections_overcome": ["o"], "next_steps": ["do x"], "caveats": []})


r = recommend_next("report", "q", panel, {"note-1"}, fake)
assert r["status"] == "ok" and r["direction"]["id"] == 2 and r["total"] == 9 and r["max_total"] == 10
assert "note-99" not in r["reasons"][0] and "[note-1]" in r["reasons"][0]

# tie on total -> higher worst-case score wins (D1: 5+1, D2: 3+3)
tie = [crit("A", [5, 3, 1]), crit("B", [1, 3, 1])]
assert pick_winner(D, tie, {1: 6, 2: 6, 3: 2})["id"] == 2

# no panel feedback -> honest abstain, no LLM call
assert recommend_next("r", "q", {"directions": [], "critiques": []}, set(), None)["status"] == "insufficient"

# write-up fails twice -> winner still reported
r = recommend_next("report", "q", panel, set(), lambda *a, **k: "not json")
assert r["status"] == "partial" and r["direction"]["id"] == 2
print("recommend tests passed")
