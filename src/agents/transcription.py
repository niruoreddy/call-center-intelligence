"""Transcription agent — wraps faster-whisper into the workflow."""

from __future__ import annotations

from agents.models import TranscriptionResult, TranscriptSegment
from utils.audio import transcribe_audio


def transcribe(
    path: str, model_size: str = "base", language: str | None = None
) -> tuple[TranscriptionResult, dict]:
    raw = transcribe_audio(path, model_size=model_size, language=language)
    segments = [
        TranscriptSegment(start=s["start"], end=s["end"], text=s["text"]) for s in raw.get("segments", [])
    ]
    out = TranscriptionResult(
        text=raw.get("text", ""),
        segments=segments,
        language=raw.get("language", language or "en"),
        duration_seconds=raw.get("duration_seconds", 0.0),
        model_size=raw.get("model_size", model_size),
        confidence=raw.get("confidence", 0.0),
    )
    return out, {"provider": "faster-whisper", "model_size": model_size}
