# 🎙️ Call Center Intelligence System

Production-grade AI-powered call center QA triage pipeline. Upload a call recording and the system transcribes it, classifies intent and sentiment, scores quality, generates a summary + resolution, escalates when needed, and produces a PDF report — all behind a security guardrail that redacts PII and blocks adversarial input. Calls that flag a critical compliance or priority issue are held in a supervisor review queue until a human approves or overrides them.

> Built from scratch as a capstone project — inspired by the problem statement, not by a copy of any reference solution.

## Demo video

▶️ **[Watch the 2-minute project walkthrough](docs/video/call-center-intelligence.mp4)** — the problem, the LangGraph agent pipeline, the multi-provider LLM chain, the security guard, the UI and reports, and testing. Subtitles: [`call-center-intelligence.srt`](docs/video/call-center-intelligence.srt).

## Presentation slides

📑 **[View the 14-slide deck (PDF)](docs/slides/call-center-intelligence.pdf)** · [Editable PowerPoint](docs/slides/call-center-intelligence.pptx) — the problem, the architecture, the pipeline, the LLM fallback chain, security, data and reports, the app, the tech stack, testing, and limits.

## Features

- **🎙️ Intake & security gate** — audio validation (format, size, duration) + PII redaction and adversarial/prompt-injection detection. High-severity input is refused before any LLM call.
- **🗣️ Transcription** — faster-whisper (offline), produces text + timestamped segments.
- **🧠 Multi-LLM triage chain** — Intent → Sentiment → Quality → Summarize → Escalate, with a pluggable multi-provider fallback chain (**Groq → Gemini → OpenAI**, configurable), per-provider retry with exponential backoff on transient errors, and a no-rethrow-on-failure contract so a flaky provider never aborts the call.
- **🛡️ Security & privacy** — deterministic, rules-based PII redaction and injection/adversarial scanner with a test corpus.
- **📊 SQLite persistence** — calls + segments stored in a local SQLite DB.
- **📄 PDF reports** — per-call report + portfolio batch report (reportlab, offline).
- **🌐 Gradio UI** — CAPTCHA gate, Analyze / Transcription / Quality / Transcript / History / Review queue / Reports tabs.
- **✋ Human-in-the-loop** — CAPTCHA gate + a supervisor review queue: critical-flag, sub-40-compliance and critical-priority calls are held as `pending_review` until a supervisor approves or overrides them.

## Architecture

### System overview

The Gradio app is the only entry point. It hands each recording to a LangGraph
pipeline, and the pipeline calls four services: faster-whisper (speech to text),
a multi-provider LLM chain, SQLite (persistence) and reportlab (PDF reports).

```mermaid
flowchart LR
    User(["Supervisor / QA analyst"]) --> UI

    subgraph APP["Call Center Intelligence System"]
        direction LR
        UI["Gradio UI<br/>CAPTCHA gate + 7 tabs"] --> WF["LangGraph workflow<br/>src/workflow.py"]
        WF --> SEC["Security gate<br/>PII redaction + injection scan"]
        WF --> AGENTS["Triage agents<br/>intent, sentiment, quality,<br/>summary, escalation"]
        AGENTS --> CHAIN["LLM chain<br/>src/services/llm.py"]
        WF --> DB[("SQLite<br/>calls + segments")]
        UI --> REP["PDF reports<br/>reportlab"]
        DB --> REP
    end

    WF --> WHISPER["faster-whisper<br/>local speech to text"]
    CHAIN --> GROQ["Groq<br/>llama-3.3-70b-versatile"]
    CHAIN -.-> GEMINI["Google Gemini<br/>gemini-2.0-flash"]
    CHAIN -.-> OPENAI["OpenAI<br/>gpt-4o-mini"]
```

Solid arrows are always used. Dotted arrows are fallbacks that are only tried when the provider before them fails.

### Pipeline (LangGraph)

The graph has one entry point and five ways out: **processed**, **blocked**, **failed**, **no_speech** or **pending_review**.
The five agents run one after another, in this order. Each one reads the
transcript, and the escalation agent also reads the quality and sentiment scores.

```mermaid
flowchart TD
    START(["audio file"]) --> INTAKE["intake<br/>validate audio + guard + classify"]
    INTAKE -->|"high severity or invalid audio"| PB["persist_blocked"]
    INTAKE -->|"ok"| TR["transcribe<br/>faster-whisper + re-check the transcript"]
    TR -->|"high severity in transcript"| PB
    TR -->|"transcription error"| FAIL["failed<br/>persist failed call"]
    TR -->|"no speech detected"| NS["no_speech<br/>persist no-speech call"]
    TR -->|"ok"| INT["intent"]
    INT --> SEN["sentiment"]
    SEN --> QUA["quality"]
    QUA --> SUM["summarize"]
    SUM --> ESC["escalate"]
    ESC -->|"review-worthy call"| RV["supervisor_review<br/>status = pending_review"]
    ESC -->|"clean call"| PER["persist<br/>status = processed"]
    RV --> DONE(["END"])
    PER --> DONE
    PB --> DONE
    FAIL --> DONE
    NS --> DONE
```

