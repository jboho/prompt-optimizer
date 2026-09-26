# Prompt Optimizer v2 — Design Spec

**Date:** 2026-06-27
**Status:** Approved

---

## Problem

v0.1 analyzed prompt/response pairs in isolation and looked for redundancy. The user's actual Claude Code prompts are short and conversational — the redundancy angle doesn't apply. The more valuable question is: **which prompt patterns open conversations that close fast and satisfy you?**

---

## Goal

Pivot from a redundancy finder to a "what works" analyzer. Two additions:

1. **Thread-level analysis** — group sessions by conversation thread, measure efficiency (turn count), detect corrections, let the user rate threads good/bad, and correlate prompt characteristics with outcomes.
2. **Template prompt support** — auto-discover `~/.claude/` structured files (CLAUDE.md, skills, agents) and run zone + audit analysis on them as a separate corpus.

---

## Scope

- **In:** Thread grouping from existing JSONL transcripts
- **In:** Human thread rating (good/bad + optional note) persisted to `thread_ratings.json`
- **In:** Deterministic signals: turn count, correction detection, opening prompt features
- **In:** LLM-as-judge (optional, skips offline) scoring opening prompts on failure dimensions
- **In:** DataFrame-backed correlation analysis with 95% confidence intervals
- **In:** Auto-discovery of template files from `~/.claude/`; zone + audit analysis
- **Out:** Auto-applying any findings to prompts
- **Out:** Multi-user, auth, cloud
- **Out:** Changes to existing pair-level audit, frequency, or zone passes

---

## Architecture

### New modules

**`optimizer/threads.py`**
Groups JSONL session files into thread objects. Detects corrections (follow-up turns containing correction language). Extracts opening prompt features deterministically.

```python
# Public interface
def load_threads(transcripts_dir: Path) -> list[Thread]
def extract_features(thread: Thread) -> PromptFeatures
def detect_correction(turns: list[dict]) -> bool
```

`Thread` dataclass:
```python
@dataclass
class Thread:
    session_id: str          # JSONL filename stem
    turns: list[dict]        # [{"prompt": str, "response": str}, ...]
    turn_count: int
    opening_prompt: str
    has_correction: bool
```

`PromptFeatures` dataclass:
```python
@dataclass
class PromptFeatures:
    word_count: int
    has_file_ref: bool       # path-like token present
    has_question: bool       # ends with ?
    starts_with_verb: bool   # action-first phrasing
```

---

**`optimizer/judge.py`**
LLM-as-judge for opening prompts. Optional — takes an injectable LLM callable, returns `{"skipped": True}` when none provided. Scores three failure dimensions (0/1 each):

| Dimension | What it flags |
|---|---|
| `vague_ask` | No specific file, function, or behavior named |
| `missing_context` | Model would need a clarifying question to proceed |
| `wall_of_text` | More background than instruction |

```python
def judge_prompt(prompt: str, llm: Callable[[str], str] | None = None) -> dict
```

Returns `{"vague_ask": 0|1, "missing_context": 0|1, "wall_of_text": 0|1, "skipped": bool}`.

Tolerant JSON parsing via regex (pattern from branch 01/09) — extracts first JSON object from response, handles code-fenced replies.

---

**`optimizer/insights.py`**
Builds a flat pandas DataFrame from rated threads and computes correlations.

```python
def build_dataframe(threads: list[Thread], ratings: dict, judge_results: dict) -> pd.DataFrame
def correlation_summary(df: pd.DataFrame) -> dict
def confidence_interval(rate: float, n: int, z: float = 1.96) -> tuple[float, float]
```

DataFrame columns: `session_id`, `turn_count`, `rating`, `note`, `has_correction`, `word_count`, `has_file_ref`, `has_question`, `starts_with_verb`, `vague_ask`, `missing_context`, `wall_of_text`.

`correlation_summary` returns: avg turn count by rating (+ CI), failure mode rates by rating, correction rate, before/after split (earliest 50% of sessions vs latest 50%).

---

**`optimizer/templates.py`**
Auto-discovers and analyzes structured prompt files from `~/.claude/`.

