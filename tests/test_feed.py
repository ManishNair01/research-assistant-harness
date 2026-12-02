"""Offline test for the Skim feed with a fake LLM. Run: py -m tests.test_feed"""
import json, shutil, tempfile
from harness.state import Run
from harness import feed as F

tmp = tempfile.mkdtemp()
run = Run("Does spaced repetition improve exam scores?", "papers", tmp)
N = [("A spaced-repetition group improved scores by 12%", "Students using spaced repetition scored 12% higher on the final exam", "u1", "high"),
     ("weaker A note", "Retention was higher after spaced repetition in a second cohort", "u1", "low"),
     ("No effect found", "We found no significant effect of spacing on exam performance", "u2", "medium"),
     ("Unsupported claim", "Spacing was associated with sleep quality in a small sample", "u3", "high"),
     ("Uncited but grounded", "Massed practice produced better short-term recall than spacing", "u4", "medium")]
for claim, quote, url, conf in N:
    run.add_note(claim, quote, url, f"Paper {url}", conf)
with (run.dir / "fetched.jsonl").open("w", encoding="utf-8") as f:
    for u, y in (("u1", 2021), ("u2", 2023), ("u3", 2019), ("u4", 2024)):
        f.write(json.dumps({"url": u, "title": u, "year": y, "text": "x"}) + "\n")
run.data["verdicts"] = [
    {"sentence": "s", "cited": ["note-1", "note-2"], "verdict": "supported"},
    {"sentence": "s", "cited": ["note-3"], "verdict": "partial"},
    {"sentence": "s", "cited": ["note-4"], "verdict": "unsupported"}]


def fake(system, user, **kw):
    assert "Does spaced repetition" in user and "sleep quality" not in user  # dropped note never sent
    out = []
    for cid in [l.split(": ")[1] for l in user.splitlines() if "card_id:" in l]:
        out.append({"card_id": cid, "hook": f"Hook for {cid}", "stance": "supports", "relevance": 4})
    out[0]["hook"] = "Spaced repetition boosted scores by 40%"  # invented number -> guard
    out[1]["stance"] = "contradicts"
    return json.dumps({"cards": out})


feed = F.build_feed(run, None, fake)
cards = feed["cards"]
by_note = {c["note_id"]: c for c in cards}
assert set(by_note) == {"note-1", "note-3", "note-5"}, by_note.keys()  # 1 per source, unsupported dropped
assert feed["dropped_unsupported_notes"] == 1
assert by_note["note-1"]["verdict"] == "supported" and by_note["note-3"]["verdict"] == "partial"
assert by_note["note-5"]["verdict"] == "grounded"
assert "40" not in by_note["note-1"]["hook"] and by_note["note-1"]["hook_fallback"]
assert by_note["note-1"]["year"] == 2021
stances = [c["stance"] for c in cards]
assert "contradicts" in stances[:2], stances  # not buried at the end
assert (run.dir / "feed.json").exists()

# guard unit checks
n = {"quote": "accuracy rose to 91.5% in 2020", "claim": "accuracy 91.5%"}
assert F.safe_hook("Accuracy reached 91.5%", n) == ("Accuracy reached 91.5%", False)
assert F.safe_hook("Accuracy reached 95%", n) == ("accuracy 91.5%", True)
assert F.safe_hook("x 7", {"quote": "q", "claim": "c 9"}) == ("q", True)

# ordering: higher relevance first, stances interleaved within a tier, newest first
oc = F.order_cards([{"card_id": f"card-{i}", "relevance": r, "stance": s, "year": y}
                    for i, (r, s, y) in enumerate([(5, "supports", 2020), (5, "supports", 2022),
                                                   (5, "contradicts", 2019), (2, "supports", 2024)])])
assert [c["card_id"] for c in oc] == ["card-1", "card-2", "card-0", "card-3"], oc

# cap
many = [{"card_id": f"card-{i}", "relevance": 3, "stance": "mixed", "year": 2000} for i in range(30)]
assert len(F.order_cards(many)) == 30  # ordering keeps all; build_feed slices to MAX_CARDS

# actions -> memory + starring
assert F.record_action(run, "card-99", "save").startswith("ERROR")
assert F.record_action(run, by_note["note-3"]["card_id"], "fly").startswith("ERROR")
assert F.record_action(run, by_note["note-3"]["card_id"], "save") == "ok"
assert F.record_action(run, by_note["note-3"]["card_id"], "save") == "ok"
assert run.data["starred"] == ["note-3"]
assert len((run.dir / "feed_actions.jsonl").read_text(encoding="utf-8").splitlines()) == 2
assert Run.resume(tmp).data["starred"] == ["note-3"]
assert [n["id"] for n in F.starred_notes(run)] == ["note-3"]

# LLM failure -> hooks fall back to claims, stance 'unclear', no crash
run2 = Run(run.question, "papers", tempfile.mkdtemp())
run2.add_note("Claim only", "Quote with no digits here at all", "u9", "P", "high")
f2 = F.build_feed(run2, None, lambda *a, **k: "not json")
assert f2["cards"][0]["hook"] == "Claim only" and f2["cards"][0]["stance"] == "unclear"

# starred notes reach the decision write-up
from harness.recommend import recommend_next
D = [{"id": i, "title": f"D{i}", "rationale": "r"} for i in (1, 2)]
C = [{"persona": "A", "reviews": [{"direction": 1, "score": 4, "objection": "o", "strength": "s"},
                                  {"direction": 2, "score": 2, "objection": "o", "strength": "s"}]}]
seen = {}
def fake_rec(system, user, **kw):
    seen["user"] = user
    return json.dumps({"reasons": ["r [note-3]"], "objections_overcome": [], "next_steps": ["n"], "caveats": []})
r = recommend_next("rep", "q", {"directions": D, "critiques": C, "totals": {"1": 4, "2": 2}},
                   {"note-3"}, fake_rec, starred=F.starred_notes(run))
assert r["status"] == "ok" and r["direction"]["id"] == 1  # str keys after resume still work
assert "[note-3]" in seen["user"] and "starred" in seen["user"] and r["starred"] == ["note-3"]
shutil.rmtree(tmp, ignore_errors=True)
print("feed tests passed")
