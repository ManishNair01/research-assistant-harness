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
`scope -> plan -> gather -> synthesize -> panel -> verify -> recommend`
- `harness/llm.py`: `ask()` single call; `run_agent()` the tool-use loop.
- `harness/tools.py`: tool schemas + handlers (`search_papers`, `save_note`).
- `harness/state.py`: `Run` = notes.jsonl + checkpoint (state.json) after each stage; resumable.
- `harness/stages/pipeline.py`: the stages. `STAGES` list defines order.
- `main.py`: CLI entry.

## Conventions
- Python 3.11, run with `py` on this Windows machine. Deps in `requirements.txt` (openai, httpx, pyyaml, python-dotenv).
- LLM via OpenRouter (OpenAI-compatible `openai` SDK). Model from `HARNESS_MODEL` (OpenRouter id, must support tool calling). Key: `OPENROUTER_API_KEY`.
- Notes are the only source of truth for the report: `{id, claim, quote, source_url, source_title, confidence}`. Synthesis cites `[note-id]`.
- New behaviour per mode goes in YAML, not in new code paths.
- Tool errors are returned to the model as text, never crash the run.
- Write files with UTF-8 explicitly.

## Status
Done: loop, state/checkpoints, `search_papers`, `save_note`, scope, plan, gather, synthesize, human approval gates on scope + plan (`harness/approval.py`).
Stubs (TODO in code): panel, verify, recommend.
Next (in order): quote-substring check in `save_note` -> separate verifier pass -> panel critiques -> recommendation -> full-text `fetch_paper` -> bias test -> Streamlit live link -> products mode.
Not yet verified end to end (no `OPENROUTER_API_KEY` was available when scaffolded).

## Environment notes
- arXiv API was unreachable from this machine (403 / TLS resets), so Semantic Scholar is used. Unauthenticated S2 gets 429s; set optional `S2_API_KEY`.
- `runs/` is gitignored (run output).
