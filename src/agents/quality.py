"""Quality scorer — five weighted dimensions, clamped and recomputed in code.

The model rates each dimension 0-100 (with a justification citing at least one
[mm:ss] timestamp) and flags compliance issues. The overall score is *never*
trusted from the model: it is computed here as
``sum(DIMENSION_WEIGHTS[d] * score[d])`` over the clamped dimension scores.
"""

from __future__ import annotations

from agents.dimensions import (
    DIMENSION_WEIGHTS,
    clamp_score,
    compute_overall,
    dimension_timestamps,
    has_time_marker,
)
from agents.models import (
    CLOSURE_THRESHOLD,
    EMPATHY_THRESHOLD,
    GREETING_THRESHOLD,
    PROBLEM_ADDRESSED_THRESHOLD,
    ComplianceFlag,
    DimensionScore,
    QualityOutput,
)
from services.llm import run_json
from utils.config import Settings

SYSTEM = (
    "You are a call-quality scoring assistant for a call center. Rate the call on FIVE "
    "dimensions, 0-100 each, using ONLY the transcript and summary provided (redacted text). "
    "For every dimension you MUST give a score 0-100 and a justification that cites at least "
    "one [mm:ss] timestamp from the transcript. You MUST NOT return an overall score or any "
    "weighted total — the overall score is computed in code. Respond with ONLY a JSON object: "
    '{"dimensions": {"professionalism": {"score": <0..100>, "justification": "<cites [mm:ss]>"}, '
    '"empathy": {...}, "problem_resolution": {...}, "compliance": {...}, "clarity": {...}}, '
    '"compliance_flags": [{"flag": "<what>", "severity": "minor|major|critical", "timestamp": "[mm:ss]"}], '
    '"rationale": "<one sentence>"}. Do not add any text outside the JSON.'
)

DIMENSION_DESCRIPTIONS = {
    "professionalism": "greeting, manner and professionalism of the agent",
    "empathy": "empathy, listening and acknowledgment of the customer's feelings",
    "problem_resolution": "understanding and resolution of the customer's problem",
    "compliance": "adherence to scripts, policies and legal compliance",
    "clarity": "clarity of communication, both agent and customer",
}

SEGMENT_LIMIT = 4000


