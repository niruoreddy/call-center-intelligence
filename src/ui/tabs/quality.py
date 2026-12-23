"""Quality tab — dashboard, call health board, per-call QA breakdown."""

import gradio as gr

from services.db import list_calls
from ui.components import section_title
from ui.handlers.quality import BOARD_FILTERS, handle_health_board, handle_quality_dimensions, handle_stats
from ui.handlers.shared import recent_call_choices


def _refresh(flt):
    return handle_stats(), handle_health_board(flt), gr.update(choices=recent_call_choices(50))


def build() -> None:
    with gr.Tab("📊 Quality", id="quality") as tab:
        gr.HTML(
            section_title(
                "Quality dashboard", "Averages across every analyzed call, and which calls need you."
            )
        )
        stats = gr.HTML(handle_stats())
        with gr.Row():
            btn_refresh = gr.Button("🔄 Refresh", variant="secondary", size="sm", scale=0, min_width=120)
        gr.HTML(section_title("Call health board", "Calls grouped by how worried you should be."))
        flt = gr.Radio(BOARD_FILTERS, value="All", label="Show")
        board = gr.HTML(handle_health_board("All"))
        gr.HTML(
            section_title(
                "Inspect one call", "Pick a call to see its five weighted QA dimensions and compliance flags."
            )
        )
        picker = gr.Dropdown(choices=recent_call_choices(50), value=None, label="Call", interactive=True)
        dims = gr.HTML(handle_quality_dimensions(""))

        for trigger in (btn_refresh.click, tab.select):
            trigger(_refresh, inputs=[flt], outputs=[stats, board, picker], show_progress="hidden")
        flt.change(handle_health_board, inputs=[flt], outputs=[board], show_progress="hidden")
        picker.change(handle_quality_dimensions, inputs=[picker], outputs=[dims], show_progress="hidden")
        _ = list_calls  # imported for monkeypatch-friendly module attribute in tests
