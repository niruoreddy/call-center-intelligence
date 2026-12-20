"""Quality tab — aggregate stats + per-call dimensions."""

import gradio as gr

from services.db import list_calls
from ui.handlers.quality import handle_quality_dimensions, handle_stats
from ui.handlers.shared import settings


def build():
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
