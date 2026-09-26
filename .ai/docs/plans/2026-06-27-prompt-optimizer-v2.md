# Prompt Optimizer v2 Implementation Plan

> **Execution:** hand off to the `run-plan` skill to implement this task-by-task (fresh subagent per task + spec/quality review). Steps use `- [ ]` checkboxes for tracking.

**Goal:** Pivot from pair-level redundancy analysis to thread-level "what works" analysis — group sessions by conversation thread, detect corrections, let the user rate threads good/bad with a note, and surface prompt-pattern correlations with confidence intervals.

**Architecture:** Four new backend modules (`threads.py`, `judge.py`, `insights.py` in `optimizer/`; extended `_state.py` in `dashboard/`) feed two new Streamlit tabs (Rate Threads, Insights). Thread grouping reuses the existing `load_pairs_from_file` loader. LLM judge is optional and injectable — works fully offline. DataFrame-backed correlation uses pandas already in requirements.

**Tech stack:** Python 3.11, existing `anthropic`, `pandas`, `streamlit`, `pytest`. No new dependencies.

> **Scope note:** This plan covers thread analysis only. Template prompt support (auto-discovery of `~/.claude/` files, `optimizer/templates.py`, Templates tab) is a separate Plan 2.

---

## File Map

| File | Change | Responsibility |
|---|---|---|
| `optimizer/threads.py` | Create | Thread dataclass, load_threads, detect_correction, extract_features |
| `optimizer/judge.py` | Create | LLM-as-judge (optional), tolerant JSON parsing |
| `optimizer/insights.py` | Create | DataFrame builder, correlation_summary, confidence_interval |
| `dashboard/_state.py` | Modify | thread_ratings.json persistence (load/save) |
| `dashboard/app.py` | Modify | Rate Threads tab, Insights tab, updated session state, updated main() |
| `tests/test_threads.py` | Create | Thread grouping, correction detection, feature extraction |
| `tests/test_judge.py` | Create | Judge with mock LLM, skipped-when-None, tolerant parsing |
| `tests/test_insights.py` | Create | DataFrame construction, CI math, correlation_summary |
| `tests/test_state.py` | Modify | Thread rating load/save tests appended |

---

## Task 1: `optimizer/threads.py`

