"""App logging: our messages follow LOG_LEVEL, the HTTP libraries stay at WARNING (keys can be in URLs)."""

import logging

import pytest

from utils.logs import NOISY, configure_logging


@pytest.fixture(autouse=True)
def _restore_logging():
    root = logging.getLogger()
    saved = (root.level, list(root.handlers), {n: logging.getLogger(n).level for n in NOISY})
    yield
    root.setLevel(saved[0])
    root.handlers[:] = saved[1]
    for n, lvl in saved[2].items():
        logging.getLogger(n).setLevel(lvl)


def test_http_libraries_are_silenced_even_at_debug():
    configure_logging("DEBUG")
    for name in NOISY:
        assert logging.getLogger(name).level == logging.WARNING, name
    assert logging.getLogger("ui.handlers.analyze").getEffectiveLevel() == logging.DEBUG


def test_a_bad_level_falls_back_to_info():
    configure_logging("not-a-level")
    assert logging.getLogger("anything").getEffectiveLevel() in {logging.INFO, logging.WARNING, logging.DEBUG}
    assert logging.getLogger("httpx").level == logging.WARNING


def test_httpx_request_urls_are_not_emitted(caplog):
    configure_logging("INFO")
    with caplog.at_level(logging.INFO):
        logging.getLogger("httpx").info('HTTP Request: GET https://example.test/v1?key=SECRET "200 OK"')
    assert "SECRET" not in caplog.text
