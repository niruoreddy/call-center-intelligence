"""Heuristic speaker labelling — not acoustic diarisation.

A turn is a maximal run of consecutive segments with no pause longer than 0.7s
between them and no change of cues. A segment containing an agent greeting cue
("thank you for calling", "how can I help", "my name is", "this is ... speaking")
starts a new turn and belongs to the Agent. Turns before the first cue turn are
the Customer (the caller speaks first); turns after the last cue turn alternate
from it.

This is a heuristic, not acoustic diarisation — do not present it as a
speaker-diarization service. No pyannote, no heavy dependency.
"""

from __future__ import annotations

import re

AGENT_CUE_PATTERNS = (
    "thank you for calling",
    "how can i help",
    "how may i help",
    "my name is",
)
AGENT_CUE_RE = re.compile(r"this is .+ speaking", re.IGNORECASE)

PAUSE_THRESHOLD_SECONDS = 0.7


def _is_agent_cue(text: str) -> bool:
    t = (text or "").lower()
    if any(cue in t for cue in AGENT_CUE_PATTERNS):
        return True
    return bool(AGENT_CUE_RE.search(t))


def label_speakers(segments: list | None) -> list:
    """Return a cleaned copy of segments with `speaker` in {"Agent","Customer"}.

    Deterministic rules (no model, no acoustics):
      1. A new turn begins at a segment when the pause from the previous segment
         is longer than 0.7s, or when the segment contains a greeting cue.
      2. Turns containing a greeting cue are the Agent's turns.
      3. Turns before the first cue turn are the Customer's (the caller speaks first).
      4. Turns after the last cue turn alternate from it (Agent, Customer, ...).
      5. If no greeting cues appear at all, the first turn is the Customer (the
         caller) and turns alternate from there.
    """
    segs = [s for s in (segments or []) if s and (isinstance(s, dict) and s.get("text", "").strip())]
    out: list = []
    if not segs:
        return out

    turns: list[list[dict]] = []
    current: list[dict] = []
    for i, seg in enumerate(segs):
        if i > 0:
            prev = segs[i - 1]
            pause = float(seg.get("start", 0.0)) - float(prev.get("end", 0.0))
            cue_flip = _is_agent_cue(seg.get("text", ""))
            if pause > PAUSE_THRESHOLD_SECONDS or cue_flip:
                turns.append(current)
                current = []
        current.append(seg)
    if current:
        turns.append(current)

    cue_turns = [i for i, turn in enumerate(turns) if any(_is_agent_cue(s.get("text", "")) for s in turn)]
    anchor = cue_turns[0] if cue_turns else None
    last_cue = cue_turns[-1] if cue_turns else None
    for i, turn in enumerate(turns):
        has_cue = any(_is_agent_cue(s.get("text", "")) for s in turn)
        if has_cue:
            # Any segment containing a greeting cue belongs to the Agent.
            speaker = "Agent"
        elif anchor is not None and i < anchor:
            # The turn(s) before the first greeting cue: the caller speaks first.
            speaker = "Customer"
        elif last_cue is not None:
            # Turns after the last cue turn alternate from it (which is Agent).
            speaker = "Agent" if (i - last_cue) % 2 == 0 else "Customer"
        else:
            # No greeting cues at all: the caller speaks first, turns alternate.
            speaker = "Customer" if i % 2 == 0 else "Agent"
        for seg in turn:
            out.append({**seg, "speaker": speaker})

    return out
