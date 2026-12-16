"""Unit tests for services/captcha.py and services/llm.py."""

from services.captcha import new_challenge, verify_challenge
from services.llm import _make_chat, extract_json
from utils.config import Settings


def test_captcha_challenge_issue_and_verify():
    ch = new_challenge()
    assert ch.token
    assert len(ch.challenge) >= 4
    # verify: correct answer (case-insensitive)
    assert verify_challenge(ch.token, ch.challenge) is True


def test_captcha_wrong_answer_fails():
    ch = new_challenge()
    assert verify_challenge(ch.token, "WRONG") is False


def test_captcha_unknown_token_fails():
    assert verify_challenge("nonexistent", "ANYTHING") is False


def test_captcha_empty_answer_fails():
    ch = new_challenge()
    assert verify_challenge(ch.token, "") is False


def test_captcha_challenge_is_consumed():
    # A challenge can only be consumed once.
    ch = new_challenge()
    assert verify_challenge(ch.token, ch.challenge) is True
    assert verify_challenge(ch.token, ch.challenge) is False


def test_extract_json_plain():
    assert extract_json('{"a": 1, "b": "x"}') == {"a": 1, "b": "x"}


def test_extract_json_with_code_fence():
    fenced = 'Here is the answer:\n```json\n{"intent": "billing", "confidence": 0.9}\n```'
    assert extract_json(fenced)["intent"] == "billing"


def test_extract_json_garbage_returns_empty():
    assert extract_json("not json at all") == {}


def test_extract_json_empty_returns_empty():
    assert extract_json("") == {}


def test_make_chat_unknown_provider_raises():
    s = Settings()
    try:
        _make_chat(s, "UNKNOWN")
        assert False, "should have raised"
    except RuntimeError:
        pass


def test_make_chat_missing_key_raises():
    s = Settings(groq_api_key="")
    try:
        _make_chat(s, "GROQ")
        assert False, "should have raised"
    except RuntimeError as exc:
        assert "API key" in str(exc)
