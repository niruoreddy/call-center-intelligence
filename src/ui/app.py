"""Gradio UI for the Call Center Intelligence System."""

from __future__ import annotations

import sys
from pathlib import Path

import gradio as gr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.dimensions import DIMENSION_WEIGHTS
from services.captcha import new_challenge, verify_challenge
from services.db import aggregate_stats, get_call, list_calls
from services.reports import (
    export_batch_json,
    export_call_json,
    generate_batch_report,
    generate_report,
)
from utils.config import load_settings
from workflow import run_pipeline

settings = load_settings()

CUSTOM_CSS = """
.gradio-container { max-width: 1100px !important; }
.cc-header { text-align: center; padding: 18px 0 6px; }
.cc-title { font-size: 34px; font-weight: 800; color: #134e4a; letter-spacing: -0.5px; }
.cc-sub { color: #0f766e; font-size: 14px; margin-top: 4px; }
.cc-badge { display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.cc-card { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px; }
.cc-stat-big { font-size: 28px; font-weight: 800; color: #134e4a; }
.cc-stat-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.6px; color: #64748b; }
.cc-warn { background: #fef2f2; border-left: 4px solid #ef4444; padding: 10px 14px; border-radius: 8px; color: #991b1b; }
"""


def _fmt_time(ts: str | None) -> str:
    if not ts:
        return "—"
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(ts)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:  # noqa: BLE001
        return ts


def _grade_color(score: float) -> str:
    if score >= 80:
        return "#15803d"
    if score >= 60:
        return "#a16207"
    if score >= 40:
        return "#c2410c"
    return "#b91c1c"


def _status_emoji(status: str) -> str:
    return {"processed": "✅", "blocked": "🛑", "failed": "❌", "pending": "⏳"}.get(status, "•")


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------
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
    md_status = f"{_status_emoji(status)} **{status.upper()}**"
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
    path = generate_report(call, settings)
    return str(path)


def handle_batch_report():
    calls = list_calls(settings, limit=100)
    if not calls:
        return None
    path = generate_batch_report(calls, settings)
    return str(path)


def handle_report_json(call_id):
    if not call_id:
        return None
    try:
        path = export_call_json(call_id, settings=settings)
        return str(path)
    except Exception:  # noqa: BLE001
        return None


def handle_batch_report_json():
    calls = list_calls(settings, limit=100)
    if not calls:
        return None
    try:
        path = export_batch_json(settings=settings)
        return str(path)
    except Exception:  # noqa: BLE001
        return None


def _recent_call_choices(limit=25):
    calls = list_calls(settings, limit=limit)
    out = []
    for c in calls:
        label = f"{c['id'][:8]} · {_fmt_time(c['created_at'])} · q={c.get('quality_score', 0):.0f}"
        out.append((label, c["id"]))
    return out


def handle_playback(call_id):
    if not call_id:
        return "", "*Pick a call to view its transcript.*"
    call = get_call(settings, call_id)
    if not call:
        return "", "*Call not found.*"
    text = call.get("transcript", "") or "(no transcript)"
    segs = call.get("segments", []) or []
    seg_md = (
        "\n\n".join(
            f"**[{s.get('start', 0):.1f}s–{s.get('end', 0):.1f}s]**  {s.get('text', '')}" for s in segs
        )
        or "*No timestamps available.*"
    )
    return text, seg_md


def handle_history(limit=20):
    calls = list_calls(settings, limit=limit)
    rows = []
    for c in calls:
        rows.append(
            f"`{c['id'][:8]}`  {_fmt_time(c['created_at'])}  "
            f"{_status_emoji(c.get('status', 'pending'))} {c.get('status')}  "
            f"q={c.get('quality_score', 0):.0f}  "
            f"{'⬆ ' + c.get('escalation_priority', '') if c.get('escalate') else '—'}"
        )
    if not rows:
        return "*No calls yet. Analyze a call first.*"
    return "\n".join(rows)


def handle_quality_dimensions(call_id):
    """Render the five QA dimensions, weights and justifications for a call."""
    if not call_id:
        calls = list_calls(settings, limit=1)
        if not calls:
            return "*No calls yet — run an analysis first.*"
        call_id = calls[0]["id"]
    call = get_call(settings, call_id)
    if not call:
        return f"*Call not found: `{call_id}`*"
    dims = (call.get("qa_dimensions") or {}).get("dimensions", {})
    flags = (call.get("qa_dimensions") or {}).get("flags", []) or []
    overall = (call.get("qa_dimensions") or {}).get("overall_score", call.get("quality_score", 0.0))
    if not dims:
        return (
            f"**{call_id[:8]}** — overall **{overall:.1f}/100** (no dimension details recorded; "
            "score was computed in code from five weighted dimensions)."
        )
    lines = [f"**{call_id[:8]}** — QA overall **{overall:.1f}/100**"]
    if call.get("qa_incomplete"):
        lines.append("⚠️ *QA incomplete — a dimension was missing/invalid after one re-ask; neutral 50 used.*")
    for name, dim in dims.items():
        weight = (
            (call.get("qa_dimensions") or {}).get("weights", {}).get(name, DIMENSION_WEIGHTS.get(name, 0.0))
        )
        valid = "✅" if dim.get("valid", True) else "⚠️"
        ts = dim.get("timestamps") or []
        ts_label = f" · {', '.join(ts)}" if ts else ""
        lines.append(
            f"{valid} **{name.replace('_', ' ').title()}** — {dim.get('score', 0.0):.1f}/100 "
            f"(w={weight:.0%}{ts_label})"
        )
        just = dim.get("justification", "")
        if just:
            lines.append(f"   > {just}")
    if flags:
        lines.append("**Compliance flags:**")
        for f in flags:
            sev = (f.get("severity") or "minor").upper()
            lines.append(f"- [{sev}] {f.get('flag', '?')} {f.get('timestamp', '')}")
    else:
        lines.append("*No compliance flags.*")
    return "\n".join(lines)


