"""S5 tests — device auto-detect, decode settings, audio cache, cleanup, diarization.

All fakes are local; no real model is loaded and no network is touched.
"""

import wave
from pathlib import Path

import pytest

import utils.audio as audio_mod
from utils.audio import (
    DECODE_SETTINGS_VERSION,
    audio_sha256,
    resolve_device,
    transcribe_audio,
    transcription_cache_key,
)
from utils.diarize import label_speakers
from utils.transcript_clean import clean_transcript

# --- helpers -----------------------------------------------------------------


def _make_wav(path: Path, seconds=0.5, sr=16000):
    n = int(seconds * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n)
    return path


@pytest.fixture(autouse=True)
def _clear_model_cache():
    audio_mod._MODEL_CACHE.clear()
    yield
    audio_mod._MODEL_CACHE.clear()


class _FakeWord:
    def __init__(self, start, end, word, probability=0.9):
        self.start, self.end, self.word, self.probability = start, end, word, probability


class _FakeSeg:
    def __init__(self, s, e, t, words=None):
        self.start, self.end, self.text = s, e, t
        self.words = words
        self.avg_logprob = -0.5


class _FakeInfo:
    def __init__(self, lang="en", dur=1.5):
        self.language = lang
        self.duration = dur


class _RecordingModel:
    """Fake WhisperModel — records transcribe kwargs, returns fixed segments."""

    last_kwargs = None
    constructed = 0

    def __init__(self, *a, **k):
        type(self).constructed += 1

    def transcribe(self, path, **kw):
        type(self).last_kwargs = kw
        segs = [
            _FakeSeg(
                0.0,
                0.9,
                "Thank you for calling support",
                words=[_FakeWord(0.0, 0.3, "Thank"), _FakeWord(0.3, 0.6, "you")],
            ),
            _FakeSeg(1.4, 2.0, "Hi, I called about a charge", words=[_FakeWord(1.4, 1.8, "Hi")]),
        ]
        return iter(segs), _FakeInfo()


class _FailingCudaModel:
    def __init__(self, *a, **k):
        device = k.get("device")
        if device == "cuda":
            raise RuntimeError("CUDA not available")

    def transcribe(self, path, **kw):
        return iter([]), _FakeInfo()


class _SentinelModel:
    pass


@pytest.fixture
def fake_whisper(monkeypatch):
    monkeypatch.setattr("faster_whisper.WhisperModel", _RecordingModel)
    _RecordingModel.constructed = 0
    _RecordingModel.last_kwargs = None
    return _RecordingModel


# --- decode settings & kwargs -------------------------------------------------


def test_transcribe_passes_decode_settings(tmp_path, fake_whisper):
    wav = _make_wav(tmp_path / "d.wav")
    transcribe_audio(wav, model_size="tiny")
    kw = fake_whisper.last_kwargs
    assert kw["beam_size"] == 1
    assert kw["condition_on_previous_text"] is False
    assert kw["word_timestamps"] is True
    assert kw["vad_filter"] is True


def test_words_keep_start_end_word_probability(tmp_path, fake_whisper):
    wav = _make_wav(tmp_path / "w.wav")
    out = transcribe_audio(wav, model_size="tiny")
    first = out["segments"][0]
    assert first["words"][0] == {"start": 0.0, "end": 0.3, "word": "Thank", "probability": 0.9}
    assert first["words"][1]["word"] == "you"


# --- device resolution ---------------------------------------------------------


def test_resolve_device_auto_without_cuda(monkeypatch):
    import ctranslate2

    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 0)
    assert resolve_device("auto") == ("cpu", "int8")


def test_resolve_device_auto_with_cuda(monkeypatch):
    import ctranslate2

    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 1)
    assert resolve_device("auto") == ("cuda", "float16")


def test_resolve_device_explicit(monkeypatch):
    assert resolve_device("cpu") == ("cpu", "int8")
    assert resolve_device("cuda") == ("cuda", "float16")


