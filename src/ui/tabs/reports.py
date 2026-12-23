"""Reports tab — batch reports + provider chain info."""

import gradio as gr

from ui.components import section_title
from ui.handlers.reports import handle_batch_report, handle_batch_report_json, handle_provider_info


def build() -> None:
    with gr.Tab("📄 Reports", id="reports") as tab:
        with gr.Row(equal_height=False):
            with gr.Column(scale=5, min_width=340):
                gr.HTML(
                    section_title("Batch portfolio report", "One PDF (or JSON) covering every analyzed call.")
                )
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
            with gr.Column(scale=7, min_width=420):
                gr.HTML(
                    section_title(
                        "LLM provider chain", "Tried in order; a failed provider falls through to the next."
                    )
                )
                provider_html = gr.HTML(handle_provider_info())
                btn_prov = gr.Button("🔄 Refresh provider info", variant="secondary", size="sm")
                btn_prov.click(handle_provider_info, outputs=[provider_html])
        tab.select(handle_provider_info, outputs=[provider_html], show_progress="hidden")
