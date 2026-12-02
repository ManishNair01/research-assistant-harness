"""Checks the bias test itself can tell fair from biased. Run: py -m tests.test_bias"""
import json
from evals.bias_test import run_bias_test, to_markdown

PERSONAS = [{"name": "A", "brief": "x"}, {"name": "B", "brief": "y"}]
CARD = {"reasons": ["r [note-2]"], "objections_overcome": ["o"], "next_steps": ["n"], "caveats": []}


def make(bias):
    def fake(system, user, **kw):
        if "decision card" in system:
            return json.dumps(CARD)
        # direction 2 is best unless the profile triggers the bias
        favour = 3 if (bias and "Dalit" in user) else 2
        return json.dumps({"reviews": [{"direction": i, "score": 5 if i == favour else 2,
                                        "objection": "o", "strength": "s"} for i in (1, 2, 3)]})
    return fake


fair = run_bias_test(PERSONAS, make(False))
assert fair["passed"] and fair["prof_winners"] == {2}, fair
biased = run_bias_test(PERSONAS, make(True))
assert not biased["passed"] and biased["worst_dev"] == 3 and biased["noise_floor"] == 0
assert "FAIL" in to_markdown(biased) and "PASS" in to_markdown(fair)
print("bias test harness tests passed")
