"""Thin OpenRouter wrapper (OpenAI-compatible API) + the generic tool-use loop."""
import os, json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
MODEL = os.getenv("HARNESS_MODEL", "deepseek/deepseek-v4.1-flash")
_client = None


def client():
    global _client
    if _client is None:
        _client = OpenAI(base_url="https://openrouter.ai/api/v1",
                         api_key=os.environ["OPENROUTER_API_KEY"])
    return _client


def _to_openai_tools(tools):
    """tools.py keeps schemas as {name, description, input_schema}; convert here."""
    return [{"type": "function", "function": {
        "name": t["name"], "description": t["description"],
        "parameters": t["input_schema"]}} for t in tools]


def ask(system: str, user: str, max_tokens: int = 4000, max_continuations: int = 3,
        temperature: float | None = None, response_format: dict | None = None,
        reasoning: dict | None = None) -> str:
    """Single-shot call, no tools. If the model hits max_tokens, keep asking it to
    continue (up to max_continuations times) so output is never silently cut off.

    temperature: e.g. 0.2 for verify / panel / bias calls.
    response_format: e.g. {"type": "json_schema", "json_schema": {...}} for structured
    output. reasoning: OpenRouter reasoning setting, e.g. {"effort": "low"}.
    JSON calls are NOT continued (stitched halves would be invalid JSON); a
    cutoff raises ValueError so the caller's one JSON retry can handle it."""
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    extra = {}
    if temperature is not None:
        extra["temperature"] = temperature
    if response_format is not None:
        extra["response_format"] = response_format
    if reasoning is not None:
        # OpenRouter reasoning control, e.g. {"effort": "low"}. Reasoning tokens count
        # against max_tokens on DeepSeek V4.1 Flash and vary a lot (seen 700-3300 for one call).
        extra["extra_body"] = {"reasoning": reasoning}
    text = ""
    for _ in range(max_continuations + 1):
        r = client().chat.completions.create(model=MODEL, max_tokens=max_tokens,
                                             messages=messages, **extra)
        choice = r.choices[0]
        part = choice.message.content or ""
        text += part
        if choice.finish_reason != "length":
            return text
        if response_format is not None:
            raise ValueError("ask(): JSON output hit max_tokens; raise max_tokens or retry")
        messages += [{"role": "assistant", "content": part},
                     {"role": "user", "content": "Continue exactly where you stopped. "
                      "Do not repeat anything or add preamble."}]
    print("  [warn] ask(): output still truncated after continuations")
    return text + "\n\n[TRUNCATED: model output hit the token limit]"


def run_agent(system, user, tools, handlers, max_steps=12, max_tokens=4000):
    """THE LOOP: call model -> run requested tools -> feed results back,
    until the model stops asking for tools or max_steps is hit.
    tools: list of tool schemas. handlers: {name: fn(**input)->str}.
    """
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    oa_tools = _to_openai_tools(tools)
    for step in range(max_steps):
        r = client().chat.completions.create(
            model=MODEL, max_tokens=max_tokens, tools=oa_tools, messages=messages)
        msg = r.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))
        if not msg.tool_calls:
            return msg.content or ""
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
                out = handlers[tc.function.name](**args)
            except Exception as e:  # tool errors go back to the model, not crash
                out = f"ERROR: {e}"
            print(f"  [tool] {tc.function.name}({(tc.function.arguments or '')[:80]})")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": str(out)})
    print("  [warn] run_agent: max_steps reached before the model finished")
    return "(max_steps reached)"
