"""workflow.run_pipeline_stream yields after each node with the merged state."""

import workflow


class FakeGraph:
    def __init__(self):
        self.stream_mode = None

    def stream(self, initial, stream_mode=None):
        self.stream_mode = stream_mode
        yield {"intake": {"status": "intake"}}
        yield {"transcribe": {"transcript": "hi", "status": "transcribed"}}
        yield {"persist": None}  # a node may return nothing

    def invoke(self, initial):
        return {"invoked": True, **initial}


def test_stream_yields_node_update_and_merged_state(monkeypatch, test_settings):
    graph = FakeGraph()
    monkeypatch.setattr(workflow, "get_graph", lambda: graph)
    seen = list(workflow.run_pipeline_stream("a.wav", settings=test_settings, call_id="cid1"))
    assert graph.stream_mode == "updates"
    assert [n for n, _, _ in seen] == ["intake", "transcribe", "persist"]
    assert seen[1][1] == {"transcript": "hi", "status": "transcribed"}
    final = seen[-1][2]
    assert final["call_id"] == "cid1" and final["audio_path"] == "a.wav"
    assert final["transcript"] == "hi" and final["status"] == "transcribed"


def test_run_pipeline_still_uses_invoke(monkeypatch, test_settings):
    monkeypatch.setattr(workflow, "get_graph", lambda: FakeGraph())
    out = workflow.run_pipeline("a.wav", settings=test_settings, call_id="cid2")
    assert out["invoked"] and out["call_id"] == "cid2"


def test_a_call_id_is_generated_when_missing(monkeypatch, test_settings):
    monkeypatch.setattr(workflow, "get_graph", lambda: FakeGraph())
    _, _, state = next(workflow.run_pipeline_stream("a.wav", settings=test_settings))
    assert state["call_id"]
