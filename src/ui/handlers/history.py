"""Handlers for the History tab."""

from services.db import list_calls
from ui.components import (
    empty_state,
    esc,
    guard_pill,
    health,
    priority_pill,
    quality_bar,
    sentiment_pill,
    short_id,
    status_pill,
    table,
)
from ui.handlers.shared import fmt_time, settings

FILTERS = ["All", "Needs attention", "Watch", "Healthy", "Escalated", "Blocked / failed"]


def _keep(call: dict, flt: str) -> bool:
    if flt == "Needs attention":
        return health(call) == "attention"
    if flt == "Watch":
        return health(call) == "watch"
    if flt == "Healthy":
        return health(call) == "good"
    if flt == "Escalated":
        return bool(call.get("escalate"))
    if flt == "Blocked / failed":
        return call.get("status") in {"blocked", "failed"} or bool(call.get("guard_blocked"))
    return True


def history_rows(calls: list[dict]):
    rows, classes = [], []
    for c in calls:
        rows.append(
            [
                short_id(c["id"]),
                esc(fmt_time(c.get("created_at"))),
                status_pill(c.get("status", "pending")),
                esc(str(c.get("intent") or "—").replace("_", " ")),
                sentiment_pill(c.get("sentiment_score", 0)),
                quality_bar(c.get("quality_score", 0)),
                priority_pill(c.get("escalation_priority", "low"), bool(c.get("escalate"))),
                guard_pill(c.get("guard_severity", "none"), bool(c.get("guard_blocked"))),
            ]
        )
        classes.append(f"cc-row-{health(c)}")
    return rows, classes


def handle_history(flt="All", limit=200):
    calls = [c for c in list_calls(settings, limit=limit) if _keep(c, flt or "All")]
    if not calls:
        if flt and flt != "All":
            return empty_state("Nothing matches this filter", "Try “All” to see every call.", "🔎")
        return empty_state(
            "No calls yet", "Analyze a call or load a sample from the left to get started.", "📭"
        )
    rows, classes = history_rows(calls)
    return table(
        ["Call", "When", "Status", "Intent", "Sentiment", "Quality", "Escalation", "Guard"], rows, classes
    )