```python
TEMPLATE_GLOBS = [
    "CLAUDE.md",
    "projects/**/CLAUDE.md",
    "skills/**/*.md",
    "agents/*.md",
]

def discover_templates(claude_dir: Path = Path.home() / ".claude") -> list[Path]
def analyze_templates(paths: list[Path], model: str) -> list[TemplateResult]
```

`TemplateResult`:
```python
@dataclass
class TemplateResult:
    path: Path
    zone_scores: dict[str, float]    # from existing structure.py
    findings: list[dict]             # from existing audit.py (modified rubric)
```

LLM audit rubric for templates differs from conversational rubric — asks for redundancy, over-specification, and contradictions within the file, not relative to a response.

---

### Modified modules

**`dashboard/_state.py`**
Adds thread rating persistence alongside existing `eval_decisions.json`:

```python
THREAD_RATINGS_FILE = Path("thread_ratings.json")

def load_thread_ratings(path: Path = THREAD_RATINGS_FILE) -> dict
def save_thread_rating(session_id: str, rating: str, note: str, path: Path = THREAD_RATINGS_FILE) -> None
```

Rating schema:
```json
{
  "abc123": {
    "rating": "good",
    "note": "got it in one shot",
    "turn_count": 2,
    "rated_at": "2026-06-27T10:00:00"
  }
}
```

**`dashboard/app.py`**
- New `run_pipeline` signature includes thread loading and template discovery
- Sidebar gains "Found N template files" count
- Seven tabs: Summary | Rate Threads | Rewrite Examples | Frequency | Insights | Templates | Confirmed

**Rate Threads tab:**
- One card per thread: opening prompt (truncated), turn count, correction flag (red badge if detected)
- Good / Bad buttons + optional text input for note
- Already-rated threads show their rating and note with an edit button
- Progress: "N of M sessions rated"

**Insights tab:**
- Only populates once ≥1 rated thread exists; otherwise shows "Rate some threads to see insights"
- Avg turn count good vs bad (with CI)
- Failure mode rates by rating (bar chart)
- Correction rate
- Before/after prompt length trend

**Templates tab:**
- List of discovered files with path, zone scores, and audit findings
- Grouped by type (CLAUDE.md / skills / agents)
- Findings use the same Valid/Disagree cards as Rewrite Examples tab, persisted to `eval_decisions.json`

---

## Data Flow

```
load_threads(transcripts_dir)
  → list[Thread]
  → stored in st.session_state.threads

User rates thread in Rate Threads tab
  → save_thread_rating(session_id, rating, note)
  → thread_ratings.json

User clicks Run Insights (or auto on tab open)
  → build_dataframe(threads, ratings, judge_results)
  → correlation_summary(df)
  → rendered in Insights tab

discover_templates()  [runs at pipeline start]
  → analyze_templates(paths, model)
  → stored in st.session_state.template_results
  → rendered in Templates tab
```

---

## Persistence

| File | Contents |
|---|---|
| `eval_decisions.json` | Pair-level Valid/Disagree decisions (existing, unchanged) |
| `thread_ratings.json` | Thread-level Good/Bad ratings + notes |

Both files live in the working directory (wherever `streamlit run` is invoked from).

---

## Techniques from existing mini-projects

- **LLM-as-judge pattern** (branch 01, 09): injectable callable, optional, binary failure dimensions, tolerant JSON parsing
- **Failure DataFrame** (branch 01, 02): flat DataFrame with one row per unit, columns for all signals
- **Confidence intervals** (branch 01): normal-approximation 95% CI on proportions, displayed alongside rates
- **Before/after comparison** (branch 01): split corpus by time to show trend
- **Correction detection** (branch 02 `any_failure` pattern): deterministic binary flag, no LLM needed

---

## Running

```bash
cd /Users/jboho/Code/prompt-optimizer
streamlit run dashboard/app.py
```

No new CLI flags needed for v2. Template discovery and thread loading happen automatically when Run is clicked.

---

## Tests

- `tests/test_threads.py` — thread grouping, correction detection, feature extraction
- `tests/test_judge.py` — judge with mock LLM, skipped-when-None behavior, tolerant parsing
- `tests/test_insights.py` — DataFrame construction, CI math, before/after split
- `tests/test_templates.py` — discovery glob patterns, TemplateResult structure
- `tests/test_state.py` — extended with thread rating load/save tests
- All existing 43 tests must continue to pass
