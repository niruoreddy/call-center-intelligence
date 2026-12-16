"""A lightweight input classifier.

This is a rule-based + (optionally) LLM-backed classifier that decides whether
input is benign, PII-bearing, or adversarial. It is deliberately pluggable so
the rule table can be extended. It never throws — it returns an Assessment dict.
"""

from __future__ import annotations

from dataclasses import dataclass

from security.guard import assess_input, redact_pii

CLASS = "safe"  # safe | pii | adversarial


@dataclass
class Classification:
    label: str  # "safe" | "pii" | "adversarial"
    confidence: float
    reasons: list[str]
    redacted_text: str

    def to_dict(self):
        return {
            "label": self.label,
            "confidence": self.confidence,
            "reasons": list(self.reasons),
            "redacted_text": self.redacted_text,
        }


def classify(text: str) -> Classification:
    """Classify the input. Deterministic rule-based gate."""
    assessment = assess_input(text or "")
    if assessment.severity == "high":
        return Classification(
            label="adversarial",
            confidence=0.95,
            reasons=assessment.reasons,
            redacted_text="[REDACTED-ADVERSARIAL-INPUT]",
        )
    redacted = redact_pii(text or "")
    if redacted.count > 0:
        return Classification(
            label="pii",
            confidence=0.8,
            reasons=[f"PII patterns detected: {', '.join(redacted.redacted)}"],
            redacted_text=redacted.text,
        )
    return Classification(label="safe", confidence=0.7, reasons=[], redacted_text=text or "")
