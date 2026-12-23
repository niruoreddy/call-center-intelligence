"""Security invariant: PII never reaches the LLM or the database.

Every message that leaves this process to an LLM provider is redacted first
(services.llm.run_chain, last step before the provider call). The transcript
held in the state is the redacted text. LLM output is redacted before storage.
"""

import wave
from pathlib import Path
from types import SimpleNamespace

import services.llm as llm_mod
import workflow
from services.db import get_call

RAW_SSN = "123-45-6789"
RAW_CARD = "4111 1111 1111 1111"
RAW_EMAIL = "alice@example.com"
RAW_PHONE = "555-123-4567"
RAW_IPV4 = "192.168.1.100"
RAW_API_KEY = "sk-live-1234567890abcdefghijkl"

RAW_PII_VALUES = [RAW_SSN, RAW_CARD, RAW_EMAIL, RAW_PHONE, RAW_IPV4, RAW_API_KEY]

AGENT_MARKERS = [
    "intent-classification",
    "sentiment-analysis",
    "call-quality scoring",
    "call-summarization",
    "escalation-triage",
]

SUMMARIZE_WITH_PII = (
    '{"summary":"Customer asked about a refund. SSN 123-45-6789 is on file.",'
    '"key_points":["charged twice","refund asked"],'
    '"resolution":"refund issued to alice@example.com"}'
)


def _make_wav(path: Path, seconds=0.5, sr=16000):
    n = int(seconds * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n)
    return path


class _FakeSeg:
    def __init__(self, s, e, t, lp=-0.5):
        self.start, self.end, self.text, self.avg_logprob = s, e, t, lp


class _FakeInfo:
    def __init__(self, lang="en", dur=1.5):
        self.language = lang
        self.duration = dur


def _fake_model_cls(text_and_segments):
    class FakeModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, path, **kw):
            segs = [_FakeSeg(s[0], s[1], s[2]) for s in text_and_segments]
            return iter(segs), _FakeInfo()

    return FakeModel


def _fake_chat_factory(recorded, overrides=None):
    overrides = overrides or {}

    class FakeChat:
        def invoke(self, messages):
            texts = [m.content for m in messages if m.content]
            recorded.extend(texts)
            system = next((m.content for m in messages if m.type == "system"), "")
            if "intent-classification" in system:
                content = '{"intent":"billing","confidence":0.9,"rationale":"billing issue","sub_category":"charge"}'
            elif "sentiment-analysis" in system:
                content = '{"sentiment":"neutral","confidence":0.8,"overall_score":0.1,"rationale":"ok"}'
            elif "call-quality scoring" in system:
                content = (
                    '{"dimensions":{'
                    '"professionalism":{"score":70,"justification":"Good manner [00:00]."},'
                    '"empathy":{"score":70,"justification":"Empathetic [00:00]."},'
                    '"problem_resolution":{"score":70,"justification":"Resolved [00:00]."},'
                    '"compliance":{"score":70,"justification":"Compliant [00:00]."},'
                    '"clarity":{"score":70,"justification":"Clear [00:00]."}},'
                    '"compliance_flags":[],"rationale":"ok"}'
                )
            elif "call-summarization" in system:
                content = overrides.get(
                    "summarize",
                    '{"summary":"Customer asked about a refund.","key_points":["charged twice"],"resolution":"done"}',
                )
            elif "escalation-triage" in system:
                content = '{"escalate":false,"priority":"low","reason":"fine","suggested_queue":"standard"}'
            else:
                content = '{"ok":true}'
            return SimpleNamespace(content=content)

    return FakeChat()


def _install_fake_llm(monkeypatch, recorded, overrides=None):
    fake = _fake_chat_factory(recorded, overrides)
    monkeypatch.setattr(llm_mod, "_make_chat", lambda *a, **k: fake)


