"""Integration tests — the supervisor-review route, review decision recording,
uniform node error isolation and the cached graph (S6)."""

import wave
from pathlib import Path

import workflow
from agents import escalate, intent, quality, sentiment, summarize
from services.db import get_call, pending_review_calls
from workflow import route_after_escalate


def _make_wav(path: Path, seconds=0.5, sr=16000):
    n = int(seconds * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n)
    return path


class _FakeSeg:
    def __init__(self, s, e, t, lp=-0.5):
        self.start, self.end, self.text, self.avg_logprob = s, e, t, lp


class _FakeInfo:
    def __init__(self, lang="en", dur=1.5):
        self.language = lang
        self.duration = dur


def _fake_model_cls(text_and_segments):
    class FakeModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, path, **kw):
            segs = [_FakeSeg(s[0], s[1], s[2]) for s in text_and_segments]
            return iter(segs), _FakeInfo()

    return FakeModel


def _fake_json(out):
    def _run(settings, messages, **kw):
        return out, None

    return _run


def _dims(score=60, just="Named justification [00:05]."):
    from agents.dimensions import DIMENSION_WEIGHTS

    return {n: {"score": score, "justification": just} for n in DIMENSION_WEIGHTS}


def _qual_dict(dims_score=60, flags=None):
    return {
        "dimensions": _dims(dims_score),
        "compliance_flags": flags or [],
        "rationale": "ok",
    }


def _mock_all(monkeypatch, wav, tmp_path, qual_out, escalate_out=None):
    monkeypatch.setattr(
        "faster_whisper.WhisperModel",
        _fake_model_cls([(0.0, 0.5, "Hello, how can I help?"), (0.5, 1.2, "I was charged twice.")]),
    )
    monkeypatch.setattr(
        intent,
        "run_json",
        _fake_json(
            {"intent": "billing", "confidence": 0.9, "rationale": "billing", "sub_category": "charge"}
        ),
    )
    monkeypatch.setattr(
        sentiment,
        "run_json",
        _fake_json(
            {"sentiment": "negative", "confidence": 0.8, "overall_score": -0.6, "rationale": "frustrated"}
        ),
    )
    monkeypatch.setattr(quality, "run_json", _fake_json(qual_out))
    monkeypatch.setattr(
        summarize,
        "run_json",
        _fake_json({"summary": "refund.", "key_points": ["charge"], "resolution": "refund"}),
    )
    monkeypatch.setattr(
        escalate,
        "run_json",
        _fake_json(
            escalate_out
            or {"escalate": False, "priority": "low", "reason": "", "suggested_queue": "standard"}
        ),
    )


def _query_audit(test_settings, call_id=None):
    from sqlalchemy import select

    from database.models import AuditLog
    from services.db import init_db

    _, SessionLocal = init_db(test_settings)
    with SessionLocal() as sess:
        rows = sess.execute(select(AuditLog).order_by(AuditLog.id.asc())).scalars().all()
        if call_id:
            rows = [r for r in rows if r.call_id == call_id or r.call_id is None]
        return rows


def test_review_route_branches_unit():
    """Both branches of route_after_escalate — pure function of state."""
    persist_state = {
        "qa_dimensions": {"dimensions": {"compliance": {"score": 60.0}}, "flags": []},
        "escalation_priority": "low",
    }
    assert route_after_escalate(persist_state) == "persist"

    compliance_low = {
        "qa_dimensions": {"dimensions": {"compliance": {"score": 20.0}}, "flags": []},
        "escalation_priority": "low",
    }
    assert route_after_escalate(compliance_low) == "review"

    critical_flag = {
        "qa_dimensions": {
            "dimensions": {"compliance": {"score": 60.0}},
            "flags": [{"flag": "promised refund", "severity": "critical", "timestamp": "[00:01]"}],
        },
        "escalation_priority": "low",
    }
    assert route_after_escalate(critical_flag) == "review"

    critical_priority = {
        "qa_dimensions": {"dimensions": {"compliance": {"score": 60.0}}, "flags": []},
        "escalation_priority": "critical",
    }
    assert route_after_escalate(critical_priority) == "review"


def test_persist_route_on_clean_call(test_settings, tmp_path, monkeypatch):
    wav = _make_wav(tmp_path / "clean.wav")
    _mock_all(monkeypatch, wav, tmp_path, _qual_dict(60))

    result = workflow.run_pipeline(str(wav), settings=test_settings)

    assert result["status"] == "processed"
    call = get_call(test_settings, result["call_id"])
    assert call["status"] == "processed"
    assert not call["review_status"]


