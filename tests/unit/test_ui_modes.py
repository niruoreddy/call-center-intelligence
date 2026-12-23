"""Operator / Debug modes: what each shows, the Debug step trace (and that it never leaks secrets)."""

import inspect

import pytest

from ui import modes
from ui.flow import FlowTracker, render_progress, render_state, render_trace
from ui.flow.trace import MAX_ITEMS, MAX_TEXT, safe_update
from ui.handlers import debug_checks
from ui.handlers.analyze import OUTPUT_ORDER, named


# ---- the mode rules --------------------------------------------------------------------------
def test_default_is_operator_and_unknown_values_fall_back_to_it():
    assert modes.DEFAULT == modes.OPERATOR
    assert modes.normalize(None) == modes.normalize("nonsense") == modes.OPERATOR
    assert (
        modes.normalize("debug") == modes.DEBUG and modes.is_debug("debug") and not modes.is_debug("operator")
    )


def test_apply_shows_the_right_parts():
    ups = modes.apply("debug", "Analyze", set(), n_debug=3, n_operator=2)
    assert len(ups) == 2 + 3 + 2  # hint, tab selection, debug parts, operator parts
    assert [u["visible"] for u in ups[2:5]] == [True, True, True]
    assert [u["visible"] for u in ups[5:]] == [False, False]
    ups = modes.apply("operator", "Analyze", set(), 3, 2)
    assert [u["visible"] for u in ups[2:5]] == [False] * 3 and [u["visible"] for u in ups[5:]] == [True] * 2


DEBUG_TABS = {"🧭 Architecture", "📝 Transcription"}


@pytest.mark.parametrize("tab", sorted(DEBUG_TABS))
def test_leaving_debug_moves_you_off_a_debug_only_tab(tab):
    assert modes.apply("operator", tab, DEBUG_TABS, 1, 1)[1]["selected"] == "analyze"
    assert "selected" not in modes.apply("debug", tab, DEBUG_TABS, 1, 1)[1]  # staying in Debug keeps your tab
    assert (
        "selected" not in modes.apply("operator", "📊 Quality", DEBUG_TABS, 1, 1)[1]
    )  # ... and so does a normal tab


def test_hint_text_differs_per_mode():
    assert modes.hint_html("operator") != modes.hint_html("debug")


# ---- the page is wired to the rules ----------------------------------------------------------
def test_the_page_starts_in_operator_mode_with_debug_parts_hidden():
    from ui.shell import build_app

    blocks = build_app().blocks.values()
    by_id = {getattr(b, "id", None): b for b in blocks if type(b).__name__ == "Tab"}
    for hidden in ("architecture", "transcription", "dbg-steps", "dbg-expect", "dbg-raw"):
        assert by_id[hidden].visible is False, hidden
    for shown in ("analyze", "library", "quality", "history", "transcript", "review", "reports"):
        assert by_id[shown].visible is not False, shown
    radios = [b for b in blocks if type(b).__name__ == "Radio" and b.label == "Mode"]
    assert len(radios) == 1 and radios[0].value == "operator"


def test_every_handler_output_is_wired_to_a_component():
    from ui.tabs import analyze

    src = inspect.getsource(analyze)
    for name in OUTPUT_ORDER:
        assert f'"{name}":' in src, name
    assert len(set(OUTPUT_ORDER)) == len(OUTPUT_ORDER)
    with pytest.raises(ValueError):
        named(("too", "few"))


# ---- Operator: compact progress --------------------------------------------------------------
def test_progress_chips_follow_the_run():
    t = FlowTracker()
    assert "Waiting for a call" in render_progress(t)
    t.begin()
    assert "cc-stage run" in render_progress(t) and "Intake" in render_progress(t)
    t.node_done("intake", {}, {"guard_severity": "none"})
    t.node_done("transcribe", {}, {"status": "transcribed"})
    html = render_progress(t)
    assert html.count("cc-stage done") == 2 and "cc-stage run" in html
    t.node_done("intent", {"llm_error": "timeout"}, {"intent": "other"})
    assert "cc-stage warn" in render_progress(t)


def _chips(html: str) -> dict:
    """{label: state} for the chips in a progress strip."""
    import re

    return {m[1]: m[0] for m in re.findall(r"cc-stage (\w+)'><i>[^<]*</i>(\w+)", html)}


def test_progress_saved_chip_is_done_on_the_normal_path():
    t = FlowTracker()
    t.begin()
    ok = {"guard_severity": "none", "status": "transcribed"}
    for node in (
        "intake",
        "transcribe",
        "intent",
        "sentiment",
        "summarize",
        "quality",
        "escalate",
        "persist",
    ):
        t.node_done(node, {}, ok)
    t.finish()
    chips = _chips(render_progress(t))
    assert set(chips.values()) == {"done"} and len(chips) == 8
    assert "Finished" in render_progress(t)


def test_progress_for_a_blocked_call_stops_early_and_skips_the_rest():
    t = FlowTracker()
    t.begin()
    t.node_done("intake", {}, {"guard_blocked": True, "guard_severity": "high"})
    t.node_done("persist_blocked", {}, {"guard_blocked": True})
    t.finish()
    chips = _chips(render_progress(t))
    assert chips["Intake"] == "bad" and chips["Saved"] == "bad"
    assert chips["Transcribe"] == chips["Intent"] == chips["Escalation"] == "skip"
    assert "Stopped early" in render_progress(t)


