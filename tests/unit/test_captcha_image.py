"""Image CAPTCHA: no plaintext to the browser, single-use, expiry, server-side verified sessions."""

from services.captcha import (
    CaptchaStore,
    challenge_image,
    is_verified,
    new_challenge,
    render_image,
    verify_challenge,
)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_challenge_uses_unambiguous_characters():
    for _ in range(50):
        text = new_challenge().challenge
        assert len(text) == 6 and not set(text) & set("0O1ILS2Z5")


def test_image_is_rendered_for_a_pending_challenge_only():
    ch = new_challenge()
    img = challenge_image(ch.token)
    assert img is not None and img.size == (260, 84)
    assert challenge_image("nope") is None
    verify_challenge(ch.token, "WRONG")
    assert challenge_image(ch.token) is None  # spent


def test_render_is_deterministic_per_seed_and_varies_between_seeds():
    assert render_image("ABC123", seed=1).tobytes() == render_image("ABC123", seed=1).tobytes()
    assert render_image("ABC123", seed=1).tobytes() != render_image("ABC123", seed=2).tobytes()


def test_one_attempt_per_challenge():
    s = CaptchaStore()
    ch = s.issue()
    assert s.verify(ch.token, "WRONG") is False
    assert s.verify(ch.token, ch.challenge) is False  # a wrong guess burns the challenge


def test_challenge_expires():
    clock = Clock()
    s = CaptchaStore(ttl=300, clock=clock)
    ch = s.issue()
    clock.t += 301
    assert s.verify(ch.token, ch.challenge) is False


def test_verified_session_lasts_then_expires():
    clock = Clock()
    s = CaptchaStore(verified_ttl=1800, clock=clock)
    ch = s.issue()
    assert s.is_verified(ch.token) is False
    assert s.verify(ch.token, ch.challenge.lower()) is True
    assert s.is_verified(ch.token) is True
    clock.t += 1801
    assert s.is_verified(ch.token) is False


def test_module_level_session_check():
    ch = new_challenge()
    assert is_verified(ch.token) is False
    assert verify_challenge(ch.token, ch.challenge) is True
    assert is_verified(ch.token) is True
    assert is_verified("") is False


def test_pending_challenges_are_bounded():
    s = CaptchaStore(max_pending=5)
    for _ in range(20):
        s.issue()
    assert len(s._challenges) <= 6
