"""Which pipeline node is running / done, and what each produced. No HTML in here."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from ui.flow.layout import MAIN_PATH, NODES
from ui.flow.trace import safe_update

log = logging.getLogger(__name__)


def next_after(node: str, state: dict) -> str | None:
    """Which node the graph runs after ``node`` given the state so far."""
    from workflow import route_after_escalate, route_after_intake, route_after_transcribe

    if node == "audio":
        return "intake"
    if node == "intake":
        return "persist_blocked" if route_after_intake(state) == "blocked" else "transcribe"
    if node == "transcribe":
        return {
            "blocked": "persist_blocked",
            "failed": "failed",
            "no_speech": "no_speech",
            "agents": "intent",
        }[route_after_transcribe(state)]
    if node == "escalate":
        return "supervisor_review" if route_after_escalate(state) == "review" else "persist"
    return {
        "intent": "sentiment",
        "sentiment": "summarize",
        "summarize": "quality",
        "quality": "escalate",
    }.get(node)


def node_result(node: str, update: dict, state: dict) -> str:
    """Short 'what this node produced' string shown inside the node."""
    g = state.get
    if node == "intake":
        return "BLOCKED" if state.get("guard_blocked") else f"ok · guard {g('guard_severity', 'none')}"
    if node == "transcribe":
        if g("status") == "no_speech":
            return "no speech"
        segs = len(g("segments", []) or [])
        masked = sum((g("guard_masked") or {}).values())
        if masked:
            return f"{g('duration_seconds', 0) or 0:.0f}s · {segs} segs · {masked} masked"
        return f"{g('duration_seconds', 0) or 0:.0f}s · {g('language', '?')} · {segs} segs"
    if node == "intent":
        return f"{str(g('intent', '—')).replace('_', ' ')[:15]} · {g('intent_confidence', 0) or 0:.2f}"
    if node == "sentiment":
        return f"{g('sentiment', '—')} · {g('sentiment_score', 0) or 0:+.2f}"
    if node == "summarize":
        return f"{len(g('key_points', []) or [])} key points"
    if node == "quality":
        return f"{g('quality_score', 0) or 0:.0f} / 100"
    if node == "escalate":
        return (
            f"escalate · {str(g('escalation_priority', 'low')).upper()}" if g("escalate") else "no escalation"
        )
    if node == "supervisor_review":
        return "awaiting review"
    if node in {"persist", "persist_blocked", "no_speech", "failed"}:
        return "saved"
    return ""


@dataclass
class FlowTracker:
    status: dict = field(default_factory=lambda: dict.fromkeys(NODES, "idle"))
    result: dict = field(default_factory=dict)
    elapsed: dict = field(default_factory=dict)
    events: list = field(default_factory=list)  # (t, tone, text)
    trace: list = field(default_factory=list)  # one entry per finished node, for Debug mode
    running: str | None = None
    finished: bool = False
    _t0: float = field(default_factory=time.monotonic)
    _started: float = field(default_factory=time.monotonic)

    def _log(self, tone: str, text: str) -> None:
        self.events.append((time.monotonic() - self._t0, tone, text))

    def begin(self) -> None:
        self.status["audio"] = "done"
        self.running = "intake"
        self.status["intake"] = "run"
        self._started = time.monotonic()
        self._log("ok", "Audio received → starting pipeline")

    def node_done(self, node: str, update: dict, state: dict) -> None:
        now = time.monotonic()
        self.elapsed[node] = now - self._started
        errored = bool(update.get("llm_error"))
        bad = node in {"persist_blocked", "failed"} or (node == "intake" and state.get("guard_blocked"))
        self.status[node] = "bad" if bad else "warn" if errored else "done"
        self.result[node] = node_result(node, update, state)
        self.trace.append(
            {
                "node": node,
                "label": NODES[node][0],
                "status": self.status[node],
                "elapsed": self.elapsed[node],
                "update": safe_update(update),
            }
        )
        label = NODES[node][0]
        tone = "bad" if bad else "warn" if errored else "ok"
        suffix = f" — {self.result[node]}" if self.result[node] else ""
        extra = f"  (fell back to a neutral default: {update.get('llm_error', '')[:80]})" if errored else ""
        self._log(tone, f"{label} done in {self.elapsed[node]:.1f}s{suffix}{extra}")
        log.debug(
            "flow node=%s status=%s elapsed=%.2fs result=%r",
            node,
            self.status[node],
            self.elapsed[node],
            self.result[node],
        )
        nxt = next_after(node, state)
        if nxt:
            self.running = nxt
            self.status[nxt] = "run"
            self._started = now
        else:
            self.running = None

    def finish(self) -> None:
        self.finished = True
        self.running = None
        for n, s in self.status.items():
            if s in {"idle", "run"}:
                self.status[n] = "skip"
        self._log("ok", "Pipeline finished")

    def fail(self, message: str) -> None:
        if self.running:
            self.status[self.running] = "bad"
        self.running = None
        self.finished = True
        self._log("bad", f"Pipeline error: {message[:160]}")

    @property
    def progress(self) -> float:
        if self.finished:
            return 1.0
        done = sum(1 for n in MAIN_PATH if self.status[n] in {"done", "warn", "bad"})
        return min(0.97, done / (len(MAIN_PATH) + 1))
