"""Assembles the Blocks page: sidebar, header and tabs, then wires the cross-tab events."""

import sys
from pathlib import Path

import gradio as gr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui import modes, sidebar
from ui.flow import FlowTracker, render_flow
from ui.handlers import library as lib
from ui.handlers.shared import settings
from ui.hero import hero_html
from ui.tabs import (
    analyze,
    architecture,
    history,
    library,
    quality,
    reports,
    review_queue,
    transcript,
    transcription,
)


def build_app():
    with gr.Blocks(title=settings.app_name, fill_width=True) as demo:
        captcha_session = gr.State("")
        arch_flow = gr.HTML(render_flow(FlowTracker(), show_log=False, uid="arch"), render=False)
        side = sidebar.build()
        gr.HTML(hero_html())
        with gr.Tabs(selected="analyze") as tabs:
            an = analyze.build(captcha_session, arch_flow, side["stats"])
            lb = library.build(captcha_session, side["stats"], side["picker"])
            arch_tab = architecture.build(arch_flow)
            quality.build()
            history.build()
            transcript.build()
            review_queue.build()
            reports.build()
            transcription_tab = transcription.build()

        # Operator / Debug: which parts of the page each mode shows (the rules live in ui/modes.py).
        saved_mode = gr.BrowserState(modes.DEFAULT, storage_key="cci_mode")
        debug_only = [arch_tab, transcription_tab, *an["debug_only"]]
        operator_only = an["operator_only"]

        open_tab = gr.State("")  # label of the tab the user is on (a Tabs component cannot be an input)
        debug_tab_labels = {arch_tab.label, transcription_tab.label}

        def remember_tab(evt: gr.SelectData):
            return evt.value

        def on_mode(mode, current_tab):
            ups = modes.apply(mode, current_tab, debug_tab_labels, len(debug_only), len(operator_only))
            return (*ups, modes.normalize(mode))

        tabs.select(remember_tab, outputs=[open_tab], show_progress="hidden")
        side["mode"].change(
            on_mode,
            inputs=[side["mode"], open_tab],
            outputs=[side["mode_hint"], tabs, *debug_only, *operator_only, saved_mode],
            show_progress="hidden",
        )
        demo.load(
            lambda saved: modes.normalize(saved),
            inputs=[saved_mode],
            outputs=[side["mode"]],
            show_progress="hidden",
        )

        if an["new_captcha"]:  # issue the first CAPTCHA image as soon as the page opens
            fn, outs = an["new_captcha"]
            demo.load(fn, outputs=outs, show_progress="hidden")

        # Cross-component wiring: "load a sample into the Analyze tab" from the sidebar and the library.
        side["load"].click(
            lib.handle_load, inputs=[side["picker"]], outputs=[an["audio"], tabs], show_progress="hidden"
        )
        lb["send"].click(
            lib.handle_load, inputs=[side["picker"]], outputs=[an["audio"], tabs], show_progress="hidden"
        )
    return demo
