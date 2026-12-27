import re
import json
from pathlib import Path

MIN_WORD_COUNT = 6

_INJECTED_PREFIXES = (
    "Base directory for this skill:",
    "[Request interrupted",
    "<system-reminder>",
    "# ",  # markdown header — skill files injected into user turn
    "<command-",
    "<local-command-",
    "<bash-",
    "<task-notification",
    "Caveat:",
)

_IMAGE_RE = re.compile(r"\[Image[^\]]*\]", re.IGNORECASE)


def _text_of(content: str | list) -> str:
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    blocks = [b for b in content if isinstance(b, dict)]
    return " ".join(b["text"] for b in blocks if b.get("type") == "text" and b.get("text")).strip()


def _is_tool_result(content: str | list) -> bool:
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content
    )


def _typed_prompt(obj: dict, text: str) -> str | None:
    """The text, if a person typed it; None for anything Claude Code or a tool inserted."""
    origin = (obj.get("origin") or {}).get("kind")
    if obj.get("isMeta") or obj.get("isCompactSummary") or origin not in (None, "human"):
        return None
    if text.startswith(_INJECTED_PREFIXES):
        return None
    return _IMAGE_RE.sub("", text).strip() or None


def _read_entries(path: Path) -> list[dict]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    entries = []
    for line in lines:
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return [e for e in entries if isinstance(e, dict) and not e.get("isSidechain")]


def _ends_turn(obj: dict, text: str) -> bool:
    """Whether this user line starts something new, so later replies belong elsewhere."""
    if obj.get("origin"):
        return True
    return bool(text) and not obj.get("isMeta") and not text.startswith(("<system-reminder>", "Base directory"))


def load_pairs_from_file(path: Path, min_words: int = MIN_WORD_COUNT) -> list[dict]:
    turns: list[tuple[str, list[str]]] = []
    open_turn = False
    for obj in _read_entries(path):
        content = obj.get("message", {}).get("content", [])
        text = _text_of(content)
        if obj.get("type") == "user" and not _is_tool_result(content) and _ends_turn(obj, text):
            prompt = _typed_prompt(obj, text)
            open_turn = bool(prompt) and len(prompt.split()) >= min_words
            if open_turn:
                turns.append((prompt, []))
        elif obj.get("type") == "assistant" and open_turn and text:
            turns[-1][1].append(text)
    return [{"prompt": p, "response": "\n".join(r)} for p, r in turns if r]


def load_all_pairs(transcripts_dir: Path) -> list[dict]:
    if not transcripts_dir.exists():
        return []
    pairs = []
    for jsonl_file in transcripts_dir.rglob("*.jsonl"):
        pairs.extend(load_pairs_from_file(jsonl_file))
    return pairs


def load_history_prompts(history_file: Path) -> list[str]:
    if not history_file.exists():
        return []
    prompts = []
    try:
        lines = history_file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        text = obj.get("display", "").strip()
        text = _IMAGE_RE.sub("", text).strip()
        if text and len(text.split()) >= MIN_WORD_COUNT:
            prompts.append(text)
    return prompts
