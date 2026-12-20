"""History tab — recent calls."""

import gradio as gr

from ui.handlers.history import handle_history


def build():
    with gr.Tab("History"):
        history_md = gr.Markdown("*Loading…*")
        btn_hist = gr.Button("🔄 Refresh history", variant="secondary")
        btn_hist.click(handle_history, inputs=[], outputs=[history_md])
        history_md.value = handle_history()
