from unittest.mock import patch

from typer.testing import CliRunner

from optimizer.audit import AuditFailure
from optimizer.cli import app
from optimizer.templates import TemplateResult

runner = CliRunner()


def _invoke(tmp_path, *extra):
    return runner.invoke(
        app,
        ["--dir", str(tmp_path / "transcripts"), "--output", str(tmp_path / "r.md"), *extra],
    )


def test_templates_dir_adds_template_section(tmp_path):
    (tmp_path / "transcripts").mkdir()
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "CLAUDE.md").write_text("# Rules\nUse pnpm.\n", encoding="utf-8")

    result = _invoke(tmp_path, "--skip-audit", "--templates-dir", str(templates))

    assert result.exit_code == 0, result.output
    report = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "## Template Analysis" in report
    assert "CLAUDE.md (claude_md" in report


def test_without_templates_dir_report_has_no_template_section(tmp_path):
    (tmp_path / "transcripts").mkdir()

    result = _invoke(tmp_path, "--skip-audit")

    assert result.exit_code == 0, result.output
    assert "Template Analysis" not in (tmp_path / "r.md").read_text(encoding="utf-8")


def test_template_audit_failure_exits_nonzero(tmp_path):
    (tmp_path / "transcripts").mkdir()
    failed = TemplateResult(
        path=tmp_path / "CLAUDE.md",
        kind="claude_md",
        zone_scores={},
        audit_error="APIConnectionError: down",
    )

    with patch("optimizer.templates.analyze_templates", return_value=[failed]):
        result = _invoke(tmp_path, "--skip-audit", "--templates-dir", str(tmp_path))

    assert result.exit_code == 1
    assert "APIConnectionError: down" in (tmp_path / "r.md").read_text(encoding="utf-8")


def test_audit_without_an_api_key_fails_with_a_message(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    (tmp_path / "transcripts").mkdir()

    result = _invoke(tmp_path)

    assert result.exit_code == 2, result.output
    assert "ANTHROPIC_API_KEY" in result.output


def test_failed_audit_of_a_prompt_with_brackets_still_writes_the_report(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    (tmp_path / "transcripts").mkdir()
    failure = AuditFailure("look in [/tmp] please", ValueError("down"))

    with patch("optimizer.audit.audit_pairs", return_value=([], [failure])):
        result = _invoke(tmp_path)

    assert result.exit_code == 1, result.output
    assert (tmp_path / "r.md").exists()
