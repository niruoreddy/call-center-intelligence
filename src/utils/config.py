"""Application configuration, loaded from environment / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Load .env if python-dotenv is available; otherwise rely on real env vars.
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - dotenv optional
    pass

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = Path(os.environ.get("CCIS_ROOT", PACKAGE_ROOT)).resolve()


DEFAULT_PII_REVIEW = ["credit_card", "ssn", "bank_account", "password", "medical", "medical_id"]


def _review_categories(value: str | None) -> list[str]:
    """PII_REVIEW_CATEGORIES: unset -> the defaults; a comma list -> exactly those; "none" -> never hold."""
    if value is None or not value.strip():
        return list(DEFAULT_PII_REVIEW)
    if value.strip().lower() in {"none", "off", "false", "0"}:
        return []
    return [p.strip().lower() for p in value.split(",") if p.strip()]


def _split_csv(value: str | None, default: list[str] | None = None) -> list[str]:
    if not value:
        return list(default) if default else []
    return [p.strip() for p in value.split(",") if p.strip()]


@dataclass
class Settings:
    """Runtime settings. All values are read from the environment."""

    app_name: str = "Call Center Intelligence System"
    log_level: str = "INFO"
    primary_provider: str = "GROQ"
    llm_chain: list[str] = field(default_factory=lambda: ["GROQ", "GEMINI", "OPENAI"])
    openai_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-2.0-flash"
    groq_model: str = "llama-3.3-70b-versatile"
    openai_fallback_model: str = "gpt-4o-mini"
    gemini_fallback_model: str = "gemini-2.0-flash"
    groq_fallback_model: str = "llama-3.3-70b-versatile"
    whisper_model: str = "base"
    whisper_device: str = "auto"
    llm_max_attempts: int = 3
    llm_backoff_base: float = 1.0
    demo_audio_path: str = ""
    captcha_enabled: bool = True
    # Sensitive-data categories that hold a call for supervisor review (see security.guard)
    pii_review_categories: list[str] = field(default_factory=lambda: list(DEFAULT_PII_REVIEW))
    project_root: Path = PROJECT_ROOT
    data_dir: Path = field(init=False)
    db_path: Path = field(init=False)
    out_dir: Path = field(init=False)
    sample_dir: Path = field(init=False)

    def __post_init__(self) -> None:
        self.data_dir = self.project_root / "data"
        self.db_path = self.data_dir / "db" / "calls.db"
        self.out_dir = self.data_dir / "outputs"
        self.sample_dir = self.data_dir / "samples"
        for d in (self.data_dir, self.db_path.parent, self.out_dir, self.sample_dir):
            d.mkdir(parents=True, exist_ok=True)

    # -- provider helpers ---------------------------------------------------
    def api_key_for(self, provider: str) -> str:
        p = provider.upper()
        return {
            "OPENAI": self.openai_api_key,
            "GEMINI": self.gemini_api_key,
            "GROQ": self.groq_api_key,
        }.get(p, "")

    def model_for(self, provider: str, fallback: bool = False) -> str:
        p = provider.upper()
        if fallback:
            return {
                "OPENAI": self.openai_fallback_model,
                "GEMINI": self.gemini_fallback_model,
                "GROQ": self.groq_fallback_model,
            }.get(p, "")
        return {
            "OPENAI": self.openai_model,
            "GEMINI": self.gemini_model,
            "GROQ": self.groq_model,
        }.get(p, "")

    def chain_for(self, primary: str | None = None) -> list[str]:
        """Return the ordered LLM chain starting from `primary` (or the configured one)."""
        chain = self.llm_chain or [self.primary_provider]
        primary = (primary or self.primary_provider).upper()
        # Ensure the primary is first, then any others in order.
        ordered = [primary]
        for p in chain:
            p = p.upper()
            if p != primary and p not in ordered:
                ordered.append(p)
        return ordered


def load_settings() -> Settings:
    return Settings(
        app_name=os.environ.get("APP_NAME", "Call Center Intelligence System"),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        primary_provider=os.environ.get("PRIMARY_PROVIDER", "GROQ").upper(),
        llm_chain=_split_csv(os.environ.get("LLM_CHAIN"), ["GROQ", "GEMINI", "OPENAI"]),
        openai_api_key=os.environ.get("OPENAI_API_KEY", ""),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", ""),
        groq_api_key=os.environ.get("GROQ_API_KEY", ""),
        openai_model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.0-flash"),
        groq_model=os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
        openai_fallback_model=os.environ.get("OPENAI_FALLBACK_MODEL", "gpt-4o-mini"),
        gemini_fallback_model=os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-2.0-flash"),
        groq_fallback_model=os.environ.get("GROQ_FALLBACK_MODEL", "llama-3.3-70b-versatile"),
        whisper_model=os.environ.get("WHISPER_MODEL", "base"),
        whisper_device=os.environ.get("WHISPER_DEVICE", "auto"),
        llm_max_attempts=int(os.environ.get("LLM_MAX_ATTEMPTS", "3")),
        llm_backoff_base=float(os.environ.get("LLM_BACKOFF_BASE", "1.0")),
        demo_audio_path=os.environ.get("DEMO_AUDIO_PATH", ""),
        captcha_enabled=os.environ.get("CAPTCHA_ENABLED", "true").lower() in {"1", "true", "yes", "on"},
        pii_review_categories=_review_categories(os.environ.get("PII_REVIEW_CATEGORIES")),
    )
