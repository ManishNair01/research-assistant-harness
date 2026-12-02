# Research Assistant Harness

roadtoycmu

- **Team:** Bablu Badmash
- **Members:** Rachit Arora, Manish Nair, Kabir Anand
- **Track:** 02 Research

_Live link and demo video: coming before 7:00 PM._

## What it does
Give it a research question; it gathers papers, writes a cited literature review with gaps, has a simulated expert panel critique it, verifies every citation against saved notes, and recommends a research direction.

## How the harness works
Tools (Semantic Scholar search, note saving), memory (notes + checkpoints on disk), a tool-use loop, and guardrails (verbatim-quote notes, notes-only synthesis, verifier pass). Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Contributor/agent context: [AGENTS.md](AGENTS.md).

## Run it
```
py -m pip install -r requirements.txt
copy .env.example .env      # add OPENROUTER_API_KEY (optional S2_API_KEY)
py main.py "your research question" papers
```

## Built with
Python, OpenRouter (OpenAI-compatible SDK), Semantic Scholar Graph API, httpx, PyYAML.

## Bias check
TODO: documented before submission.

## Status
Work in progress during the buildathon. See AGENTS.md for what is done and what is stubbed.
