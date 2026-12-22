"""Gradio entrypoint — thin launcher. Tabs live in ui/tabs, handlers in ui/handlers."""

import sys
from pathlib import Path

import gradio as gr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.handlers.shared import settings
from ui.style import CUSTOM_CSS
from ui.tabs import analyze, history, quality, reports, review_queue, transcript, transcription


def build_app():
    with gr.Blocks(title=settings.app_name) as demo:
        gr.HTML(
            f"<div class='cc-header'><div class='cc-title'>🎙️ {settings.app_name}</div>"
            f"<div class='cc-sub'>AI-powered call QA triage pipeline · multi-LLM · guardrails · reports</div></div>"
        )
        with gr.Tabs():
            analyze.build()
            transcription.build()
            quality.build()
            history.build()
            transcript.build()
            review_queue.build()
            reports.build()
    return demo


def main():
    demo = build_app()
    demo.queue().launch(
        server_name="0.0.0.0", server_port=7860, share=False, theme=gr.themes.Soft(), css=CUSTOM_CSS
    )


if __name__ == "__main__":
    main()
