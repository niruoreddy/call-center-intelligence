"""Handlers for the Transcript tab."""

from services.db import get_call
from ui import render
from ui.components import empty_state
from ui.handlers.shared import settings


def _fmt_mmss(seconds):
    s = max(0, int(float(seconds or 0.0)))
    return f"{s // 60:02d}:{s % 60:02d}"


def handle_playback(call_id):
    """(plain transcript for copying, chat-style HTML)."""
    if not call_id:
        return "", empty_state("Pick a call to view its transcript", "Choose one from the list above.", "💬")
    call = get_call(settings, call_id)
    if not call:
        return "", empty_state("Call not found", "", "❓")
    text = call.get("transcript", "") or "(no transcript)"
    return text, render.call_detail(call) + render.transcript(call)
