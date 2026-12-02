# Architecture

**Agent = model + harness.** The model is an LLM via OpenRouter; this repo is the harness: tools, memory, loop, guardrails.

## Pipeline
```
question + mode
  -> scope        2-4 sub-questions                            [HUMAN APPROVAL]
  -> plan         concrete queries + stop condition            [HUMAN APPROVAL]
  -> gather       tool loop: search_papers -> save_note        (notes on disk)
  -> synthesize   report from NOTES ONLY, cites [note-id]
  -> panel        persona critiques of the draft               (TODO)
  -> verify       separate pass: does note quote support claim? (TODO, core)
  -> recommend    next action from verified draft + critiques  (TODO)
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

## Grounding (the hard part)
1. A claim is only saved with a verbatim quote and source (`save_note`).
2. TODO: reject quotes that are not substrings of text actually fetched.
3. Synthesis sees only notes and must cite `[note-id]`.
4. TODO: a separate verifier call judges each (sentence, quote) pair; unsupported claims are flagged and removed, not kept.

## Modes
`papers`: academic sources; panel = skeptical methodologist, domain expert, industry practitioner; template = literature review + gaps.
`products`: web sources; panel = budget buyer, power user, switcher; template = landscape + recommended action. Config only; needs a web search tool.

## Bias testing (TODO)
Personas are defined by role and needs, never by protected traits. Planned eval: run the panel/critique with identical content while varying names or attributes tied to gender, caste, religion, region, age, disability, and assert critiques and recommendations do not change materially. Results go in the README.
