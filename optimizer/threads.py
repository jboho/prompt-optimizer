import re
from dataclasses import dataclass
from pathlib import Path

from .loader import load_pairs_from_file

# "no" and friends count only when they open the message; mid-sentence they are ordinary words.
_CORRECTION_RE = re.compile(
    r"^\W*(no(?!\s+(problem|worries))|nope|wrong|incorrect|actually|wait|hold on)\b"
    r"|\bthat(?:'?s| is) (not|wrong|incorrect)\b",
    re.IGNORECASE,
)

_FILE_REF_RE = re.compile(r"[\w./-]+\.\w{1,6}|:\d+")

_VERBS = {
    "fix", "add", "update", "remove", "change", "create", "delete",
    "check", "run", "show", "get", "make", "write", "refactor",
    "move", "rename", "test", "build", "deploy", "revert", "open",
    "read", "edit", "push", "pull", "merge", "review",
}


@dataclass
class Thread:
    session_id: str
    turns: list[dict]
    turn_count: int
    opening_prompt: str
    has_correction: bool


@dataclass
class PromptFeatures:
    word_count: int
    has_file_ref: bool
    has_question: bool
    starts_with_verb: bool


def detect_correction(turns: list[dict]) -> bool:
    for turn in turns[1:]:
        if _CORRECTION_RE.search(turn.get("prompt", "")):
            return True
    return False


def extract_features(thread: Thread) -> PromptFeatures:
    text = thread.opening_prompt
    words = text.split()
    first = words[0].lower().rstrip(".,!?") if words else ""
    return PromptFeatures(
        word_count=len(words),
        has_file_ref=bool(_FILE_REF_RE.search(text)),
        has_question=text.strip().endswith("?"),
        starts_with_verb=first in _VERBS,
    )


def load_threads(transcripts_dir: Path) -> list[Thread]:
    threads = []
    for jsonl_file in sorted(transcripts_dir.rglob("*.jsonl")):
        pairs = load_pairs_from_file(jsonl_file, min_words=1)
        if not pairs:
            continue
        threads.append(Thread(
            session_id=jsonl_file.stem,
            turns=pairs,
            turn_count=len(pairs),
            opening_prompt=pairs[0]["prompt"],
            has_correction=detect_correction(pairs),
        ))
    return threads
