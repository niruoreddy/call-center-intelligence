"""Sensitive data in a call: masked everywhere, and — for the configured kinds — held for a supervisor with a ticket."""

import workflow
from services import tickets
from services.db import get_call, pending_review_calls
from tests.security.test_pii_never_reaches_llm import _fake_model_cls, _install_fake_llm, _make_wav


def _run(settings, monkeypatch, tmp_path, lines):
    wav = _make_wav(tmp_path / "call.wav")
    segments = [(i * 0.5, i * 0.5 + 0.5, text) for i, text in enumerate(lines)]
    monkeypatch.setattr("faster_whisper.WhisperModel", _fake_model_cls(segments))
    recorded: list[str] = []
    _install_fake_llm(monkeypatch, recorded)
    return workflow.run_pipeline(str(wav), settings=settings), recorded


def test_a_spoken_password_holds_the_call_and_opens_a_ticket(test_settings, tmp_path, monkeypatch):
    result, recorded = _run(
        test_settings,
        monkeypatch,
        tmp_path,
        ["Support, how can I help?", "I can't log in. My password is Sunshine 2024."],
    )
    assert result["status"] == "pending_review"
    assert result["review_reason"] == "sensitive data detected: password"
    assert result["ticket_ref"] == "T-0001"
    assert all("Sunshine" not in m for m in recorded)  # never sent to the model

    call = get_call(test_settings, result["call_id"])
    assert "Sunshine" not in call["transcript"] and "[PASSWORD]" in call["transcript"]
    assert call["status"] == "pending_review" and call["review_status"] == "pending"
    assert result["call_id"] in [c["id"] for c in pending_review_calls(test_settings)]

    t = tickets.get_ticket(test_settings, result["call_id"])
    assert t["status"] == "open" and t["categories"] == ["password"] and t["priority"] == "high"
    assert "Held for review: sensitive data detected: password." in t["brief"]
    assert "Sunshine" not in t["brief"]


def test_medical_details_hold_the_call_even_though_they_cannot_be_masked(
    test_settings, tmp_path, monkeypatch
):
    result, _ = _run(
        test_settings,
        monkeypatch,
        tmp_path,
        ["I'm calling about my diabetes treatment.", "My doctor prescribed insulin last month."],
    )
    assert result["status"] == "pending_review"
    assert "sensitive data detected: medical" in result["review_reason"]


def test_an_email_alone_is_masked_but_not_held(test_settings, tmp_path, monkeypatch):
    result, recorded = _run(
        test_settings, monkeypatch, tmp_path, ["Please update my email to jane dot doe at example dot com."]
    )
    assert result["status"] == "processed" and not result.get("ticket_ref")
    assert all("jane dot doe" not in m for m in recorded)
    assert "[EMAIL]" in get_call(test_settings, result["call_id"])["transcript"]
    assert tickets.list_tickets(test_settings, "all") == []


def test_the_hold_can_be_switched_off(test_settings, tmp_path, monkeypatch):
    test_settings.pii_review_categories = []
    result, _ = _run(test_settings, monkeypatch, tmp_path, ["My password is Sunshine 2024."])
    assert result["status"] == "processed"
    assert "[PASSWORD]" in get_call(test_settings, result["call_id"])["transcript"]  # still masked


def test_the_categories_that_hold_a_call_are_configurable(test_settings, tmp_path, monkeypatch):
    test_settings.pii_review_categories = ["email"]
    result, _ = _run(test_settings, monkeypatch, tmp_path, ["Send it to jane dot doe at example dot com."])
    assert result["status"] == "pending_review"
    assert result["review_reason"] == "sensitive data detected: email"


def test_a_critical_compliance_flag_opens_a_critical_ticket(test_settings, tmp_path, monkeypatch):
    from tests.integration.test_supervisor_review import _mock_all, _qual_dict

    wav = _make_wav(tmp_path / "both.wav")
    _mock_all(
        monkeypatch,
        wav,
        tmp_path,
        _qual_dict(60, flags=[{"flag": "no refund issued", "severity": "critical", "timestamp": "[00:10]"}]),
    )
    result = workflow.run_pipeline(str(wav), settings=test_settings)
    t = tickets.get_ticket(test_settings, result["call_id"])
    assert result["status"] == "pending_review" and t["priority"] == "critical"
    assert t["reasons"][0].startswith("critical compliance flag: no refund issued")
    assert "critical" in t["brief"].lower()
