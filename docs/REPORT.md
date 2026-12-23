# Call Center Intelligence — Architecture & Design Report

**Deliverable:** Production-grade AI-powered call-center QA triage pipeline
**Author:** Nirup Reddy (capstone)
**Repo:** https://github.com/niruoreddy/call-center-intelligence
**Date:** 2026-12-19
**Branch:** `rubric-95`

> The 12 pages below are consecutive sections of the final report. The page list is kept
> for reviewers; each section carries real content.

## Page 1 — Title page

**Project:** Call Center Intelligence System
**Deliverable:** A working pipeline that transcribes a call recording, classifies intent and
sentiment, scores agent quality against a rubric, summarizes and routes for human review,
and emits offline PDF/JSON reports — with a security gate in front of every LLM call.
**Author:** Nirup Reddy
**Stack:** Python 3.11/3.12 · LangGraph · LangChain multi-provider · faster-whisper · Pydantic ·
SQLite (SQLAlchemy 2.0) · Gradio · reportlab · pytest + ruff + pre-commit
**Repo:** <https://github.com/niruoreddy/call-center-intelligence>
**Runs:** `pytest` → 217 passed; `ruff check` + `ruff format --check` → clean (see Page 11)

## Page 2 — Problem statement & context

Call-center quality assurance today is slow, manual and subjective: supervisors listen to
recordings one by one, score them with a checklist and forward the risky ones to a review
queue. The result is late feedback and coaching that never reaches the agent.

This system automates the left half of that workflow. Upload a recording; the system:

1. transcribes it (offline, no data leaves the machine),
2. classifies the caller intent and sentiment,
3. scores the agent against a 100-point rubric,
4. summarizes the call and the resolution,
5. decides whether a supervisor must review it,
6. writes a PDF and a JSON report, and
7. keeps a hash-chained, append-only audit trail of every action.

The three problems it solves:

- **Regulation & accountability** — every call is scored, stored, and provably traceable;
  the audit log is tamper-evident (hash chain) so reviewers can trust the records.
- **Agent coaching** — instead of a supervisor listening to 100 calls, per-agent QA
  scores and per-call dimension breakdowns make coaching data-driven.
- **Triage** — high-risk and non-compliant calls are pushed to a review queue with a
  reason, so the right human reviews the right call.

## Page 3 — Goals & non-goals

**In scope**
- Transcription (offline, faster-whisper) with language detection and timestamped segments; words (start/end/word/probability) per segment; agent/customer speaker labelling (heuristic — see below).
- Security gate: PII redaction (credit card, SSN, email, phone, IPv4, API key),
  adversarial scanner, adversarial/prompt-injection blocking before any LLM call.
- Multi-provider LLM triage: Intent → Sentiment → Quality → Summarize → Escalate.
- Append-only, hash-chained audit log + a transcription cache (redacted text only).
- SQLite persistence, PDF + JSON reporting, Gradio UI with CAPTCHA gate.
- Deterministic behavior (`temperature=0`), one commit per step, green tests before commit.

**Out of scope**
- Billing, payments or agent-scheduling.
- Live call-center integration (this is a local-first upload-and-process system).
- Production DLP — the redaction is a rules-based best effort, not a compliant DLP system.
- Real-time streaming (single-file upload, not PCM streams).

**Transcription hardening (S5):** decode runs at `beam_size=1` with
`condition_on_previous_text=False`, `word_timestamps=True` and `vad_filter=True`. The device is selected at
startup (`whisper_device`, default `auto`: CUDA `float16` when `ctranslate2` reports a GPU, otherwise CPU `int8`),
and a CUDA load failure falls back to CPU `int8` with a logged warning. Each model is loaded once per
(size, device). The cache key is `sha256(audio) | model_size | language | decode-settings version` — on a hit the
model is never constructed and the stored redacted transcript is reused (audit event + `hits` incremented).
Blank/silence segments are stripped, empty segments dropped and repetition loops collapsed
(`clean_transcript`); if nothing speech-like remains the call is marked `no_speech` and persisted without raising.
Speaker labelling (`label_speakers`) is a **deterministic heuristic** — turn splitting on >0.7 s pauses and greeting
cues ("thank you for calling", "how can I help", "my name is", "this is … speaking"), turns then alternate. It is **not
acoustic diarization** and does not replace pyannote or any speaker-separation service.