After the escalation agent decides whether the call must go to a supervisor, the
graph routes the call one of two ways:

- **Review** — the call must be reviewed before it is processed: it carries a
  `compliance` dimension below 40, an escalation with `priority=critical`, or a
  compliance flag with severity `critical`. The call is saved with
  `status=pending_review`, `review_status=pending` and a `review_reason`
  (`critical flag`, `compliance < 40` or `critical priority`). A human approves
  or overrides it later from the **Review queue** tab, which sets the final
  decision and moves the call to `processed`.
- **Persist** — the call goes straight to `status=processed`.

Escalation alone does not force review — only the severity-gated reasons above
do. Everything else still persists as `processed`.

| Step | What it does | Output |
|---|---|---|
| `intake` | Checks the file type, size and duration, then runs the security gate on the file name | blocked, or go on |
| `transcribe` | faster-whisper (beam 5, VAD filter), then the guard runs again on the real transcript | text, timed segments, language |
| `intent` | Classifies why the customer called | intent, sub-category, confidence |
| `sentiment` | Scores the customer's mood | positive, neutral or negative, plus a score |
| `quality` | Scores the agent's handling out of 100 (greeting, problem, empathy, closure) | score and a list of issues |
| `summarize` | Writes the summary | summary, key points, resolution |
| `escalate` | Decides whether a supervisor must review | escalate flag, priority, queue |
| `supervisor_review` | Routes review-worthy calls to human review | `status=pending_review` + review reason |
| `persist` | Saves the call and its segments | SQLite row |

If an LLM step fails, the pipeline does not stop. That step falls back to a neutral default and the error is stored with the call, so the later steps and the saved record still complete. The same applies to individual LLM **attempts** inside a step: transient errors (429 / 5xx / rate-limit-style words) are retried with exponential backoff (1.0s base, jitter, capped at 8s) up to `LLM_MAX_ATTEMPTS` (default 3), and provider errors that are clearly permanent (e.g. auth/key) are not retried — they fall straight back to the next provider in the chain.

### Multi-provider LLM fallback

Every agent calls the same chain. For each provider it tries the main model,
then the fallback model, and only then moves to the next provider. Each failed
attempt is recorded in `chain_attempts`, and the provider that answered is
recorded in `chain_used`.

```mermaid
flowchart TD
    REQ(["agent prompt"]) --> G1["Groq<br/>main model"]
    G1 -->|"error or no key"| G2["Groq<br/>fallback model"]
    G2 -->|"error"| M1["Gemini<br/>main model"]
    M1 -->|"error or no key"| M2["Gemini<br/>fallback model"]
    M2 -->|"error"| O1["OpenAI<br/>main model"]
    O1 -->|"error or no key"| O2["OpenAI<br/>fallback model"]
    O2 -->|"error"| ERR["RuntimeError<br/>all providers failed"]
    G1 -->|"ok"| OUT(["JSON answer + provider + model"])
    G2 -->|"ok"| OUT
    M1 -->|"ok"| OUT
    M2 -->|"ok"| OUT
    O1 -->|"ok"| OUT
    O2 -->|"ok"| OUT
```

The order comes from `PRIMARY_PROVIDER` and `LLM_CHAIN` in `.env`. At least one provider key is required.

### Security and privacy gate

The gate is a set of fixed rules and not a model, so it can be tested on its own
and costs nothing to run. It runs before any LLM call, and a high-severity hit
means no LLM is called for that call at all.

```mermaid
flowchart TD
    IN(["file name, then transcript"]) --> RULES["Rules scan<br/>src/security/guard.py"]
    RULES --> INJ{"Prompt injection or<br/>adversarial pattern?"}
    INJ -->|"yes, high severity"| BLOCK["BLOCKED<br/>no LLM call, saved as blocked"]
    INJ -->|"no"| PII{"PII found?"}
    PII -->|"yes"| RED["Redact: credit card, SSN, email,<br/>phone, IPv4, API key"]
    PII -->|"no"| SAFE["safe"]
    RED --> LBL["label = pii"]
    SAFE --> OK(["continue to the agents"])
    LBL --> OK
```

### Data model

```mermaid
erDiagram
    CALLS ||--o{ SEGMENTS : "has"
    CALLS {
        string id PK "36-char call id"
        datetime created_at
        string audio_filename
        float duration_seconds
        string language
        string status "processed, blocked, failed or pending_review"
        text transcript
        string intent
        string sentiment
        float sentiment_score
        float quality_score
        bool escalate
        string escalation_priority
        string escalation_queue
        text summary
        json key_points
        string guard_severity
        bool guard_blocked
        string classification_label
        json chain_used
        json chain_attempts
        string report_path
        string review_status "pending / approved / overridden / dismissed"
        string review_reason "critical flag / compliance < 40 / critical priority"
        string reviewer
        string decision
        datetime reviewed_at
    }
    SEGMENTS {
        int id PK
        string call_id FK
        int idx "position in the call"
        float start_sec
        float end_sec
        text text
    }
```

