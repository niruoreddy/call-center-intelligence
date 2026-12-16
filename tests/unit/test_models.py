"""Unit tests for agents/models.py — the Pydantic models."""

from agents.models import (
    EscalationOutput,
    IntentOutput,
    QualityOutput,
    SentimentOutput,
    SummaryOutput,
    TranscriptionResult,
    TranscriptSegment,
    WorkflowState,
    state_defaults,
)


def test_transcript_segment_validates():
    seg = TranscriptSegment(start=0.0, end=1.5, text="hello")
    assert seg.end == 1.5


def test_transcription_result_defaults():
    r = TranscriptionResult(text="hello")
    assert r.segments == []
    assert r.language == "en"


def test_intent_output():
    o = IntentOutput(intent="billing", confidence=0.9)
    assert o.intent == "billing"


def test_sentiment_output():
    o = SentimentOutput(sentiment="negative", overall_score=-0.7)
    assert o.overall_score == -0.7


def test_quality_output():
    o = QualityOutput(overall_score=75.0, issues=["no greeting"])
    assert o.issues == ["no greeting"]


def test_summary_output():
    o = SummaryOutput(summary="done", key_points=["a"], resolution="ok")
    assert o.key_points == ["a"]


def test_escalation_output():
    o = EscalationOutput(escalate=True, priority="high")
    assert o.escalate is True
    assert o.priority == "high"


def test_workflow_state_defaults_build():
    WorkflowState()
    d = state_defaults()
    assert isinstance(d, dict)
    assert d["intent"] == "general_inquiry"
    assert d["status"] == "pending"
    assert d["escalate"] is False
