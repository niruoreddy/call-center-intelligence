"""Unit tests for services/reports.py — PDF generation."""

from services.reports import _chunk, _fmt_dt, generate_batch_report, generate_report


def _call(**over):
    base = {
        "id": "test-call-0001",
        "created_at": "2026-01-01T10:00:00",
        "status": "processed",
        "audio_filename": "call.wav",
        "duration_seconds": 8.5,
        "language": "en",
        "transcript": "This is a great call. The agent was very helpful. " * 5,
        "intent": "billing",
        "intent_confidence": 0.88,
        "sentiment": "negative",
        "sentiment_score": -0.4,
        "sentiment_confidence": 0.8,
        "quality_score": 72.0,
        "escalate": True,
        "escalation_priority": "high",
        "escalation_queue": "supervisor",
        "summary": "A frustrated billing call.",
        "key_points": ["double charge", "refund"],
        "resolution": "Refund issued",
        "guard_severity": "none",
        "guard_blocked": False,
        "classification_label": "safe",
        "chain_used": ["GROQ"],
        "redacted_text": "",
        "segments": [],
    }
    base.update(over)
    return base


def test_fmt_dt():
    assert _fmt_dt(None) == "unknown"
    assert "2026-01-01" in _fmt_dt("2026-01-01T10:00:00")


def test_chunk():
    out = list(_chunk("abcdefg", 3))
    assert out == ["abc", "def", "g"]


def test_generate_report_creates_pdf(test_settings):
    path = generate_report(_call(), test_settings)
    assert path.exists()
    assert path.stat().st_size > 100
    assert path.suffix == ".pdf"


def test_generate_batch_report_creates_pdf(test_settings):
    calls = [_call(id="a"), _call(id="b"), _call(id="c")]
    path = generate_batch_report(calls, test_settings)
    assert path.exists()
    assert path.stat().st_size > 100


def test_generate_report_with_qa_dims_flags_and_incomplete(test_settings):
    call = _call(
        qa_dimensions={
            "dimensions": {
                "professionalism": {
                    "score": 70.0,
                    "weight": 0.15,
                    "justification": "Good greeting [00:01].",
                    "timestamps": ["[00:01]"],
                    "valid": True,
                },
                "empathy": {
                    "score": 50.0,
                    "weight": 0.20,
                    "justification": "Meh [00:02].",
                    "timestamps": ["[00:02]"],
                    "valid": True,
                },
            },
            "weights": {"professionalism": 0.15, "empathy": 0.20},
            "overall_score": 61.0,
            "flags": [{"flag": "no closure", "severity": "major", "timestamp": "[00:09]"}],
            "llm_reported_total": 99,
            "incomplete_dimensions": ["compliance"],
            "qa_incomplete": True,
        },
        qa_incomplete=True,
    )
    path = generate_report(call, test_settings)
    assert path.exists()
    assert path.stat().st_size > 100


def test_fmt_dt_handles_unparseable_string():
    assert _fmt_dt("not-a-date") == "not-a-date"
