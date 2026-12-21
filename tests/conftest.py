"""Shared fixtures for the Call Center Intelligence test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make the src layout importable without installing the package.
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from utils.config import Settings  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_whisper_model_cache():
    """Clear the module-level Whisper model cache between tests so a fake model
    constructed in one test never leaks into the next."""
    try:
        from utils.audio import _MODEL_CACHE

        _MODEL_CACHE.clear()
    except Exception:
        pass
    yield
    try:
        from utils.audio import _MODEL_CACHE

        _MODEL_CACHE.clear()
    except Exception:
        pass


@pytest.fixture()
def test_settings(tmp_path):
    """Isolated settings with a temp data dir (no real DB / files)."""
    settings = Settings(project_root=tmp_path)
    settings.data_dir = tmp_path / "data"
    settings.db_path = tmp_path / "data" / "db" / "calls.db"
    settings.out_dir = tmp_path / "data" / "outputs"
    settings.sample_dir = tmp_path / "data" / "samples"
    for d in (settings.data_dir, settings.db_path.parent, settings.out_dir, settings.sample_dir):
        d.mkdir(parents=True, exist_ok=True)
    settings.primary_provider = "GROQ"
    settings.llm_chain = ["GROQ", "GEMINI", "OPENAI"]
    settings.groq_api_key = "test-groq-key"
    settings.gemini_api_key = "test-gemini-key"
    settings.openai_api_key = "test-openai-key"
    settings.whisper_model = "tiny"
    return settings


@pytest.fixture()
def sample_audio(tmp_path):
    """A tiny valid WAV file (PCM silence) that passes audio validation."""
    import wave

    from utils.audio import _to_wav_ffmpeg  # noqa: F401 - not used, just import sanity

    wav_path = tmp_path / "sample.wav"
    n_frames = 8000  # 0.5s at 16kHz
    framerate = 16000
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(framerate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return wav_path


@pytest.fixture()
def mock_transcript():
    return (
        "Hello, this is customer service. How can I help you today? "
        "I need to cancel my subscription. I was charged twice this month. "
        "I am very frustrated with this. Please fix it now. "
        "Thank you for your help. Bye."
    )


@pytest.fixture(autouse=False)
def reset_guard_state():
    # Captcha store is module-global; nothing to reset here for unit tests.
    yield
