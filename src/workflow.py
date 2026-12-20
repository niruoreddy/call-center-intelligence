"""LangGraph workflow for the Call Center Intelligence System.

Graph:
    intake (validate + security guard + classification)
      -> if guard blocks: persist_blocked -> END
      -> else: transcribe -> intent -> sentiment -> quality -> summarize -> escalate -> persist -> END
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from agents.escalate import decide_escalation
from agents.intent import classify_intent
from agents.quality import score_quality
from agents.sentiment import analyze_sentiment
from agents.summarize import summarize
from agents.transcription import transcribe
from security.classifier import classify
from security.guard import gate_input, redact_pii
from services.db import save_call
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


def _settings(state: AgentState) -> Settings:
    return state.get("settings") or load_settings()


def intake_node(state: AgentState) -> dict:
    audio_path = state.get("audio_path", "")
    notes = list(state.get("notes", []) or [])

    if not audio_path:
        return {
            "guard_blocked": True,
            "guard_severity": "high",
            "guard_threat": True,
            "guard_reasons": ["no audio path provided"],
            "status": "failed",
            "notes": notes + ["intake: no audio path"],
            "classification_label": "adversarial",
        }

    from utils.audio import validate_audio_file

    try:
        validate_audio_file(audio_path)
    except Exception as exc:  # noqa: BLE001
        return {
            "guard_blocked": True,
            "guard_severity": "high",
            "guard_threat": True,
            "guard_reasons": [f"invalid audio: {exc}"],
            "status": "failed",
            "notes": notes + [f"intake: invalid audio ({exc})"],
            "classification_label": "adversarial",
        }

    text_probe = f"{audio_path} {audio_path.split('/')[-1]}"
    assessment = gate_input(text_probe)
    classification = classify(text_probe)

    return {
        "guard_threat": assessment.threat_detected,
        "guard_reasons": list(assessment.reasons),
        "guard_severity": assessment.severity,
        "guard_blocked": assessment.severity == "high",
        "classification_label": classification.label,
        "redacted_text": assessment.redacted_text,
        "status": "blocked" if assessment.severity == "high" else "intake",
        "notes": notes + ["intake: audio validated"],
    }


def route_after_intake(state: AgentState) -> str:
    return "blocked" if state.get("guard_blocked") else "proceed"


def persist_blocked_node(state: AgentState) -> dict:
    settings = _settings(state)
    notes = list(state.get("notes", []) or [])
    new_state = {
        "call_id": state.get("call_id") or "",
        "status": "blocked",
        "notes": notes + ["persisted: blocked call"],
        "settings": settings,
    }
    sid = save_call(settings, {**state, **new_state, "status": "blocked"})
    return {"call_id": sid, "notes": new_state["notes"]}


def _redact_text(text) -> str:
    """Redact PII from a single text field (idempotent, storage-safe)."""
    return redact_pii(text or "").text


def _redact_texts(texts) -> list:
    return [_redact_text(t) for t in (texts or [])]


def transcribe_node(state: AgentState) -> dict:
    settings = _settings(state)
    notes = list(state.get("notes", []) or [])
    try:
        result, _ = transcribe(state["audio_path"], model_size=settings.whisper_model)
        raw_transcript = result.text.strip()
        guard = gate_input(raw_transcript)
        classification = classify(raw_transcript)
        blocked = guard.severity == "high"
        # Everything downstream reads the redacted text only — the raw transcript
        # never enters the state, the database, a note, an error message or a log line.
        redacted_transcript = guard.redacted_text
        segments = [
            {**s, "text": _redact_text(s.get("text", ""))} for s in [s.model_dump() for s in result.segments]
        ]
        return {
            "transcript": redacted_transcript,
            "segments": segments,
            "language": result.language,
            "duration_seconds": result.duration_seconds,
            "transcription_confidence": result.confidence,
            "guard_threat": guard.threat_detected or state.get("guard_threat", False),
            "guard_reasons": list(guard.reasons),
            "guard_severity": guard.severity,
            "guard_blocked": blocked,
            "classification_label": classification.label,
            "redacted_text": redacted_transcript,
            "status": "blocked" if blocked else "transcribed",
            "notes": notes + ["transcribed"],
            "call_id": state.get("call_id", ""),
            "settings": settings,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "failed",
            "llm_error": _redact_text(str(exc)),
            "notes": notes + [_redact_text(f"transcription failed: {exc}")],
            "guard_blocked": False,
            "call_id": state.get("call_id", ""),
            "settings": settings,
        }


def route_after_transcribe(state: AgentState) -> str:
    if state.get("guard_blocked"):
        return "blocked"
    if state.get("status") == "failed":
        return "failed"
    return "agents"


def intent_node(state: AgentState) -> dict:
    settings = _settings(state)
    transcript = state.get("transcript", "")
    try:
        out, _ = classify_intent(transcript, settings)
        return {
            "intent": _redact_text(out.intent),
            "intent_confidence": out.confidence,
            "intent_rationale": _redact_text(out.rationale),
            "intent_sub_category": _redact_text(out.sub_category),
            "llm_error": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "intent": "other",
            "intent_confidence": 0.0,
            "intent_rationale": "",
            "intent_sub_category": "",
            "llm_error": _redact_text(str(exc)),
        }


def sentiment_node(state: AgentState) -> dict:
    settings = _settings(state)
    transcript = state.get("transcript", "")
    try:
        out, _ = analyze_sentiment(transcript, settings)
        return {
            "sentiment": _redact_text(out.sentiment),
            "sentiment_confidence": out.confidence,
            "sentiment_score": out.overall_score,
            "llm_error": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "sentiment": "neutral",
            "sentiment_confidence": 0.0,
            "sentiment_score": 0.0,
            "llm_error": _redact_text(str(exc)),
        }


def quality_node(state: AgentState) -> dict:
    settings = _settings(state)
    transcript = state.get("transcript", "")
    summary = state.get("summary", "")
    segments = state.get("segments", []) or []
    try:
        out, _ = score_quality(transcript, settings, summary=summary, segments=segments)
        return {
            "quality_score": out.overall_score,
            "quality_issues": _redact_texts(out.issues),
            "quality_rationale": _redact_text(out.rationale),
            "qa_dimensions": out.qa_payload(),
            "qa_incomplete": out.qa_incomplete,
            "qa_incomplete_dimensions": list(out.incomplete_dimensions),
            "llm_error": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "quality_score": 0.0,
            "quality_issues": [_redact_text(str(exc))],
            "quality_rationale": "",
            "qa_dimensions": {},
            "qa_incomplete": True,
            "qa_incomplete_dimensions": [],
            "llm_error": _redact_text(str(exc)),
        }


def summarize_node(state: AgentState) -> dict:
    settings = _settings(state)
    transcript = state.get("transcript", "")
    try:
        out, _ = summarize(transcript, settings)
        return {
            "summary": _redact_text(out.summary),
            "key_points": _redact_texts(out.key_points),
            "resolution": _redact_text(out.resolution),
            "llm_error": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {"summary": "", "key_points": [], "resolution": "", "llm_error": _redact_text(str(exc))}


def escalate_node(state: AgentState) -> dict:
    settings = _settings(state)
    transcript = state.get("transcript", "")
    try:
        out, _ = decide_escalation(
            transcript, state.get("quality_score", 0.0), state.get("sentiment_score", 0.0), settings
        )
        return {
            "escalate": out.escalate,
            "escalation_priority": _redact_text(out.priority),
            "escalation_reason": _redact_text(out.reason),
            "escalation_queue": _redact_text(out.suggested_queue),
            "llm_error": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "escalate": False,
            "escalation_priority": "low",
            "escalation_reason": _redact_text(str(exc)),
            "escalation_queue": "standard",
            "llm_error": _redact_text(str(exc)),
        }


def persist_node(state: AgentState) -> dict:
    settings = _settings(state)
    notes = list(state.get("notes", []) or [])
    new_state = {**state, "settings": settings, "status": "processed", "notes": notes + ["persisted"]}
    sid = save_call(settings, new_state)
    return {"call_id": sid, "status": "processed", "notes": notes + ["persisted"]}


def failed_node(state: AgentState) -> dict:
    notes = list(state.get("notes", []) or [])
    settings = _settings(state)
    new_state = {
        **state,
        "settings": settings,
        "status": "failed",
        "notes": notes + ["persisted: failed call"],
    }
    sid = save_call(settings, new_state)
    return {"call_id": sid, "status": "failed", "notes": notes + ["persisted: failed call"]}


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("intake", intake_node)
    graph.add_node("transcribe", transcribe_node)
    graph.add_node("intent", intent_node)
    graph.add_node("sentiment", sentiment_node)
    graph.add_node("quality", quality_node)
    graph.add_node("summarize", summarize_node)
    graph.add_node("escalate", escalate_node)
    graph.add_node("persist", persist_node)
    graph.add_node("persist_blocked", persist_blocked_node)
    graph.add_node("failed", failed_node)

    graph.set_entry_point("intake")
    graph.add_conditional_edges(
        "intake", route_after_intake, {"blocked": "persist_blocked", "proceed": "transcribe"}
    )
    graph.add_conditional_edges(
        "transcribe",
        route_after_transcribe,
        {"blocked": "persist_blocked", "failed": "failed", "agents": "intent"},
    )
    graph.add_edge("intent", "sentiment")
    graph.add_edge("sentiment", "summarize")
    graph.add_edge("summarize", "quality")
    graph.add_edge("quality", "escalate")
    graph.add_edge("escalate", "persist")
    graph.add_edge("persist", END)
    graph.add_edge("persist_blocked", END)
    graph.add_edge("failed", END)
    return graph.compile()


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def run_pipeline(audio_path: str, settings: Settings | None = None, call_id: str = "") -> dict:
    settings = settings or load_settings()
    initial: dict[str, Any] = {
        "audio_path": audio_path,
        "settings": settings,
        "call_id": call_id,
        "status": "pending",
        "notes": [],
        "chain_used": [],
        "chain_attempts": [],
    }
    app = get_graph()
    return app.invoke(initial)
