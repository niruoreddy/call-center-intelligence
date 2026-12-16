"""Unit tests for agents/quality.py, agents/summarize.py, agents/escalate.py."""

from agents import escalate, quality, summarize
from agents.models import EscalationOutput, QualityOutput, SummaryOutput


def _fake(out):
    def _run(settings, messages, **kw):
        return out, None

    return _run


# ---- Quality ----
def test_quality_empty(test_settings):
    out, _ = quality.score_quality("", test_settings)
    assert isinstance(out, QualityOutput)
    assert out.overall_score == 0.0


def test_quality_parsed(test_settings, monkeypatch):
    monkeypatch.setattr(
        quality,
        "run_json",
        _fake(
            {
                "overall_score": 72.5,
                "greeting_ok": True,
                "problem_addressed": False,
                "empathy_present": True,
                "closure_present": False,
                "issues": ["no closure"],
                "rationale": "decent",
            }
        ),
    )
    out, _ = quality.score_quality("hello...", test_settings)
    assert out.overall_score == 72.5
    assert out.greeting_ok is True
    assert out.problem_addressed is False
    assert out.issues == ["no closure"]


def test_quality_bool_coercion(test_settings, monkeypatch):
    monkeypatch.setattr(
        quality,
        "run_json",
        _fake(
            {
                "overall_score": 60,
                "greeting_ok": "yes",
                "problem_addressed": "no",
                "empathy_present": 1,
                "closure_present": "true",
                "issues": "stuck",
                "rationale": "",
            }
        ),
    )
    out, _ = quality.score_quality("hi", test_settings)
    assert out.greeting_ok is True
    assert out.problem_addressed is False
    assert out.empathy_present is True
    assert isinstance(out.issues, list)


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
