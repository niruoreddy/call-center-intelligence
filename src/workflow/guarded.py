"""Error isolation: a node that raises returns a neutral default instead of killing the graph."""

from __future__ import annotations

import functools
from contextlib import suppress

from services.audit import record
from workflow.redaction import redact_text
from workflow.state import AgentState, settings_from


def _node_error_notes(state: AgentState, msg: str) -> list:
    notes = list(state.get("notes", []) or [])
    return notes + [msg]


def node_guarded(node_name, neutral_default):
    """Uniform per-node error isolation.

    Catches any exception from the wrapped node, records the error to the audit
    log, and returns the node's neutral default (plus the error in state) instead
    of letting the graph blow up. `neutral_default` is a dict or a callable that
    receives the state (for message-specific defaults).
    """

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(state: AgentState):
            try:
                return fn(state)
            except Exception as exc:  # noqa: BLE001
                settings = settings_from(state)
                msg = redact_text(str(exc))[:200]
                with suppress(Exception):
                    record(
                        "node failed",
                        call_id=state.get("call_id", ""),
                        settings=settings,
                        node=node_name,
                        error=msg,
                    )
                default = neutral_default(state) if callable(neutral_default) else dict(neutral_default)
                return {
                    "llm_error": msg,
                    "notes": _node_error_notes(state, f"{node_name}: {msg}"),
                    **default,
                }

        return wrapper

    return decorator