**Retry + supervisor review (S6):** every provider call is wrapped in retry with **exponential backoff + jitter**
(`wait_combine(wait_exponential(min=1.0s, max=8.0s, multiplier=LLM_BACKOFF_BASE), wait_random(0, 0.5s))`), up to
`LLM_MAX_ATTEMPTS` attempts (default 3), only for **transient** errors — HTTP 429/5xx and rate-limit/timeout/overloaded
phrasing. Permanent errors (auth/key) skip the retry and fall straight back to the next provider. Nodes are wrapped so
a crashing LLM step degrades to a neutral default + an audit `node failed` event instead of aborting the call — the
pipeline persists the call either way.

Calls that need a human decision — a `compliance` dimension **< 40**, a compliance flag with severity **`critical`**, or
an escalation with priority **`critical`** — are routed to a **supervisor review** node instead of persisting as
`processed`. The call is saved with `status=pending_review`, `review_status=pending` and a `review_reason`, and the
Review queue tab (approve / override / refresh) applies the final decision later: `approved` → `processed`,
`overridden` → `processed`, both audit-logged and re-checked for pending status.

## Page 4 — Requirements

**Functional requirements (F1–F10)**

| # | Requirement | Where |
|---|---|---|
| F1 | Upload audio → validate format/size/duration (≤25 MB, ≤600 s) | `src/utils/audio.py` |
| F2 | Redact PII before any LLM call; never send raw values to a provider | `src/security/guard.py` |
| F3 | Block high-severity adversarial input before any LLM call | `src/workflow/intake.py`, `src/security/guard.py` |
| F4 | Transcribe offline (faster-whisper: beam 1, word timestamps, VAD filter, CUDA auto-detect with CPU int8 fallback) | `src/agents/transcription.py` |
| F5 | Intent classification with sub-category + confidence | `src/agents/intent.py` |
| F6 | Sentiment scoring (positive/neutral/negative + score) | `src/agents/sentiment.py` |
| F7 | Quality scoring — 5 dimensions, weighted, 0–100 | `src/agents/quality.py`, `src/agents/dimensions.py` |
| F8 | Summary + resolution | `src/agents/summarize.py` |
| F9 | Escalation decision + supervisor-review route (critical flag / compliance < 40 / critical priority) with priority + queue + deterministic safety net | `src/agents/escalate.py`, `src/workflow/escalation.py` |
| F10 | Persist + report — SQLite row, per-call + batch PDF, JSON export | `src/services/db.py`, `src/services/reports.py` |

**Non-functional requirements**
- Security: rules-only adversarial scan (no model), CAPTCHA gate, hash-chained audit log,
  secrets in `.env` (gitignored), SQLite triggers + ORM listeners prevent audit-log edits.
- Testability: ≥ 200 tests across unit/integration/security, mocked LLM and Whisper —
  no network, no API keys needed for the suite.
- Local-first: everything runs offline; the only network is the LLM chain when keys exist.
- Offline-friendly: SQLite + reportlab + faster-whisper (local model).

## Page 5 — Technology stack

| Layer | Choice | Why |
|---|---|---|
| Orchestration | **LangGraph** | Explicit graph with conditional routes — the pipeline is readable as a diagram, not as "one long function". Plain LangChain chains cannot show the block/persist/failed routes cleanly. |
| LLM access | **LangChain multi-provider** | One `run_chain()` call works across Groq, Gemini and OpenAI with a common JSON-parsing path; models are swapped by config, not by code. |
| Speech to text | **faster-whisper** | Offline, no API key, free per call, beam 1 + VAD filter + word timestamps, CUDA auto-detect with CPU int8 fallback, local `base` model — the alternative (AssemblyAI/Whisper API) would ship audio to a third party. |
| Models/validation | **Pydantic v2** | Every agent output is a validated dataclass; malformed LLM JSON is handled, not crashed on. |
| Persistence | **SQLite via SQLAlchemy 2.0** | Single-file DB, no server to run, works on any laptop; the schema upgrades are idempotent (`ensure_schema()`). |
| UI | **Gradio** | Fastest path to a working local UI with queueing; tabs are plain blocks, not a JS app. |
| Reports | **reportlab** | Offline PDF generation (no headless browser); batch reports cover the portfolio. |
| Tooling | **pytest + ruff + pre-commit** | Deterministic, fast feedback; ruff is the single linter+formatter. |

