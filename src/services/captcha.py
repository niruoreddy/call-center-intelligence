"""Image CAPTCHA gate for the intake flow.

The challenge text is rendered into a distorted image (:func:`render_image`); the UI never
receives the text itself, so it cannot be read from the page or the API. A challenge is
single-use, expires after ``ttl`` seconds and allows only one answer attempt. A successful
answer yields a *verified session* that the server checks again before every analysis run
(:func:`is_verified`) — enabling the Run button in the browser is not enough.

This is a lightweight human-verification step, not a security product: a determined OCR
bot can beat any self-hosted image CAPTCHA. For an internet-facing deployment put a
managed service (Cloudflare Turnstile, hCaptcha, reCAPTCHA) in front instead.
"""

from __future__ import annotations

import math
import random
import secrets
import time
from dataclasses import dataclass

# No 0/O, 1/I/L, 5/S, 2/Z — characters that look alike once distorted.
ALPHABET = "ABCDEFGHJKMNPQRTUVWXY346789"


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
    def __init__(
        self, ttl: int = 300, verified_ttl: int = 1800, max_pending: int = 500, clock=time.monotonic
    ):
        self.ttl = ttl
        self.verified_ttl = verified_ttl
        self.max_pending = max_pending
        self._clock = clock
        self._challenges: dict[str, tuple[str, float]] = {}
        self._verified: dict[str, float] = {}

    def _sweep(self) -> None:
        now = self._clock()
        self._challenges = {t: v for t, v in self._challenges.items() if v[1] > now}
        self._verified = {t: exp for t, exp in self._verified.items() if exp > now}
        while len(self._challenges) > self.max_pending:  # bound memory under abuse
            self._challenges.pop(next(iter(self._challenges)))

    def issue(self) -> Challenge:
        self._sweep()
        token = secrets.token_hex(8)
        challenge = "".join(secrets.choice(ALPHABET) for _ in range(6))
        self._challenges[token] = (challenge, self._clock() + self.ttl)
        return Challenge(token=token, challenge=challenge, expires_in_seconds=self.ttl)

    def peek(self, token: str) -> str | None:
        """The pending challenge text for ``token`` (server-side use only, e.g. image rendering)."""
        entry = self._challenges.get(token)
        return entry[0] if entry and entry[1] > self._clock() else None

    def verify(self, token: str, answer: str) -> bool:
        """One attempt per challenge: it is consumed whether the answer is right or wrong."""
        self._sweep()
        if not token or not answer:
            return False
        entry = self._challenges.pop(token, None)
        if entry is None:
            return False
        ok = secrets.compare_digest(entry[0].upper(), answer.strip().upper())
        if ok:
            self._verified[token] = self._clock() + self.verified_ttl
        return ok

    def is_verified(self, token: str) -> bool:
        self._sweep()
        return bool(token) and token in self._verified


_store = CaptchaStore()


def new_challenge() -> Challenge:
    return _store.issue()


def verify_challenge(token: str, answer: str) -> bool:
    return _store.verify(token, answer)


def is_verified(token: str) -> bool:
    return _store.is_verified(token)


def challenge_image(token: str):
    """A distorted PIL image of the pending challenge for ``token`` (None if expired/unknown)."""
    text = _store.peek(token)
    return render_image(text) if text else None


def render_image(text: str, width: int = 260, height: int = 84, seed: int | None = None):
    """Render ``text`` with per-character rotation/offset/colour, a wave warp, noise and strike lines."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    rng = random.Random(seed)
    img = Image.new("RGB", (width, height), (244, 246, 252))
    draw = ImageDraw.Draw(img)
    for _ in range(14):  # background speckle
        x, y = rng.randrange(width), rng.randrange(height)
        r = rng.randrange(8, 30)
        draw.ellipse((x - r, y - r, x + r, y + r), outline=(rng.randrange(170, 225),) * 3, width=1)
    font = ImageFont.load_default(size=44)
    step = (width - 30) / max(1, len(text))
    for i, ch in enumerate(text):
        tile = Image.new("RGBA", (62, 66), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text(
            (8, 4),
            ch,
            font=font,
            fill=(rng.randrange(20, 120), rng.randrange(20, 90), rng.randrange(80, 200), 255),
        )
        tile = tile.rotate(rng.uniform(-28, 28), resample=Image.BICUBIC, expand=True)
        img.paste(tile, (int(14 + i * step + rng.uniform(-3, 3)), int(rng.uniform(2, 14))), tile)
    # wave distortion
    amp, period, phase = rng.uniform(2.5, 4.5), rng.uniform(38, 60), rng.uniform(0, math.tau)
    warped = Image.new("RGB", img.size, (244, 246, 252))
    src = img.load()
    dst = warped.load()
    for x in range(width):
        dy = int(amp * math.sin(math.tau * x / period + phase))
        for y in range(height):
            sy = y + dy
            if 0 <= sy < height:
                dst[x, y] = src[x, sy]
    img = warped
    draw = ImageDraw.Draw(img)
    for _ in range(5):  # strike-through lines across the glyphs
        draw.line(
            [
                (rng.randrange(0, 40), rng.randrange(10, height - 10)),
                (rng.randrange(width - 40, width), rng.randrange(10, height - 10)),
            ],
            fill=(rng.randrange(60, 150), rng.randrange(60, 150), rng.randrange(60, 150)),
            width=rng.choice([1, 2]),
        )
    for _ in range(350):  # noise dots
        draw.point((rng.randrange(width), rng.randrange(height)), fill=(rng.randrange(60, 200),) * 3)
    return img.filter(ImageFilter.GaussianBlur(0.6))
