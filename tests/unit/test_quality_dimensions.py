"""S2: QA overall score is recomputed in code from five weighted dimensions."""

import workflow
from agents import quality
from agents.dimensions import (
    DIMENSION_WEIGHTS,
    assert_weights_sum_to_one,
    clamp_score,
    compute_overall,
    dimension_timestamps,
    has_time_marker,
)
from agents.quality import format_timed_transcript
from services.db import get_call, save_call


def _dim(score, just="Named justification [00:05]."):
    return {"score": score, "justification": just}


def _dims(score_map):
    return {n: _dim(score_map.get(n, 60)) for n in DIMENSION_WEIGHTS}


def _fake_run_json(captured, responses):
    """Capture each call; return the (possibly re-asked) responses in order."""
    state = {"n": 0}

    def _run(settings, messages, **kw):
        captured.extend(m.get("content", "") for m in messages)
        idx = min(state["n"], len(responses) - 1)
        state["n"] += 1
        return responses[idx], None

    return _run


def test_weights_sum_to_one():
    assert assert_weights_sum_to_one()
    assert abs(sum(DIMENSION_WEIGHTS.values()) - 1.0) < 1e-6
    assert DIMENSION_WEIGHTS["problem_resolution"] == 0.30


def test_compute_overall_fixed_set():
    scores = {"professionalism": 70, "empathy": 80, "problem_resolution": 90, "compliance": 60, "clarity": 50}
    assert compute_overall(scores) == 0.15 * 70 + 0.20 * 80 + 0.30 * 90 + 0.20 * 60 + 0.15 * 50


def test_clamping():
    assert clamp_score(120) == 100.0
    assert clamp_score(-5) == 0.0
    assert clamp_score("72.5") == 72.5
    import pytest

    with pytest.raises(ValueError):
        clamp_score(True)
    with pytest.raises(ValueError):
        clamp_score("not-a-number")


def test_llm_overall_score_is_ignored(test_settings, monkeypatch):
    # Dimensions averaging 62.5; model says overall_score 99 — the stored value must be 62.5.
    response = {
        "dimensions": _dims(dict.fromkeys(DIMENSION_WEIGHTS, 62.5)),
        "overall_score": 99,
        "compliance_flags": [],
    }
    captured = []
    monkeypatch.setattr(quality, "run_json", _fake_run_json(captured, [response]))
    out, _ = quality.score_quality("hello", test_settings)
    assert out.overall_score == 62.5
    assert out.llm_reported_total == 99.0
    assert out.qa_incomplete is False


def test_missing_dimension_reask_then_neutral(test_settings, monkeypatch):
    # First response misses compliance; re-ask also returns it missing → neutral 50.
    responses = [
        {"dimensions": {n: _dim(50) for n in DIMENSION_WEIGHTS if n != "compliance"}, "compliance_flags": []},
        {"dimensions": {n: _dim(50) for n in DIMENSION_WEIGHTS if n != "compliance"}, "compliance_flags": []},
    ]
    captured = []
    monkeypatch.setattr(quality, "run_json", _fake_run_json(captured, responses))
    out, _ = quality.score_quality("hello", test_settings)
    calls = len([c for c in captured if "call-quality scoring" in c])
    assert calls >= 1
    assert out.qa_incomplete is True
    assert "compliance" in out.incomplete_dimensions
    assert out.dimensions["compliance"].score == 50.0


def test_reask_recovers(test_settings, monkeypatch):
    first = {"dimensions": {n: _dim(50) for n in DIMENSION_WEIGHTS if n != "clarity"}, "compliance_flags": []}
    second = {"dimensions": _dims(dict.fromkeys(DIMENSION_WEIGHTS, 50)), "compliance_flags": []}
    captured = []
    monkeypatch.setattr(quality, "run_json", _fake_run_json(captured, [first, second]))
    out, _ = quality.score_quality("hello", test_settings)
    assert out.qa_incomplete is False
    assert out.dimensions["clarity"].score == 50.0


def test_timestamps_appear_in_prompt(test_settings, monkeypatch):
    captured = []
    response = {"dimensions": _dims(dict.fromkeys(DIMENSION_WEIGHTS, 50)), "compliance_flags": []}
    monkeypatch.setattr(quality, "run_json", _fake_run_json(captured, [response]))
    segments = [{"start": 0.0, "end": 1.0, "text": "Hello"}, {"start": 75.0, "end": 76.0, "text": "Goodbye"}]
    quality.score_quality("Hello Goodbye", test_settings, segments=segments)
    user_messages = [c for c in captured if "TRANSCRIPT" in c]
    assert user_messages, "QA prompt was never built"
    prompt = user_messages[0]
    assert "[00:00]" in prompt
    assert "[01:15]" in prompt  # 75s = 01:15