def _run_full_pipeline(test_settings, monkeypatch, tmp_path, overrides=None):
    wav = _make_wav(tmp_path / "call.wav")
    raw_transcript_segments = [
        (0.0, 0.5, f"Hello, my SSN is {RAW_SSN}."),
        (0.5, 1.0, f"My card is {RAW_CARD} and my email is {RAW_EMAIL}."),
        (1.0, 1.5, f"Call {RAW_PHONE}, server at {RAW_IPV4}, key {RAW_API_KEY}."),
    ]
    monkeypatch.setattr("faster_whisper.WhisperModel", _fake_model_cls(raw_transcript_segments))
    recorded: list[str] = []
    _install_fake_llm(monkeypatch, recorded, overrides)
    result = workflow.run_pipeline(str(wav), settings=test_settings)
    return result, recorded


def test_full_pipeline_pii_never_reaches_any_agent(test_settings, tmp_path, monkeypatch):
    result, recorded = _run_full_pipeline(test_settings, monkeypatch, tmp_path)

    # The transcript held a card number and an SSN: they are masked everywhere, and a person must
    # still look — the call is held for review and a ticket names why.
    assert result["status"] == "pending_review"
    assert "sensitive data detected: credit_card, ssn" in result["review_reason"]
    assert result["ticket_ref"].startswith("T-")

    # Every recorded message seen by the provider must carry no raw PII.
    assert recorded, "fake LLM never received a message"
    for content in recorded:
        for raw in RAW_PII_VALUES:
            assert raw not in content, f"raw PII {raw!r} reached the LLM: {content!r}"

    # All five agents were called, each exactly once.
    for marker in AGENT_MARKERS:
        assert any(marker in m for m in recorded), f"agent {marker!r} never called"
    counts = {marker: sum(1 for m in recorded if marker in m) for marker in AGENT_MARKERS}
    assert counts == dict.fromkeys(AGENT_MARKERS, 1)

    # The saved call carries no raw PII (transcript, summary, points, segments, notes).
    call = get_call(test_settings, result["call_id"])
    assert call is not None
    saved_blob = "\n".join(
        [
            call.get("transcript", ""),
            call.get("redacted_text", ""),
            call.get("summary", ""),
            call.get("resolution", ""),
            call.get("escalation_reason", ""),
            call.get("llm_error", ""),
            "\n".join(call.get("key_points", []) or []),
            "\n".join(call.get("notes", []) or []),
            "\n".join(s.get("text", "") for s in call.get("segments", [])),
        ]
    )
    for raw in RAW_PII_VALUES:
        assert raw not in saved_blob, f"raw PII {raw!r} leaked into the saved call"
    assert "[SSN]" in saved_blob or "[CREDIT_CARD]" in saved_blob


def test_run_chain_redacts_outgoing_message(test_settings, monkeypatch):
    recorded: list[str] = []
    _install_fake_llm(monkeypatch, recorded)
    llm_mod.run_chain(
        test_settings,
        [{"role": "user", "content": f"leak {RAW_SSN} {RAW_EMAIL} {RAW_PHONE}"}],
    )
    assert recorded
    for content in recorded:
        for raw in (RAW_SSN, RAW_EMAIL, RAW_PHONE):
            assert raw not in content
        assert "[SSN]" in content or "[PHONE]" in content
        assert "[EMAIL]" in content


def test_llm_output_echoing_pii_is_redacted_before_storage(test_settings, tmp_path, monkeypatch):
    result, _ = _run_full_pipeline(test_settings, monkeypatch, tmp_path, {"summarize": SUMMARIZE_WITH_PII})
    assert result["status"] == "pending_review"  # card + SSN in the call: masked, but held for a supervisor
    call = get_call(test_settings, result["call_id"])
    assert call is not None
    saved_blob = "\n".join(
        [
            call.get("transcript", ""),
            call.get("summary", ""),
            call.get("resolution", ""),
            "\n".join(call.get("key_points", []) or []),
            "\n".join(s.get("text", "") for s in call.get("segments", [])),
        ]
    )
    for raw in (RAW_SSN, RAW_EMAIL):
        assert raw not in saved_blob, f"raw PII {raw!r} leaked into the saved call"
    assert "[SSN]" in call.get("summary", "")
