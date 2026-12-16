"""Unit tests for services/llm.py — multi-LLM fallback chain."""

import pytest

from services import llm as llm_mod
from utils.config import Settings


class _FakeResp:
    def __init__(self, text):
        self.content = text


class _FakeChat:
    def __init__(self, text):
        self._text = text

    def invoke(self, messages):
        return _FakeResp(self._text)


def _settings_with(chain=("GROQ", "GEMINI", "OPENAI")):
    s = Settings(
        primary_provider=chain[0],
        llm_chain=list(chain),
        groq_api_key="x",
        gemini_api_key="x",
        openai_api_key="x",
    )
    return s


def test_chain_primary_succeeds(monkeypatch):
    s = _settings_with()
    monkeypatch.setattr(
        llm_mod, "_make_chat", lambda settings, provider, fallback=False: _FakeChat('{"intent":"billing"}')
    )
    result = llm_mod.run_chain(s, [{"role": "user", "content": "hi"}])
    assert result.provider == "GROQ"
    assert "intent" in result.text


def test_chain_falls_back_through_chain(monkeypatch):
    s = _settings_with()
    attempts = []

    def fake_make(settings, provider, fallback=False):
        attempts.append((provider, fallback))
        if provider == "GROQ":
            raise RuntimeError("groq rate limited")
        return _FakeChat('{"intent":"other"}')

    monkeypatch.setattr(llm_mod, "_make_chat", fake_make)
    result = llm_mod.run_chain(s, [{"role": "user", "content": "hi"}])
    assert result.provider == "GEMINI"
    assert ("GROQ", False) in attempts
    assert ("GROQ", True) in attempts  # fallback model tried too


def test_chain_all_fail_raises(monkeypatch):
    s = _settings_with()

    def fake_make(settings, provider, fallback=False):
        raise RuntimeError("boom")

    monkeypatch.setattr(llm_mod, "_make_chat", fake_make)
    with pytest.raises(RuntimeError):
        llm_mod.run_chain(s, [{"role": "user", "content": "hi"}])


def test_chain_records_failed_attempts(monkeypatch):
    s = _settings_with()

    def fake_make(settings, provider, fallback=False):
        if provider == "GROQ":
            raise RuntimeError("q")
        return _FakeChat("{}")

    monkeypatch.setattr(llm_mod, "_make_chat", fake_make)
    result = llm_mod.run_chain(s, [{"role": "user", "content": "hi"}])
    # the GROQ attempts are recorded as failed
    failed = [a for a in result.attempts if a.provider == "GROQ"]
    assert len(failed) >= 1
    assert all(not a.ok for a in failed)


def test_run_json_uses_chain_and_parses(monkeypatch):
    s = _settings_with()
    monkeypatch.setattr(
        llm_mod,
        "_make_chat",
        lambda settings, provider, fallback=False: _FakeChat('{"sentiment":"negative","confidence":0.7}'),
    )
    parsed, result = llm_mod.run_json(s, [{"role": "user", "content": "hi"}])
    assert parsed["sentiment"] == "negative"
    assert result.provider == "GROQ"


def test_chain_primary_param_overrides_settings(monkeypatch):
    s = _settings_with()
    monkeypatch.setattr(llm_mod, "_make_chat", lambda settings, provider, fallback=False: _FakeChat("{}"))
    result = llm_mod.run_chain(s, [{"role": "user", "content": "hi"}], primary="OPENAI")
    assert result.provider == "OPENAI"
