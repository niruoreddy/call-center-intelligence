"""Quality board, history filters, sidebar stats and the demo-library handlers (all offline)."""

import types

import pytest

import ui.handlers.history as history
import ui.handlers.library as library
import ui.handlers.quality as quality
import ui.handlers.shared as shared
from services.db import save_call
from tests.unit.test_handlers_misc import _state

BAD = {
    "quality_score": 30.0,
    "sentiment_score": -0.8,
    "escalate": True,
    "escalation_priority": "critical",
    "status": "pending_review",
}
OK = {"quality_score": 90.0, "sentiment_score": 0.6}
MID = {"quality_score": 60.0, "sentiment_score": -0.3}
BLOCKED = {"status": "blocked", "guard_blocked": True, "guard_severity": "high"}


@pytest.fixture
def seeded(test_settings, monkeypatch):
    for mod in (history, quality, shared):
        monkeypatch.setattr(mod, "settings", test_settings)
    monkeypatch.setattr(library, "settings", test_settings)
    for over in (BAD, OK, MID, BLOCKED, {"status": "failed", "quality_score": 0}):
        save_call(test_settings, _state(**over))
    return test_settings


@pytest.mark.parametrize(
    ("flt", "expected"),
    [
        ("All", 5),
        ("Needs attention", 3),
        ("Watch", 1),
        ("Healthy", 1),
        ("Escalated", 1),
        ("Blocked / failed", 2),
    ],
)
def test_history_filters(seeded, flt, expected):
    html = history.handle_history(flt)
    assert html.count("<tr class=") == expected


def test_history_empty_filter_message(test_settings, monkeypatch):
    monkeypatch.setattr(history, "settings", test_settings)
    save_call(test_settings, _state(**OK))
    assert "Nothing matches" in history.handle_history("Needs attention")
    assert "Nothing matches" not in history.handle_history("All")


def test_stats_show_the_health_bar(seeded):
    html = quality.handle_stats()
    assert "Call health" in html and "Needs attention" in html


@pytest.mark.parametrize("flt", ["All", "Needs attention", "Watch", "Healthy"])
def test_health_board_groups(seeded, flt):
    html = quality.handle_health_board(flt)
    assert "cc-row-" in html
    if flt == "All":
        assert "escalated critical" in html and "blocked by guard" in html
        assert "processing failed" in html and "awaiting supervisor" in html
        assert "all good" in html and "very negative" in html


def test_health_board_empty(test_settings, monkeypatch):
    monkeypatch.setattr(quality, "settings", test_settings)
    assert "No calls yet" in quality.handle_health_board("All")


def test_health_board_group_with_no_calls(test_settings, monkeypatch):
    monkeypatch.setattr(quality, "settings", test_settings)
    save_call(test_settings, _state(**OK))
    assert "None." in quality.handle_health_board("All")


def test_dimensions_defaults_to_latest_call_and_handles_unknown(seeded):
    assert "cc-card" in quality.handle_quality_dimensions("")
    assert "not found" in quality.handle_quality_dimensions("nope")


def test_sidebar_stats(test_settings, monkeypatch):
    monkeypatch.setattr(shared, "settings", test_settings)
    assert "No calls yet" in shared.sidebar_stats()
    save_call(test_settings, _state(**BAD))
    html = shared.sidebar_stats()
    assert "Avg quality" in html and "Need attention" in html


def test_recent_call_choices_label(test_settings, monkeypatch):
    monkeypatch.setattr(shared, "settings", test_settings)
    cid = save_call(test_settings, _state(**OK))
    ((label, value),) = shared.recent_call_choices()
    assert value == cid and cid[:8] in label and "q=90" in label


# ---- demo library handlers -----------------------------------------------------------------
def _sample(i, category="billing", guard="none", sentiment="negative"):
    return {
        "id": f"s{i:03d}",
        "title": f"Call {i}",
        "category": category,
        "scenario": "scn <b>x</b>",
        "tags": ["t"],
        "duration": 30.0,
        "audio_path": f"/x/s{i:03d}.mp3",
        "transcript": "Agent: Hi\nCustomer: Hello <i>\nstray",
        "expect": {
            "intent": "billing",
            "sentiment": sentiment,
            "escalate": True,
            "guard": guard,
            "quality": "poor",
        },
    }


