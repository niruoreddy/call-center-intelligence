"""Shared types for the pipeline: the state dict passed between nodes."""

from __future__ import annotations

from typing import Any, TypedDict

from utils.config import Settings, load_settings


class AgentState(TypedDict, total=False):
    audio_path: str
    transcript: str
    segments: list
    language: str
    duration_seconds: float
    transcription_confidence: float
    guard_threat: bool
    guard_reasons: list
    guard_severity: str
    guard_blocked: bool
    guard_sensitive: list
    guard_masked: dict
    redacted_text: str
    classification_label: str
    intent: str
    intent_confidence: float
    intent_rationale: str
    intent_sub_category: str
    sentiment: str
    sentiment_confidence: float
    sentiment_score: float
    quality_score: float
    quality_issues: list
    quality_rationale: str
    qa_dimensions: dict
    qa_incomplete: bool
    qa_incomplete_dimensions: list
    escalate: bool
    escalation_priority: str
    escalation_reason: str
    escalation_queue: str
    summary: str
    key_points: list
    resolution: str
    chain_used: list
    chain_attempts: list
    llm_error: str
    call_id: str
    status: str
    notes: list
    settings: Any
    review_status: str
    review_reason: str
    ticket_ref: str
    reviewer: str
    decision: str
    reviewed_at: str


def settings_from(state: AgentState) -> Settings:
    return state.get("settings") or load_settings()
