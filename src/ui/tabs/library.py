"""Demo library tab — browse the sample calls, preview them, and batch-run a few."""

import gradio as gr

from services.samples import load_samples
from ui.components import section_title
from ui.handlers import library as lib


def build(captcha_session, side_stats, picker_dropdown) -> dict:
    samples = load_samples()
    with gr.Tab("🧪 Library", id="library"):
        gr.HTML(
            section_title(
                f"Demo library · {len(samples)} synthetic calls",
                "Every call is synthetic (generated speech, invented people). Click a row to preview it, then send it to Analyze.",
            )
        )
        with gr.Row():
            category = gr.Dropdown(lib.category_choices(samples), value="", label="Category", scale=3)
            query = gr.Textbox(
                label="Search", placeholder="refund, angry, pii, outage…", scale=3, max_lines=1
            )
            guard = gr.Dropdown(
                [
                    ("Any guard result", ""),
                    ("Clean", "none"),
                    ("PII redacted", "redacted"),
                    ("Blocked", "blocked"),
                ],
                value="",
                label="Guard",
                scale=2,
            )
        catalog = gr.Dataframe(
            value=lib.catalog_frame(),
            interactive=False,
            show_search="none",
            wrap=True,
            max_height=380,
            label="Click a row",
        )
        with gr.Row(equal_height=False):
            with gr.Column(scale=5, min_width=320):
                preview = gr.Audio(label="Preview", interactive=False, type="filepath")
                btn_send = gr.Button("➡️ Send to Analyze", variant="primary")
            with gr.Column(scale=7, min_width=420):
                detail = gr.HTML(lib.sample_card(None))

        gr.HTML(
            section_title(
                "Fill the dashboards",
                "Analyze several random samples in one go so Quality and History have data. Each call uses real LLM requests.",
            )
        )
        with gr.Row():
            n = gr.Slider(1, 20, value=5, step=1, label="How many calls", scale=4)
            batch_cat = gr.Dropdown(lib.category_choices(samples), value="", label="From category", scale=4)
            btn_batch = gr.Button("🚀 Analyze random calls", variant="secondary", scale=3)
        batch_out = gr.HTML("")

        for trigger in (category.change, query.submit, guard.change):
            trigger(
                lib.handle_catalog, inputs=[category, query, guard], outputs=[catalog], show_progress="hidden"
            )
        catalog.select(
            lib.handle_catalog_select,
            inputs=[category, query, guard],
            outputs=[picker_dropdown, preview, detail],
            show_progress="hidden",
        )
        btn_batch.click(
            lib.handle_batch, inputs=[n, batch_cat, captcha_session], outputs=[batch_out, side_stats]
        )
    return {"send": btn_send, "preview": preview}
