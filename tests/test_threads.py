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
                    "message": {"content": [{"type": "text", "text": "also check the tests please now"}]}}),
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


def _session(path, *prompts):
    lines = []
    for prompt in prompts:
        lines.append(json.dumps({"type": "user", "message": {"content": prompt}}))
        lines.append(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}}))
    path.write_text("\n".join(lines))


def test_short_follow_up_counts_as_a_turn_and_a_correction(tmp_path):
    _session(tmp_path / "s.jsonl", "fix the bug in src/app.py please", "no, that's wrong")
    thread = load_threads(tmp_path)[0]
    assert (thread.turn_count, thread.has_correction) == (2, True)


def test_the_word_no_inside_a_sentence_is_not_a_correction():
    turns = [{"prompt": "a"}, {"prompt": "there are no tests here, please add some"}]
    assert detect_correction(turns) is False