**Files:**
- Create: `optimizer/threads.py`
- Create: `tests/test_threads.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_threads.py
import json
import pytest
from optimizer.threads import (
    Thread,
    PromptFeatures,
    detect_correction,
    extract_features,
    load_threads,
)

CORRECTION_TURNS = [
    {"prompt": "fix the bug in src/app.py", "response": "Fixed."},
    {"prompt": "no that's wrong, try again", "response": "Apologies, here's the fix."},
]

CLEAN_TURNS = [
    {"prompt": "add a test for the loader", "response": "Done."},
    {"prompt": "looks good, commit it", "response": "Committed."},
]


def test_detect_correction_finds_correction():
    assert detect_correction(CORRECTION_TURNS) is True


def test_detect_correction_no_correction():
    assert detect_correction(CLEAN_TURNS) is False


def test_detect_correction_single_turn():
    assert detect_correction([{"prompt": "fix it", "response": "done"}]) is False


def test_extract_features_has_file_ref():
    t = Thread("id", [], 0, "fix the bug in src/app.py line 42", False)
    f = extract_features(t)
    assert f.has_file_ref is True


def test_extract_features_no_file_ref():
    t = Thread("id", [], 0, "fix the thing please", False)
    f = extract_features(t)
    assert f.has_file_ref is False


def test_extract_features_has_question():
    t = Thread("id", [], 0, "can you add a test for this?", False)
    f = extract_features(t)
    assert f.has_question is True


def test_extract_features_no_question():
    t = Thread("id", [], 0, "add a test for the loader", False)
    f = extract_features(t)
    assert f.has_question is False


def test_extract_features_word_count():
    t = Thread("id", [], 0, "fix the bug please", False)
    f = extract_features(t)
    assert f.word_count == 4


def test_extract_features_starts_with_verb():
    t = Thread("id", [], 0, "fix the thing", False)
    f = extract_features(t)
    assert f.starts_with_verb is True


def test_extract_features_not_starts_with_verb():
    t = Thread("id", [], 0, "the thing is broken", False)
    f = extract_features(t)
    assert f.starts_with_verb is False


def test_load_threads_groups_by_file(tmp_path):
    session = tmp_path / "abc123.jsonl"
    lines = [
        json.dumps({"type": "user", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "fix the bug in src/app.py please"}]}}),
        json.dumps({"type": "assistant", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "Fixed."}]}}),
        json.dumps({"type": "user", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "also check the tests please"}]}}),
        json.dumps({"type": "assistant", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "Tests look good."}]}}),
    ]
    session.write_text("\n".join(lines))
    threads = load_threads(tmp_path)
    assert len(threads) == 1
    assert threads[0].session_id == "abc123"
    assert threads[0].turn_count == 2
    assert threads[0].opening_prompt == "fix the bug in src/app.py please"


def test_load_threads_empty_dir(tmp_path):
    assert load_threads(tmp_path) == []


def test_load_threads_skips_empty_files(tmp_path):
    (tmp_path / "empty.jsonl").write_text("")
    assert load_threads(tmp_path) == []


def test_load_threads_sets_has_correction(tmp_path):
    session = tmp_path / "sess.jsonl"
    lines = [
        json.dumps({"type": "user", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "fix the bug in src/app.py please"}]}}),
        json.dumps({"type": "assistant", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "Fixed."}]}}),
        json.dumps({"type": "user", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "no that is wrong try again"}]}}),
        json.dumps({"type": "assistant", "isSidechain": False,
                    "message": {"content": [{"type": "text", "text": "OK let me retry."}]}}),
    ]
    session.write_text("\n".join(lines))
    threads = load_threads(tmp_path)
    assert threads[0].has_correction is True
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
cd /Users/jboho/Code/prompt-optimizer
python -m pytest tests/test_threads.py -v
```

Expected: `ImportError: cannot import name 'Thread' from 'optimizer.threads'` (module does not exist yet).

- [ ] **Step 3: Implement `optimizer/threads.py`**

```python
import re
from dataclasses import dataclass
from pathlib import Path

from .loader import load_pairs_from_file

_CORRECTION_RE = re.compile(
    r"\b(no[,.]?|nope|wrong|incorrect|that'?s not|actually|wait|hold on)\b",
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
        pairs = load_pairs_from_file(jsonl_file)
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
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
python -m pytest tests/test_threads.py -v
```

Expected: all 13 tests pass.

- [ ] **Step 5: Run full suite — no regressions**

```bash
python -m pytest tests/ -q 2>&1 | tail -3
```

Expected: `56 passed`.

- [ ] **Step 6: Commit**

```bash
git add optimizer/threads.py tests/test_threads.py
git commit -m "feat(threads): add Thread dataclass, load_threads, detect_correction, extract_features"
```

---

## Task 2: `optimizer/judge.py`

