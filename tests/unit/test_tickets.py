"""Supervisor tickets: opening, the short brief, assignment, notes, resolution, listing."""

from sqlalchemy import select

from database.models import AuditLog
from services import tickets
from services.db import init_db, save_call
from utils.config import _review_categories


def _call(**over):
    base = {
        "audio_path": "/tmp/x.wav",
        "duration_seconds": 30.0,
        "language": "en",
        "status": "pending_review",
        "transcript": "hello",
        "intent": "account_access",
        "sentiment": "negative",
        "sentiment_score": -0.6,
        "quality_score": 42.0,
        "escalation_priority": "low",
        "summary": "Customer read out a password. The agent warned them. Nothing else.",
        "key_points": [],
        "guard_severity": "low",
        "review_status": "pending",
        "review_reason": "sensitive data detected: password",
        "notes": [],
        "segments": [],
    }
    base.update(over)
    return base


def _held(settings, **over):
    cid = save_call(settings, _call(**over))
    return cid, tickets.open_ticket(
        settings,
        {**_call(**over), "call_id": cid},
        over.get("review_reason", "sensitive data detected: password"),
    )


def _audit_events(settings):
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        return [r.event for r in sess.execute(select(AuditLog)).scalars().all()]


def test_open_ticket_has_ref_priority_categories_and_brief(test_settings):
    cid, t = _held(test_settings, review_reason="sensitive data detected: medical, password")
    assert t["ref"] == "T-0001" and t["call_id"] == cid and t["status"] == "open"
    assert t["priority"] == "high"  # a PII hold is at least high
    assert t["categories"] == ["medical", "password"]
    assert t["reasons"] == ["sensitive data detected: medical, password"]
    assert "Account access call, negative customer, quality 42/100." in t["brief"]
    assert "Customer read out a password." in t["brief"]
    assert "Nothing else" not in t["brief"]  # only the first sentence of the summary
    assert t["brief"].endswith("Held for review: sensitive data detected: medical, password.")
    assert len(t["brief"]) <= tickets.MAX_BRIEF


def test_priority_critical_when_the_reason_says_critical(test_settings):
    _, t = _held(
        test_settings, review_reason="critical compliance flag: no refund; sensitive data detected: ssn"
    )
    assert t["priority"] == "critical"


def test_priority_falls_back_to_escalation_priority(test_settings):
    _, t = _held(test_settings, review_reason="odd reason", escalation_priority="medium")
    assert t["priority"] == "medium" and t["categories"] == []


def test_opening_twice_returns_the_same_ticket(test_settings):
    cid, first = _held(test_settings)
    again = tickets.open_ticket(test_settings, {**_call(), "call_id": cid}, "other reason")
    assert again["id"] == first["id"]
    assert len(tickets.list_tickets(test_settings, "all")) == 1


def test_brief_is_redacted_and_capped(test_settings):
    summary = "Customer said the card is 4111 1111 1111 1111. " + "x" * 600
    brief = tickets.build_brief(_call(summary=summary), "sensitive data detected: credit_card")
    assert "4111" not in brief and "[CREDIT_CARD]" in brief
    assert len(brief) <= tickets.MAX_BRIEF


def test_open_ticket_without_a_call_id_does_nothing(test_settings):
    assert tickets.open_ticket(test_settings, {"summary": "x"}, "r") is None


def test_assign_moves_to_in_progress_and_logs(test_settings):
    cid, _ = _held(test_settings)
    t = tickets.assign(test_settings, cid, "Priya", actor="Priya")
    assert t["status"] == "in_progress" and t["assignee"] == "Priya"
    assert [e["kind"] for e in t["events"]] == ["opened", "assigned"]
    assert "ticket assigned" in _audit_events(test_settings)


def test_notes_are_redacted_and_blank_notes_ignored(test_settings):
    cid, _ = _held(test_settings)
    t = tickets.add_note(test_settings, cid, "Priya", "Customer rang back on 555-123-4567")
    assert "555-123-4567" not in t["events"][-1]["text"] and "[PHONE]" in t["events"][-1]["text"]
    before = len(tickets.get_ticket(test_settings, cid)["events"])
    tickets.add_note(test_settings, cid, "Priya", "   ")
    assert len(tickets.get_ticket(test_settings, cid)["events"]) == before


