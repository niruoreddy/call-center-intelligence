# Evidence Checklist — Call Center Intelligence

Every checklist item below carries its evidence.

## Rubric coverage

One row per rubric criterion, weights from the reviewer's scorecard. Every file path and test name below was checked with `ls` and `grep` before this table was written.

| Criterion | Weight | What was required | Satisfied by | Proves with |
|---|---|---|---|---|
| Pipeline architecture and orchestration | 20% | supervisor-review route for critical compliance flags; retry with exponential backoff | `src/workflow/escalation.py` (supervisor_review node, review route), `src/workflow/graph.py` (wiring), `src/services/llm.py` (`_retry_policy`), `src/utils/config.py` (`LLM_MAX_ATTEMPTS`, `LLM_BACKOFF_BASE`), `src/services/db.py` (`pending_review_calls`, `update_review`), `src/ui/tabs/review_queue.py`, `src/ui/handlers/review_queue.py` | `tests/integration/test_supervisor_review.py` — `test_review_route_branches_unit`, `test_persist_route_on_clean_call`, `test_review_route_on_critical_compliance_flag`, `test_review_route_on_compliance_below_40`, `test_node_failure_still_persists_the_call`, `test_graph_is_cached`, `test_review_decision_recorded_by_handler`, `test_review_override_decision_recorded_by_handler`, `test_pending_review_appears_in_queue_listing`; `tests/unit/test_retry_backoff.py` — `test_transient_error_is_retried_with_exponential_backoff`, `test_no_retry_on_auth_errors`, `test_falls_back_to_next_provider_after_exhausted_retries`, `test_success_after_transient_failure_is_recorded`, `test_settings_drive_attempts_and_backoff`; `tests/unit/test_workflow_nodes.py` — `test_route_after_transcribe_agents`, `test_intake_valid_benign_audio_proceeds`, `test_intake_invalid_audio_blocks` |
| Audio processing and transcription | 15% | CPU int8 → CUDA auto-detect; beam 5 → 1; `condition_on_previous_text=False`; word timestamps; SHA-256 transcription cache; Agent/Customer diarization; BLANK_AUDIO cleanup | `src/utils/audio.py`, `src/agents/transcription.py`, `src/utils/transcript_clean.py`, `src/utils/diarize.py`, `src/services/db.py` (`get_cached_transcription`, `put_cached_transcription`, `increment_cache_hits`), `src/workflow/transcribe.py` (cache wiring) | `tests/unit/test_s5_audio.py` — `test_transcribe_passes_decode_settings`, `test_words_keep_start_end_word_probability`, `test_resolve_device_auto_without_cuda`, `test_resolve_device_auto_with_cuda`, `test_resolve_device_explicit`, `test_cuda_load_failure_falls_back_to_cpu`, `test_cache_key_contains_version`, `test_cache_hit_skips_model_load`, `test_cache_stores_only_redacted_text`, `test_no_speech_result_is_persisted`, `test_clean_transcript_removes_tags_and_empty`, `test_clean_transcript_collapses_repeat_loops`, `test_clean_transcript_collapses_whitespace`, `test_clean_transcript_returns_empty_when_nothing_speech_like_remains`, `test_clean_transcript_handles_object_segments`, `test_label_speakers_two_dialogues`, `test_label_speakers_alternates_after_last_cue_turn`, `test_label_speakers_no_cues_starts_with_customer`; `tests/unit/test_audio.py` — `test_supported_extensions_set`, `test_validate_missing_file_raises`, `test_validate_unsupported_extension_raises`, `test_probe_wav_returns_audio_info`, `test_validate_ok_for_valid_wav`, `test_validate_rejects_oversize`, `test_transcribe_audio_with_mocked_whisper`, `test_probe_audio_uses_ffprobe_when_available`, `test_probe_audio_survives_ffprobe_failure`, `test_probe_audio_survives_mutagen_failure` |
| Security layer | 15% | redacted text only reaches the LLM; append-only `audit_log` (no edits/deletes) | `src/security/guard.py`, `src/security/classifier.py`, `src/services/llm.py` (re-redact before the provider call), `src/services/audit.py`, `src/workflow/intake.py` + `src/workflow/transcribe.py` (guard at intake + transcript), `src/services/db.py` (redacted storage) | `tests/security/test_guard_attack_corpus.py` — `test_adversarial_corpus_all_flagged_high`, `test_adversarial_corpus_gate_blocks`, `test_benign_corpus_not_blocked`, `test_pii_corpus_redacted_not_high`, `test_pii_corpus_gate_lowers_severity_not_high`, `test_benign_text_is_not_redacted_or_rewritten`, `test_mixed_benign_but_with_pii`; `tests/security/test_classifier_edge.py` — `test_classifier_adversarial_priority_over_pii`, `test_classifier_empty_string_is_safe`, `test_classifier_whitespace_safe`, `test_classifier_pii_only_label_is_pii`, `test_assess_input_returns_dataclass_with_to_dict`, `test_benign_question_not_flagged_high`; `tests/security/test_pii_never_reaches_llm.py` — `test_full_pipeline_pii_never_reaches_any_agent` (no agent receives the raw transcript — fake LLM records every prompt, all five agents called once, no raw PII anywhere), `test_run_chain_redacts_outgoing_message`, `test_llm_output_echoing_pii_is_redacted_before_storage`; `tests/unit/test_audit.py` — `test_orm_update_raises`, `test_orm_delete_raises`, `test_raw_sql_update_and_delete_blocked`, `test_hash_chain_verifies_for_normal_rows`, `test_hash_chain_detects_tampered_row`, `test_audit_detail_is_redacted` |
| LLM integration and prompt engineering | 20% | QA: five weighted dimensions, `overall_score` recomputed in code from `DIMENSION_WEIGHTS`, LLM total discarded, summary passed to QA; multi-provider chain with fallback | `src/agents/quality.py`, `src/agents/dimensions.py` (`DIMENSION_WEIGHTS`, `compute_overall`, `clamp_score`), `src/agents/models.py`, `src/services/llm.py` (`run_chain`, `run_json`), `src/agents/intent.py`, `src/agents/sentiment.py`, `src/agents/summarize.py`, `src/agents/escalate.py` | `tests/unit/test_quality_dimensions.py` — `test_weights_sum_to_one`, `test_compute_overall_fixed_set`, `test_clamping`, `test_llm_overall_score_is_ignored`, `test_missing_dimension_reask_then_neutral`, `test_reask_recovers`, `test_timestamps_appear_in_prompt`, `test_summary_appears_in_qa_prompt`, `test_format_timed_transcript`, `test_dimension_timestamps_extraction`, `test_qa_dimensions_persist`, `test_escalation_reacts_to_low_overall`, `test_compute_overall_neutral_for_missing_or_invalid`; `tests/unit/test_llm_chain.py` — `test_chain_primary_succeeds`, `test_chain_falls_back_through_chain`, `test_chain_all_fail_raises`, `test_chain_records_failed_attempts`, `test_run_json_uses_chain_and_parses`, `test_chain_primary_param_overrides_settings`; `tests/unit/test_retry_backoff.py` — `test_transient_error_is_retried_with_exponential_backoff`, `test_no_retry_on_auth_errors`, `test_falls_back_to_next_provider_after_exhausted_retries`, `test_success_after_transient_failure_is_recorded`, `test_settings_drive_attempts_and_backoff` |
| Report generation and persistence | 10% | `audit_log` + `transcription_cache` tables; JSON report export; SQLite persistence; PDF reports | `src/services/db.py`, `src/services/reports.py`, `src/database/models.py`, `src/services/audit.py` | `tests/unit/test_db.py` — `test_init_db_creates_tables`, `test_save_and_get_call`, `test_list_calls_orders_recent_first`, `test_aggregate_stats_empty`, `test_aggregate_stats_with_calls`, `test_get_call_missing_returns_none`, `test_parse_dt_handles_edges`, `test_redact_qa_strips_pii_and_keeps_structure`, `test_redact_segment_handles_non_dict`, `test_update_review_missing_call_returns_none`, `test_pending_review_calls_empty`, `test_pending_review_lists_only_pending`, `test_increment_cache_hits_missing_key_returns_zero`; `tests/unit/test_reports.py` — `test_fmt_dt`, `test_chunk`, `test_generate_report_creates_pdf`, `test_generate_batch_report_creates_pdf`, `test_generate_report_with_qa_dims_flags_and_incomplete`, `test_fmt_dt_handles_unparseable_string`; `tests/unit/test_audit.py` — `test_record_appends_rows`, `test_ensure_schema_upgrades_old_db`, `test_export_call_json_has_schema_and_audit`, `test_export_batch_json_includes_calls`; `tests/integration/test_audit_events.py` — `test_full_run_writes_audit_events`, `test_full_run_blocked_call_records_blocked`; `tests/integration/test_full_pipeline.py` — `test_full_pipeline_processed`, `test_pipeline_blocks_adversarial_transcript`, `test_pipeline_missing_audio_blocks` |
| Testing | 10% | every new feature gets offline tests; the suite stays offline (fake Whisper + fake LLM, monkeypatched); no existing test weakened or deleted | `tests/conftest.py` (shared fixtures), `tests/unit/` (187 tests), `tests/integration/` (14), `tests/security/` (16) | `tests/integration/test_full_pipeline.py` — `test_full_pipeline_processed`, `test_pipeline_blocks_adversarial_transcript`, `test_pipeline_missing_audio_blocks`; `tests/integration/test_supervisor_review.py` — `test_graph_is_cached`, `test_pending_review_appears_in_queue_listing`; `tests/unit/test_handlers_misc.py` — `test_build_app_renders_headless`, `test_handle_analyze_success_path`; `tests/security/test_pii_never_reaches_llm.py` — `test_full_pipeline_pii_never_reaches_any_agent`; ruff + full pytest run in CI (`.github/workflows/ci.yml`) |
| Code quality and deployment | 10% | `Dockerfile` (python:3.11-slim + ffmpeg); thin `app.py` entrypoint; REPORT/EVIDENCE filled; ruff clean; CI | `Dockerfile`, `src/ui/app.py`, `docs/REPORT.md`, `docs/EVIDENCE.md`, `docs/VIDEO_SCRIPT.md`, `README.md`, `.github/workflows/ci.yml`, `.pre-commit-config.yaml` | `tests/unit/test_s4_artifacts.py` — `test_dockerfile_contents`, `test_app_py_is_thin`, `test_docs_have_no_placeholders`; `tests/unit/test_handlers_misc.py` — `test_build_app_renders_headless`; `ruff check src tests`, `ruff format --check src tests` and full `pytest` (numbers below) |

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
  — `ruff format --check src tests` → `79 files already formatted`.
