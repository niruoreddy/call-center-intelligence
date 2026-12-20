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
from security.guard import redact_pii as _redact_pii
from services.audit import record
from services.db import (
    get_cached_transcription,
    increment_cache_hits,
    new_call_id,
    put_cached_transcription,
    save_call,
)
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


def _record_llm_trace(settings, result, call_id: str = "") -> None:
    """Append one audit row per LLM attempt (provider, model, ok, latency; no content)."""
    if result is None:
        return
    try:
        if isinstance(result, dict):
            provider = str(result.get("provider", "?"))
            if provider == "skipped":
                return
            record(
                "llm attempt",
                call_id=call_id,
                settings=settings,
                provider=provider,
                model=str(result.get("model", "?")),
                ok=True,
                latency_ms=int(result.get("latency_ms", 0) or 0),
            )
            return
        attempts = list(getattr(result, "attempts", None) or [])
        for a in attempts:
            record(
                "llm attempt",
                call_id=call_id,
                settings=settings,
                provider=str(getattr(a, "provider", "?")),
                model=str(getattr(a, "model", "?")),
                ok=bool(getattr(a, "ok", False)),
                latency_ms=int(getattr(a, "latency_ms", 0) or 0),
            )
        record(
            "llm attempt",
            call_id=call_id,
            settings=settings,
            provider=str(getattr(result, "provider", "?")),
            model=str(getattr(result, "model", "?")),
            ok=True,
            latency_ms=int(getattr(result, "latency_ms", 0) or 0),
        )
    except Exception:  # noqa: BLE001
        pass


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

    record("call received", call_id=state.get("call_id", ""), settings=_settings(state), severity="info")

    from utils.audio import validate_audio_file

    try:
        info = validate_audio_file(audio_path)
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

    record(
        "audio validated",
        call_id=state.get("call_id", ""),
        settings=_settings(state),
        severity="info",
        audio_format=info.format,
        size_bytes=info.size_bytes,
    )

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
    record("persisted", call_id=sid or state.get("call_id", ""), settings=settings, status="blocked")
    return {"call_id": sid, "notes": new_state["notes"]}


def _redact_text(text) -> str:
    """Redact PII from a single text field (idempotent, storage-safe)."""
    return redact_pii(text or "").text


def _redact_texts(texts) -> list:
    return [_redact_text(t) for t in (texts or [])]