**Files:**
- Create: `optimizer/judge.py`
- Create: `tests/test_judge.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_judge.py
import pytest
from optimizer.judge import judge_prompt


def test_judge_skips_when_no_llm():
    result = judge_prompt("fix the bug", llm=None)
    assert result["skipped"] is True
    assert "vague_ask" in result
    assert "missing_context" in result
    assert "wall_of_text" in result


def test_judge_returns_binary_dimensions():
    llm = lambda _: '{"vague_ask": 1, "missing_context": 0, "wall_of_text": 0}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["skipped"] is False
    assert result["vague_ask"] == 1
    assert result["missing_context"] == 0
    assert result["wall_of_text"] == 0


def test_judge_handles_code_fenced_response():
    llm = lambda _: '```json\n{"vague_ask": 0, "missing_context": 1, "wall_of_text": 0}\n```'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["missing_context"] == 1
    assert result["skipped"] is False


def test_judge_handles_malformed_response():
    llm = lambda _: "not json at all"
    result = judge_prompt("fix the thing", llm=llm)
    assert result["vague_ask"] == 0
    assert result["missing_context"] == 0
    assert result["wall_of_text"] == 0
    assert result["skipped"] is False


def test_judge_clamps_high_values():
    llm = lambda _: '{"vague_ask": 5, "missing_context": 0, "wall_of_text": 0}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["vague_ask"] == 1


def test_judge_clamps_negative_values():
    llm = lambda _: '{"vague_ask": 0, "missing_context": -1, "wall_of_text": 0}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["missing_context"] == 0


def test_judge_handles_missing_dimensions():
    llm = lambda _: '{"vague_ask": 1}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["missing_context"] == 0
    assert result["wall_of_text"] == 0
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
python -m pytest tests/test_judge.py -v
```

Expected: `ImportError: cannot import name 'judge_prompt' from 'optimizer.judge'`.

- [ ] **Step 3: Implement `optimizer/judge.py`**

```python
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
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
python -m pytest tests/test_judge.py -v
```

Expected: all 7 tests pass.

- [ ] **Step 5: Run full suite — no regressions**

```bash
python -m pytest tests/ -q 2>&1 | tail -3
```

Expected: `63 passed`.

- [ ] **Step 6: Commit**

```bash
git add optimizer/judge.py tests/test_judge.py
git commit -m "feat(judge): add optional LLM-as-judge for opening prompt failure dimensions"
```

---

## Task 3: `optimizer/insights.py`

**Files:**
- Create: `optimizer/insights.py`
- Create: `tests/test_insights.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_insights.py
import pytest
from optimizer.insights import build_dataframe, confidence_interval, correlation_summary
from optimizer.threads import Thread


def _thread(sid, turn_count=2, has_correction=False, opening="fix the thing"):
    return Thread(
        session_id=sid,
        turns=[{"prompt": opening, "response": "ok"}] * turn_count,
        turn_count=turn_count,
        opening_prompt=opening,
        has_correction=has_correction,
    )


THREADS = [
    _thread("a", turn_count=2),
    _thread("b", turn_count=5, has_correction=True),
    _thread("c", turn_count=1),
]

RATINGS = {
    "a": {"rating": "good", "note": ""},
    "b": {"rating": "bad", "note": "kept correcting"},
    "c": {"rating": "good", "note": ""},
}

JUDGE = {
    "a": {"vague_ask": 0, "missing_context": 0, "wall_of_text": 0, "skipped": False},
    "b": {"vague_ask": 1, "missing_context": 0, "wall_of_text": 0, "skipped": False},
    "c": {"vague_ask": 0, "missing_context": 0, "wall_of_text": 0, "skipped": False},
}


def test_build_dataframe_only_includes_rated():
    unrated = _thread("z")
    df = build_dataframe(THREADS + [unrated], RATINGS, JUDGE)
    assert len(df) == 3
    assert "z" not in df["session_id"].values


def test_build_dataframe_required_columns():
    df = build_dataframe(THREADS, RATINGS, JUDGE)
    for col in [
        "session_id", "turn_count", "rating", "note", "has_correction",
        "word_count", "has_file_ref", "has_question", "starts_with_verb",
        "vague_ask", "missing_context", "wall_of_text",
    ]:
        assert col in df.columns, f"missing column: {col}"


def test_build_dataframe_turn_count_correct():
    df = build_dataframe(THREADS, RATINGS, JUDGE)
    row_b = df[df["session_id"] == "b"].iloc[0]
    assert row_b["turn_count"] == 5


def test_build_dataframe_judge_skipped_defaults_to_zero():
    df = build_dataframe(THREADS, RATINGS, {})
    assert (df["vague_ask"] == 0).all()


def test_confidence_interval_symmetric():
    lo, hi = confidence_interval(0.5, 100)
    assert lo < 0.5 < hi
    assert abs((0.5 - lo) - (hi - 0.5)) < 0.001


def test_confidence_interval_zero_n():
    assert confidence_interval(0.5, 0) == (0.0, 0.0)


def test_confidence_interval_clamps_to_unit():
    lo, hi = confidence_interval(0.99, 5)
    assert hi <= 1.0
    lo, hi = confidence_interval(0.01, 5)
    assert lo >= 0.0


def test_correlation_summary_has_required_keys():
    df = build_dataframe(THREADS, RATINGS, JUDGE)
    summary = correlation_summary(df)
    assert "total_rated" in summary
    assert "avg_turns" in summary
    assert "correction_rate" in summary
    assert "correction_rate_ci" in summary
    assert "failure_modes" in summary


def test_correlation_summary_total_rated():
    df = build_dataframe(THREADS, RATINGS, JUDGE)
    summary = correlation_summary(df)
    assert summary["total_rated"] == 3


def test_correlation_summary_empty_df():
    import pandas as pd
    assert correlation_summary(pd.DataFrame()) == {}
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
python -m pytest tests/test_insights.py -v
```

