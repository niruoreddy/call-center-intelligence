"""The thresholds that decide colours and call-health buckets (src/ui/scoring.py)."""

import pytest

from ui.scoring import health, quality_tone, sentiment_tone


@pytest.mark.parametrize(
    ("score", "tone", "label"),
    [
        (-0.9, "bad", "Very negative"),
        (-0.5, "bad", "Very negative"),
        (-0.3, "warn", "Negative"),
        (0.0, "muted", "Neutral"),
        (0.3, "ok", "Positive"),
        (0.8, "ok", "Very positive"),
    ],
)
def test_sentiment_tone(score, tone, label):
    assert sentiment_tone(score) == (tone, label)


@pytest.mark.parametrize(
    ("q", "tone"), [(10, "bad"), (49.9, "bad"), (50, "warn"), (69, "warn"), (70, "ok"), (100, "ok")]
)
def test_quality_tone(q, tone):
    assert quality_tone(q) == tone


def _call(**over):
    base = {
        "status": "processed",
        "quality_score": 85,
        "sentiment_score": 0.2,
        "escalate": False,
        "escalation_priority": "low",
        "guard_blocked": False,
    }
    base.update(over)
    return base


def test_health_buckets():
    assert health(_call()) == "good"
    assert health(_call(quality_score=60)) == "watch"
    assert health(_call(sentiment_score=-0.3)) == "watch"
    assert health(_call(escalate=True, escalation_priority="medium")) == "watch"
    assert health(_call(status="pending_review")) == "watch"
    assert health(_call(quality_score=40)) == "attention"
    assert health(_call(sentiment_score=-0.7)) == "attention"
    assert health(_call(escalate=True, escalation_priority="critical")) == "attention"
    assert health(_call(status="blocked")) == "attention"
    assert health(_call(guard_blocked=True)) == "attention"
    assert health(_call(status="failed")) == "attention"
    assert health(_call(status="no_speech", quality_score=0)) == "info"
