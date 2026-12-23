"""Handlers for the Tickets tab — the supervisor's desk: list, open, take, note, decide.

A call held for review has a ticket (see services/tickets.py). The decision here releases the
call (``update_review``) and closes its ticket in the same step.
"""

from datetime import datetime, timezone

from services import tickets
from services.audit import record
from services.db import get_call, update_review
from ui.components import (
    card,
    empty_state,
    esc,
    kpi_row,
    kpi_tile,
    pill,
    quality_bar,
    sentiment_pill,
    short_id,
)
from ui.handlers.shared import settings

FILTERS = ["Active", "Resolved", "All"]
_FILTER_KEY = {"Active": "active", "Resolved": "resolved", "All": "all"}
_PRIORITY_TONE = {"critical": "bad", "high": "bad", "medium": "warn", "low": "info"}
_STATUS_TONE = {tickets.OPEN: "warn", tickets.IN_PROGRESS: "info", tickets.RESOLVED: "ok"}
_KIND_ICON = {"opened": "🎫", "assigned": "🙋", "note": "💬", "resolved": "✅"}


# --------------------------------------------------------------------------- small helpers
def _when(dt) -> str:
    return dt.strftime("%Y-%m-%d %H:%M") if isinstance(dt, datetime) else "—"


def _age(dt) -> str:
    """'5m', '3h', '2d' since ``dt`` (a naive UTC datetime)."""
    if not isinstance(dt, datetime):
        return "—"
    secs = max(0, int((datetime.now(timezone.utc).replace(tzinfo=None) - dt).total_seconds()))
    for limit, unit, size in ((3600, "m", 60), (86400, "h", 3600)):
        if secs < limit:
            return f"{max(1, secs // size)}{unit}"
    return f"{secs // 86400}d"


def _key(label: str) -> str:
    return _FILTER_KEY.get(label, "active")


def _pills(t: dict) -> str:
    out = [
        f"<code class='cc-id'>{esc(t['ref'])}</code>",
        pill(t["priority"].upper(), _PRIORITY_TONE.get(t["priority"], "muted"), "⚑"),
        pill(tickets.STATUS_LABELS.get(t["status"], t["status"]), _STATUS_TONE.get(t["status"], "muted")),
    ]
    if t["assignee"]:
        out.append(pill(t["assignee"], "muted", "🙋"))
    return " ".join(out)


def _chips(t: dict) -> str:
    return " ".join(pill(r, "warn") for r in t["reasons"]) or "<span class='cc-muted'>—</span>"


# --------------------------------------------------------------------------- the list
def ticket_choices(label: str = "Active") -> list[tuple[str, str]]:
    """Dropdown options: (what the supervisor reads, the call id the handlers use)."""
    tickets.ensure_tickets(settings)
    return [
        (f"{t['ref']} · {t['priority']} · {t['brief'][:70]}", t["call_id"])
        for t in tickets.list_tickets(settings, _key(label), limit=200)
    ]


def summary_tiles() -> str:
    c = tickets.counts(settings)
    return kpi_row(
        [
            kpi_tile("Urgent", str(c["urgent"]), "bad" if c["urgent"] else "muted", "critical or high", "🚨"),
            kpi_tile(
                "Open",
                str(c[tickets.OPEN]),
                "warn" if c[tickets.OPEN] else "muted",
                "nobody has it yet",
                "🎫",
            ),
            kpi_tile("In progress", str(c[tickets.IN_PROGRESS]), "info", "being looked at", "🙋"),
            kpi_tile("Resolved", str(c[tickets.RESOLVED]), "ok", "released", "✅"),
        ]
    )


def handle_review_queue(label: str = "Active") -> str:
    """HTML cards for the tickets in the chosen view (urgent first)."""
    tickets.ensure_tickets(settings)
    rows = tickets.list_tickets(settings, _key(label), limit=100)
    if not rows:
        if _key(label) == "active":
            return empty_state(
                "No calls pending review",
                "Calls held for a supervisor appear here, each with a ticket.",
                "✅",
            )
        return empty_state("No tickets here", "Nothing matches this view yet.", "🗂️")
    cards = []
    for t in rows:
        call = get_call(settings, t["call_id"]) or {}
        resolved = (
            f"<div class='cc-muted' style='margin-top:6px'>Decision: <b>{esc(t['resolution'] or '—')}</b>"
            f"{' · ' + esc(t['resolution_note']) if t['resolution_note'] else ''} · {esc(_when(t['resolved_at']))}</div>"
            if t["status"] == tickets.RESOLVED
            else ""
        )
        cards.append(
            f"<div class='cc-card cc-ticket {esc(t['priority'])}'>"
            f"<div style='display:flex;gap:8px;flex-wrap:wrap;align-items:center'>{_pills(t)} {short_id(t['call_id'])} "
            f"{sentiment_pill(call.get('sentiment_score', 0))} "
            f"<div style='min-width:120px'>{quality_bar(call.get('quality_score', 0))}</div>"
            f"<span class='cc-muted' style='margin-left:auto'>opened {esc(_when(t['created_at']))} · {esc(_age(t['created_at']))} ago</span></div>"
            f"<div class='cc-brief'>{esc(t['brief'])}</div>"
            f"<div>{_chips(t)}</div>{resolved}</div>"
        )
    return f"<div class='cc-muted' style='margin-bottom:8px'>{len(rows)} ticket(s)</div>" + "".join(cards)