# ---- Debug: the step trace and its safety ----------------------------------------------------
class _Settings:  # stands in for utils.config.Settings, which carries the API keys
    groq_api_key = "SECRET-KEY-123"


def test_settings_object_never_reaches_the_trace_or_raw_state():
    update = {"transcript": "hi", "settings": _Settings(), "call_id": "c1"}
    assert "settings" not in safe_update(update)
    t = FlowTracker()
    t.begin()
    t.node_done("intake", {}, {"guard_severity": "none"})
    t.node_done("transcribe", update, {"status": "transcribed", **update})
    for html in (render_trace(t), render_state({"settings": _Settings(), "intent": "billing"})):
        assert "SECRET-KEY-123" not in html and "_Settings" not in html
    assert "billing" in render_state({"settings": _Settings(), "intent": "billing"})


def test_secret_looking_keys_are_masked_even_when_nested():
    out = safe_update(
        {"headers": {"Authorization": "Bearer abc", "api_key": "k", "ok": "fine"}, "token_count": 5}
    )
    assert out["headers"]["Authorization"] == "••••" and out["headers"]["api_key"] == "••••"
    assert out["headers"]["ok"] == "fine"


def test_long_values_are_truncated():
    out = safe_update({"text": "x" * (MAX_TEXT + 50), "items": list(range(MAX_ITEMS + 5))})
    assert len(out["text"]) < MAX_TEXT + 40 and "+50 chars" in out["text"]
    assert len(out["items"]) == MAX_ITEMS + 1 and "+5 more" in out["items"][-1]


def test_trace_html_is_escaped_and_lists_each_step():
    t = FlowTracker()
    t.begin()
    t.node_done("intake", {"note": "<script>alert(1)</script>"}, {"guard_severity": "none"})
    html = render_trace(t)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert html.count("<details>") == 1 and "Intake" in html
    assert "Run a call" in render_trace(FlowTracker())
    assert "appears here" in render_state(None)


# ---- Debug: expected vs actual ---------------------------------------------------------------
EXPECT = {"intent": "billing", "sentiment": "negative", "escalate": True, "guard": "none", "quality": "poor"}
GOOD = {
    "intent": "billing",
    "sentiment_score": -0.7,
    "escalate": True,
    "guard_severity": "none",
    "quality_score": 30,
}


def test_compare_buckets():
    assert all(ok for *_, ok in debug_checks.compare(EXPECT, GOOD))
    rows = {
        w: ok
        for w, _, _, ok in debug_checks.compare(EXPECT, {**GOOD, "intent": "other", "quality_score": 90})
    }
    assert rows["Intent"] is False and rows["Quality"] is False and rows["Sentiment"] is True
    blocked = dict(
        debug_checks.compare({**EXPECT, "guard": "blocked"}, {**GOOD, "guard_blocked": True}) and []
    )
    assert blocked == {}
    assert debug_checks.compare({"guard": "blocked"}, {"guard_blocked": True})[3][3] is True
    assert debug_checks.compare({"guard": "redacted"}, {"guard_severity": "low"})[3][3] is True


def test_render_expected_cases(monkeypatch):
    sample = {"id": "s001", "title": "T <b>", "audio_path": "/x/s001.mp3", "expect": EXPECT}
    monkeypatch.setattr(debug_checks, "load_samples", lambda *a, **k: [sample])
    assert "not one of the demo samples" in debug_checks.render_expected("/elsewhere/mine.wav", GOOD)
    assert "Load a sample" in debug_checks.render_expected("/x/s001.mp3", None)
    ok = debug_checks.render_expected("/x/s001.mp3", GOOD)
    assert "5 of 5 match" in ok
    assert "T &lt;b&gt;" in ok and "T <b>" not in ok  # the sample title is escaped
    differs = debug_checks.render_expected("/x/s001.mp3", {**GOOD, "intent": "other"})
    assert "4 of 5 match" in differs and "differs" in differs
    assert debug_checks.sample_for(None) is None and debug_checks.sample_for("") is None


def test_expected_vs_actual_checks_the_hold_only_when_the_sample_declares_it():
    from ui.handlers.debug_checks import compare

    base = {
        "intent": "billing",
        "sentiment": "neutral",
        "escalate": False,
        "guard": "none",
        "quality": "good",
    }
    result = {"intent": "billing", "sentiment_score": 0.0, "quality_score": 90, "status": "processed"}
    assert not any(row[0] == "Held for review" for row in compare(base, result))

    row = next(r for r in compare({**base, "hold": True}, result) if r[0] == "Held for review")
    assert row == ("Held for review", "True", "False", False)
    held = {**result, "status": "pending_review"}
    assert next(r for r in compare({**base, "hold": True}, held) if r[0] == "Held for review")[3] is True
    assert next(r for r in compare({**base, "hold": False}, result) if r[0] == "Held for review")[3] is True
