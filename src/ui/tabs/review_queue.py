"""Tickets tab — the supervisor's desk. Every call held for review has a ticket here."""

import gradio as gr

from ui.components import section_title
from ui.handlers import review_queue as h
from ui.handlers.shared import settings  # noqa: F401 - the handlers read the same settings object


def _refresh(label, call_id):
    """(ticket dropdown, summary tiles, ticket list, detail) for the current view."""
    choices = h.ticket_choices(label)
    keep = call_id if call_id in {value for _, value in choices} else None
    return (
        gr.update(choices=choices, value=keep),
        h.summary_tiles(),
        h.handle_review_queue(label),
        h.handle_ticket_detail(keep),
    )


def build() -> None:
    with gr.Tab("🎫 Tickets", id="review") as tab:
        gr.HTML(
            section_title(
                "Supervisor tickets",
                "Every call held for review gets a ticket with a short brief. Take it, add notes, then approve or "
                "override — that releases the call and closes the ticket.",
            )
        )
        tiles = gr.HTML(h.summary_tiles())
        with gr.Row(equal_height=False):
            with gr.Column(scale=4, min_width=320):
                view = gr.Radio(h.FILTERS, value="Active", label="Show")
                pick = gr.Dropdown(
                    label="Ticket", choices=h.ticket_choices("Active"), value=None, interactive=True
                )
                reviewer = gr.Textbox(label="Your name", placeholder="e.g. Priya")
                note = gr.Textbox(
                    label="Note (optional)", lines=2, placeholder="What you checked, what you decided…"
                )
                with gr.Row():
                    btn_take = gr.Button("🙋 Take it", variant="secondary")
                    btn_note = gr.Button("💬 Add note", variant="secondary")
                with gr.Row():
                    btn_approve = gr.Button("✅ Approve", variant="primary")
                    btn_override = gr.Button("✏️ Override", variant="secondary")
                btn_refresh = gr.Button("🔄 Refresh", size="sm")
                outcome = gr.Markdown("")
            with gr.Column(scale=8, min_width=420):
                detail = gr.HTML(h.handle_ticket_detail(None))
                queue = gr.HTML(h.handle_review_queue("Active"))

        views = [pick, tiles, queue, detail]

        def act(handler, label, call_id, *args):
            message, _ = handler(call_id, *args)
            return (message, *_refresh(label, call_id))

        btn_take.click(
            lambda lb, cid, rv: act(h.handle_take, lb, cid, rv),
            inputs=[view, pick, reviewer],
            outputs=[outcome, *views],
        )
        btn_note.click(
            lambda lb, cid, rv, nt: (*act(h.handle_note, lb, cid, rv, nt), ""),
            inputs=[view, pick, reviewer, note],
            outputs=[outcome, *views, note],
        )
        btn_approve.click(
            lambda lb, cid, rv, nt: (*act(h.handle_approve, lb, cid, rv, nt), ""),
            inputs=[view, pick, reviewer, note],
            outputs=[outcome, *views, note],
        )
        btn_override.click(
            lambda lb, cid, rv, nt: (*act(h.handle_override, lb, cid, rv, nt), ""),
            inputs=[view, pick, reviewer, note],
            outputs=[outcome, *views, note],
        )
        pick.change(h.handle_ticket_detail, inputs=[pick], outputs=[detail], show_progress="hidden")
        for trigger in (view.change, btn_refresh.click, tab.select):
            trigger(_refresh, inputs=[view, pick], outputs=views, show_progress="hidden")
