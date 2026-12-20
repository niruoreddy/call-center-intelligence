"""Handlers for the Transcript tab."""

from services.db import get_call
from ui.handlers.shared import settings


def handle_playback(call_id):
    if not call_id:
        return "", "*Pick a call to view its transcript.*"
    call = get_call(settings, call_id)
    if not call:
        return "", "*Call not found.*"
    text = call.get("transcript", "") or "(no transcript)"
    segs = call.get("segments", []) or []
    seg_md = (
        "\n\n".join(
            f"**[{s.get('start', 0):.1f}s–{s.get('end', 0):.1f}s]**  {s.get('text', '')}" for s in segs
        )
        or "*No timestamps available.*"
    )
    return text, seg_md
