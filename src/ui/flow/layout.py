"""Geometry and wording of the pipeline flowchart. Pure data — no logic, no HTML.

To add or move a stage, edit ``NODES`` / ``EDGES`` here (and the graph in ``workflow/graph.py``).
The SVG canvas is 1000 × 380 units.
"""

# id → (label, sub-label, kind, x, y, w, h)
NODES = {
    "audio": ("Audio in", "upload · mic · sample", "INPUT", 20, 30, 150, 70),
    "intake": ("Intake & guard", "validate · PII · injection", "CODE", 210, 30, 170, 70),
    "transcribe": ("Transcribe", "faster-whisper (offline)", "ASR", 420, 30, 170, 70),
    "intent": ("Intent", "multi-LLM chain", "LLM", 630, 30, 150, 70),
    "sentiment": ("Sentiment", "multi-LLM chain", "LLM", 820, 30, 160, 70),
    "summarize": ("Summarize", "summary · key points", "LLM", 20, 240, 150, 70),
    "quality": ("Quality score", "5 dimensions · scored in code", "LLM+CODE", 210, 240, 170, 70),
    "escalate": ("Escalation", "priority · queue · reason", "LLM+RULES", 420, 240, 170, 70),
    "supervisor_review": ("Supervisor review", "if flagged · human in loop", "HUMAN", 660, 215, 190, 62),
    "persist": ("Save call", "routine · SQLite + audit", "DB", 660, 300, 190, 62),
    "persist_blocked": ("Blocked by guard", "saved · stops here", "STOP", 210, 122, 170, 56),
    "no_speech": ("No speech", "saved · stops here", "STOP", 440, 122, 120, 56),
    "failed": ("Failed", "saved · stops here", "STOP", 580, 122, 110, 56),
}

# (src, dst, svg path, label, label x, label y)
EDGES = [
    ("audio", "intake", "M170,65 H210", "", 0, 0),
    ("intake", "transcribe", "M380,65 H420", "", 0, 0),
    ("transcribe", "intent", "M590,65 H630", "", 0, 0),
    ("intent", "sentiment", "M780,65 H820", "", 0, 0),
    ("sentiment", "summarize", "M900,100 V196 H95 V240", "", 0, 0),
    ("summarize", "quality", "M170,275 H210", "", 0, 0),
    ("quality", "escalate", "M380,275 H420", "", 0, 0),
    ("escalate", "supervisor_review", "M590,262 L660,246", "", 0, 0),
    ("escalate", "persist", "M590,288 L660,331", "", 0, 0),
    ("intake", "persist_blocked", "M295,100 V122", "blocked", 301, 114),
    ("transcribe", "persist_blocked", "M470,100 L380,138", "", 0, 0),
    ("transcribe", "no_speech", "M500,100 V122", "silence", 506, 114),
    ("transcribe", "failed", "M550,100 L630,122", "error", 596, 110),
    ("supervisor_review", "end", "M850,246 L896,276", "", 0, 0),
    ("persist", "end", "M850,331 L896,304", "", 0, 0),
]
END = (925, 290)

INFO = {
    "audio": "Waiting for audio…",
    "intake": "Checking the file format and size, scanning for injection and PII, and deciding whether to proceed.",
    "transcribe": "Whisper is turning speech into text with timestamps and speaker turns (the slowest step).",
    "intent": "Asking the LLM chain what the customer wants (billing, support, cancellation…).",
    "sentiment": "Asking the LLM chain how the customer feels, as a score from −1 to +1.",
    "summarize": "Writing the summary, key points and resolution.",
    "quality": "Scoring five weighted QA dimensions; the final number is computed in code, not by the model.",
    "escalate": "Deciding whether the call needs escalation, its priority and which queue.",
    "supervisor_review": "Parking the call for a human supervisor to approve or override.",
    "persist": "Saving the call, segments and audit trail to SQLite.",
    "persist_blocked": "The guard blocked this call before any LLM was used; saving the record.",
    "no_speech": "No speech detected; saving a no-speech record.",
    "failed": "Transcription failed; saving the failure.",
}

MAIN_PATH = ["audio", "intake", "transcribe", "intent", "sentiment", "summarize", "quality", "escalate"]
TERMINAL = {"supervisor_review", "persist", "persist_blocked", "no_speech", "failed"}
