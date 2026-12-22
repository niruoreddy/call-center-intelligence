"""Multi-LLM fallback chain.

The chain tries a primary provider first, then falls back through the configured
chain. Each provider is only instantiated if its API key is configured, so the
system is robust when only one or two keys are present. Calls are made with
deterministic temperature=0.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

from security.guard import redact_pii
from utils.config import Settings

# --- Retry policy (tenacity) ---------------------------------------------------

# Transient errors are worth retrying; auth errors and malformed/non-transient
# errors are not. Classification is heuristic over the exception class name and
# message — never by blind substring of the provider body.
_AUTH_MARKERS = (
    "auth",
    "unauthor",
    "forbidden",
    "permission",
    "access denied",
    "api key",
    "invalid api",
    "401",
    "403",
)
_TRANSIENT_WORDS = (
    "timeout",
    "timed out",
    "time out",
    "connection",
    "connect",
    "network",
    "rate",
    "too many",
    "unavailable",
    "overloaded",
    "temporarily",
    "try again",
)
_STATUS_RE = re.compile(r"\b(429|5\d\d)\b")


def is_transient_llm_error(exc: BaseException) -> bool:
    """Return True for retryable errors (timeouts, connection errors, rate limits,
    5xx). Auth errors and anything unknown are never retried."""
    text = f"{type(exc).__name__}: {exc}".lower()
    if any(marker in text for marker in _AUTH_MARKERS):
        return False
    if _STATUS_RE.search(text):
        return True
    return any(word in text for word in _TRANSIENT_WORDS)


def _sleep(seconds):
    """Patchable sleep hook for tests — never actually sleeps in tests."""
    time.sleep(seconds)


def _retry_policy(settings: Settings):
    from tenacity import (
        Retrying,
        retry_if_exception,
        stop_after_attempt,
        wait_combine,
        wait_exponential,
        wait_random,
    )

    attempts = max(1, int(getattr(settings, "llm_max_attempts", 3) or 3))
    multiplier = max(0.1, float(getattr(settings, "llm_backoff_base", 1.0) or 1.0))
    return Retrying(
        sleep=_sleep,
        stop=stop_after_attempt(attempts),
        wait=wait_combine(
            wait_exponential(multiplier=multiplier, min=1.0, max=8.0),
            wait_random(min=0.0, max=0.5),
        ),
        retry=retry_if_exception(is_transient_llm_error),
        reraise=True,
    )


def serialize_attempts(
    attempts, success_provider: str = "", success_model: str = "", latency_ms: int = 0
) -> list:
    """Serialize every recorded attempt (failed ones, then the winning call) into
    a JSON-safe list with 1-based attempt numbers."""
    log = []
    for n, a in enumerate(attempts or [], 1):
        log.append(
            {
                "attempt": n,
                "provider": str(getattr(a, "provider", "?")),
                "model": str(getattr(a, "model", "?")),
                "ok": bool(getattr(a, "ok", False)),
                "error": str(getattr(a, "error", "") or "")[:200],
                "latency_ms": int(getattr(a, "latency_ms", 0) or 0),
            }
        )
    if success_provider:
        log.append(
            {
                "attempt": len(log) + 1,
                "provider": str(success_provider),
                "model": str(success_model),
                "ok": True,
                "error": "",
                "latency_ms": int(latency_ms or 0),
            }
        )
    return log


@dataclass
class LLMAttempt:
    provider: str
    model: str
    ok: bool
    error: str = ""
    latency_ms: int = 0


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    attempts: list[LLMAttempt] = field(default_factory=list)
    latency_ms: int = 0


def _make_chat(settings: Settings, provider: str, fallback: bool = False):
    """Instantiate a LangChain chat model for the given provider (or raise)."""
    p = provider.upper()
    model = settings.model_for(p, fallback=fallback)
    api_key = settings.api_key_for(p)
    if not api_key:
        raise RuntimeError(f"No API key configured for provider {p}")
    if p == "OPENAI":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, api_key=api_key, temperature=0)
    if p == "GEMINI":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=model, google_api_key=api_key, temperature=0)
    if p == "GROQ":
        from langchain_groq import ChatGroq

        return ChatGroq(model=model, api_key=api_key, temperature=0)
    raise RuntimeError(f"Unknown provider {p}")


def extract_json(text: str) -> dict:
    """Extract the first JSON object from a model response (strips code fences)."""
    if not text:
        return {}
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    # Find first { ... } block
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        return json.loads(text[start : end + 1])
    except Exception:
        return {}


def _make_invoke(chat, converted, provider: str, model: str, attempts: list, t0: float):
    """Build the retryable invoke closure. Every failed attempt appends an
    LLMAttempt (ok=False) to `attempts` before re-raising, so the chain's attempt
    log covers every try, not just the last one."""

    def _invoke():
        try:
            return chat.invoke(converted)
        except Exception as exc:  # noqa: BLE001
            attempts.append(
                LLMAttempt(
                    provider=provider,
                    model=model,
                    ok=False,
                    error=str(exc)[:200],
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                )
            )
            raise

    return _invoke


def run_chain(
    settings: Settings,
    messages: list[dict],
    fallback_ok: bool = True,
    primary: str | None = None,
) -> LLMResult:
    """Run the multi-LLM chain. Returns LLMResult.

    Primary is tried first with the normal model; on failure (or if no key)
    it retries the same provider with the fallback model, then walks the chain.
    Raises RuntimeError if every attempt fails.
    """
    chain = settings.chain_for(primary)
    attempts: list[LLMAttempt] = []
    last_error = ""

    for provider in chain:
        # attempt 1: primary model, then the fallback model of the same provider
        for fallback in (False, True):
            model = settings.model_for(provider, fallback)
            _t0 = time.perf_counter()
            try:
                chat = _make_chat(settings, provider, fallback=fallback)
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                attempts.append(
                    LLMAttempt(provider=provider, model=model, ok=False, error=last_error[:200], latency_ms=0)
                )
                continue

            from langchain_core.messages import HumanMessage, SystemMessage

            # Last step before the provider call: strip any PII that survived
            # upstream redaction so no raw value can reach the provider.
            converted = [
                SystemMessage(content=redact_pii(msg["content"]).text)
                if msg.get("role") == "system"
                else HumanMessage(content=redact_pii(msg["content"]).text)
                for msg in messages
            ]
            try:
                resp = _retry_policy(settings)(_make_invoke(chat, converted, provider, model, attempts, _t0))
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                continue
            text = resp.content if hasattr(resp, "content") else str(resp)
            return LLMResult(
                text=text,
                provider=provider,
                model=model,
                attempts=attempts,
                latency_ms=int((time.perf_counter() - _t0) * 1000),
            )
        # exhausted this provider; move to the next provider
    raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")


def run_json(
    settings: Settings,
    messages: list[dict],
    primary: str | None = None,
) -> tuple[dict, LLMResult]:
    """Run the chain and parse the response as JSON. Raises RuntimeError if all fail."""
    result = run_chain(settings, messages, primary=primary)
    parsed = extract_json(result.text)
    return parsed, result
