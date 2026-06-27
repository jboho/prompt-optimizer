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