def test_cuda_load_failure_falls_back_to_cpu(monkeypatch, tmp_path):
    import ctranslate2

    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 1)

    attempts = []

    def _factory(*args, **kwargs):
        attempts.append(kwargs.get("device"))
        if kwargs.get("device") == "cuda":
            raise RuntimeError("CUDA not available")
        return _RecordingModel()

    monkeypatch.setattr("faster_whisper.WhisperModel", _factory)
    monkeypatch.setattr(audio_mod.logger, "warning", lambda *a, **k: None)

    wav = _make_wav(tmp_path / "f.wav")
    out = transcribe_audio(wav, model_size="tiny", device="auto")
    assert attempts == ["cuda", "cpu"]
    assert out["device"] == "cpu"


# --- cache key ------------------------------------------------------------------


def test_cache_key_contains_version(tmp_path):
    wav = _make_wav(tmp_path / "k.wav")
    raw = audio_sha256(wav)
    key = transcription_cache_key(raw, "base", None)
    assert key == f"{raw}|base|auto|{DECODE_SETTINGS_VERSION}"
    assert DECODE_SETTINGS_VERSION in key


def test_cache_hit_skips_model_load(test_settings, tmp_path, monkeypatch):
    """Second run of the same audio must not construct the model."""
    import workflow

    calls = {"n": 0}

    class _CountingModel:
        def __init__(self, *a, **k):
            calls["n"] += 1

        def transcribe(self, path, **kw):
            segs = [_FakeSeg(0.0, 0.9, "Thank you for calling", words=[_FakeWord(0.0, 0.3, "Thank")])]
            return iter(segs), _FakeInfo()

    monkeypatch.setattr("faster_whisper.WhisperModel", _CountingModel)
    wav = _make_wav(tmp_path / "hit.wav")

    first = workflow.run_pipeline(str(wav), settings=test_settings)
    assert first["status"] == "processed"
    assert calls["n"] == 1  # model constructed once

    second = workflow.run_pipeline(str(wav), settings=test_settings)
    assert second["status"] == "processed"
    assert calls["n"] == 1  # cache hit — model not re-constructed
    assert second["transcript"] == first["transcript"]


def test_cache_stores_only_redacted_text(test_settings, tmp_path, monkeypatch):
    import workflow
    from services.db import get_cached_transcription
    from utils.audio import DECODE_SETTINGS_VERSION, audio_sha256, transcription_cache_key

    class _PiiModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, path, **kw):
            segs = [
                _FakeSeg(0.0, 1.0, "call me at 555-123-4567", words=[_FakeWord(0.0, 0.5, "555-123-4567")])
            ]
            return iter(segs), _FakeInfo()

    monkeypatch.setattr("faster_whisper.WhisperModel", _PiiModel)
    wav = _make_wav(tmp_path / "pii.wav")
    first = workflow.run_pipeline(str(wav), settings=test_settings)
    assert first["status"] == "processed"

    raw = audio_sha256(wav)
    key = transcription_cache_key(raw, test_settings.whisper_model, "auto")
    cached = get_cached_transcription(test_settings, key)
    assert cached is not None
    assert cached["decode_settings_version"] == DECODE_SETTINGS_VERSION
    assert "555-123-4567" not in str(cached)


# --- no_speech --------------------------------------------------------------------


def test_no_speech_result_is_persisted(test_settings, tmp_path, monkeypatch):
    import workflow
    from services.db import get_call

    class _SilenceModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, path, **kw):
            segs = [_FakeSeg(0.0, 0.8, "[BLANK_AUDIO]"), _FakeSeg(1.0, 1.5, "[ Silence ]")]
            return iter(segs), _FakeInfo()

    monkeypatch.setattr("faster_whisper.WhisperModel", _SilenceModel)
    wav = _make_wav(tmp_path / "silence.wav")
    result = workflow.run_pipeline(str(wav), settings=test_settings)
    assert result["status"] == "no_speech"
    call = get_call(test_settings, result["call_id"])
    assert call is not None
    assert call["status"] == "no_speech"


# --- cleanup ------------------------------------------------------------------


