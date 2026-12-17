# 🎙️ Call Center Intelligence System

Production-grade AI-powered call center QA triage pipeline. Upload a call recording and the system transcribes it, classifies intent and sentiment, scores quality, generates a summary + resolution, escalates when needed, and produces a PDF report — all behind a security guardrail that redacts PII and blocks adversarial input.

> Built from scratch as a capstone project — inspired by the problem statement, not by a copy of any reference solution.

## Demo video

▶️ **[Watch the 2-minute project walkthrough](docs/video/call-center-intelligence.mp4)** — the problem, the LangGraph agent pipeline, the multi-provider LLM chain, the security guard, the UI and reports, and testing. Subtitles: [`call-center-intelligence.srt`](docs/video/call-center-intelligence.srt).

## Features

- **🎙️ Intake & security gate** — audio validation (format, size, duration) + PII redaction and adversarial/prompt-injection detection. High-severity input is refused before any LLM call.
- **🗣️ Transcription** — faster-whisper (offline), produces text + timestamped segments.
- **🧠 Multi-LLM triage chain** — Intent → Sentiment → Quality → Summarize → Escalate, with a pluggable multi-provider fallback chain (**Groq → Gemini → OpenAI**, configurable).
- **🛡️ Security & privacy** — deterministic, rules-based PII redaction and injection/adversarial scanner with a test corpus.
- **📊 SQLite persistence** — calls + segments stored in a local SQLite DB.
- **📄 PDF reports** — per-call report + portfolio batch report (reportlab, offline).
- **🌐 Gradio UI** — CAPTCHA gate, Analyze / Transcription / Quality / Transcript / History / Escalation / Reports tabs.
- **✋ Human-in-the-loop** — CAPTCHA gate + escalation queue for supervisor review.

## Architecture (high level)

```
audio → intake (validate + guard + classify)
      → transcribe (faster-whisper)
      → intent ─┐
      → sentiment ─┼─► quality ─► summarize ─► escalate ─► persist
      → quality  ─┘              (SQLite)     (report)
```

Orchestrated with **LangGraph** (`src/workflow.py`) with conditional routes for
blocked / failed / processed outcomes.

## Tech stack

Python 3.12 · LangGraph · LangChain (multi-provider) · faster-whisper · Pydantic · SQLite (SQLAlchemy) · Gradio · reportlab · mutagen · pytest + ruff + pre-commit

## Quickstart

```bash
cd call-center-intelligence
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in the provider key(s) you want
pytest                 # 110+ tests
python src/ui/app.py   # launch the Gradio app on http://0.0.0.0:7860
```

> The app **requires at least one LLM provider API key** for the triage chain.
> Everything else (audio validation, guardrails, reports, persistence) works offline.

## Project layout

```
src/
  utils/        # config + audio/transcription
  security/     # guard (PII redaction + injection scanner) + classifier
  agents/       # transcription, intent, sentiment, quality, summarize, escalate (+ Pydantic models)
  services/     # llm chain, db (SQLite), reports (PDF), captcha
  workflow.py   # LangGraph graph + pipeline entry point
  ui/           # Gradio app
tests/
  unit/         # 90+ unit tests (mocked LLM/Whisper)
  integration/  # end-to-end workflow tests (mocked providers)
  security/     # adversarial corpus & classifier edge cases
data/           # local DB + outputs (gitignored)
docs/           # architecture, video script, report skeleton, evidence checklist
```

## Configuration (.env)

| Variable | Purpose | Default |
|---|---|---|
| `PRIMARY_PROVIDER` | First provider to try | `GROQ` |
| `LLM_CHAIN` | Comma-separated fallback chain (primary first) | `GROQ,GEMINI,OPENAI` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `GROQ_API_KEY` | Provider keys | empty |
| `OPENAI_MODEL` / `GEMINI_MODEL` / `GROQ_MODEL` | Model names | (see .env.example) |
| `WHISPER_MODEL` | faster-whisper model | `base` |
| `CAPTCHA_ENABLED` | Toggle the CAPTCHA gate | `true` |

## Run the tests

```bash
pytest                  # full suite (110 tests)
pytest tests/unit       # unit only
pytest tests/integration  # full pipeline (mocked)
pytest tests/security   # adversarial corpus
```

## License / notes

Capstone project — not a production billing system. PII redaction is a best-effort
rules-based scanner; for production privacy, integrate a dedicated DLP service.