Expected: `ImportError: cannot import name 'build_dataframe' from 'optimizer.insights'`.

- [ ] **Step 3: Implement `optimizer/insights.py`**

```python
import math

import pandas as pd

from .threads import Thread, extract_features


def build_dataframe(
    threads: list[Thread],
    ratings: dict,
    judge_results: dict,
) -> pd.DataFrame:
    rows = []
    for t in threads:
        if t.session_id not in ratings:
            continue
        rating_data = ratings[t.session_id]
        judge = judge_results.get(t.session_id, {})
        features = extract_features(t)
        rows.append({
            "session_id": t.session_id,
            "turn_count": t.turn_count,
            "rating": rating_data["rating"],
            "note": rating_data.get("note", ""),
            "has_correction": t.has_correction,
            "word_count": features.word_count,
            "has_file_ref": features.has_file_ref,
            "has_question": features.has_question,
            "starts_with_verb": features.starts_with_verb,
            "vague_ask": judge.get("vague_ask", 0),
            "missing_context": judge.get("missing_context", 0),
            "wall_of_text": judge.get("wall_of_text", 0),
        })
    return pd.DataFrame(rows)


def confidence_interval(rate: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    se = math.sqrt(rate * (1 - rate) / n)
    return (max(0.0, rate - z * se), min(1.0, rate + z * se))


def _avg_turns_by_rating(df: pd.DataFrame) -> dict:
    result = {}
    max_turns = df["turn_count"].max() or 1
    for rating in ("good", "bad"):
        subset = df[df["rating"] == rating]
        n = len(subset)
        if n == 0:
            continue
        mean = float(subset["turn_count"].mean())
        ci = confidence_interval(mean / max_turns, n)
        result[rating] = {"mean": round(mean, 2), "n": n, "ci": ci}
    return result


def _failure_mode_rates(df: pd.DataFrame) -> dict:
    result = {}
    for rating in ("good", "bad"):
        subset = df[df["rating"] == rating]
        if subset.empty:
            continue
        result[rating] = {
            dim: round(float(subset[dim].mean()), 3)
            for dim in ("vague_ask", "missing_context", "wall_of_text")
        }
    return result


def correlation_summary(df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    n = len(df)
    correction_rate = float(df["has_correction"].mean())
    return {
        "total_rated": n,
        "avg_turns": _avg_turns_by_rating(df),
        "correction_rate": round(correction_rate, 3),
        "correction_rate_ci": confidence_interval(correction_rate, n),
        "failure_modes": _failure_mode_rates(df),
    }
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
python -m pytest tests/test_insights.py -v
```

Expected: all 10 tests pass.

- [ ] **Step 5: Run full suite — no regressions**

```bash
python -m pytest tests/ -q 2>&1 | tail -3
```

Expected: `73 passed`.

