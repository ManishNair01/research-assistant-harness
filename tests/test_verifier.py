"""Run: py -m tests.test_verifier   (no network; the judge is stubbed)"""
from harness.console import safe_output
from harness.verifier import verify_draft

safe_output()  # the report under test contains a warning sign

NOTES = [{"id": "note-1", "quote": "q1", "source_title": "T1", "source_url": "u1"},
         {"id": "note-2", "quote": "q2", "source_title": "T2", "source_url": "u2"}]
DRAFT = """# Title

## Summary
RAG cuts errors by 70% [note-1]. It also fixes everything [note-2]. Half true claim [note-1][note-2].
- Bullet one is good [note-1].
- Bullet two is made up [note-9].
- The notes do not cover cost.
"""
VERDICT = {"RAG cuts": "supported", "It also": "unsupported", "Half true": "partial"}


def judge(sentence, cited, notes):
    for k, v in VERDICT.items():
        if k in sentence:
            return {"verdict": v, "reason": "stub"}
    return {"verdict": "supported", "reason": "stub"}


final, results, stats = verify_draft(DRAFT, NOTES, judge=judge)
print(final)
assert "fixes everything" not in final, "unsupported sentence must be removed"
assert "made up" not in final, "citation to an unknown note must be removed"
assert "partially supported" in final
assert "RAG cuts errors by 70% [note-1]." in final
assert "- Bullet one" in final and "- The notes do not cover cost." in final
assert "# Title" in final and "## Summary" in final
assert (stats["total"], stats["supported"], stats["unsupported"], stats["partial"]) == (5, 2, 2, 1), stats
assert "## Sources" not in final, "sources are added once, by harness/report.py"
print("OK", stats)
