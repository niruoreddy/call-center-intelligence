"""The live flowchart: routing, tracker state machine and SVG rendering (src/ui/flow/)."""

from ui.components import esc
from ui.flow import FlowTracker, next_after, node_result, render_flow
from ui.flow.layout import EDGES, NODES


def test_every_edge_endpoint_exists():
    for src, dst, *_ in EDGES:
        assert src in NODES
        assert dst in NODES or dst == "end"


def test_routing_matches_the_graph():
    assert next_after("audio", {}) == "intake"
    assert next_after("intake", {"guard_blocked": True}) == "persist_blocked"
    assert next_after("intake", {}) == "transcribe"
    assert next_after("transcribe", {"status": "no_speech"}) == "no_speech"
    assert next_after("transcribe", {"status": "failed"}) == "failed"
    assert next_after("transcribe", {"guard_blocked": True}) == "persist_blocked"
    assert next_after("transcribe", {"status": "transcribed"}) == "intent"
    assert [next_after(n, {}) for n in ("intent", "sentiment", "summarize", "quality")] == [
        "sentiment",
        "summarize",
        "quality",
        "escalate",
    ]
    assert next_after("escalate", {"escalation_priority": "critical"}) == "supervisor_review"
    assert next_after("escalate", {"escalation_priority": "low"}) == "persist"
    assert next_after("persist", {}) is None


def test_tracker_walks_the_happy_path():
    t = FlowTracker()
    t.begin()
    assert t.status["audio"] == "done" and t.running == "intake"
    state = {
        "guard_severity": "none",
        "status": "transcribed",
        "duration_seconds": 30,
        "language": "en",
        "segments": [1],
    }
    t.node_done("intake", {}, state)
    assert t.running == "transcribe" and t.status["transcribe"] == "run"
    t.node_done("transcribe", {}, state)
    t.node_done("intent", {}, {**state, "intent": "billing", "intent_confidence": 0.9})
    assert t.result["intent"].startswith("billing")
    t.finish()
    assert t.finished and t.running is None and t.progress == 1.0
    assert t.status["persist_blocked"] == "skip"  # branches not taken are greyed out


def test_node_that_fell_back_is_marked_warn():
    t = FlowTracker()
    t.begin()
    t.node_done("intake", {}, {"guard_severity": "none"})
    t.node_done("transcribe", {}, {"status": "transcribed"})
    t.node_done("intent", {"llm_error": "timeout"}, {"intent": "other"})
    assert t.status["intent"] == "warn"
    assert any("fell back" in text for _, _, text in t.events)


def test_blocked_call_stops_at_the_guard():
    t = FlowTracker()
    t.begin()
    t.node_done("intake", {}, {"guard_blocked": True, "guard_severity": "high"})
    assert t.status["intake"] == "bad" and t.running == "persist_blocked"
    t.node_done("persist_blocked", {}, {"guard_blocked": True})
    t.finish()
    assert t.status["transcribe"] == "skip"


def test_fail_marks_the_running_node():
    t = FlowTracker()
    t.begin()
    t.fail("boom")
    assert t.status["intake"] == "bad" and t.finished


def test_render_contains_every_node_and_escapes_results():
    html = render_flow(FlowTracker())
    for label, *_ in NODES.values():
        assert esc(label) in html
    t = FlowTracker()
    t.begin()
    t.node_done("intake", {}, {"guard_severity": "none"})
    t.node_done("transcribe", {}, {"status": "transcribed"})
    t.node_done("intent", {}, {"intent": "<img src=x onerror=1>", "intent_confidence": 0.5})
    assert "<img" not in render_flow(t)


def test_node_result_strings():
    assert node_result("quality", {}, {"quality_score": 54.0}) == "54 / 100"
    assert node_result("escalate", {}, {"escalate": False}) == "no escalation"
    assert node_result("escalate", {}, {"escalate": True, "escalation_priority": "high"}) == "escalate · HIGH"


def test_marker_ids_are_unique_per_chart():
    main, arch = render_flow(FlowTracker(), uid="main"), render_flow(FlowTracker(), uid="arch")
    assert "id='arr-main'" in main and "url(#arr-main)" in main and "arr-arch" not in main
    assert "id='arr-arch'" in arch and "arr-main" not in arch