- [ ] **Step 6: Commit**

```bash
git add optimizer/insights.py tests/test_insights.py
git commit -m "feat(insights): add DataFrame builder, CI computation, correlation_summary"
```

---

## Task 4: Thread rating persistence in `dashboard/_state.py`

**Files:**
- Modify: `dashboard/_state.py`
- Modify: `tests/test_state.py`

- [ ] **Step 1: Write the failing tests**

Append these tests to the bottom of `tests/test_state.py`:

```python
# append to tests/test_state.py
from dashboard._state import load_thread_ratings, save_thread_rating

def test_load_thread_ratings_missing_file(tmp_path):
    assert load_thread_ratings(tmp_path / "nope.json") == {}


def test_load_thread_ratings_malformed_json(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("not json", encoding="utf-8")
    assert load_thread_ratings(f) == {}


def test_save_thread_rating_creates_file(tmp_path):
    f = tmp_path / "ratings.json"
    save_thread_rating("abc123", "good", "one shot", f)
    assert f.exists()


def test_save_thread_rating_correct_fields(tmp_path):
    import json
    f = tmp_path / "ratings.json"
    save_thread_rating("abc123", "good", "one shot", f)
    data = json.loads(f.read_text())
    assert data["abc123"]["rating"] == "good"
    assert data["abc123"]["note"] == "one shot"


def test_save_thread_rating_overwrites(tmp_path):
    import json
    f = tmp_path / "ratings.json"
    save_thread_rating("abc123", "good", "", f)
    save_thread_rating("abc123", "bad", "changed mind", f)
    data = json.loads(f.read_text())
    assert data["abc123"]["rating"] == "bad"


def test_load_thread_ratings_reads_saved(tmp_path):
    f = tmp_path / "ratings.json"
    save_thread_rating("abc123", "good", "note", f)
    ratings = load_thread_ratings(f)
    assert "abc123" in ratings
```

- [ ] **Step 2: Run new tests, verify they fail**

```bash
python -m pytest tests/test_state.py -v -k "thread"
```

Expected: `ImportError` — `load_thread_ratings` not found.

- [ ] **Step 3: Add thread rating functions to `dashboard/_state.py`**

Append to the bottom of the existing file (after `init_state`):

```python
THREAD_RATINGS_FILE = Path("thread_ratings.json")


def load_thread_ratings(ratings_file: Path = THREAD_RATINGS_FILE) -> dict:
    if not ratings_file.exists():
        return {}
    try:
        return json.loads(ratings_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_thread_rating(
    session_id: str,
    rating: str,
    note: str,
    ratings_file: Path = THREAD_RATINGS_FILE,
) -> None:
    ratings = load_thread_ratings(ratings_file)
    ratings[session_id] = {"rating": rating, "note": note}
    ratings_file.write_text(json.dumps(ratings, indent=2), encoding="utf-8")
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
python -m pytest tests/test_state.py -v
```

Expected: all state tests pass (existing 9 + new 6 = 15 total).

- [ ] **Step 5: Run full suite — no regressions**

```bash
python -m pytest tests/ -q 2>&1 | tail -3
```

Expected: `79 passed`.

- [ ] **Step 6: Commit**

```bash
git add dashboard/_state.py tests/test_state.py
git commit -m "feat(state): add thread rating persistence — load_thread_ratings, save_thread_rating"
```

---

## Task 5: Rate Threads tab in `dashboard/app.py`

**Files:**
- Modify: `dashboard/app.py`

No unit tests for this task (Streamlit UI). Verification is by import check and smoke run.

- [ ] **Step 1: Update imports and session state defaults**

At the top of `dashboard/app.py`, add to the import block:

```python
from dashboard._state import (
    decision_key, init_state, load_decisions, save_decision,
    load_thread_ratings, save_thread_rating,
)
from optimizer.threads import Thread, load_threads
```

In `init_state()` inside `dashboard/_state.py`, add two new defaults to `defaults`:

