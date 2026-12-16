"""Unit tests for agents/intent.py and agents/sentiment.py (mocked LLM)."""

from agents import intent, sentiment
from agents.models import IntentOutput, SentimentOutput


def _fake(out):
    def _run(settings, messages, **kw):
        return out, None

    return _run


def test_intent_empty_transcript(test_settings):
    out, _ = intent.classify_intent("", test_settings)
    assert isinstance(out, IntentOutput)
    assert out.intent == "other"
    assert out.confidence == 0.0


def test_intent_parsed(test_settings, monkeypatch):
    monkeypatch.setattr(
        intent,
        "run_json",
        _fake(
            {"intent": "billing", "confidence": 0.9, "rationale": "billing mention", "sub_category": "charge"}
        ),
    )
    out, _ = intent.classify_intent("I was charged twice", test_settings)
    assert out.intent == "billing"
    assert out.confidence == 0.9
    assert out.sub_category == "charge"


def test_intent_defaults_on_garbage(test_settings, monkeypatch):
    monkeypatch.setattr(intent, "run_json", _fake({"foo": "bar"}))
    out, _ = intent.classify_intent("hi", test_settings)
    assert out.intent == "other"


def test_sentiment_empty(test_settings):
    out, _ = sentiment.analyze_sentiment("", test_settings)
    assert isinstance(out, SentimentOutput)
    assert out.sentiment == "neutral"


def test_sentiment_parsed(test_settings, monkeypatch):
    monkeypatch.setattr(
        sentiment,
        "run_json",
        _fake({"sentiment": "negative", "confidence": 0.8, "overall_score": -0.7, "rationale": "frustrated"}),
    )
    out, _ = sentiment.analyze_sentiment("I am very frustrated", test_settings)
    assert out.sentiment == "negative"
    assert out.overall_score == -0.7


def test_sentiment_defaults_on_garbage(test_settings, monkeypatch):
    monkeypatch.setattr(sentiment, "run_json", _fake({}))
    out, _ = sentiment.analyze_sentiment("ok", test_settings)
    assert out.sentiment == "neutral"
    assert out.overall_score == 0.0
