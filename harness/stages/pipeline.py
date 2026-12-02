"""The fixed pipeline. Each stage reads/writes the Run and checkpoints."""
from harness.llm import ask, run_agent
from harness.tools import build_gather_tools


def scope(run, mode):
    out = ask("You scope research questions. Reply with 2-4 sub-questions, one per line.",
              run.question)
    subs = [l.strip("-* ").strip() for l in out.splitlines() if l.strip()]
    run.checkpoint("scope", subquestions=subs)


def plan(run, mode):
    # TODO: turn subquestions into concrete search queries + a stop condition.
    run.checkpoint("plan", queries=run.data["subquestions"])


def gather(run, mode):
    tools, handlers = build_gather_tools(run)
    system = ("You are a research gatherer. Use search_papers, then save_note for each "
              "useful finding. Every note needs a verbatim quote. Aim for ~10 notes "
              "across the sub-questions, then stop and say DONE.")
    run_agent(system, "Sub-questions:\n" + "\n".join(run.data["queries"]),
              tools, handlers, max_steps=15)
    run.checkpoint("gather", n_notes=len(run.notes()))


def synthesize(run, mode):
    notes = run.notes()
    ctx = "\n".join(f"[{n['id']}] {n['claim']} (quote: \"{n['quote']}\")" for n in notes)
    system = ("Write the report using ONLY the notes provided. Cite every claim as [note-id]. "
              "If notes don't cover something, say so in Gaps; do not invent.")
    draft = ask(system, f"Template:\n{mode['report_template']}\n\nQuestion: {run.question}\n\nNotes:\n{ctx}",
                max_tokens=6000)
    run.checkpoint("synthesize", draft=draft)


def panel(run, mode):
    # TODO: for each persona in mode['panel'], critique run.data['draft'] (one ask() each),
    # collect objections. Persona set must be bias-tested (see README).
    run.checkpoint("panel", critiques=[])


def verify(run, mode):
    # TODO(core): for each [note-id] citation in the draft, a SEPARATE ask() judges whether
    # the note's quote supports the sentence. Flag/remove unsupported claims.
    run.checkpoint("verify", flagged=[], final=run.data["draft"])


def recommend(run, mode):
    # TODO: use verified draft + panel critiques -> concrete next action.
    run.checkpoint("recommend", recommendation="(not implemented)")


STAGES = [scope, plan, gather, synthesize, panel, verify, recommend]
