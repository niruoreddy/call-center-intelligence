"""Handlers for the Reports tab (batch reports + provider chain info)."""

from services.db import list_calls
from services.reports import export_batch_json, generate_batch_report
from ui.handlers.shared import settings


def handle_batch_report():
    calls = list_calls(settings, limit=100)
    if not calls:
        return None
    return str(generate_batch_report(calls, settings))


def handle_batch_report_json():
    calls = list_calls(settings, limit=100)
    if not calls:
        return None
    try:
        return str(export_batch_json(settings=settings))
    except Exception:  # noqa: BLE001
        return None


def handle_provider_info():
    chain = settings.chain_for()
    lines = [f"Primary: **{settings.primary_provider}**", "Chain: " + " → ".join(chain)]
    for p in chain:
        key_present = bool(settings.api_key_for(p))
        lines.append(f"• {p}: model=`{settings.model_for(p)}`  key={'✅' if key_present else '❌'}")
    return "\n".join(lines)
