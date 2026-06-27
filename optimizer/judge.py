import json
import re
from collections.abc import Callable

_JSON_RE = re.compile(r"\{.*?\}", re.DOTALL)
_DIMENSIONS = ("vague_ask", "missing_context", "wall_of_text")

_RUBRIC = """You evaluate the opening prompt of a Claude Code conversation.

Score each dimension 0 (pass) or 1 (fail):

- vague_ask: No specific file, function, or concrete behavior named. The model has to guess what to work on.
- missing_context: The model would need to ask a clarifying question before attempting the task.
- wall_of_text: More background/context than instruction — the actual ask is buried.

Reply ONLY with JSON: {"vague_ask": 0|1, "missing_context": 0|1, "wall_of_text": 0|1}"""


def _parse(reply: str) -> dict:
    raw = reply.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]
    match = _JSON_RE.search(raw)
    if not match:
        return {d: 0 for d in _DIMENSIONS}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {d: 0 for d in _DIMENSIONS}
    return {d: max(0, min(1, int(data.get(d, 0)))) for d in _DIMENSIONS}


def judge_prompt(prompt: str, llm: Callable[[str], str] | None = None) -> dict:
    if llm is None:
        return {"vague_ask": 0, "missing_context": 0, "wall_of_text": 0, "skipped": True}
    reply = llm(f"{_RUBRIC}\n\nPrompt: {prompt}")
    scores = _parse(reply)
    scores["skipped"] = False
    return scores