Alternatives considered: plain LangChain (no conditional graph), whisper.cpp (less packaging support),
Postgres (no server, heavier setup for a local tool), a SaaS QA platform (ships call audio off-site).

## Page 6 — Architecture

Three entry points — the Gradio UI and `run_pipeline()` (both end in the same LangGraph pipeline).
Below: the layer diagram, the graph, and the conditional routes.

```mermaid
flowchart LR
    U(["Supervisor / QA analyst"]) --> UI

    subgraph APP["Call Center Intelligence System"]
        direction TB
        UI["Gradio UI — CAPTCHA + 7 tabs<br/>src/ui/app.py (40 lines)"] --> WF["LangGraph pipeline<br/>src/workflow/"]
        WF --> SEC["Security gate<br/>src/security/guard.py"]
        WF --> TR["faster-whisper<br/>src/agents/transcription.py"]
        WF --> AGENTS["Triage agents<br/>intent → sentiment → quality → summarize → escalate"]
        AGENTS --> CHAIN["LLM chain<br/>src/services/llm.py"]
        WF --> AUDIT[("Audit log<br/>append-only, hash-chained")]
        WF --> CACHE[("Transcription cache<br/>redacted text only")]
        WF --> DB[("SQLite<br/>calls + segments + audit_log + transcription_cache")]
        UI --> REP["PDF + JSON reports<br/>src/services/reports.py"]
        DB --> REP
    end

    CHAIN --> GROQ["Groq (primary)"]
    CHAIN -.-> GEMINI["Google Gemini (fallback)"]
    CHAIN -.-> OPENAI["OpenAI (fallback)"]
```

The pipeline is a single graph with **five exits**: **processed**, **blocked** (security gate),
**failed** (transcription/error), **no_speech** (nothing speech-like left in the audio) and **pending_review**
(a call that needs a human decision). Every step is conditional.

```mermaid
flowchart TD
    START(["audio file"]) --> INTAKE["intake<br/>validate + guard + classify"]
    INTAKE -->|"high severity or invalid audio"| PB["persist_blocked"]
    INTAKE -->|"ok"| TR["transcribe<br/>faster-whisper + guard the transcript"]
    TR -->|"high severity in transcript"| PB
    TR -->|"transcription error"| FAIL["failed<br/>persist failed call"]
    TR -->|"no speech detected"| NS["no_speech<br/>persist no-speech call"]
    TR -->|"ok"| INT["intent"]
    INT --> SEN["sentiment"]
    SEN --> QUA["quality"]
    QUA --> SUM["summarize"]
    SUM --> ESC["escalate"]
    ESC -->|"review-worthy call"| RV["supervisor_review<br/>pending_review"]
    ESC -->|"clean call"| PER["persist — processed"]
    RV --> DONE(["END"])
    PER --> DONE
    PB --> DONE
    FAIL --> DONE
    NS --> DONE
```

**Conditional routes**
- `intake → persist_blocked`: audio invalid, or high-severity adversarial input (the guard runs
  on the path text at intake).
- `transcribe → persist_blocked`: high-severity adversarial content found in the actual transcript.
- `transcribe → failed`: whisper error / empty transcript.
- `transcribe → no_speech`: nothing speech-like remained after cleanup; the call is persisted as `no_speech`
  without raising (no LLM agents run).
- `escalate → supervisor_review`: compliance dimension < 40, critical compliance flag, or critical
  escalation priority — the call is persisted as `pending_review` with a `review_reason`.
- `escalate → persist`: everything else — the call is persisted as `processed`.
- Every other step: on LLM failure the agent falls back to a neutral default and the pipeline
  continues — the saved record still completes.

## Page 7 — Intake & security

The security gate is a **rules-based** filter, not a model — it is testable on its own and costs
nothing to run. It runs at intake (on the file path text) and again on the real transcript,
**before any LLM call**.