def _fmt_mmss(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


def format_timed_transcript(transcript: str, segments: list | None) -> str:
    """Render the transcript with a [mm:ss] marker on every segment.

    Segments come from the transcription agent (already redacted). If no
    segments are available, the plain transcript is returned so the prompt is
    still valid.
    """
    if not segments:
        return transcript
    lines = []
    for seg in segments:
        text = (seg.get("text") if isinstance(seg, dict) else getattr(seg, "text", "") or "").strip()
        start = seg.get("start", 0.0) if isinstance(seg, dict) else getattr(seg, "start", 0.0)
        try:
            start = float(start or 0.0)
        except (TypeError, ValueError):
            start = 0.0
        speaker = (seg.get("speaker", "") if isinstance(seg, dict) else getattr(seg, "speaker", "")) or ""
        speaker = str(speaker).strip()
        if text:
            if speaker:
                lines.append(f"[{_fmt_mmss(start)}] {speaker}: {text}")
            else:
                lines.append(f"[{_fmt_mmss(start)}] {text}")
    timed = "\n".join(lines)
    return timed or transcript


def build_qa_prompt(transcript: str, segments: list | None, summary: str = "") -> str:
    """Build the user-facing QA prompt (redacted text only)."""
    timed = format_timed_transcript(transcript, segments)
    weights_lines = "\n".join(
        f"- {name} ({DIMENSION_WEIGHTS[name]:.0%}): {DIMENSION_DESCRIPTIONS[name]}"
        for name in DIMENSION_WEIGHTS
    )
    parts = [
        "TRANSCRIPT (redacted text, with [mm:ss] markers on every segment):",
        timed[:SEGMENT_LIMIT],
    ]
    if summary and summary.strip():
        parts += ["", "CALL SUMMARY:", summary.strip()[:1500]]
    parts += [
        "",
        "Grade this call on the five dimensions below. For EVERY dimension give:",
        "- score: a number 0-100",
        "- justification: 1-2 sentences that cite at least one [mm:ss] timestamp",
        "Also list any compliance flags (minor|major|critical) with a [mm:ss] timestamp.",
        "Do NOT compute or return an overall score — it is computed in code.",
        "",
        "Dimensions and weights:",
        weights_lines,
    ]
    return "\n".join(parts)


def _parse_dimensions(parsed: dict) -> dict:
    """Extract {dimension: {score, justification}} from a parsed model response."""
    out = {}
    if isinstance(parsed, dict):
        dims = parsed.get("dimensions")
        if isinstance(dims, dict):
            for name, entry in dims.items():
                n = str(name).strip().lower()
                if isinstance(entry, dict):
                    out[n] = {
                        "score": entry.get("score"),
                        "justification": str(entry.get("justification", "") or ""),
                    }
                else:
                    out[n] = {"score": entry, "justification": ""}
    return out


def _parse_flags(parsed: dict) -> list[ComplianceFlag]:
    flags = []
    if isinstance(parsed, dict):
        raw_flags = parsed.get("compliance_flags") or parsed.get("flags") or []
        if isinstance(raw_flags, list):
            for raw in raw_flags:
                if isinstance(raw, dict):
                    flags.append(
                        ComplianceFlag(
                            flag=str(raw.get("flag", "") or "").strip()[:200],
                            severity=str(raw.get("severity", "minor") or "minor").lower()[:16],
                            timestamp=str(raw.get("timestamp", "") or "")[:16],
                        )
                    )
                elif isinstance(raw, str) and raw.strip():
                    flags.append(ComplianceFlag(flag=raw.strip()[:200]))
    out = []
    for f in flags[:20]:
        if f.severity not in {"minor", "major", "critical"}:
            f.severity = "minor"
        if f.flag:
            out.append(f)
    return out


def _valid_dimension(entry: dict | None) -> bool:
    if not entry:
        return False
    try:
        clamp_score(entry.get("score"))
    except ValueError:
        return False
    return has_time_marker(entry.get("justification", ""))


def derive_legacy_booleans(dimensions: dict) -> dict:
    """Derive the legacy booleans from the five dimension scores (documented thresholds).

    Mapping (each dimension >= its threshold means the behavior was demonstrated):
      greeting_ok      <- professionalism   >= 60.0
      problem_addressed<- problem_resolution >= 60.0
      empathy_present  <- empathy            >= 60.0
      closure_present  <- clarity            >= 60.0
    """

    def _score(name: str) -> float:
        d = dimensions.get(name)
        if d is None:
            return 0.0
        if hasattr(d, "score"):
            try:
                return clamp_score(d.score)
            except ValueError:
                return 0.0
        try:
            return clamp_score(d.get("score"))
        except ValueError:
            return 0.0

    return {
        "greeting_ok": _score("professionalism") >= GREETING_THRESHOLD,
        "problem_addressed": _score("problem_resolution") >= PROBLEM_ADDRESSED_THRESHOLD,
        "empathy_present": _score("empathy") >= EMPATHY_THRESHOLD,
        "closure_present": _score("clarity") >= CLOSURE_THRESHOLD,
    }


def score_quality(
    transcript: str,
    settings: Settings,
    summary: str = "",
    segments: list | None = None,
) -> tuple[QualityOutput, object]:  # second element: LLMResult | dict | None
    transcript = (transcript or "").strip()
    if not transcript:
        return QualityOutput(
            overall_score=0.0,
            rationale="empty transcript",
            qa_incomplete=True,
            incomplete_dimensions=list(DIMENSION_WEIGHTS),
        ), {"provider": "skipped"}

    prompt = build_qa_prompt(transcript, segments, summary)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": prompt},
    ]

    # --- first ask ----------------------------------------------------------
    result = None
    try:
        parsed, result = run_json(settings, messages)
    except Exception:
        parsed = {}

    # The overall_score key is ignored — it is stored for audit only.
    llm_reported_total = parsed.get("overall_score") if isinstance(parsed, dict) else None
    try:
        llm_reported_total = float(llm_reported_total) if llm_reported_total is not None else None
    except (TypeError, ValueError):
        llm_reported_total = None

    raw_dimensions = _parse_dimensions(parsed)
    flags = _parse_flags(parsed)

    bad = [d for d in DIMENSION_WEIGHTS if not _valid_dimension(raw_dimensions.get(d))]

    # --- one re-ask ----------------------------------------------------------
    if bad:
        reask_prompt = (
            "Your previous response was invalid for these dimensions: "
            + ", ".join(bad)
            + ". For EACH dimension give a numeric score 0-100 and a justification that "
            + "cites at least one [mm:ss] timestamp from the transcript. Respond with ONLY "
            + "the JSON object, no extra text."
        )
        reask_messages = list(messages) + [{"role": "user", "content": reask_prompt}]
        try:
            parsed2, result2 = run_json(settings, reask_messages)
            if isinstance(parsed2, dict):
                re_dims = _parse_dimensions(parsed2)
                for d in bad:
                    if _valid_dimension(re_dims.get(d)):
                        raw_dimensions[d] = re_dims[d]
                if not _parse_flags(parsed2) and not flags:
                    pass  # keep original flags; re-ask doesn't need to re-supply them
                if isinstance(parsed2.get("compliance_flags"), list) and not flags:
                    flags = _parse_flags(parsed2)
        except Exception:
            pass
        else:
            # Merge the re-ask trace into a synthetic LLMResult so the workflow can
            # record every attempt (failed + succeeded) for this node.
            if result2 is not None and result2 is not result:
                from services.llm import LLMResult

                attempts = list(getattr(result, "attempts", []) or []) + list(
                    getattr(result2, "attempts", []) or []
                )
                result = LLMResult(
                    text=result2.text,
                    provider=result2.provider,
                    model=result2.model,
                    attempts=attempts,
                    latency_ms=int(getattr(result, "latency_ms", 0) or 0)
                    + int(getattr(result2, "latency_ms", 0) or 0),
                )

    # --- finalize -----------------------------------------------------------
    incomplete: list[str] = []
    dimensions: dict[str, DimensionScore] = {}
    for name in DIMENSION_WEIGHTS:
        entry = raw_dimensions.get(name)
        if _valid_dimension(entry):
            score = clamp_score(entry["score"])
            justification = str(entry.get("justification", ""))[:1000]
        else:
            incomplete.append(name)
            score = 50.0
            justification = "Dimension invalid after re-ask; neutral 50 assigned. (QA-INCOMPLETE)"
        dimensions[name] = DimensionScore(
            score=score, justification=justification, timestamps=dimension_timestamps(justification)
        )

    scores = {name: dimensions[name].score for name in DIMENSION_WEIGHTS}
    overall = compute_overall(scores)

    legacy = derive_legacy_booleans(dimensions)

    issues = [f"{f.severity}: {f.flag}" for f in flags][:10]
    incomplete_note = ""
    if incomplete:
        incomplete_note = (
            f"QA incomplete for dimension(s) {', '.join(incomplete)} (invalid or missing after one re-ask; "
            "neutral 50 used)."
        )

    if isinstance(parsed, dict):
        rationale = str(parsed.get("rationale", "") or "")[:500]
        if not rationale:
            rationale = ""
    else:
        rationale = ""
    if incomplete_note:
        rationale = (rationale + " " + incomplete_note).strip()

    issues_out = list(issues)
    if incomplete:
        issues_out = [f"qa_incomplete: {d}" for d in incomplete] + issues_out

    out = QualityOutput(
        dimensions=dimensions,
        compliance_flags=flags,
        greeting_ok=legacy["greeting_ok"],
        problem_addressed=legacy["problem_addressed"],
        empathy_present=legacy["empathy_present"],
        closure_present=legacy["closure_present"],
        issues=issues_out[:10],
        rationale=rationale,
        overall_score=overall,
        llm_reported_total=llm_reported_total,
        qa_incomplete=bool(incomplete),
        incomplete_dimensions=incomplete,
        weights=dict(DIMENSION_WEIGHTS),
        prompt_transcript=transcript[:SEGMENT_LIMIT],
    )
    return out, result if result is not None else {
        "provider": "skipped",
        "llm_reported_total": llm_reported_total,
    }
