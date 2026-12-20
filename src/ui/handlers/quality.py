"""Handlers for the Quality tab (aggregate stats + per-call dimensions)."""

from agents.dimensions import DIMENSION_WEIGHTS
from services.db import aggregate_stats, get_call, list_calls
from ui.handlers.shared import settings


def handle_stats():
    s = aggregate_stats(settings)
    hint = "*No calls yet.*" if s["total_calls"] == 0 else ""
    return (
        f"**Total calls:** {s['total_calls']}\n"
        f"**Avg quality:** {s['avg_quality']:.1f}/100\n"
        f"**Avg sentiment:** {s['avg_sentiment']:+.2f}\n"
        f"**Escalations:** {s['escalations']}  (high-risk: {s['high_risk']})\n"
        f"**Blocked by guard:** {s['blocked']}\n" + ("\n" + hint if hint else "")
    )


def handle_quality_dimensions(call_id):
    """Render the five QA dimensions, weights and justifications for a call."""
    if not call_id:
        calls = list_calls(settings, limit=1)
        if not calls:
            return "*No calls yet — run an analysis first.*"
        call_id = calls[0]["id"]
    call = get_call(settings, call_id)
    if not call:
        return f"*Call not found: `{call_id}`*"
    dims = (call.get("qa_dimensions") or {}).get("dimensions", {})
    flags = (call.get("qa_dimensions") or {}).get("flags", []) or []
    overall = (call.get("qa_dimensions") or {}).get("overall_score", call.get("quality_score", 0.0))
    if not dims:
        return (
            f"**{call_id[:8]}** — overall **{overall:.1f}/100** (no dimension details recorded; "
            "score was computed in code from five weighted dimensions)."
        )
    lines = [f"**{call_id[:8]}** — QA overall **{overall:.1f}/100**"]
    if call.get("qa_incomplete"):
        lines.append("⚠️ *QA incomplete — a dimension was missing/invalid after one re-ask; neutral 50 used.*")
    for name, dim in dims.items():
        weight = (
            (call.get("qa_dimensions") or {}).get("weights", {}).get(name, DIMENSION_WEIGHTS.get(name, 0.0))
        )
        valid = "✅" if dim.get("valid", True) else "⚠️"
        ts = dim.get("timestamps") or []
        ts_label = f" · {', '.join(ts)}" if ts else ""
        lines.append(
            f"{valid} **{name.replace('_', ' ').title()}** — {dim.get('score', 0.0):.1f}/100 "
            f"(w={weight:.0%}{ts_label})"
        )
        just = dim.get("justification", "")
        if just:
            lines.append(f"   > {just}")
    if flags:
        lines.append("**Compliance flags:**")
        for f in flags:
            sev = (f.get("severity") or "minor").upper()
            lines.append(f"- [{sev}] {f.get('flag', '?')} {f.get('timestamp', '')}")
    else:
        lines.append("*No compliance flags.*")
    return "\n".join(lines)
