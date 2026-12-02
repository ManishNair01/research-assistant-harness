"""Offline test for the panel logic with a fake LLM. Run: py -m tests.test_panel"""
import json
from harness.panel import run_panel

PERSONAS = [{"name": "A", "brief": "x"}, {"name": "B", "brief": "y"}]


def fake_ask(system, user, **kw):
    if "propose exactly 3" in system:
        return json.dumps({"directions": [{"title": f"D{i}", "rationale": "r"} for i in (1, 2, 3)]})
    return json.dumps({"reviews": [{"direction": i, "score": i, "objection": "o", "strength": "s"}
                                   for i in (3, 1, 2)]})


r = run_panel("report", "q", PERSONAS, fake_ask)
assert len(r["directions"]) == 3 and len(r["critiques"]) == 2
assert r["totals"] == {1: 2, 2: 4, 3: 6}, r["totals"]

calls = {"n": 0}
def flaky(system, user, **kw):  # bad JSON once, then fine -> retry works
    calls["n"] += 1
    return "nope" if calls["n"] == 1 else fake_ask(system, user, **kw)
assert len(run_panel("report", "q", PERSONAS, flaky)["directions"]) == 3

def bad_scores(system, user, **kw):  # out-of-range score on every try -> persona dropped, run survives
    if "propose exactly 3" in system:
        return fake_ask(system, user)
    return json.dumps({"reviews": [{"direction": i, "score": 9, "objection": "", "strength": ""}
                                   for i in (1, 2, 3)]})
r = run_panel("report", "q", PERSONAS, bad_scores)
assert r["critiques"] == [] and len(r["failed_personas"]) == 2
print("panel tests passed")
