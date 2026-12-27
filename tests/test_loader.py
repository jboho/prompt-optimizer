import json
from pathlib import Path
import pytest
from optimizer.loader import load_pairs_from_file, load_all_pairs

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_pairs_from_file_extracts_text_turns():
    pairs = load_pairs_from_file(FIXTURES / "sample.jsonl")
    assert len(pairs) == 2


def test_load_pairs_from_file_skips_tool_result_turns():
    pairs = load_pairs_from_file(FIXTURES / "sample.jsonl")
    for pair in pairs:
        assert "tool_result" not in pair["prompt"]


def test_load_pairs_from_file_skips_sidechain_messages(tmp_path):
    jl = tmp_path / "sc.jsonl"
    jl.write_text(
        '{"parentUuid":null,"isSidechain":true,"type":"user","message":{"role":"user","content":[{"type":"text","text":"this is a sidechain message that should be ignored entirely"}]},"uuid":"sc-1","sessionId":"s"}\n'
        '{"parentUuid":"sc-1","isSidechain":true,"type":"assistant","message":{"role":"assistant","content":[{"type":"text","text":"sidechain response"}]},"uuid":"sc-2","sessionId":"s"}\n'
    )
    pairs = load_pairs_from_file(jl)
    assert pairs == []


def test_load_pairs_minimum_word_count(tmp_path):
    jl = tmp_path / "short.jsonl"
    jl.write_text(
        '{"parentUuid":null,"isSidechain":false,"type":"user","message":{"role":"user","content":[{"type":"text","text":"ok"}]},"uuid":"u1","sessionId":"s"}\n'
        '{"parentUuid":"u1","isSidechain":false,"type":"assistant","message":{"role":"assistant","content":[{"type":"text","text":"done"}]},"uuid":"a1","sessionId":"s"}\n'
    )
    pairs = load_pairs_from_file(jl)
    assert pairs == []


def test_load_all_pairs_scans_directory(tmp_path):
    sub = tmp_path / "proj"
    sub.mkdir()
    import shutil
    shutil.copy(FIXTURES / "sample.jsonl", sub / "conv.jsonl")
    pairs = load_all_pairs(tmp_path)
    assert len(pairs) == 2


def test_load_all_pairs_returns_empty_for_missing_dir(tmp_path):
    pairs = load_all_pairs(tmp_path / "nonexistent")
    assert pairs == []


def test_run_optimizer_smoke(tmp_path):
    """End-to-end: loader + stats + structure + report produce a non-empty Markdown string."""
    import shutil
    from optimizer.loader import load_all_pairs
    from optimizer.stats import compute_frequencies, extract_filler_patterns
    from optimizer.structure import analyze_structure
    from optimizer.report import generate_report

    sub = tmp_path / "proj"
    sub.mkdir()
    shutil.copy(FIXTURES / "sample.jsonl", sub / "conv.jsonl")

    pairs = load_all_pairs(tmp_path)
    freq_table = compute_frequencies([p["prompt"] for p in pairs], [])
    zone_stats = analyze_structure(pairs)
    report = generate_report([], freq_table, zone_stats)

    assert "Prompt Optimizer Report" in report
    assert len(report) > 100


def _jsonl(path, *entries):
    path.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")
    return path


def _user(content, **extra):
    return {"type": "user", "message": {"content": content}, **extra}


def _assistant(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def test_typed_string_content_is_loaded(tmp_path):
    f = _jsonl(tmp_path / "s.jsonl", _user("please fix the failing loader test now"), _assistant("Done."))
    assert load_pairs_from_file(f) == [
        {"prompt": "please fix the failing loader test now", "response": "Done."}
    ]


@pytest.mark.parametrize(
    "entry",
    [
        _user("a peer session wrote this long message to you", isMeta=True),
        _user("this is a summary of the earlier conversation so far", isCompactSummary=True),
        _user("<task-notification> a background task has now finished", origin={"kind": "task-notification"}),
        _user("<command-message>wrap is running with some arguments</command-message>"),
        _user("<bash-stdout>secret output from a shell command run</bash-stdout>"),
        _user("<local-command-caveat>do not respond to these messages please"),
    ],
)
def test_text_the_user_did_not_type_is_skipped(tmp_path, entry):
    f = _jsonl(tmp_path / "s.jsonl", entry, _assistant("Noted."))
    assert load_pairs_from_file(f) == []


def test_response_includes_all_text_until_the_next_prompt(tmp_path):
    f = _jsonl(
        tmp_path / "s.jsonl",
        _user("please fix the failing loader test now"),
        _assistant("I'll look."),
        _user([{"type": "tool_result", "content": "x"}]),
        _assistant("Fixed it."),
        _user("<task-notification> a background task has now finished"),
        _assistant("Unrelated follow up."),
    )
    assert [p["response"] for p in load_pairs_from_file(f)] == ["I'll look.\nFixed it."]
