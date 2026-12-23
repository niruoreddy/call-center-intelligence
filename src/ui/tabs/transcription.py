"""Transcription tab — speech-to-text on its own."""

import gradio as gr

from ui.components import section_title
from ui.handlers.transcription import handle_transcription


def build() -> gr.Tab:
    """Debug-mode tab (hidden until the mode switch turns it on)."""
    with gr.Tab("📝 Transcription", id="transcription", visible=False) as tab:
        gr.HTML(section_title("Transcription only", "Just speech-to-text — no analysis, no LLM calls."))
        with gr.Row(equal_height=False):
            with gr.Column(scale=4, min_width=320):
                txt_audio = gr.Audio(label="Audio to transcribe", type="filepath", sources=["upload"])
                btn_txt = gr.Button("📝 Transcribe", variant="primary")
            with gr.Column(scale=8, min_width=420):
                txt_out = gr.Textbox(label="Transcript", lines=16, buttons=["copy"])
        btn_txt.click(handle_transcription, inputs=[txt_audio], outputs=[txt_out])
    return tab
