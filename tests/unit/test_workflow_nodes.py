"""Unit tests for the workflow nodes (routing + intake gate)."""

import wave
from pathlib import Path

import workflow


def _make_wav(path: Path, seconds=0.3, sr=16000):
    n = int(seconds * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n)
    return path


def test_route_after_intake_blocked():
    assert workflow.route_after_intake({"guard_blocked": True}) == "blocked"


def test_route_after_intake_proceed():
    assert workflow.route_after_intake({"guard_blocked": False}) == "proceed"


def test_route_after_transcribe_blocked():
    assert workflow.route_after_transcribe({"guard_blocked": True}) == "blocked"


def test_route_after_transcribe_failed():
    assert workflow.route_after_transcribe({"status": "failed", "guard_blocked": False}) == "failed"


def test_route_after_transcribe_agents():
    assert workflow.route_after_transcribe({"status": "transcribed", "guard_blocked": False}) == "agents"


def test_intake_no_audio_blocks(test_settings):
    state = {"audio_path": "", "notes": [], "settings": test_settings}
    out = workflow.intake_node(state)
    assert out["guard_blocked"] is True
    assert out["status"] == "failed"


def test_intake_invalid_audio_blocks(test_settings, tmp_path):
    bad = tmp_path / "bad.exe"
    bad.write_bytes(b"nope")
    state = {"audio_path": str(bad), "notes": [], "settings": test_settings}
    out = workflow.intake_node(state)
    assert out["guard_blocked"] is True
    assert out["status"] == "failed"


def test_intake_valid_benign_audio_proceeds(test_settings, tmp_path):
    wav = _make_wav(tmp_path / "ok.wav")
    state = {"audio_path": str(wav), "notes": [], "settings": test_settings}
    out = workflow.intake_node(state)
    assert out["guard_blocked"] is False
    assert out["status"] == "intake"
