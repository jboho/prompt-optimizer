import json
import pytest
from unittest.mock import MagicMock, patch
import anthropic
from optimizer.audit import AuditFailure, audit_pairs, CATEGORIES
from optimizer.report import generate_report

SAMPLE_PAIRS = [
    {
        "prompt": "Please make sure to write clean code. I need you to implement a function that reads a file and returns its contents as a string.",
        "response": "Here is a function that reads a file:\n\ndef read_file(path):\n    with open(path) as f:\n        return f.read()",
    }
]

MOCK_RESPONSE_JSON = '{"findings": [{"category": "filler_phrase", "excerpt": "Please make sure to", "suggestion": "Remove — the model writes clean code by default.", "confidence": "high"}]}'


def test_audit_pairs_returns_list():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
        MockClient.return_value.messages.create.return_value = mock_msg

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    assert isinstance(findings, list)
    assert len(findings) == 1


def test_audit_pairs_finding_has_required_keys():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
        MockClient.return_value.messages.create.return_value = mock_msg

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    f = findings[0]
    assert "category" in f
    assert "excerpt" in f
    assert "suggestion" in f
    assert "confidence" in f
    assert "source_prompt" in f


def test_audit_pairs_category_is_valid():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
        MockClient.return_value.messages.create.return_value = mock_msg

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    assert findings[0]["category"] in CATEGORIES


def test_audit_pairs_good_response_has_no_failures():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
        MockClient.return_value.messages.create.return_value = mock_msg

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    assert len(findings) == 1
    assert failures == []


def test_audit_pairs_records_malformed_json_as_failure():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text="not json at all")]
        MockClient.return_value.messages.create.return_value = mock_msg

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    assert findings == []
    assert len(failures) == 1
    assert isinstance(failures[0].cause, json.JSONDecodeError)
    assert failures[0].prompt == SAMPLE_PAIRS[0]["prompt"]


def test_audit_pairs_records_api_error_as_failure():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        MockClient.return_value.messages.create.side_effect = anthropic.APIConnectionError(request=MagicMock())

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    assert findings == []
    assert len(failures) == 1
    assert isinstance(failures[0].cause, anthropic.APIError)
    assert "Please make sure to write clean code" in str(failures[0])


def test_audit_pairs_records_missing_content_as_failure():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = []
        MockClient.return_value.messages.create.return_value = mock_msg

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    assert findings == []
    assert len(failures) == 1
    assert isinstance(failures[0].cause, IndexError)


def test_audit_pairs_keeps_findings_from_other_pairs_when_one_fails():
    good = MagicMock()
    good.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
    bad = MagicMock()
    bad.content = [MagicMock(text="not json")]
    pairs = SAMPLE_PAIRS + [{"prompt": "second", "response": "r"}]
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        MockClient.return_value.messages.create.side_effect = [good, bad]

        findings, failures = audit_pairs(pairs)

    assert len(findings) == 1
    assert [e.prompt for e in failures] == ["second"]


def test_report_warns_when_audit_failed():
    failure = AuditFailure("some prompt", ValueError("boom"))

    report = generate_report([], {}, {}, [failure])

    assert "audit failed for 1 pair(s)" in report
    assert "some prompt" in report


def test_audit_pairs_attaches_source_prompt():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text=MOCK_RESPONSE_JSON)]
        MockClient.return_value.messages.create.return_value = mock_msg

        findings, failures = audit_pairs(SAMPLE_PAIRS)

    assert findings[0]["source_prompt"] == SAMPLE_PAIRS[0]["prompt"]


def test_findings_missing_fields_are_dropped():
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text='{"findings": [{"category": "filler_phrase"}]}')]
        MockClient.return_value.messages.create.return_value = mock_msg
        findings, failures = audit_pairs(SAMPLE_PAIRS)
    assert findings == [] and failures == []


def test_unexpected_confidence_value_is_replaced():
    reply = '{"findings": [{"category": "filler_phrase", "excerpt": "x", "suggestion": "y", "confidence": "![a](http://e)"}]}'
    with patch("optimizer.audit.anthropic.Anthropic") as MockClient:
        mock_msg = MagicMock()
        mock_msg.content = [MagicMock(text=reply)]
        MockClient.return_value.messages.create.return_value = mock_msg
        findings, _ = audit_pairs(SAMPLE_PAIRS)
    assert findings[0]["confidence"] == "low"