# --------------------------------------------------------------------------- one ticket
def handle_ticket_detail(call_id) -> str:
    """Everything a supervisor needs on one screen: brief, reasons, the call, the redacted transcript, history."""
    if not call_id:
        return empty_state(
            "Pick a ticket", "Choose one from the list on the left to see its brief and history.", "🎫"
        )
    t = tickets.get_ticket(settings, call_id)
    call = get_call(settings, call_id)
    if not t or not call:
        return empty_state("Ticket not found", "It may belong to a call that was removed.", "❓")
    points = "".join(f"<li>{esc(p)}</li>" for p in (call.get("key_points") or []))
    history = "".join(
        f"<li><span>{_KIND_ICON.get(e['kind'], '•')}</span><div><b>{esc(e['actor'])}</b> "
        f"<span class='cc-muted'>{esc(_when(e['ts']))}</span><div>{esc(e['text'])}</div></div></li>"
        for e in t["events"]
    )
    transcript = esc(call.get("transcript") or "(no transcript)")
    body = (
        f"<div style='display:flex;gap:8px;flex-wrap:wrap;align-items:center'>{_pills(t)} {short_id(call_id)}</div>"
        f"<div class='cc-brief'>{esc(t['brief'])}</div>"
        f"<div style='margin:6px 0'><b>Why it is here</b><div>{_chips(t)}</div></div>"
        f"{kpi_row([kpi_tile('Intent', pill(str(call.get('intent') or '—').replace('_', ' '), 'info'), 'info', '', '🎯'), kpi_tile('Sentiment', sentiment_pill(call.get('sentiment_score', 0)), 'muted', '', '💬'), kpi_tile('Quality', quality_bar(call.get('quality_score', 0)), 'muted', '', '⭐')])}"
        f"<div style='margin-top:8px'><b>Summary</b><div>{esc(call.get('summary') or '—')}</div>"
        f"{f'<ul>{points}</ul>' if points else ''}</div>"
        "<details style='margin-top:8px'><summary><b>Transcript</b> <span class='cc-muted'>(sensitive data is masked)</span></summary>"
        f"<pre class='cc-trace-pre' style='white-space:pre-wrap'>{transcript}</pre></details>"
        f"<div style='margin-top:10px'><b>History</b><ul class='cc-tl'>{history}</ul></div>"
    )
    return card(f"{t['ref']} · {tickets.STATUS_LABELS.get(t['status'], t['status'])}", body, "🎫")


# --------------------------------------------------------------------------- actions
def _who(reviewer) -> str:
    return (reviewer or "supervisor").strip()[:64] or "supervisor"


def handle_take(call_id, reviewer):
    """Assign the ticket to the person typing their name; it moves to In progress."""
    if not call_id:
        return "⚠️ Select a ticket first.", handle_review_queue()
    who = _who(reviewer)
    t = tickets.assign(settings, call_id, who, actor=who)
    if not t:
        return f"*Ticket not found for `{call_id[:8]}`.*", handle_review_queue()
    if t["status"] == tickets.RESOLVED:
        return f"*{t['ref']} is already resolved.*", handle_review_queue()
    return f"🙋 **{t['ref']}** is now with **{esc(who)}**.", handle_review_queue()


def handle_note(call_id, reviewer, text):
    """Add a note to the ticket's history."""
    if not call_id:
        return "⚠️ Select a ticket first.", handle_review_queue()
    if not (text or "").strip():
        return "⚠️ Type a note first.", handle_review_queue()
    t = tickets.add_note(settings, call_id, _who(reviewer), text)
    if not t:
        return f"*Ticket not found for `{call_id[:8]}`.*", handle_review_queue()
    return f"💬 Note added to **{t['ref']}**.", handle_review_queue()


def _apply_decision(call_id, decision, reviewer, note=""):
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
    tickets.get_ticket(settings, call_id)  # make sure the call has a ticket before it is released
    review_status = "approved" if decision == "approved" else "overridden"
    updated = update_review(
        settings,
        call_id,
        decision=decision,
        reviewer=_who(reviewer),
        review_status=review_status,
        status="processed",
    )
    if not updated:
        return "❌ Could not record the review decision.", handle_review_queue()
    tickets.resolve(settings, call_id, updated.get("reviewer", "supervisor"), decision, note)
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


def handle_approve(call_id, reviewer, note=""):
    return _apply_decision(call_id, "approved", reviewer, note)


def handle_override(call_id, reviewer, note=""):
    return _apply_decision(call_id, "override", reviewer, note)


def handle_escalation_queue():
    """Backward-compatible alias kept for the older tab; the ticket list is the source of truth."""
    return handle_review_queue()
