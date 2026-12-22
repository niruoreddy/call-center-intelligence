"""Handlers for the Review queue tab — supervisor decisions on pending_review calls."""

from services.audit import record
from services.db import get_call, pending_review_calls, update_review
from ui.handlers.shared import fmt_time, settings


def handle_review_queue():
    """Markdown listing the calls waiting on a supervisor decision."""
    rows = pending_review_calls(settings, limit=50)
    if not rows:
        return "*No calls pending review.*"
    out = []
    for c in rows:
        detail = " | ".join(
            [
                f"pri={c.get('escalation_priority', 'low').upper()}",
                f"q={c.get('quality_score', 0):.0f}",
                f"sent={c.get('sentiment_score', 0):+.2f}",
                f"created={fmt_time(c.get('created_at'))}",
            ]
        )
        out.append(
            f"**{c['id'][:8]}**  [{c.get('escalation_priority', 'low').upper()}]  {detail}\n> {c.get('review_reason', '—')}"
        )
    return "\n\n".join(out)


def _apply_decision(call_id, decision, reviewer):
    if not call_id:
        return "⚠️ Select a call from the dropdown first.", handle_review_queue()
    call = get_call(settings, call_id)
    if not call:
        return f"*Call not found: `{call_id}`*", handle_review_queue()
    if call.get("status") != "pending_review":
        return (
            f"*Call `{call_id[:8]}` is already decided — status is `{call.get('status')}`.*",
            handle_review_queue(),
        )
    review_status = "approved" if decision == "approved" else "overridden"
    updated = update_review(
        settings,
        call_id,
        decision=decision,
        reviewer=(reviewer or "supervisor").strip()[:64],
        review_status=review_status,
        status="processed",
    )
    if not updated:
        return "❌ Could not record the review decision.", handle_review_queue()
    record(
        "supervisor review decided",
        call_id=call_id,
        settings=settings,
        decision=decision,
        review_status=review_status,
        reviewer=updated.get("reviewer", ""),
        severity="info",
    )
    verb = "approved and released" if decision == "approved" else "override recorded and released"
    return (
        f"✅ Review decided — `{call_id[:8]}` {verb} by **{updated.get('reviewer', 'supervisor')}**.",
        handle_review_queue(),
    )


def handle_approve(call_id, reviewer):
    return _apply_decision(call_id, "approved", reviewer)


def handle_override(call_id, reviewer):
    return _apply_decision(call_id, "override", reviewer)


def handle_escalation_queue():
    """Backward-compatible alias kept for the older tab; the Review queue is the source of truth."""
    return handle_review_queue()
