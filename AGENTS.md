# AGENTS.md

Context for any AI coding agent working in this repo. Read `RTY-BRIEF.md` first; its rules override everything here.

## Project
Research harness for RTY Buildathon #2 (track 02 Research, team Bablu Badmash). roadtoycmu.
User gives a research question and picks a mode. The agent gathers sources, writes a cited report from saved notes only, has a simulated persona panel critique it, verifies every citation, then recommends a next action.
Primary mode: `papers` (Semantic Scholar). Secondary: `products` (config only, built last).
Deadline: everything shipped by 7:00 PM on 2 Dec 2026. Prefer a working end-to-end demo over features.

## Hard rules (from the brief)
- Never edit, rename or delete `RTY-BRIEF.md`. Never rewrite, squash or force-push the start commit `6ea216e`.
- `README.md` must always contain the word `roadtoycmu`, and the live link + demo video link go at its top before 7 PM.
- No API keys or secrets in the repo. Use env vars; keep `.env.example` current.
- Never invent sources, quotes, data or results. If unsure, the agent says so.
- Anything that spends money, posts publicly or changes real data must ask a human first.
- Bias: personas and any ranking/scoring of people must not vary by gender, caste, religion, race, region, age, disability. A bias test must exist and be documented in the README.

## Architecture (see docs/ARCHITECTURE.md)
One fixed pipeline, pluggable per-mode config in `modes/*.yaml` (data, not code):
`scope -> plan -> gather -> synthesize -> verify -> panel -> recommend` (verify before panel)
- `harness/llm.py`: `ask()` single call; `run_agent()` the tool-use loop.
- `harness/tools.py`: tool schemas + handlers (`search_papers`, `save_note`).
- `harness/state.py`: `Run` = notes.jsonl + checkpoint (state.json) after each stage; resumable.
- `harness/stages/pipeline.py`: the stages. `STAGES` list defines order.
- `main.py`: CLI entry.

## Conventions
- Python 3.11, run with `py` on this Windows machine. Deps in `requirements.txt` (openai, httpx, pyyaml, python-dotenv, streamlit).
- LLM via OpenRouter (OpenAI-compatible `openai` SDK). Model from `HARNESS_MODEL` (OpenRouter id, must support tool calling). Key: `OPENROUTER_API_KEY`.
- Default model `deepseek/deepseek-v4.1-flash` (plain slug, never `:batch`). Supports tool calling and JSON-schema `response_format`. Use `temperature=0.2` for verify/panel/bias calls and retry every JSON parse once.
- UI is Streamlit (the live link). Keys go in Streamlit secrets.
- Notes are the only source of truth for the report: `{id, claim, quote, source_url, source_title, confidence}`. Synthesis cites `[note-id]`.
- New behaviour per mode goes in YAML, not in new code paths.
- Tool errors are returned to the model as text, never crash the run.
- Write files with UTF-8 explicitly.

## Status
Done: loop, state/checkpoints, `search_papers`, `save_note`, scope, plan, gather, synthesize, verify (`harness/verifier.py`, per-sentence verdicts, `py -m tests.test_verifier`), human approval gates on scope + plan (`harness/approval.py`), quote check in `save_note` (`harness/grounding.py`; rejections -> `runs/<id>/rejected.jsonl` + `state.json` `quotes_rejected`), abstain (<3 notes -> hard stop, "Insufficient evidence found" report) + `## Run notes` + `## Sources` in `report.md` (`harness/report.py`), evidence meter (`harness/meter.py`, runs in verify; `state.json` `meter`; contradicting notes under Gaps).
Constellation view: stage `map` (after verify) = `harness/atlas.py` (embeddings -> kNN links -> clusters -> PCA 3D, writes `runs/<id>/graph.json`; `py -m tests.test_atlas`). `pages/constellation.py` (Streamlit route /constellation) renders `ui/constellation/constellation.js`; prefers the run's graph.json, else builds the atlas live without LLM, else keyword graph `harness/graph.py`. Bloom note: with the composer the clear colour is sRGB-encoded twice, so the bg is pre-linearised (`#010102`).
Stubs (TODO in code): panel, recommend.
**Shipping plan: `docs/PLAN.md`** (6 features, timeline, split, demo script). Feature freeze 18:15.
Next (in order): panel -> decision (3 directions, persona scores 1-5) -> bias test (`evals/bias_test.py`) -> Streamlit live link. Stretch: products mode (Tavily).
Cut: full-text `fetch_paper`, subagents, async runs, LLM-judge evals, Likert scoring.
Not yet verified end to end (no `OPENROUTER_API_KEY` was available when scaffolded).

## Environment notes
- arXiv API was unreachable from this machine (403 / TLS resets), so Semantic Scholar is used. Unauthenticated S2 gets 429s; set optional `S2_API_KEY`.
- `runs/` is gitignored (run output).
