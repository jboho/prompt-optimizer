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
