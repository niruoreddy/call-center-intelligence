"""Handlers for the Transcript tab."""

from services.db import get_call
from ui.handlers.shared import settings


def _fmt_mmss(seconds):
    s = max(0, int(float(seconds or 0.0)))
    return f"{s // 60:02d}:{s % 60:02d}"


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
            f"**[{_fmt_mmss(s.get('start', 0.0))}–{_fmt_mmss(s.get('end', 0.0))}]**"
            + (f"  **{s.get('speaker')}:**" if s.get("speaker") else "")
            + f"  {s.get('text', '')}"
            for s in segs
        )
        or "*No timestamps available.*"
    )
    return text, seg_md
