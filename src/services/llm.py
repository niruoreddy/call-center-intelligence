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
        # attempt 1: primary model
        for fallback in (False, True):
            try:
                _t0 = time.perf_counter()
                chat = _make_chat(settings, provider, fallback=fallback)
                from langchain_core.messages import HumanMessage, SystemMessage

                # Last step before the provider call: strip any PII that survived
                # upstream redaction so no raw value can reach the provider.
                converted = [
                    SystemMessage(content=redact_pii(msg["content"]).text)
                    if msg.get("role") == "system"
                    else HumanMessage(content=redact_pii(msg["content"]).text)
                    for msg in messages
                ]
                resp = chat.invoke(converted)
                text = resp.content if hasattr(resp, "content") else str(resp)
                return LLMResult(
                    text=text,
                    provider=provider,
                    model=settings.model_for(provider, fallback),
                    attempts=attempts,
                    latency_ms=int((time.perf_counter() - _t0) * 1000),
                )
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                attempts.append(
                    LLMAttempt(
                        provider=provider,
                        model=settings.model_for(provider, fallback),
                        ok=False,
                        error=last_error[:200],
                        latency_ms=int((time.perf_counter() - _t0) * 1000),
                    )
                )
                continue
        # no second attempt; move to next provider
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
