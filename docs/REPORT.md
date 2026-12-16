# Architecture & Design — Report Skeleton (12 pages)

> Replace each stub with your own analysis. Do not submit the stub as your report.

## Page 1 — Title page
- Deliverable, author, assigned mentor, date.

## Page 2 — Problem statement & context
- Why call-center QA matters (regulation, accountability, coaching).
- The 3 problems the system solves.

## Page 3 — Goals & non-goals
- In-scope: transcription, classification, quality scoring, summarization, escalation, reports, security.
- Out-of-scope: billing, payment processing, agent-scheduling.

## Page 4 — Requirements
- Functional requirements (F1–F10).
- Non-functional: security, testability, local-first, offline.

## Page 5 — Technology stack
- LangGraph, LangChain multi-provider, faster-whisper, Pydantic, SQLite, Gradio, reportlab, pytest.
- Why this stack vs alternatives (e.g. plain LangChain vs LangGraph, Whisper vs AssemblyAI).

## Page 6 — Architecture
- Layer diagram: intake → transcription → LLM chain → persist → report → UI.
- Workflow graph and conditional routes.

## Page 7 — Intake & security
- Audio validation, PII redaction, adversarial scanner, human-in-the-loop CAPTCHA.
- Adversarial corpus & severity model.

## Page 8 — LLM triage chain
- Agents: Intent, Sentiment, Quality, Summarize, Escalate.
- Multi-provider fallback chain; why not a single provider.
- Structured JSON parsing; determinism (temperature=0).

## Page 9 — Data model & persistence
- `calls` + `segments` (SQLAlchemy 2.0, SQLite).
- Why SQLite over a managed DB.

## Page 10 — Reporting
- Per-call PDF + portfolio batch PDF.
- Why offline PDF generation.

## Page 11 — Tests & evidence
- `pytest` output (110+).
- Unit vs integration vs security tests.

## Page 12 — Conclusion & future work
- What was delivered, known limitations, next steps.
