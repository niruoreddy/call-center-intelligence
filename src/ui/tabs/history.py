"""History tab — every call, colour-coded, filterable."""

import gradio as gr

from ui.components import section_title
from ui.handlers.history import FILTERS, handle_history


def build() -> None:
    with gr.Tab("🕘 History", id="history") as tab:
        gr.HTML(
            section_title(
                "Call history",
                "Newest first. The coloured edge shows call health: red needs attention, orange watch, green healthy.",
            )
        )
        with gr.Row():
            flt = gr.Radio(FILTERS, value="All", label="Show", scale=5)
            btn = gr.Button("🔄 Refresh", variant="secondary", scale=0, min_width=120)
        table = gr.HTML(handle_history("All"))
        for trigger in (btn.click, flt.change, tab.select):
            trigger(handle_history, inputs=[flt], outputs=[table], show_progress="hidden")
