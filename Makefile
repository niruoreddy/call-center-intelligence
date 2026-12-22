PY ?= .venv/bin/python
PIP ?= .venv/bin/pip
PORT ?= 7860

.PHONY: install lint fmt test test-unit test-integration test-security app report docker-build docker-run

install:
	$(PIP) install -r requirements.txt

lint:
	.venv/bin/ruff check src tests
	.venv/bin/ruff format --check src tests

fmt:
	.venv/bin/ruff format src tests
	.venv/bin/ruff check --fix src tests

test:
	$(PY) -m pytest

test-unit:
	$(PY) -m pytest tests/unit

test-integration:
	$(PY) -m pytest tests/integration

test-security:
	$(PY) -m pytest tests/security

app:
	$(PY) -m ui.app

report:
	$(PY) -c "from services.reports import generate_batch_report; print('use the app to generate reports')"

docker-build:
	docker build -t call-center-intelligence .

docker-run:
	docker run --rm -p 7860:7860 --env-file .env call-center-intelligence
