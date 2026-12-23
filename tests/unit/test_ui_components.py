"""HTML building blocks: everything user- or model-supplied must be escaped."""

from ui import render
from ui.components import card, esc, kpi_tile, pill, table

XSS = "<script>alert(1)</script>"


def test_esc_handles_none_and_markup():
    assert esc(None) == ""
    assert "<script>" not in esc(XSS)
    assert "&lt;script&gt;" in esc(XSS)


def test_pill_escapes_text_and_title():
    out = pill(XSS, "bad", title=XSS)
    assert "<script>" not in out
    assert "cc-bad" in out


def test_unknown_tone_falls_back_to_muted():
    assert "cc-muted" in pill("x", "nonsense")


def test_table_and_card_render():
    html = table(["A", "B"], [["1", "2"]], ["cc-row-good"])
    assert "<th>A</th>" in html and "cc-row-good" in html
    assert "Title" in card("Title", "body")
    assert "cc-edge-ok" in kpi_tile("L", "1", "ok")


def test_call_renderers_escape_model_output():
    call = {
        "status": "processed",
        "call_id": "abc12345",
        "intent": XSS,
        "summary": XSS,
        "resolution": XSS,
        "key_points": [XSS],
        "transcript": XSS,
        "segments": [{"speaker": XSS, "text": XSS, "start": 0}],
        "guard_reasons": [XSS],
        "redacted_text": XSS,
        "llm_error": XSS,
        "escalate": True,
        "escalation_reason": XSS,
        "qa_dimensions": {
            "dimensions": {"empathy": {"score": 40, "justification": XSS, "valid": True}},
            "flags": [{"flag": XSS, "severity": "major", "timestamp": XSS}],
        },
    }
    for html in (
        render.kpis(call),
        render.overview(call),
        render.transcript(call),
        render.qa(call),
        render.guard(call),
    ):
        assert "<script>" not in html


def test_transcript_falls_back_to_plain_text_and_empty():
    assert "hello" in render.transcript({"transcript": "hello"})
    assert "No transcript" in render.transcript({})
