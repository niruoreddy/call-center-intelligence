"""Quality scorer — rates the call against QA criteria."""

from __future__ import annotations

from agents.models import QualityOutput
from services.llm import run_json
from utils.config import Settings

SYSTEM = (
    "You are a call-quality scoring assistant. Rate the agent on greeting, problem-addressing, "
    "empathy, and closure. Respond with ONLY a JSON object: "
    '{"overall_score": <0..100>, "greeting_ok": <bool>, "problem_addressed": <bool>, '
    '"empathy_present": <bool>, "closure_present": <bool>, "issues": ["..."], "rationale": "<one sentence>"}.'
)


def score_quality(transcript: str, settings: Settings) -> tuple[QualityOutput, dict]:
    if not transcript.strip():
        return QualityOutput(overall_score=0.0, rationale="empty transcript"), {"provider": "skipped"}

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Transcript:\n{transcript[:4000]}"},
    ]
    parsed, _ = run_json(settings, messages)
    issues = parsed.get("issues", [])
    if not isinstance(issues, list):
        issues = [str(issues)]

    def _b(v):
        if isinstance(v, bool):
            return v
        return str(v).lower() in {"true", "yes", "1", "ok"}

    out = QualityOutput(
        overall_score=float(parsed.get("overall_score", 0.0) or 0.0),
        greeting_ok=_b(parsed.get("greeting_ok", False)),
        problem_addressed=_b(parsed.get("problem_addressed", False)),
        empathy_present=_b(parsed.get("empathy_present", False)),
        closure_present=_b(parsed.get("closure_present", False)),
        issues=[str(i)[:200] for i in issues][:10],
        rationale=str(parsed.get("rationale", ""))[:500],
    )
    return out, {"provider": "llm"}
