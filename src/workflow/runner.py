"""Entry points: run a call through the graph, all at once or node by node."""

from __future__ import annotations

from typing import Any

import workflow  # looked up at call time, so tests can patch ``workflow.get_graph``
from services.db import new_call_id
from utils.config import Settings, load_settings


def _initial_state(audio_path: str, settings: Settings, call_id: str) -> dict[str, Any]:
    return {
        "audio_path": audio_path,
        "settings": settings,
        "call_id": call_id or new_call_id(),
        "status": "pending",
        "notes": [],
        "chain_used": [],
        "chain_attempts": [],
    }


def run_pipeline(audio_path: str, settings: Settings | None = None, call_id: str = "") -> dict:
    settings = settings or load_settings()
    return workflow.get_graph().invoke(_initial_state(audio_path, settings, call_id))


def run_pipeline_stream(audio_path: str, settings: Settings | None = None, call_id: str = ""):
    """Run the same graph as :func:`run_pipeline`, yielding after every node finishes.

    Yields ``(node_name, update, state)`` — the node that just completed, the partial
    state it returned, and the full merged state so far. The last ``state`` equals what
    :func:`run_pipeline` would return, so callers (the live UI) can use it as the result.
    """
    settings = settings or load_settings()
    state: dict[str, Any] = _initial_state(audio_path, settings, call_id)
    for chunk in workflow.get_graph().stream(dict(state), stream_mode="updates"):
        for node, update in chunk.items():
            update = update or {}
            state.update(update)
            yield node, update, state
