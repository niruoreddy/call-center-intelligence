"""Pure scoring rules for the UI — thresholds, tones and call-health buckets. No HTML here.

Change a threshold in this one file and every tab (dashboard, history, review queue,
sidebar) follows. Each rule returns a *tone* (``bad`` / ``warn`` / ``ok`` / ``info`` /
``muted``) that ``ui.components`` turns into a colour.
"""

TONES = ("bad", "warn", "ok", "info", "muted")


def sentiment_tone(score: float) -> tuple[str, str]:
    """(tone, label) for a -1..1 sentiment score."""
    score = float(score or 0.0)
    if score <= -0.5:
        return "bad", "Very negative"
    if score <= -0.15:
        return "warn", "Negative"
    if score < 0.15:
        return "muted", "Neutral"
    if score < 0.5:
        return "ok", "Positive"
    return "ok", "Very positive"


def quality_tone(score: float) -> str:
    score = float(score or 0.0)
    return "bad" if score < 50 else "warn" if score < 70 else "ok"


STATUS_STYLE = {
    "processed": ("Processed", "ok", "✓"),
    "pending_review": ("Needs review", "warn", "👁"),
    "blocked": ("Blocked", "bad", "⛔"),
    "failed": ("Failed", "bad", "✕"),
    "no_speech": ("No speech", "muted", "🔇"),
    "pending": ("Pending", "info", "…"),
    "transcribed": ("Transcribed", "info", "📝"),
}


def health(call: dict) -> str:
    """Bucket a call for the board: ``attention`` / ``watch`` / ``good`` / ``info``."""
    status = call.get("status", "")
    if status in {"no_speech", "pending", "transcribed"}:
        return "info"
    quality = float(call.get("quality_score") or 0.0)
    sent = float(call.get("sentiment_score") or 0.0)
    priority = (call.get("escalation_priority") or "low").lower()
    if (
        status in {"blocked", "failed"}
        or call.get("guard_blocked")
        or quality < 50
        or sent <= -0.5
        or (call.get("escalate") and priority in {"high", "critical"})
    ):
        return "attention"
    if quality < 70 or sent <= -0.2 or call.get("escalate") or status == "pending_review":
        return "watch"
    return "good"


HEALTH_STYLE = {
    "attention": ("Needs attention", "bad", "🔴"),
    "watch": ("Watch", "warn", "🟠"),
    "good": ("Healthy", "ok", "🟢"),
    "info": ("No data", "muted", "⚪"),
}


HEALTH_STYLE = {
    "attention": ("Needs attention", "bad", "🔴"),
    "watch": ("Watch", "warn", "🟠"),
    "good": ("Healthy", "ok", "🟢"),
    "info": ("No data", "muted", "⚪"),
}