- [x] `pre-commit` config in the repo
  — `.pre-commit-config.yaml` (ruff + ruff-format + trailing-whitespace/end-of-file-fixer/check-yaml/check-added-large-files).
- [x] Tests pass (`pytest` → all green)
  — `pytest` → `217 passed` (187 unit + 16 security + 14 integration) on this commit; `coverage` 94% on `src/` (TOTAL 2090 statements, 118 missed), all logic modules ≥85%, Gradio shell headless-rendered (`src/ui/app.py` 88%, tabs 85–100%).
- [x] No placeholders left (repo-wide grep empty)
  — a repo-wide search for the placeholder token returns no matches; the `tests/unit/test_s4_artifacts.py` doc check enforces the same for the docs/ tree.
- [x] No secrets committed (`.env` gitignored — `.env.example` only)
  — `.env` is gitignored (`.gitignore`); `.env.example` is the only env file committed.
- [x] `.gitignore` covers Python/DB/outputs
  — `.gitignore` covers `.venv/`, `__pycache__/`, `*.db`/`*.sqlite3`, `data/db/`, `data/outputs/`, `.env`, `.pytest_cache/`, `.model_cache/`, etc.

## Security
- [x] PII redaction before any LLM call
  — `src/security/guard.py` redacts in `gate_input()` (label `pii`); `run_chain()` re-redacts every message immediately before the provider call (`src/services/llm.py`); `tests/security/test_pii_never_reaches_llm.py` proves raw PII never reaches the LLM.
