"""Inputs that used to stop a run, and duplicate notes. Run: py -m tests.test_robustness   (no network)"""
import io, json, tempfile
from types import SimpleNamespace as NS

import harness.llm as llm
from harness.console import safe_output
from harness.panel import run_panel
from harness.recommend import recommend_next
from harness.stages.pipeline import _parse_plan
from harness.state import Run

# 1. a character the Windows code page lacks, with output redirected
raw = io.BytesIO()
stream = io.TextIOWrapper(raw, encoding="cp1252")
safe_output(stream)
print("recall ≥ 90% 中", file=stream, flush=True)
assert "recall ≥ 90% 中" in raw.getvalue().decode("utf-8")
safe_output(io.StringIO())  # streams without reconfigure() are left alone

# 2. the panel never returns valid JSON for the directions
panel = run_panel("report", "q", [{"name": "A", "brief": "x"}], ask_fn=lambda *a, **k: "not json")
assert panel["directions"] == [] and panel["critiques"] == [] and panel["totals"] == {}, panel
assert panel["failed_personas"], "the failure must be recorded, not hidden"
assert recommend_next("report", "q", panel, set())["status"] == "insufficient"

# 3. the model calls a tool with no arguments
class Msg:
    def __init__(self, content, calls=None):
        self.content, self.tool_calls = content, calls

    def model_dump(self, **kw):
        return {"role": "assistant", "content": self.content or ""}

replies = [Msg(None, [NS(id="c1", function=NS(name="ping", arguments=None))]), Msg("DONE")]
llm._client = NS(chat=NS(completions=NS(create=lambda **kw: NS(choices=[NS(message=replies.pop(0))]))))
assert llm.run_agent("s", "u", [], {"ping": lambda: "pong"}) == "DONE"

# 4. the plan puts words (or the wrong shape) where numbers belong
queries, stop = _parse_plan('{"queries": ["a"], "stop": {"target_notes": "about ten", "max_searches": null}}', ["s"])
assert queries == ["a"] and stop == {"target_notes": 10, "max_searches": 6}, stop
queries, stop = _parse_plan('{"queries": "a", "stop": "soon"}', ["s"])
assert queries == ["s"] and stop == {"target_notes": 10, "max_searches": 6}, (queries, stop)
assert _parse_plan('{"queries": ["a"], "stop": {"target_notes": "12", "max_searches": 8}}', ["s"])[1] == \
    {"target_notes": 12, "max_searches": 8}

# 5. a rerun of gather saves the same quote again
run = Run("q", "papers", tempfile.mkdtemp())
first = run.add_note("claim", "the same quote", "u1", "T", "high")
again = Run("q", "papers", run.dir).add_note("reworded claim", "the same quote", "u1", "T", "low")
assert again == first and len(run.notes()) == 1, run.notes()
assert run.add_note("c", "the same quote", "u2", "Other", "high")["id"] == "note-2"  # another paper still counts

# 6. a review leaves out its objection or strength
directions = json.dumps({"directions": [{"title": x, "rationale": "r"} for x in "abc"]})
bare = json.dumps({"reviews": [{"direction": i, "score": 3} for i in (1, 2, 3)]})
panel = run_panel("report", "q", [{"name": "A", "brief": "x"}],
                  ask_fn=lambda system, *a, **k: bare if "review panel" in system else directions)
assert panel["critiques"] == [] and panel["failed_personas"][0]["persona"] == "A", panel
assert recommend_next("report", "q", panel, set())["status"] == "insufficient"

print("robustness tests passed")