def handle_stats():
    s = aggregate_stats(settings)
    hint = "*No calls yet.*" if s["total_calls"] == 0 else ""
    return (
        f"**Total calls:** {s['total_calls']}\n"
        f"**Avg quality:** {s['avg_quality']:.1f}/100\n"
        f"**Avg sentiment:** {s['avg_sentiment']:+.2f}\n"
        f"**Escalations:** {s['escalations']}  (high-risk: {s['high_risk']})\n"
        f"**Blocked by guard:** {s['blocked']}\n" + ("\n" + hint if hint else "")
    )


def handle_escalation_queue():
    calls = list_calls(settings, limit=100)
    esc = [c for c in calls if c.get("escalate")]
    esc.sort(
        key=lambda c: {"critical": 0, "high": 1, "medium": 2, "low": 3}.get(
            c.get("escalation_priority", "low"), 4
        )
    )
    if not esc:
        return "*No escalated calls.*"
    out = []
    for c in esc[:20]:
        out.append(
            f"**{c['id'][:8]}**  [{c.get('escalation_priority', 'low').upper()}]  "
            f"{c.get('intent', '—')}  q={c.get('quality_score', 0):.0f}  "
            f"sent={c.get('sentiment_score', 0):+.2f}\n> {c.get('escalation_reason', '—')}"
        )
    return "\n\n".join(out)


def handle_play_transcript(call_id):
    if not call_id:
        return "", ""
    call = get_call(settings, call_id)
    if not call:
        return "", ""
    text = call.get("transcript", "") or ""
    segs = call.get("segments", []) or []
    seg_md = "\n\n".join(
        f"**[{s.get('start', 0):.1f}s–{s.get('end', 0):.1f}s]**  {s.get('text', '')}" for s in segs[:50]
    )
    return text, seg_md


