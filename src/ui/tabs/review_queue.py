"""Escalation queue tab — supervisor review queue."""

import gradio as gr

from ui.handlers.review_queue import handle_escalation_queue


def build():
    with gr.Tab("Escalation"):
        esc_md = gr.Markdown("*Loading…*")
        btn_esc = gr.Button("🔄 Refresh", variant="secondary")
        btn_esc.click(handle_escalation_queue, outputs=[esc_md])
        esc_md.value = handle_escalation_queue()
