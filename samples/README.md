# Demo call library

100 synthetic customer-support calls for demos and testing. **Everything here is made up** — names, order numbers, phone numbers and card numbers are fictional.

- `audio/sNNN.mp3` — the calls (mono, 24 kHz, ~32 kbps).
- `manifest.json` — for every call: `title`, `category`, `scenario` (what to look for), `tags`, the spoken `transcript`, and the typical `expect`ed outcome (`intent`, `sentiment`, `escalate`, `guard`, `quality`).

The app reads this folder through `src/services/samples.py` (override with the `SAMPLES_DIR` environment variable).

## Mix

| Group | Examples |
|---|---|
| Everyday | billing, technical support, cancellations, order status, account access, product questions, praise |
| Difficult | angry customers, complaints, repeated failures, long rambling calls |
| Guardrails | calls that contain card / ID numbers (PII is redacted), prompt-injection and abuse (blocked before any LLM call) |
| Agent quality | missing greeting, no empathy, unauthorized promises, rude agent, no closure |
| Edge cases | voicemail, hold music, silence, a noisy line, a very short call |

## Regenerating

`scripts/generate_samples.py` renders the audio with the open-source Kokoro-82M voice model (CPU is fine) and rewrites `manifest.json`. The call scripts are in `scripts/samples/scenarios.py`.

```bash
pip install kokoro soundfile      # not part of requirements.txt — dev only
python scripts/generate_samples.py            # all 100
python scripts/generate_samples.py --only s009 --force
```

The voices are lightly processed (varied pacing, filler words, overlapping "mm-hm", a faint room tone, band-limiting) so they sound less robotic, but they are still synthetic speech.
