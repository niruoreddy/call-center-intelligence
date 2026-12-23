"""Shared handler infrastructure: the settings singleton and small helpers."""

from services.db import aggregate_stats, list_calls
from ui.components import health, kpi_row, kpi_tile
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
        "pending_review": "👁",
    }.get(status, "•")


def recent_call_choices(limit=25):
    """(label, id) pairs for call dropdowns, e.g. ``55d7a026 · 12-22 22:53 · billing · q=56``."""
    out = []
    for c in list_calls(settings, limit=limit):
        intent = str(c.get("intent") or "—").replace("_", " ")
        label = (
            f"{c['id'][:8]} · {fmt_time(c['created_at'])[5:]} · {intent} · q={c.get('quality_score', 0):.0f}"
        )
        out.append((label, c["id"]))
    return out


def sidebar_stats():
    """Compact live KPIs for the left sidebar."""
    s = aggregate_stats(settings)
    if not s["total_calls"]:
        return "<div class='cc-muted'>No calls yet — load a sample and run an analysis.</div>"
    attention = sum(1 for c in list_calls(settings, limit=500) if health(c) == "attention")
    tiles = [
        kpi_tile("Calls", str(s["total_calls"]), "info"),
        kpi_tile(
            "Avg quality",
            f"{s['avg_quality']:.0f}",
            "ok" if s["avg_quality"] >= 70 else "warn" if s["avg_quality"] >= 50 else "bad",
        ),
        kpi_tile("Escalated", str(s["escalations"]), "warn" if s["escalations"] else "ok"),
        kpi_tile("Need attention", str(attention), "bad" if attention else "ok"),
    ]
    return f"<div class='cc-mini'>{''.join(tiles)}</div>"


def provider_chip():
    chain = settings.chain_for()
    return " → ".join(chain)


__all__ = [
    "settings",
    "fmt_time",
    "status_emoji",
    "recent_call_choices",
    "sidebar_stats",
    "provider_chip",
    "kpi_row",
]
