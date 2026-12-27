import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import anthropic

from optimizer.audit import known_confidence
from optimizer.structure import zone_composition

TEMPLATE_CATEGORIES = ("redundant", "contradiction", "over_specified", "filler_phrase")

_TEXT_SUFFIXES = (".md", ".txt")

# Text files that live beside prompts but are not prompts themselves.
_SKIP_STEMS = {"license", "licence", "notice", "changelog"}

# Inside a .claude folder everything else is data: transcripts, tool output, pasted text, memory.
_CLAUDE_PROMPT_DIRS = {"rules", "skills", "agents", "commands"}

_RUBRIC = """You analyze a structured prompt file — a system prompt, agent instruction, skill definition, or CLAUDE.md — to find text that weakens it.

Unlike a conversational prompt, judge the file on its own: there is no response to compare against. Look for:
- redundant: an instruction stated more than once, or a section repeating what another section already says
- contradiction: two instructions that conflict or cannot both hold
- over_specified: instructions the model already applies by default (e.g., "write clean code", "be thorough")
- filler_phrase: words with no informational content (e.g., "please", "as an expert", "very important")

Return ONLY a JSON object with key "findings" (array). Each element:
{
  "category": "<one of: redundant, contradiction, over_specified, filler_phrase>",
  "excerpt": "<exact quoted text from the file, max 80 chars>",
  "suggestion": "<one sentence: how to fix>",
  "confidence": "<high|medium|low>"
}

If no issues found, return {"findings": []}."""


@dataclass
class TemplateResult:
    path: Path
    kind: str
    zone_scores: dict[str, float]
    findings: list[dict] = field(default_factory=list)
    word_count: int = 0
    audit_error: str | None = None


def classify_kind(path: Path) -> str:
    """Group a template file by the Claude config convention it belongs to."""
    parts = {part.lower() for part in path.parts}
    if path.name.lower() == "claude.md":
        return "claude_md"
    if "skills" in parts:
        return "skill"
    if "agents" in parts:
        return "agent"
    return "other"


def _is_prompt_file(path: Path) -> bool:
    parts = Path(os.path.abspath(path)).parts
    if ".claude" not in parts:
        return True
    below = parts[parts.index(".claude") + 1 :]
    return below == ("CLAUDE.md",) or below[0] in _CLAUDE_PROMPT_DIRS


def discover_templates(base_dir: Path) -> list[Path]:
    """Find template files (.md / .txt) under a directory, or the file itself."""
    base_dir = Path(base_dir)
    if not base_dir.exists():
        return []
    if base_dir.is_file():
        return [base_dir] if base_dir.suffix.lower() in _TEXT_SUFFIXES else []
    paths = [
        p
        for p in base_dir.rglob("*")
        if p.is_file()
        and p.suffix.lower() in _TEXT_SUFFIXES
        and p.stem.lower() not in _SKIP_STEMS
        and _is_prompt_file(p)
    ]
    return sorted(paths)


def _audit_template(client: anthropic.Anthropic, text: str, model: str) -> list[dict]:
    """Raises on API or parse failure so the caller can tell it from a clean file."""
    user_content = f"{_RUBRIC}\n\n---\n\nFILE CONTENTS:\n{text[:6000]}"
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
        f
        for f in result.get("findings", [])
        if f.get("category") in TEMPLATE_CATEGORIES
    ]


def analyze_templates(
    paths: list[Path],
    model: str = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001"),
    skip_audit: bool = False,
) -> list[TemplateResult]:
    client = (
        None
        if skip_audit
        else anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
    )
    results = []
    for path in paths:
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not text.strip():
            continue
        findings: list[dict] = []
        audit_error = None
        if not skip_audit:
            try:
                findings = _audit_template(client, text, model)
            except (
                json.JSONDecodeError,
                KeyError,
                IndexError,
                AttributeError,
                anthropic.APIError,
            ) as e:
                audit_error = f"{type(e).__name__}: {e}"
        for f in findings:
            f["source_file"] = str(path)
            f["confidence"] = known_confidence(f.get("confidence"))
        results.append(
            TemplateResult(
                path=path,
                kind=classify_kind(path),
                zone_scores=zone_composition(text),
                findings=findings,
                word_count=len(text.split()),
                audit_error=audit_error,
            )
        )
    return results
