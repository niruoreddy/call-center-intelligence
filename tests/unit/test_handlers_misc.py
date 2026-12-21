"""Unit tests for the remaining UI handler modules (0% coverage → renderable paths)."""

import ui.handlers.history as history_handler
import ui.handlers.quality as quality_handler
import ui.handlers.transcript as transcript_handler
from services.db import save_call


def _state(**over):
    base = {
        "audio_path": "/tmp/x.wav",
        "duration_seconds": 1.0,
        "language": "en",
        "status": "processed",
        "transcript": "hello world",
        "intent": "billing",
        "intent_confidence": 0.9,
        "sentiment": "negative",
        "sentiment_confidence": 0.8,
        "sentiment_score": -0.5,
        "quality_score": 70.0,
        "escalate": False,
        "escalation_priority": "low",
        "escalation_reason": "",
        "escalation_queue": "standard",
        "summary": "s",
        "key_points": [],
        "resolution": "done",
        "guard_severity": "none",
        "guard_threat": False,
        "guard_blocked": False,
        "classification_label": "safe",
        "chain_used": ["GROQ"],
        "chain_attempts": [],
        "llm_error": "",
        "redacted_text": "",
        "notes": [],
        "segments": [{"start": 0.0, "end": 1.0, "text": "hello", "speaker": "Agent"}],
    }
    base.update(over)
    return base


def _patch(mod, settings, monkeypatch):
    monkeypatch.setattr(mod, "settings", settings)


# --- history -----------------------------------------------------------------


def test_handle_history_empty(test_settings, monkeypatch):
    _patch(history_handler, test_settings, monkeypatch)
    assert "No calls yet" in history_handler.handle_history()


def test_handle_history_rows(test_settings, monkeypatch):
    _patch(history_handler, test_settings, monkeypatch)
    save_call(test_settings, _state())
    rows = history_handler.handle_history()
    assert "processed" in rows or "✅" in rows


# --- quality -----------------------------------------------------------------


def test_handle_stats_empty(test_settings, monkeypatch):
    _patch(quality_handler, test_settings, monkeypatch)
    assert "No calls yet" in quality_handler.handle_stats()


def test_handle_stats_with_call(test_settings, monkeypatch):
    _patch(quality_handler, test_settings, monkeypatch)
    save_call(test_settings, _state(escalate=True, escalation_priority="high"))
    text = quality_handler.handle_stats()
    assert "**Total calls:** 1" in text


def test_handle_quality_dimensions_no_calls(test_settings, monkeypatch):
    _patch(quality_handler, test_settings, monkeypatch)
    assert "No calls yet" in quality_handler.handle_quality_dimensions("")


def test_handle_quality_dimensions_not_found(test_settings, monkeypatch):
    _patch(quality_handler, test_settings, monkeypatch)
    assert "Call not found" in quality_handler.handle_quality_dimensions("does-not-exist")


def test_handle_quality_dimensions_renders_dims_and_flags(test_settings, monkeypatch):
    _patch(quality_handler, test_settings, monkeypatch)
    cid = save_call(
        test_settings,
        _state(
            qa_dimensions={
                "dimensions": {
                    "professionalism": {
                        "score": 70.0,
                        "weight": 0.15,
                        "justification": "Good [00:01].",
                        "timestamps": ["[00:01]"],
                        "valid": True,
                    },
                    "empathy": {
                        "score": 50.0,
                        "weight": 0.20,
                        "justification": "Meh [00:02].",
                        "timestamps": [],
                        "valid": True,
                    },
                },
                "weights": {"professionalism": 0.15, "empathy": 0.20},
                "overall_score": 63.0,
                "flags": [{"flag": "no closure", "severity": "major", "timestamp": "[00:09]"}],
                "llm_reported_total": 99,
                "incomplete_dimensions": [],
                "qa_incomplete": False,
            },
            qa_incomplete=False,
        ),
    )
    text = quality_handler.handle_quality_dimensions(cid)
    assert "overall" in text.lower()
    assert "professionalism" in text.lower()
    assert "[MAJOR]" in text


# --- transcript --------------------------------------------------------------


def test_handle_playback_empty(test_settings, monkeypatch):
    _patch(transcript_handler, test_settings, monkeypatch)
    text, md = transcript_handler.handle_playback("")
    assert text == ""
    assert "Pick a call" in md


def test_handle_playback_not_found(test_settings, monkeypatch):
    _patch(transcript_handler, test_settings, monkeypatch)
    _, md = transcript_handler.handle_playback("does-not-exist")
    assert "not found" in md


def test_handle_playback_renders_segments(test_settings, monkeypatch):
    _patch(transcript_handler, test_settings, monkeypatch)
    cid = save_call(test_settings, _state())
    text, md = transcript_handler.handle_playback(cid)
    assert "hello world" in text
    assert "Agent" in md


# --- transcription ────────────────────────────────────────────────────────---


def test_transcription_empty_path(test_settings, monkeypatch):
    import ui.handlers.transcription as transcription_handler

    monkeypatch.setattr(transcription_handler, "settings", test_settings)
    assert transcription_handler.handle_transcription("") == ""


# --- reports ─────────────────────────────────────────────────────────────────


def test_reports_empty_lists_return_none(test_settings, monkeypatch):
    import ui.handlers.reports as reports_handler

    monkeypatch.setattr(reports_handler, "settings", test_settings)
    assert reports_handler.handle_batch_report() is None
    assert reports_handler.handle_batch_report_json() is None


