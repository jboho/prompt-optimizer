import json
from pathlib import Path
import pytest
from dashboard import _state
from dashboard._state import decision_key, load_decisions, save_decision

FINDING = {
    "category": "filler_phrase",
    "excerpt": "Please make sure to",
    "suggestion": "Remove it",
    "confidence": "high",
    "source_prompt": "Please make sure to implement X",
}


def test_decision_key_is_deterministic():
    assert decision_key(FINDING) == decision_key(FINDING)


def test_decision_key_differs_for_different_excerpts():
    other = {**FINDING, "excerpt": "I need you to"}
    assert decision_key(FINDING) != decision_key(other)


def test_decision_key_differs_for_different_categories():
    other = {**FINDING, "category": "over_specified"}
    assert decision_key(FINDING) != decision_key(other)


def test_load_decisions_returns_empty_for_missing_file(tmp_path):
    assert load_decisions(tmp_path / "nonexistent.json") == {}


def test_load_decisions_returns_empty_for_malformed_json(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("not valid json", encoding="utf-8")
    assert load_decisions(f) == {}


def test_save_decision_creates_file(tmp_path):
    f = tmp_path / "decisions.json"
    save_decision(FINDING, "valid", f)
    assert f.exists()


def test_save_decision_persists_correct_fields(tmp_path):
    f = tmp_path / "decisions.json"
    save_decision(FINDING, "valid", f)
    data = json.loads(f.read_text())
    key = decision_key(FINDING)
    assert data[key]["decision"] == "valid"
    assert data[key]["category"] == "filler_phrase"
    assert data[key]["excerpt"] == "Please make sure to"
    assert data[key]["source_prompt"] == FINDING["source_prompt"]


def test_save_decision_overwrites_previous(tmp_path):
    f = tmp_path / "decisions.json"
    save_decision(FINDING, "valid", f)
    save_decision(FINDING, "disagree", f)
    data = json.loads(f.read_text())
    assert data[decision_key(FINDING)]["decision"] == "disagree"


def test_load_decisions_reads_saved_data(tmp_path):
    f = tmp_path / "decisions.json"
    save_decision(FINDING, "valid", f)
    result = load_decisions(f)
    assert decision_key(FINDING) in result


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


def test_damaged_state_file_is_not_overwritten(tmp_path):
    f = tmp_path / "decisions.json"
    f.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        save_decision(FINDING, "valid", f)
    with pytest.raises(ValueError):
        save_thread_rating("abc", "good", "", f)
    assert f.read_text(encoding="utf-8") == "{broken"


def test_state_files_do_not_depend_on_the_current_folder():
    assert _state.DECISIONS_FILE.is_absolute()
    assert _state.THREAD_RATINGS_FILE.is_absolute()
