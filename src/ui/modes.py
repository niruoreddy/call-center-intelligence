"""The two ways to use the app.

Operator  everyday use — run calls, review escalations, browse history and reports, try the features.
Debug     everything Operator has, plus the whole pipeline step by step: the live flowchart, what every
          stage returned, expected-vs-actual for sample calls, the raw state, and the Architecture and
          Transcription tabs.

This file only decides what each mode shows; ``shell.py`` wires it to the page.
"""

import gradio as gr

OPERATOR = "operator"
DEBUG = "debug"
DEFAULT = OPERATOR
CHOICES = [("🧑‍💼 Operator", OPERATOR), ("🛠️ Debug", DEBUG)]

_HINT = {
    OPERATOR: "Run calls, review escalations, browse history and reports.",
    DEBUG: "Every pipeline stage is shown live with what it returned. Extra tabs: Architecture, Transcription.",
}


def normalize(mode) -> str:
    return DEBUG if mode == DEBUG else OPERATOR


def is_debug(mode) -> bool:
    return normalize(mode) == DEBUG


def hint_html(mode) -> str:
    return f"<div class='cc-mode-hint'>{_HINT[normalize(mode)]}</div>"


def apply(mode, open_tab, debug_tab_labels, n_debug: int, n_operator: int) -> tuple:
    """Updates for: the hint, the tab selection, ``n_debug`` debug-only parts, ``n_operator`` operator-only parts.

    ``open_tab`` is the label of the tab the user is on and ``debug_tab_labels`` the labels of the tabs that
    only exist in Debug mode: switching back to Operator from one of those moves you to Analyze instead of
    leaving a blank page.
    """
    debug = is_debug(mode)
    tab = gr.update(selected="analyze") if (not debug and open_tab in debug_tab_labels) else gr.update()
    return (
        hint_html(mode),
        tab,
        *[gr.update(visible=debug) for _ in range(n_debug)],
        *[gr.update(visible=not debug) for _ in range(n_operator)],
    )
