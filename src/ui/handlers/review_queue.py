"""Handlers for the Escalation queue tab."""

from services.db import list_calls
from ui.handlers.shared import settings


def handle_escalation_queue():
    calls = list_calls(settings, limit=100)
    esc = [c for c in calls if c.get("escalate")]
    esc.sort(
        key=lambda c: {"critical": 0, "high": 1, "medium": 2, "low": 3}.get(
            c.get("escalation_priority", "low"), 4
        )
    )
    if not esc:
        return "*No escalated calls.*"
    out = []
    for c in esc[:20]:
        out.append(
            f"**{c['id'][:8]}**  [{c.get('escalation_priority', 'low').upper()}]  "
            f"{c.get('intent', '—')}  q={c.get('quality_score', 0):.0f}  "
            f"sent={c.get('sentiment_score', 0):+.2f}\n> {c.get('escalation_reason', '—')}"
        )
    return "\n\n".join(out)
