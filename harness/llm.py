"""Thin Claude wrapper + the generic tool-use loop."""
import os, json
import anthropic
from dotenv import load_dotenv

load_dotenv()
MODEL = os.getenv("HARNESS_MODEL", "claude-sonnet-5-5")
_client = None


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def text_of(resp) -> str:
    return "".join(b.text for b in resp.content if b.type == "text")


def ask(system: str, user: str, max_tokens: int = 4000) -> str:
    """Single-shot call, no tools."""
    r = client().messages.create(
        model=MODEL, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": user}])
    return text_of(r)


def run_agent(system, user, tools, handlers, max_steps=12, max_tokens=4000):
    """THE LOOP: call model -> run requested tools -> feed results back,
    until the model stops asking for tools or max_steps is hit.
    tools: list of Anthropic tool schemas. handlers: {name: fn(**input)->str}.
    """
    messages = [{"role": "user", "content": user}]
    for step in range(max_steps):
        r = client().messages.create(
            model=MODEL, max_tokens=max_tokens, system=system,
            tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            return text_of(r)
        results = []
        for b in r.content:
            if b.type != "tool_use":
                continue
            try:
                out = handlers[b.name](**b.input)
            except Exception as e:  # tool errors go back to the model, not crash
                out = f"ERROR: {e}"
            print(f"  [tool] {b.name}({json.dumps(b.input)[:80]})")
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": str(out)})
        messages.append({"role": "user", "content": results})
    return "(max_steps reached)"  # TODO: guardrail - surface this in the report