def test_reports_provider_info(test_settings, monkeypatch):
    import ui.handlers.reports as reports_handler

    monkeypatch.setattr(reports_handler, "settings", test_settings)
    text = reports_handler.handle_provider_info()
    assert "Primary" in text
    assert "GROQ" in text


# --- analyze pipeline path (mocked) ------------------------------------------


def test_handle_analyze_empty_path(test_settings, monkeypatch):
    import ui.handlers.analyze as analyze_handler

    monkeypatch.setattr(analyze_handler, "settings", test_settings)
    msg, *_ = analyze_handler.handle_analyze("", "")
    assert "upload an audio file" in msg


def test_handle_analyze_success_path(test_settings, monkeypatch, tmp_path):
    import ui.handlers.analyze as analyze_handler

    monkeypatch.setattr(analyze_handler, "settings", test_settings)
    monkeypatch.setattr(
        analyze_handler,
        "run_pipeline",
        lambda *a, **k: {
            "call_id": "abc123",
            "status": "processed",
            "duration_seconds": 42.0,
            "language": "en",
            "intent": "billing",
            "intent_confidence": 0.88,
            "sentiment": "negative",
            "sentiment_score": -0.4,
            "quality_score": 72.0,
            "escalate": False,
            "escalation_priority": "low",
            "guard_severity": "none",
            "guard_blocked": False,
            "chain_used": ["GROQ"],
            "summary": "summary text",
            "resolution": "resolved it",
            "transcript": "transcript text",
            "key_points": ["point one", "point two"],
            "guard_reasons": [],
            "redacted_text": "",
        },
    )
    out = analyze_handler.handle_analyze("fake.wav", "token")
    assert out[0].startswith("✅") or "PROCESSED" in out[0]
    assert "abc123" in out[1]
    assert out[3].startswith("summary text")
    assert "transcript text" in out[2]
    assert out[6] == "abc123"


def test_handle_analyze_error_path(test_settings, monkeypatch):
    import ui.handlers.analyze as analyze_handler

    monkeypatch.setattr(analyze_handler, "settings", test_settings)

    def boom(*a, **k):
        raise RuntimeError("pipeline blew up")

    monkeypatch.setattr(analyze_handler, "run_pipeline", boom)
    msg, *_ = analyze_handler.handle_analyze("fake.wav", "token")
    assert "Pipeline error" in msg


def test_analyze_report_persists_call(test_settings, monkeypatch):
    import ui.handlers.analyze as analyze_handler

    monkeypatch.setattr(analyze_handler, "settings", test_settings)
    cid = save_call(test_settings, _state())
    assert analyze_handler.handle_report(cid)
    assert analyze_handler.handle_report_json(cid)


# --- reports with data --------------------------------------------------------


def test_reports_batch_with_call(test_settings, monkeypatch):
    import ui.handlers.reports as reports_handler

    monkeypatch.setattr(reports_handler, "settings", test_settings)
    save_call(test_settings, _state())
    assert reports_handler.handle_batch_report()
    assert reports_handler.handle_batch_report_json()


# --- transcription with a pipeline --------------------------------------------


def test_transcription_success(test_settings, monkeypatch):
    import ui.handlers.transcription as transcription_handler

    monkeypatch.setattr(transcription_handler, "settings", test_settings)
    monkeypatch.setattr(transcription_handler, "run_pipeline", lambda *a, **k: {"transcript": "the text"})
    assert transcription_handler.handle_transcription("fake.wav") == "the text"


# --- UI shell (headless render — app build + each tab) ────────────────────────


def test_build_app_renders_headless(test_settings, monkeypatch):
    """Every tab/app module imports and builds without a server or real DB."""
    import ui.handlers.history as h_history
    import ui.handlers.quality as h_quality
    import ui.handlers.reports as h_reports
    import ui.handlers.review_queue as h_rq
    import ui.handlers.shared as h_shared
    import ui.handlers.transcript as h_transcript
    import ui.tabs.quality as t_quality
    import ui.tabs.review_queue as t_rq

    monkeypatch.setattr(h_shared, "settings", test_settings)
    for mod in (h_history, h_quality, h_reports, h_rq, h_transcript):
        monkeypatch.setattr(mod, "settings", test_settings)
    monkeypatch.setattr(t_quality, "settings", test_settings)
    monkeypatch.setattr(t_rq, "settings", test_settings)

    from ui.app import build_app

    demo = build_app()
    assert demo is not None
    assert demo.title == test_settings.app_name


def test_analyze_report_empty(test_settings, monkeypatch):
    import ui.handlers.analyze as analyze_handler

    monkeypatch.setattr(analyze_handler, "settings", test_settings)
    assert analyze_handler.handle_report("") is None
    assert analyze_handler.handle_report_json("") is None


def test_analyze_captcha_roundtrip(test_settings, monkeypatch):
    import ui.handlers.analyze as analyze_handler

    monkeypatch.setattr(analyze_handler, "settings", test_settings)
    token, challenge = analyze_handler.handle_new_challenge()
    assert token and challenge

    wrong_msg, _ = analyze_handler.handle_verify(token, "definitely-wrong")
    assert "Incorrect" in wrong_msg

    token, challenge = analyze_handler.handle_new_challenge()
    good_msg, _ = analyze_handler.handle_verify(token, challenge)
    assert "verified" in good_msg.lower()
