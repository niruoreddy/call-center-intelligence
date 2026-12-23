"""Left sidebar — the demo sample picker and live stats, visible on every tab."""

import gradio as gr

from services.samples import load_samples
from ui import modes
from ui.components import section_title
from ui.handlers import library as lib
from ui.handlers.shared import sidebar_stats


def build() -> dict:
    samples = load_samples()
    with gr.Sidebar(open=True, width=310, position="left"):
        mode = gr.Radio(modes.CHOICES, value=modes.DEFAULT, label="Mode", elem_classes=["cc-mode"])
        mode_hint = gr.HTML(modes.hint_html(modes.DEFAULT))
        gr.HTML("<div class='cc-side-brand'>🧪 Demo samples</div>")
        if not samples:
            gr.HTML(
                "<div class='cc-muted'>No sample library found. Set SAMPLES_DIR or run scripts/generate_samples.py.</div>"
            )
        category = gr.Dropdown(
            lib.category_choices(samples), value="", label="Category", interactive=bool(samples)
        )
        choices = lib.sample_choices("", samples)
        picker = gr.Dropdown(
            choices, value=choices[0][1] if choices else None, label="Sample call", interactive=bool(samples)
        )
        preview = gr.Audio(label="Preview", interactive=False, type="filepath", value=None)
        info = gr.HTML(lib.sample_card(None))
        with gr.Row():
            btn_random = gr.Button("🎲 Random", size="sm")
            btn_load = gr.Button("➡️ Load into Analyze", variant="primary", size="sm")
        gr.HTML(section_title("Live stats"))
        stats = gr.HTML(sidebar_stats())

        category.change(lib.handle_category, inputs=[category], outputs=[picker], show_progress="hidden")
        picker.change(lib.handle_pick, inputs=[picker], outputs=[preview, info], show_progress="hidden")
        btn_random.click(
            lib.handle_random, inputs=[category], outputs=[picker, preview, info], show_progress="hidden"
        )
    return {"picker": picker, "load": btn_load, "stats": stats, "mode": mode, "mode_hint": mode_hint}
