"""Handlers for the demo sample library (sidebar picker, Demo library tab, batch runner)."""

from __future__ import annotations

import gradio as gr

from services.samples import (
    categories,
    category_label,
    filter_samples,
    get_sample,
    load_samples,
    pick_random,
)
from ui.components import (
    empty_state,
    esc,
    guard_pill,
    pill,
    priority_pill,
    quality_bar,
    sentiment_pill,
    status_pill,
    table,
)
from ui.handlers.shared import settings, sidebar_stats
from workflow import run_pipeline

SENT_SCORE = {"negative": -0.7, "neutral": 0.0, "positive": 0.7}
QUALITY_TONE = {"poor": "bad", "fair": "warn", "good": "ok"}
GUARD_LABEL = {"none": ("clean", "ok"), "redacted": ("PII redacted", "warn"), "blocked": ("blocked", "bad")}


def category_choices(samples=None):
    samples = samples if samples is not None else load_samples()
    return [(f"All samples ({len(samples)})", "")] + [
        (f"{category_label(c)} ({n})", c) for c, n in categories(samples)
    ]


def sample_choices(category: str = "", samples=None):
    samples = samples if samples is not None else load_samples()
    return [(f"{s['id']} · {s['title']}", s["id"]) for s in filter_samples(samples, category=category)]


def expect_pills(s: dict) -> str:
    e = s.get("expect", {})
    sent = e.get("sentiment", "neutral")
    g_label, g_tone = GUARD_LABEL.get(e.get("guard", "none"), ("clean", "ok"))
    return " ".join(
        [
            pill(str(e.get("intent", "other")).replace("_", " "), "info", "🎯"),
            pill(sent, {"negative": "bad", "positive": "ok"}.get(sent, "muted"), "💬"),
            pill(
                "escalates" if e.get("escalate") else "no escalation",
                "warn" if e.get("escalate") else "muted",
                "⬆",
            ),
            pill(g_label, g_tone, "🛡"),
            pill(
                f"{e.get('quality', 'fair')} quality",
                QUALITY_TONE.get(e.get("quality", "fair"), "muted"),
                "⭐",
            ),
        ]
    )


def _script_html(transcript: str) -> str:
    bubbles = []
    for line in (transcript or "").splitlines():
        who, _, text = line.partition(": ")
        cls = "agent" if who == "Agent" else "cust" if who == "Customer" else "other"
        bubbles.append(
            f"<div class='cc-bub {cls}'><small>{esc(who)}</small>{esc(text)}</div>"
            if text
            else f"<div class='cc-bub other'>{esc(line)}</div>"
        )
    return f"<div class='cc-chat' style='max-height:340px'>{''.join(bubbles)}</div>"


def sample_card(s: dict | None, with_script: bool = False) -> str:
    if not s:
        return "<div class='cc-muted'>Pick a sample to see what it is and what to look for.</div>"
    tags = " ".join(pill(t, "muted") for t in s.get("tags", []))
    body = (
        f"<div class='cc-sample-t'>{esc(s['title'])} <span class='cc-muted'>· {esc(s['id'])} · {s.get('duration', 0):.0f}s</span></div>"
        f"<div>{esc(s['scenario'])}</div>"
        f"<div class='cc-muted' style='margin-top:8px'>Typical outcome</div><div class='cc-pills'>{expect_pills(s)}</div>"
        f"<div class='cc-pills' style='margin-top:6px'>{tags}</div>"
    )
    script = (
        f"<div class='cc-muted' style='margin-top:10px'>Script (what is spoken)</div>{_script_html(s.get('transcript', ''))}"
        if with_script
        else ""
    )
    return f"<div class='cc-sample'>{body}{script}</div>"


def handle_pick(sample_id):
    """(audio path for preview, detail card)."""
    s = get_sample(sample_id) if sample_id else None
    return (s["audio_path"] if s else None), sample_card(s, with_script=False)


def handle_category(category):
    choices = sample_choices(category or "")
    return gr.update(choices=choices, value=choices[0][1] if choices else None)


def handle_random(category):
    pool = filter_samples(load_samples(), category=category or "")
    if not pool:
        return gr.update(), None, sample_card(None)
    s = pick_random(pool, 1)[0] if len(pool) > 1 else pool[0]
    return gr.update(value=s["id"]), s["audio_path"], sample_card(s)


def handle_load(sample_id):
    """(audio path for the Analyze tab, selected tab id)."""
    s = get_sample(sample_id) if sample_id else None
    if not s:
        return gr.update(), gr.update()
    return s["audio_path"], gr.update(selected="analyze")


