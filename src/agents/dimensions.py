"""QA scoring primitives: five weighted dimensions, clamped and recomputed in code.

The model rates each dimension 0-100 with a justification that cites at least
one [mm:ss] timestamp. The overall score is *never* trusted from the model —
it is recomputed here from DIMENSION_WEIGHTS.
"""

from __future__ import annotations

import re

DIMENSION_WEIGHTS = {
    "professionalism": 0.15,
    "empathy": 0.20,
    "problem_resolution": 0.30,
    "compliance": 0.20,
    "clarity": 0.15,
}

# Reject a broken weight table at import time.
assert abs(sum(DIMENSION_WEIGHTS.values()) - 1.0) < 1e-6, "DIMENSION_WEIGHTS must sum to 1.0"

DIMENSIONS = tuple(DIMENSION_WEIGHTS)
NEUTRAL_SCORE = 50.0  # used when a dimension is missing/invalid after the one re-ask
TIME_MARKER = re.compile(r"\[(\d{1,2}):(\d{2})\]")


def assert_weights_sum_to_one() -> bool:
    return abs(sum(DIMENSION_WEIGHTS.values()) - 1.0) < 1e-6


def clamp_score(value) -> float:
    """Coerce to float and clamp into [0, 100]. Raises ValueError on non-numeric input."""
    if isinstance(value, bool):
        # A bool is not a score in this system — reject it.
        raise ValueError(f"invalid score {value!r}")
    try:
        n = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid score {value!r}") from exc
    return max(0.0, min(100.0, n))


def dimension_timestamps(justification: str) -> list[str]:
    """List of unique [mm:ss] markers cited in a justification."""
    found = TIME_MARKER.findall(justification or "")
    return sorted({f"[{m}:{s}]" for m, s in found})


def has_time_marker(justification: str) -> bool:
    """A justification must cite at least one [mm:ss] timestamp."""
    return bool(TIME_MARKER.search(justification or ""))


def compute_overall(scores: dict[str, float]) -> float:
    """Weighted overall computed in code. Missing/invalid dimensions -> neutral 50."""
    total = 0.0
    for d, w in DIMENSION_WEIGHTS.items():
        raw = scores.get(d)
        try:
            s = clamp_score(raw)
        except ValueError:
            s = NEUTRAL_SCORE
        total += w * s
    return round(total, 1)


def to_qa_dimensions(
    scores: dict[str, float],
    justifications: dict[str, str],
    flags: list[dict],
    llm_reported_total: float | None = None,
    incomplete_dims: list[str] | None = None,
) -> dict:
    """Assemble the QA-dimensions payload persisted on the call."""
    dimensions: dict[str, dict] = {}
    for d, w in DIMENSION_WEIGHTS.items():
        raw = scores.get(d)
        valid = True
        try:
            s = clamp_score(raw)
        except ValueError:
            s = NEUTRAL_SCORE
            valid = False
        just = str(justifications.get(d, "") or "")[:1000]
        dimensions[d] = {
            "score": s,
            "weight": w,
            "justification": just,
            "timestamps": dimension_timestamps(just),
            "valid": valid,
        }
    return {
        "dimensions": dimensions,
        "weights": dict(DIMENSION_WEIGHTS),
        "overall_score": compute_overall(scores),
        "flags": flags or [],
        "llm_reported_total": llm_reported_total,
        "incomplete_dimensions": incomplete_dims or [],
    }
