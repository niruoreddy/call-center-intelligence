"""Stage 2 — speech-to-text (with cache, cleaning, diarization) and the no-speech / failure routing."""

from __future__ import annotations

from agents.transcription import transcribe
from security.classifier import classify
from security.guard import gate_input
from security.guard import redact_pii as _redact_pii
from services.audit import record
from services.db import get_cached_transcription, increment_cache_hits, put_cached_transcription
from utils.audio import DECODE_SETTINGS_VERSION, audio_sha256, transcription_cache_key
from utils.config import Settings
from utils.diarize import label_speakers
from utils.transcript_clean import clean_transcript
from workflow.redaction import redact_segments, redact_text
from workflow.state import AgentState, settings_from


def _no_speech_result(
    state: AgentState,
    settings: Settings,
    notes: list,
    call_id: str,
    language: str = "en",
    duration_seconds: float = 0.0,
) -> dict:
    """Helper for the no-speech path: the call is marked no_speech and persisted
    without raising."""
    return {
        "transcript": "",
        "segments": [],
        "language": language,
        "duration_seconds": float(duration_seconds or 0.0),
        "transcription_confidence": 0.0,
        "guard_threat": False,
        "guard_reasons": [],
        "guard_severity": "none",
        "guard_blocked": False,
        "classification_label": "safe",
        "redacted_text": "",
        "status": "no_speech",
        "notes": notes + ["no speech detected"],
        "call_id": call_id,
        "settings": settings,
    }


def _audit_guard(settings, call_id, guard, redaction_count=0, redaction_types=()):
    """Audit-log what the security guard decided (and that the call was blocked, if so)."""
    record(
        "guard assessed",
        settings=settings,
        call_id=call_id,
        severity=guard.severity,
        reasons=list(guard.reasons),
        redaction_count=redaction_count,
        redaction_types=list(redaction_types),
    )
    if guard.severity == "high":
        record("blocked", settings=settings, call_id=call_id, severity="high", reasons=list(guard.reasons))


def _transcribed_result(
    state: AgentState,
    settings: Settings,
    notes: list,
    call_id: str,
    note: str,
    *,
    transcript: str,
    segments: list,
    language: str,
    duration_seconds: float,
    confidence: float,
    guard,
    classification,
) -> dict:
    """The state update for a transcribed (or blocked) call — same shape for cache hits and fresh runs."""
    blocked = guard.severity == "high"
    return {
        "transcript": transcript,
        "segments": segments,
        "language": language,
        "duration_seconds": duration_seconds,
        "transcription_confidence": confidence,
        "guard_threat": guard.threat_detected or state.get("guard_threat", False),
        "guard_reasons": list(guard.reasons),
        "guard_severity": guard.severity,
        "guard_blocked": blocked,
        "guard_sensitive": list(guard.sensitive),
        "guard_masked": dict(guard.masked),
        "classification_label": classification.label,
        "redacted_text": transcript,
        "status": "blocked" if blocked else "transcribed",
        "notes": notes + [note],
        "call_id": call_id,
        "settings": settings,
    }


