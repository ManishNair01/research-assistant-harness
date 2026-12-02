"""Final report assembly: abstain report, run notes, and the sources list."""
import re
from harness.grounding import load_fetched, _same_source
from harness.meter import meter_line

MIN_NOTES = 3  # below this the run abstains instead of writing a report
CITE = re.compile(r"\[(note-\d+)\]")
HEADING = re.compile(r"^\s*(#+)\s")
GAPS = re.compile(r"^\s*(#+)\s*\**gaps\b", re.I)


def should_abstain(run, mode):
    """Called after gather. Returns the abstain record (also stored in run.data) or None."""
    need = int(mode.get("min_notes", MIN_NOTES))
    n = len(run.notes())
    if n >= need:
        return None
    return {"reason": f"found {n} grounded note(s); at least {need} are needed",
            "n_notes": n, "min_notes": need}


def _source_meta(note, fetched):
    for d in fetched:
        if _same_source(note["source_url"], d["url"], note["source_title"], d["title"]):
            return d
    return {}


def sources_section(run, text=None):
    """'## Sources' listing each paper once with the note ids that cite it.
    If text is given, only notes cited in it are listed; otherwise all notes."""
    notes = run.notes()
    if text is not None:
        cited = set(CITE.findall(text))
        notes = [n for n in notes if n["id"] in cited]
    if not notes:
        return "## Sources\nNo sources cited."
    fetched = load_fetched(run)
    papers = {}  # (title, url) -> [note ids], insertion order = first citation
    for n in notes:
        papers.setdefault((n["source_title"], n["source_url"]), []).append(n["id"])
    lines = ["## Sources"]
    for (title, url), ids in papers.items():
        year = _source_meta({"source_title": title, "source_url": url}, fetched).get("year")
        tag = ", ".join(f"[{i}]" for i in ids)
        lines.append(f"- {tag} {title}" + (f" ({year})" if year else "") + f". {url}")
    return "\n".join(lines)


def _run_notes(run):
    out = []
    if run.data.get("max_steps_hit"):
        out.append("- The gather step hit its step limit (max_steps) before the agent "
                   "finished, so coverage may be incomplete.")
    rej = run.data.get("quotes_rejected", 0)
    if rej:
        out.append(f"- {rej} quote(s) were rejected because they were not found verbatim "
                   "in the fetched source text.")
    return ("## Run notes\n" + "\n".join(out)) if out else ""


def _format_rec(rec):
    if isinstance(rec, str):
        return rec
    try:  # dict recommendations come from harness/recommend.py
        from harness.recommend import format_recommendation
        return format_recommendation(rec)
    except ImportError:
        return str(rec)


def abstain_report(run):
    a = run.data["abstain"]
    parts = [f"# Insufficient evidence found\n\n**Question:** {run.question}\n\n"
             f"The agent {a['reason']}, so it stopped instead of writing a report "
             "it could not back up."]
    if run.data.get("queries"):
        parts.append("## Searches run\n" + "\n".join(f"- {q}" for q in run.data["queries"]))
    notes = run.notes()
    if notes:
        parts.append("## What was found\n" + "\n".join(
            f"- [{n['id']}] {n['claim']} (\"{n['quote']}\")" for n in notes))
    parts += [_run_notes(run), sources_section(run)]
    return "\n\n".join(p for p in parts if p)


def _contradicting_block(run, meter):
    by_id = {n["id"]: n for n in run.notes()}
    ids = [i for i, s in meter.get("stances", {}).items()
           if s["stance"] == "contradicts" and i in by_id]
    if not ids:
        return ""
    return "**Contradicting evidence:**\n" + "\n".join(
        f"- [{i}] {by_id[i]['claim']} (\"{by_id[i]['quote']}\")" for i in ids)


def _with_meter(final, run):
    """Meter line under the report title; contradicting notes at the end of Gaps."""
    meter = run.data.get("meter")
    if not meter:
        return final
    lines = final.splitlines()
    at = 1 if lines and lines[0].lstrip().startswith("#") else 0
    lines[at:at] = ["", meter_line(meter), ""]
    block = _contradicting_block(run, meter)
    if block:
        gaps = next((i for i, l in enumerate(lines) if GAPS.match(l)), None)
        if gaps is None:
            lines += ["", "## Gaps", block]
        else:
            level = len(GAPS.match(lines[gaps]).group(1))
            end = next((j for j in range(gaps + 1, len(lines))
                        if (m := HEADING.match(lines[j])) and len(m.group(1)) <= level),
                       len(lines))
            lines[end:end] = ["", block, ""]
    return "\n".join(lines)


def build_report(run):
    """The report.md text for a finished (or abstained) run."""
    if run.data.get("abstain"):
        return abstain_report(run)
    final = _with_meter(run.data.get("final", ""), run)
    parts = [final]
    if "recommendation" in run.data:
        parts.append("## Recommendation\n" + _format_rec(run.data["recommendation"]))
    parts += [_run_notes(run), sources_section(run, final)]
    return "\n\n".join(p for p in parts if p)
