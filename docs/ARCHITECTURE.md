# Architecture — Call Center Intelligence System

## Overview

The system is a **pipeline of LLM-backed agents orchestrated by LangGraph**, with a
deterministic security gate in front of every paid/expensive call. It is designed for
100+ tests, offline-friendly defaults, and a local-first UX.

## Layers

### 1. Intake (utils/audio + security/guard + security/classifier)
- `validate_audio_file()` — checks existence, supported extension, size limit (25 MB).
- `gate_input()` — rule-based adversarial/prompt-injection scanner (runs on path text and on the actual transcript before any LLM call).
- `classify()` — classifies input as `safe` / `pii` / `adversarial`.
- If `high` severity: **blocked** — no LLM is called and no PII-bearing text leaves the process.

### 2. Transcription (agents/transcription + utils/audio)
- faster-whisper (offline), beam=1, `condition_on_previous_text=False`, `word_timestamps=True`, `vad_filter=True`.
- Device selection (`whisper_device`, default `auto`): CUDA `float16` when `ctranslate2` reports a GPU, else CPU
  `int8`. A CUDA load failure falls back to CPU `int8` and logs a warning. Each model loads once per (size, device).
- Returns text + `segments` (start/end/text/words/speaker) + language + confidence.
- `clean_transcript()` (utils/transcript_clean) strips `[BLANK_AUDIO]`/`[ Silence ]`/`[Music]`/`(music)` tags, drops
  empty segments and collapses 3+ identical consecutive segments; nothing left → the call is marked `no_speech`
  (persisted without raising).
- `label_speakers()` (utils/diarize) assigns `speaker` ∈ {"Agent", "Customer"} on deterministic rules (pause > 0.7 s
  or a cue-word change starts a turn; greeting cues early → Agent; turns then alternate). This is a heuristic, NOT
  acoustic diarization — no pyannote, no acoustic model.

### 3. LLM triage chain (agents/* + services/llm.py)
Five sequential agents, each prompting the **multi-provider fallback chain**:
1. Intent (billing/tech/…)
2. Sentiment (positive/neutral/negative + score)
3. Quality (0–100, greeting/problem/empathy/closure)
4. Summarize (summary + key points + resolution)
5. Escalate (decide + priority + queue, with a deterministic safety net)

The chain tries the **primary provider** with the **primary model**; on failure it
retries with the **fallback model**, then walks down the configured chain. Each failure
is recorded in `chain_attempts`.

### 4. Persistence (services/db + database/models)
SQLite via SQLAlchemy 2.0. `calls` (1:N `segments`, with `speaker`), `audit_log` (append-only),
`transcription_cache` (composite key `sha256|model_size|language|decode-settings version`). The workflow persists
the call on success (`processed`), block (`blocked`), failure (`failed`) or no speech (`no_speech`).

### 5. Reporting (services/reports)
Off-line PDF generation via reportlab.
- `generate_report()` — single-call report.
- `generate_batch_report()` — portfolio-style batch report.

### 6. UI (ui/app.py)
Gradio Blocks with a CAPTCHA gate (`services/captcha`) and 7 tabs:
Analyze · Transcription · Quality · Transcript · History · Escalation · Reports.

## Graph (src/workflow.py)

```
        intake
          │
  ┌───────┴───────┐
  │               │
blocked         proceed
  │               │
 ▼               ▼
persist_blocked → transcribe
                    │
          ┌─────────┴──────────┐
          │                    │
        blocked              failed
          │                    │
          ▼                    ▼
      persist_blocked        failed
          │                    │
          ▼                    ▼
       END                   END

       proceed → intent → sentiment → quality → summarize → escalate → persist → END
```

## Security model
- **PII redaction** — deterministic regexes for credit cards, SSNs, emails, phones,
  IPv4, API keys. Applied before the LLM sees the text.
- **Adversarial scanner** — patterns match prompt-injection language, smuggled
  `system:` markers, XSS/HTML injection, and "ignore prior instructions" phrasing.
- **Human-in-the-loop** — a CAPTCHA gate requires a human to verify before analysis.
- **Never returns adversarial text** — blocked input is never returned to the UI.

## Test strategy
- `tests/unit/` — pure logic, mocked LLM/Whisper (fast, no network).
- `tests/integration/` — full graph with mocked whisper + LLM chain; asserts DB persistence.
- `tests/security/` — adversarial corpus (30+ attacks) + benign corpus.

## Data flow
Audio path → validation → guard → transcription → LLM agents → persist → final state.
All LLM calls are wrapped so provider failures degrade gracefully, never crash the pipeline.

## Known limitations
- Speaker labelling is a deterministic heuristic (cue words + pauses), not acoustic diarization — treat Agent/Customer
  labels as indicative only.
- PII redaction is best-effort rules; production DLP should plug in a dedicated service.
- Transcription of non-WAV audio is best-effort (ffmpeg conversion).
- The CAPTCHA gate is human-verification only, not a cryptographic challenge.
- Windows/macOS environments without `ffmpeg` fall back to direct whisper reads.
