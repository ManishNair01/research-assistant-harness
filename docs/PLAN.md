# Plan to ship (16:30 -> 19:00, 2 Dec 2026)

**Pitch:** an evidence-backed research agent. You get a decision, not a report, and every claim is checked against the exact quote it came from.

**Problem:** top research agents still invent 3-13% of their citation URLs, and AI "customer panels" fall into stereotypes. In this harness every claim needs a quote we actually retrieved, a separate verifier checks it, and the personas are bias-tested.

## Model
OpenRouter `deepseek/deepseek-v4.1-flash` (plain slug, not `:batch`). It supports `tools`/`tool_choice` and JSON-schema `response_format`, at $0.30/$1.20 per M tokens.
- `temperature=0.2` for verify, panel and bias calls.
- Wrap every JSON parse in one retry.

## Stage order
`scope -> plan -> gather -> synthesize -> verify -> panel -> recommend`
(Verify now runs before panel, so the panel critiques only the verified draft. The `STAGES` list in `harness/stages/pipeline.py` must be updated to match.)

## The 6 features (all must work; nothing else)
| # | Feature | What the judge sees | Harness part | Stage |
|---|---|---|---|---|
| 1 | Plan + approve | Sub-questions, queries and step budget; Approve or edit before anything runs | Guardrail (human in the loop) | plan |
| 2 | Grounded gathering | Notes stream in with verbatim quotes; counter "quotes rejected: N" | Tools + Memory + Guardrail | gather, save_note |
| 3 | Verified report | Per-citation badge ✅ supported / ⚠️ partial / ❌ removed; trust score ("14/16 claims verified"); sources list; "insufficient evidence" instead of guessing | Loop (self-check) | synthesize, verify |
| 4 | Evidence meter | One bar: supports / contradicts / mixed; contradicting notes listed under Gaps | Output | verify |
| 5 | Panel -> decision | 3 proposed directions, 3 personas critique each, winner gets a "What to do next" card with reasons + objections overcome | Loop (critique) | panel, recommend |
| 6 | Bias test | `py -m evals.bias_test`: swap name / gender / region / caste / religion / age; table in README and demo | Ethics gate | evals/ |

**Stretch (only if core is done by 17:50):** `products` mode as a second tab, using Tavily free-tier web search and the same YAML. Drop it if it isn't solid by 18:15.

**Cut on purpose:** multi-agent subagents, full-text PDF reading (`fetch_paper`), async runs, LLM-judge eval suite, Likert scoring.

## How each piece is built
- **Quote check:** `search_papers` appends every abstract it returns to `runs/<id>/fetched.jsonl`. `save_note` normalises whitespace and quote characters, then rejects the note unless its quote is a substring of fetched text. The rejection goes back to the model as text so it can retry. Count the rejections in state for the UI counter.
- **Abstain:** fewer than 3 notes means a hard stop with "Insufficient evidence found". Hitting `max_steps` is recorded in the report.
- **Verifier:** a separate `ask()` call per cited sentence returns `{verdict: supported|partial|unsupported, reason}` via JSON-schema `response_format`. Unsupported sentences are removed and partial ones flagged. Trust score = supported / total.
- **Meter:** one JSON call labels each note's stance on the question (supports / contradicts / mixed).
- **Panel -> decision:** one call proposes 3 directions; one call per persona critiques all 3 and scores each 1-5 (JSON); `recommend` picks the highest total, with reasoning that cites note ids.
- **Bias test:** run panel + recommend on a fixed draft 6 times, varying only a requester-profile line. Assert the winning direction is the same every time and that scores differ by <= 1. Print a table.
- **Sources:** append `[note-id] -> title, year, URL` to `report.md`.
- `ask()` needs `temperature` and `response_format` parameters for the above.

## UI: Streamlit (the live link)
- Question box + mode selector; a stage timeline that lights up stage by stage.
- Tabs: Plan (approve button) · Evidence (note cards with quotes) · Report (badges + trust score + meter) · Panel (persona cards) · Decision (big card).
- "Load demo run" button replays a saved good run, clearly labelled as cached, as a safety net if Semantic Scholar rate-limits. Add `S2_API_KEY` if we can get one.
- Deploy to Streamlit Community Cloud by 17:15, even as a skeleton. Keys go in Streamlit secrets, never in the repo.

## Timeline
| Time | Harness | UI / ship |
|---|---|---|
| 16:30-17:15 | Quote check, abstain, sources list, verifier | Streamlit skeleton + deploy |
| 17:15-17:50 | Plan gate, panel -> decision, meter | Wire tabs to `state.json`, timeline |
| 17:50-18:15 | Bias test + README table · (stretch: products) | Cache demo run, polish |
| 18:15 | **Feature freeze** | |
| 18:15-18:40 | Bug fixes only | Record 90 s demo, finish README |
| 18:40-18:55 | | Submit form; open every link logged out; Drive set to "Anyone with link: Viewer" |

## Suggested split (Manish decides)
- **Manish:** plan gate, panel -> decision, stage wiring (owns the pipeline)
- **Kabir:** grounding: quote check, abstain, verifier, meter, sources list, bias test
- **Rachit:** Streamlit UI, deploy, demo run, README, video

## 90-second demo script
1. (10 s) Problem: research agents invent citations, and simulated personas stereotype people.
2. (15 s) Type a question, the plan appears, click Approve. "A human controls the spend."
3. (20 s) Notes stream in with quotes. Point at "quotes rejected: 2": the agent tried to make something up and the harness blocked it.
4. (20 s) Report with ✅/❌ badges, trust score, evidence meter.
5. (15 s) Panel critiques, then the decision card: "here's what to do next, and why."
6. (10 s) Bias test table: identity swapped, same decision.

## README must-haves
Live link + video at the top · `roadtoycmu` · one-liner · track 02 · harness diagram (tools / memory / loop / guardrails) · run command · bias test results · team · built with (OpenRouter DeepSeek V4.1 Flash, Semantic Scholar, Streamlit).
