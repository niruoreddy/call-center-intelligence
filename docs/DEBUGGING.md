# Where to look when something goes wrong

The code is split so that each problem has one obvious home. Start from the symptom.

## Module map

```
src/workflow/        one call, start to finish — one file per pipeline stage
  intake.py            validate audio, security guard, stop blocked calls
  transcribe.py        Whisper, transcription cache, cleaning, speaker labels, no-speech
  analysis.py          intent, sentiment, summary, quality score
  escalation.py        escalate or not, supervisor-review hold (incl. sensitive-data hold), opens the ticket
  finish.py            save the call (or record a failed / no-speech one)
  graph.py             which node runs after which (the arrows)
  runner.py            run_pipeline (all at once), run_pipeline_stream (node by node, for the UI)
  guarded.py           makes every node fail soft: error -> neutral default, call continues
  state.py             the state dict passed between nodes
  redaction.py         PII redaction helpers
  llm_trace.py         LLM-chain result -> state fields / audit records
src/agents/          the individual LLM agents and the code-scored quality check
src/security/        PII rules + redaction, sensitive-data categories, prompt-injection / abuse scanner, classifier
src/services/        llm.py (provider chain + retry), db.py, tickets.py (supervisor tickets), audit.py, reports.py, captcha.py, samples.py
src/ui/
  app.py               entry point (logging + launch)         shell.py   builds the page
  tabs/<tab>.py        layout of one tab                      handlers/<tab>.py   callbacks of one tab
  modes.py             what Operator vs Debug mode shows      handlers/debug_checks.py   expected vs actual
  flow/                layout.py (data) · tracker.py (state) · render.py (flowchart) · progress.py (stage chips) · trace.py (step trace)
  scoring.py           colour and call-health thresholds      components.py   small HTML pieces
  render.py            result views for one call              style.py        theme + CSS
```

Rules of thumb: a **tab** file only lays things out, a **handler** file only reacts, **scoring.py** only decides, **components.py** only draws.

## Symptom → file

| Symptom | Look at |
|---|---|
| A call was blocked and you think it should not be | `src/security/guard.py` `INJECTION_PATTERNS` — the audit log and the call's guard reasons say `injection pattern #N`, which is the N-th entry (counting from 0); then `workflow/intake.py` |
| An attack was not blocked | add a rule at the **end** of `INJECTION_PATTERNS` (never in the middle: audit records refer to rules by number) and a case to `tests/security/test_guard_exfiltration_and_spoken_injection.py`, with an ordinary-speech case next to it; real Whisper writes symbols as words, so test the spoken form |
| PII shows up somewhere it should not | `workflow/redaction.py`, `security/guard.py` (`PII_PATTERNS` — one line per rule), `services/llm.py` (re-redacts before the provider call) |
| "What was masked" panel is empty or wrong | `security/guard.py` (`masked_counts` counts the placeholders in the masked text), `workflow/transcribe.py` (`guard_masked` / `guard_sensitive` in the state update), `ui/render.py` (`masking`) |
| A value is masked in the transcript but still readable in a segment row, the cache or a prompt | `workflow/redaction.py` (`redact_in_context` — each turn is masked with the turns before it); segments go through it in `redact_segments` |
| A value was not masked / something ordinary was masked | `security/guard.py` `PII_PATTERNS`; try it: `python -c "import sys; sys.path.insert(0,'src'); from security.guard import redact_pii; print(redact_pii('your text').text)"`; add a case to `tests/unit/test_guard_wide_rules.py` |
| A call was (not) held for sensitive data | `security/guard.py` (`sensitive_categories`, `SENSITIVE_TOPICS`), `utils/config.py` (`PII_REVIEW_CATEGORIES`), `workflow/escalation.py` (`held_categories`) |
| A held call has no ticket / the ticket looks wrong | `services/tickets.py` (`open_ticket`, `build_brief`, `priority_for`); calls held before tickets existed get one in `ensure_tickets` when the tab opens |
| Approve / Override did not close the ticket | `ui/handlers/review_queue.py` (`_apply_decision` calls `tickets.resolve`) |
| Transcript empty or wrong | `workflow/transcribe.py`, `agents/transcription.py`, `utils/transcript_clean.py`, `utils/diarize.py` |
| Same file gives an old result | the transcription cache: `services/db.py` (`get_cached_transcription`); key includes the model and decode settings |
| A step shows a neutral default (intent "other", sentiment 0) | an LLM error was caught by `workflow/guarded.py`; the message is in the call's `llm_error` and `notes` |
| "All providers failed" | `services/llm.py` (chain order, retry/backoff); check the API keys in `.env` and the Reports tab |
| Quality score looks off | `agents/quality.py` (dimensions are scored by the model, the total is computed in code) |
| Call escalated / not escalated unexpectedly | `agents/escalate.py` (rules + safety net), then `workflow/escalation.py` (review hold) |
| Colours / call-health buckets | `ui/scoring.py` — one place for every threshold |
| A tab looks wrong | `ui/tabs/<tab>.py` (layout) or `ui/handlers/<tab>.py` (what it shows); the Tickets tab is `tabs/review_queue.py` + `handlers/review_queue.py` |
| Flowchart node stuck / wrong | `ui/flow/tracker.py` (state machine), `ui/flow/layout.py` (nodes + arrows) |
| Something is missing in a mode | `ui/modes.py` (rules), `ui/shell.py` (wiring), and the tab's `build()` return value |
| Sample library empty | `services/samples.py`; check `samples/manifest.json` and `SAMPLES_DIR` |

