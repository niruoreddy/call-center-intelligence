"""Wire the nodes into the LangGraph state machine."""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from workflow.analysis import intent_node, quality_node, sentiment_node, summarize_node
from workflow.escalation import escalate_node, route_after_escalate, supervisor_review_node
from workflow.finish import failed_node, no_speech_node, persist_node
from workflow.intake import intake_node, persist_blocked_node, route_after_intake
from workflow.state import AgentState
from workflow.transcribe import route_after_transcribe, transcribe_node


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("intake", intake_node)
    graph.add_node("transcribe", transcribe_node)
    graph.add_node("intent", intent_node)
    graph.add_node("sentiment", sentiment_node)
    graph.add_node("quality", quality_node)
    graph.add_node("summarize", summarize_node)
    graph.add_node("escalate", escalate_node)
    graph.add_node("supervisor_review", supervisor_review_node)
    graph.add_node("persist", persist_node)
    graph.add_node("persist_blocked", persist_blocked_node)
    graph.add_node("failed", failed_node)
    graph.add_node("no_speech", no_speech_node)

    graph.set_entry_point("intake")
    graph.add_conditional_edges(
        "intake", route_after_intake, {"blocked": "persist_blocked", "proceed": "transcribe"}
    )
    graph.add_conditional_edges(
        "transcribe",
        route_after_transcribe,
        {"blocked": "persist_blocked", "failed": "failed", "no_speech": "no_speech", "agents": "intent"},
    )
    graph.add_edge("intent", "sentiment")
    graph.add_edge("sentiment", "summarize")
    graph.add_edge("summarize", "quality")
    graph.add_edge("quality", "escalate")
    graph.add_conditional_edges(
        "escalate", route_after_escalate, {"review": "supervisor_review", "persist": "persist"}
    )
    graph.add_edge("supervisor_review", END)
    graph.add_edge("persist", END)
    graph.add_edge("persist_blocked", END)
    graph.add_edge("failed", END)
    graph.add_edge("no_speech", END)
    return graph.compile()


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH
