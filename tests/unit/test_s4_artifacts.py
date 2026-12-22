"""S4 static checks: Dockerfile contents, thin app.py, clean docs/."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_dockerfile_contents():
    content = _read("Dockerfile")
    checks = [
        (r"^FROM\s+python:3\.11-slim", "FROM python:3.11-slim"),
        (
            r"apt-get\s+install\s+-y\s+--no-install-recommends\s+ffmpeg",
            "apt-get install -y --no-install-recommends ffmpeg",
        ),
        (r"rm\s+-rf\s+/var/lib/apt/lists/\*", "clean the apt lists"),
        (r"USER\s+\S+", "non-root USER"),
        (r"COPY\s+requirements\.txt", "copy requirements.txt (layer cache)"),
        (r"COPY\s+src/", "copy src/"),
        (r"EXPOSE\s+7860", "EXPOSE 7860"),
        (r"ENV\s+GRADIO_SERVER_NAME=0\.0\.0\.0", "GRADIO_SERVER_NAME"),
        (r'CMD\s+\["python",\s*"src/ui/app\.py"\]', "CMD [python src/ui/app.py]"),
    ]
    for pattern, label in checks:
        assert re.search(pattern, content, re.MULTILINE), f"Dockerfile missing: {label}"
    # requirements.txt must be copied before src/ (layer caching)
    req_pos = content.index("COPY requirements.txt")
    src_pos = content.index("COPY src/")
    assert req_pos < src_pos, "requirements.txt must be copied before src/"


def test_app_py_is_thin():
    app = (ROOT / "src" / "ui" / "app.py").read_text(encoding="utf-8")
    assert len(app.splitlines()) <= 60, "src/ui/app.py must be at most 60 lines (thin entrypoint)"


def test_docs_have_no_placeholders():
    docs = ROOT / "docs"
    # Constructed at runtime so this file itself does not contain the trigger
    # substring that docs are checked for (the repo-wide grep must stay empty).
    needle = "<" + "insert"
    for path in docs.rglob("*"):
        if path.is_file() and path.suffix in {".md", ".txt", ".rst"}:
            text = path.read_text(encoding="utf-8", errors="replace")
            assert needle not in text.lower(), f"{path.name} contains a placeholder ({needle} ...>)"
            assert "replace each stub" not in text.lower(), f"{path.name} still contains 'Replace each stub'"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
