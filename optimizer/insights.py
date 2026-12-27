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
    """Wilson score interval, which keeps a real width when the rate is 0 or 1."""
    if n == 0:
        return (0.0, 0.0)
    scale = 1 + z * z / n
    centre = (rate + z * z / (2 * n)) / scale
    half = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / scale
    return (max(0.0, centre - half), min(1.0, centre + half))


def _avg_turns_by_rating(df: pd.DataFrame) -> dict:
    result = {}
    for rating in ("good", "bad"):
        subset = df[df["rating"] == rating]
        n = len(subset)
        if n == 0:
            continue
        mean = float(subset["turn_count"].mean())
        result[rating] = {"mean": round(mean, 2), "n": n}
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
    }
