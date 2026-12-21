"""Shared handler infrastructure: the settings singleton and small helpers."""

from services.db import list_calls
from utils.config import load_settings

settings = load_settings()


def fmt_time(ts):
    """Render a timestamp string as YYYY-MM-DD HH:MM (or the raw value)."""
    if not ts:
        return "—"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(ts)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:  # noqa: BLE001
        return str(ts)


def status_emoji(status):
    return {
        "processed": "✅",
        "blocked": "🛑",
        "failed": "❌",
        "pending": "⏳",
        "no_speech": "🔇",
        "transcribed": "📝",
    }.get(status, "•")


def recent_call_choices(limit=25):
    """(label, id) pairs for the Transcript-tab dropdown."""
    calls = list_calls(settings, limit=limit)
    out = []
    for c in calls:
        label = f"{c['id'][:8]} · {fmt_time(c['created_at'])} · q={c.get('quality_score', 0):.0f}"
        out.append((label, c["id"]))
    return out
