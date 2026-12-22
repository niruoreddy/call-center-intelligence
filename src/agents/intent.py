"""Intent agent — classifies the call's intent."""

from __future__ import annotations

from agents.models import IntentOutput
from services.llm import run_json
from utils.config import Settings

SYSTEM = (
    "You are an intent-classification assistant for a call center QA system. "
    "Given a transcript of a customer call, classify the call's primary intent. "
    "Respond with ONLY a JSON object: "
    '{"intent": "<short-intent-slug>", "confidence": <0..1>, "rationale": "<one sentence>", "sub_category": "<optional>"}. '
    "Allowed intents (use the closest): billing, technical_support, account_access, "
    "order_status, complaint, cancellation, product_info, other. Do not add any other text."
)


def classify_intent(
    transcript: str, settings: Settings
) -> tuple[IntentOutput, object]:  # second element: LLMResult | dict | None
    if not transcript.strip():
        return IntentOutput(intent="other", confidence=0.0, rationale="empty transcript"), {
            "provider": "skipped",
            "fallback": None,
        }

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Transcript:\n{transcript[:4000]}"},
    ]
    parsed, result = run_json(settings, messages)
    out = IntentOutput(
        intent=str(parsed.get("intent", "other"))[:64] or "other",
        confidence=float(parsed.get("confidence", 0.0) or 0.0),
        rationale=str(parsed.get("rationale", ""))[:500],
        sub_category=str(parsed.get("sub_category", ""))[:200],
    )
    return out, result
