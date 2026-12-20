"""Transcript tab — playback of a past call."""

import gradio as gr

from ui.handlers.shared import recent_call_choices
from ui.handlers.transcript import handle_playback


def build():
    with gr.Tab("Transcript"):
        call_dropdown = gr.Dropdown(choices=recent_call_choices(), label="Select a call", interactive=True)
        play_text = gr.Textbox(label="Full transcript", lines=10, buttons=["copy"])
        play_seg = gr.Markdown("*Pick a call to view its transcript.*")
        call_dropdown.change(handle_playback, inputs=[call_dropdown], outputs=[play_text, play_seg])