def test_summary_appears_in_qa_prompt(test_settings, monkeypatch):
    captured = []
    response = {"dimensions": _dims(dict.fromkeys(DIMENSION_WEIGHTS, 50)), "compliance_flags": []}
    monkeypatch.setattr(quality, "run_json", _fake_run_json(captured, [response]))
    quality.score_quality("hello world", test_settings, summary="Customer was charged twice.")
    user_messages = [c for c in captured if "TRANSCRIPT" in c]
    assert any("Customer was charged twice." in m for m in user_messages)


def test_format_timed_transcript():
    segs = [{"start": 0.0, "end": 3.0, "text": "hi"}]
    assert format_timed_transcript("hi", segs) == "[00:00] hi"
    assert format_timed_transcript("plain", []) == "plain"
    assert format_timed_transcript("plain", None) == "plain"


def test_dimension_timestamps_extraction():
    assert dimension_timestamps("It was good [01:05] at the start and [00:30] again") == [
        "[00:30]",
        "[01:05]",
    ]
    assert has_time_marker("no markers") is False
    assert has_time_marker("ok [00:01]") is True


def test_qa_dimensions_persist(test_settings, monkeypatch):
    captured = []
    response = {
        "dimensions": _dims(dict.fromkeys(DIMENSION_WEIGHTS, 50)),
        "compliance_flags": [{"flag": "no greeting", "severity": "major", "timestamp": "[00:00]"}],
        "rationale": "ok",
    }
    monkeypatch.setattr(quality, "run_json", _fake_run_json(captured, [response]))
    out, _ = quality.score_quality("hello", test_settings)
    state = {
        "status": "processed",
        "transcript": "hello",
        "segments": [{"start": 0.0, "end": 1.0, "text": "hello"}],
        "quality_score": out.overall_score,
        "qa_dimensions": out.qa_payload(),
        "qa_incomplete": out.qa_incomplete,
        "notes": ["persisted"],
    }
    cid = save_call(test_settings, state)
    call = get_call(test_settings, cid)
    assert call is not None
    assert call["qa_dimensions"]["overall_score"] == out.overall_score
    assert call["qa_dimensions"]["flags"][0]["flag"] == "no greeting"
    assert call["qa_dimensions"]["flags"][0]["severity"] == "major"


def test_escalation_reacts_to_low_overall(test_settings, tmp_path, monkeypatch):
    """A low computed overall must force escalation via the safety net."""
    import wave

    from agents import escalate, intent, sentiment, summarize

    wav = tmp_path / "call.wav"
    n = 8000
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * n)

    class FakeSeg:
        def __init__(self, s, e, t):
            self.start, self.end, self.text, self.avg_logprob = s, e, t, -0.5

    class FakeInfo:
        language = "en"
        duration = 1.0

    class FakeModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, path, **kw):
            segs = [FakeSeg(0.0, 1.0, "worst call ever")]
            return iter(segs), FakeInfo()

    monkeypatch.setattr("faster_whisper.WhisperModel", FakeModel)

    # Low-quality dims (overall ~20) + an escalate agent that refuses to escalate.
    low = {
        "dimensions": {n: _dim(20) for n in DIMENSION_WEIGHTS},
        "compliance_flags": [],
        "rationale": "terrible",
    }
    monkeypatch.setattr(quality, "run_json", lambda *a, **k: (low, None))
    monkeypatch.setattr(
        intent, "run_json", lambda *a, **k: ({"intent": "complaint", "confidence": 0.9}, None)
    )
    monkeypatch.setattr(
        sentiment,
        "run_json",
        lambda *a, **k: ({"sentiment": "negative", "confidence": 0.9, "overall_score": -0.5}, None),
    )
    monkeypatch.setattr(
        summarize,
        "run_json",
        lambda *a, **k: ({"summary": "bad", "key_points": [], "resolution": "none"}, None),
    )
    monkeypatch.setattr(
        escalate,
        "run_json",
        lambda *a, **k: (
            {"escalate": False, "priority": "low", "reason": "fine", "suggested_queue": "standard"},
            None,
        ),
    )

    result = workflow.run_pipeline(str(wav), settings=test_settings)
    # S6: a compliance dimension below 40 routes the call to supervisor review
    # instead of persisting it as processed — the low-overall safety net still
    # forces escalation, but the call now waits for a human decision.
    assert result["status"] == "pending_review"
    assert result["quality_score"] < 40
    assert result["escalate"] is True


def test_compute_overall_neutral_for_missing_or_invalid():
    # Missing and invalid dimensions contribute the neutral 50, not 0.
    scores = {"professionalism": 100, "empathy": "junk", "problem_resolution": None}
    total = 0.15 * 100 + 0.20 * 50 + 0.30 * 50 + 0.20 * 50 + 0.15 * 50
    assert compute_overall(scores) == round(total, 1)
