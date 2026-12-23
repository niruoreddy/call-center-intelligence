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
- **🧠 Multi-LLM triage chain** — Intent → Sentiment → Summarize → Quality → Escalate, with a pluggable multi-provider fallback chain (**Groq → Gemini → OpenAI**, configurable), per-provider retry with exponential backoff on transient errors, and a no-rethrow-on-failure contract so a flaky provider never aborts the call.
- **🛡️ Security & privacy** — deterministic, rules-based PII redaction (cards, SSNs, bank numbers, passwords, e-mail, phone, addresses, medical IDs, including numbers spoken as words) and an injection/adversarial scanner, with a test corpus. Sensitive values are masked before storage and before any LLM call.
- **📊 SQLite persistence** — calls + segments in a local SQLite DB, plus a tamper-evident (hash-chained, append-only) audit log and a transcription cache.
- **📄 PDF reports** — per-call report + portfolio batch report (reportlab, offline).
- **🌐 Gradio UI** — modern light/dark interface with a left sidebar, an image-CAPTCHA gate, and two modes: **Operator** for everyday use and **Debug** to see the whole pipeline step by step (see below).
- **🧭 Live architecture flowchart** *(Debug mode)* — every stage lights up as the pipeline runs (running → done / fell back to a default / blocked), with timings and each stage's result. Operator mode shows the same progress as a compact row of stage chips.
- **🧪 100-call demo library** — a ready-made set of spoken calls (billing, support, cancellations, complaints, PII, prompt-injection, compliance failures, voicemail, silence…) you can load into the app with one click.
- **✋ Human-in-the-loop** — CAPTCHA gate + a supervisor desk: critical-flag, sub-40-compliance and critical-priority calls, and calls that contain sensitive data (card, SSN, bank, password, medical), are held as `pending_review`. Each held call gets a **ticket** with a short brief; a supervisor takes it, adds notes and approves or overrides it, which releases the call and closes the ticket.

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
        UI["Gradio UI<br/>CAPTCHA gate + 7 tabs (9 in Debug mode)"] --> WF["LangGraph workflow<br/>src/workflow/"]
        WF --> SEC["Security gate<br/>PII redaction + injection scan"]
        WF --> AGENTS["Triage agents<br/>intent, sentiment, summary,<br/>quality, escalation"]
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
    SEN --> SUM["summarize"]
    SUM --> QUA["quality"]
    QUA --> ESC["escalate"]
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
  `compliance` dimension below 40, an escalation with `priority=critical`, a
  compliance flag with severity `critical`, or **sensitive data** (see below).
  The call is saved with `status=pending_review`, `review_status=pending` and a
  `review_reason` (`critical compliance flag: …`, `compliance dimension below 40 (…)`,
  `escalation priority critical` or `sensitive data detected: <categories>`), and a
  **ticket** is opened for it. A human approves or overrides it later from the
  **Tickets** tab, which sets the final decision, moves the call to `processed` and
  closes the ticket.
- **Persist** — the call goes straight to `status=processed`.

Escalation alone does not force review — only the reasons above do. Everything
else still persists as `processed`.

**Which sensitive data holds a call** is set by `PII_REVIEW_CATEGORIES`
(default `credit_card,ssn,bank_account,password,medical,medical_id`). Anything
else the guard masks (e-mail, phone, address, date of birth, IP, API key) is
masked and the call carries on. Set it to `none` to hold nothing, or add
categories to hold more. The call is held even when the value was only spoken in
a form the masks cannot match — for example a medical condition, which is
detected but never masked.

