"""Logging setup for the app: our own messages at the configured level, network libraries kept quiet.

Why the libraries are silenced: at INFO the HTTP clients log every request URL, and some LLM
providers carry the API key in the URL's query string. Keys must never reach the logs.
"""

import logging

NOISY = (
    "httpx",
    "httpx2",
    "httpcore",
    "urllib3",
    "openai",
    "google",
    "grpc",
    "filelock",
    "asyncio",
    "multipart",
)


def configure_logging(level: str = "INFO") -> None:
    resolved = getattr(logging, str(level).upper(), logging.INFO)
    logging.basicConfig(level=resolved, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    logging.getLogger().setLevel(resolved)  # basicConfig is a no-op if something already set handlers
    for name in NOISY:
        logging.getLogger(name).setLevel(logging.WARNING)
