import re
import json
from pathlib import Path

MIN_WORD_COUNT = 6

_INJECTED_PREFIXES = (
    "Base directory for this skill:",
    "[Request interrupted",
    "# ",  # markdown header — skill files injected into user turn
    "Caveat:",
)

# Claude Code and editor extensions wrap what they insert in tags (slash commands, shell output,
# selected code, terminal output). Skip any tagged block, so that new tags are skipped too.
# <pasted_content> is the exception: it holds the user's own paste.
_TAGGED_RE = re.compile(r"<(?!pasted_content)[A-Za-z][\w-]*[\s/>]")

_IMAGE_RE = re.compile(r"\[Image[^\]]*\]", re.IGNORECASE)


def _text_blocks(content: str | list) -> list[str]:
    if isinstance(content, str):
        return [content.strip()]
    if not isinstance(content, list):
        return []
    return [
        b["text"].strip()
        for b in content
        if isinstance(b, dict) and b.get("type") == "text" and b.get("text")
    ]


def _is_tool_result(content: str | list) -> bool:
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content
    )


def _typed_prompt(obj: dict, blocks: list[str]) -> str | None:
    """The part a person typed; None for anything Claude Code, a script or a tool inserted."""
    origin = (obj.get("origin") or {}).get("kind")
    if obj.get("isMeta") or origin not in (None, "human"):
        return None
    if str(obj.get("entrypoint", "")).startswith("sdk"):
        return None
    if obj.get("promptSource") == "suggestion_accepted":
        return None
    text = " ".join(
        b for b in blocks if not b.startswith(_INJECTED_PREFIXES) and not _TAGGED_RE.match(b)
    )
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
    return _queued_as_user_lines(
        [e for e in entries if isinstance(e, dict) and not e.get("isSidechain")]
    )


def _queued_as_user_lines(entries: list[dict]) -> list[dict]:
    """A message typed while Claude is working is stored as an attachment, not a user line."""
    result = []
    for entry in entries:
        attachment = entry.get("attachment") or {}
        if (
            entry.get("type") == "attachment"
            and attachment.get("type") == "queued_command"
            and attachment.get("commandMode") == "prompt"
            and (attachment.get("origin") or {}).get("kind") == "human"
        ):
            message = {"content": attachment.get("prompt")}
            entry = {**entry, "type": "user", "queued": True, "origin": attachment["origin"], "message": message}
        result.append(entry)
    return result


def _ends_turn(obj: dict, blocks: list[str]) -> bool:
    """Whether this user line starts something new, so later replies belong elsewhere."""
    if obj.get("isCompactSummary"):
        return False
    if obj.get("origin"):
        return True
    text = " ".join(blocks)
    return bool(text) and not obj.get("isMeta") and not text.startswith("Base directory")


def load_pairs_from_file(path: Path, min_words: int = MIN_WORD_COUNT) -> list[dict]:
    turns: list[list] = []  # [prompt, replies]
    open_turn = False
    for obj in _read_entries(path):
        content = obj.get("message", {}).get("content", [])
        blocks = _text_blocks(content)
        if obj.get("type") == "user" and not _is_tool_result(content) and _ends_turn(obj, blocks):
            prompt = _typed_prompt(obj, blocks)
            unanswered = open_turn and not turns[-1][1]
            if unanswered and prompt == turns[-1][0]:
                continue  # one message stored twice
            if unanswered and prompt and obj.get("queued"):
                turns[-1][0] += "\n" + prompt
                continue
            open_turn = bool(prompt) and len(prompt.split()) >= min_words
            if open_turn:
                turns.append([prompt, []])
        elif obj.get("type") == "assistant" and open_turn and any(blocks):
            turns[-1][1].append(" ".join(blocks).strip())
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
