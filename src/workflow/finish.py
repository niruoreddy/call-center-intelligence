"""Terminal nodes — save the finished call, or record a failed / no-speech one."""

from __future__ import annotations

from services.audit import record
from services.db import save_call
from workflow.state import AgentState, settings_from


def persist_node(state: AgentState) -> dict:
    settings = settings_from(state)
    notes = list(state.get("notes", []) or [])
    new_state = {**state, "settings": settings, "status": "processed", "notes": notes + ["persisted"]}
    sid = save_call(settings, new_state)
    record(
        "persisted",
        call_id=sid or state.get("call_id", ""),
        settings=settings,
        status="processed",
        escalate=bool(state.get("escalate")),
    )
    if state.get("escalate"):
        record(
            "supervisor review decided",
            call_id=sid or state.get("call_id", ""),
            settings=settings,
            escalate=True,
            priority=str(state.get("escalation_priority", "")),
            queue=str(state.get("escalation_queue", "")),
        )
    return {"call_id": sid, "status": "processed", "notes": notes + ["persisted"]}


def failed_node(state: AgentState) -> dict:
    notes = list(state.get("notes", []) or [])
    settings = settings_from(state)
    new_state = {
        **state,
        "settings": settings,
        "status": "failed",
        "notes": notes + ["persisted: failed call"],
    }
    sid = save_call(settings, new_state)
    record("persisted", call_id=sid or state.get("call_id", ""), settings=settings, status="failed")
    return {"call_id": sid, "status": "failed", "notes": notes + ["persisted: failed call"]}


def no_speech_node(state: AgentState) -> dict:
    """Persist a call whose audio contained no speech (no LLM agents run)."""
    notes = list(state.get("notes", []) or [])
    settings = settings_from(state)
    new_state = {
        **state,
        "settings": settings,
        "status": "no_speech",
        "notes": notes + ["persisted: no speech"],
    }
    sid = save_call(settings, new_state)
    record("persisted", call_id=sid or state.get("call_id", ""), settings=settings, status="no_speech")
    return {"call_id": sid, "status": "no_speech", "notes": notes + ["persisted: no speech"]}