```python
"threads": [],
"thread_ratings": {},
```

- [ ] **Step 2: Update `run_pipeline` to load threads**

Replace the existing `run_pipeline` signature and body:

```python
def run_pipeline(transcripts_dir: Path, limit: int, skip_audit: bool, use_history: bool) -> None:
    pairs = load_all_pairs(transcripts_dir)[:limit]
    st.session_state.pairs = pairs
    threads = load_threads(transcripts_dir)
    st.session_state.threads = threads
    audit_findings = [] if skip_audit else audit_pairs(pairs)
    st.session_state.audit_findings = audit_findings
    filler_patterns = extract_filler_patterns(audit_findings)
    corpus = [p["prompt"] for p in pairs]
    if use_history:
        corpus += load_history_prompts(Path.home() / ".claude" / "history.jsonl")
    st.session_state.freq_table = compute_frequencies(corpus, filler_patterns)
    st.session_state.zone_stats = analyze_structure(pairs)
    st.session_state.report_md = generate_report(
        audit_findings, st.session_state.freq_table, st.session_state.zone_stats
    )
    st.session_state.ran = True
```

- [ ] **Step 3: Add `render_rate_threads_tab`**

Add this function before `main()`:

```python
def render_rate_threads_tab() -> None:
    threads = st.session_state.threads
    if not threads:
        st.info("Run the pipeline first to load conversation threads.")
        return

    ratings = load_thread_ratings()
    rated = sum(1 for t in threads if t.session_id in ratings)
    st.progress(rated / len(threads), text=f"{rated} of {len(threads)} sessions rated")

    for t in threads:
        existing = ratings.get(t.session_id)
        with st.container(border=True):
            col1, col2 = st.columns([3, 1])
            with col1:
                correction_badge = " 🔴 correction detected" if t.has_correction else ""
                st.markdown(f"**{t.turn_count} turn(s)**{correction_badge}")
                st.caption(t.opening_prompt[:200])
            with col2:
                if existing:
                    color = "success" if existing["rating"] == "good" else "error"
                    getattr(st, color)(existing["rating"].title())
                    if existing.get("note"):
                        st.caption(existing["note"])
                    if st.button("Edit", key=f"edit_{t.session_id}"):
                        del st.session_state[f"editing_{t.session_id}"]
                        st.rerun()
                else:
                    note = st.text_input("Note (optional)", key=f"note_{t.session_id}", label_visibility="collapsed", placeholder="Note (optional)")
                    c1, c2 = st.columns(2)
                    if c1.button("Good", key=f"good_{t.session_id}", type="primary"):
                        save_thread_rating(t.session_id, "good", note)
                        st.rerun()
                    if c2.button("Bad", key=f"bad_{t.session_id}"):
                        save_thread_rating(t.session_id, "bad", note)
                        st.rerun()
```

- [ ] **Step 4: Wire Rate Threads tab into `main()`**

Replace the `main()` function:

```python
def main() -> None:
    st.set_page_config(page_title="Prompt Optimizer", layout="wide")
    init_state()
    decisions = load_decisions()
    render_sidebar()
    tab_s, tab_rt, tab_r, tab_f, tab_z, tab_i, tab_c = st.tabs([
        "Summary", "Rate Threads", "Rewrite Examples", "Frequency", "Zones", "Insights", "Confirmed"
    ])
    with tab_s:
        render_summary_tab()
    with tab_rt:
        render_rate_threads_tab()
    with tab_r:
        render_rewrite_tab(decisions)
    with tab_f:
        render_frequency_tab()
    with tab_z:
        render_zones_tab()
    with tab_i:
        st.info("Insights tab coming in the next task.")
    with tab_c:
        render_confirmed_tab(decisions)
```

- [ ] **Step 5: Verify imports succeed**

```bash
cd /Users/jboho/Code/prompt-optimizer
python -c "import dashboard.app; print('imports ok')"
```

Expected: `imports ok`.

- [ ] **Step 6: Run full suite**

