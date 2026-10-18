import hashlib
import json
from pathlib import Path
import streamlit as st

DECISIONS_FILE = Path("eval_decisions.json")


def decision_key(finding: dict) -> str:
    raw = finding.get("category", "") + finding.get("excerpt", "")
    return hashlib.sha256(raw.encode()).hexdigest()


def load_decisions(decisions_file: Path = DECISIONS_FILE) -> dict:
    if not decisions_file.exists():
        return {}
    try:
        return json.loads(decisions_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_decision(
    finding: dict, decision: str, decisions_file: Path = DECISIONS_FILE
) -> None:
    decisions = load_decisions(decisions_file)
    key = decision_key(finding)
    decisions[key] = {
        "category": finding.get("category"),
        "excerpt": finding.get("excerpt"),
        "decision": decision,
        "source_prompt": finding.get("source_prompt", ""),
    }
    decisions_file.write_text(json.dumps(decisions, indent=2), encoding="utf-8")


def init_state() -> None:
    defaults = {
        "pairs": [],
        "threads": [],
        "audit_findings": [],
        "audit_failures": [],
        "freq_table": {},
        "zone_stats": {},
        "report_md": "",
        "running": False,
        "ran": False,
        "template_results": [],
        "templates_ran": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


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
