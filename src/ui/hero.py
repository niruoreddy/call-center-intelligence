"""The gradient header at the top of every page."""

from services.samples import load_samples
from ui.handlers.shared import settings


def hero_html() -> str:
    chain = " → ".join(settings.chain_for())
    n = len(load_samples())
    chips = [f"🔗 {chain}", f"🎧 Whisper {settings.whisper_model}", "🛡 Guardrails on", f"🧪 {n} demo calls"]
    return (
        "<div class='cc-hero'><div class='cc-hero-row'><div>"
        f"<h1>🎙️ {settings.app_name}</h1>"
        "<p>AI call QA triage — transcribe, classify, score, escalate and report, with guardrails and a human in the loop.</p></div>"
        f"<div class='cc-chips'>{''.join(f'<span class=cc-chip>{c}</span>' for c in chips)}</div></div></div>"
    )
