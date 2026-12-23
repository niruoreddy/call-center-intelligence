"""Stage 7 — the escalation decision and the human supervisor-review hold."""

from __future__ import annotations

import logging

from agents.escalate import decide_escalation
from services import tickets
from services.audit import record
from services.db import save_call
from workflow.guarded import node_guarded
from workflow.llm_trace import chain_partials, record_llm_trace
from workflow.redaction import redact_text
from workflow.state import AgentState, settings_from

log = logging.getLogger(__name__)


@node_guarded(
    "escalate",
    lambda _state: {
        "escalate": False,
        "escalation_priority": "low",
        "escalation_reason": "",
        "escalation_queue": "standard",
    },
)
def escalate_node(state: AgentState) -> dict:
    settings = settings_from(state)
    transcript = state.get("transcript", "")
    out, result = decide_escalation(
        transcript, state.get("quality_score", 0.0), state.get("sentiment_score", 0.0), settings
    )
    record_llm_trace(settings, result, state.get("call_id", ""))
    record(
        "escalation decision",
        call_id=state.get("call_id", ""),
        settings=settings,
        escalate=bool(out.escalate),
        priority=str(out.priority or ""),
        queue=str(out.suggested_queue or ""),
    )
    if out.escalate:
        record(
            "supervisor review requested",
            call_id=state.get("call_id", ""),
            settings=settings,
            priority=str(out.priority or ""),
            queue=str(out.suggested_queue or ""),
        )
    return {
        "escalate": out.escalate,
        "escalation_priority": redact_text(out.priority),
        "escalation_reason": redact_text(out.reason),
        "escalation_queue": redact_text(out.suggested_queue),
        "llm_error": "",
        **chain_partials(state, result),
    }


SENSITIVE_REASON_PREFIX = "sensitive data detected: "


def held_categories(state: AgentState) -> list[str]:
    """Sensitive-data categories in this call that the settings say must be reviewed."""
    wanted = set(settings_from(state).pii_review_categories)
    return [c for c in (state.get("guard_sensitive") or []) if c in wanted]


def _review_reason(state: AgentState) -> str:
    """Build the review reason from the state (or '' if the call is not for review).

    A call goes to supervisor review when any compliance flag is critical, the
    compliance dimension scores below 40, the escalation priority is critical, or the
    transcript held sensitive data of a kind listed in ``PII_REVIEW_CATEGORIES``
    (it is masked, but a person should still look).
    """
    qa = state.get("qa_dimensions") or {}
    dims = qa.get("dimensions") or {}
    flags = qa.get("flags") or []
    reasons = []
    crit_flags = [
        str(f.get("flag", ""))[:120]
        for f in flags
        if isinstance(f, dict) and str(f.get("severity", "")).lower() == "critical"
    ]
    if crit_flags:
        reasons.append("critical compliance flag: " + crit_flags[0])
    compliance = dims.get("compliance")
    compliance_score = None
    if isinstance(compliance, dict):
        try:
            compliance_score = float(compliance.get("score", 0.0) or 0.0)
        except (TypeError, ValueError):
            compliance_score = None
    if compliance_score is not None and compliance_score < 40.0:
        reasons.append(f"compliance dimension below 40 ({compliance_score:.0f})")
    if str(state.get("escalation_priority", "")).lower() == "critical":
        reasons.append("escalation priority critical")
    held = held_categories(state)
    if held:
        reasons.append(SENSITIVE_REASON_PREFIX + ", ".join(held))
    return "; ".join(reasons)


def route_after_escalate(state: AgentState) -> str:
    """Route: critical compliance/priority calls to supervisor review; else persist."""
    return "review" if _review_reason(state) else "persist"


def _open_ticket(settings, call: dict, reason: str) -> str:
    """Open the supervisor ticket for a held call. A ticket problem must never lose the call (it is already saved)."""
    try:
        ticket = tickets.open_ticket(settings, call, reason)
    except Exception:  # noqa: BLE001 - the held call is safe in the database; the queue backfills the ticket
        log.exception("could not open a ticket for call %s", call.get("call_id"))
        return ""
    return ticket["ref"] if ticket else ""


def supervisor_review_node(state: AgentState) -> dict:
    """Persist a call that needs supervisor review (status=pending_review)."""
    settings = settings_from(state)
    notes = list(state.get("notes", []) or [])
    reason = _review_reason(state)
    new_state = {
        **state,
        "settings": settings,
        "status": "pending_review",
        "review_status": "pending",
        "review_reason": reason,
        "reviewer": "",
        "decision": "",
        "reviewed_at": "",
        "notes": notes + ["persisted: pending supervisor review"],
    }
    sid = save_call(settings, new_state)
    record(
        "supervisor review requested",
        call_id=sid or state.get("call_id", ""),
        settings=settings,
        severity="high",
        reason=reason,
    )
    ref = _open_ticket(settings, {**new_state, "call_id": sid}, reason)
    return {
        "call_id": sid,
        "status": "pending_review",
        "review_status": "pending",
        "review_reason": reason,
        "ticket_ref": ref,
        "notes": new_state["notes"] + ([f"ticket {ref} opened"] if ref else []),
    }
