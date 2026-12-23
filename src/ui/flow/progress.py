"""Operator mode's progress display: one row of stage chips instead of the full flowchart."""

from __future__ import annotations

from ui.components import esc
from ui.flow.layout import INFO, NODES, TERMINAL
from ui.flow.tracker import FlowTracker

# (chip label, node it follows). "Saved" is whichever terminal node the call ended on.
STAGES = [
    ("Intake", "intake"),
    ("Transcribe", "transcribe"),
    ("Intent", "intent"),
    ("Sentiment", "sentiment"),
    ("Summary", "summarize"),
    ("Quality", "quality"),
    ("Escalation", "escalate"),
    ("Saved", None),
]
_ICON = {"done": "✓", "warn": "!", "bad": "✕", "run": "•", "skip": "–", "idle": ""}


def _stage_state(tracker: FlowTracker, node: str | None) -> str:
    if node:
        return tracker.status.get(node, "idle")
    states = [tracker.status.get(n, "idle") for n in TERMINAL]
    for wanted in ("bad", "warn", "done", "run"):
        if wanted in states:
            return wanted
    return "skip" if tracker.finished else "idle"


def render_progress(tracker: FlowTracker | None = None) -> str:
    tracker = tracker or FlowTracker()
    chips = []
    for i, (label, node) in enumerate(STAGES, start=1):
        st = _stage_state(tracker, node)
        chips.append(f"<span class='cc-stage {st}'><i>{_ICON[st] or i}</i>{esc(label)}</span>")
    if tracker.finished:
        bad = any(s == "bad" for s in tracker.status.values())
        total = sum(tracker.elapsed.values())
        now = f"{'⛔ Stopped early' if bad else '✅ Finished'} · {total:.1f}s"
    elif tracker.running:
        now = f"{esc(NODES[tracker.running][0])} — {esc(INFO[tracker.running])}"
    else:
        now = "Waiting for a call."
    return f"<div class='cc-stages'>{''.join(chips)}</div><div class='cc-muted cc-stages-now'>{now}</div>"
