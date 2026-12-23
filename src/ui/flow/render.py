"""Draw a :class:`FlowTracker` as the SVG flowchart card (progress bar, diagram, legend, event log)."""

from __future__ import annotations

from ui.components import esc
from ui.flow.layout import EDGES, END, INFO, NODES, TERMINAL
from ui.flow.tracker import FlowTracker


def _node_svg(nid: str, tracker: FlowTracker) -> str:
    label, sub, kind, x, y, w, h = NODES[nid]
    st = tracker.status.get(nid, "idle")
    small = h < 60
    parts = [f"<g class='nd {st}'><rect x='{x}' y='{y}' width='{w}' height='{h}' rx='12'/>"]
    parts.append(f"<text class='kind' x='{x + 10}' y='{y + 13}'>{esc(kind)}</text>")
    elapsed = tracker.elapsed.get(nid)
    if elapsed is not None:
        parts.append(f"<text class='tm' x='{x + w - 10}' y='{y + 13}'>{elapsed:.1f}s</text>")
    elif st == "run":
        parts.append(f"<text class='tm' x='{x + w - 10}' y='{y + 13}'>running…</text>")
    parts.append(f"<text class='t1' x='{x + 10}' y='{y + (31 if small else 33)}'>{esc(label)}</text>")
    result = tracker.result.get(nid)
    if result:
        parts.append(f"<text class='t3' x='{x + 10}' y='{y + h - (9 if small else 12)}'>{esc(result)}</text>")
    else:
        parts.append(f"<text class='t2' x='{x + 10}' y='{y + h - (9 if small else 12)}'>{esc(sub)}</text>")
    parts.append("</g>")
    return "".join(parts)


def render_flow(
    tracker: FlowTracker | None = None, title: str = "Pipeline", show_log: bool = True, uid: str = "main"
) -> str:
    """The flowchart card as HTML.

    ``uid`` makes the SVG arrowhead id unique. The same chart is shown on two tabs, and an
    id that appears twice breaks the arrowheads (the browser uses the copy in the hidden tab).
    """
    tracker = tracker or FlowTracker()
    marker = f"arr-{uid}"
    edge_svg = []
    for src, dst, path, label, lx, ly in EDGES:
        s_done = tracker.status.get(src) in {"done", "warn", "bad"}
        d_state = (
            tracker.status.get(dst) if dst != "end" else ("done" if tracker.finished and s_done else "idle")
        )
        cls = "ed"
        if s_done and d_state in {"done", "warn", "bad"}:
            cls += " done"
        elif s_done and d_state == "run":
            cls += " act"
        edge_svg.append(f"<path class='{cls}' d='{path}' marker-end='url(#{marker})'/>")
        if label:
            edge_svg.append(f"<text class='el' x='{lx}' y='{ly}'>{esc(label)}</text>")
    ex, ey = END
    end_cls = (
        "end done"
        if tracker.finished and any(tracker.status.get(n) in {"done", "warn", "bad"} for n in TERMINAL)
        else "end"
    )
    svg = (
        "<svg class='cc-flow' viewBox='0 0 1000 380' xmlns='http://www.w3.org/2000/svg' role='img' aria-label='Pipeline flowchart'>"
        f"<defs><marker id='{marker}' viewBox='0 0 10 10' refX='8' refY='5' markerWidth='7' markerHeight='7' orient='auto-start-reverse'>"
        "<path d='M0,0 L10,5 L0,10 z' fill='#94a3b8'/></marker></defs>"
        + "".join(edge_svg)
        + "".join(_node_svg(n, tracker) for n in NODES)
        + f"<g class='{end_cls}'><circle cx='{ex}' cy='{ey}' r='22'/><text x='{ex}' y='{ey + 4}'>END</text></g></svg>"
    )

    if tracker.finished:
        bad = any(s == "bad" for s in tracker.status.values())
        now = (
            f"<span class='cc-banner-i'>{'⛔' if bad else '✅'}</span><span><b>{'Stopped early' if bad else 'Pipeline complete'}</b>"
            f" <span class='cc-muted'>· {sum(tracker.elapsed.values()):.1f}s total</span></span>"
        )
    elif tracker.running:
        label = NODES[tracker.running][0]
        now = f"<div class='cc-spin'></div><span><b>{esc(label)}</b> <span class='cc-muted'>— {esc(INFO[tracker.running])}</span></span>"
    else:
        now = "<span class='cc-banner-i'>🧭</span><span><b>Architecture</b> <span class='cc-muted'>— run a call to watch it light up</span></span>"
    pct = int(tracker.progress * 100)
    log = ""
    if show_log and tracker.events:
        rows = "".join(
            f"<div class='{tone}'>{t:5.1f}s  {esc(text)}</div>" for t, tone, text in tracker.events[-9:]
        )
        log = f"<div class='cc-log'>{rows}</div>"
    legend = (
        "<div class='cc-legend'><span><i style='background:var(--cc-border)'></i>waiting</span>"
        "<span><i style='background:var(--cc-info)'></i>running</span><span><i style='background:var(--cc-ok)'></i>done</span>"
        "<span><i style='background:var(--cc-warn)'></i>fell back to a default</span>"
        "<span><i style='background:var(--cc-bad)'></i>blocked / failed</span></div>"
    )
    return (
        f"<div class='cc-flow-card'><div class='cc-now'>{now}</div><div class='cc-prog'><div style='width:{pct}%'></div></div>"
        f"{svg}{legend}{log}</div>"
    )
