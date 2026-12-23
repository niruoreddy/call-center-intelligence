"""Theme + CSS for the Gradio app (light and dark aware)."""

import gradio as gr


def build_theme():
    return gr.themes.Base(
        primary_hue="indigo",
        secondary_hue="violet",
        neutral_hue="slate",
        radius_size=gr.themes.sizes.radius_lg,
        font=["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        font_mono=["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
    ).set(
        button_primary_background_fill="linear-gradient(135deg,#6366f1,#8b5cf6)",
        button_primary_background_fill_hover="linear-gradient(135deg,#4f46e5,#7c3aed)",
        button_primary_text_color="white",
        block_border_width="0px",
        block_shadow="none",
        block_radius="14px",
    )


CUSTOM_CSS = """
:root, .gradio-container {
  --cc-bg: #f5f6fb; --cc-surface: #ffffff; --cc-surface-2: #f8fafc; --cc-border: #e4e8f0;
  --cc-text: #0f172a; --cc-muted: #64748b; --cc-accent: #6366f1; --cc-shadow: 0 1px 2px rgba(15,23,42,.05), 0 6px 18px rgba(15,23,42,.05);
  --cc-bad: #dc2626; --cc-bad-bg: #fef2f2; --cc-warn: #d97706; --cc-warn-bg: #fffbeb;
  --cc-ok: #059669; --cc-ok-bg: #ecfdf5; --cc-info: #2563eb; --cc-info-bg: #eff6ff; --cc-muted-bg: #f1f5f9;
}
.dark, .dark .gradio-container {
  --cc-bg: #0b1020; --cc-surface: #131a2e; --cc-surface-2: #182038; --cc-border: #263052;
  --cc-text: #e5e9f5; --cc-muted: #94a3c0; --cc-shadow: 0 1px 2px rgba(0,0,0,.4), 0 8px 24px rgba(0,0,0,.35);
  --cc-bad: #f87171; --cc-bad-bg: #3a1620; --cc-warn: #fbbf24; --cc-warn-bg: #3a2c10;
  --cc-ok: #34d399; --cc-ok-bg: #0f3128; --cc-info: #60a5fa; --cc-info-bg: #13294a; --cc-muted-bg: #1d2744;
}
.gradio-container { max-width: 100% !important; padding: 0 22px 36px !important; background: var(--cc-bg); }
footer { display: none !important; }

/* ---- header ---- */
.cc-hero { margin: 14px 0 16px; padding: 22px 26px; border-radius: 18px; color: #fff; position: relative; overflow: hidden;
  background: radial-gradient(1200px 300px at 90% -40%, rgba(255,255,255,.22), transparent 60%), linear-gradient(120deg,#4338ca 0%,#7c3aed 55%,#0ea5e9 120%);
  box-shadow: 0 10px 30px rgba(79,70,229,.28); }
.cc-hero-row { display:flex; align-items:center; justify-content:space-between; gap:18px; flex-wrap:wrap; }
.cc-hero h1 { margin:0; font-size:28px; font-weight:800; letter-spacing:-.5px; color:#fff; }
.cc-hero p { margin:4px 0 0; opacity:.9; font-size:14px; color:#fff; }
.cc-chips { display:flex; gap:8px; flex-wrap:wrap; }
.cc-chip { background: rgba(255,255,255,.16); border:1px solid rgba(255,255,255,.28); padding:5px 12px; border-radius:999px; font-size:12px; font-weight:600; backdrop-filter: blur(6px); }

/* ---- tabs ---- */
.tab-nav, div[role="tablist"] { border-bottom: 1px solid var(--cc-border) !important; gap: 4px; }
button[role="tab"] { border-radius: 10px 10px 0 0 !important; font-weight: 600 !important; color: var(--cc-muted) !important; padding: 9px 8px !important; font-size: 14px !important; }
button[role="tab"][aria-selected="true"] { color: var(--cc-accent) !important; background: var(--cc-surface) !important; border-bottom: 3px solid var(--cc-accent) !important; }

/* ---- cards / sections ---- */
.cc-card { background: var(--cc-surface); border:1px solid var(--cc-border); border-radius:14px; padding:14px 16px; box-shadow: var(--cc-shadow); margin-bottom: 12px; color: var(--cc-text); }
.cc-card-h { font-weight:700; font-size:14px; margin-bottom:8px; color: var(--cc-text); }
.cc-sec { margin: 2px 0 8px; } .cc-sec-t { font-weight:800; font-size:17px; color: var(--cc-text); letter-spacing:-.2px; } .cc-sec-sub { color: var(--cc-muted); font-size:13px; margin-top:2px; }
.cc-step { display:inline-flex; width:22px; height:22px; align-items:center; justify-content:center; border-radius:999px; background:var(--cc-accent); color:#fff; font-size:12px; font-weight:800; margin-right:8px; }
.cc-id { background: var(--cc-muted-bg); padding:2px 7px; border-radius:6px; font-size:12px; color: var(--cc-text); }
.cc-muted { color: var(--cc-muted); font-size: 13px; }
.cc-code { font-family: ui-monospace, Menlo, monospace; font-size: 26px; font-weight: 800; letter-spacing: 8px; text-align:center; padding: 12px; border-radius: 12px; color: var(--cc-accent); background: var(--cc-info-bg); border: 1px dashed var(--cc-accent); user-select: none; }

/* ---- pills ---- */
.cc-pill { display:inline-flex; align-items:center; gap:5px; padding:3px 10px; border-radius:999px; font-size:12px; font-weight:700; white-space:nowrap; border:1px solid transparent; }
.cc-pill-i { font-size: 12px; }
.cc-pill.cc-bad { color: var(--cc-bad); background: var(--cc-bad-bg); border-color: color-mix(in srgb, var(--cc-bad) 25%, transparent); }
.cc-pill.cc-warn { color: var(--cc-warn); background: var(--cc-warn-bg); border-color: color-mix(in srgb, var(--cc-warn) 25%, transparent); }
.cc-pill.cc-ok { color: var(--cc-ok); background: var(--cc-ok-bg); border-color: color-mix(in srgb, var(--cc-ok) 25%, transparent); }
.cc-pill.cc-info { color: var(--cc-info); background: var(--cc-info-bg); border-color: color-mix(in srgb, var(--cc-info) 25%, transparent); }
.cc-pill.cc-muted { color: var(--cc-muted); background: var(--cc-muted-bg); }

/* ---- KPI tiles ---- */
.cc-kpis { display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:12px; margin-bottom: 12px; }
.cc-kpi { background: var(--cc-surface); border:1px solid var(--cc-border); border-left: 5px solid var(--cc-muted); border-radius:12px; padding:12px 14px; box-shadow: var(--cc-shadow); }
.cc-edge-bad { border-left-color: var(--cc-bad); } .cc-edge-warn { border-left-color: var(--cc-warn); } .cc-edge-ok { border-left-color: var(--cc-ok); } .cc-edge-info { border-left-color: var(--cc-info); }
.cc-kpi-label { font-size:11px; text-transform:uppercase; letter-spacing:.7px; color: var(--cc-muted); font-weight:700; }
.cc-kpi-icon { margin-right:5px; }
.cc-kpi-value { font-size:26px; font-weight:800; color: var(--cc-text); margin-top:4px; letter-spacing:-.5px; line-height:1.15; }
.cc-kpi-value .cc-pill { font-size:13px; }
.cc-kpi-sub { color: var(--cc-muted); font-size:12px; margin-top:3px; }

/* ---- quality bar ---- */
.cc-qbar { position:relative; height:18px; min-width:110px; background: var(--cc-muted-bg); border-radius:999px; overflow:hidden; }
.cc-qfill { height:100%; border-radius:999px; } .cc-qfill.cc-bad { background: linear-gradient(90deg,#f87171,#dc2626); } .cc-qfill.cc-warn { background: linear-gradient(90deg,#fbbf24,#d97706); } .cc-qfill.cc-ok { background: linear-gradient(90deg,#34d399,#059669); }
.cc-qbar span { position:absolute; inset:0; display:flex; align-items:center; justify-content:center; font-size:11px; font-weight:800; color:#0f172a; text-shadow: 0 0 3px rgba(255,255,255,.7); }

/* ---- tables ---- */
.cc-table-wrap { border:1px solid var(--cc-border); border-radius:14px; overflow:auto; max-height: 560px; background: var(--cc-surface); box-shadow: var(--cc-shadow); }
.cc-table { width:100%; border-collapse: collapse; font-size:13px; color: var(--cc-text); }
.cc-table thead th { position: sticky; top:0; background: var(--cc-surface-2); text-align:left; padding:10px 12px; font-size:11px; letter-spacing:.6px; text-transform:uppercase; color: var(--cc-muted); border-bottom:1px solid var(--cc-border); z-index:1; }
.cc-table td { padding:9px 12px; border-bottom:1px solid var(--cc-border); vertical-align: middle; white-space: nowrap; }
.cc-table td:last-child { white-space: normal; }
.cc-table tbody tr:hover { background: var(--cc-surface-2); }
.cc-table tr.cc-row-attention td:first-child { box-shadow: inset 4px 0 0 var(--cc-bad); }
.cc-table tr.cc-row-watch td:first-child { box-shadow: inset 4px 0 0 var(--cc-warn); }
.cc-table tr.cc-row-good td:first-child { box-shadow: inset 4px 0 0 var(--cc-ok); }
.cc-table tr.cc-row-info td:first-child { box-shadow: inset 4px 0 0 var(--cc-muted); }

/* ---- empty ---- */
.cc-empty { text-align:center; padding: 34px 12px; color: var(--cc-muted); border:1px dashed var(--cc-border); border-radius:14px; background: var(--cc-surface); }
.cc-empty-i { font-size: 34px; } .cc-empty-t { font-weight:700; color: var(--cc-text); margin-top:6px; } .cc-empty-hint { font-size:13px; margin-top:3px; }

/* ---- status banner ---- */
.cc-banner { display:flex; align-items:center; gap:12px; padding:12px 16px; border-radius:14px; font-weight:700; border:1px solid var(--cc-border); background: var(--cc-surface); box-shadow: var(--cc-shadow); margin-bottom: 12px; color: var(--cc-text); }
.cc-banner.cc-ok { background: var(--cc-ok-bg); border-color: color-mix(in srgb, var(--cc-ok) 35%, transparent); }
.cc-banner.cc-bad { background: var(--cc-bad-bg); border-color: color-mix(in srgb, var(--cc-bad) 35%, transparent); }
.cc-banner.cc-warn { background: var(--cc-warn-bg); border-color: color-mix(in srgb, var(--cc-warn) 35%, transparent); }
.cc-banner.cc-info { background: var(--cc-info-bg); border-color: color-mix(in srgb, var(--cc-info) 35%, transparent); }
.cc-banner-i { font-size: 22px; } .cc-banner-s { font-weight:500; font-size:13px; color: var(--cc-muted); }
.cc-spin { width:18px; height:18px; border-radius:50%; border:3px solid color-mix(in srgb, var(--cc-info) 25%, transparent); border-top-color: var(--cc-info); animation: ccspin .8s linear infinite; }
@keyframes ccspin { to { transform: rotate(360deg);} }

/* ---- transcript chat ---- */
.cc-chat { display:flex; flex-direction:column; gap:8px; max-height:520px; overflow:auto; padding:4px 2px; }
.cc-bub { max-width: 82%; padding: 9px 13px; border-radius: 14px; font-size: 14px; line-height: 1.45; color: var(--cc-text); border:1px solid var(--cc-border); }
.cc-bub small { display:block; font-size:11px; font-weight:700; color: var(--cc-muted); margin-bottom:2px; letter-spacing:.4px; }
.cc-bub.agent { align-self:flex-start; background: var(--cc-info-bg); border-top-left-radius:4px; }
.cc-bub.cust { align-self:flex-end; background: var(--cc-surface-2); border-top-right-radius:4px; }
.cc-bub.other { align-self:stretch; max-width: 100%; background: var(--cc-surface); }

/* ---- QA dimension rows ---- */
.cc-dim { display:grid; grid-template-columns: 180px 1fr 70px; gap:12px; align-items:center; padding:8px 0; border-bottom:1px solid var(--cc-border); }
.cc-dim:last-child { border-bottom:none; } .cc-dim-n { font-weight:700; font-size:13px; color: var(--cc-text); } .cc-dim-w { color: var(--cc-muted); font-size:12px; text-align:right; }
.cc-dim-j { grid-column: 1 / -1; color: var(--cc-muted); font-size:12.5px; margin-top:-4px; }

/* ---- flow diagram ---- */
.cc-flow-card { background: var(--cc-surface); border:1px solid var(--cc-border); border-radius:16px; padding:12px 14px 10px; box-shadow: var(--cc-shadow); margin-bottom:12px; }
.cc-now { display:flex; align-items:center; gap:10px; margin-bottom:6px; font-size:14px; color: var(--cc-text); } .cc-now b { font-weight:800; } .cc-now .cc-muted { font-size:12.5px; }
.cc-prog { height:6px; border-radius:999px; background: var(--cc-muted-bg); overflow:hidden; margin: 4px 0 8px; } .cc-prog > div { height:100%; border-radius:999px; background: linear-gradient(90deg,#6366f1,#22d3ee); transition: width .35s ease; }
svg.cc-flow { width:100%; height:auto; display:block; } svg.cc-flow text { font-family: Inter, ui-sans-serif, system-ui, sans-serif; }
.cc-flow .nd rect { fill: var(--cc-surface-2); stroke: var(--cc-border); stroke-width: 1.5; transition: all .3s; }
.cc-flow .nd .t1 { font-size: 14px; font-weight: 800; fill: var(--cc-text); } .cc-flow .nd .t2 { font-size: 10.5px; fill: var(--cc-muted); } .cc-flow .nd .t3 { font-size: 11px; font-weight: 700; fill: var(--cc-accent); } .cc-flow .nd .tm { font-size: 10px; fill: var(--cc-muted); text-anchor: end; }
.cc-flow .nd.run rect { fill: var(--cc-info-bg); stroke: var(--cc-info); stroke-width: 2.5; animation: ccpulse 1.2s ease-in-out infinite; }
.cc-flow .nd.done rect { fill: var(--cc-ok-bg); stroke: var(--cc-ok); }
.cc-flow .nd.warn rect { fill: var(--cc-warn-bg); stroke: var(--cc-warn); stroke-width: 2; }
.cc-flow .nd.bad rect { fill: var(--cc-bad-bg); stroke: var(--cc-bad); stroke-width: 2; }
.cc-flow .nd.skip { opacity: .38; }
.cc-flow .nd .kind { font-size:9px; font-weight:800; letter-spacing:.8px; fill: var(--cc-muted); }
@keyframes ccpulse { 0%,100% { filter: drop-shadow(0 0 0 rgba(37,99,235,.0)); } 50% { filter: drop-shadow(0 0 9px rgba(37,99,235,.6)); } }
.cc-flow .ed { fill:none; stroke: var(--cc-border); stroke-width: 2.2; } .cc-flow .ed.done { stroke: var(--cc-ok); } .cc-flow .ed.act { stroke: var(--cc-info); stroke-dasharray: 7 6; animation: ccdash .6s linear infinite; }
@keyframes ccdash { to { stroke-dashoffset: -13; } }
.cc-flow .el { font-size: 10px; font-weight: 700; fill: var(--cc-muted); }
.cc-flow .end circle { fill: var(--cc-surface-2); stroke: var(--cc-border); stroke-width:2; } .cc-flow .end.done circle { fill: var(--cc-ok); stroke: var(--cc-ok); } .cc-flow .end text { font-size:10px; font-weight:800; fill: var(--cc-muted); text-anchor: middle; } .cc-flow .end.done text { fill:#fff; }
.cc-log { font-family: ui-monospace, Menlo, monospace; font-size: 12px; color: var(--cc-muted); margin-top: 4px; max-height: 120px; overflow:auto; }
.cc-log div { padding: 1px 0; } .cc-log .ok { color: var(--cc-ok); } .cc-log .bad { color: var(--cc-bad); } .cc-log .warn { color: var(--cc-warn); }

/* ---- sidebar ---- */
.cc-side-brand { font-weight:800; font-size:16px; color: var(--cc-text); }
.cc-sample { border:1px solid var(--cc-border); background: var(--cc-surface-2); border-radius:12px; padding:10px 12px; font-size:13px; color: var(--cc-text); }
.cc-sample .cc-sample-t { font-weight:800; margin-bottom:3px; } .cc-sample .cc-pills { display:flex; gap:6px; flex-wrap:wrap; margin-top:7px; }
.cc-mini { display:grid; grid-template-columns: 1fr 1fr; gap:8px; } .cc-mini .cc-kpi { padding:8px 10px; } .cc-mini .cc-kpi-value { font-size:20px; }

/* ---- architecture notes ---- */
.cc-grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:12px; }
.cc-legend { display:flex; gap:14px; flex-wrap:wrap; font-size:12px; color: var(--cc-muted); margin:4px 0 2px; } .cc-legend i { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:5px; vertical-align:-1px; }

/* ---- modes, operator progress strip, debug trace ---- */
.cc-mode-hint { color: var(--cc-muted); font-size: 12.5px; margin: -2px 0 8px; line-height: 1.4; }
.cc-stages { display:flex; flex-wrap:wrap; gap:8px; margin: 4px 0 2px; }
.cc-stage { display:inline-flex; align-items:center; gap:7px; padding:6px 12px 6px 7px; border-radius:999px; border:1px solid var(--cc-border); background: var(--cc-surface); font-size:13px; font-weight:600; color: var(--cc-muted); }
.cc-stage i { width:20px; height:20px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-style:normal; font-size:11px; font-weight:800; background: var(--cc-muted-bg); color: var(--cc-muted); }
.cc-stage.run { border-color: var(--cc-info); color: var(--cc-info); background: var(--cc-info-bg); } .cc-stage.run i { background: var(--cc-info); color:#fff; animation: ccpulse 1.2s ease-in-out infinite; }
.cc-stage.done { border-color: var(--cc-ok); color: var(--cc-ok); background: var(--cc-ok-bg); } .cc-stage.done i { background: var(--cc-ok); color:#fff; }
.cc-stage.warn { border-color: var(--cc-warn); color: var(--cc-warn); background: var(--cc-warn-bg); } .cc-stage.warn i { background: var(--cc-warn); color:#fff; }
.cc-stage.bad { border-color: var(--cc-bad); color: var(--cc-bad); background: var(--cc-bad-bg); } .cc-stage.bad i { background: var(--cc-bad); color:#fff; }
.cc-stage.skip { opacity:.45; }
.cc-stages-now { margin: 2px 2px 10px; font-size: 13px; }
.cc-trace details { border:1px solid var(--cc-border); border-radius:12px; margin:8px 0; background: var(--cc-surface); box-shadow: var(--cc-shadow); }
.cc-trace summary { padding:10px 14px; cursor:pointer; display:flex; flex-wrap:wrap; gap:10px; align-items:center; }
.cc-trace pre { margin:0; padding:12px 14px; overflow:auto; max-height:340px; font-size:12px; line-height:1.5; border-top:1px solid var(--cc-border); background: var(--cc-muted-bg); border-radius:0 0 12px 12px; white-space: pre-wrap; word-break: break-word; }

/* ---- supervisor tickets ---- */
.cc-ticket { border-left:5px solid var(--cc-border); }
.cc-ticket.critical, .cc-ticket.high { border-left-color: var(--cc-bad); }
.cc-ticket.medium { border-left-color: var(--cc-warn); }
.cc-ticket.low { border-left-color: var(--cc-info); }
.cc-brief { font-size:15px; line-height:1.5; margin:10px 0 8px; }
.cc-trace-pre { margin:6px 0 0; padding:12px 14px; max-height:260px; overflow:auto; font-size:12px; line-height:1.5; background: var(--cc-muted-bg); border:1px solid var(--cc-border); border-radius:10px; word-break: break-word; }
.cc-tl { list-style:none; margin:6px 0 0; padding:0; }
.cc-tl li { display:flex; gap:10px; padding:8px 0; border-bottom:1px dashed var(--cc-border); }
.cc-tl li:last-child { border-bottom:0; }
"""