def test_clean_transcript_removes_tags_and_empty():
    segs = [
        {"start": 0.0, "end": 0.5, "text": "[BLANK_AUDIO]"},
        {"start": 0.6, "end": 1.0, "text": "[ Silence ]"},
        {"start": 1.0, "end": 1.5, "text": "[Music]"},
        {"start": 1.5, "end": 2.0, "text": "(music)"},
        {"start": 2.0, "end": 2.5, "text": "[ ✦ ♪♪ music ♪♪ ]"},
        {"start": 2.5, "end": 3.0, "text": "hello"},
    ]
    out = clean_transcript(segs)
    assert [s["text"] for s in out] == ["hello"]


def test_clean_transcript_collapses_repeat_loops():
    segs = [
        {"start": 0.0, "end": 0.4, "text": "thank you"},
        {"start": 0.5, "end": 0.9, "text": "thank you"},
        {"start": 1.0, "end": 1.4, "text": "thank you"},
        {"start": 1.5, "end": 1.9, "text": "thank you"},
        {"start": 2.0, "end": 2.4, "text": "goodbye"},
    ]
    out = clean_transcript(segs)
    texts = [s["text"] for s in out]
    assert texts == ["thank you", "goodbye"]


def test_clean_transcript_collapses_whitespace():
    segs = [{"start": 0.0, "end": 1.0, "text": "  a   b\n\nc  "}]
    out = clean_transcript(segs)
    assert out[0]["text"] == "a b c"


def test_clean_transcript_returns_empty_when_nothing_speech_like_remains():
    assert clean_transcript([{"start": 0.0, "end": 0.5, "text": "[BLANK_AUDIO]"}]) == []


def test_clean_transcript_handles_object_segments():
    """Segments passed as objects (with .text/.start/.end) are cleaned too."""

    class FakeSegment:
        def __init__(self, start, end, text):
            self.start = start
            self.end = end
            self.text = text

    out = clean_transcript([FakeSegment(0.0, 1.0, "[BLANK_AUDIO] hello"), FakeSegment(1.0, 2.0, "")])
    assert [s["text"] for s in out] == ["hello"]
    assert out[0]["start"] == 0.0
    assert out[0]["end"] == 1.0

    assert clean_transcript([]) == []


# --- speaker labelling ---------------------------------------------------------


def test_label_speakers_two_dialogues():
    dialogue = [
        {"start": 0.0, "end": 1.0, "text": "Hi, I need help"},
        {"start": 1.8, "end": 2.4, "text": "Thank you for calling support"},
        {"start": 3.2, "end": 4.0, "text": "I was charged twice"},
        {"start": 4.8, "end": 5.6, "text": "How can I help?"},
    ]
    labelled = label_speakers(dialogue)
    speakers = [s["speaker"] for s in labelled]
    assert speakers == ["Customer", "Agent", "Customer", "Agent"]

    dialogue2 = [
        {"start": 0.0, "end": 1.0, "text": "Hello, my name is Alice"},
        {"start": 1.8, "end": 2.4, "text": "Hi, I called about a refund"},
        {"start": 3.2, "end": 3.8, "text": "Sure, let me check"},
        {"start": 4.6, "end": 5.2, "text": "Great, when will it arrive"},
    ]
    labelled2 = label_speakers(dialogue2)
    speakers2 = [s["speaker"] for s in labelled2]
    assert speakers2 == ["Agent", "Customer", "Agent", "Customer"]


def test_label_speakers_alternates_after_last_cue_turn():
    # A trailing non-cue turn after the last cue turn must flip to Customer.
    segs = [
        {"start": 0.0, "end": 1.0, "text": "Thank you for calling"},
        {"start": 1.8, "end": 2.2, "text": "Please repeat, one more"},
        {"start": 3.0, "end": 3.6, "text": "Thank you again"},
        {"start": 4.4, "end": 5.0, "text": "One more thing"},
    ]
    labelled = label_speakers(segs)
    speakers = [s["speaker"] for s in labelled]
    assert speakers == ["Agent", "Customer", "Agent", "Customer"]


def test_label_speakers_no_cues_starts_with_customer():
    segs = [
        {"start": 0.0, "end": 1.0, "text": "hello"},
        {"start": 1.8, "end": 2.4, "text": "hi there"},
        {"start": 3.2, "end": 3.8, "text": "how are you"},
    ]
    labelled = label_speakers(segs)
    speakers = [s["speaker"] for s in labelled]
    assert speakers == ["Customer", "Agent", "Customer"]
