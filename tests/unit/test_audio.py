"""Unit tests for utils/audio.py — validation & transcription."""

import wave
from pathlib import Path

import pytest

from utils.audio import (
    MAX_FILE_BYTES,
    SUPPORTED_EXTENSIONS,
    probe_audio,
    transcribe_audio,
    validate_audio_file,
)


def _make_wav(path: Path, seconds: float = 0.5, sr: int = 16000):
    n = int(seconds * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n)
    return path


def test_supported_extensions_set():
    assert ".wav" in SUPPORTED_EXTENSIONS
    assert ".mp3" in SUPPORTED_EXTENSIONS


def test_validate_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        validate_audio_file(tmp_path / "does_not_exist.wav")


def test_validate_unsupported_extension_raises(tmp_path):
    bad = tmp_path / "bad.exe"
    bad.write_bytes(b"data")
    with pytest.raises(ValueError):
        validate_audio_file(bad)


def test_probe_wav_returns_audio_info(tmp_path):
    wav = _make_wav(tmp_path / "a.wav")
    info = probe_audio(wav)
    assert info.path == wav
    assert info.format == "wav"
    assert info.size_bytes > 0


def test_validate_ok_for_valid_wav(tmp_path):
    wav = _make_wav(tmp_path / "ok.wav")
    info = validate_audio_file(wav)
    assert isinstance(info.size_bytes, int)


def test_validate_rejects_oversize(tmp_path, monkeypatch):
    big = tmp_path / "big.wav"
    big.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
    with pytest.raises(ValueError):
        validate_audio_file(big)


def test_transcribe_audio_with_mocked_whisper(tmp_path, monkeypatch):
    wav = _make_wav(tmp_path / "t.wav")

    class FakeSeg:
        def __init__(self, s, e, t, lp=None):
            self.start, self.end, self.text = s, e, t
            self.avg_logprob = lp if lp is not None else -0.5

    class FakeInfo:
        language = "en"
        duration = 1.5

    class FakeModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, path, **kw):
            segs = [FakeSeg(0.0, 0.5, "Hello"), FakeSeg(0.5, 1.0, "world")]
            return iter(segs), FakeInfo()

    monkeypatch.setattr("faster_whisper.WhisperModel", FakeModel)
    out = transcribe_audio(wav, model_size="tiny")
    assert out["text"] == "Hello world"
    assert len(out["segments"]) == 2
    assert out["language"] == "en"
    assert out["duration_seconds"] == 1.5


def test_probe_audio_uses_ffprobe_when_available(tmp_path, monkeypatch):
    import utils.audio as audio_mod

    wav = _make_wav(tmp_path / "x.wav")

    monkeypatch.setattr(
        audio_mod.subprocess,
        "check_output",
        lambda cmd, **kw: "8.5\n44100\n2\n",
    )

    info = probe_audio(wav)
    assert info.duration_seconds == 8.5
    assert info.sample_rate == 44100
    assert info.channels == 2


def test_probe_audio_survives_ffprobe_failure(tmp_path, monkeypatch):
    import utils.audio as audio_mod

    wav = _make_wav(tmp_path / "x.wav")

    def boom(cmd, **kw):
        raise RuntimeError("ffprobe missing")

    monkeypatch.setattr(audio_mod.subprocess, "check_output", boom)

    info = probe_audio(wav)
    assert info is not None


def test_probe_audio_survives_mutagen_failure(tmp_path, monkeypatch):
    wav = _make_wav(tmp_path / "x.wav")

    def boom(*a, **kw):
        raise RuntimeError("mutagen broken")

    monkeypatch.setattr("mutagen.File", boom)

    info = probe_audio(wav)
    assert info is not None
