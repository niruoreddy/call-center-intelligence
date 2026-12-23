"""Static checks for the Docker deployment files (no Docker needed, fully offline)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _names(rel):
    names = set()
    for line in _read(rel).splitlines():
        line = line.strip()
        if line and not line.startswith(("#", "-")):
            names.add(re.split(r"[<>=!~ \[]", line, maxsplit=1)[0].lower())
    return names


def test_compose_runs_the_app_with_persistent_volumes():
    compose = yaml.safe_load(_read("docker-compose.yml"))
    app = compose["services"]["app"]
    assert app["build"] == "."
    assert any(str(p).endswith(":7860") for p in app["ports"]), "must publish container port 7860"
    mounts = {v.split(":")[1] for v in app["volumes"]}
    assert {"/app/data", "/app/cache"} <= mounts, "data and the Whisper model cache must be volumes"
    assert app["restart"] == "unless-stopped"
    # the volumes are declared, so `docker compose up` works on a clean machine
    assert set(compose["volumes"]) == {v.split(":")[0] for v in app["volumes"]}


def test_compose_does_not_require_an_env_file_to_parse():
    compose = yaml.safe_load(_read("docker-compose.yml"))
    env_file = compose["services"]["app"]["env_file"][0]
    assert env_file["path"] == ".env" and env_file["required"] is False


def test_dockerfile_has_healthcheck_and_model_cache():
    content = _read("Dockerfile")
    assert re.search(r"^HEALTHCHECK\b.*", content, re.MULTILINE)
    assert "7860" in content.split("HEALTHCHECK", 1)[1]
    assert re.search(r"HF_HOME=/app/cache/huggingface", content)
    assert re.search(r"chown\s+-R\s+appuser\s+/app/data\s+/app/cache", content)


def test_runtime_requirements_exclude_test_tools():
    runtime = _names("requirements.txt")
    assert not runtime & {"pytest", "ruff", "pre-commit", "pytest-cov"}
    assert {"gradio", "faster-whisper", "langgraph"} <= runtime


def test_dev_requirements_extend_runtime():
    text = _read("requirements-dev.txt")
    assert "-r requirements.txt" in text
    assert {"pytest", "ruff", "pytest-cov"} <= _names("requirements-dev.txt")


def test_ci_installs_the_dev_requirements():
    assert "pip install -r requirements-dev.txt" in _read(".github/workflows/ci.yml")


def test_readme_documents_docker():
    readme = _read("README.md")
    assert "docker compose up -d --build" in readme
    assert "ccis-data" in readme and "ccis-model-cache" in readme


def test_image_ships_the_demo_samples():
    assert "COPY samples/ ./samples/" in _read("Dockerfile")
