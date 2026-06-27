import json
from pathlib import Path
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
