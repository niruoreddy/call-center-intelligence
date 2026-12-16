"""Unit tests for services/db.py — persistence layer."""

from services.db import aggregate_stats, get_call, init_db, list_calls, save_call


def _state(**over):
    base = {
        "audio_path": "/tmp/x.wav",
        "duration_seconds": 12.3,
        "language": "en",
        "status": "processed",
        "transcript": "hello world",
        "intent": "billing",
        "intent_confidence": 0.9,
        "sentiment": "negative",
        "sentiment_confidence": 0.8,
        "sentiment_score": -0.6,
        "quality_score": 70.0,
        "escalate": True,
        "escalation_priority": "high",
        "escalation_reason": "poor",
        "escalation_queue": "supervisor",
        "summary": "s",
        "key_points": ["a", "b"],
        "resolution": "done",
        "guard_severity": "none",
        "guard_threat": False,
        "guard_blocked": False,
        "classification_label": "safe",
        "chain_used": ["GROQ"],
        "chain_attempts": [],
        "llm_error": "",
        "redacted_text": "",
        "notes": ["ok"],
        "segments": [{"start": 0.0, "end": 1.0, "text": "hi"}],
    }
    base.update(over)
    return base


def test_init_db_creates_tables(test_settings):
    engine, SessionLocal = init_db(test_settings)
    assert engine is not None
    assert test_settings.db_path.exists()


def test_save_and_get_call(test_settings):
    cid = save_call(test_settings, _state())
    assert cid
    fetched = get_call(test_settings, cid)
    assert fetched is not None
    assert fetched["id"] == cid
    assert fetched["intent"] == "billing"
    assert fetched["quality_score"] == 70.0
    assert fetched["escalate"] is True
    assert fetched["escalation_priority"] == "high"
    assert fetched["segments"][0]["start"] == 0.0


def test_list_calls_orders_recent_first(test_settings):
    save_call(test_settings, _state(transcript="first"))
    save_call(test_settings, _state(transcript="second"))
    rows = list_calls(test_settings, limit=10)
    assert len(rows) == 2


def test_aggregate_stats_empty(test_settings):
    stats = aggregate_stats(test_settings)
    assert stats["total_calls"] == 0
    assert stats["avg_quality"] == 0.0


def test_aggregate_stats_with_calls(test_settings):
    save_call(
        test_settings,
        _state(quality_score=80.0, sentiment_score=0.5, escalate=True, escalation_priority="high"),
    )
    stats = aggregate_stats(test_settings)
    assert stats["total_calls"] == 1
    assert stats["avg_quality"] == 80.0
    assert stats["escalations"] == 1
    assert stats["high_risk"] == 1


def test_get_call_missing_returns_none(test_settings):
    assert get_call(test_settings, "does-not-exist") is None
