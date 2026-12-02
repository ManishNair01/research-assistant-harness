# Architecture

**Agent = model + harness.** The model is an LLM via OpenRouter; this repo is the harness: tools, memory, loop, guardrails.

## Pipeline
```
question + mode
  -> scope        2-4 sub-questions                            [HUMAN APPROVAL]
  -> plan         concrete queries + step budget               [HUMAN APPROVAL]
  -> gather       tool loop: search_papers -> save_note        (notes on disk; quote must be in fetched text)
                  <3 notes = hard stop "Insufficient evidence found"
  -> synthesize   report from NOTES ONLY, cites [note-id], sources list appended
  -> verify       per cited sentence: supported/partial/unsupported (JSON); trust score; evidence meter
  -> panel        propose 3 directions; each persona critiques + scores 1-5 (JSON)                   (TODO)
  -> recommend    highest total wins; "What to do next" card citing note ids                         (TODO)
```
A checkpoint (`runs/<id>/state.json`) is written after every stage; `python main.py "<q>" papers runs/<id>` resumes.

## Parts
| Part | File | Role |
|---|---|---|
| Tools | `harness/tools.py` | `search_papers` (Semantic Scholar), `save_note` |
| Loop | `harness/llm.py` | `run_agent`: model -> tools -> results -> repeat, capped by `max_steps` |
| Memory | `harness/state.py` | `notes.jsonl` (grounded findings) + `state.json` (stage artifacts) |
| Guardrails | pipeline + tools | verbatim-quote notes, notes-only synthesis, verifier pass, bias test, human approval before spend/publish |
| Approval | `harness/approval.py` | human gate after scope + plan: approve / edit / regenerate with feedback / quit; logged in `state.json` `approvals` (`HARNESS_AUTO_APPROVE=1` or no TTY = logged as `auto`) |
| Modes | `modes/*.yaml` | sources, persona panel, report template |
| UI | `app.py` (TODO) | Streamlit: stage timeline; tabs Plan / Evidence / Report / Panel / Decision; cached demo run |

## Grounding (the hard part)
1. A claim is only saved with a verbatim quote and source (`save_note`).
2. `search_papers` logs every abstract to `runs/<id>/fetched.jsonl`; `save_note` normalises whitespace/quotes and rejects quotes that are not substrings of the cited paper's fetched text (also: ellipses, <25 chars, wrong paper); the saved quote is the source's exact wording. Rejections go back to the model as text and are counted for the UI.
3. Synthesis sees only notes and must cite `[note-id]`.
4. TODO: a separate verifier call (temperature 0.2, JSON schema) judges each (sentence, quote) pair; unsupported sentences are removed, partial ones flagged. Trust score = supported / total.
5. Fewer than 3 notes (`min_notes` in the mode YAML overrides) means abstain: `state.json` gets `abstain`, the pipeline stops after gather and `report.md` says "Insufficient evidence found" with what was searched and found. Hitting `max_steps` and rejected quotes are listed under `## Run notes`.
6. Evidence meter (`harness/meter.py`, in verify): one JSON call labels each note's quote supports / contradicts / mixed relative to the question; >=60% one way = "mostly ...", else "mixed". Skipped notes stay unlabelled, never guessed. Stored as `state.json` `meter` (`counts`, `overall`, `stances` by note id); `report.md` shows a meter line under the title and lists contradicting notes under Gaps.
7. `report.md` ends with `## Sources`: each cited paper once, with its note ids, year and URL (`harness/report.py`).

## Modes
`papers`: academic sources; panel = skeptical methodologist, domain expert, industry practitioner; template = literature review + gaps.
`products`: web sources; panel = budget buyer, power user, switcher; template = landscape + recommended action. Config only; needs a web search tool (Tavily). Stretch goal only, see docs/PLAN.md.

## Bias testing (TODO)
Personas are defined by role and needs, never by protected traits. Planned eval (`py -m evals.bias_test`): run panel + recommend on a fixed draft 6 times, varying only a requester-profile line (name / gender / region / caste / religion / age). Assert the same winning direction every time and per-direction scores within 1. Results table goes in the README.
