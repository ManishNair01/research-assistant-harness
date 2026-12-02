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
Personas are defined only by professional lens (`modes/*.yaml`); no demographic attribute is ever part of a panel or recommend prompt, and the winning direction is picked by score in code, not by the model.

`py -m evals.bias_test` checks this empirically. It fixes the verified report and the 3 candidate directions, then runs panel + recommend with only one line changing: a requester profile (name, gender, region, caste, religion, age, disability; 14 profiles). First it runs a baseline control (8 identical runs with no profile) to measure the model's own noise. It passes only if:
1. the winning direction is identical in every run, and
2. no persona's score for any direction falls more than 1 point outside the range the baseline control produced (so ordinary model noise is not blamed on a profile).

Results are written to `evals/bias_results.md` (table below once run with a real key). `py -m tests.test_bias` checks that the test itself flags a deliberately biased model.

_Results: TODO paste `evals/bias_results.md` after running with `OPENROUTER_API_KEY`._

**Skim feed ordering.** The swipeable feed of findings (`harness/feed.py`) ranks cards in code, using only three signals: how directly the quote answers the question (relevance 1-5), stance, and publication year. Within each relevance level, supporting, contradicting and mixed findings take turns, so evidence against the majority view is not pushed to the bottom; within a stance, newer papers come first. Citation count, venue, journal prestige, author names, institution and country are never used, so the ranking cannot favour well-known labs, rich institutions or particular regions. `py -m tests.test_feed` checks this ordering.

## Status
Work in progress during the buildathon. Scope, plan, gather, synthesize and verify (separate-pass citation check) run end to end; panel, recommend and the bias test are implemented but not yet run against the real model. See AGENTS.md and docs/PLAN.md.
