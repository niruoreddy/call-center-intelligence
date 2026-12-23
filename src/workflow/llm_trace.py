"""Helpers that turn an LLM-chain result into state fields and audit/trace records."""

from __future__ import annotations

from services.audit import record
from services.llm import serialize_attempts
from workflow.state import AgentState


def chain_log(result) -> list:
    """Serialize this node's LLM chain (failed attempts + the winning call) into a
    JSON-safe attempt log with 1-based attempt numbers."""
    if result is None or isinstance(result, dict):
        return []
    provider = str(getattr(result, "provider", "") or "")
    if not provider or provider == "skipped":
        return []
    return serialize_attempts(
        list(getattr(result, "attempts", None) or []),
        success_provider=provider,
        success_model=str(getattr(result, "model", "") or ""),
        latency_ms=int(getattr(result, "latency_ms", 0) or 0),
    )


def chain_partials(state: AgentState, result) -> dict:
    """Return the state delta that accumulates every LLM attempt into chain_attempts
    and the ordered provider list into chain_used (attempt numbers continue from
    the existing log)."""
    log = chain_log(result)
    if not log:
        return {}
    old = list(state.get("chain_attempts", []) or [])
    offset = len(old)
    for item in log:
        item["attempt"] = offset + item["attempt"]
    used = list(state.get("chain_used", []) or [])
    provider = log[-1]["provider"]
    if provider and provider not in used:
        used.append(provider)
    return {"chain_attempts": old + log, "chain_used": used}


def record_llm_trace(settings, result, call_id: str = "") -> None:
    """Append one audit row per LLM attempt (provider, model, ok, latency; no content)."""
    if result is None:
        return
    try:
        if isinstance(result, dict):
            provider = str(result.get("provider", "?"))
            if provider == "skipped":
                return
            record(
                "llm attempt",
                call_id=call_id,
                settings=settings,
                provider=provider,
                model=str(result.get("model", "?")),
                ok=True,
                latency_ms=int(result.get("latency_ms", 0) or 0),
            )
            return
        attempts = list(getattr(result, "attempts", None) or [])
        for a in attempts:
            record(
                "llm attempt",
                call_id=call_id,
                settings=settings,
                provider=str(getattr(a, "provider", "?")),
                model=str(getattr(a, "model", "?")),
                ok=bool(getattr(a, "ok", False)),
                latency_ms=int(getattr(a, "latency_ms", 0) or 0),
            )
        record(
            "llm attempt",
            call_id=call_id,
            settings=settings,
            provider=str(getattr(result, "provider", "?")),
            model=str(getattr(result, "model", "?")),
            ok=True,
            latency_ms=int(getattr(result, "latency_ms", 0) or 0),
        )
    except Exception:  # noqa: BLE001
        pass