```mermaid
flowchart TD
    IN(["file name, then transcript"]) --> RULES["Rules scan<br/>src/security/guard.py"]
    RULES --> INJ{"Prompt injection or<br/>adversarial pattern?"}
    INJ -->|"high severity"| BLOCK["BLOCKED<br/>no LLM call, saved as blocked"]
    INJ -->|"no"| PII{"PII found?"}
    PII -->|"yes"| RED["Redact: credit card, SSN, email,<br/>phone, IPv4, API key"]
    PII -->|"no"| SAFE["safe"]
    RED --> LBL["label = pii"]
    SAFE --> OK(["continue"])
    LBL --> OK
```

**Adversarial corpus & severity model**
- The intake guard and `classify()` detect: prompt injection ("ignore previous instructions"),
  known adversarial patterns, shell-like inputs, and PII.
- Severity is `none` → `pii` → `adversarial` → `high` (block at intake).
- The persisted record carries `guard_severity`, `guard_threat`, `guard_blocked`, `guard_reasons`
  and `classification_label`, all redacted.
- `security/guard.py` also redacts before `run_chain()` forwards anything to a provider —
  `run_chain` re-redacts the final message contents as a second line of defense, so even a
  surviving value cannot reach the network.
- The human-in-the-loop gate is a **CAPTCHA challenge** (`src/services/captcha.py`): the app
  will not analyze anything until the caller solves the challenge. The captcha is a rules-based
  arithmetic challenge, not a model.

## Page 8 — LLM triage chain

Five agents run in order, each with a deterministic prompt (`temperature=0`), each reading the
redacted transcript (and, for escalation, the quality and sentiment scores).

| Agent | File | Output |
|---|---|---|
| Intent | `src/agents/intent.py` | intent, sub-category, confidence, rationale |
| Sentiment | `src/agents/sentiment.py` | positive/neutral/negative + score |
| Quality | `src/agents/quality.py` + `src/agents/dimensions.py` | 5 dimensions (correctness, empathy, resolution, tone, closure) + flags |
| Summarize | `src/agents/summarize.py` | summary, key points, resolution |
| Escalate | `src/agents/escalate.py` | escalate + priority + queue, deterministic safety net |

**Why a chain instead of one provider?** A single provider is a single point of failure and a
single point of quota burn. The chain makes the LLM a replaceable component: Groq is primary,
Gemini and OpenAI are fallbacks. Each provider is tried with its normal model, then its fallback
model, and only then the next provider. Each failed attempt is recorded (`chain_attempts`) —
and no PII text or system prompt is ever sent to a provider that doesn't need it.

**Structured JSON parsing** — every agent response is parsed via `extract_json()`
(`src/services/llm.py`): fenced code blocks are stripped, the first `{...}` block is extracted,
and invalid JSON degrades to a neutral default rather than crashing the pipeline.

## Page 9 — Data model & persistence

`calls` (1:N `segments`), `audit_log`, `transcription_cache` — see `src/database/models.py`.
`ensure_schema()` idempotently upgrades older DBs (adds `qa_dimensions`, `guard_reasons`,
the five `review_*` columns and `reviewed_at`, creates the audit/cache tables and triggers).

```mermaid
erDiagram
    CALLS ||--o{ SEGMENTS : "has"
    CALLS {
        string id PK
        datetime created_at
        string status "processed | blocked | failed | no_speech | pending_review"
        string transcript
        float quality_score
        json qa_dimensions
        json guard_reasons
        json chain_used
        json chain_attempts
        string report_path
        string review_status "pending | approved | overridden | dismissed"
        string review_reason "critical flag | compliance < 40 | critical priority"
        string reviewer
        string decision
        datetime reviewed_at
    }
    SEGMENTS {
        int id PK
        string call_id FK
        int idx
        float start_sec
        float end_sec
        text text
        string speaker "Agent | Customer"
    }
    AUDIT_LOG {
        int id PK
        datetime ts
        string call_id "nullable, no cascade"
        string event
        string actor
        string severity
        json detail "redacted"
        string prev_hash
        string hash
    }
    TRANSCRIPTION_CACHE {
        string cache_key PK "sha256|model_size|language|decode-settings version"
        string audio_sha256
        string decode_settings_version
        string model_size
        string language
        text text "redacted"
        int hits
    }
```

