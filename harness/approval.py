"""Human-in-the-loop approval gate.

A stage proposes a list of items (sub-questions, search queries, ...). A human
approves, edits, or asks for a regeneration with feedback before the run goes on.
Every decision is recorded in run.data["approvals"] so the report shows who signed off.

Non-interactive runs (no TTY, or HARNESS_AUTO_APPROVE=1) auto-approve and record
that explicitly as "auto", never as a human approval.
"""
import os, sys, time


def _interactive():
    return os.getenv("HARNESS_AUTO_APPROVE") != "1" and sys.stdin.isatty()


def _show(title, summary, items):
    print(f"\n--- APPROVAL NEEDED: {title} ---")
    if summary:
        print(summary)
    for i, it in enumerate(items, 1):
        print(f"  {i}. {it}")


def _read_lines():
    print("Enter one item per line; empty line to finish:")
    lines = []
    while True:
        l = input("> ").strip()
        if not l:
            return lines
        lines.append(l)


def request_approval(run, stage, title, items, summary="", regenerate=None):
    """Returns the approved item list. `regenerate(feedback) -> (items, summary)`
    lets the human ask the model for a new proposal."""
    log = run.data.setdefault("approvals", [])
    if not _interactive():
        log.append({"stage": stage, "decision": "auto", "items": items, "at": time.time()})
        print(f"[approval] {stage}: auto-approved (non-interactive)")
        return items

    while True:
        _show(title, summary, items)
        choice = input("[a]pprove  [e]dit  [r]egenerate with feedback  [q]uit > ").strip().lower()
        if choice in ("a", "approve", ""):
            log.append({"stage": stage, "decision": "approved", "items": items, "at": time.time()})
            return items
        if choice in ("e", "edit"):
            new = _read_lines()
            if new:
                log.append({"stage": stage, "decision": "edited", "before": items,
                            "items": new, "at": time.time()})
                items = new  # show again so the human confirms the edited version
            continue
        if choice in ("r", "regenerate") and regenerate:
            feedback = input("Feedback for the model: ").strip()
            log.append({"stage": stage, "decision": "regenerate", "feedback": feedback,
                        "rejected": items, "at": time.time()})
            items, summary = regenerate(feedback)
            continue
        if choice in ("q", "quit"):
            # Earlier stages are checkpointed; resume with: python main.py "<q>" <mode> <run_dir>
            raise SystemExit(f"Stopped by human at {stage}. Resume from {run.dir}")
        print("Unrecognised choice.")
