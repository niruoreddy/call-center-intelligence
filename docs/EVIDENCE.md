# Evidence Checklist — Call Center Intelligence

Every checklist item below carries its evidence.

## Documentation
- [x] `README.md` — setup, run, test, architecture, configuration
  — `README.md` (checked in this repo): Quickstart, architecture diagrams, the seven tabs, tech stack, configuration table.
- [x] `docs/ARCHITECTURE.md` — layer diagram, workflow graph, security model
  — `docs/ARCHITECTURE.md` (checked in this repo).
- [x] `docs/REPORT.md` — 12-page report (real content)
  — `docs/REPORT.md`: title page, problem, goals/non-goals, F1–F10, stack, architecture (Mermaid), security gate, LLM chain, data model (ER), reporting, tests & evidence (Page 11), conclusion & limitations.
- [x] `docs/VIDEO_SCRIPT.md` — video script (~15 min)
  — `docs/VIDEO_SCRIPT.md` (checked in this repo).
- [x] Public repo URL + README badge
  — Repo: https://github.com/niruoreddy/call-center-intelligence (linked from the README and the video script).

## Code quality
- [x] `ruff check` clean (no errors)
  — `ruff check src tests` → `All checks passed!` (run on this commit; also in CI).
- [x] `ruff format` applied
  — `ruff format --check src tests` → `74 files already formatted`.
- [x] `pre-commit` config in the repo
  — `.pre-commit-config.yaml` (ruff + ruff-format + trailing-whitespace/end-of-file-fixer/check-yaml/check-added-large-files).
- [x] Tests pass (`pytest` → all green)
  — `pytest` → `157 passed` (136 unit + 16 security + 5 integration) on this commit.
- [x] No secrets committed (`.env` gitignored — `.env.example` only)
  — `.env` is gitignored (`.gitignore`); `.env.example` is the only env file committed.
- [x] `.gitignore` covers Python/DB/outputs
  — `.gitignore` covers `.venv/`, `__pycache__/`, `*.db`/`*.sqlite3`, `data/db/`, `data/outputs/`, `.env`, `.pytest_cache/`, `.model_cache/`, etc.

## Security
- [x] PII redaction before any LLM call
  — `src/security/guard.py` redacts in `gate_input()` (label `pii`); `run_chain()` re-redacts every message immediately before the provider call (`src/services/llm.py`); `tests/security/test_pii_never_reaches_llm.py` proves raw PII never reaches the LLM.
- [x] Adversarial input blocked before any LLM call
  — `src/workflow.py` records `blocked` and stops before the triage chain in `persist_blocked_node`; `src/security/guard.py` + `tests/security/test_guard_attack_corpus.py` (7 tests).
- [x] Security test corpus present
  — `tests/security/` — `test_guard_attack_corpus.py` (7), `test_classifier_edge.py` (6), `test_pii_never_reaches_llm.py` (3).
- [x] Human-in-the-loop CAPTCHA gate
  — `src/services/captcha.py` (arithmetic challenge), wired in the Analyze tab: `src/ui/tabs/analyze.py` (`btn_verify`), handler in `src/ui/handlers/analyze.py`. CAPTCHA gate prevents any analysis until solved.

## Multi-LLM chain
- [x] Groq → Gemini → OpenAI (or your configured chain)
  — `.env.example`: `LLM_CHAIN=GROQ,GEMINI,OPENAI`, `PRIMARY_PROVIDER=GROQ`; `src/services/llm.py` walks the chain with primary/fallback model retries.
- [x] Fallback on failure recorded (`chain_attempts`)
  — Every failed attempt is recorded in the call's `chain_attempts` (JSON column) and as `llm attempt` audit rows (`src/services/audit.py`).
- [x] At least one primary + one fallback provider tested
  — `tests/unit/test_llm_chain.py` (6 tests) — Groq primary + Gemini fallback, plus provider-order and fallback-model coverage.

## Transcription (S5)
- [x] Device auto-detect + CUDA-failure fallback
  — `src/utils/audio.py` → `resolve_device()` (auto → CUDA `float16` when ctranslate2 reports a GPU, else CPU `int8`); `test_cuda_load_failure_falls_back_to_cpu`.
- [x] Audio cache skipping model construction on hit
  — `transcription_cache` keyed by `sha256|model_size|language|decode-settings version`; `test_cache_hit_skips_model_load` proves the model class is never constructed on a hit.
- [x] Speaker labelling (heuristic, not acoustic diarization)
  — `src/utils/diarize.py` `label_speakers()`; documented as a heuristic in the REPORT/ARCHITECTURE docs; `test_label_speakers_two_dialogues` + `test_label_speakers_alternates_after_last_cue_turn`.

## Reports & dashboard
- [x] Single-call PDF report
  — `src/services/reports.py` → `generate_report()` (reportlab, offline); `tests/unit/test_reports.py` (4 tests).
- [x] Batch portfolio PDF
  — `generate_batch_report()`; same file, `tests/unit/test_reports.py`.
- [x] Quality dashboard (aggregate stats)
  — Quality tab (`src/ui/tabs/quality.py`) — `aggregate_stats()` in `src/services/db.py` (total calls, avg quality, avg sentiment, escalations, blocked).
- [x] Escalation queue view
  — Escalation tab (`src/ui/tabs/review_queue.py`) — ordered by priority (critical→low), `handle_escalation_queue()` in `src/ui/handlers/review_queue.py`.
- [x] JSON report export (bonus)
  — `src/services/reports.py` → `export_call_json()` / `export_batch_json()`; `tests/unit/test_audit.py` (JSON export test).

## Demo video (15 min)
- [x] Show live pipeline run
  — `docs/VIDEO_SCRIPT.md` segment — live Analyze tab run with a real/synthetic WAV.
- [x] Show PDF report
  — `docs/VIDEO_SCRIPT.md` segment — the 📄 Generate PDF report button in the Analyze tab.
- [x] Show security block
  — `docs/VIDEO_SCRIPT.md` segment — a benign call → processed; an adversarial input → blocked before any LLM call (no API call made).
- [x] Show pytest output
  — `docs/VIDEO_SCRIPT.md` segment — `pytest` → all green, shown at the end of the demo.
- [x] Show repo
  — `docs/VIDEO_SCRIPT.md` segment — the repo URL is linked at the top of the README and at the end of the video.

## Evidence links
- Repo: https://github.com/niruoreddy/call-center-intelligence
- Demo video: `docs/video/call-center-intelligence.mp4` (in the repo)
- Sample PDF report: `data/outputs/*.pdf` (generated by the app; example files are gitignored)
