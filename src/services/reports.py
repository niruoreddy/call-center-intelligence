"""PDF report generation via reportlab (offline, no external services) + JSON export."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from utils.config import Settings

SCHEMA_VERSION = 1


def _fmt_dt(iso: str | None) -> str:
    if not iso:
        return "unknown"
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:  # noqa: BLE001
        return iso


def _kv_table(rows, body_style):
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, Table, TableStyle

    data = []
    for k, v in rows:
        data.append(
            [
                Paragraph(f"<b>{k}</b>", ParagraphStyle("k", parent=body_style, fontSize=9)),
                Paragraph(str(v), ParagraphStyle("v", parent=body_style, fontSize=9)),
            ]
        )
    t = Table(data, colWidths=[130, 380])
    t.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return t


def _chunk(text: str, size: int):
    for i in range(0, len(text), size):
        yield text[i : i + size]


def generate_report(call: dict, settings: Settings, out_dir: Path | None = None) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import (
        HRFlowable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
    )

    out_dir = out_dir or settings.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"call_{call.get('id', 'unknown')}.pdf"

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "Title",
        parent=styles["Title"],
        fontSize=26,
        leading=32,
        textColor=colors.HexColor("#0f766e"),
        spaceAfter=6,
    )
    h1 = ParagraphStyle(
        "H1",
        parent=styles["Heading1"],
        fontSize=16,
        leading=20,
        textColor=colors.HexColor("#134e4a"),
        spaceBefore=14,
        spaceAfter=6,
    )
    body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#1f2937"),
        spaceAfter=4,
    )
    small = ParagraphStyle("Small", parent=body, fontSize=8, leading=11, textColor=colors.HexColor("#6b7280"))

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=LETTER,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
        title=f"Call Report {call.get('id', '')}",
        author="Call Center Intelligence System",
    )

    story = [
        Paragraph("Call Center Intelligence", title_style),
        Paragraph(
            "Single-Call Report",
            ParagraphStyle("subtitle", parent=body, fontSize=12, textColor=colors.HexColor("#6b7280")),
        ),
        Spacer(1, 6),
        HRFlowable(width="100%", thickness=2, color=colors.HexColor("#0f766e")),
        Spacer(1, 8),
    ]

    meta = [
        ["Call ID", call.get("id", "")],
        ["Status", str(call.get("status", "")).upper()],
        ["Created", _fmt_dt(call.get("created_at"))],
        ["Audio", call.get("audio_filename", "") or "(unknown)"],
        ["Duration", f"{call.get('duration_seconds', 0.0):.1f}s"],
        ["Language", call.get("language", "en")],
        ["LLM chain", ", ".join(call.get("chain_used", []) or []) or "(not run)"],
    ]
    story.append(Paragraph("Overview", h1))
    story.append(_kv_table(meta, body))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Quality & Sentiment", h1))
    summary_rows = [
        ["Overall quality", f"{call.get('quality_score', 0.0):.1f} / 100 (computed in code)"],
        ["Sentiment", f"{call.get('sentiment', 'neutral')}  ({call.get('sentiment_score', 0.0):+.2f})"],
        ["Escalation", "YES" if call.get("escalate") else "NO"],
        ["Priority", str(call.get("escalation_priority", "low")).upper()],
        ["Queue", call.get("escalation_queue", "standard")],
    ]
    story.append(_kv_table(summary_rows, body))
    story.append(Spacer(1, 6))

    # QA dimensions (S2): five weighted dimensions + justifications + flags
    qa = call.get("qa_dimensions") or {}
    dims = qa.get("dimensions") or {}
    if dims:
        story.append(Paragraph("QA Dimensions", h1))
        rows = []
        for name, dim in dims.items():
            weight = (qa.get("weights") or {}).get(name, 0.0)
            ts = dim.get("timestamps") or []
            rows.append(
                [
                    f"{name.replace('_', ' ').capitalize()} ({weight:.0%})",
                    f"<b>{dim.get('score', 0.0):.1f}/100</b>"
                    + (f"  &nbsp;<i>{dim.get('justification', '')}</i>" if dim.get("justification") else "")
                    + (f"  <i>[{', '.join(ts)}]</i>" if ts else ""),
                ]
            )
        story.append(_kv_table(rows, body))
        story.append(Spacer(1, 6))
        flags = qa.get("flags") or []
        if flags:
            story.append(Paragraph("Compliance Flags", h1))
            for f in flags:
                sev = (f.get("severity") or "minor").upper()
                ts = f.get("timestamp", "")
                story.append(Paragraph(f"• [{sev}] {f.get('flag', '?')}{f'  ({ts})' if ts else ''}", body))
            story.append(Spacer(1, 6))
        if call.get("qa_incomplete"):
            story.append(
                Paragraph(
                    "⚠️ QA incomplete — a dimension was missing/invalid after one re-ask; "
                    f"neutral 50 used for: {', '.join(qa.get('incomplete_dimensions') or [])}.",
                    small,
                )
            )
            story.append(Spacer(1, 6))

    story.append(Paragraph("Intent & Resolution", h1))
    story.append(
        Paragraph(
            f"Intent: <b>{call.get('intent', 'other')}</b> (confidence {call.get('intent_confidence', 0.0):.2f})",
            body,
        )
    )
    if call.get("summary"):
        story.append(Paragraph(f"<b>Summary:</b> {call['summary']}", body))
    if call.get("resolution"):
        story.append(Paragraph(f"<b>Resolution:</b> {call['resolution']}", body))
    for p in (call.get("key_points") or [])[:8]:
        story.append(Paragraph(f"• {p}", body))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Security Guard", h1))
    story.append(
        Paragraph(
            f"Severity: <b>{call.get('guard_severity', 'none')}</b> &nbsp; Blocked: <b>{call.get('guard_blocked', False)}</b> &nbsp; Label: <b>{call.get('classification_label', 'safe')}</b>",
            body,
        )
    )
    if call.get("redacted_text"):
        story.append(Paragraph(f"Redacted text: <i>{call['redacted_text']}</i>", small))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Transcript", h1))
    transcript = call.get("transcript", "") or "(no transcript)"
    for chunk in _chunk(transcript, 1400):
        story.append(Paragraph(chunk.replace("\n", "<br/>"), body))

    doc.build(story)
    _record_report_generated(settings, call.get("id", ""), batch=False)
    return out_path


def generate_batch_report(calls: list[dict], settings: Settings, out_dir: Path | None = None) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    out_dir = out_dir or settings.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "batch_report.pdf"

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle(
        "H1",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#134e4a"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, leading=13)
    small = ParagraphStyle("Small", parent=body, fontSize=8, leading=11, textColor=colors.HexColor("#6b7280"))

    doc = SimpleDocTemplate(
        str(out_path), pagesize=LETTER, leftMargin=40, rightMargin=40, topMargin=44, bottomMargin=44
    )
    story = [
        Paragraph(
            "Call Portfolio Batch Report",
            ParagraphStyle(
                "Title", parent=styles["Title"], fontSize=24, leading=30, textColor=colors.HexColor("#0f766e")
            ),
        ),
        Paragraph(f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", small),
        HRFlowable(width="100%", thickness=2, color=colors.HexColor("#0f766e")),
        Spacer(1, 8),
    ]

    total = len(calls)
    avg_q = sum(c.get("quality_score", 0.0) for c in calls) / max(1, total)
    avg_s = sum(c.get("sentiment_score", 0.0) for c in calls) / max(1, total)
    esc = sum(1 for c in calls if c.get("escalate"))
    story.append(Paragraph("Summary", h1))
    summary_data = [
        ["Calls", "Avg quality", "Avg sentiment", "Escalations"],
        [str(total), f"{avg_q:.1f}", f"{avg_s:+.2f}", str(esc)],
    ]
    st = Table(summary_data, colWidths=[110, 110, 110, 110])
    st.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#ecfeff")),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(st)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Per-call snapshot", h1))
    rows = [["ID", "Status", "Intent", "Quality", "Sentiment", "Escalate"]]
    for c in calls[:50]:
        rows.append(
            [
                str(c.get("id", ""))[:12],
                str(c.get("status", "")),
                str(c.get("intent", ""))[:20],
                f"{c.get('quality_score', 0.0):.0f}",
                f"{c.get('sentiment_score', 0.0):+.2f}",
                "YES" if c.get("escalate") else "no",
            ]
        )
    t = Table(rows, colWidths=[80, 55, 95, 55, 70, 70], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#155e75")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e5e7eb")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]
        )
    )
    story.append(t)
    doc.build(story)
    _record_report_generated(settings, "", batch=True)
    return out_path


# -------------------------------------------------------------------------------
# JSON export (S3) — versioned schema, includes dimensions, summary, escalation,
# guard result, chain attempts and the audit trail for that call.
# -------------------------------------------------------------------------------


def _record_report_generated(settings, call_id: str, batch: bool) -> None:
    try:
        from services.audit import record

        record("report generated", call_id=call_id or None, settings=settings, batch=batch)
    except Exception:  # noqa: BLE001
        pass


def _audit_trail_for_call(settings, call_id: str) -> list[dict]:
    from sqlalchemy import select

    from database.models import AuditLog
    from services.db import init_db

    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        rows = (
            sess.execute(select(AuditLog).where(AuditLog.call_id == call_id).order_by(AuditLog.id.asc()))
            .scalars()
            .all()
        )
        return [
            {
                "id": r.id,
                "ts": r.ts.isoformat() if r.ts else None,
                "call_id": r.call_id,
                "event": r.event,
                "actor": r.actor,
                "severity": r.severity,
                "detail": r.detail or {},
                "prev_hash": r.prev_hash,
                "hash": r.hash,
            }
            for r in rows
        ]


def build_call_json(call: dict, audit_trail: list[dict] | None = None) -> dict:
    """Versioned JSON schema for a single call (schema_version 1)."""
    qa = call.get("qa_dimensions") or {}
    return {
        "schema_version": SCHEMA_VERSION,
        "id": call.get("id", ""),
        "status": call.get("status", "unknown"),
        "created_at": call.get("created_at"),
        "audio_filename": call.get("audio_filename", ""),
        "duration_seconds": call.get("duration_seconds", 0.0),
        "language": call.get("language", "en"),
        "transcript": call.get("transcript", ""),
        "segments": call.get("segments") or [],
        "intent": call.get("intent", "other"),
        "intent_confidence": call.get("intent_confidence", 0.0),
        "intent_rationale": call.get("intent_rationale", ""),
        "intent_sub_category": call.get("intent_sub_category", ""),
        "sentiment": call.get("sentiment", "neutral"),
        "sentiment_confidence": call.get("sentiment_confidence", 0.0),
        "sentiment_score": call.get("sentiment_score", 0.0),
        "quality_score": call.get("quality_score", 0.0),
        "quality_issues": call.get("quality_issues") or [],
        "quality_rationale": call.get("quality_rationale", ""),
        "qa_dimensions": qa,
        "qa_incomplete": bool(call.get("qa_incomplete")),
        "qa_incomplete_dimensions": call.get("qa_incomplete_dimensions") or [],
        "summary": call.get("summary", ""),
        "key_points": call.get("key_points") or [],
        "resolution": call.get("resolution", ""),
        "escalate": bool(call.get("escalate")),
        "escalation_priority": call.get("escalation_priority", "low"),
        "escalation_reason": call.get("escalation_reason", ""),
        "escalation_queue": call.get("escalation_queue", "standard"),
        "guard": {
            "severity": call.get("guard_severity", "none"),
            "blocked": bool(call.get("guard_blocked", False)),
            "threat": bool(call.get("guard_threat", False)),
            "reasons": call.get("guard_reasons") or [],
            "label": call.get("classification_label", "safe"),
            "redacted_text": call.get("redacted_text", ""),
        },
        "chain_used": call.get("chain_used") or [],
        "chain_attempts": call.get("chain_attempts") or [],
        "llm_error": call.get("llm_error", ""),
        "audit": audit_trail or [],
    }


def export_call_json(call_id: str, settings: Settings | None = None, out_dir: Path | None = None) -> Path:
    """Write a versioned JSON export for one call. Returns the file path."""
    from services.db import get_call

    settings = settings or _settings_from_call(call_id)
    out_dir = out_dir or settings.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    call = get_call(settings, call_id)
    if not call:
        raise FileNotFoundError(f"Call {call_id} not found")
    trail = _audit_trail_for_call(settings, call_id)
    payload = build_call_json(call, trail)
    out_path = out_dir / f"call_{call_id}.json"
    out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    try:
        from services.audit import record

        record("report exported", call_id=call_id, settings=settings, format="json")
    except Exception:  # noqa: BLE001
        pass
    return out_path


def _settings_from_call(call_id: str):
    from utils.config import load_settings

    return load_settings()


def export_batch_json(settings: Settings | None = None, out_dir: Path | None = None) -> Path:
    """Write a versioned JSON export for the most recent calls. Returns the file path."""
    from services.db import list_calls

    settings = settings or _settings_from_call("")
    out_dir = out_dir or settings.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    calls = list_calls(settings, limit=100)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now().isoformat(),
        "count": len(calls),
        "calls": [build_call_json(c, _audit_trail_for_call(settings, c["id"])) for c in calls],
    }
    out_path = out_dir / "batch_report.json"
    out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    try:
        from services.audit import record

        record("report exported", settings=settings, format="json", batch=True, count=len(calls))
    except Exception:  # noqa: BLE001
        pass
    return out_path
