"""Stages 3–6 — the LLM agents: intent, sentiment, summary and the code-scored quality check."""

from __future__ import annotations

from agents.intent import classify_intent
from agents.quality import score_quality
from agents.sentiment import analyze_sentiment
from agents.summarize import summarize
from services.audit import record
from workflow.guarded import node_guarded
from workflow.llm_trace import chain_partials, record_llm_trace
from workflow.redaction import redact_text, redact_texts
from workflow.state import AgentState, settings_from


@node_guarded(
    "intent",
    lambda _state: {
        "intent": "other",
        "intent_confidence": 0.0,
        "intent_rationale": "",
        "intent_sub_category": "",
    },
)
def intent_node(state: AgentState) -> dict:
    settings = settings_from(state)
    transcript = state.get("transcript", "")
    out, result = classify_intent(transcript, settings)
    record_llm_trace(settings, result, state.get("call_id", ""))
    return {
        "intent": redact_text(out.intent),
        "intent_confidence": out.confidence,
        "intent_rationale": redact_text(out.rationale),
        "intent_sub_category": redact_text(out.sub_category),
        "llm_error": "",
        **chain_partials(state, result),
    }


@node_guarded(
    "sentiment", lambda _state: {"sentiment": "neutral", "sentiment_confidence": 0.0, "sentiment_score": 0.0}
)
def sentiment_node(state: AgentState) -> dict:
    settings = settings_from(state)
    transcript = state.get("transcript", "")
    out, result = analyze_sentiment(transcript, settings)
    record_llm_trace(settings, result, state.get("call_id", ""))
    return {
        "sentiment": redact_text(out.sentiment),
        "sentiment_confidence": out.confidence,
        "sentiment_score": out.overall_score,
        "llm_error": "",
        **chain_partials(state, result),
    }


@node_guarded(
    "quality",
    lambda _state: {
        "quality_score": 0.0,
        "quality_issues": ["quality scoring failed"],
        "quality_rationale": "",
        "qa_dimensions": {},
        "qa_incomplete": True,
        "qa_incomplete_dimensions": [],
    },
)
def quality_node(state: AgentState) -> dict:
    settings = settings_from(state)
    transcript = state.get("transcript", "")
    summary = state.get("summary", "")
    segments = state.get("segments", []) or []
    out, trace = score_quality(transcript, settings, summary=summary, segments=segments)
    record_llm_trace(settings, trace if hasattr(trace, "attempts") else None, state.get("call_id", ""))
    record(
        "QA scored",
        call_id=state.get("call_id", ""),
        settings=settings,
        overall_score=round(float(out.overall_score or 0.0), 1),
        qa_incomplete=bool(out.qa_incomplete),
        incomplete_dimensions=list(out.incomplete_dimensions or []),
        llm_reported_total=getattr(out, "llm_reported_total", None),
    )
    return {
        "quality_score": out.overall_score,
        "quality_issues": redact_texts(out.issues),
        "quality_rationale": redact_text(out.rationale),
        "qa_dimensions": out.qa_payload(),
        "qa_incomplete": out.qa_incomplete,
        "qa_incomplete_dimensions": list(out.incomplete_dimensions),
        "llm_error": "",
        **chain_partials(state, trace if hasattr(trace, "attempts") else None),
    }


@node_guarded("summarize", lambda _state: {"summary": "", "key_points": [], "resolution": ""})
def summarize_node(state: AgentState) -> dict:
    settings = settings_from(state)
    transcript = state.get("transcript", "")
    out, result = summarize(transcript, settings)
    record_llm_trace(settings, result, state.get("call_id", ""))
    return {
        "summary": redact_text(out.summary),
        "key_points": redact_texts(out.key_points),
        "resolution": redact_text(out.resolution),
        "llm_error": "",
        **chain_partials(state, result),
    }