# --------------------------------------------------------------------------- catalog table
def catalog_rows(category="", query="", guard=""):
    return filter_samples(load_samples(), category=category or "", query=query, guard=guard or "")


def catalog_frame(category="", query="", guard=""):
    """A pandas Styler for the catalog (colour by expected sentiment / guard)."""
    import pandas as pd

    rows = catalog_rows(category, query, guard)
    df = pd.DataFrame(
        [
            {
                "ID": s["id"],
                "Title": s["title"],
                "Category": category_label(s["category"]),
                "Sentiment": s["expect"]["sentiment"],
                "Escalates": "yes" if s["expect"]["escalate"] else "no",
                "Guard": s["expect"]["guard"],
                "Quality": s["expect"]["quality"],
                "Length": f"{s.get('duration', 0):.0f}s",
            }
            for s in rows
        ],
        columns=["ID", "Title", "Category", "Sentiment", "Escalates", "Guard", "Quality", "Length"],
    )

    def colour(v):
        return {
            "negative": "background-color:#fee2e2;color:#991b1b",
            "positive": "background-color:#dcfce7;color:#166534",
            "blocked": "background-color:#fee2e2;color:#991b1b",
            "redacted": "background-color:#fef3c7;color:#92400e",
            "poor": "background-color:#fee2e2;color:#991b1b",
            "good": "background-color:#dcfce7;color:#166534",
            "fair": "background-color:#fef3c7;color:#92400e",
            "yes": "background-color:#fef3c7;color:#92400e",
        }.get(v, "")

    return df.style.map(colour, subset=["Sentiment", "Escalates", "Guard", "Quality"])


def handle_catalog(category, query, guard):
    return catalog_frame(category, query, guard)


def handle_catalog_select(evt: gr.SelectData, category, query, guard):
    """A click on a catalog row → sample id, preview audio, detail card."""
    rows = catalog_rows(category, query, guard)
    idx = evt.index[0] if isinstance(evt.index, (list, tuple)) else evt.index
    if idx is None or idx >= len(rows):
        return gr.update(), None, sample_card(None, True)
    s = rows[idx]
    return gr.update(value=s["id"]), s["audio_path"], sample_card(s, with_script=True)


# --------------------------------------------------------------------------- batch runner
def handle_batch(count, category, captcha_session="", progress=gr.Progress()):  # noqa: B008 - Gradio injects the tracker via this default
    """Analyze N random samples so the dashboards fill up. Needs the CAPTCHA, like a single run."""
    from ui.handlers.analyze import captcha_passed

    if not captcha_passed(captcha_session):
        yield (
            "<div class='cc-banner cc-warn'><span class='cc-banner-i'>⚠️</span><span>Verify the CAPTCHA on the Analyze tab first.</span></div>",
            gr.update(),
        )
        return
    pool = filter_samples(load_samples(), category=category or "")
    picks = pick_random(pool, int(count))
    if not picks:
        yield empty_state("No samples to run", "", "🗂️"), gr.update()
        return
    rows = []
    for i, s in enumerate(picks, start=1):
        progress((i - 1, len(picks)), desc=f"{i}/{len(picks)} · {s['title']}")
        try:
            r = run_pipeline(s["audio_path"], settings=settings)
            rows.append(
                [
                    esc(s["id"]),
                    esc(s["title"]),
                    status_pill(r.get("status", "")),
                    sentiment_pill(r.get("sentiment_score", 0)),
                    quality_bar(r.get("quality_score", 0)),
                    priority_pill(r.get("escalation_priority", "low"), bool(r.get("escalate"))),
                    guard_pill(r.get("guard_severity", "none"), bool(r.get("guard_blocked"))),
                ]
            )
        except Exception as exc:  # noqa: BLE001
            rows.append([esc(s["id"]), esc(s["title"]), pill("error", "bad"), esc(str(exc)[:80]), "", "", ""])
        yield (
            f"<div class='cc-muted' style='margin-bottom:6px'>Analyzed {i} of {len(picks)}…</div>"
            + table(["Sample", "Title", "Status", "Sentiment", "Quality", "Escalation", "Guard"], rows),
            gr.update(),
        )
    yield (
        f"<div class='cc-banner cc-ok'><span class='cc-banner-i'>✅</span><span>Analyzed {len(picks)} calls — open Quality or History to see them.</span></div>"
        + table(["Sample", "Title", "Status", "Sentiment", "Quality", "Escalation", "Guard"], rows),
        sidebar_stats(),
    )
