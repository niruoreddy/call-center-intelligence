"""Handlers for the Review queue tab — supervisor decisions on pending_review calls."""

from services.audit import record
from services.db import get_call, pending_review_calls, update_review
from ui.components import empty_state, esc, priority_pill, quality_bar, sentiment_pill, short_id
from ui.handlers.shared import fmt_time, settings


def handle_review_queue():
    """HTML cards for the calls waiting on a supervisor decision."""
    rows = pending_review_calls(settings, limit=50)
    if not rows:
        return empty_state(
            "No calls pending review", "Escalated calls that need a human decision appear here.", "✅"
        )
    cards = []
    for c in rows:
        prio = (c.get("escalation_priority") or "low").lower()
        cards.append(
            "<div class='cc-card'>"
            f"<div style='display:flex;gap:8px;flex-wrap:wrap;align-items:center'>{short_id(c['id'])} "
            f"{priority_pill(prio, True)} {sentiment_pill(c.get('sentiment_score', 0))} "
            f"<div style='min-width:140px'>{quality_bar(c.get('quality_score', 0))}</div>"
            f"<span class='cc-muted' style='margin-left:auto'>{esc(fmt_time(c.get('created_at')))}</span></div>"
            f"<div style='margin-top:8px'><b>Why it is here:</b> {esc(c.get('review_reason') or '—')}</div>"
            "</div>"
        )
    return f"<div class='cc-muted' style='margin-bottom:8px'>{len(rows)} waiting</div>" + "".join(cards)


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