@pytest.fixture
def lib(monkeypatch):
    samples = [_sample(1), _sample(2, "complaint", "blocked"), _sample(3, "billing", "redacted", "positive")]
    monkeypatch.setattr(library, "load_samples", lambda *a, **k: samples)
    monkeypatch.setattr(
        library, "get_sample", lambda sid, *a, **k: next((s for s in samples if s["id"] == sid), None)
    )
    return samples


def test_choices(lib):
    cats = library.category_choices()
    assert cats[0] == ("All samples (3)", "")
    assert [n for n, v in cats if v == "billing"] == ["Billing (2)"]
    assert [v for _, v in library.sample_choices("billing")] == ["s001", "s003"]


def test_sample_card_escapes_and_shows_script(lib):
    card = library.sample_card(lib[0], with_script=True)
    assert "<b>x</b>" not in card and "&lt;b&gt;x&lt;/b&gt;" in card
    assert "Hello &lt;i&gt;" in card and "Script" in card
    assert "Script" not in library.sample_card(lib[0])
    assert "Pick a sample" in library.sample_card(None)


@pytest.mark.parametrize("guard", ["none", "redacted", "blocked"])
def test_expect_pills(guard):
    assert "cc-pill" in library.expect_pills(_sample(1, guard=guard))


def test_pick_category_random_load(lib):
    audio, card = library.handle_pick("s002")
    assert audio == "/x/s002.mp3" and "Call 2" in card
    assert library.handle_pick("") == (None, library.sample_card(None))
    upd = library.handle_category("complaint")
    assert upd["value"] == "s002"
    assert library.handle_category("nothing")["value"] is None
    upd, audio, card = library.handle_random("")
    assert audio.endswith(".mp3") and card
    assert library.handle_random("zzz")[1] is None
    path, tab = library.handle_load("s001")
    assert path == "/x/s001.mp3" and tab["selected"] == "analyze"
    assert library.handle_load("")[0]["__type__"] == "update"


def test_catalog_frame_and_selection(lib):
    frame = library.catalog_frame("", "", "")
    assert len(frame.data) == 3
    assert len(library.catalog_frame("complaint", "", "").data) == 1
    assert len(library.handle_catalog("", "call 3", "").data) == 1
    evt = types.SimpleNamespace(index=[1, 0])
    upd, audio, card = library.handle_catalog_select(evt, "", "", "")
    assert upd["value"] == "s002" and "Script" in card
    assert library.handle_catalog_select(types.SimpleNamespace(index=[99, 0]), "", "", "")[1] is None


def _verified():
    from services.captcha import new_challenge, verify_challenge

    ch = new_challenge()
    verify_challenge(ch.token, ch.challenge)
    return ch.token


def test_batch_needs_the_captcha(lib, test_settings, monkeypatch):
    monkeypatch.setattr(library, "settings", test_settings)
    out = list(library.handle_batch(2, "", ""))
    assert len(out) == 1 and "Verify the CAPTCHA" in out[0][0]


def test_batch_runs_samples_and_survives_an_error(lib, test_settings, monkeypatch):
    monkeypatch.setattr(library, "settings", test_settings)
    monkeypatch.setattr(library, "sidebar_stats", lambda: "stats")
    monkeypatch.setattr(library, "pick_random", lambda pool, n, **k: pool[:n])
    calls = []

    def fake_run(path, settings=None):
        calls.append(path)
        if path.endswith("s002.mp3"):
            raise RuntimeError("boom")
        return {
            "status": "processed",
            "sentiment_score": -0.5,
            "quality_score": 55,
            "escalate": True,
            "escalation_priority": "high",
            "guard_severity": "none",
        }

    monkeypatch.setattr(library, "run_pipeline", fake_run)
    out = list(library.handle_batch(3, "", _verified(), progress=lambda *a, **k: None))
    assert len(calls) == 3
    final_html, stats = out[-1]
    assert "Analyzed 3 calls" in final_html and "boom" in final_html and stats == "stats"


def test_batch_with_empty_pool(monkeypatch, test_settings):
    monkeypatch.setattr(library, "settings", test_settings)
    monkeypatch.setattr(library, "load_samples", lambda *a, **k: [])
    out = list(library.handle_batch(2, "", _verified(), progress=lambda *a, **k: None))
    assert "No samples to run" in out[0][0]
