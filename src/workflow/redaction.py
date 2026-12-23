"""PII redaction helpers used wherever text could reach an LLM, a log or the database."""

from __future__ import annotations

from security.guard import redact_pii


def redact_text(text) -> str:
    """Redact PII from a single text field (idempotent, storage-safe)."""
    return redact_pii(text or "").text


def redact_texts(texts) -> list:
    return [redact_text(t) for t in (texts or [])]


def redact_segments(segments: list) -> list:
    """Redact the text (and words) of each segment; keep timestamps/speaker."""
    out = []
    for seg in segments or []:
        if not isinstance(seg, dict):
            out.append({"start": 0.0, "end": 0.0, "text": redact_text(str(seg))})
            continue
        out.append(
            {
                "start": float(seg.get("start", 0.0) or 0.0),
                "end": float(seg.get("end", 0.0) or 0.0),
                "text": redact_text(str(seg.get("text", "") or "")),
                "words": [
                    {
                        "start": float((w or {}).get("start", 0.0) or 0.0),
                        "end": float((w or {}).get("end", 0.0) or 0.0),
                        "word": redact_text(str((w or {}).get("word", "") or "")),
                        "probability": float((w or {}).get("probability", 0.0) or 0.0),
                    }
                    for w in (seg.get("words") or [])
                    if isinstance(w, dict)
                ],
                "speaker": str(seg.get("speaker", "") or ""),
            }
        )
    return out