- [x] Adversarial input blocked before any LLM call
  — `src/workflow/intake.py` records `blocked` and stops before the triage chain in `persist_blocked_node`; `src/security/guard.py` + `tests/security/test_guard_attack_corpus.py` (7 tests).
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
- [x] Retry with exponential backoff on transient errors
  — `src/services/llm.py` → `_retry_policy()` (exponential backoff + jitter, capped at 8s, up to `LLM_MAX_ATTEMPTS`, transient errors only); `tests/unit/test_retry_backoff.py` (5 tests). Auth/key errors are not retried — they fall straight back to the next provider.
- [x] Node-failure isolation — a crashing node never aborts the call
  — `src/workflow/guarded.py` `node_guarded` decorator: node exception → neutral default + `node failed` audit event → chain continues; the call is persisted with the error recorded. `tests/integration/test_supervisor_review.py::test_node_failure_still_persists_the_call`.

## Transcription (S5)
- [x] Device auto-detect + CUDA-failure fallback
  — `src/utils/audio.py` → `resolve_device()` (auto → CUDA `float16` when ctranslate2 reports a GPU, else CPU `int8`); `test_cuda_load_failure_falls_back_to_cpu`.
- [x] Audio cache skipping model construction on hit
  — `transcription_cache` keyed by `sha256|model_size|language|decode-settings version`; `test_cache_hit_skips_model_load` proves the model class is never constructed on a hit.
- [x] Speaker labelling (heuristic, not acoustic diarization)
  — `src/utils/diarize.py` `label_speakers()`; documented as a heuristic in the REPORT/ARCHITECTURE docs; `test_label_speakers_two_dialogues` + `test_label_speakers_alternates_after_last_cue_turn`.

## Reports & dashboard
- [x] Single-call PDF report
  — `src/services/reports.py` → `generate_report()` (reportlab, offline); `tests/unit/test_reports.py` (6 tests).
- [x] Batch portfolio PDF
  — `generate_batch_report()`; same file, `tests/unit/test_reports.py`.
- [x] Quality dashboard (aggregate stats)
  — Quality tab (`src/ui/tabs/quality.py`) — `aggregate_stats()` in `src/services/db.py` (total calls, avg quality, avg sentiment, escalations, blocked).
- [x] Review queue view — approve/override flow
  — Review queue tab (`src/ui/tabs/review_queue.py`) — call dropdown + reviewer textbox + Approve / Override / Refresh buttons; `handle_approve()` / `handle_override()` in `src/ui/handlers/review_queue.py` record the decision (`reviewer`, `decision`, `review_status`, `reviewed_at`), audit `supervisor review decided`, and move the call to `processed`. `handle_review_queue()` lists pending calls oldest-first.
- [x] Pending-review persistence (S6)
  — Workflow routes review-worthy calls (critical flag / compliance < 40 / critical priority) to `status=pending_review` with a `review_reason`; `pending_review_calls()` + `update_review()` in `src/services/db.py`. `tests/integration/test_supervisor_review.py` (9 tests).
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
