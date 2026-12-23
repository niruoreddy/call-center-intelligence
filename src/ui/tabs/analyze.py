"""Analyze tab — verify, pick audio, watch the live pipeline, read the result."""

import gradio as gr

from ui.components import section_title
from ui.flow import FlowTracker, render_flow, render_progress, render_state, render_trace
from ui.handlers.analyze import (
    OUTPUT_ORDER,
    handle_analyze_stream,
    handle_new_captcha,
    handle_report,
    handle_report_json,
    handle_verify_captcha,
)
from ui.handlers.debug_checks import HINT as EXPECT_HINT
from ui.handlers.shared import settings


def _status(ok: bool, msg: str) -> str:
    tone = "ok" if ok else "warn"
    icon = "✅" if ok else "⚠️"
    return f"<div class='cc-banner cc-{tone}' style='margin:0'><span class='cc-banner-i'>{icon}</span><span>{msg}</span></div>"


def _new_code():
    token, image = handle_new_captcha()
    return (
        token,
        gr.update(value=image, visible=True),
        gr.update(value="", visible=True),
        "",
        gr.update(interactive=False),
        "",
    )


def _verify(token, answer):
    ok, msg = handle_verify_captcha(token, answer)
    if ok:
        return (
            "",
            gr.update(value=None, visible=False),
            gr.update(value="", visible=False),
            _status(True, msg),
            gr.update(interactive=True),
            token,
        )
    new_token, image = handle_new_captcha()  # the old challenge is spent
    return (
        new_token,
        gr.update(value=image, visible=True),
        gr.update(value="", visible=True),
        _status(False, msg),
        gr.update(interactive=False),
        "",
    )


def build(captcha_session, arch_flow, side_stats) -> dict:
    with gr.Tab("🎙️ Analyze", id="analyze"):
        captcha_on = settings.captcha_enabled
        with gr.Row(equal_height=False):
            with gr.Column(scale=4, min_width=340):
                if captcha_on:
                    gr.HTML(
                        section_title("1 · Verify you're human", "Required before a call can be analyzed.")
                    )
                    token = gr.State("")
                    code_img = gr.Image(
                        label="Type the characters you see",
                        type="pil",
                        interactive=False,
                        height=96,
                        buttons=[],
                    )
                    answer = gr.Textbox(
                        label="Characters", placeholder="6 characters, not case-sensitive", max_lines=1
                    )
                    with gr.Row():
                        btn_new = gr.Button("🔄 New image", variant="secondary", size="sm")
                        btn_verify = gr.Button("✅ Verify", variant="secondary", size="sm")
                    captcha_status = gr.HTML("")
                gr.HTML(
                    section_title(
                        "2 · Choose the call audio",
                        "Record with your microphone, upload a file, or load a sample from the left sidebar.",
                    )
                )
                audio_input = gr.Audio(label="Call audio", type="filepath", sources=["microphone", "upload"])
                gr.HTML(section_title("3 · Run"))
                btn_analyze = gr.Button(
                    "▶️ Run analysis", variant="primary", size="lg", interactive=not captcha_on
                )
            with gr.Column(scale=8, min_width=520):
                # Operator mode: one row of stage chips.  Debug mode: the full flowchart instead.
                progress = gr.HTML(render_progress(FlowTracker()))
                with gr.Column(visible=False) as debug_flow:
                    flow = gr.HTML(render_flow(FlowTracker(), show_log=False))
                banner = gr.HTML("")
                kpis = gr.HTML("")
                call_id_state = gr.State("")
                with gr.Tabs():
                    with gr.Tab("Overview"):
                        overview = gr.HTML("")
                    with gr.Tab("Transcript"):
                        transcript = gr.HTML("")
                    with gr.Tab("Quality"):
                        qa = gr.HTML("")
                    with gr.Tab("Guard"):
                        guard = gr.HTML("")
                    with gr.Tab("Steps", visible=False, id="dbg-steps") as tab_steps:
                        trace = gr.HTML(render_trace(FlowTracker()))
                    with gr.Tab("Expected", visible=False, id="dbg-expect") as tab_expect:
                        expect = gr.HTML(EXPECT_HINT)
                    with gr.Tab("State", visible=False, id="dbg-raw") as tab_raw:
                        raw = gr.HTML(render_state(None))
                    with gr.Tab("Export"):
                        with gr.Row():
                            btn_report = gr.Button("📄 PDF report", variant="secondary")
                            btn_json = gr.Button("⬇️ JSON", variant="secondary")
                        report_file = gr.File(label="Report", visible=True)
                        report_json_file = gr.File(label="JSON report", visible=True)

        if captcha_on:
            outs = [token, code_img, answer, captcha_status, btn_analyze, captcha_session]
            btn_new.click(_new_code, outputs=outs)
            btn_verify.click(_verify, inputs=[token, answer], outputs=outs)
            answer.submit(_verify, inputs=[token, answer], outputs=outs)
        parts = {
            "flow": flow,
            "arch_flow": arch_flow,
            "progress": progress,
            "banner": banner,
            "kpis": kpis,
            "overview": overview,
            "transcript": transcript,
            "qa": qa,
            "guard": guard,
            "trace": trace,
            "expect": expect,
            "raw": raw,
            "call_id": call_id_state,
            "stats": side_stats,
        }
        btn_analyze.click(
            handle_analyze_stream,
            inputs=[audio_input, captcha_session],
            outputs=[parts[name] for name in OUTPUT_ORDER],
            show_progress="hidden",
        )
        btn_report.click(handle_report, inputs=[call_id_state], outputs=[report_file])
        btn_json.click(handle_report_json, inputs=[call_id_state], outputs=[report_json_file])
    return {
        "audio": audio_input,
        "debug_only": [debug_flow, tab_steps, tab_expect, tab_raw],  # shown only in Debug mode
        "operator_only": [progress],  # shown only in Operator mode
        "new_captcha": (_new_code, [token, code_img, answer, captcha_status, btn_analyze, captcha_session])
        if captcha_on
        else None,
    }
