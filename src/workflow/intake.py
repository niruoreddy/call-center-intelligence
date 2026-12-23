"""Stage 1 — validate the audio, run the security guard, and stop blocked input before any LLM call."""

from __future__ import annotations

from security.classifier import classify
from security.guard import gate_input
from services.audit import record
from services.db import save_call
from workflow.state import AgentState, settings_from


def intake_node(state: AgentState) -> dict:
    audio_path = state.get("audio_path", "")
    notes = list(state.get("notes", []) or [])

    if not audio_path:
        return {
            "guard_blocked": True,
            "guard_severity": "high",
            "guard_threat": True,
            "guard_reasons": ["no audio path provided"],
            "status": "failed",
            "notes": notes + ["intake: no audio path"],
            "classification_label": "adversarial",
        }

    record("call received", call_id=state.get("call_id", ""), settings=settings_from(state), severity="info")

    from utils.audio import validate_audio_file

    try:
        info = validate_audio_file(audio_path)
    except Exception as exc:  # noqa: BLE001
        return {
            "guard_blocked": True,
            "guard_severity": "high",
            "guard_threat": True,
            "guard_reasons": [f"invalid audio: {exc}"],
            "status": "failed",
            "notes": notes + [f"intake: invalid audio ({exc})"],
            "classification_label": "adversarial",
        }

    record(
        "audio validated",
        call_id=state.get("call_id", ""),
        settings=settings_from(state),
        severity="info",
        audio_format=info.format,
        size_bytes=info.size_bytes,
    )

    text_probe = f"{audio_path} {audio_path.split('/')[-1]}"
    assessment = gate_input(text_probe)
    classification = classify(text_probe)

    return {
        "guard_threat": assessment.threat_detected,
        "guard_reasons": list(assessment.reasons),
        "guard_severity": assessment.severity,
        "guard_blocked": assessment.severity == "high",
        "classification_label": classification.label,
        "redacted_text": assessment.redacted_text,
        "status": "blocked" if assessment.severity == "high" else "intake",
        "notes": notes + ["intake: audio validated"],
    }


def route_after_intake(state: AgentState) -> str:
    return "blocked" if state.get("guard_blocked") else "proceed"


def persist_blocked_node(state: AgentState) -> dict:
    settings = settings_from(state)
    notes = list(state.get("notes", []) or [])
    new_state = {
        "call_id": state.get("call_id") or "",
        "status": "blocked",
        "notes": notes + ["persisted: blocked call"],
        "settings": settings,
    }
    sid = save_call(settings, {**state, **new_state, "status": "blocked"})
    record("persisted", call_id=sid or state.get("call_id", ""), settings=settings, status="blocked")
    return {"call_id": sid, "notes": new_state["notes"]}
