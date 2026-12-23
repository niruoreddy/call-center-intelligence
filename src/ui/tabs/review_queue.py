"""Review queue tab — supervisor decisions on calls awaiting review."""

import gradio as gr

from services.db import pending_review_calls
from ui.components import section_title
from ui.handlers.review_queue import handle_approve, handle_override, handle_review_queue
from ui.handlers.shared import settings


def _choices():
    """Dropdown options — full call ids (the handler looks them up by id)."""
    return [c["id"] for c in pending_review_calls(settings, limit=100)]


def _dropdown_choices():
    return gr.update(choices=_choices(), value=None)


def _decide(decision, call_id, reviewer):
    handler = handle_approve if decision == "approved" else handle_override
    outcome, queue = handler(call_id, reviewer)
    return outcome, _dropdown_choices(), queue


def build() -> None:
    with gr.Tab("👁 Review queue", id="review") as tab:
        gr.HTML(
            section_title(
                "Supervisor review",
                "Escalated calls wait here for a human. Approve releases them; Override records your own decision and releases them.",
            )
        )
        with gr.Row(equal_height=False):
            with gr.Column(scale=4, min_width=320):
                esc_select = gr.Dropdown(
                    label="Call to review", choices=_choices(), value=None, interactive=True
                )
                reviewer_input = gr.Textbox(label="Reviewer", placeholder="your name")
                with gr.Row():
                    btn_approve = gr.Button("✅ Approve", variant="primary")
                    btn_override = gr.Button("✏️ Override", variant="secondary")
                btn_refresh = gr.Button("🔄 Refresh", size="sm")
                outcome_md = gr.Markdown("")
            with gr.Column(scale=8, min_width=420):
                queue_html = gr.HTML(handle_review_queue())

        btn_approve.click(
            lambda cid, rv: _decide("approved", cid, rv),
            inputs=[esc_select, reviewer_input],
            outputs=[outcome_md, esc_select, queue_html],
        )
        btn_override.click(
            lambda cid, rv: _decide("override", cid, rv),
            inputs=[esc_select, reviewer_input],
            outputs=[outcome_md, esc_select, queue_html],
        )
        for trigger in (btn_refresh.click, tab.select):
            trigger(
                lambda: (_dropdown_choices(), handle_review_queue()),
                outputs=[esc_select, queue_html],
                show_progress="hidden",
            )
