"""The Tickets tab: list, detail, take, note, approve / override — and the banner on Analyze."""

import ui.handlers.review_queue as h
import ui.tabs.review_queue as tab
from services import tickets
from services.db import get_call, save_call
from ui.handlers.analyze import result_views


def _state(**over):
    base = {
        "audio_path": "/tmp/x.wav",
        "duration_seconds": 30.0,
        "language": "en",
        "status": "pending_review",
        "transcript": "Agent: hello. Customer: my password is [PASSWORD].",
        "intent": "account_access",
        "sentiment": "negative",
        "sentiment_score": -0.5,
        "quality_score": 55.0,
        "escalation_priority": "low",
        "summary": "Customer shared a password. The agent warned them.",
        "key_points": ["Password read aloud", "Agent gave a warning"],
        "guard_severity": "low",
        "review_status": "pending",
        "review_reason": "sensitive data detected: password",
        "notes": [],
        "segments": [],
    }
    base.update(over)
    return base


def _held(settings, monkeypatch, **over):
    monkeypatch.setattr(h, "settings", settings)
    monkeypatch.setattr(tab, "settings", settings)
    cid = save_call(settings, _state(**over))
    tickets.open_ticket(
        settings,
        {**_state(**over), "call_id": cid},
        over.get("review_reason", "sensitive data detected: password"),
    )
    return cid


def test_empty_queue_says_so(test_settings, monkeypatch):
    monkeypatch.setattr(h, "settings", test_settings)
    assert "No calls pending review" in h.handle_review_queue()
    assert "No tickets here" in h.handle_review_queue("Resolved")


def test_queue_shows_the_brief_priority_and_reason(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    html = h.handle_review_queue()
    assert "T-0001" in html and cid[:8] in html
    assert "HIGH" in html and "Open" in html
    assert "Held for review: sensitive data detected: password." in html
    assert "1 ticket(s)" in html


def test_a_call_saved_without_a_ticket_is_backfilled_when_listed(test_settings, monkeypatch):
    monkeypatch.setattr(h, "settings", test_settings)
    cid = save_call(test_settings, _state())
    assert cid[:8] in h.handle_review_queue()
    assert tickets.get_ticket(test_settings, cid)["ref"] == "T-0001"


def test_choices_are_labelled_and_keyed_by_call_id(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    ((label, value),) = h.ticket_choices("Active")
    assert value == cid and label.startswith("T-0001 · high · ")
    assert h.ticket_choices("Resolved") == []


def test_detail_has_brief_summary_masked_transcript_and_history(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    html = h.handle_ticket_detail(cid)
    assert "Held for review" in html and "Customer shared a password." in html
    assert "Password read aloud" in html and "[PASSWORD]" in html
    assert "History" in html and "Held for review: sensitive data detected: password" in html


def test_detail_placeholder_and_unknown_call(test_settings, monkeypatch):
    monkeypatch.setattr(h, "settings", test_settings)
    assert "Pick a ticket" in h.handle_ticket_detail(None)
    assert "Ticket not found" in h.handle_ticket_detail("no-such-call")


def test_take_assigns_and_moves_to_in_progress(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    msg, queue = h.handle_take(cid, "Priya")
    assert "T-0001" in msg and "Priya" in msg
    assert "In progress" in queue and "Priya" in queue
    assert tickets.get_ticket(test_settings, cid)["assignee"] == "Priya"


def test_take_needs_a_selection_and_a_live_ticket(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    assert "Select a ticket" in h.handle_take("", "Priya")[0]
    assert "not found" in h.handle_take("nope", "Priya")[0]
    h.handle_approve(cid, "Sam")
    assert "already resolved" in h.handle_take(cid, "Priya")[0]


def test_note_is_added_escaped_and_validated(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    assert "Select a ticket" in h.handle_note("", "Priya", "x")[0]
    assert "Type a note" in h.handle_note(cid, "Priya", "  ")[0]
    assert "not found" in h.handle_note("nope", "Priya", "x")[0]
    msg, _ = h.handle_note(cid, "Priya", "<script>alert(1)</script> call back on 555-123-4567")
    assert "T-0001" in msg
    detail = h.handle_ticket_detail(cid)
    assert "<script>" not in detail and "&lt;script&gt;" in detail
    assert "555-123-4567" not in detail and "[PHONE]" in detail


def test_approve_releases_the_call_and_closes_the_ticket(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    msg, queue = h.handle_approve(cid, "Priya", "Recording checked, agent handled it well")
    assert "Priya" in msg and "approved" in msg
    call = get_call(test_settings, cid)
    assert call["status"] == "processed" and call["review_status"] == "approved"
    t = tickets.get_ticket(test_settings, cid)
    assert t["status"] == "resolved" and t["resolution"] == "approved"
    assert t["resolution_note"] == "Recording checked, agent handled it well"
    assert "No calls pending review" in queue
    resolved = h.handle_review_queue("Resolved")
    assert "Recording checked" in resolved and "approved" in resolved


def test_override_records_the_decision_on_both(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    msg, _ = h.handle_override(cid, "Sam", "Escalating to compliance")
    assert "override" in msg.lower() and "Sam" in msg
    assert get_call(test_settings, cid)["review_status"] == "overridden"
    assert tickets.get_ticket(test_settings, cid)["resolution"] == "override"


def test_deciding_a_call_that_never_had_a_ticket_still_closes_one(test_settings, monkeypatch):
    monkeypatch.setattr(h, "settings", test_settings)
    cid = save_call(test_settings, _state())
    h.handle_approve(cid, "Priya")
    t = tickets.get_ticket(test_settings, cid)
    assert t["status"] == "resolved" and t["assignee"] == "Priya"


def test_summary_tiles_count_by_state(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    _held(test_settings, monkeypatch, review_reason="escalation priority critical")
    html = h.summary_tiles()
    assert "Urgent" in html and "Open" in html and "In progress" in html and "Resolved" in html
    h.handle_take(cid, "Priya")
    assert tickets.counts(test_settings)["in_progress"] == 1


def test_tab_refresh_keeps_the_selection_only_while_it_is_listed(test_settings, monkeypatch):
    cid = _held(test_settings, monkeypatch)
    update, tiles, queue, detail = tab._refresh("Active", cid)
    assert update["value"] == cid and cid[:8] in queue and "T-0001" in detail
    h.handle_approve(cid, "Priya")
    update, *_ = tab._refresh("Active", cid)
    assert update["value"] is None  # resolved tickets leave the Active view


def test_analyze_banner_names_the_ticket_and_why(test_settings):
    result = {
        "status": "pending_review",
        "call_id": "abcdef1234",
        "ticket_ref": "T-0042",
        "review_reason": "sensitive data detected: password",
    }
    banner = result_views(result)[0]
    assert "waiting for supervisor review" in banner
    assert "Ticket T-0042" in banner and "sensitive data detected: password" in banner


def test_analyze_banner_without_a_ticket_is_unchanged():
    assert "Ticket" not in result_views({"status": "processed", "call_id": "abc"})[0]
