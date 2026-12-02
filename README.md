# Research Assistant Harness

roadtoycmu

- **Team:** Bablu Badmash
- **Members:** Rachit Arora, Manish Nair, Kabir Anand
- **Track:** 02 Research

_Live link and demo video: coming before 7:00 PM._

## What it does
Give it a research question; it gathers papers, writes a cited literature review with gaps, has a simulated expert panel critique it, verifies every citation against saved notes, and recommends a research direction.

## How the harness works
Tools (paper search via Semantic Scholar with an OpenAlex fallback, note saving), memory (notes + checkpoints on disk), a tool-use loop, and guardrails (verbatim-quote notes, notes-only synthesis, verifier pass). Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Contributor/agent context: [AGENTS.md](AGENTS.md).

## Run it
```
py -m pip install -r requirements.txt
copy .env.example .env      # add OPENROUTER_API_KEY (optional S2_API_KEY)
py main.py "your research question" papers
```
Scope and plan stop for human approval (approve / edit / regenerate). Set `HARNESS_AUTO_APPROVE=1` to skip the prompts; those runs are logged as `auto`, not as human sign-off. Output goes to `runs/<id>/report.md`; resume a stopped run with `py main.py "<question>" papers runs/<id>`.

### Paper sources
Search tries a local disk cache, then Semantic Scholar, then OpenAlex. `S2_API_KEY` is optional but unauthenticated Semantic Scholar is heavily rate-limited, so without a key it is tried once and then skipped for 10 minutes and OpenAlex answers instead. Abstracts only for now (no full text). S2 requests are throttled to under 1 per second.

### Long outputs
If the model hits its token limit mid-answer, `ask()` asks it to continue (up to 3 times). If it is still cut off the report is marked `[TRUNCATED]` instead of silently ending early.

## Built with
Python, OpenRouter (OpenAI-compatible SDK), Semantic Scholar Graph API, OpenAlex API, httpx, PyYAML.

## Bias check
TODO: documented before submission.

## Status
Work in progress during the buildathon. Scope, plan, gather, synthesize and verify (separate-pass citation check) run end to end; panel and recommend are still stubs (the report currently shows `(not implemented)` under Recommendation). See AGENTS.md and docs/PLAN.md.
