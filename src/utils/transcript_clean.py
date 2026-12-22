"""Pure cleanup of Whisper segment dicts.

Removes non-speech tags ([BLANK_AUDIO], [ Silence ], [Music], (music), music
notes and similar), drops empty segments, collapses three or more identical
consecutive segments (Whisper's repetition loops) into one, and collapses
whitespace.
"""

from __future__ import annotations

import re

TAG_WORDS = (
    "BLANK_AUDIO",
    "BLANK",
    "silence",
    "music",
    "noise",
    "applause",
    "cheering",
    "inaudible",
    "beep",
    "breath",
    "hesitation",
    "partial",
    "music notes",
)

_TAG_CHARS = "♪♫♬♩🎵🎶"
_TAG_RE = re.compile(
    r"\[[^\]]*?(?:BLANK_AUDIO|BLANK|silence|music|noise|applause|cheering|inaudible|"
    r"beep|breath|hesitation|partial|♪|♫|♬|♩|🎵|🎶)[^\]]*?\]"
    r"|\([^)]*?(?:BLANK_AUDIO|BLANK|silence|music|noise|applause|cheering|inaudible|"
    r"beep|breath|hesitation|partial|♪|♫|♬|♩|🎵|🎶)[^)]*?\)",
    re.IGNORECASE,
)
_MUSIC_NOTES_RE = re.compile(r"[♪♫♬♩🎵🎶]+")
_WS_RE = re.compile(r"\s+")


def _clean_text(text: str) -> str:
    text = _TAG_RE.sub(" ", text or "")
    text = _MUSIC_NOTES_RE.sub(" ", text)
    return _WS_RE.sub(" ", text).strip()


def clean_transcript(segments: list | None) -> list:
    """Return a cleaned copy of the segment list (dicts).

    Each kept segment has dict fields start/end/text (and any extra fields such as
    words/speaker are preserved). Returns an empty list when nothing speech-like
    remains — the caller is responsible for marking the call `no_speech`.
    """
    cleaned: list = []
    for seg in segments or []:
        if isinstance(seg, dict):
            text = _clean_text(str(seg.get("text", "") or ""))
            if not text:
                continue
            cleaned.append({**seg, "text": text})
        else:
            # Objects with .text / .start / .end attributes
            text = _clean_text(str(getattr(seg, "text", "") or ""))
            if not text:
                continue
            out = dict(vars(seg)) if hasattr(seg, "__dict__") else {}
            out["text"] = text
            cleaned.append(out)

    # Collapse 3+ identical consecutive segments (case/whitespace-insensitive)
    if len(cleaned) >= 3:
        collapsed: list = []
        idx = 0
        while idx < len(cleaned):
            cur = cleaned[idx]
            run = [cur]
            while (
                idx + len(run) < len(cleaned)
                and (
                    cleaned[idx + len(run)].get("text", "")
                    if isinstance(cleaned[idx + len(run)], dict)
                    else ""
                )
                .strip()
                .lower()
                == cur.get("text", "").strip().lower()
            ):
                run.append(cleaned[idx + len(run)])
            if len(run) >= 3:
                collapsed.append({**run[0], "text": run[0].get("text", "")})
                idx += len(run)
            else:
                collapsed.extend(run)
                idx += len(run)
        cleaned = collapsed

    return cleaned
