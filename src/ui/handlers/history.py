"""Handlers for the History tab."""

from services.db import list_calls
from ui.handlers.shared import fmt_time, settings, status_emoji


def handle_history(limit=20):
    calls = list_calls(settings, limit=limit)
    rows = []
    for c in calls:
        rows.append(
            f"`{c['id'][:8]}`  {fmt_time(c['created_at'])}  "
            f"{status_emoji(c.get('status', 'pending'))} {c.get('status')}  "
            f"q={c.get('quality_score', 0):.0f}  "
            f"{'⬆ ' + c.get('escalation_priority', '') if c.get('escalate') else '—'}"
        )
    if not rows:
        return "*No calls yet. Analyze a call first.*"
    return "\n".join(rows)
