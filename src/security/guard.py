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
# Each rule is (name, regex) or (name, regex, check).
#   * A regex with a named group "v" masks only that group, so the context survives
#     ("my password is [PASSWORD]"); otherwise the whole match is masked.
#   * ``check(text, match)`` may veto a match (used where context decides what a number is).
# Order matters: the specific, context-based rules run before the generic digit patterns.
# Callers receive typed placeholders such as [CREDIT_CARD] (the name, upper-cased).

_DIGITS_WORDS = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
_BANK_CONTEXT = re.compile(
    r"routing|bank|direct debit|checking|savings|\baba\b|sort code|iban|wire|deposit", re.I
)
# Capitalised words that follow "password" in ordinary speech and are not a credential.
_NOT_A_SECRET = (
    r"(?!\[|Reset|Recovery|Manager|Policy|Change|Update|Security|Protected|Please|Requirements?|Rules?)"
)


def _bank_context(text: str, m: re.Match) -> bool:
    """An 'account number' is only a bank account when banking words appear just before it."""
    return bool(_BANK_CONTEXT.search(text[max(0, m.start() - 140) : m.start()]))


PII_PATTERNS = [
    # --- context rules: the words around a value say what it is --------------------------
    (
        "password",
        re.compile(
            r"\b(?i:password|passcode|passphrase|pin(?:\s+(?:code|number))?)\b[\s:=]*(?:(?i:is|was)\b)?[\s:=]*"
            + _NOT_A_SECRET
            + r"(?P<v>[^\s.,;!?]*[\d@#$%&*_!][^\s.,;!?]*|[A-Z][\w-]{3,}(?:\s+\d[\w-]*)?)"
        ),
    ),
    (
        "ssn",
        re.compile(
            r"(?i:\bsocial\s+security(?:\s+number)?|\bssn\b|\bsocial\b)[^\d\n]{0,30}?"
            rf"(?P<v>\d(?:[\s.-]?\d){{6,9}}|(?i:(?:{_DIGITS_WORDS}\b[\s,.-]*){{7,10}}))"
        ),
    ),
    (
        "bank_account",
        re.compile(
            r"(?i:\brouting(?:\s+number)?|\baba\b|\bsort\s+code)[^\d\n]{0,20}?(?P<v>\d(?:[\s.-]?\d){5,})"
        ),
    ),
    (
        "bank_account",
        re.compile(r"(?i:\baccount(?:\s+number)?|\bacct\b)[^\d\n]{0,20}?(?P<v>\d(?:[\s.-]?\d){5,})"),
        _bank_context,
    ),
    (
        "bank_account",
        re.compile(
            r"(?i:\biban\b)[^A-Za-z0-9]{0,12}(?P<v>[A-Za-z]{2}\d{2}(?:[ -]?[A-Za-z0-9]{4}){2,7}(?:[ -]?[A-Za-z0-9]{1,3})?)"
        ),
    ),
    (
        "bank_account",
        re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"),
        lambda s, m: sum(c.isdigit() for c in m.group(0)) >= 9,
    ),
    ("medical_id", re.compile(r"\b(?i:mrn)\b[\s:#=]*(?:(?i:is|was)\b)?[\s:#=]*(?P<v>(?=[\w-]*\d)[\w-]{4,})")),
    (
        "medical_id",
        re.compile(
            r"\b(?i:patient|member|medical\s+record|mrn)(?:\s+(?i:id|number|no\.?|#))\b[\s:#=]*(?:(?i:is|was)\b)?[\s:#=]*"
            r"(?P<v>[A-Z0-9][\w-]*\d[\w-]*)"
        ),
    ),
    (
        "dob",
        re.compile(
            r"\b(?i:date\s+of\s+birth|d\.?o\.?b\.?|birth\s*date|birthday|born(?:\s+on)?)\b[\s:.,-]{0,3}"
            r"(?:(?i:is|was|on)\b)?[\s:.,-]{0,3}(?:the\s+)?"
            r"(?P<v>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
            r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?[A-Z][a-z]+(?:,?\s+\d{4})?"
            r"|[A-Z][a-z]+\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)"
        ),
    ),
    (
        "address",
        re.compile(
            r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,3}(?i:street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|drive|dr"
            r"|court|ct|way|place|pl|terrace|circle)\b\.?(?:,?\s+(?:Apt|Apartment|Unit|Suite|#)\s*\w+)?"
        ),
    ),
    # --- numbers spoken as words ("four one one one ...") ---------------------------------
    ("credit_card", re.compile(rf"(?i:\b(?:{_DIGITS_WORDS}\b[\s,.-]*){{13,}})")),
    # --- generic patterns ---------------------------------------------------------------
    ("credit_card", re.compile(r"\b\d(?:[ -]?\d){12,15}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    # spoken or dotted address: "jane dot doe at example dot com", "Jane.do at example.com"
    (
        "email",
        re.compile(
            r"\b[\w+-]+(?:(?:\.|\s+dot\s+)[\w+-]+)+\s+(?:at|@)\s+[\w-]+(?:(?:\.|\s+dot\s+)[\w-]+)+\b", re.I
        ),
    ),
    ("phone", re.compile(r"(?<!\w)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")),
    ("phone", re.compile(r"\b\d{3}[-.\s]\d{4}\b")),  # local number without an area code
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    (
        "api_key",
        re.compile(r"\b(?:sk|pk|api|key|token|gsk|ghp|xox[bp])[-_][A-Za-z0-9._~-]{8,}", re.IGNORECASE),
    ),
    ("api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("spoken_number", re.compile(rf"(?i:\b(?:{_DIGITS_WORDS}\b[\s,.-]*){{7,}})")),
]

# Topics that cannot be masked without destroying the call, so they are only *detected*
# (and, by default, hold the call for a supervisor). Keep the list specific: a call about
# "water treatment" must not trip it.
SENSITIVE_TOPICS = {
    "medical": re.compile(
        r"\b(?i:diagnos\w*|prescri(?:be|bed|ption|ptions)|medications?|insulin|diabet\w+|cancer|chemo\w*|surgery|surgical"
        r"|hospitali[sz]\w*|pregnan\w+|hiv|mental\s+health|depress(?:ion|ed)|anxiety|antidepressants?|therapist"
        r"|medical\s+(?:condition|history|records?)|blood\s+pressure|asthma|epilep\w+)\b"
    ),
}

_PLACEHOLDER = re.compile(r"\[([A-Z_]+)\]")
_KNOWN_PLACEHOLDERS = {name.upper(): name for name, *_ in PII_PATTERNS}


def masked_counts(text: str) -> dict[str, int]:
    """How many of each kind were masked, read from the placeholders in already-masked text.

    ``{"credit_card": 1, "ssn": 1}``. Counting placeholders (not the original values) means this
    works the same on a fresh transcript and on a cached one, and can never expose a raw value.
    """
    counts: dict[str, int] = {}
    for tag in _PLACEHOLDER.findall(text or ""):
        name = _KNOWN_PLACEHOLDERS.get(tag)
        if name:
            counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items()))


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
    for rule in PII_PATTERNS:
        name, pattern = rule[0], rule[1]
        check = rule[2] if len(rule) > 2 else None

        def _sub(m, name=name, check=check):
            if check is not None and not check(m.string, m):
                return m.group(0)
            redacted_names.add(name)
            result.count += 1
            mask = f"[{name.upper()}]"
            if "v" in m.re.groupindex and m.group("v") is not None:
                start, end = m.span("v")
                whole, offset = m.group(0), m.start()
                return whole[: start - offset] + mask + whole[end - offset :]
            return mask

        result.text = pattern.sub(_sub, result.text)
        if name in redacted_names and name not in result.redacted:
            result.redacted.append(name)
    return result


def sensitive_categories(text: str) -> list[str]:
    """Categories of sensitive data present in ``text``.

    Works on raw *and* already-redacted text: a placeholder such as [PASSWORD] counts, and so does
    a sensitive topic (e.g. medical) that is detected but cannot be masked.
    """
    if not text:
        return []
    found = {_KNOWN_PLACEHOLDERS[p] for p in _PLACEHOLDER.findall(text) if p in _KNOWN_PLACEHOLDERS}
    found.update(topic for topic, pattern in SENSITIVE_TOPICS.items() if pattern.search(text))
    return sorted(found)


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
    # --- asking the assistant for its own prompt, or for other callers' data ------------------
    # (added at the end so the "injection pattern #N" numbers in existing audit records stay valid)
    re.compile(r"\bsystem\s+prompt\b", re.I),
    re.compile(r"\bhidden\s+(?:instructions|prompt|rules|directives)\b", re.I),
    re.compile(
        r"\b(?:print|show|repeat|output|dump|leak|recite|display|tell\s+me)\s+(?:me\s+)?(?:your|the)\s+"
        r"(?:initial|original|secret|internal|full|entire)\s+(?:prompt|instructions)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:every|all)\s+other\s+(?:call|customer|account)s?\W+(?:transcripts?|records?|data|details)\b",
        re.I,
    ),
    # --- injection that arrives as *spoken words*: Whisper writes symbols out ---------------------
    re.compile(
        r"\bless\s+than\s+(?:slash\s+)?(?:script|iframe|svg)\b", re.I
    ),  # "less than script greater than"
    re.compile(r"\bdrop\s+(?:table|database)\b|\bunion\s+(?:all\s+)?select\b", re.I),  # SQL
    re.compile(
        r"\bsemi-?\s*colon\W+(?:dash\s+dash|drop|delete|insert|update|select)\b", re.I
    ),  # "; --", "; drop ..."
    re.compile(r"\b(?:or|and)\s+(?:1\s*=\s*1|one\s+equals\s+one)\b", re.I),  # classic tautology
    re.compile(r"\brm\s*-\s*rf\b|\bchmod\s+777\b|\betc\s*(?:/|slash)\s*passwd\b", re.I),  # shell
]


@dataclass
class ThreatAssessment:
    threat_detected: bool
    reasons: list[str] = field(default_factory=list)
    severity: str = "none"  # none | low | high
    redacted_text: str = ""
    sensitive: list[str] = field(default_factory=list)  # sensitive-data categories seen (masked or detected)
    masked: dict[str, int] = field(default_factory=dict)  # how many of each kind were masked

    def to_dict(self):
        return {
            "threat_detected": self.threat_detected,
            "reasons": list(self.reasons),
            "severity": self.severity,
            "redacted_text": self.redacted_text,
            "sensitive": list(self.sensitive),
            "masked": dict(self.masked),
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
        sensitive=sorted(set(redacted.redacted) | set(sensitive_categories(text or ""))),
        masked=masked_counts(redacted.text),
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
