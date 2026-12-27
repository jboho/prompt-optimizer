import hashlib
import json
from pathlib import Path
import streamlit as st

_ROOT = Path(__file__).resolve().parent.parent
DECISIONS_FILE = _ROOT / "eval_decisions.json"
THREAD_RATINGS_FILE = _ROOT / "thread_ratings.json"


def decision_key(finding: dict) -> str:
    raw = finding.get("category", "") + finding.get("excerpt", "")
    return hashlib.sha256(raw.encode()).hexdigest()


def _read_for_write(path: Path) -> dict:
    """Raise on a damaged file, so that saving never replaces it with one entry."""
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f"{path} is not valid JSON; fix or move it before saving: {e}") from e


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def state_errors() -> list[str]:
    """Messages for state files that exist but cannot be read."""
    errors = []
    for path in (DECISIONS_FILE, THREAD_RATINGS_FILE):
        try:
            _read_for_write(path)
        except (ValueError, OSError) as e:
            errors.append(str(e))
    return errors


def load_decisions(decisions_file: Path | None = None) -> dict:
    try:
        return _read_for_write(decisions_file or DECISIONS_FILE)
    except (ValueError, OSError):
        return {}


def save_decision(finding: dict, decision: str, decisions_file: Path | None = None) -> None:
    path = decisions_file or DECISIONS_FILE
    decisions = _read_for_write(path)
    decisions[decision_key(finding)] = {
        "category": finding.get("category"),
        "excerpt": finding.get("excerpt"),
        "decision": decision,
        "source_prompt": finding.get("source_prompt", ""),
    }
    _write(path, decisions)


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


def load_thread_ratings(ratings_file: Path | None = None) -> dict:
    try:
        return _read_for_write(ratings_file or THREAD_RATINGS_FILE)
    except (ValueError, OSError):
        return {}


def save_thread_rating(
    session_id: str,
    rating: str,
    note: str,
    ratings_file: Path | None = None,
) -> None:
    path = ratings_file or THREAD_RATINGS_FILE
    ratings = _read_for_write(path)
    ratings[session_id] = {"rating": rating, "note": note}
    _write(path, ratings)
