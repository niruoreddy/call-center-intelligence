"""HTML renderers for a call (pipeline result or DB row) — shared by every tab."""

from __future__ import annotations

from agents.dimensions import DIMENSION_WEIGHTS
from ui.components import (
    card,
    esc,
    guard_pill,
    kpi_row,
    kpi_tile,
    pill,
    priority_pill,
    quality_bar,
    quality_tone,
    sentiment_pill,
    sentiment_tone,
    short_id,
    status_pill,
)
from workflow.escalation import SENSITIVE_REASON_PREFIX

BANNER = {
    "processed": ("ok", "✅", "Call processed"),
    "pending_review": ("warn", "👁", "Escalated — waiting for supervisor review"),
    "blocked": ("bad", "⛔", "Blocked by the security guard"),
    "failed": ("bad", "❌", "Processing failed"),
    "no_speech": ("info", "🔇", "No speech detected in this audio"),
}


def banner(status: str, call_id: str = "", extra: str = "") -> str:
    tone, icon, text = BANNER.get(status, ("info", "ℹ️", str(status or "Result").replace("_", " ").title()))
    ident = f" {short_id(call_id)}" if call_id else ""
    sub = f"<span class='cc-banner-s'>{extra}</span>" if extra else ""
    return f"<div class='cc-banner cc-{tone}'><span class='cc-banner-i'>{icon}</span><span>{esc(text)}{ident}</span>{sub}</div>"


def kpis(r: dict) -> str:
    sent = float(r.get("sentiment_score") or 0.0)
    s_tone, _ = sentiment_tone(sent)
    q = float(r.get("quality_score") or 0.0)
    esc_on = bool(r.get("escalate"))
    prio = (r.get("escalation_priority") or "low").lower()
    return kpi_row(
        [
            kpi_tile(
                "Intent",
                pill(str(r.get("intent") or "—").replace("_", " "), "info"),
                "info",
                f"confidence {float(r.get('intent_confidence') or 0):.0%}",
                "🎯",
            ),
            kpi_tile(
                "Sentiment",
                sentiment_pill(sent),
                s_tone if s_tone != "muted" else "muted",
                str(r.get("sentiment") or ""),
                "💬",
            ),
            kpi_tile("Quality", f"{q:.0f}<span class='cc-kpi-sub'> / 100</span>", quality_tone(q), "", "⭐")
            + "",
            kpi_tile(
                "Escalation",
                (
                    pill(prio.upper(), "bad" if prio in {"high", "critical"} else "warn", "⬆")
                    if esc_on
                    else pill("None", "ok", "✓")
                ),
                ("bad" if prio in {"high", "critical"} else "warn") if esc_on else "ok",
                str(r.get("escalation_queue") or "") if esc_on else "no action needed",
                "⬆",
            ),
            kpi_tile(
                "Guard",
                guard_pill(r.get("guard_severity", "none"), bool(r.get("guard_blocked"))),
                "bad" if r.get("guard_blocked") else "ok",
                "",
                "🛡",
            ),
            kpi_tile(
                "Call",
                f"{float(r.get('duration_seconds') or 0):.0f}s",
                "muted",
                str(r.get("language") or "—").upper(),
                "🎧",
            ),
        ]
    )


def _speaker_class(name: str) -> str:
    n = (name or "").lower()
    if n.startswith(("agent", "rep", "support")):
        return "agent"
    if n.startswith(("cust", "caller", "client")):
        return "cust"
    return "other"


def _mmss(seconds) -> str:
    s = max(0, int(float(seconds or 0)))
    return f"{s // 60:02d}:{s % 60:02d}"


def transcript(r: dict) -> str:
    segs = r.get("segments") or []
    text = (r.get("transcript") or "").strip()
    if segs:
        bubbles = []
        for i, sg in enumerate(segs):
            who = sg.get("speaker") or ("Agent" if i % 2 == 0 else "Customer")
            cls = _speaker_class(who)
            bubbles.append(
                f"<div class='cc-bub {cls}'><small>{esc(who)} · {_mmss(sg.get('start'))}</small>{esc(sg.get('text', ''))}</div>"
            )
        return f"<div class='cc-chat'>{''.join(bubbles)}</div>"
    if text:
        return f"<div class='cc-chat'><div class='cc-bub other'>{esc(text)}</div></div>"
    return "<div class='cc-muted'>No transcript.</div>"


