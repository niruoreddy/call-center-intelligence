"""Transcription tab — upload + transcript."""

import gradio as gr

from ui.handlers.transcription import handle_transcription


def build():
    with gr.Tab("Transcription"):
        with gr.Row():
            with gr.Column(scale=1):
                txt_audio = gr.Audio(label="Audio to transcribe", type="filepath", sources=["upload"])
                btn_txt = gr.Button("Transcribe", variant="primary")
            with gr.Column(scale=1):
                txt_out = gr.Textbox(label="Transcript", lines=18, buttons=["copy"])
        btn_txt.click(handle_transcription, inputs=[txt_audio], outputs=[txt_out])