def test_resolve_closes_once_and_keeps_the_first_decision(test_settings):
    cid, _ = _held(test_settings)
    t = tickets.resolve(test_settings, cid, "Priya", "approved", "Checked the recording, all fine")
    assert t["status"] == "resolved" and t["resolution"] == "approved" and t["resolved_at"]
    assert t["assignee"] == "Priya"  # whoever resolved it owns it
    assert t["events"][-1]["kind"] == "resolved"
    again = tickets.resolve(test_settings, cid, "Sam", "override", "changed my mind")
    assert again["resolution"] == "approved" and again["assignee"] == "Priya"
    assert _audit_events(test_settings).count("ticket resolved") == 1


def test_assign_on_a_resolved_ticket_changes_nothing(test_settings):
    cid, _ = _held(test_settings)
    tickets.resolve(test_settings, cid, "Priya", "approved")
    t = tickets.assign(test_settings, cid, "Sam")
    assert t["status"] == "resolved" and t["assignee"] == "Priya"


def test_list_is_urgent_first_and_filters_by_status(test_settings):
    _, low = _held(test_settings, review_reason="odd", escalation_priority="low")
    c2, crit = _held(test_settings, review_reason="escalation priority critical")
    c3, high = _held(test_settings, review_reason="sensitive data detected: ssn")
    tickets.resolve(test_settings, c3, "Priya", "approved")
    active = tickets.list_tickets(test_settings, "active")
    assert [t["ref"] for t in active] == [crit["ref"], low["ref"]]
    assert [t["ref"] for t in tickets.list_tickets(test_settings, "resolved")] == [high["ref"]]
    assert len(tickets.list_tickets(test_settings, "all")) == 3
    assert [t["ref"] for t in tickets.list_tickets(test_settings, "open")] == [crit["ref"], low["ref"]]
    tickets.assign(test_settings, c2, "Priya")
    assert [t["ref"] for t in tickets.list_tickets(test_settings, "in_progress")] == [crit["ref"]]


def test_get_ticket_backfills_a_held_call_that_has_none(test_settings):
    cid = save_call(test_settings, _call())  # saved the old way: no ticket
    t = tickets.get_ticket(test_settings, cid)
    assert t and t["status"] == "open" and t["categories"] == ["password"]


def test_get_ticket_for_a_call_that_is_not_held_is_none(test_settings):
    cid = save_call(test_settings, _call(status="processed", review_status=""))
    assert tickets.get_ticket(test_settings, cid) is None
    assert tickets.get_ticket(test_settings, "") is None
    assert tickets.get_ticket(test_settings, "no-such-call") is None


def test_ensure_tickets_backfills_every_waiting_call_once(test_settings):
    save_call(test_settings, _call())
    save_call(test_settings, _call(review_reason="escalation priority critical"))
    assert tickets.ensure_tickets(test_settings) == 2
    assert tickets.ensure_tickets(test_settings) == 0


def test_counts_include_urgent_active_tickets(test_settings):
    _held(test_settings, review_reason="escalation priority critical")
    cid, _ = _held(test_settings, review_reason="sensitive data detected: ssn")
    _held(test_settings, review_reason="odd", escalation_priority="low")
    tickets.resolve(test_settings, cid, "Priya", "approved")
    assert tickets.counts(test_settings) == {"open": 2, "in_progress": 0, "resolved": 1, "urgent": 1}


def test_mutating_a_missing_call_returns_none(test_settings):
    assert tickets.assign(test_settings, "nope", "Priya") is None
    assert tickets.resolve(test_settings, "nope", "Priya", "approved") is None


def test_ticket_ref_format():
    assert tickets.ticket_ref(7) == "T-0007" and tickets.ticket_ref(12345) == "T-12345"


def test_review_category_setting_parsing():
    assert _review_categories(None)[0] == "credit_card"
    assert _review_categories("  ") == _review_categories(None)
    assert _review_categories("Password, SSN") == ["password", "ssn"]
    assert _review_categories("none") == [] and _review_categories("OFF") == []
