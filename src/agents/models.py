"""Pydantic models shared across agents and the workflow state."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# --- Transcription --------------------------------------------------------
class Word(BaseModel):
    start: float = 0.0
    end: float = 0.0
    word: str = ""
    probability: float = 0.0


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str
    words: list[Word] = Field(default_factory=list)
    speaker: str = ""  # "Agent" | "Customer" | "" (unlabelled)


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
# Documented thresholds used to derive the legacy booleans from the five
# dimension scores (so nothing else breaks). A dimension >= 60 means the call
# demonstrated that behavior; below 60 it did not.
GREETING_THRESHOLD = 60.0
PROBLEM_ADDRESSED_THRESHOLD = 60.0
EMPATHY_THRESHOLD = 60.0
CLOSURE_THRESHOLD = 60.0


class DimensionScore(BaseModel):
    score: float = 0.0  # 0..100 (clamped)
    justification: str = ""
    timestamps: list[str] = Field(default_factory=list)


class ComplianceFlag(BaseModel):
    flag: str = ""
    severity: str = "minor"  # minor | major | critical
    timestamp: str = ""


class QualityOutput(BaseModel):
    # Five weighted dimensions (0..100). The overall score is computed in code
    # from these, never trusted from the model.
    dimensions: dict[str, DimensionScore] = Field(default_factory=dict)
    compliance_flags: list[ComplianceFlag] = Field(default_factory=list)
    # Legacy booleans — derived from the dimensions, never set by the model.
    greeting_ok: bool = False
    problem_addressed: bool = False
    empathy_present: bool = False
    closure_present: bool = False
    issues: list[str] = Field(default_factory=list)
    rationale: str = ""
    overall_score: float = 0.0  # computed in code from dimensions
    llm_reported_total: float | None = None  # audit only, never used for scoring
    # Metadata about the scoring run
    qa_incomplete: bool = False
    incomplete_dimensions: list[str] = Field(default_factory=list)
    weights: dict[str, float] = Field(default_factory=dict)
    prompt_transcript: str = ""  # redacted transcript used for the QA prompt (audit only)

    def qa_payload(self) -> dict:
        """Serializable dimensions payload persisted on the call."""
        incomplete = set(self.incomplete_dimensions)
        dimensions: dict[str, dict] = {}
        for name, dim in self.dimensions.items():
            dimensions[name] = {
                "score": dim.score,
                "weight": self.weights.get(name, 0.0),
                "justification": dim.justification,
                "timestamps": list(dim.timestamps),
                "valid": name not in incomplete,
            }
        return {
            "dimensions": dimensions,
            "weights": dict(self.weights),
            "overall_score": self.overall_score,
            "flags": [
                {"flag": f.flag, "severity": f.severity, "timestamp": f.timestamp}
                for f in self.compliance_flags
            ],
            "llm_reported_total": self.llm_reported_total,
            "incomplete_dimensions": list(self.incomplete_dimensions),
            "qa_incomplete": self.qa_incomplete,
        }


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
    qa_dimensions: dict = Field(default_factory=dict)
    qa_incomplete: bool = False
    qa_incomplete_dimensions: list[str] = Field(default_factory=list)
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