def handle_provider_info():
    chain = settings.chain_for()
    lines = [f"Primary: **{settings.primary_provider}**", "Chain: " + " → ".join(chain)]
    for p in chain:
        key_present = bool(settings.api_key_for(p))
        lines.append(f"• {p}: model=`{settings.model_for(p)}`  key={'✅' if key_present else '❌'}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
def build_app():
    with gr.Blocks(title=settings.app_name) as demo:
        gr.HTML(
            f"<div class='cc-header'><div class='cc-title'>🎙️ {settings.app_name}</div>"
            f"<div class='cc-sub'>AI-powered call QA triage pipeline · multi-LLM · guardrails · reports</div></div>"
        )

        with gr.Tabs():
            # ---- Tab 1: Intake & Analyze ----
            with gr.Tab("Analyze"):
                with gr.Row():
                    with gr.Column(scale=1):
                        gr.Markdown("### 🔐 CAPTCHA")
                        captcha_token = gr.State("")
                        captcha_challenge = gr.Textbox(
                            label="Your code", placeholder="click Generate", interactive=True
                        )
                        btn_new = gr.Button("🆕 New challenge", variant="secondary")
                        captcha_status = gr.Markdown("*Click “New challenge” to get a code.*")
                        btn_verify = gr.Button("✅ Verify CAPTCHA", variant="secondary")
                        call_id_state = gr.State("")
                        audio_input = gr.Audio(
                            label="Upload call audio", type="filepath", sources=["upload", "microphone"]
                        )
                        btn_analyze = gr.Button("▶️ Run analysis", variant="primary", interactive=False)
                    with gr.Column(scale=1):
                        gr.Markdown("### 📊 Result")
                        result_md = gr.Markdown("*Awaiting analysis…*")
                        overview = gr.Markdown("")
                        transcript_box = gr.Textbox(label="Transcript", lines=6, buttons=["copy"])
                        with gr.Row():
                            summary = gr.Textbox(
                                label="Summary & Resolution", lines=4, max_lines=8, buttons=["copy"]
                            )
                        key_points_md = gr.Markdown("")
                        guard_md = gr.Markdown("")
                        btn_report = gr.Button("📄 Generate PDF report", variant="secondary")
                        report_file = gr.File(label="Report", visible=True)
                        btn_report_json = gr.Button("⬇️ Download JSON", variant="secondary")
                        report_json_file = gr.File(label="JSON report", visible=True)

                btn_new.click(handle_new_challenge, outputs=[captcha_token, captcha_challenge])
                btn_verify.click(
                    handle_verify,
                    inputs=[captcha_token, captcha_challenge],
                    outputs=[captcha_status, btn_analyze],
                )
                btn_analyze.click(
                    handle_analyze,
                    inputs=[audio_input, captcha_token],
                    outputs=[
                        result_md,
                        overview,
                        transcript_box,
                        summary,
                        key_points_md,
                        guard_md,
                        call_id_state,
                    ],
                )
                btn_report.click(handle_report, inputs=[call_id_state], outputs=[report_file])
                btn_report_json.click(handle_report_json, inputs=[call_id_state], outputs=[report_json_file])

            # ---- Tab 2: Transcription ----
            with gr.Tab("Transcription"):
                with gr.Row():
                    with gr.Column(scale=1):
                        txt_audio = gr.Audio(label="Audio to transcribe", type="filepath", sources=["upload"])
                        btn_txt = gr.Button("Transcribe", variant="primary")
                    with gr.Column(scale=1):
                        txt_out = gr.Textbox(label="Transcript", lines=18, buttons=["copy"])
                btn_txt.click(
                    lambda f: (
                        ""
                        if not f
                        else __import__("workflow", fromlist=["run_pipeline"])
                        .run_pipeline(f, settings=settings)
                        .get("transcript", "")
                    ),
                    inputs=[txt_audio],
                    outputs=[txt_out],
                )

            # ---- Tab 3: Quality dashboard ----
            with gr.Tab("Quality"):
                gr.Markdown("### Aggregate")
                stats_md = gr.Markdown("*Loading…*")
                btn_refresh = gr.Button("🔄 Refresh", variant="secondary")
                btn_refresh.click(handle_stats, outputs=[stats_md])
                stats_md.value = handle_stats()

                gr.Markdown("### Per-call dimensions (last call)")
                last_call_dropdown = gr.Dropdown(
                    choices=[(c["id"][:8], c["id"]) for c in list_calls(settings, limit=20)],
                    label="Select a call",
                    interactive=True,
                )
                quality_dims_md = gr.Markdown(handle_quality_dimensions(""))
                last_call_dropdown.change(
                    handle_quality_dimensions,
                    inputs=[last_call_dropdown],
                    outputs=[quality_dims_md],
                )

            # ---- Tab 4: History ----
            with gr.Tab("History"):
                history_md = gr.Markdown("*Loading…*")
                btn_hist = gr.Button("🔄 Refresh history", variant="secondary")
                btn_hist.click(handle_history, inputs=[], outputs=[history_md])
                history_md.value = handle_history()

            # ---- Tab 4: Playback & transcript ----
            with gr.Tab("Transcript"):
                call_dropdown = gr.Dropdown(
                    choices=_recent_call_choices(), label="Select a call", interactive=True
                )
                play_text = gr.Textbox(label="Full transcript", lines=10, buttons=["copy"])
                play_seg = gr.Markdown("*Pick a call to view its transcript.*")
                call_dropdown.change(handle_playback, inputs=[call_dropdown], outputs=[play_text, play_seg])

            # ---- Tab 5: Escalation queue ----
            with gr.Tab("Escalation"):
                esc_md = gr.Markdown("*Loading…*")
                btn_esc = gr.Button("🔄 Refresh", variant="secondary")
                btn_esc.click(handle_escalation_queue, outputs=[esc_md])
                esc_md.value = handle_escalation_queue()

            # ---- Tab 6: Reports ----
            with gr.Tab("Reports"):
                gr.Markdown("### Batch portfolio report")
                btn_batch = gr.Button("📦 Generate batch PDF", variant="primary")
                batch_file = gr.File(label="Batch report", visible=False)
                btn_batch.click(handle_batch_report, outputs=[batch_file]).then(
                    lambda f: gr.update(visible=bool(f)), inputs=[batch_file], outputs=[batch_file]
                )
                btn_batch_json = gr.Button("⬇️ Download batch JSON", variant="secondary")
                batch_json_file = gr.File(label="Batch JSON report", visible=False)
                btn_batch_json.click(handle_batch_report_json, outputs=[batch_json_file]).then(
                    lambda f: gr.update(visible=bool(f)), inputs=[batch_json_file], outputs=[batch_json_file]
                )
                gr.Markdown("### Provider chain")
                provider_md = gr.Markdown(handle_provider_info())
                btn_prov = gr.Button("🔄 Refresh provider info", variant="secondary")
                btn_prov.click(handle_provider_info, outputs=[provider_md])

        return demo


def main():
    demo = build_app()
    demo.queue().launch(
        server_name="0.0.0.0", server_port=7860, share=False, theme=gr.themes.Soft(), css=CUSTOM_CSS
    )


if __name__ == "__main__":
    main()
