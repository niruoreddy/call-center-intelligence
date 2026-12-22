"""Sentiment agent — scores caller/agent mood."""

from __future__ import annotations

from agents.models import SentimentOutput
from services.llm import run_json
from utils.config import Settings

SYSTEM = (
    "You are a sentiment-analysis assistant. Given a call transcript, estimate overall sentiment. "
    "Respond with ONLY a JSON object: "
    '{"sentiment": "positive|neutral|negative", "confidence": <0..1>, "overall_score": <-1..1>, "rationale": "<one sentence>"}.'
)


def analyze_sentiment(
    transcript: str, settings: Settings
) -> tuple[SentimentOutput, object]:  # second element: LLMResult | dict | None
    if not transcript.strip():
        return SentimentOutput(
            sentiment="neutral", confidence=0.0, overall_score=0.0, rationale="empty transcript"
        ), {"provider": "skipped"}

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Transcript:\n{transcript[:4000]}"},
    ]
    parsed, result = run_json(settings, messages)
    out = SentimentOutput(
        sentiment=str(parsed.get("sentiment", "neutral")).lower()[:32] or "neutral",
        confidence=float(parsed.get("confidence", 0.0) or 0.0),
        overall_score=float(parsed.get("overall_score", 0.0) or 0.0),
        rationale=str(parsed.get("rationale", ""))[:500],
    )
    return out, result