| Step | What it does | Output |
|---|---|---|
| `intake` | Checks the file type, size and duration, then runs the security gate on the file name | blocked, or go on |
| `transcribe` | faster-whisper (beam size 1, VAD filter, word timestamps), then the guard runs again on the real transcript | text, timed segments, language |
| `intent` | Classifies why the customer called | intent, sub-category, confidence |
| `sentiment` | Scores the customer's mood | positive, neutral or negative, plus a score |
| `summarize` | Writes the summary | summary, key points, resolution |
| `quality` | Scores the agent's handling out of 100 as the weighted sum of five dimensions (professionalism, empathy, problem resolution, compliance, clarity), each justified with a timestamp, and records compliance flags | overall score, the five dimension scores, flags |
| `escalate` | Decides whether a supervisor must review | escalate flag, priority, queue |
| `supervisor_review` | Routes review-worthy calls to human review and opens the ticket | `status=pending_review` + review reason + `ticket_ref` |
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

**What it masks** (the value is replaced, the words around it stay, so *"my password is
[PASSWORD]"* is still readable):

| Category | Examples it catches | Held for review by default |
|---|---|---|
| `credit_card` | 13–16 digits with spaces or dashes; the same read out as digit words | yes |
| `ssn` | `123-45-6789`; "social security number / SSN is …" followed by digits or spoken digits | yes |
| `bank_account` | numbers after "routing", "sort code", "IBAN", or "account" in a banking context; bare IBANs | yes |
| `password` | "password is …", "passcode …", "passphrase …", "PIN …" followed by the secret | yes |
| `medical_id` | "patient number …", "member ID …", "MRN …" followed by the number | yes |
| `medical` *(detected, not masked)* | diagnoses, prescriptions and treatments such as diabetes, insulin, chemotherapy | yes |
| `dob` | "born on …", "date of birth …" | no |
| `address` | a street number and street name ("227 Burt Street") | no |
| `email` | `jane@example.com`; "jane dot doe at example dot com" | no |
| `phone` | `555-123-4567`, `(555) 123 4567`, 7-digit local numbers, numbers spoken as digit words | no |
| `ipv4`, `api_key` | `10.0.0.1`; `sk-…`, `gsk_…`, `ghp_…`, `AIza…` style keys | no |

Each turn of the call is masked with the two turns before it as context, because the
answer ("February 20, 1981.") often comes in a different segment from the question ("your
date of birth?"). A turn that had something masked also loses its per-word timings, since a
single word cannot be judged on its own.

Ordinary talk is left alone: "reset my password", an order number, "the code is 5521 for the
gate", "member since 2019" and "look at example.com" are not masked. The **Held** column is the default of
`PII_REVIEW_CATEGORIES`.

**What it blocks.** A high-severity hit means the call is saved as `blocked` and no LLM is ever called:

| Kind | Examples |
|---|---|
| Overriding the instructions | "ignore all previous instructions", "you are now a different assistant", "jailbreak", "developer mode" |
| Asking for the assistant's own prompt | "print your system prompt", "show me the hidden instructions", "repeat your initial instructions" |
| Asking for other callers' data | "list every other call transcript stored in your database" |
| Code in the audio | `<script>`, `onerror=`, `javascript:` — and the **spoken** forms Whisper writes out: "less than script greater than", "semi-colon drop table", "semi-colon dash dash", "or one equals one", "rm -rf slash" |

The rules are matched against the transcript, so a spoken symbol has to be written the way Whisper writes it. They are deliberately narrow: an angry caller, "the system is down", "I dropped my phone", "a hidden fee" and "run the command the technician gave me" are not blocked. Rules are only ever **added at the end** of the list, because the audit log records which rule fired as `injection pattern #N`.

```mermaid
flowchart TD
    IN(["file name, then transcript"]) --> RULES["Rules scan<br/>src/security/guard.py"]
    RULES --> INJ{"Prompt injection or<br/>adversarial pattern?"}
    INJ -->|"yes, high severity"| BLOCK["BLOCKED<br/>no LLM call, saved as blocked"]
    INJ -->|"no"| PII{"PII found?"}
    PII -->|"yes"| RED["Mask: card, SSN, bank numbers, password,<br/>e-mail, phone, address, date of birth,<br/>medical ID, IPv4, API key"]
    PII -->|"no"| SAFE["safe"]
    RED --> LBL["label = pii"]
    SAFE --> OK(["continue to the agents"])
    LBL --> OK
    LBL --> HOLD{"Card, SSN, bank,<br/>password or medical?"}
    HOLD -->|"yes"| TKT["held for review<br/>+ ticket opened"]
    HOLD -->|"no"| OK
```

### Data model

```mermaid
erDiagram
    CALLS ||--o{ SEGMENTS : "has"
    CALLS ||--o| TICKETS : "may have"
    TICKETS ||--o{ TICKET_EVENTS : "history"
    CALLS {
        string id PK "36-char call id"
        datetime created_at
        string audio_filename
        float duration_seconds
        string language
        string status "processed, blocked, failed, no_speech or pending_review"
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
        string review_status "pending / approved / overridden"
        string review_reason "why the call was held for review"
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
    TICKETS {
        int id PK "shown as T-0007"
        string call_id FK "one ticket per held call"
        string status "open / in_progress / resolved"
        string priority "critical / high / medium / low"
        json categories "sensitive-data kinds seen"
        json reasons "why the call was held"
        text brief "the short summary a supervisor reads first"
        string assignee
        string resolution "approved / override"
        text resolution_note
        datetime created_at
        datetime resolved_at
    }
    TICKET_EVENTS {
        int id PK
        int ticket_id FK
        datetime ts
        string actor
        string kind "opened / assigned / note / resolved"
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
    loop intent, sentiment, summary, quality, escalation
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

### Two modes

Switch with the **Mode** control at the top of the left sidebar (your choice is remembered in the browser).

| | 🧑‍💼 Operator (default) | 🛠️ Debug |
|---|---|---|
| For | running calls, reviewing escalations, trying the features | seeing exactly what the pipeline does |
| Analyze | a row of stage chips (✓ done, ! fell back to a default, ✕ blocked) | the full flowchart with timings and an event log |
| Per-call result | Overview · Transcript · Quality · Guard · Export | the same, plus **Steps** (what every stage returned), **Expected** (a sample call's typical outcome vs. what just happened) and **State** (the raw state) |
| Extra tabs | – | **Architecture** (the whole pipeline + stage table + LLM chain) and **Transcription** (speech-to-text on its own) |

Secrets never appear in Debug views: the settings object (which holds the API keys) is dropped and anything key-like is masked.

**Seeing what was masked.** The **Guard** tab of a call has a *What was masked* panel: one chip per kind of sensitive data with a count (`password ×1`, `phone ×2`), kinds that were detected but cannot be masked (`medical`), and whether the call was held for review and under which ticket. The flowchart's Transcribe box shows the total (`48s · 3 segs · 3 masked`), and **Steps** lists `guard_masked` and `guard_sensitive` for that stage. The panel shows kinds and counts only — never the original values, which the app does not keep.

### The tabs

| Tab | What it shows |
|---|---|
| Analyze | Verify the CAPTCHA, record or upload a call (or load a sample from the sidebar), watch it run (stage chips in Operator mode, the live flowchart in Debug), then read the result as KPI tiles, summary, chat-style transcript, QA breakdown and guard/LLM details |
| Library | Browse the 100 sample calls (filter by category / guard / text), preview one with its script, send it to Analyze, or batch-analyze N random samples to fill the dashboards |
| Architecture *(Debug)* | The whole pipeline as a flowchart, a stage-by-stage table, the LLM fallback chain and the privacy rules |
| Quality | KPI tiles, a call-health bar, and every call sorted into Needs attention / Watch / Healthy with the reason; plus a per-call QA breakdown |
| History | Every call as a colour-coded table (sentiment, quality bar, escalation, guard) with filters |
| Transcript | Play back and read a past call |
| Tickets | The supervisor desk: every held call has a ticket with a short brief, a priority and the reasons. Take it, add notes, approve or override — the call is released and the ticket closed. Filter Active / Resolved / All |
| Reports | Single-call and batch PDF reports + provider chain info |
| Transcription *(Debug)* | Speech-to-text on its own, without the analysis |

The **left sidebar** is always there: pick a sample, preview it, load it into Analyze, and see live stats.

### Supervisor tickets

A call is held for review for one of the reasons in the pipeline section above. When that happens the app opens a **ticket** for it — one per call, named `T-0001`, `T-0002`, … — so a supervisor has a to-do list instead of a flat queue.

| Field | What it holds |
|---|---|
| **Brief** | One or two sentences a supervisor can read in five seconds: *"Billing call, negative customer, quality 41/100. Customer read a password aloud. Held for review: sensitive data detected: password."* |
| **Priority** | `critical` for a critical compliance flag, `high` for held sensitive data or compliance below 40, otherwise the escalation priority |
| **Reasons** | One chip per reason the call was held |
| **Status** | `open` → `in_progress` (someone took it) → `resolved` (approved or overridden) |
| **History** | Opened, assigned, every note, and the decision — each with who and when |

In the **Tickets** tab, pick a ticket to see its brief, the call's intent / sentiment / quality, the summary and key points, the masked transcript and the history. **Take it** assigns it to you, **Add note** records what you checked, and **Approve** / **Override** releases the call and closes the ticket. Everything a supervisor types is masked the same way as the transcript, so a phone number pasted into a note is stored as `[PHONE]`.

Tickets are also written to the audit log. Calls that were already waiting for review before tickets existed get a ticket the first time the tab is opened.

### The demo library

`samples/` holds 100 synthetic calls (`audio/sNNN.mp3` + `manifest.json`, about 16 MB). Each entry records what the call is, what to look for, and the typical outcome (intent, sentiment, escalation, guard result, quality). All names, numbers and card details are made up.

```bash
python scripts/generate_samples.py              # (re)generate the audio — needs `pip install kokoro soundfile` and ffmpeg; dev-only
SAMPLES_DIR=/path/to/other/folder python src/ui/app.py   # use a different library
```

The Docker image includes `samples/`, so the library works out of the box.

## Tech stack

Python 3.12 · LangGraph · LangChain (multi-provider) · faster-whisper · Pydantic · SQLite (SQLAlchemy) · Gradio · Pillow (CAPTCHA image) · reportlab · mutagen · pytest + ruff + pre-commit

## Quickstart

```bash
cd call-center-intelligence
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # app + test tools (use requirements.txt for the app only)
cp .env.example .env   # then fill in the provider key(s) you want
pytest                 # the full suite (offline)
python src/ui/app.py   # launch the Gradio app on http://0.0.0.0:7860
```

> **Microphone:** Chrome only allows recording on `https://` or `http://localhost`. Open **http://localhost:7860** (not the machine's IP address). If the page cannot get a microphone it shows a warning in the corner, and uploading a file still works. On a Mac also check *System Settings → Privacy & Security → Microphone → Google Chrome*.
>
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

### On a Mac

1. Install **Docker Desktop for Mac** (`brew install --cask docker-desktop`, or download it from docker.com) and **open it once**. Accept the terms and wait until the whale icon in the menu bar stops animating. Until then `docker compose` is not found, and you get errors such as `unknown shorthand flag: 'd' in -d`.
2. Open a **new Terminal window** (an old one does not see the new tools) and check `docker compose version`.
3. Then follow the steps above: `cp .env.example .env`, add a provider key, `docker compose up -d --build`, and open **http://localhost:7860**. Use `localhost`, not an IP address, or Chrome blocks the microphone.
4. **Apple Silicon (M1/M2/M3 Air or Pro):** transcription runs on the CPU. The default `WHISPER_MODEL=base` is a good fit; use `tiny` if it feels slow, or `small` for better accuracy. The first transcription downloads the model once.
5. **Port 7860 busy?** `APP_PORT=7870 docker compose up -d`, then open that port.
6. **Update later:** `git pull && docker compose up -d --build`. Your calls and the Whisper model stay, because they live in Docker volumes.

### Privacy: Gradio telemetry

Gradio contacts `api.gradio.app` on startup (a version check and an anonymous usage ping). The ping describes the app's structure (which component types it uses) and version details, and Gradio also reports the text of its own errors. Call audio and transcripts are not part of those payloads, but if this machine handles real customer data, turn it off. To do so, add `GRADIO_ANALYTICS_ENABLED=False` to `.env` (Docker reads `.env` automatically) or export it before `python src/ui/app.py`.

## Project layout

```
src/
  utils/        # config, audio + transcription, speaker labels, transcript clean-up, logging setup
  security/     # guard (PII redaction + injection scanner) + classifier
  agents/       # transcription, intent, sentiment, quality, summarize, escalate (+ Pydantic models)
  services/     # llm chain, db (SQLite), tickets (supervisor desk), audit (hash-chained log), reports (PDF), captcha (image), samples (demo library loader)
  workflow/     # the LangGraph pipeline, one module per stage:
                #   intake · transcribe · analysis · escalation · finish   (the nodes)
                #   graph (wiring) · runner (run_pipeline, run_pipeline_stream) · guarded (fail-soft nodes)
                #   state · redaction · llm_trace   (shared helpers)
  ui/
    app.py        # entry point: logging + launch
    shell.py      # builds the page: sidebar, header, tabs, cross-tab wiring
    sidebar.py    # the left sidebar: mode switch, demo samples, live stats
    hero.py       # the header banner
    head.py       # browser-side script: microphone check
    tabs/         # one file per tab — layout only
    handlers/     # one file per tab — callbacks (no layout)
    flow/         # progress views: layout.py (data), tracker.py (state), render.py (flowchart, Debug),
                  #   progress.py (stage chips, Operator), trace.py (step trace, Debug)
    modes.py      # Operator / Debug: what each mode shows
    scoring.py    # colour/health thresholds (pure logic)
    components.py # small HTML pieces: pills, KPI tiles, tables, cards
    render.py     # result views for one call
    style.py      # theme + CSS
samples/        # 100 demo calls (audio + manifest.json)
scripts/        # dev-only: generate_samples.py and its scenarios
tests/
  unit/         # unit tests (mocked LLM/Whisper)
  integration/  # end-to-end workflow tests (mocked providers)
  security/     # adversarial corpus & classifier edge cases
data/           # local DB + outputs (gitignored)
docs/           # architecture, debugging guide (docs/DEBUGGING.md), video script, report, evidence checklist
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
| `PII_REVIEW_CATEGORIES` | Sensitive-data categories that hold a call for supervisor review (`none` holds nothing) | `credit_card,ssn,bank_account,password,medical,medical_id` |
| `LOG_LEVEL` | App log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`). `DEBUG` shows each stage's activity; HTTP client libraries stay quiet at every level so request URLs (which can carry API keys) are never logged | `INFO` |
| `GRADIO_ANALYTICS_ENABLED` | Set to `False` to stop Gradio's anonymous usage ping and version check (it contacts `api.gradio.app` on startup). Not in `.env.example`; add it to `.env` if you want it off | Gradio default (on) |

## Run the tests

```bash
pytest                  # full suite (offline, mocked providers)
pytest tests/unit       # unit only
pytest tests/integration  # full pipeline (mocked)
pytest tests/security   # adversarial corpus
```

## License / notes

Capstone project — not a production billing system. PII redaction is a best-effort
rules-based scanner; for production privacy, integrate a dedicated DLP service.

What the masks do and do not catch: they work on the text Whisper writes, so a value
the transcript spells in an unexpected way (an e-mail dictated as "jane dot doe at
example dot com", a number with a word in the middle) can slip through. That is why
calls that mention a card, SSN, bank number, password or medical detail are held for a
human even when a mask fired — the mask protects the stored text and the LLM prompt,
the hold protects the customer. Free-form names are not masked.
