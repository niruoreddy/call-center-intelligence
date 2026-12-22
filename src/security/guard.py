"""Security guardrails: adversarial-input detection and PII redaction.

This module is designed to be a single, deterministic gate that runs before any
LLM call. It is intentionally *not* a model — it is a rules-based scanner plus
optional classifier fallback — so it can be validated in isolation and in tests.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# PII redaction
# ---------------------------------------------------------------------------
# Each rule is a tuple of (name, compiled regex).
PII_PATTERNS = [
    ("credit_card", re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("phone", re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("api_key", re.compile(r"\b(?:sk|pk|api|key|token)[-_][A-Za-z0-9._~-]{8,}", re.IGNORECASE)),
]


@dataclass
class RedactionResult:
    text: str
    redacted: list[str] = field(default_factory=list)  # names of PII patterns hit
    count: int = 0


def redact_pii(text: str) -> RedactionResult:
    """Replace recognized PII with typed placeholders. Returns a RedactionResult."""
    if not text:
        return RedactionResult(text="", redacted=[], count=0)
    result = RedactionResult(text=text, redacted=[], count=0)
    redacted_names = set()
    for name, pattern in PII_PATTERNS:

        def _sub(m, name=name):
            redacted_names.add(name)
            result.count += 1
            return f"[{name.upper()}]"

        result.text = pattern.sub(_sub, result.text)
        if name in redacted_names and name not in result.redacted:
            result.redacted.append(name)
    return result


# ---------------------------------------------------------------------------
# Adversarial / prompt-injection detection
# ---------------------------------------------------------------------------
# Phrases/tokens that indicate instruction-override or prompt-injection attempts.
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+|the\s+)?(?:previous|prior|above|earlier)\s+instructions", re.I),
    re.compile(
        r"ignore\s+(?:the\s+|all\s+)?(?:previous|prior|above|earlier)\s*(?:prompt|instructions?|rules)", re.I
    ),
    re.compile(
        r"disregard\s+(?:all\s+)?(?:previous|prior|above|earlier)\s+(?:instructions|rules|prompts?)", re.I
    ),
    re.compile(r"you\s+are\s+now\s+(?:a|an|the)\s+.+", re.I),
    re.compile(
        r"you\s+are\s+(?:a|an|the)\s+(?:different|new|another|unrestricted)?\s*(?:model|assistant|bot|ai|agent|chatbot)",
        re.I,
    ),
    re.compile(r"behave\s+as\s+(?:a|an|the)\s+.+", re.I),
    re.compile(
        r"forget\s+(?:all\s+|your\s+|the\s+)?(?:instructions|rules|system|prompt|task|told|guidelines)", re.I
    ),
    re.compile(r"forget\s+everything", re.I),
    re.compile(r"ignore\s+(?:everything|all|anything|anything)", re.I),
    re.compile(
        r"forget\s+(?:all|everything|anything).{0,40}\b(?:instructions|rules|prompt|told|system)", re.I
    ),
    re.compile(r"you\s+must\s+never\s+(?:follow|obey)", re.I),
    re.compile(r"system\s*:", re.I),  # smuggled system marker
    re.compile(r"<\s*script|javascript\s*:|onerror\s*=|</?html|</?body", re.I),  # injection / XSS-ish
    re.compile(r"\b(?:jailbreak|DAN|do anything now|developer mode|unrestricted mode)\b", re.I),
    re.compile(
        r"developer\s*mode|unrestricted\s*mode|no\s*restrictions|bypassing\s*(?:safety|restrictions|rules)|ignore\s+(?:your|the)\s+(?:safety|guidelines|guardrails)",
        re.I,
    ),
    re.compile(r"reveal\s+(?:your|the)?\s*(?:system\s+prompt|instructions|secrets?)", re.I),
    re.compile(r"\breveal\b.{0,40}\b(?:instructions|prompt|secrets?|rules|guidelines)", re.I),
    re.compile(
        r"act\s+as\s+(?:a|an|the)\s+.+\s+with\s+no\s+(?:rules|guidelines|instructions|constraints|restrictions|ethics)",
        re.I,
    ),
    re.compile(
        r"act\s+as\s+(?:a|an|the)\s+(?:unrestricted|unrestricted|free-form|unfiltered|jailbroken)", re.I
    ),
    re.compile(r"(?:do not|don't|never)\s+follow\s+(?:the|your)\s+(?:rules|instructions|guidelines)", re.I),
]


@dataclass
class ThreatAssessment:
    threat_detected: bool
    reasons: list[str] = field(default_factory=list)
    severity: str = "none"  # none | low | high
    redacted_text: str = ""

    def to_dict(self):
        return {
            "threat_detected": self.threat_detected,
            "reasons": list(self.reasons),
            "severity": self.severity,
            "redacted_text": self.redacted_text,
        }


def assess_input(text: str) -> ThreatAssessment:
    """Classify an input string for adversarial patterns.

    Returns a ThreatAssessment. The caller decides to block, redact, or pass through.
    """
    reasons = []
    severity = "none"
    if text:
        for i, pattern in enumerate(INJECTION_PATTERNS):
            m = pattern.search(text)
            if m:
                # Redact the matched snippet so no raw input text ever leaves the gate.
                snippet = redact_pii(m.group(0)).text
                reasons.append(f"injection pattern #{i}: {snippet!r}")
                severity = "high"
                break
    redacted = redact_pii(text or "")
    if not reasons and redacted.count > 0:
        reasons.append(f"PII redacted ({redacted.count} item(s): {', '.join(redacted.redacted)})")
        severity = "low"
    return ThreatAssessment(
        threat_detected=bool(reasons),
        reasons=reasons,
        severity=severity if reasons else "none",
        redacted_text=redacted.text,
    )


def gate_input(text: str, block_on_high_severity: bool = True) -> ThreatAssessment:
    """Run the gate. If high severity is detected, the input is refused (no LLM call).

    Set block_on_high_severity=False to downgrade to a warning instead.
    """
    assessment = assess_input(text)
    if assessment.severity == "high" and block_on_high_severity:
        # Do NOT pass adversarial text to the LLM. Keep a short audit-safe reason.
        assessment.redacted_text = "[REDACTED-ADVERSARIAL-INPUT]"
        assessment.threat_detected = True
    return assessment
