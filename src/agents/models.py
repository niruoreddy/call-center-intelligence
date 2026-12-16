"""Pydantic models shared across agents and the workflow state."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# --- Transcription --------------------------------------------------------
class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class TranscriptionResult(BaseModel):
    text: str
    segments: list[TranscriptSegment] = Field(default_factory=list)
    language: str = "en"
    duration_seconds: float = 0.0
    model_size: str = "base"
    confidence: float = 0.0


# --- Intent ----------------------------------------------------------------
class IntentOutput(BaseModel):
    intent: str = "general_inquiry"
    confidence: float = 0.0
    rationale: str = ""
    sub_category: str = ""


# --- Sentiment -------------------------------------------------------------
class SentimentOutput(BaseModel):
    sentiment: str = "neutral"  # positive | neutral | negative
    confidence: float = 0.0
    overall_score: float = 0.0  # -1.0 to 1.0
    rationale: str = ""


# --- Quality ---------------------------------------------------------------
class QualityOutput(BaseModel):
    overall_score: float = 0.0  # 0..100
    greeting_ok: bool = False
    problem_addressed: bool = False
    empathy_present: bool = False
    closure_present: bool = False
    issues: list[str] = Field(default_factory=list)
    rationale: str = ""


# --- Summary ---------------------------------------------------------------
class SummaryOutput(BaseModel):
    summary: str = ""
    key_points: list[str] = Field(default_factory=list)
    resolution: str = ""


# --- Escalation ------------------------------------------------------------
class EscalationOutput(BaseModel):
    escalate: bool = False
    priority: str = "low"  # low | medium | high | critical
    reason: str = ""
    suggested_queue: str = "standard"


# --- Workflow state --------------------------------------------------------
class WorkflowState(BaseModel):
    """The full state passed through the LangGraph workflow."""

    audio_path: str = ""
    transcript: str = ""
    segments: list[dict] = Field(default_factory=list)
    language: str = "en"
    duration_seconds: float = 0.0
    transcription_confidence: float = 0.0
    guard_threat: bool = False
    guard_reasons: list[str] = Field(default_factory=list)
    guard_severity: str = "none"
    guard_blocked: bool = False
    redacted_text: str = ""
    classification_label: str = "safe"
    intent: str = "general_inquiry"
    intent_confidence: float = 0.0
    intent_rationale: str = ""
    intent_sub_category: str = ""
    sentiment: str = "neutral"
    sentiment_confidence: float = 0.0
    sentiment_score: float = 0.0
    quality_score: float = 0.0
    quality_issues: list[str] = Field(default_factory=list)
    quality_rationale: str = ""
    escalate: bool = False
    escalation_priority: str = "low"
    escalation_reason: str = ""
    escalation_queue: str = "standard"
    summary: str = ""
    key_points: list[str] = Field(default_factory=list)
    resolution: str = ""
    # LLM chain diagnostics
    chain_used: list[str] = Field(default_factory=list)
    chain_attempts: list[str] = Field(default_factory=list)
    llm_error: str = ""
    # Metadata
    call_id: str = ""
    duration_seconds_display: float = 0.0
    # Final verdict
    status: str = "pending"  # pending|blocked|processed|failed
    notes: list[str] = Field(default_factory=list)


def state_defaults() -> dict[str, Any]:
    return WorkflowState().model_dump()