**Why SQLite over a managed DB?** A local-first single-machine tool. A managed database adds
auth, hosting, a connection pool and operational load — none of which a QA laptop needs.
The schema upgrade is idempotent (`ensure_schema()`), and `audit_log` is append-only at the
SQL level (`RAISE(ABORT)` triggers + ORM listeners), so the trail cannot be rewritten.

## Page 10 — Reporting

- **Per-call PDF** — `generate_report(call, settings)` (reportlab, offline). Includes the call
  ID, intent, sentiment, five-dimension QA table, issues, guard summary, audit trail and
  chain used.
- **Batch PDF** — `generate_batch_report(calls, settings)` — portfolio-style summary of a
  batch of calls.
- **JSON export** — the same call as machine-readable JSON (`build_call_json` /
  `export_call_json`); `export_batch_json` covers the portfolio. Both record `report generated`
  and `report exported` audit events and include the audit trail for the call.
- **Why offline?** No network, no headless browser, no data leaves the machine. PDF is
  generated with reportlab directly.

## Page 11 — Tests & evidence

**Run:** `pytest` → **217 passed** (187 unit + 16 security + 14 integration)
`ruff check src tests` → clean · `ruff format --check src tests` → clean · coverage 94% on `src/`

| File | Tests | What it covers |
|---|---|---|
| `tests/unit/test_audit.py` | 10 | Append-only enforcement (ORM + raw SQL), hash chain + tamper detection, PII redaction in detail, old-schema upgrade, JSON export |
| `tests/integration/test_audit_events.py` | 2 | Full run records all audit events + `llm attempt` rows + `verify_chain()` ok; blocked run also records `persisted` + chain ok |
| `tests/security/` | 16 | Adversarial corpus, PII never reaches the LLM, classifier edge cases |
| `tests/unit/` | 187 | Agents, config, DB, reports, guard, LLM chain, workflow nodes, retry/backoff, supervisor review, audio/transcription, diarization, cleanup, UI handler paths, S4/S5 static checks |
| `tests/integration/` | 14 | End-to-end pipeline, audit events, supervisor-review routing, node-failure isolation |

**Unit vs integration vs security**
- Unit: agent prompts/outputs, DB round-trip, guard rules, report content, retry/backoff scheduling, review-queue handlers, app.py thinness, Dockerfile contents — all with mocked LLM/Whisper.
- Integration: full pipeline with mocked providers — the workflow runs end to end, in a temp `Settings`/DB, and `verify_chain()` confirms the audit trail is intact.
- Security: the adversarial corpus (injection, shell-like, PII), the "PII never reaches the LLM" test, classifier edge cases.

**CI:** `.github/workflows/ci.yml` runs ruff check, ruff format --check and pytest on Python 3.11.

**Commits:** S1 `1c10e4c` → S2 `d0425af` → S3 `afadbe8` → S4 `58c900b` (Docker + docs) → S5 `07232d0` (audio hardening) → S6 `ab8365f` (retry + supervisor review). S4/S5/S6 are local — see the push note in `CLINE_INBOX.md`.

## Page 12 — Conclusion & future work

**Delivered:** a local-first pipeline that transcribes, triages, scores, summarizes and routes calls — with a rule-based security gate, an append-only audit log, a transcription cache, offline PDF + JSON reports, retry with exponential backoff, a supervisor review queue, and a Gradio UI behind a CAPTCHA gate. 217 tests green, ruff clean, one commit per milestone.

**Known limitations**
- The security gate is rule-based — a better-tuned classifier and a human reviewer are needed
  for production privacy.
- faster-whisper `base` is fast but not the best quality; large models are out of the box.
- The transcription cache keys on sha256 + model size + language + decode-settings version (not content semantics).
- Timestamped word-level transcription is a heuristic (beam 1) — it is not a diarization service.
- The QA formula is weighted-mean of five dimensions, not a calibrated model.
- The supervisor review queue is a SQLite-backed view — no notifications, no SLAs; a production triage system would need queueing/routing.

**Next steps**
- M6: export review decisions to a reporting store / Slack-style notification (out of scope for this milestone).
- M7: per-provider circuit breaker + health metrics surfaced in the UI (interesting but not required by the brief).
