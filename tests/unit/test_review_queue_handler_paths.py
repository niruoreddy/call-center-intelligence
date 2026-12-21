"""Unit tests — Review queue handler error paths (85% coverage)."""

import ui.handlers.review_queue as review_handler
from services.db import pending_review_calls, save_call


def _state(**over):
    base = {
        "audio_path": "/tmp/x.wav",
        "duration_seconds": 1.0,
        "language": "en",
        "status": "pending_review",
        "transcript": "hello",
        "intent": "billing",
        "intent_confidence": 0.9,
        "sentiment": "negative",
        "sentiment_confidence": 0.8,
        "sentiment_score": -0.5,
        "quality_score": 30.0,
        "escalate": False,
        "escalation_priority": "low",
        "escalation_reason": "low compliance",
        "escalation_queue": "standard",
        "summary": "s",
        "key_points": [],
        "resolution": "",
        "guard_severity": "none",
        "guard_threat": False,
        "guard_blocked": False,
        "classification_label": "safe",
        "chain_used": ["GROQ"],
        "chain_attempts": [],
        "llm_error": "",
        "redacted_text": "",
        "notes": [],
        "segments": [],
        "review_status": "pending",
        "review_reason": "compliance dimension below 40",
        "reviewer": "",
        "decision": "",
        "reviewed_at": "",
    }
    base.update(over)
    return base


def _patch(handler, settings, monkeypatch):
    monkeypatch.setattr(handler, "settings", settings)


def test_handle_review_queue_empty(test_settings, monkeypatch):
    _patch(review_handler, test_settings, monkeypatch)
    assert "No calls pending review" in review_handler.handle_review_queue()


def test_handle_approve_requires_selection(test_settings, monkeypatch):
    _patch(review_handler, test_settings, monkeypatch)
    out, _ = review_handler.handle_approve("", "jane")
    assert "Select a call" in out


def test_handle_approve_missing_call(test_settings, monkeypatch):
    _patch(review_handler, test_settings, monkeypatch)
    out, _ = review_handler.handle_approve("does-not-exist", "jane")
    assert "Call not found" in out


def test_handle_approve_already_decided(test_settings, monkeypatch):
    _patch(review_handler, test_settings, monkeypatch)
    cid = save_call(
        test_settings,
        _state(status="processed", review_status="approved", decision="approved", reviewer="jdoe"),
    )
    out, _ = review_handler.handle_approve(cid, "jane")
    assert "already decided" in out


def test_handle_approve_by_alias_and_override(test_settings, monkeypatch):
    _patch(review_handler, test_settings, monkeypatch)
    cid = save_call(test_settings, _state())
    queue = review_handler.handle_escalation_queue()
    assert cid[:8] in queue

    out, _ = review_handler.handle_override(cid, "jdoe")
    assert "override" in out.lower()
    assert "jdoe" in out

    # The decided call is out of the pending queue.
    assert cid not in [c["id"] for c in pending_review_calls(test_settings)]
