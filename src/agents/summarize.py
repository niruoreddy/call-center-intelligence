"""Summarize agent — produces call summary + key points + resolution."""

from __future__ import annotations

from agents.models import SummaryOutput
from services.llm import run_json
from utils.config import Settings

SYSTEM = (
    "You are a call-summarization assistant. Given a transcript, produce a crisp summary, "
    "3-6 key points, and the resolution outcome. Respond with ONLY a JSON object: "
    '{"summary": "<2-4 sentences>", "key_points": ["...", ...], "resolution": "<one sentence>"}.'
)


def summarize(
    transcript: str, settings: Settings
) -> tuple[SummaryOutput, object]:  # second element: LLMResult | dict | None
    if not transcript.strip():
        return SummaryOutput(summary="", key_points=[], resolution=""), {"provider": "skipped"}

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Transcript:\n{transcript[:5000]}"},
    ]
    parsed, result = run_json(settings, messages)
    key_points = parsed.get("key_points", [])
    if not isinstance(key_points, list):
        key_points = [str(key_points)]
    out = SummaryOutput(
        summary=str(parsed.get("summary", ""))[:1500],
        key_points=[str(p)[:300] for p in key_points][:8],
        resolution=str(parsed.get("resolution", ""))[:500],
    )
    return out, result
