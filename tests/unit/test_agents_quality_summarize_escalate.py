"""Unit tests for agents/quality.py, agents/summarize.py, agents/escalate.py."""

from agents import escalate, quality, summarize
from agents.models import EscalationOutput, QualityOutput, SummaryOutput


def _fake(out):
    def _run(settings, messages, **kw):
        return out, None

    return _run


# ---- Quality ----
def _dim_set(score, **kw):
    out = {"score": score, "justification": "Justification with [00:05] timestamp."}
    out.update(kw)
    return out


def _quality_fake_output(**dims):
    defaults = {
        name: _dim_set(70)
        for name in ("professionalism", "empathy", "problem_resolution", "compliance", "clarity")
    }
    defaults.update(dims)
    return {"dimensions": defaults, "compliance_flags": [], "rationale": "decent"}


def test_quality_empty(test_settings):
    out, _ = quality.score_quality("", test_settings)
    assert isinstance(out, QualityOutput)
    assert out.overall_score == 0.0
    assert out.qa_incomplete is True


def test_quality_parsed(test_settings, monkeypatch):
    out_json = _quality_fake_output(
        professionalism=_dim_set(80),
        empathy=_dim_set(70),
        problem_resolution=_dim_set(60),
        compliance=_dim_set(70),
        clarity=_dim_set(60),
    )
    monkeypatch.setattr(quality, "run_json", _fake(out_json))
    out, _ = quality.score_quality("hello...", test_settings)
    # weighted: 0.15*80 + 0.20*70 + 0.30*60 + 0.20*70 + 0.15*60
    assert out.overall_score == round(0.15 * 80 + 0.20 * 70 + 0.30 * 60 + 0.20 * 70 + 0.15 * 60, 1)
    assert out.greeting_ok is True
    assert out.empathy_present is True
    assert out.problem_addressed is True
    assert isinstance(out.issues, list)


def test_quality_dimension_validation(test_settings, monkeypatch):
    # An invalid score (a bool) forces a re-ask, then neutral 50 for that dim.
    bad = _quality_fake_output(professionalism={"score": True, "justification": ""})
    calls = {"n": 0}

    def _run(settings, messages, **kw):
        calls["n"] += 1
        return bad, None

    monkeypatch.setattr(quality, "run_json", _run)
    out, _ = quality.score_quality("hi", test_settings)
    assert calls["n"] == 2  # asked once, re-asked once
    assert out.qa_incomplete is True
    assert "professionalism" in out.incomplete_dimensions
    assert out.dimensions["professionalism"].score == 50.0


# ---- Summarize ----
def test_summarize_empty(test_settings):
    out, _ = summarize.summarize("", test_settings)
    assert isinstance(out, SummaryOutput)
    assert out.summary == ""


def test_summarize_parsed(test_settings, monkeypatch):
    monkeypatch.setattr(
        summarize,
        "run_json",
        _fake(
            {
                "summary": "Customer wanted a refund and was hung up on.",
                "key_points": ["double charge", "refund requested"],
                "resolution": "Refund pending",
            }
        ),
    )
    out, _ = summarize.summarize("long transcript", test_settings)
    assert "refund" in out.summary
    assert "double charge" in out.key_points
    assert out.resolution == "Refund pending"


# ---- Escalate ----
def test_escalate_empty(test_settings):
    out, _ = escalate.decide_escalation("", 80.0, 0.0, test_settings)
    assert isinstance(out, EscalationOutput)
    assert out.escalate is False


def test_escalate_parsed_and_forces_high(test_settings, monkeypatch):
    monkeypatch.setattr(
        escalate,
        "run_json",
        _fake({"escalate": False, "priority": "low", "reason": "ok", "suggested_queue": "standard"}),
    )
    # quality < 40 should force escalation
    out, _ = escalate.decide_escalation("terrible", 30.0, 0.0, test_settings)
    assert out.escalate is True
    assert out.priority in {"high", "critical"}


def test_escalate_negative_sentiment_forces_high(test_settings, monkeypatch):
    monkeypatch.setattr(
        escalate,
        "run_json",
        _fake({"escalate": False, "priority": "low", "reason": "ok", "suggested_queue": "standard"}),
    )
    out, _ = escalate.decide_escalation("terrible", 70.0, -0.8, test_settings)
    assert out.escalate is True


def test_escalate_normal_no_escalation(test_settings, monkeypatch):
    monkeypatch.setattr(
        escalate,
        "run_json",
        _fake({"escalate": False, "priority": "low", "reason": "smooth", "suggested_queue": "standard"}),
    )
    out, _ = escalate.decide_escalation("good call", 85.0, 0.5, test_settings)
    assert out.escalate is False
    assert out.suggested_queue == "standard"
