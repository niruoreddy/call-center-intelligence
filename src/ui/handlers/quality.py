"""Handlers for the Quality tab (aggregate stats, call health board, per-call dimensions)."""

from services.db import aggregate_stats, get_call, list_calls
from ui import render
from ui.components import (
    HEALTH_STYLE,
    card,
    empty_state,
    esc,
    health,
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
    table,
)
from ui.handlers.shared import fmt_time, settings

BOARD_FILTERS = ["All", "Needs attention", "Watch", "Healthy"]
_BOARD_KEY = {"Needs attention": "attention", "Watch": "watch", "Healthy": "good"}


def handle_stats():
    s = aggregate_stats(settings)
    if s["total_calls"] == 0:
        return empty_state("No calls yet", "Run an analysis and the dashboard fills in.", "📊")
    calls = list_calls(settings, limit=500)
    buckets = {"attention": 0, "watch": 0, "good": 0, "info": 0}
    for c in calls:
        buckets[health(c)] += 1
    q = s["avg_quality"]
    sent_tone, sent_label = sentiment_tone(s["avg_sentiment"])
    tiles = kpi_row(
        [
            kpi_tile("Total calls", str(s["total_calls"]), "info", "", "📞"),
            kpi_tile(
                "Avg quality", f"{q:.1f}<span class='cc-kpi-sub'> / 100</span>", quality_tone(q), "", "⭐"
            ),
            kpi_tile("Avg sentiment", sentiment_pill(s["avg_sentiment"]), sent_tone, sent_label, "💬"),
            kpi_tile(
                "Escalations",
                str(s["escalations"]),
                "warn" if s["escalations"] else "ok",
                f"{s['high_risk']} high-risk",
                "⬆",
            ),
            kpi_tile("Blocked by guard", str(s["blocked"]), "bad" if s["blocked"] else "ok", "", "🛡"),
        ]
    )
    total = max(1, sum(buckets.values()))
    seg = "".join(
        f"<div style='flex:{n};background:var(--cc-{tone});min-width:{4 if n else 0}px' title='{label}: {n}'></div>"
        for key, (label, tone, _icon) in HEALTH_STYLE.items()
        for n in [buckets[key]]
        if n
    )
    legend = "".join(
        f"<span style='margin-right:14px'>{icon} {label}: <b>{buckets[key]}</b> ({buckets[key] / total:.0%})</span>"
        for key, (label, _tone, icon) in HEALTH_STYLE.items()
    )
    bar = card(
        "Call health",
        f"<div style='display:flex;height:16px;border-radius:999px;overflow:hidden;background:var(--cc-muted-bg)'>{seg}</div>"
        f"<div class='cc-muted' style='margin-top:8px'>{legend}</div>",
        "🩺",
    )
    return tiles + bar


def _why(c: dict) -> str:
    out = []
    q = float(c.get("quality_score") or 0)
    sent = float(c.get("sentiment_score") or 0)
    if c.get("guard_blocked") or c.get("status") == "blocked":
        out.append(pill("blocked by guard", "bad"))
    if c.get("status") == "failed":
        out.append(pill("processing failed", "bad"))
    if q < 50:
        out.append(pill(f"low quality {q:.0f}", "bad"))
    elif q < 70:
        out.append(pill(f"quality {q:.0f}", "warn"))
    if sent <= -0.5:
        out.append(pill(f"very negative {sent:+.2f}", "bad"))
    elif sent <= -0.2:
        out.append(pill(f"negative {sent:+.2f}", "warn"))
    if c.get("escalate"):
        prio = (c.get("escalation_priority") or "low").lower()
        out.append(pill(f"escalated {prio}", "bad" if prio in {"high", "critical"} else "warn"))
    if c.get("status") == "pending_review":
        out.append(pill("awaiting supervisor", "warn"))
    return " ".join(out) or pill("all good", "ok", "✓")


def handle_health_board(flt="All"):
    calls = list_calls(settings, limit=500)
    if not calls:
        return empty_state(
            "No calls yet", "Analyzed calls are sorted into attention / watch / healthy here.", "🩺"
        )
    wanted = _BOARD_KEY.get(flt)
    parts = []
    for key in ("attention", "watch", "good"):
        if wanted and key != wanted:
            continue
        group = [c for c in calls if health(c) == key]
        label, tone, icon = HEALTH_STYLE[key]
        head = f"<div class='cc-sec' style='margin-top:14px'><div class='cc-sec-t'>{icon} {label} <span class='cc-muted'>({len(group)})</span></div></div>"
        if not group:
            parts.append(head + "<div class='cc-muted'>None.</div>")
            continue
        rows = [
            [
                short_id(c["id"]),
                esc(fmt_time(c.get("created_at"))),
                esc(str(c.get("intent") or "—").replace("_", " ")),
                sentiment_pill(c.get("sentiment_score", 0)),
                quality_bar(c.get("quality_score", 0)),
                priority_pill(c.get("escalation_priority", "low"), bool(c.get("escalate"))),
                status_pill(c.get("status", "")),
                _why(c),
            ]
            for c in group
        ]
        parts.append(
            head
            + table(
                ["Call", "When", "Intent", "Sentiment", "Quality", "Escalation", "Status", "Why"],
                rows,
                [f"cc-row-{key}"] * len(rows),
            )
        )
    return "".join(parts)


def handle_quality_dimensions(call_id):
    """The QA breakdown (five weighted dimensions + compliance flags) for one call."""
    if not call_id:
        calls = list_calls(settings, limit=1)
        if not calls:
            return empty_state("No calls yet", "Run an analysis first.", "⭐")
        call_id = calls[0]["id"]
    call = get_call(settings, call_id)
    if not call:
        return empty_state("Call not found", f"{call_id}", "❓")
    return render.call_detail(call) + render.qa(call)