def transcribe_node(state: AgentState) -> dict:
    settings = settings_from(state)
    notes = list(state.get("notes", []) or [])
    call_id = state.get("call_id", "")
    try:
        audio_path = state["audio_path"]
        if not audio_path:
            raise FileNotFoundError("No audio path in state")
        raw_hash = audio_sha256(audio_path)
        cache_key = transcription_cache_key(raw_hash, settings.whisper_model, "auto")
        record(
            "transcription started",
            call_id=call_id,
            settings=settings,
            model_size=settings.whisper_model,
            device=settings.whisper_device,
        )

        # ---- Cache hit: reuse the redacted transcript without loading the model ----
        cached = get_cached_transcription(settings, cache_key)
        if cached is not None:
            increment_cache_hits(settings, cache_key)
            record(
                "transcription cache hit",
                call_id=call_id,
                settings=settings,
                hits=(cached.get("hits", 0) or 0) + 1,
            )
            segments = redact_segments(cached.get("segments") or [])
            if not segments:
                # The cached call had no speech — keep that outcome without raising.
                return _no_speech_result(
                    state,
                    settings,
                    notes,
                    call_id,
                    language=cached.get("language", "en"),
                    duration_seconds=cached.get("duration_seconds", 0.0),
                )
            redacted_transcript = cached.get("text", "") or ""
            guard = gate_input(redacted_transcript)
            classification = classify(redacted_transcript)
            _audit_guard(settings, call_id, guard)
            return _transcribed_result(
                state,
                settings,
                notes,
                call_id,
                "transcribed (cache hit)",
                transcript=redacted_transcript,
                segments=segments,
                language=cached.get("language", "en"),
                duration_seconds=cached.get("duration_seconds", 0.0),
                confidence=cached.get("confidence", 0.0),
                guard=guard,
                classification=classification,
            )

        # ---- Cache miss: transcribe -> clean -> diarize -> redact -> cache -> guard ----
        result, metadata = transcribe(
            audio_path, model_size=settings.whisper_model, device=settings.whisper_device
        )
        raw_segments = [s.model_dump() for s in result.segments]
        cleaned = clean_transcript(raw_segments)
        labelled = label_speakers(cleaned)

        if not labelled:
            # Nothing speech-like left — mark the call no_speech and persist it
            # without raising (clean_transcript returns [] when only tags remain).
            record("no speech", call_id=call_id, settings=settings, language=result.language)
            put_cached_transcription(
                settings,
                cache_key,
                raw_hash,
                settings.whisper_model,
                "",
                [],
                language=result.language,
                duration=result.duration_seconds,
                confidence=result.confidence,
                decode_settings_version=DECODE_SETTINGS_VERSION,
            )
            return _no_speech_result(
                state,
                settings,
                notes,
                call_id,
                language=result.language,
                duration_seconds=result.duration_seconds,
            )

        raw_transcript = " ".join(s.get("text", "") for s in labelled).strip()
        guard = gate_input(raw_transcript)
        classification = classify(guard.redacted_text)
        # Redaction metadata for the audit log (never the text itself).
        redaction = _redact_pii(raw_transcript)
        redaction_count = redaction.count
        redaction_types = list(redaction.redacted)
        redacted_transcript = guard.redacted_text
        redacted_segments = redact_segments(labelled)

        record(
            "transcription completed",
            settings=settings,
            call_id=call_id,
            language=result.language,
            duration_seconds=round(result.duration_seconds, 2),
            confidence=round(result.confidence, 3),
            segments=len(redacted_segments),
            device=str(metadata.get("device", "auto")),
        )
        put_cached_transcription(
            settings,
            cache_key,
            raw_hash,
            settings.whisper_model,
            redacted_transcript,
            redacted_segments,
            language=result.language,
            duration=result.duration_seconds,
            confidence=result.confidence,
            decode_settings_version=DECODE_SETTINGS_VERSION,
        )
        _audit_guard(settings, call_id, guard, redaction_count, redaction_types)
        return _transcribed_result(
            state,
            settings,
            notes,
            call_id,
            "transcribed",
            transcript=redacted_transcript,
            segments=redacted_segments,
            language=result.language,
            duration_seconds=result.duration_seconds,
            confidence=result.confidence,
            guard=guard,
            classification=classification,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "failed",
            "llm_error": redact_text(str(exc)),
            "notes": notes + [redact_text(f"transcription failed: {exc}")],
            "guard_blocked": False,
            "call_id": state.get("call_id", ""),
            "settings": settings,
        }


def route_after_transcribe(state: AgentState) -> str:
    if state.get("guard_blocked"):
        return "blocked"
    if state.get("status") == "no_speech":
        return "no_speech"
    if state.get("status") == "failed":
        return "failed"
    return "agents"
