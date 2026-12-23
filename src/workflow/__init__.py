"""LangGraph workflow for the Call Center Intelligence System.

One call flows through these stages (one module each)::

    intake      validate audio + security guard        -> blocked? persist_blocked -> END
    transcribe  speech-to-text, cache, clean, diarize  -> no speech / failed -> END
    analysis    intent -> sentiment -> summarize -> quality   (LLM agents + code scoring)
    escalation  escalation decision                    -> critical? supervisor_review -> END
    finish      persist (save the finished call) -> END

``graph.py`` wires them together, ``runner.py`` runs a call (all at once, or node by node
for the live UI), ``guarded.py`` makes every node fail soft, and ``state.py`` holds the
shared state dict. The names below are the public API; everything else is internal.
"""

from workflow.analysis import intent_node, quality_node, sentiment_node, summarize_node
from workflow.escalation import escalate_node, route_after_escalate, supervisor_review_node
from workflow.finish import failed_node, no_speech_node, persist_node
from workflow.graph import build_graph, get_graph
from workflow.guarded import node_guarded
from workflow.intake import intake_node, persist_blocked_node, route_after_intake
from workflow.runner import run_pipeline, run_pipeline_stream
from workflow.state import AgentState
from workflow.transcribe import route_after_transcribe, transcribe_node

__all__ = [
    "AgentState",
    "build_graph",
    "escalate_node",
    "failed_node",
    "get_graph",
    "intake_node",
    "intent_node",
    "no_speech_node",
    "node_guarded",
    "persist_blocked_node",
    "persist_node",
    "quality_node",
    "route_after_escalate",
    "route_after_intake",
    "route_after_transcribe",
    "run_pipeline",
    "run_pipeline_stream",
    "sentiment_node",
    "summarize_node",
    "supervisor_review_node",
    "transcribe_node",
]
