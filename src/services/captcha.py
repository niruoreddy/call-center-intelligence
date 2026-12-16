"""Interactive CAPTCHA gate for the intake flow.

A deterministic, session-scoped alphanumeric challenge. The UI renders the
challenge and a text box; the caller verifies the submitted answer. This is a
lightweight human-verification step — it is not a security product on its own.
"""

from __future__ import annotations

import random
import string
from dataclasses import dataclass


@dataclass
class Challenge:
    token: str
    challenge: str
    expires_in_seconds: int = 300

    def to_dict(self):
        return {
            "token": self.token,
            "challenge": self.challenge,
            "expires_in_seconds": self.expires_in_seconds,
        }


class CaptchaStore:
    def __init__(self):
        self._challenges: dict[str, str] = {}

    def issue(self) -> Challenge:
        token = "".join(random.choices(string.ascii_lowercase + string.digits, k=12))
        # 5-8 chars of visible alphanumeric
        challenge = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        self._challenges[token] = challenge
        return Challenge(token=token, challenge=challenge)

    def verify(self, token: str, answer: str) -> bool:
        if not token or not answer:
            return False
        expected = self._challenges.pop(token, None)
        if expected is None:
            return False
        return expected.upper() == answer.strip().upper()


_store = CaptchaStore()


def new_challenge() -> Challenge:
    return _store.issue()


def verify_challenge(token: str, answer: str) -> bool:
    return _store.verify(token, answer)