The table above shows the main columns. The full list is in `src/database/models.py`.

### How one call flows through the app

```mermaid
sequenceDiagram
    actor U as Analyst
    participant UI as Gradio UI
    participant CAP as CAPTCHA
    participant WF as LangGraph
    participant W as faster-whisper
    participant L as LLM chain
    participant DB as SQLite
    participant R as PDF report

    U->>UI: open the app
    UI->>CAP: issue challenge
    U->>UI: solve CAPTCHA, upload a recording
    UI->>WF: run_pipeline(audio_path)
    WF->>WF: validate audio + security gate
    WF->>W: transcribe
    W-->>WF: text + timed segments
    WF->>WF: guard the transcript again
    loop intent, sentiment, quality, summary, escalation
        WF->>L: prompt
        L-->>WF: JSON result (provider and model recorded)
    end
    WF->>DB: save call and segments
    WF-->>UI: result
    UI-->>U: scores, summary, escalation flag
    U->>UI: ask for a report
    UI->>R: generate_report(call)
    R-->>U: PDF
```

### The seven tabs

| Tab | What it shows |
|---|---|
| Analyze | Upload a recording and see intent, sentiment, quality, summary and escalation |
| Transcription | The transcript with its timed segments |
| Quality | The aggregate stats and the per-call dimension breakdown |
| Transcript | Play back and read a past call |
| History | Recent calls and overall statistics |
| Review queue | Pending-review calls: approve, override, or just refresh; the decision is recorded on the call |
| Reports | Single-call and batch PDF reports + provider chain info |

## Tech stack

Python 3.12 · LangGraph · LangChain (multi-provider) · faster-whisper · Pydantic · SQLite (SQLAlchemy) · Gradio · reportlab · mutagen · pytest + ruff + pre-commit

## Quickstart

```bash
cd call-center-intelligence
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # app + test tools (use requirements.txt for the app only)
cp .env.example .env   # then fill in the provider key(s) you want
pytest                 # 217 tests
python src/ui/app.py   # launch the Gradio app on http://0.0.0.0:7860
```

> The app **requires at least one LLM provider API key** for the triage chain.
> Everything else (audio validation, guardrails, reports, persistence) works offline.

## Run with Docker

The easiest way to deploy. You need Docker with the Compose plugin.

```bash
cp .env.example .env        # then add at least one provider key (GROQ_API_KEY, GEMINI_API_KEY or OPENAI_API_KEY)
docker compose up -d --build
# open http://localhost:7860
```

- **Port:** set `APP_PORT=8080` in your shell or `.env` to publish on another host port.
- **Data:** the call history (SQLite), reports and outputs live in the `ccis-data` volume, so they survive restarts and rebuilds.
- **Whisper model:** downloaded on the first transcription and kept in the `ccis-model-cache` volume, so a rebuilt container does not download it again. The first call after a fresh install is slower for this reason.
- **Health:** the container reports `healthy` once the web UI answers (`docker compose ps`).
- **Logs / stop:** `docker compose logs -f app`, `docker compose down`. `docker compose down -v` also **deletes the data volumes**.
- **CPU only:** the image runs transcription on CPU (int8). GPU use needs the NVIDIA container runtime and a CUDA image, which this setup does not include.
- **Plain Docker:** `docker build -t call-center-intelligence . && docker run -p 7860:7860 --env-file .env -v ccis-data:/app/data call-center-intelligence`

The image installs only the runtime dependencies (`requirements.txt`). Test tools are in `requirements-dev.txt`.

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
  unit/         # 185+ unit tests (mocked LLM/Whisper)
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
| `LLM_MAX_ATTEMPTS` | Max attempts per provider call before falling back (transient errors only) | `3` |
| `LLM_BACKOFF_BASE` | Exponential-backoff multiplier in seconds (1.0 = 1s base, capped at 8s) | `1.0` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `GROQ_API_KEY` | Provider keys | empty |
| `OPENAI_MODEL` / `GEMINI_MODEL` / `GROQ_MODEL` | Model names | (see .env.example) |
| `WHISPER_MODEL` | faster-whisper model | `base` |
| `CAPTCHA_ENABLED` | Toggle the CAPTCHA gate | `true` |

## Run the tests

```bash
pytest                  # full suite (217 tests)
pytest tests/unit       # unit only
pytest tests/integration  # full pipeline (mocked)
pytest tests/security   # adversarial corpus
```

## License / notes

Capstone project — not a production billing system. PII redaction is a best-effort
rules-based scanner; for production privacy, integrate a dedicated DLP service.
