"""Handlers for the Analyze tab: CAPTCHA, the live-streaming pipeline run, single-call reports."""

import logging

import gradio as gr

from services.captcha import challenge_image, is_verified, new_challenge, verify_challenge
from services.db import get_call
from services.reports import export_call_json, generate_report
from ui import render
from ui.components import esc
from ui.flow import FlowTracker, render_flow, render_progress, render_state, render_trace
from ui.handlers.debug_checks import HINT as EXPECT_HINT
from ui.handlers.debug_checks import render_expected
from ui.handlers.shared import settings, sidebar_stats
from workflow import run_pipeline_stream

log = logging.getLogger(__name__)

NO_RESULT = ("",) * 6  # banner, kpis, overview, transcript, qa, guard

# The order of the values handle_analyze_stream yields. tabs/analyze.py builds its ``outputs`` list from
# these names, so the handler and the page cannot drift apart.
OUTPUT_ORDER = (
    "flow",  # full flowchart on the Analyze tab (Debug)
    "arch_flow",  # the same flowchart on the Architecture tab (Debug)
    "progress",  # compact stage chips (Operator)
    "banner",
    "kpis",
    "overview",
    "transcript",
    "qa",
    "guard",
    "trace",  # what each stage returned (Debug)
    "expect",  # expected vs actual for demo samples (Debug)
    "raw",  # the full state (Debug)
    "call_id",
    "stats",  # sidebar live stats
)


def named(outputs: tuple) -> dict:
    """The tuple handle_analyze_stream yields, as ``{name: value}`` (for tests and debugging)."""
    return dict(zip(OUTPUT_ORDER, outputs, strict=True))


def handle_new_challenge():
    ch = new_challenge()
    return ch.token, ch.challenge


def handle_verify(token, answer):
    if not answer:
        return "⚠️ Please enter the CAPTCHA code.", gr.update(visible=True, interactive=False)
    ok = verify_challenge(token, answer)
    if ok:
        return "✅ CAPTCHA verified — you may analyze calls.", gr.update(visible=True, interactive=True)
    return "❌ Incorrect CAPTCHA. Please try again.", gr.update(visible=True, interactive=False)


def handle_new_captcha():
    """(token, distorted PIL image). The challenge text itself never reaches the browser."""
    ch = new_challenge()
    return ch.token, challenge_image(ch.token)


def handle_verify_captcha(token, answer):
    """(ok, message). The challenge is single-use: a wrong answer needs a fresh image."""
    if not (answer or "").strip():
        return False, "Type the characters shown in the image."
    if verify_challenge(token, answer):
        return True, "Verified — you can analyze calls for the next 30 minutes."
    return False, "That was not right (or the code expired). A new image has been issued."


def captcha_passed(session_token) -> bool:
    """Server-side gate used before any analysis: is this session's CAPTCHA currently verified?"""
    return (not settings.captcha_enabled) or is_verified(session_token or "")


def result_views(result: dict) -> tuple:
    """(banner, kpis, overview, transcript, qa, guard) HTML for a finished call."""
    status = result.get("status", "pending")
    held = [f"Ticket {result['ticket_ref']}"] if result.get("ticket_ref") else []
    if status == "pending_review" and result.get("review_reason"):
        held.append(str(result["review_reason"]))
    return (
        render.banner(status, result.get("call_id", ""), esc(" · ".join(held))),
        render.kpis(result),
        render.overview(result),
        render.transcript(result),
        render.qa(result),
        render.guard(result),
    )


def _msg(kind: str, text: str) -> str:
    icon = {"bad": "❌", "warn": "⚠️", "info": "ℹ️"}[kind]
    return f"<div class='cc-banner cc-{kind}'><span class='cc-banner-i'>{icon}</span><span>{esc(text)}</span></div>"


def _emit(
    tracker: FlowTracker,
    views: tuple,
    call_id: str = "",
    stats: str | None = None,
    state: dict | None = None,
    audio_path=None,
):
    """The tuple of outputs wired to the Analyze tab, in the order ``tabs/analyze.py`` lists them.

    The same data feeds both modes: Operator shows ``progress``; Debug shows the flowcharts
    (here and on the Architecture tab), the step trace, expected-vs-actual and the raw state.
    """
    finished = bool(state) and tracker.finished
    return (
        render_flow(tracker, uid="main"),
        render_flow(tracker, uid="arch"),
        render_progress(tracker),
        *views,
        render_trace(tracker),
        render_expected(audio_path, state) if finished else EXPECT_HINT,
        render_state(state),
        call_id,
        stats if stats is not None else gr.update(),
    )


def handle_analyze_stream(audio_path, captcha_session=""):
    """Run the pipeline and stream progress as each node starts and finishes."""
    if not captcha_passed(captcha_session):
        yield _emit(FlowTracker(), (_msg("warn", "Verify the CAPTCHA first (step 1)."), *NO_RESULT[1:]))
        return
    if not audio_path:
        yield _emit(
            FlowTracker(),
            (_msg("warn", "Choose or upload an audio file first (step 2)."), *NO_RESULT[1:]),
        )
        return

    log.info("analysis started: %s", audio_path)
    tracker = FlowTracker()
    tracker.begin()
    working = (_msg("info", "Analyzing…"), *NO_RESULT[1:])
    yield _emit(tracker, working)
    state: dict = {}
    try:
        for node, update, state in run_pipeline_stream(audio_path, settings=settings):
            tracker.node_done(node, update, state)
            yield _emit(tracker, working, state.get("call_id", ""), state=state)
    except Exception as exc:  # noqa: BLE001
        log.exception("analysis failed for %s", audio_path)
        tracker.fail(str(exc))
        yield _emit(tracker, (_msg("bad", f"Pipeline error: {exc}"), *NO_RESULT[1:]), state=state)
        return
    tracker.finish()
    yield _emit(
        tracker,
        result_views(state),
        state.get("call_id", ""),
        sidebar_stats(),
        state=state,
        audio_path=audio_path,
    )


def handle_report(call_id):
    if not call_id:
        return None
    call = get_call(settings, call_id)
    if not call:
        return None
    return str(generate_report(call, settings))


def handle_report_json(call_id):
    if not call_id:
        return None
    try:
        return str(export_call_json(call_id, settings=settings))
    except Exception:  # noqa: BLE001
        return None
