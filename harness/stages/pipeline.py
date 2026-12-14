"""The fixed pipeline. Each stage reads/writes the Run and checkpoints."""
import json, re
from harness.llm import ask, run_agent
from harness.tools import build_gather_tools
from harness.approval import request_approval
from harness.meter import evidence_meter
from harness.verifier import verify_draft
from harness.report import should_abstain, sources_section
from harness.panel import run_panel
from harness.recommend import recommend_next
from harness.feed import build_feed


def _lines(text):
    """One item per line, leading bullets/numbering removed."""
    return [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", l).strip()
            for l in text.splitlines() if l.strip()]


def scope(run, mode):
    """Instruction phase: what the run will research. Human approves the sub-questions."""
    system = ("You scope research questions. Reply with 2-4 sub-questions, one per line, "
              "no numbering or commentary.")

    def propose(feedback=""):
        user = run.question + (f"\n\nReviewer feedback on the previous attempt: {feedback}"
                               if feedback else "")
        return _lines(ask(system, user)), f"Question: {run.question}"

    subs, summary = propose()
    subs = request_approval(run, "scope", "Sub-questions (what this run will research)",
                            subs, summary=summary, regenerate=propose)
    run.checkpoint("scope", subquestions=subs)


def _int(value, default):
    """A count from model output, or `default` when it is not a number."""
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _parse_plan(text, subs):
    """Model output -> (queries, stop). Falls back to sub-questions if JSON is bad."""
    m = re.search(r"\{.*\}", text, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    raw = d.get("queries")
    queries = [q.strip() for q in raw if isinstance(q, str) and q.strip()] if isinstance(raw, list) else []
    stop = d.get("stop") if isinstance(d.get("stop"), dict) else {}
    stop = {"target_notes": _int(stop.get("target_notes"), 10),
            "max_searches": _int(stop.get("max_searches"), max(len(queries), 6))}
    return (queries or list(subs)), stop


def plan(run, mode):
    """Planning phase: concrete search queries + stop condition. Human approves."""
    subs = run.data["subquestions"]
    system = ("You plan a literature search. For the sub-questions given, write 1-2 concrete "
              "keyword search queries each (short, as you'd type into an academic search "
              "engine) and a stop condition. Reply with ONLY JSON: "
              '{"queries": ["..."], "stop": {"target_notes": 10, "max_searches": 8}}')
    state = {}

    def propose(feedback=""):
        user = "Sub-questions:\n" + "\n".join(subs) + (
            f"\n\nReviewer feedback on the previous plan: {feedback}" if feedback else "")
        queries, state["stop"] = _parse_plan(ask(system, user), subs)
        s = state["stop"]
        return queries, (f"Stop when {s['target_notes']} grounded notes are saved "
                         f"or after {s['max_searches']} searches.")

    queries, summary = propose()
    queries = request_approval(run, "plan", "Search plan (queries the agent will run)",
                               queries, summary=summary, regenerate=propose)
    run.checkpoint("plan", queries=queries, stop=state["stop"])


def gather(run, mode):
    tools, handlers = build_gather_tools(run)
    stop = run.data.get("stop", {"target_notes": 10, "max_searches": 8})
    system = ("You are a research gatherer. Run the APPROVED search queries with "
              "search_papers (you may refine them slightly), then save_note for each useful "
              "finding. Every note needs a verbatim quote. Stop and say DONE once "
              f"{stop['target_notes']} notes are saved or after {stop['max_searches']} searches.")
    user = ("Sub-questions:\n" + "\n".join(run.data["subquestions"]) +
            "\n\nApproved queries:\n" + "\n".join(run.data["queries"]))
    # each search usually takes a step plus note-saving steps; cap the loop accordingly
    out = run_agent(system, user, tools, handlers, max_steps=stop["max_searches"] * 2 + 4)
    abstain = should_abstain(run, mode)
    if abstain:
        print(f"  [gather] ABSTAIN: {abstain['reason']}")
    run.checkpoint("gather", n_notes=len(run.notes()), abstain=abstain,
                   max_steps_hit=(out == "(max_steps reached)"),
                   quotes_rejected=run.data.get("quotes_rejected", 0))


def synthesize(run, mode):
    notes = run.notes()
    ctx = "\n".join(f"[{n['id']}] QUOTE: \"{n['quote']}\"\n    (summary, not evidence: {n['claim']})"
                    for n in notes)
    system = (
        "Write the report using ONLY the notes provided; do not invent. Each note's QUOTE is the "
        "only evidence: a separate checker will compare every cited sentence against the cited "
        "quotes alone. Rules:\n"
        "1. A sentence that cites [note-id] may state ONLY what that note's quote says. Do not "
        "add details that are not in the quote (benchmark or dataset names, domains, numbers, "
        "causes, comparisons), even if the summary mentions them. Keep the quote's hedging.\n"
        "2. One finding per sentence, citation at the end, e.g. '... from 68% to 10% [note-1].' "
        "Do not merge findings from different notes into one sentence.\n"
        "3. Summary and Themes: findings only, every sentence cited. No advice or 'should'. "
        "Summary is 3-4 sentences covering only the most important findings; Themes covers all "
        "findings in detail. Never copy a sentence between Summary and Themes: if a finding "
        "appears in both, word it differently (still within its quote).\n"
        "4. Gaps and Recommended research direction: your own reasoning about what the notes do "
        "NOT show and what to study next. Write these WITHOUT [note-id] citations. Statements "
        "about what is missing ('the notes do not report X') are never cited. If you must "
        "restate a finding there, give it its own sentence that follows rule 1; never put a "
        "finding and a missing-evidence statement in the same sentence.\n"
        "If notes don't cover something, say so in Gaps.")
    draft = ask(system, f"Template:\n{mode['report_template']}\n\nQuestion: {run.question}\n\nNotes:\n{ctx}",
                max_tokens=6000)
    run.checkpoint("synthesize", draft=draft)


def panel(run, mode):
    """Propose 3 directions from the VERIFIED report; each persona scores + critiques them."""
    report = run.data.get("final")
    if not report:
        print("  [panel] no verified report; skipped")
        run.checkpoint("panel", directions=[], critiques=[], totals={}, failed_personas=[])
        return
    result = run_panel(report, run.question, mode["panel"])
    print(f"  [panel] {len(result['critiques'])}/{len(mode['panel'])} personas; "
          f"totals {result['totals']}")
    run.checkpoint("panel", **result)


def verify(run, mode):
    """Separate-pass citation check; unsupported sentences removed, partial ones flagged."""
    final, results, stats = verify_draft(run.data["draft"], run.notes())
    flagged = [r for r in results if r["verdict"] != "supported"]
    print(f"  [verify] {stats['trust']}; removed {stats['unsupported']}")
    meter = evidence_meter(run.question, run.notes())
    print(f"  [meter] {meter['counts']} -> {meter['overall']}")
    run.checkpoint("verify", final=final, verdicts=results, flagged=flagged, trust=stats,
                   meter=meter, sources=sources_section(run, final))


def recommend(run, mode):
    """Winning direction (by panel score) + a 'what to do next' card grounded in the report."""
    rec = recommend_next(run.data.get("final", ""), run.question, run.data,
                         {n["id"] for n in run.notes()})
    print(f"  [recommend] {rec['status']}"
          + (f": {rec['direction']['title']}" if "direction" in rec else ""))
    run.checkpoint("recommend", recommendation=rec)


def skim(run, mode):
    """Skim feed: one card per source from grounded, non-unsupported notes. Finite (15 max)."""
    feed = build_feed(run, mode)
    print(f"  [skim] {len(feed['cards'])} cards; dropped {feed['dropped_unsupported_notes']} "
          "unsupported notes")
    run.checkpoint("skim", feed_cards=len(feed["cards"]))


def map_stage(run, mode):
    """Constellation atlas: embed notes, link similar ones, cluster into concepts, PCA to 3D.
    Writes runs/<id>/graph.json. Never fails the run: on error the graph is just missing."""
    try:
        from harness.atlas import write_atlas
        path, g = write_atlas(run.dir)
        print(f"  [map] {g['status']}: {g['stats']} -> {path}")
        run.checkpoint("map", atlas={"status": g["status"], "stats": g["stats"],
                                     "method": g.get("method", g.get("message", ""))})
    except Exception as e:
        print(f"  [map] failed: {type(e).__name__}: {e}")
        run.checkpoint("map", atlas={"status": "failed", "error": f"{type(e).__name__}: {e}"})


map_stage.__name__ = "map"  # main.py keys checkpoints by __name__; avoid shadowing builtin map

STAGES = [scope, plan, gather, synthesize, verify, map_stage, panel, recommend, skim]
