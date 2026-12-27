import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from dashboard import _state

ROOT = Path(__file__).parent.parent


def _app(tmp_path, monkeypatch):
    monkeypatch.setattr(_state, "THREAD_RATINGS_FILE", tmp_path / "ratings.json")
    monkeypatch.setattr(_state, "DECISIONS_FILE", tmp_path / "decisions.json")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "")
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60).run()
    at.text_input[0].set_value(str(ROOT / "tests" / "fixtures"))
    at.checkbox[1].uncheck()
    return at


def test_ratings_for_unknown_sessions_do_not_crash(tmp_path, monkeypatch):
    (tmp_path / "ratings.json").write_text(json.dumps({"gone": {"rating": "good", "note": ""}}))
    at = _app(tmp_path, monkeypatch)
    at.checkbox[0].check()
    at.button[0].click().run()
    assert not at.exception


def test_run_without_an_api_key_shows_an_error_and_stays_usable(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    at.button[0].click().run()
    assert not at.exception
    assert any("ANTHROPIC_API_KEY" in e.value for e in at.error)
    assert not at.button[0].disabled


def test_damaged_state_file_is_reported(tmp_path, monkeypatch):
    (tmp_path / "ratings.json").write_text("{broken")
    at = _app(tmp_path, monkeypatch)
    assert not at.exception
    assert any("ratings.json" in w.value for w in at.warning)


def test_binary_state_file_is_reported_by_name(tmp_path, monkeypatch):
    (tmp_path / "ratings.json").write_bytes(b"\xff\xfe\x00")
    at = _app(tmp_path, monkeypatch)
    assert not at.exception
    assert any("ratings.json" in w.value for w in at.warning)
