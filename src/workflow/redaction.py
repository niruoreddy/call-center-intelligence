"""PII redaction helpers used wherever text could reach an LLM, a log or the database."""

from __future__ import annotations

from security.guard import redact_pii


def redact_text(text) -> str:
    """Redact PII from a single text field (idempotent, storage-safe)."""
    return redact_pii(text or "").text


def redact_texts(texts) -> list:
    return [redact_text(t) for t in (texts or [])]


CONTEXT_TURNS = 2  # how many earlier turns a value may be separated from the words that say what it is


def redact_in_context(texts: list) -> list:
    """Redact each turn with the turns before it as context.

    "And your date of birth?" / "February 20, 1981." are two segments. Redacted one at a time the
    answer has no cue and is kept; redacted together it is a date of birth. The earlier turns are
    only read, never changed here: the result for turn *n* is whatever the combined text says about
    turn *n*. If the combined text would change the earlier turns too (a value that straddles two
    turns), the turn falls back to being redacted on its own.
    """
    done: list[str] = []
    for i, text in enumerate(texts):
        alone = redact_text(text)
        context = " ".join(done[max(0, i - CONTEXT_TURNS) : i])
        if not context or not alone.strip():
            done.append(alone)
            continue
        combined = redact_text(f"{context} {text}")
        done.append(combined[len(context) + 1 :] if combined.startswith(context + " ") else alone)
    return done


def redact_segments(segments: list) -> list:
    """Redact the text of each segment (with its neighbours as context); keep timestamps and speaker.

    Word-level timings are kept only for turns nothing was masked in: a single word such as "1981."
    cannot be judged on its own, so a turn that contained a mask loses its per-word detail.
    """
    items = [seg if isinstance(seg, dict) else {"text": str(seg)} for seg in segments or []]
    raw = [str(seg.get("text", "") or "") for seg in items]
    masked = redact_in_context(raw)
    out = []
    for seg, before, after in zip(items, raw, masked, strict=True):
        keep_words = after == before
        out.append(
            {
                "start": float(seg.get("start", 0.0) or 0.0),
                "end": float(seg.get("end", 0.0) or 0.0),
                "text": after,
                "words": [
                    {
                        "start": float((w or {}).get("start", 0.0) or 0.0),
                        "end": float((w or {}).get("end", 0.0) or 0.0),
                        "word": redact_text(str((w or {}).get("word", "") or "")),
                        "probability": float((w or {}).get("probability", 0.0) or 0.0),
                    }
                    for w in (seg.get("words") or [])
                    if keep_words and isinstance(w, dict)
                ],
                "speaker": str(seg.get("speaker", "") or ""),
            }
        )
    return out