def _audio_sha256(audio_path: str) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(audio_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def transcribe_node(state: AgentState) -> dict:
    settings = _settings(state)
    notes = list(state.get("notes", []) or [])
    try:
        audio_path = state["audio_path"]
        audio_id = _audio_sha256(audio_path)
        call_id = state.get("call_id", "")
        record("transcription started", call_id=call_id, settings=settings, model_size=settings.whisper_model)

        cached = get_cached_transcription(settings, audio_id)
        if cached is not None:
            # Cache hit — the redacted transcript is reused without re-transcribing.
            increment_cache_hits(settings, audio_id)
            record(
                "transcription cache hit", call_id=call_id, settings=settings, hits=cached.get("hits", 0) + 1
            )
            segments = [
                {
                    **(s if isinstance(s, dict) else {"start": 0.0, "end": 0.0, "text": str(s)}),
                    "text": _redact_text((s or {}).get("text", "") if isinstance(s, dict) else str(s)),
                }
                for s in (cached.get("segments") or [])
            ]
            redacted_transcript = cached.get("text", "")
            guard = gate_input(redacted_transcript)
            classification = classify(redacted_transcript)
            blocked = guard.severity == "high"
            record(
                "guard assessed",
                settings=settings,
                call_id=call_id,
                severity=guard.severity,
                reasons=list(guard.reasons),
                redaction_count=0,
                redaction_types=[],
            )
            if blocked:
                record(
                    "blocked",
                    call_id=call_id,
                    settings=settings,
                    severity="high",
                    reasons=list(guard.reasons),
                )
            return {
                "transcript": redacted_transcript,
                "segments": segments,
                "language": cached.get("language", "en"),
                "duration_seconds": cached.get("duration_seconds", 0.0),
                "transcription_confidence": cached.get("confidence", 0.0),
                "guard_threat": guard.threat_detected or state.get("guard_threat", False),
                "guard_reasons": list(guard.reasons),
                "guard_severity": guard.severity,
                "guard_blocked": blocked,
                "classification_label": classification.label,
                "redacted_text": redacted_transcript,
                "status": "blocked" if blocked else "transcribed",
                "notes": notes + ["transcribed (cache hit)"],
                "call_id": call_id,
                "settings": settings,
            }

        result, _ = transcribe(audio_path, model_size=settings.whisper_model)
        raw_transcript = result.text.strip()
        guard = gate_input(raw_transcript)
        classification = classify(raw_transcript)
        blocked = guard.severity == "high"
        # Redaction metadata for the audit log (never the text itself).
        redaction = _redact_pii(raw_transcript)
        redaction_count = redaction.count
        redaction_types = list(redaction.redacted)
        # Everything downstream reads the redacted text only — the raw transcript
        # never enters the state, the database, a note, an error message or a log line.
        redacted_transcript = guard.redacted_text
        segments = [
            {**s, "text": _redact_text(s.get("text", ""))} for s in [s.model_dump() for s in result.segments]
        ]
        record(
            "transcription completed",
            settings=settings,
            call_id=call_id,
            language=result.language,
            duration_seconds=round(result.duration_seconds, 2),
            confidence=round(result.confidence, 3),
            segments=len(segments),
        )
        put_cached_transcription(
            settings,
            audio_id,
            settings.whisper_model,
            redacted_transcript,
            segments,
            language=result.language,
            duration=result.duration_seconds,
            confidence=result.confidence,
        )
        record(
            "guard assessed",
            settings=settings,
            call_id=call_id,
            severity=guard.severity,
            reasons=list(guard.reasons),
            redaction_count=redaction_count,
            redaction_types=redaction_types,
        )
        if blocked:
            record(
                "blocked",
                settings=settings,
                call_id=call_id,
                severity="high",
                reasons=list(guard.reasons),
            )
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
            "call_id": call_id,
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
        out, result = classify_intent(transcript, settings)
        _record_llm_trace(settings, result, state.get("call_id", ""))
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
        out, result = analyze_sentiment(transcript, settings)
        _record_llm_trace(settings, result, state.get("call_id", ""))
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
        out, trace = score_quality(transcript, settings, summary=summary, segments=segments)
        _record_llm_trace(settings, trace if hasattr(trace, "attempts") else None, state.get("call_id", ""))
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
        out, result = summarize(transcript, settings)
        _record_llm_trace(settings, result, state.get("call_id", ""))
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
        out, result = decide_escalation(
            transcript, state.get("quality_score", 0.0), state.get("sentiment_score", 0.0), settings
        )
        _record_llm_trace(settings, result, state.get("call_id", ""))
        record(
            "escalation decision",
            call_id=state.get("call_id", ""),
            settings=settings,
            escalate=bool(out.escalate),
            priority=str(out.priority or ""),
            queue=str(out.suggested_queue or ""),
        )
        if out.escalate:
            record(
                "supervisor review requested",
                call_id=state.get("call_id", ""),
                settings=settings,
                priority=str(out.priority or ""),
                queue=str(out.suggested_queue or ""),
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
    record(
        "persisted",
        call_id=sid or state.get("call_id", ""),
        settings=settings,
        status="processed",
        escalate=bool(state.get("escalate")),
    )
    if state.get("escalate"):
        record(
            "supervisor review decided",
            call_id=sid or state.get("call_id", ""),
            settings=settings,
            escalate=True,
            priority=str(state.get("escalation_priority", "")),
            queue=str(state.get("escalation_queue", "")),
        )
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
    record("persisted", call_id=sid or state.get("call_id", ""), settings=settings, status="failed")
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
    if not call_id:
        call_id = new_call_id()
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