def overview(r: dict) -> str:
    summary = (r.get("summary") or "").strip() or "No summary."
    resolution = (r.get("resolution") or "").strip()
    points = r.get("key_points") or []
    pts = "".join(f"<li>{esc(p)}</li>" for p in points) or "<li class='cc-muted'>No key points.</li>"
    res = f"<div style='margin-top:8px'><b>Resolution:</b> {esc(resolution)}</div>" if resolution else ""
    reason = (r.get("escalation_reason") or "").strip()
    why = (
        f"<div style='margin-top:8px'><b>Why escalated:</b> {esc(reason)}</div>"
        if r.get("escalate") and reason
        else ""
    )
    return card("Summary", f"<div>{esc(summary)}</div>{res}{why}", "📝") + card(
        "Key points", f"<ul style='margin:0 0 0 18px;padding:0'>{pts}</ul>", "📌"
    )


def qa(r: dict) -> str:
    qd = r.get("qa_dimensions") or {}
    dims = qd.get("dimensions", {}) or {}
    flags = qd.get("flags", []) or []
    overall = qd.get("overall_score", r.get("quality_score", 0.0))
    if not dims:
        return card(
            "Quality breakdown",
            f"<div class='cc-muted'>Overall <b>{float(overall or 0):.1f}/100</b> — no per-dimension detail recorded.</div>",
            "⭐",
        )
    rows = []
    for name, dim in dims.items():
        weight = (qd.get("weights") or {}).get(name, DIMENSION_WEIGHTS.get(name, 0.0))
        warn = "" if dim.get("valid", True) else " " + pill("invalid → neutral", "warn")
        just = dim.get("justification", "")
        ts = dim.get("timestamps") or []
        stamp = f" · {esc(', '.join(ts))}" if ts else ""
        rows.append(
            f"<div class='cc-dim'><div class='cc-dim-n'>{esc(name.replace('_', ' ').title())}{warn}</div>"
            f"{quality_bar(dim.get('score', 0.0))}<div class='cc-dim-w'>weight {float(weight):.0%}</div>"
            + (f"<div class='cc-dim-j'>{esc(just)}{stamp}</div>" if just else "")
            + "</div>"
        )
    incomplete = (
        card("", pill("QA incomplete — a dimension was missing; neutral 50 used", "warn", "⚠"))
        if r.get("qa_incomplete")
        else ""
    )
    flag_html = "".join(
        f"<div style='margin:4px 0'>{pill((f.get('severity') or 'minor').upper(), 'bad' if (f.get('severity') or '') in {'critical', 'major'} else 'warn')}"
        f" {esc(f.get('flag', '?'))} <span class='cc-muted'>{esc(f.get('timestamp', ''))}</span></div>"
        for f in flags
    ) or pill("No compliance flags", "ok", "✓")
    return (
        incomplete
        + card(f"Quality breakdown — overall {float(overall or 0):.1f}/100", "".join(rows), "⭐")
        + card("Compliance flags", flag_html, "⚖️")
    )


def _held_categories(r: dict) -> list[str]:
    """The sensitive-data kinds that held this call, read from its review reason."""
    for part in str(r.get("review_reason") or "").split(";"):
        part = part.strip()
        if part.startswith(SENSITIVE_REASON_PREFIX):
            return [c.strip() for c in part[len(SENSITIVE_REASON_PREFIX) :].split(",") if c.strip()]
    return []


