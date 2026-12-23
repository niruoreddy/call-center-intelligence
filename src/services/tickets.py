"""Supervisor tickets.

Every call held for human review gets exactly one ticket. The ticket carries the short
brief a supervisor reads first, why the call was held, who picked it up, a history of
notes, and the final decision. Resolving a ticket is what releases the call
(``services.db.update_review`` records the decision on the call itself).

Everything stored here is redacted: a supervisor's note can contain anything.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select

from database.models import Ticket, TicketEvent
from security.guard import redact_pii
from services.audit import record
from services.db import get_call, init_db, pending_review_calls
from utils.config import Settings

OPEN, IN_PROGRESS, RESOLVED = "open", "in_progress", "resolved"
ACTIVE = (OPEN, IN_PROGRESS)
STATUS_LABELS = {OPEN: "Open", IN_PROGRESS: "In progress", RESOLVED: "Resolved"}
PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
SENSITIVE_PREFIX = "sensitive data detected: "  # keep in step with workflow.escalation
MAX_BRIEF = 420


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _clean(text, limit: int) -> str:
    return redact_pii(str(text or "").strip()).text[:limit]


def ticket_ref(ticket_id: int) -> str:
    """The id people say out loud: T-0007."""
    return f"T-{int(ticket_id):04d}"


# ---------------------------------------------------------------------------
# What goes into a new ticket
# ---------------------------------------------------------------------------
def reasons_from(reason: str) -> list[str]:
    return [r.strip() for r in (reason or "").split(";") if r.strip()]


def categories_from(reason: str) -> list[str]:
    """The sensitive-data kinds named in a review reason ('' when it was not a PII hold)."""
    for part in reasons_from(reason):
        if part.startswith(SENSITIVE_PREFIX):
            return [c.strip() for c in part[len(SENSITIVE_PREFIX) :].split(",") if c.strip()]
    return []


def priority_for(call: dict, reason: str) -> str:
    """critical > high > medium. A PII hold is at least high; otherwise the escalation priority decides."""
    text = (reason or "").lower()
    if "critical" in text:
        return "critical"
    if categories_from(reason) or "below 40" in text:
        return "high"
    prio = str(call.get("escalation_priority") or "").lower()
    return prio if prio in PRIORITY_ORDER else "medium"


def _mood(score) -> str:
    try:
        score = float(score)
    except (TypeError, ValueError):
        return "neutral"
    return "negative" if score <= -0.2 else "positive" if score >= 0.2 else "neutral"


def build_brief(call: dict, reason: str) -> str:
    """A short, supervisor-facing summary: what the call was, how it went, and why it is here."""
    intent = str(call.get("intent") or "unknown").replace("_", " ")
    try:
        quality = round(float(call.get("quality_score") or 0))
    except (TypeError, ValueError):
        quality = 0
    summary = str(call.get("summary") or "").strip()
    first = re.split(r"(?<=[.!?])\s", summary, maxsplit=1)[0][:170] if summary else ""
    parts = [
        f"{intent.capitalize()} call, {_mood(call.get('sentiment_score'))} customer, quality {quality}/100."
    ]
    if first:
        parts.append(first if first.endswith((".", "!", "?")) else first + ".")
    parts.append(f"Held for review: {reason or 'flagged by the pipeline'}.")
    return _clean(" ".join(parts), MAX_BRIEF)


def _event(sess, ticket: Ticket, actor: str, kind: str, text: str = "") -> None:
    ticket.events.append(
        TicketEvent(ts=_now(), actor=(actor or "system")[:64], kind=kind, text=_clean(text, 2000))
    )
    ticket.updated_at = _now()


def _to_dict(t: Ticket, with_events: bool = False) -> dict:
    d = {
        "id": t.id,
        "ref": ticket_ref(t.id),
        "call_id": t.call_id,
        "status": t.status,
        "priority": t.priority,
        "categories": list(t.categories or []),
        "reasons": list(t.reasons or []),
        "brief": t.brief,
        "assignee": t.assignee,
        "resolution": t.resolution,
        "resolution_note": t.resolution_note,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
        "resolved_at": t.resolved_at,
    }
    if with_events:
        d["events"] = [
            {"ts": e.ts, "actor": e.actor, "kind": e.kind, "text": e.text}
            for e in sorted(t.events, key=lambda e: (e.ts, e.id))
        ]
    return d


# ---------------------------------------------------------------------------
# Create / read
# ---------------------------------------------------------------------------
def open_ticket(settings: Settings, call: dict, reason: str) -> dict | None:
    """Open the ticket for ``call`` (a call row or pipeline state). Idempotent: one ticket per call."""
    call_id = str(call.get("call_id") or call.get("id") or "")
    if not call_id:
        return None
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        existing = sess.execute(select(Ticket).where(Ticket.call_id == call_id)).scalar_one_or_none()
        if existing is not None:
            return _to_dict(existing)
        ticket = Ticket(
            call_id=call_id,
            status=OPEN,
            priority=priority_for(call, reason),
            categories=categories_from(reason),
            reasons=[_clean(r, 300) for r in reasons_from(reason)],
            brief=build_brief(call, reason),
            created_at=_now(),
            updated_at=_now(),
        )
        sess.add(ticket)
        sess.flush()
        _event(sess, ticket, "system", "opened", f"Held for review: {reason}")
        sess.commit()
        out = _to_dict(ticket)
    record(
        "ticket opened",
        call_id=call_id,
        settings=settings,
        severity="high" if out["priority"] in {"critical", "high"} else "info",
        ticket=out["ref"],
        priority=out["priority"],
        categories=out["categories"],
    )
    return out


def ensure_tickets(settings: Settings) -> int:
    """Open a ticket for every pending_review call that has none (calls saved before tickets existed)."""
    made = 0
    for call in pending_review_calls(settings, limit=500):
        _, SessionLocal = init_db(settings)
        with SessionLocal() as sess:
            has = sess.execute(select(Ticket.id).where(Ticket.call_id == call["id"])).first() is not None
        if not has and open_ticket(settings, call, call.get("review_reason") or "") is not None:
            made += 1
    return made


def _wanted(status: str | None) -> tuple[str, ...] | None:
    key = (status or "all").lower()
    if key in {"all", ""}:
        return None
    if key == "active":
        return ACTIVE
    return (key,) if key in STATUS_LABELS else None


def list_tickets(settings: Settings, status: str | None = "active", limit: int = 100) -> list[dict]:
    """Tickets, most urgent first (priority, then oldest). ``status``: active | open | in_progress | resolved | all."""
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        q = select(Ticket)
        wanted = _wanted(status)
        if wanted:
            q = q.where(Ticket.status.in_(wanted))
        rows = sess.execute(q).scalars().all()
        out = [_to_dict(t) for t in rows]
    if (status or "").lower() == "resolved":
        out.sort(key=lambda t: t["resolved_at"] or t["created_at"], reverse=True)
    else:
        out.sort(key=lambda t: (PRIORITY_ORDER.get(t["priority"], 9), t["created_at"]))
    return out[:limit]


def get_ticket(settings: Settings, call_id: str) -> dict | None:
    """The ticket for a call, with its history. Opens one first if the call is waiting but has none."""
    if not call_id:
        return None
    _, SessionLocal = init_db(settings)

    def _load():
        with SessionLocal() as sess:
            t = sess.execute(select(Ticket).where(Ticket.call_id == call_id)).scalar_one_or_none()
            return _to_dict(t, with_events=True) if t is not None else None

    found = _load()
    if found is None:
        call = get_call(settings, call_id)
        if call and call.get("status") == "pending_review":
            open_ticket(settings, call, call.get("review_reason") or "")
            found = _load()
    return found


def counts(settings: Settings) -> dict:
    """{status: n} plus how many active tickets are critical/high — for badges."""
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        rows = sess.execute(select(Ticket.status, Ticket.priority)).all()
    out = {OPEN: 0, IN_PROGRESS: 0, RESOLVED: 0, "urgent": 0}
    for status, priority in rows:
        out[status] = out.get(status, 0) + 1
        if status in ACTIVE and priority in {"critical", "high"}:
            out["urgent"] += 1
    return out


# ---------------------------------------------------------------------------
# Work on a ticket
# ---------------------------------------------------------------------------
def _mutate(settings: Settings, call_id: str, fn):
    """Load the ticket for ``call_id`` (opening it if needed), apply ``fn(sess, ticket)``, return the dict."""
    if get_ticket(settings, call_id) is None:
        return None
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        ticket = sess.execute(select(Ticket).where(Ticket.call_id == call_id)).scalar_one()
        fn(sess, ticket)
        sess.commit()
        return _to_dict(ticket, with_events=True)


def assign(settings: Settings, call_id: str, assignee: str, actor: str | None = None) -> dict | None:
    """Hand the ticket to someone (an open ticket becomes in progress). A resolved ticket is left alone."""
    who = _clean(assignee, 64) or "supervisor"

    def _do(sess, t):
        if t.status == RESOLVED:
            return
        t.assignee = who
        t.status = IN_PROGRESS
        _event(sess, t, actor or who, "assigned", f"Assigned to {who}")

    out = _mutate(settings, call_id, _do)
    if out and out["status"] == IN_PROGRESS:
        record("ticket assigned", call_id=call_id, settings=settings, ticket=out["ref"], assignee=who)
    return out


def add_note(settings: Settings, call_id: str, actor: str, text: str) -> dict | None:
    """Add a note to the ticket's history. Empty notes are ignored."""
    note = _clean(text, 2000)
    if not note:
        return get_ticket(settings, call_id)
    return _mutate(settings, call_id, lambda sess, t: _event(sess, t, actor or "supervisor", "note", note))


def resolve(settings: Settings, call_id: str, actor: str, decision: str, note: str = "") -> dict | None:
    """Close the ticket with the decision (approved | override). Already resolved: returns it unchanged."""
    who = _clean(actor, 64) or "supervisor"

    def _do(sess, t):
        if t.status == RESOLVED:
            return
        t.status = RESOLVED
        t.resolution = decision
        t.resolution_note = _clean(note, 2000)
        t.resolved_at = _now()
        if not t.assignee:
            t.assignee = who
        label = "Approved and released" if decision == "approved" else "Override recorded and released"
        _event(sess, t, who, "resolved", label + (f": {note}" if note else ""))

    before = get_ticket(settings, call_id)
    out = _mutate(settings, call_id, _do)
    if out and before and before["status"] != RESOLVED:
        record(
            "ticket resolved",
            call_id=call_id,
            settings=settings,
            ticket=out["ref"],
            decision=decision,
            actor=who,
        )
    return out
