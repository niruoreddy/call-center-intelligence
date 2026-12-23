"""Debug mode's step-by-step view: what every pipeline stage returned.

Everything shown here goes through :func:`safe_value`, which drops the ``settings`` object
(it holds API keys), masks anything that looks like a secret, and truncates long text.
"""

from __future__ import annotations

import json

from ui.components import esc, pill

HIDDEN_KEYS = {"settings"}
SECRET_WORDS = ("key", "token", "secret", "password", "authorization")
MAX_TEXT = 600
MAX_ITEMS = 12
_TONE = {"done": "ok", "warn": "warn", "bad": "bad"}


def _is_secret(key: str) -> bool:
    k = str(key).lower()
    return any(w in k for w in SECRET_WORDS)


def safe_value(value, depth: int = 0):
    if isinstance(value, str):
        return value if len(value) <= MAX_TEXT else value[:MAX_TEXT] + f"… (+{len(value) - MAX_TEXT} chars)"
    if isinstance(value, dict):
        if depth >= 4:
            return "{…}"
        return {
            str(k): ("••••" if _is_secret(k) and v else safe_value(v, depth + 1))
            for k, v in value.items()
            if k not in HIDDEN_KEYS
        }
    if isinstance(value, (list, tuple)):
        items = [safe_value(v, depth + 1) for v in value[:MAX_ITEMS]]
        if len(value) > MAX_ITEMS:
            items.append(f"… (+{len(value) - MAX_ITEMS} more)")
        return items
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:MAX_TEXT]


def safe_update(update: dict | None) -> dict:
    return safe_value(update or {})


def _dump(obj) -> str:
    return esc(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def render_trace(tracker) -> str:
    """One expandable block per stage: status, time, and the fields it returned."""
    if not tracker.trace:
        return (
            "<div class='cc-muted'>Run a call and every stage will appear here with what it returned.</div>"
        )
    blocks = []
    for step in tracker.trace:
        pills = pill(step["status"], _TONE.get(step["status"], "muted"))
        blocks.append(
            f"<details><summary><b>{esc(step['label'])}</b> {pills} "
            f"<span class='cc-muted'>{step['elapsed']:.1f}s · {len(step['update'])} fields</span></summary>"
            f"<pre>{_dump(step['update'])}</pre></details>"
        )
    return f"<div class='cc-trace'>{''.join(blocks)}</div>"


def render_state(state: dict | None) -> str:
    if not state:
        return "<div class='cc-muted'>The call's full state appears here once a call has run.</div>"
    return f"<div class='cc-trace'><pre>{_dump(safe_value(dict(state)))}</pre></div>"
