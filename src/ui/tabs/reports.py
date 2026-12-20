"""Reports tab — batch reports + provider chain info."""

import gradio as gr

from ui.handlers.reports import handle_batch_report, handle_batch_report_json, handle_provider_info


def build():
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