def test_review_route_on_critical_compliance_flag(test_settings, tmp_path, monkeypatch):
    wav = _make_wav(tmp_path / "critical.wav")
    _mock_all(
        monkeypatch,
        wav,
        tmp_path,
        _qual_dict(
            60,
            flags=[{"flag": "promised refund not issued", "severity": "critical", "timestamp": "[00:10]"}],
        ),
    )

    result = workflow.run_pipeline(str(wav), settings=test_settings)

    assert result["status"] == "pending_review"
    assert result["review_status"] == "pending"
    assert "critical compliance flag" in result["review_reason"]

    call = get_call(test_settings, result["call_id"])
    assert call["status"] == "pending_review"
    assert call["review_status"] == "pending"
    assert "critical compliance flag" in call["review_reason"]

    rows = _query_audit(test_settings, call["id"])
    assert "supervisor review requested" in [r.event for r in rows]


def test_review_route_on_compliance_below_40(test_settings, tmp_path, monkeypatch):
    wav = _make_wav(tmp_path / "low.wav")
    qual_out = _qual_dict(40)
    qual_out["dimensions"]["compliance"] = {"score": 20, "justification": "Named justification [00:07]."}
    _mock_all(monkeypatch, wav, tmp_path, qual_out)

    result = workflow.run_pipeline(str(wav), settings=test_settings)

    assert result["status"] == "pending_review"
    assert "compliance dimension below 40" in result["review_reason"]


def test_node_failure_still_persists_the_call(test_settings, tmp_path, monkeypatch):
    wav = _make_wav(tmp_path / "boom.wav")
    _mock_all(monkeypatch, wav, tmp_path, _qual_dict(60))

    def boom(settings, messages, **kw):
        raise RuntimeError("provider exploded")

    monkeypatch.setattr(escalate, "run_json", boom)

    result = workflow.run_pipeline(str(wav), settings=test_settings)

    assert result["status"] == "processed"
    notes = result.get("notes") or []
    assert any("escalate" in n.lower() for n in notes)

    call = get_call(test_settings, result["call_id"])
    assert call["status"] == "processed"

    rows = _query_audit(test_settings, call["id"])
    assert any(r.event == "node failed" for r in rows)


def test_graph_is_cached():
    graph = workflow.get_graph()
    again = workflow.get_graph()
    assert graph is again


def test_review_decision_recorded_by_handler(test_settings, tmp_path, monkeypatch):
    from ui.handlers import review_queue as review_handler

    wav = _make_wav(tmp_path / "decide.wav")
    _mock_all(
        monkeypatch,
        wav,
        tmp_path,
        _qual_dict(
            60,
            flags=[{"flag": "promised refund not issued", "severity": "critical", "timestamp": "[00:10]"}],
        ),
    )

    result = workflow.run_pipeline(str(wav), settings=test_settings)
    assert result["status"] == "pending_review"
    call_id = result["call_id"]

    # The handler reads the settings singleton from ui.handlers.review_queue.
    monkeypatch.setattr(review_handler, "settings", test_settings)

    outcome, _queue = review_handler.handle_approve(call_id, "jane")
    assert "jane" in outcome

    call = get_call(test_settings, call_id)
    assert call["status"] == "processed"
    assert call["review_status"] == "approved"
    assert call["decision"] == "approved"
    assert call["reviewer"] == "jane"
    assert call["reviewed_at"]

    rows = _query_audit(test_settings, call_id)
    assert any(r.event == "supervisor review decided" for r in rows)

    assert call_id not in [c["id"] for c in pending_review_calls(test_settings)]


def test_review_override_decision_recorded_by_handler(test_settings, tmp_path, monkeypatch):
    from ui.handlers import review_queue as review_handler

    wav = _make_wav(tmp_path / "override.wav")
    _mock_all(
        monkeypatch,
        wav,
        tmp_path,
        _qual_dict(
            60,
            flags=[{"flag": "promised refund not issued", "severity": "critical", "timestamp": "[00:10]"}],
        ),
    )

    result = workflow.run_pipeline(str(wav), settings=test_settings)
    call_id = result["call_id"]

    monkeypatch.setattr(review_handler, "settings", test_settings)

    outcome, _queue = review_handler.handle_override(call_id, "jdoe")
    assert "override" in outcome

    call = get_call(test_settings, call_id)
    assert call["review_status"] == "overridden"
    assert call["decision"] == "override"
    assert call["reviewer"] == "jdoe"
    assert call["reviewed_at"]

    rows = _query_audit(test_settings, call_id)
    assert any(r.event == "supervisor review decided" for r in rows)


def test_pending_review_appears_in_queue_listing(test_settings, tmp_path, monkeypatch):
    from ui.handlers import review_queue as review_handler

    monkeypatch.setattr(review_handler, "settings", test_settings)

    wav = _make_wav(tmp_path / "queue.wav")
    _mock_all(
        monkeypatch,
        wav,
        tmp_path,
        _qual_dict(
            60,
            flags=[{"flag": "promised refund not issued", "severity": "critical", "timestamp": "[00:10]"}],
        ),
    )
    result = workflow.run_pipeline(str(wav), settings=test_settings)

    text = review_handler.handle_review_queue()
    assert result["call_id"][:8] in text
