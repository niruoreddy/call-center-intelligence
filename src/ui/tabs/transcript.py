"""Transcript tab — read back a past call as a conversation."""

import gradio as gr

from ui.components import section_title
from ui.handlers.shared import recent_call_choices
from ui.handlers.transcript import handle_playback


def build() -> None:
    with gr.Tab("💬 Transcript", id="transcript") as tab:
        gr.HTML(
            section_title(
                "Transcript", "Read a call back as a conversation, with speaker turns and timestamps."
            )
        )
        call_dropdown = gr.Dropdown(
            choices=recent_call_choices(), value=None, label="Select a call", interactive=True
        )
        chat = gr.HTML(handle_playback("")[1])
        with gr.Accordion("Plain text (copy)", open=False):
            play_text = gr.Textbox(label="Full transcript", lines=8, buttons=["copy"])
        call_dropdown.change(
            lambda cid: handle_playback(cid)[::-1],
            inputs=[call_dropdown],
            outputs=[chat, play_text],
            show_progress="hidden",
        )
        tab.select(
            lambda: gr.update(choices=recent_call_choices()), outputs=[call_dropdown], show_progress="hidden"
        )
