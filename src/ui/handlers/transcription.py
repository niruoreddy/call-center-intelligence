"""Handlers for the Transcription tab (standalone transcript view)."""

from ui.handlers.shared import settings
from workflow import run_pipeline


def handle_transcription(audio_path):
    """Transcribe an uploaded file and return the transcript (redacted text)."""
    if not audio_path:
        return ""
    return run_pipeline(audio_path, settings=settings).get("transcript", "")