def masking(r: dict) -> str:
    """What was masked in this call — kinds and counts, never the original values."""
    masked = r.get("guard_masked") or {}
    sensitive = list(r.get("guard_sensitive") or [])
    held = set(_held_categories(r))
    detected_only = [c for c in sensitive if c not in masked]
    if r.get("guard_blocked"):
        body = "<span class='cc-muted'>The call was blocked before it was analysed, so nothing was sent to a model.</span>"
        return card("What was masked", body, "🔒")
    if not masked and not detected_only:
        body = "<span class='cc-muted'>Nothing sensitive was found in this call.</span>"
        return card("What was masked", body, "🔒")

    def label(name: str) -> str:
        return name.replace("_", " ")

    chips = [
        pill(
            f"{label(name)} ×{count}",
            "warn" if name in held else "info",
            "🔒",
            "masked — this kind holds the call for review"
            if name in held
            else "masked — the call carries on",
        )
        for name, count in masked.items()
    ] + [
        pill(
            f"{label(name)} (detected, not masked)",
            "warn" if name in held else "info",
            "🔎",
            "found, but it cannot be masked without destroying the call",
        )
        for name in detected_only
    ]
    if held:
        ticket = f" Ticket {esc(r['ticket_ref'])}." if r.get("ticket_ref") else ""
        verdict = f"{pill('Held for review', 'warn', '👁')} because of <b>{esc(', '.join(label(c) for c in sorted(held)))}</b>.{ticket}"
    else:
        verdict = (
            f"{pill('Not held', 'ok', '✅')} none of these kinds is set to hold a call "
            "(<code>PII_REVIEW_CATEGORIES</code>)."
        )
    body = (
        f"<div style='display:flex;gap:6px;flex-wrap:wrap'>{''.join(chips)}</div>"
        f"<div style='margin-top:8px'>{verdict}</div>"
        "<div class='cc-muted' style='margin-top:6px'>Only the placeholder is stored and sent to the model; "
        "the original value is not kept.</div>"
    )
    return card("What was masked", body, "🔒")


def guard(r: dict) -> str:
    reasons = r.get("guard_reasons") or []
    body = (
        f"<div>{guard_pill(r.get('guard_severity', 'none'), bool(r.get('guard_blocked')))} "
        + (esc("; ".join(reasons)) if reasons else "<span class='cc-muted'>no adversarial findings</span>")
        + "</div>"
    )
    if r.get("redacted_text"):
        body += f"<div style='margin-top:8px'><b>Redacted text sent onward:</b><br>{esc(r['redacted_text'])}</div>"
    chain = r.get("chain_used") or []
    attempts = r.get("chain_attempts") or []
    chain_html = (
        " → ".join(pill(c, "info") for c in chain)
        if chain
        else "<span class='cc-muted'>no LLM call was made</span>"
    )
    fails = [a for a in attempts if isinstance(a, dict) and not a.get("ok", True)]
    fail_html = (
        "<div style='margin-top:8px'><b>Fallbacks used:</b> "
        + ", ".join(esc(f"{a.get('provider', '?')} ({a.get('error', 'failed')})"[:90]) for a in fails[:4])
        + "</div>"
        if fails
        else ""
    )
    err = (
        f"<div style='margin-top:8px'>{pill('LLM error', 'warn')} {esc(r.get('llm_error'))}</div>"
        if r.get("llm_error")
        else ""
    )
    return (
        card("Security guard", body, "🛡")
        + masking(r)
        + card("LLM provider chain", f"<div>{chain_html}</div>{fail_html}{err}", "🔗")
    )


def call_detail(r: dict) -> str:
    """One full call as a stack of cards (used by the Transcript and Quality tabs)."""
    head = (
        f"<div class='cc-card'><div style='display:flex;gap:8px;flex-wrap:wrap;align-items:center'>"
        f"{short_id(r.get('id') or r.get('call_id', ''))} {status_pill(r.get('status', ''))} "
        f"{sentiment_pill(r.get('sentiment_score', 0))} {priority_pill(r.get('escalation_priority', 'low'), bool(r.get('escalate')))}"
        f"<span style='flex:1'></span><div style='min-width:160px'>{quality_bar(r.get('quality_score', 0))}</div></div></div>"
    )
    return head
