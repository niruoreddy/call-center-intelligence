"""Handlers for the Analyze tab (captcha, run pipeline, single-call reports)."""

import gradio as gr

from services.captcha import new_challenge, verify_challenge
from services.db import get_call
from services.reports import export_call_json, generate_report
from ui.handlers.shared import settings, status_emoji
from workflow import run_pipeline


def handle_new_challenge():
    ch = new_challenge()
    return ch.token, ch.challenge


def handle_verify(token, answer):
    if not answer:
        return "⚠️ Please enter the CAPTCHA code.", gr.update(visible=True, interactive=False)
    ok = verify_challenge(token, answer)
    if ok:
        return "✅ CAPTCHA verified — you may analyze calls.", gr.update(visible=True, interactive=True)
    return "❌ Incorrect CAPTCHA. Please try again.", gr.update(visible=True, interactive=False)


def handle_analyze(audio_path, _token):
    if not audio_path:
        return "⚠️ Please upload an audio file first.", "", "", "", "", "", "", ""
    try:
        result = run_pipeline(audio_path, settings=settings)
    except Exception as exc:  # noqa: BLE001
        return f"❌ Pipeline error: {exc}", "", "", "", "", "", "", ""

    status = result.get("status", "pending")
    md_status = f"{status_emoji(status)} **{status.upper()}**"
    overview_md = (
        f"**Call ID:** `{result.get('call_id', '—')}`\n"
        f"**Duration:** {result.get('duration_seconds', 0.0):.1f}s &nbsp; **Language:** {result.get('language', '—')}\n"
        f"**Intent:** {result.get('intent', '—')} ({result.get('intent_confidence', 0.0):.2f})\n"
        f"**Sentiment:** {result.get('sentiment', '—')} ({result.get('sentiment_score', 0.0):+.2f})\n"
        f"**Quality:** {result.get('quality_score', 0.0):.1f}/100\n"
        f"**Escalate:** {'YES — ' + result.get('escalation_priority', 'low').upper() if result.get('escalate') else 'no'}\n"
        f"**Guard severity:** {result.get('guard_severity', 'none')} &nbsp; **Blocked:** {result.get('guard_blocked', False)}\n"
        f"**LLM chain:** {', '.join(result.get('chain_used', []) or []) or '(not run)'}"
    )
    summary_md = (result.get("summary") or "(no summary)") + (
        "\n\n**Resolution:** " + (result.get("resolution") or "") if result.get("resolution") else ""
    )
    transcript = result.get("transcript", "") or ""
    key_points = result.get("key_points", []) or []
    key_md = "\n".join(f"• {p}" for p in key_points) if key_points else "*No key points.*"
    guard_reasons = result.get("guard_reasons", []) or []
    guard_md = (
        f"**Severity:** {result.get('guard_severity', 'none')} — "
        + ("; ".join(guard_reasons) if guard_reasons else "no adversarial findings")
        + (f"\n\n**Redacted:** {result.get('redacted_text')}" if result.get("redacted_text") else "")
    )
    return md_status, overview_md, transcript, summary_md, key_md, guard_md, result.get("call_id", "")


def handle_report(call_id):
    if not call_id:
        return None
    call = get_call(settings, call_id)
    if not call:
        return None
    return str(generate_report(call, settings))


def handle_report_json(call_id):
    if not call_id:
        return None
    try:
        return str(export_call_json(call_id, settings=settings))
    except Exception:  # noqa: BLE001
        return None
