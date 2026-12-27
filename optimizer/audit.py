import json
import os
import anthropic

CATEGORIES = ("filler_phrase", "redundant_context", "over_specified", "ignored_instruction")

_RUBRIC = """You analyze Claude Code conversation pairs to find unnecessary text in user prompts.

For the PROMPT below, identify specific text that could be removed or shortened without changing the quality or meaning of the RESPONSE.

Categories:
- filler_phrase: Polite openers or intent signals with no informational content (e.g., "Please", "I need you to", "Make sure to", "As an expert")
- redundant_context: Information the model already knows or that duplicates earlier context
- over_specified: Instructions the model applies by default (e.g., "write clean code", "don't break existing tests", "be thorough")
- ignored_instruction: A directive in the prompt that does not appear to have shaped the response

Return ONLY a JSON object with key "findings" (array). Each element:
{
  "category": "<one of the four above>",
  "excerpt": "<exact quoted text from the prompt, max 60 chars>",
  "suggestion": "<one sentence: how to remove or rewrite>",
  "confidence": "<high|medium|low>"
}

If no issues found, return {"findings": []}."""


class ConfigurationError(Exception):
    pass


def require_api_key() -> None:
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise ConfigurationError("ANTHROPIC_API_KEY is not set. Add it to .env, or skip the LLM audit.")


def known_confidence(value: object) -> str:
    """The model writes this field, and it is shown as Markdown, so allow only the known values."""
    return value if value in ("high", "medium", "low") else "low"


def _usable(finding: object) -> bool:
    return (
        isinstance(finding, dict)
        and finding.get("category") in CATEGORIES
        and isinstance(finding.get("excerpt"), str)
        and isinstance(finding.get("suggestion"), str)
    )


class AuditFailure(Exception):
    def __init__(self, prompt: str, cause: Exception) -> None:
        self.prompt = prompt
        self.cause = cause
        super().__init__(f"audit failed for prompt {prompt[:60]!r}: {type(cause).__name__}: {cause}")


def _audit_pair(client: anthropic.Anthropic, pair: dict, model: str) -> list[dict]:
    prompt_text = pair["prompt"]
    user_content = f"{_RUBRIC}\n\n---\n\nPROMPT:\n{prompt_text}\n\nRESPONSE:\n{pair['response'][:600]}"
    try:
        msg = client.messages.create(
            model=model,
            max_tokens=1024,
            messages=[{"role": "user", "content": user_content}],
        )
        raw = msg.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0]
        result = json.loads(raw)
        return [
            {**f, "confidence": known_confidence(f.get("confidence")), "source_prompt": prompt_text}
            for f in result.get("findings", [])
            if _usable(f)
        ]
    except (json.JSONDecodeError, KeyError, IndexError, AttributeError, anthropic.APIError) as e:
        raise AuditFailure(prompt_text, e) from e


def audit_pairs(
    pairs: list[dict], model: str = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
) -> tuple[list[dict], list[AuditFailure]]:
    client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
    seen: set[str] = set()
    all_findings = []
    failures = []
    for pair in pairs:
        try:
            pair_findings = _audit_pair(client, pair, model)
        except AuditFailure as e:
            failures.append(e)
            continue
        for f in pair_findings:
            key = f.get("category", "") + f.get("excerpt", "")
            if key not in seen:
                seen.add(key)
                all_findings.append(f)
    return all_findings, failures
