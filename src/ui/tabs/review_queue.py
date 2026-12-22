"""Review queue tab — supervisor decisions on calls awaiting review."""

import gradio as gr

from services.db import pending_review_calls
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
    with gr.Tab("Review queue"):
        gr.Markdown(
            "Calls the supervisor must review (status `pending_review`). "
            "Approve releases them; Override records a human decision and releases them."
        )
        esc_select = gr.Dropdown(
            label="Call to review",
            choices=_choices(),
            interactive=True,
        )
        reviewer_input = gr.Textbox(label="Reviewer", placeholder="name")
        btn_approve = gr.Button("Approve", variant="primary")
        btn_override = gr.Button("Override", variant="secondary")
        btn_refresh = gr.Button("Refresh")
        outcome_md = gr.Markdown(label="Outcome")
        queue_md = gr.Markdown(label="Pending review queue")

        btn_approve.click(
            lambda cid, rv: _decide("approved", cid, rv),
            inputs=[esc_select, reviewer_input],
            outputs=[outcome_md, esc_select, queue_md],
        )
        btn_override.click(
            lambda cid, rv: _decide("override", cid, rv),
            inputs=[esc_select, reviewer_input],
            outputs=[outcome_md, esc_select, queue_md],
        )
        btn_refresh.click(
            lambda: (_dropdown_choices(), handle_review_queue()),
            outputs=[esc_select, queue_md],
        )

        outcome_md.value = ""
        queue_md.value = handle_review_queue()
