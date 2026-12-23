"""Small HTML building blocks shared by every tab (pills, tiles, tables, health rules).

All user/model supplied text goes through :func:`esc` — transcripts and summaries can
contain anything a caller said, including markup.
"""

from __future__ import annotations

from html import escape as _escape

from ui.scoring import (  # noqa: F401  (re-exported: render code imports these from here)
    HEALTH_STYLE,
    STATUS_STYLE,
    TONES,
    health,
    quality_tone,
    sentiment_tone,
)


def esc(value) -> str:
    return _escape("" if value is None else str(value), quote=True)


def pill(text, tone: str = "muted", icon: str = "", title: str = "") -> str:
    tone = tone if tone in TONES else "muted"
    icon_html = f"<span class='cc-pill-i'>{icon}</span>" if icon else ""
    title_attr = f" title='{esc(title)}'" if title else ""
    return f"<span class='cc-pill cc-{tone}'{title_attr}>{icon_html}{esc(text)}</span>"


# --------------------------------------------------------------------------- scoring helpers
def sentiment_pill(score: float, label: str = "") -> str:
    tone, text = sentiment_tone(score)
    icon = {"bad": "😠", "warn": "😕", "muted": "😐", "ok": "🙂"}[tone]
    return pill(f"{text} {float(score or 0):+.2f}", tone, icon, title=label)


def quality_bar(score: float) -> str:
    score = max(0.0, min(100.0, float(score or 0.0)))
    return (
        f"<div class='cc-qbar' title='{score:.0f}/100'><div class='cc-qfill cc-{quality_tone(score)}' "
        f"style='width:{score:.0f}%'></div><span>{score:.0f}</span></div>"
    )


def priority_pill(priority: str, escalate: bool) -> str:
    if not escalate:
        return pill("No escalation", "muted")
    p = (priority or "low").lower()
    tone = {"critical": "bad", "high": "bad", "medium": "warn"}.get(p, "info")
    return pill(f"Escalate · {p.upper()}", tone, "⬆")


def status_pill(status: str) -> str:
    label, tone, icon = STATUS_STYLE.get(status, (str(status or "—").replace("_", " ").title(), "muted", "•"))
    return pill(label, tone, icon)


def guard_pill(severity: str, blocked: bool) -> str:
    if blocked:
        return pill("Blocked", "bad", "🛡")
    sev = (severity or "none").lower()
    if sev in {"none", ""}:
        return pill("Clean", "ok", "🛡")
    return pill(f"Flagged · {sev}", "warn" if sev != "high" else "bad", "🛡")


def health_pill(call: dict) -> str:
    label, tone, icon = HEALTH_STYLE[health(call)]
    return pill(label, tone, icon)


# --------------------------------------------------------------------------- tiles & tables
def kpi_tile(label: str, value: str, tone: str = "muted", sub: str = "", icon: str = "") -> str:
    sub_html = f"<div class='cc-kpi-sub'>{esc(sub)}</div>" if sub else ""
    icon_html = f"<span class='cc-kpi-icon'>{icon}</span>" if icon else ""
    return (
        f"<div class='cc-kpi cc-edge-{tone if tone in TONES else 'muted'}'>"
        f"<div class='cc-kpi-label'>{icon_html}{esc(label)}</div>"
        f"<div class='cc-kpi-value'>{value}</div>{sub_html}</div>"
    )


def kpi_row(tiles: list[str]) -> str:
    return f"<div class='cc-kpis'>{''.join(tiles)}</div>"


def empty_state(title: str, hint: str = "", icon: str = "🗂️") -> str:
    hint_html = f"<div class='cc-empty-hint'>{esc(hint)}</div>" if hint else ""
    return f"<div class='cc-empty'><div class='cc-empty-i'>{icon}</div><div class='cc-empty-t'>{esc(title)}</div>{hint_html}</div>"


def table(headers: list[str], rows: list[list[str]], row_classes: list[str] | None = None) -> str:
    """Render a styled table. Cells are trusted HTML — callers escape their own text."""
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = []
    for i, cells in enumerate(rows):
        cls = f" class='{row_classes[i]}'" if row_classes else ""
        body.append(f"<tr{cls}>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    return f"<div class='cc-table-wrap'><table class='cc-table'><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def card(title: str, body: str, icon: str = "") -> str:
    head = f"<div class='cc-card-h'>{icon + ' ' if icon else ''}{esc(title)}</div>" if title else ""
    return f"<div class='cc-card'>{head}{body}</div>"


def section_title(text: str, sub: str = "") -> str:
    sub_html = f"<div class='cc-sec-sub'>{esc(sub)}</div>" if sub else ""
    return f"<div class='cc-sec'><div class='cc-sec-t'>{esc(text)}</div>{sub_html}</div>"


def short_id(call_id: str) -> str:
    return f"<code class='cc-id'>{esc((call_id or '')[:8])}</code>"
