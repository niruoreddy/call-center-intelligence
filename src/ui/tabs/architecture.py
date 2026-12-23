"""Architecture tab — the whole pipeline, live while a call runs, plus how each stage works."""

import gradio as gr

from ui.components import card, esc, pill, section_title, table
from ui.handlers.shared import settings

STAGES = [
    (
        "Intake & guard",
        "CODE",
        "Checks format and size, scans for prompt-injection and PII, and decides whether to go on.",
        "A high-severity finding stops the call before any LLM is used; it is saved as blocked.",
    ),
    (
        "Transcribe",
        "faster-whisper",
        "Turns speech into text with timestamps and speaker turns, on this machine (offline). Results are cached by audio hash.",
        "No speech → saved as no-speech. An error → saved as failed.",
    ),
    (
        "Intent · Sentiment · Summarize",
        "LLM chain",
        "Classify what the customer wants, how they feel (−1…+1), and write the summary and key points.",
        "A failing step falls back to a neutral default and records the error — the pipeline keeps going.",
    ),
    (
        "Quality score",
        "LLM + CODE",
        "The LLM judges five weighted dimensions and flags compliance issues; the final score is computed in code.",
        "A missing or invalid dimension is re-asked once, then set to a neutral 50 and marked “QA incomplete”.",
    ),
    (
        "Escalation",
        "LLM + RULES",
        "Decides whether the call needs escalation, its priority and queue; rules can raise the priority.",
        "Critical compliance findings route the call to supervisor review.",
    ),
    (
        "Supervisor review",
        "HUMAN",
        "A person approves or overrides before the call is released.",
        "Decisions are written to the audit log.",
    ),
    ("Save call", "SQLite", "Stores the call, segments and audit trail with personal data redacted.", "—"),
]


def _stage_table() -> str:
    rows = [[f"<b>{esc(n)}</b>", pill(k, "info"), esc(d), esc(f)] for n, k, d, f in STAGES]
    return table(["Stage", "Engine", "What it does", "If it goes wrong"], rows)


def _chain_card() -> str:
    chain = settings.chain_for()
    chips = " → ".join(pill(p, "info") for p in chain)
    return card(
        "LLM provider chain",
        f"<div>{chips}</div><div class='cc-muted' style='margin-top:8px'>For each provider the main model is tried, then its fallback model, "
        "with exponential backoff on transient errors; only then does the call move to the next provider. "
        "Every attempt is recorded with the call.</div>",
        "🔗",
    )


def build(arch_flow) -> gr.Tab:
    """Debug-mode tab (hidden until the mode switch turns it on)."""
    with gr.Tab("🧭 Architecture", id="architecture", visible=False) as tab:
        gr.HTML(
            section_title(
                "How a call flows through the system",
                "This is the live pipeline. Run a call on the Analyze tab and each stage lights up here too.",
            )
        )
        arch_flow.render()
        gr.HTML(_chain_card())
        gr.HTML(section_title("Stage by stage"))
        gr.HTML(_stage_table())
        gr.HTML(
            card(
                "What stays on this machine",
                "Speech-to-text runs locally. Only redacted transcript text is sent to the LLM providers, and personal data is redacted again before anything is stored.",
                "🔒",
            )
        )
    return tab
