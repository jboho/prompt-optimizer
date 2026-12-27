from pathlib import Path
from unittest.mock import MagicMock, patch

import anthropic

from optimizer.templates import (
    TEMPLATE_CATEGORIES,
    TemplateResult,
    analyze_templates,
    classify_kind,
    discover_templates,
)

MOCK_RESPONSE_JSON = '{"findings": [{"category": "over_specified", "excerpt": "write clean code", "suggestion": "Remove — applied by default.", "confidence": "high"}]}'


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_discover_templates_finds_md_and_txt(tmp_path):
    _write(tmp_path / "CLAUDE.md", "# rules")
    _write(tmp_path / "note.txt", "hello world text")
    _write(tmp_path / "ignore.py", "print()")
    found = discover_templates(tmp_path)
    names = {p.name for p in found}
    assert names == {"CLAUDE.md", "note.txt"}


def test_discover_templates_recurses(tmp_path):
    skills = tmp_path / "skills" / "review"
    skills.mkdir(parents=True)
    _write(skills / "SKILL.md", "skill body")
    found = discover_templates(tmp_path)
    assert any(p.name == "SKILL.md" for p in found)


def test_discover_templates_skips_license_and_changelog(tmp_path):
    _write(tmp_path / "CLAUDE.md", "# rules")
    _write(tmp_path / "LICENSE.txt", "MIT license text")
    _write(tmp_path / "CHANGELOG.md", "## v1")
    found = {p.name for p in discover_templates(tmp_path)}
    assert found == {"CLAUDE.md"}


def test_discover_templates_missing_dir_returns_empty(tmp_path):
    assert discover_templates(tmp_path / "nope") == []


def test_discover_templates_accepts_single_file(tmp_path):
    f = _write(tmp_path / "agent.md", "one file")
    assert discover_templates(f) == [f]


def test_classify_kind():
    assert classify_kind(Path("/x/CLAUDE.md")) == "claude_md"
    assert classify_kind(Path("/x/.claude/skills/review/SKILL.md")) == "skill"
    assert classify_kind(Path("/x/.claude/agents/foo.md")) == "agent"
    assert classify_kind(Path("/x/random.txt")) == "other"


def test_analyze_templates_skip_audit_computes_zones(tmp_path):
    _write(
        tmp_path / "CLAUDE.md",
        "Always run the tests. Never skip validation. Implement the parser.",
    )
    results = analyze_templates(discover_templates(tmp_path), skip_audit=True)
    assert len(results) == 1
    r = results[0]
    assert isinstance(r, TemplateResult)
    assert r.kind == "claude_md"
    assert r.findings == []
    assert r.word_count > 0
    assert abs(sum(r.zone_scores.values()) - 1.0) < 0.01


def test_analyze_templates_runs_audit(tmp_path):
    _write(tmp_path / "sys.txt", "Please write clean code and be thorough always.")
    with patch("optimizer.templates.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
        MockClient.return_value.messages.create.return_value = mock_msg
        results = analyze_templates(discover_templates(tmp_path))
    assert len(results) == 1
    findings = results[0].findings
    assert len(findings) == 1
    assert findings[0]["category"] in TEMPLATE_CATEGORIES
    assert findings[0]["source_file"].endswith("sys.txt")


def test_analyze_templates_handles_malformed_json(tmp_path):
    _write(tmp_path / "sys.txt", "Some structured prompt content here.")
    with patch("optimizer.templates.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text="not json")]
        MockClient.return_value.messages.create.return_value = mock_msg
        results = analyze_templates(discover_templates(tmp_path))
    assert results[0].findings == []
    assert "JSONDecodeError" in results[0].audit_error


def test_analyze_templates_records_api_error(tmp_path):
    _write(tmp_path / "a.txt", "Some structured prompt content here.")
    _write(tmp_path / "b.txt", "Please write clean code and be thorough always.")
    good = MagicMock()
    good.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
    with patch("optimizer.templates.anthropic.Anthropic") as MockClient:
        MockClient.return_value.messages.create.side_effect = [
            anthropic.APIConnectionError(request=MagicMock()),
            good,
        ]
        results = analyze_templates(discover_templates(tmp_path))
    by_name = {r.path.name: r for r in results}
    assert "APIConnectionError" in by_name["a.txt"].audit_error
    assert by_name["b.txt"].audit_error is None
    assert len(by_name["b.txt"].findings) == 1


def test_analyze_templates_records_missing_content(tmp_path):
    _write(tmp_path / "sys.txt", "Some structured prompt content here.")
    with patch("optimizer.templates.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = []
        MockClient.return_value.messages.create.return_value = mock_msg
        results = analyze_templates(discover_templates(tmp_path))
    assert "IndexError" in results[0].audit_error


def test_analyze_templates_skips_empty_files(tmp_path):
    _write(tmp_path / "empty.md", "   \n  ")
    results = analyze_templates(discover_templates(tmp_path), skip_audit=True)
    assert results == []


def test_discover_templates_in_claude_home_takes_only_prompt_files(tmp_path):
    home = tmp_path / ".claude"
    wanted = ["CLAUDE.md", "rules/a.md", "skills/s/SKILL.md", "agents/a.md", "commands/c.md"]
    private = ["projects/p/memory/m.md", "projects/p/tool-results/t.txt", "paste-cache/x.txt", "jobs/j.md", "plugins/p/skills/SKILL.md", "jobs/x/tmp/CLAUDE.md"]
    for rel in wanted + private:
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        _write(home / rel, "body")
    for base in (home, tmp_path):
        found = {p.relative_to(home).as_posix() for p in discover_templates(base)}
        assert found == set(wanted)
