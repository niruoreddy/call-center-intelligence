# 15-Minute Video Script — Call Center Intelligence System

**Runtime:** ~15 min · **Recording:** screen + voiceover — **no sharing of keys or
the repo URL (off-camera)**.

## Suggested 5-segment arc

### 0:00–1:30 — Problem & value proposition
- What call-center QA looks like today (manual, slow, subjective).
- What the system does: transcribe → classify → score → summarize → escalate → report.
- The 3 problems it solves: regulation/accountability, agent coaching, triage.

### 1:30–4:00 — Architecture walk-through
- Show the `src/workflow/` package and its graph (`graph.py`).
- Show the intake gate (validate + guard) and transcript-time guard.
- Show the multi-LLM chain with fallback (Groq → Gemini → OpenAI).
- Show SQLite persistence + report generation.

### 4:00–7:30 — Live demo
1. Upload a sample WAV (a real-ish call you recorded or a synthetic one).
2. Verify CAPTCHA.
3. Click "Run analysis".
4. Show the result panel: intent, sentiment, quality, summary, escalation.
5. Show the PDF report that downloads.
6. Show the history tab + the Review queue tab (approve/override a pending call).

### 7:30–11:00 — Security & guardrails
- Show a benign call → processed.
- Show a PII-bearing call → redacted, not blocked.
- Show an adversarial input → blocked before LLM, no API call made.
- Show the attack corpus test (`pytest tests/security`).

### 11:00–14:00 — Tests & evidence
- `pytest` run output (217 passing).
- Show the ruff/pre-commit/type-checking output.
- Briefly describe CI (what you'd wire in).

### 14:00–15:00 — Known limitations & future work
- PII redaction is rules-based; production needs DLP.
- Whisper is CPU-only by default; GPU optional.
- Future: voice-clone/graded coaching dashboard, real-time streaming, SOC 2 audit logging.

## Evidence checklist (record this live)
- [ ] Live transcript of the pipeline run
- [ ] PDF report on screen
- [ ] Security block demonstration
- [ ] pytest summary on screen
- [ ] Git log / repo URL
