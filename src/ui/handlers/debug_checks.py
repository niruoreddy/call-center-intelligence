"""Debug mode: compare what a demo call *typically* produces with what it just produced.

The expected values come from ``samples/manifest.json``. They describe a typical outcome, so an LLM
may legitimately differ — a ✗ is a prompt to look closer, not a failure.
"""

from __future__ import annotations

from pathlib import Path

from services.samples import load_samples
from ui.components import card, esc, pill, table
from ui.scoring import quality_tone, sentiment_tone

HINT = "<div class='cc-muted'>Load a sample from the left sidebar and run it — its typical outcome is compared with the result here.</div>"


def sample_for(audio_path) -> dict | None:
    if not audio_path:
        return None
    target = Path(str(audio_path)).name
    return next((s for s in load_samples() if Path(s["audio_path"]).name == target), None)


def _sentiment_bucket(score) -> str:
    tone, _ = sentiment_tone(score)
    return {"bad": "negative", "warn": "negative", "ok": "positive"}.get(tone, "neutral")


def _quality_bucket(score) -> str:
    return {"ok": "good", "warn": "fair"}.get(quality_tone(score), "poor")


def _guard_bucket(result: dict) -> str:
    if result.get("guard_blocked") or result.get("status") == "blocked":
        return "blocked"
    return "redacted" if result.get("guard_severity", "none") not in {"none", ""} else "none"


def compare(expect: dict, result: dict) -> list[tuple[str, str, str, bool]]:
    """(what, expected, actual, matches) for each checked field."""
    rows = [
        ("Intent", str(expect.get("intent")), str(result.get("intent", "—")), None),
        (
            "Sentiment",
            str(expect.get("sentiment")),
            _sentiment_bucket(result.get("sentiment_score", 0)),
            None,
        ),
        ("Escalates", str(bool(expect.get("escalate"))), str(bool(result.get("escalate"))), None),
        ("Guard", str(expect.get("guard")), _guard_bucket(result), None),
        ("Quality", str(expect.get("quality")), _quality_bucket(result.get("quality_score", 0)), None),
    ]
    if "hold" in expect:  # only the demo calls that are about sensitive data say whether they should be held
        held = str(result.get("status") == "pending_review")
        rows.append(("Held for review", str(bool(expect["hold"])), held, None))
    return [(what, exp, act, exp == act) for what, exp, act, _ in rows]


def render_expected(audio_path, result: dict | None) -> str:
    sample = sample_for(audio_path)
    if not sample:
        return "<div class='cc-muted'>This audio is not one of the demo samples, so there is nothing to compare it with.</div>"
    if not result:
        return HINT
    rows = compare(sample["expect"], result)
    body = [
        [esc(what), esc(exp), esc(act), pill("match", "ok", "✓") if ok else pill("differs", "warn", "≠")]
        for what, exp, act, ok in rows
    ]
    matched = sum(ok for *_, ok in rows)
    note = (
        f"<div class='cc-muted' style='margin-top:8px'>{matched} of {len(rows)} match. "
        "Expected values are the typical outcome for this scenario; a model may differ legitimately.</div>"
    )
    return card(
        f"{sample['id']} · {sample['title']}",  # card() escapes its title
        table(["Field", "Expected", "Actual", ""], body) + note,
        "🎯",
    )
