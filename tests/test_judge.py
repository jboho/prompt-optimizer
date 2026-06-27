# tests/test_judge.py
import pytest
from optimizer.judge import judge_prompt


def test_judge_skips_when_no_llm():
    result = judge_prompt("fix the bug", llm=None)
    assert result["skipped"] is True
    assert "vague_ask" in result
    assert "missing_context" in result
    assert "wall_of_text" in result


def test_judge_returns_binary_dimensions():
    llm = lambda _: '{"vague_ask": 1, "missing_context": 0, "wall_of_text": 0}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["skipped"] is False
    assert result["vague_ask"] == 1
    assert result["missing_context"] == 0
    assert result["wall_of_text"] == 0


def test_judge_handles_code_fenced_response():
    llm = lambda _: '```json\n{"vague_ask": 0, "missing_context": 1, "wall_of_text": 0}\n```'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["missing_context"] == 1
    assert result["skipped"] is False


def test_judge_handles_malformed_response():
    llm = lambda _: "not json at all"
    result = judge_prompt("fix the thing", llm=llm)
    assert result["vague_ask"] == 0
    assert result["missing_context"] == 0
    assert result["wall_of_text"] == 0
    assert result["skipped"] is False


def test_judge_clamps_high_values():
    llm = lambda _: '{"vague_ask": 5, "missing_context": 0, "wall_of_text": 0}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["vague_ask"] == 1


def test_judge_clamps_negative_values():
    llm = lambda _: '{"vague_ask": 0, "missing_context": -1, "wall_of_text": 0}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["missing_context"] == 0


def test_judge_handles_missing_dimensions():
    llm = lambda _: '{"vague_ask": 1}'
    result = judge_prompt("fix the thing", llm=llm)
    assert result["missing_context"] == 0
    assert result["wall_of_text"] == 0
