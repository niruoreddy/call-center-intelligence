"""Unit tests for ui/handlers/shared.py — helpers (52% coverage)."""

import ui.handlers.shared as shared
from services.db import save_call


def test_fmt_time_empty_returns_dash():
    assert shared.fmt_time("") == "—"
    assert shared.fmt_time(None) == "—"


def test_fmt_time_parses_iso():
    assert shared.fmt_time("2026-01-01T10:30:45") == "2026-01-01 10:30"


def test_fmt_time_returns_raw_for_junk():
    assert shared.fmt_time("not-a-date") == "not-a-date"


def test_status_emoji_known_and_unknown():
    assert shared.status_emoji("processed") == "✅"
    assert shared.status_emoji("no_speech") == "🔇"
    assert shared.status_emoji("mystery") == "•"


def test_recent_call_choices(test_settings, monkeypatch):
    monkeypatch.setattr(shared, "settings", test_settings)
    cid = save_call(
        test_settings,
        {
            "audio_path": "/tmp/x.wav",
            "duration_seconds": 1.0,
            "language": "en",
            "status": "processed",
            "transcript": "hello",
            "intent": "billing",
            "intent_confidence": 0.9,
            "sentiment": "negative",
            "sentiment_confidence": 0.8,
            "sentiment_score": -0.5,
            "quality_score": 70.0,
            "escalate": False,
            "escalation_priority": "low",
            "escalation_reason": "",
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
        },
    )

    choices = shared.recent_call_choices(limit=5)
    ids = [c[1] for c in choices]
    assert cid in ids
    label = next(c[0] for c in choices if c[1] == cid)
    assert cid[:8] in label
    assert "q=70" in label