```bash
python -m pytest tests/ -q 2>&1 | tail -3
```

Expected: `79 passed`.

- [ ] **Step 7: Commit**

```bash
git add dashboard/app.py dashboard/_state.py
git commit -m "feat(dashboard): add Rate Threads tab with Good/Bad rating, correction flag, note input"
```

---

## Task 6: Insights tab in `dashboard/app.py`

**Files:**
- Modify: `dashboard/app.py`

No unit tests (Streamlit UI). Verification by import check and smoke run.

- [ ] **Step 1: Add insights imports**

Add to the import block at the top of `dashboard/app.py`:

```python
from optimizer.insights import build_dataframe, correlation_summary
```

- [ ] **Step 2: Add `render_insights_tab`**

Add this function before `main()`:

```python
def render_insights_tab() -> None:
    ratings = load_thread_ratings()
    if not ratings:
        st.info("Rate some threads in the Rate Threads tab to see insights.")
        return

    threads = st.session_state.threads
    if not threads:
        st.info("Run the pipeline first.")
        return

    df = build_dataframe(threads, ratings, {})
    summary = correlation_summary(df)

    st.metric("Sessions rated", summary["total_rated"])

    avg = summary.get("avg_turns", {})
    if avg:
        cols = st.columns(len(avg))
        for col, (label, data) in zip(cols, avg.items()):
            lo, hi = data["ci"]
            col.metric(
                f"Avg turns — {label}",
                f"{data['mean']:.1f}",
                help=f"95% CI: [{lo:.2f}, {hi:.2f}] — n={data['n']}",
            )

    corr_rate = summary.get("correction_rate", 0)
    lo, hi = summary.get("correction_rate_ci", (0.0, 0.0))
    st.metric(
        "Correction rate",
        f"{corr_rate:.0%}",
        help=f"95% CI: [{lo:.0%}, {hi:.0%}]",
    )

    modes = summary.get("failure_modes", {})
    if modes:
        st.subheader("Failure mode rates by rating")
        import pandas as pd
        rows = []
        for rating, dims in modes.items():
            for dim, rate in dims.items():
                rows.append({"Rating": rating, "Dimension": dim.replace("_", " "), "Rate": rate})
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
```

- [ ] **Step 3: Wire Insights tab into `main()`**

Replace the placeholder in `main()`:

```python
    with tab_i:
        render_insights_tab()
```

- [ ] **Step 4: Verify imports succeed**

```bash
python -c "import dashboard.app; print('imports ok')"
```

Expected: `imports ok`.

- [ ] **Step 5: Run full suite**

```bash
python -m pytest tests/ -q 2>&1 | tail -3
```

Expected: `79 passed`.

- [ ] **Step 6: Commit**

```bash
git add dashboard/app.py
git commit -m "feat(dashboard): add Insights tab with avg turns by rating, correction rate, failure modes"
```

- [ ] **Step 7: Push**

```bash
git push
```

---

## Plan 2 (not in scope here): Template Support

When ready, implement as a separate plan covering:

- `optimizer/templates.py` — `discover_templates(claude_dir)`, `analyze_templates(paths, model)`, `TemplateResult` dataclass
- Modified LLM audit rubric for structured files (redundancy/contradiction within a file, not relative to a response)
- `dashboard/app.py` — Templates tab listing discovered files grouped by type (CLAUDE.md / skills / agents) with zone scores and audit findings

---

## Execution checklist

Before marking the full plan complete:

- [ ] All new tests pass: `python -m pytest tests/ -v`
- [ ] Imports clean: `python -c "import dashboard.app; print('ok')"`
- [ ] Dashboard starts: `streamlit run dashboard/app.py` opens without error
- [ ] Rate Threads tab shows sessions, correction flags, Good/Bad buttons
- [ ] Insights tab shows metrics after at least one thread is rated
- [ ] `thread_ratings.json` is created in the working directory after a rating
- [ ] `eval_decisions.json` is unchanged
