"""Escalation agent — decides whether a call should be escalated."""

from __future__ import annotations

from agents.models import EscalationOutput
from services.llm import run_json
from utils.config import Settings

SYSTEM = (
    "You are an escalation-triage assistant. Given a transcript plus a quality score, "
    "decide whether the call should be escalated to a supervisor. Respond with ONLY a JSON object: "
    '{"escalate": <bool>, "priority": "low|medium|high|critical", "reason": "<one sentence>", "suggested_queue": "standard|supervisor|critical"}.'
)


def decide_escalation(
    transcript: str,
    quality_score: float,
    sentiment_score: float,
    settings: Settings,
) -> tuple[EscalationOutput, object]:  # second element: LLMResult | dict | None
    if not transcript.strip():
        return EscalationOutput(
            escalate=False, priority="low", reason="no transcript", suggested_queue="standard"
        ), {"provider": "skipped"}

    messages = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": (
                f"Quality score: {quality_score:.1f}/100\n"
                f"Sentiment score: {sentiment_score:.2f}\n"
                f"Transcript:\n{transcript[:4000]}"
            ),
        },
    ]
    parsed, result = run_json(settings, messages)

    def _b(v):
        if isinstance(v, bool):
            return v
        return str(v).lower() in {"true", "yes", "1", "y"}

    out = EscalationOutput(
        escalate=_b(parsed.get("escalate", False)),
        priority=str(parsed.get("priority", "low")).lower()[:16] or "low",
        reason=str(parsed.get("reason", ""))[:500],
        suggested_queue=str(parsed.get("suggested_queue", "standard")).lower()[:32] or "standard",
    )
    # Safety net: a very low quality or highly negative sentiment forces escalation.
    if quality_score < 40 or sentiment_score < -0.6:
        out.escalate = True
        if out.priority in {"low", "medium"}:
            out.priority = "high"
        if not out.reason:
            out.reason = "low quality or strongly negative sentiment"
    return out, result