## Seeing what happened

Switch the sidebar's **Mode** to **Debug** first. It adds, on top of everything Operator mode has:

- **Live flowchart** on the Analyze and Architecture tabs: lights up node by node, with timings, each node's result, and a line when a node fell back to a default.
- **Steps** tab on the result: one block per stage with every field it returned.
- **Expected** tab: for a demo sample, its typical outcome next to what just happened (a difference is a prompt to look, not necessarily a bug).
- **State** tab: the full state at the end of the run.

The settings object (API keys) is never shown; key-like fields are masked.

- **Logs:** set `LOG_LEVEL=DEBUG` in `.env` (or `docker compose logs -f app`). The app logs when an analysis starts, and the full traceback when one fails.
- **Per call:** every call row stores `status`, `llm_error`, `notes` (one line per node that failed), `chain_used` and `chain_attempts` (which provider answered, which failed and why).
- **Audit trail:** `services/audit.py` writes an append-only, hash-chained `audit_log` (guard decisions, blocks, cache hits, node failures, reviewer decisions). `verify_chain()` proves it has not been edited.

## Reproducing a problem without the UI

```python
import sys

sys.path.insert(0, "src")
from workflow import run_pipeline, run_pipeline_stream

# the whole call (needs a provider key in .env, and the Whisper model)
state = run_pipeline("samples/audio/s009.mp3")

# node by node — print what each stage returns
for node, update, state in run_pipeline_stream("samples/audio/s009.mp3"):
    print(node, update)
```

To run just one stage, call its node function with a hand-made state (the LLM stages need a provider key in `.env`):

```python
from workflow.analysis import intent_node

intent_node({"transcript": "I was charged twice"})  # -> {"intent": "billing", "intent_confidence": ..., ...}
```

## Tests

`pytest -q` runs everything offline (fake Whisper, fake LLM). Useful slices:

```bash
pytest tests/unit/test_workflow_nodes.py     # routing + intake
pytest tests/unit/test_pipeline_stream.py    # node-by-node runner
pytest tests/security                        # guard, classifier, "PII never reaches the LLM"
pytest tests/integration                     # full pipeline with mocked providers
```

A new stage means: add a node in its module under `src/workflow/`, register it in `graph.py`, add its box to `ui/flow/layout.py`, and add a test.
