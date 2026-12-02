"""The fixed pipeline. Each stage reads/writes the Run and checkpoints."""
import json, re
from harness.llm import ask, run_agent
from harness.tools import build_gather_tools
from harness.approval import request_approval
from harness.meter import evidence_meter
from harness.verifier import verify_draft
from harness.report import should_abstain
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


def _parse_plan(text, subs):
    """Model output -> (queries, stop). Falls back to sub-questions if JSON is bad."""
    m = re.search(r"\{.*\}", text, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    queries = [q.strip() for q in d.get("queries", []) if isinstance(q, str) and q.strip()]
    stop = d.get("stop") or {}
    stop = {"target_notes": int(stop.get("target_notes", 10)),
            "max_searches": int(stop.get("max_searches", max(len(queries), 6)))}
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
    ctx = "\n".join(f"[{n['id']}] {n['claim']} (quote: \"{n['quote']}\")" for n in notes)
    system = ("Write the report using ONLY the notes provided. Cite every claim as [note-id]. "
              "If notes don't cover something, say so in Gaps; do not invent.")
    draft = ask(system, f"Template:\n{mode['report_template']}\n\nQuestion: {run.question}\n\nNotes:\n{ctx}",
                max_tokens=6000)
    run.checkpoint("synthesize", draft=draft)


def panel(run, mode):
    # TODO: for each persona in mode['panel'], critique the VERIFIED draft run.data['final'] (one ask() each),
    # collect objections. Persona set must be bias-tested (see README).
    run.checkpoint("panel", critiques=[])


def verify(run, mode):
    """Separate-pass citation check; unsupported sentences removed, partial ones flagged."""
    final, results, stats = verify_draft(run.data["draft"], run.notes())
    flagged = [r for r in results if r["verdict"] != "supported"]
    print(f"  [verify] {stats['trust']}; removed {stats['unsupported']}")
    meter = evidence_meter(run.question, run.notes())
    print(f"  [meter] {meter['counts']} -> {meter['overall']}")
    run.checkpoint("verify", final=final, verdicts=results, flagged=flagged, trust=stats,
                   meter=meter)


def recommend(run, mode):
    # TODO: use verified draft + panel critiques -> concrete next action.
    run.checkpoint("recommend", recommendation="(not implemented)")


def skim(run, mode):
    """Skim feed: one card per source from grounded, non-unsupported notes. Finite (15 max)."""
    feed = build_feed(run, mode)
    print(f"  [skim] {len(feed['cards'])} cards; dropped {feed['dropped_unsupported_notes']} "
          "unsupported notes")
    run.checkpoint("skim", feed_cards=len(feed["cards"]))


STAGES = [scope, plan, gather, synthesize, verify, panel, recommend, skim]
