"""Analyze tab — CAPTCHA gate + audio upload + result panel + reports."""

import gradio as gr

from ui.handlers.analyze import (
    handle_analyze,
    handle_new_challenge,
    handle_report,
    handle_report_json,
    handle_verify,
)


def build():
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
                    summary = gr.Textbox(label="Summary & Resolution", lines=4, max_lines=8, buttons=["copy"])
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
