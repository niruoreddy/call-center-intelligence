"""Handlers for the Reports tab (batch reports + provider chain info)."""

from services.db import list_calls
from services.reports import export_batch_json, generate_batch_report
from ui.components import pill, table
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
    rows = []
    for i, p in enumerate(chain):
        ok = bool(settings.api_key_for(p))
        role = pill("primary", "info") if i == 0 else pill(f"fallback {i}", "muted")
        rows.append(
            [
                role,
                f"<b>{p}</b>",
                f"<code>{settings.model_for(p)}</code>",
                pill("key set", "ok", "✓") if ok else pill("no key", "bad", "✕"),
            ]
        )
    return (
        f"<div class='cc-muted' style='margin-bottom:8px'>Primary: <b>{settings.primary_provider}</b> · "
        + " → ".join(chain)
        + "</div>"
        + table(["Role", "Provider", "Model", "API key"], rows)
    )
