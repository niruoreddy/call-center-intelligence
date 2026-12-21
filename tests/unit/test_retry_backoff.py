"""Unit tests — retry with exponential backoff (tenacity) in services/llm.py.

Every test uses a patched `_sleep` so no real wait ever happens, and asserts the
exponential schedule and the attempt counts.
"""

import pytest

from services import llm as llm_mod
from utils.config import Settings


def _settings_with(chain=("GROQ", "GEMINI"), attempts=3, backoff=1.0):
    return Settings(
        primary_provider=chain[0],
        llm_chain=list(chain),
        groq_api_key="x",
        gemini_api_key="x",
        openai_api_key="x",
        llm_max_attempts=attempts,
        llm_backoff_base=backoff,
    )


class _FakeResp:
    def __init__(self, text):
        self.content = text


class _AlwaysFailChat:
    def __init__(self, exc, invokes):
        self._exc = exc
        self._invokes = invokes

    def invoke(self, messages):
        self._invokes.append(1)
        raise self._exc


class _FakeChat:
    def __init__(self, text):
        self._text = text

    def invoke(self, messages):
        return _FakeResp(self._text)


def test_transient_error_is_retried_with_exponential_backoff(monkeypatch):
    settings = _settings_with(chain=("GROQ",), attempts=5, backoff=1.5)
    sleeps = []
    invokes = []

    monkeypatch.setattr(llm_mod, "_sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(
        llm_mod,
        "_make_chat",
        lambda settings, provider, fallback=False: _AlwaysFailChat(RuntimeError("timed out"), invokes),
    )

    with pytest.raises(RuntimeError):
        llm_mod.run_chain(settings, [{"role": "user", "content": "hi"}])

    # Two model-modes (primary + fallback) × 5 attempts each = 10 invokes.
    assert len(invokes) == 10
    # Two modes × 4 sleeps between the 5 attempts each = 8 sleeps.
    assert len(sleeps) == 8
    # Exponential growth per mode, floored at 1.0 and capped at 8.0 (+ jitter <= 0.5).
    assert 1.5 <= sleeps[0] <= 2.0
    assert 3.0 <= sleeps[1] <= 3.5
    assert 6.0 <= sleeps[2] <= 6.5
    assert 8.0 <= sleeps[3] <= 8.5  # multiplier*2^3 over the cap
    assert sleeps[1] > sleeps[0]


def test_no_retry_on_auth_errors(monkeypatch):
    settings = _settings_with(chain=("GROQ", "GEMINI"), attempts=3)
    sleeps = []
    invokes = []

    monkeypatch.setattr(llm_mod, "_sleep", lambda s: sleeps.append(s))

    def make_chat(settings, provider, fallback=False):
        if provider == "GROQ":
            return _AlwaysFailChat(RuntimeError("401 unauthorized - invalid api key"), invokes)
        return _FakeChat('{"intent":"other"}')

    monkeypatch.setattr(llm_mod, "_make_chat", make_chat)

    result = llm_mod.run_chain(settings, [{"role": "user", "content": "hi"}])

    assert result.provider == "GEMINI"
    assert not sleeps  # auth errors are never retried
    # One attempt per GROQ model-mode (primary + fallback), then GEMINI.
    assert len(invokes) == 2
    assert all(not a.ok for a in result.attempts)


def test_falls_back_to_next_provider_after_exhausted_retries(monkeypatch):
    settings = _settings_with(chain=("GROQ", "GEMINI"), attempts=2)
    sleeps = []
    invokes = []

    monkeypatch.setattr(llm_mod, "_sleep", lambda s: sleeps.append(s))

    def make_chat(settings, provider, fallback=False):
        if provider == "GROQ":
            return _AlwaysFailChat(RuntimeError("connection refused"), invokes)
        return _FakeChat('{"intent":"other"}')

    monkeypatch.setattr(llm_mod, "_make_chat", make_chat)

    result = llm_mod.run_chain(settings, [{"role": "user", "content": "hi"}])

    assert result.provider == "GEMINI"
    # GROQ: 2 model-modes × 2 attempts = 4 invokes, 2 sleeps.
    assert len(invokes) == 4
    assert len(sleeps) == 2
    # The recorded attempts are all failed (the winner is not recorded as an attempt).
    assert len(result.attempts) == 4
    assert all(not a.ok for a in result.attempts)


def test_success_after_transient_failure_is_recorded(monkeypatch):
    settings = _settings_with(chain=("GROQ",), attempts=3)
    sleeps = []

    monkeypatch.setattr(llm_mod, "_sleep", lambda s: sleeps.append(s))

    seen = {"n": 0}

    class FlakyChat:
        def invoke(self, messages):
            seen["n"] += 1
            if seen["n"] <= 2:
                raise RuntimeError("timed out")
            return _FakeResp('{"intent":"billing"}')

    monkeypatch.setattr(llm_mod, "_make_chat", lambda settings, provider, fallback=False: FlakyChat())

    result = llm_mod.run_chain(settings, [{"role": "user", "content": "hi"}])

    assert result.provider == "GROQ"
    assert seen["n"] == 3
    assert len(sleeps) == 2
    # Exactly the two failed attempts are recorded (the winning call is not).
    assert len(result.attempts) == 2
    assert all(not a.ok for a in result.attempts)
    assert all(a.provider == "GROQ" for a in result.attempts)


def test_settings_drive_attempts_and_backoff(monkeypatch):
    settings = _settings_with(chain=("GROQ",), attempts=2, backoff=3.0)
    sleeps = []

    monkeypatch.setattr(llm_mod, "_sleep", lambda s: sleeps.append(s))

    invokes = []

    monkeypatch.setattr(
        llm_mod,
        "_make_chat",
        lambda settings, provider, fallback=False: _AlwaysFailChat(RuntimeError("timed out"), invokes),
    )

    with pytest.raises(RuntimeError):
        llm_mod.run_chain(settings, [{"role": "user", "content": "hi"}])

    # attempts=2 → one sleep per model-mode (2 modes) = 2 sleeps.
    assert len(sleeps) == 2
    # backoff base 3.0 → first wait is 3.0 (min 1.0, multiplier*2^0 = 3.0).
    assert 3.0 <= sleeps[0] <= 3.5
