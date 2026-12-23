"""Debug / Analyze: what was masked (kinds and counts), whether it held the call — never the values."""

import re

import workflow
from security.guard import assess_input, masked_counts, redact_pii
from tests.integration.test_pii_hold import _run
from ui import render
from ui.flow.trace import render_trace
from ui.flow.tracker import node_result
from ui.handlers.analyze import result_views


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


# ---- counting -------------------------------------------------------------------------------
def test_masked_counts_reads_the_placeholders_and_sorts_them():
    assert masked_counts("card [CREDIT_CARD], call [PHONE] or [PHONE], ssn [SSN]") == {
        "credit_card": 1,
        "phone": 2,
        "ssn": 1,
    }


def test_masked_counts_ignores_brackets_that_are_not_ours_and_empty_text():
    assert masked_counts("[MUSIC] and [Applause] and [BLANK_AUDIO]") == {}
    assert masked_counts("") == {} and masked_counts(None) == {}


def test_counts_agree_between_a_fresh_transcript_and_an_already_masked_one():
    raw = "My card is 4111 1111 1111 1111 and call 555-123-4567 or 555-987-6543."
    fresh = assess_input(raw)
    again = assess_input(fresh.redacted_text)  # what a cache hit feeds the guard
    assert fresh.masked == again.masked == {"credit_card": 1, "phone": 2}
    assert fresh.to_dict()["masked"] == {"credit_card": 1, "phone": 2}
    assert assess_input("nothing to hide here").masked == {}


def test_counts_never_contain_a_value():
    masked = assess_input("password is Sunshine2024 and card 4111111111111111").masked
    assert set(masked) <= {"password", "credit_card"} and all(isinstance(n, int) for n in masked.values())
    assert redact_pii("x").text == "x"


# ---- the panel ------------------------------------------------------------------------------
def test_panel_shows_kinds_counts_the_hold_and_the_ticket():
    html = render.masking(
        {
            "guard_masked": {"password": 1, "phone": 2},
            "guard_sensitive": ["medical", "password", "phone"],
            "review_reason": "compliance < 40; sensitive data detected: password, medical",
            "ticket_ref": "T-0003",
        }
    )
    text = _text(html)
    assert "What was masked" in text
    assert "password ×1" in text and "phone ×2" in text
    assert "medical (detected, not masked)" in text
    assert "Held for review" in text and "medical, password" in text and "Ticket T-0003" in text
    assert "the original value is not kept" in text


def test_panel_says_not_held_when_no_masked_kind_holds_the_call():
    text = _text(render.masking({"guard_masked": {"email": 1}, "guard_sensitive": ["email"]}))
    assert "email ×1" in text and "Not held" in text and "PII_REVIEW_CATEGORIES" in text
    assert "Held for review" not in text


def test_panel_when_nothing_was_found_and_when_the_call_was_blocked():
    assert "Nothing sensitive was found" in _text(render.masking({}))
    blocked = _text(render.masking({"guard_blocked": True, "guard_masked": {"phone": 1}}))
    assert "blocked before it was analysed" in blocked and "phone" not in blocked


def test_panel_escapes_everything_it_prints():
    html = render.masking({"guard_masked": {"<img src=x>": 1}, "guard_sensitive": ["<img src=x>"]})
    assert "<img" not in html


def test_the_guard_card_has_the_panel_between_the_guard_and_the_provider_chain():
    html = render.guard({"guard_severity": "low", "guard_masked": {"ssn": 1}, "guard_sensitive": ["ssn"]})
    assert html.index("Security guard") < html.index("What was masked") < html.index("LLM provider chain")


def test_analyze_result_views_include_it():
    views = result_views({"status": "processed", "call_id": "abc", "guard_masked": {"email": 1}})
    assert "email ×1" in views[5]


# ---- the flowchart and the Debug trace --------------------------------------------------------
def test_transcribe_node_says_how_many_values_were_masked():
    state = {
        "duration_seconds": 42,
        "language": "en",
        "segments": [1, 2, 3],
        "guard_masked": {"ssn": 1, "phone": 2},
    }
    assert node_result("transcribe", {}, state) == "42s · 3 segs · 3 masked"
    assert node_result("transcribe", {}, {**state, "guard_masked": {}}) == "42s · en · 3 segs"


def test_debug_steps_show_the_counts_and_kinds():
    from ui.flow import FlowTracker

    tracker = FlowTracker()
    tracker.begin()
    update = {"guard_masked": {"ssn": 1}, "guard_sensitive": ["ssn", "medical"], "transcript": "ssn [SSN]"}
    tracker.node_done("transcribe", update, {**update, "segments": [1], "duration_seconds": 5})
    html = render_trace(tracker)
    assert "guard_masked" in html and "ssn" in html and "guard_sensitive" in html
    assert "1 masked" in tracker.result["transcribe"]


# ---- through the real pipeline (fake Whisper and LLM) -------------------------------------------
def test_pipeline_reports_counts_and_no_value_appears_in_the_panel(test_settings, tmp_path, monkeypatch):
    result, _ = _run(
        test_settings,
        monkeypatch,
        tmp_path,
        ["Support, how can I help?", "My password is Sunshine 2024 and call me on 555-123-4567."],
    )
    assert result["guard_masked"] == {"password": 1, "phone": 1}
    assert result["guard_sensitive"] == ["password", "phone"]
    html = render.guard(result)
    text = _text(html)
    assert "password ×1" in text and "phone ×1" in text and "Held for review" in text
    assert "Sunshine" not in html and "555-123-4567" not in html
    assert workflow  # imported for the side effect of registering the fake model
