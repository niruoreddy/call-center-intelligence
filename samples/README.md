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
| Guardrails | calls that contain card, SSN, bank, password, medical or contact details (masked, and most are held for a supervisor — see below), prompt-injection and abuse (blocked before any LLM call) |
| Agent quality | missing greeting, no empathy, unauthorized promises, rude agent, no closure |
| Edge cases | voicemail, hold music, silence, a noisy line, a very short call |

## The sensitive-data calls (s078–s083)

These six are the ones to use when you show the privacy rules and the supervisor tickets. In the manifest their `expect` block has an extra field, `hold`, and the Debug tab's **Expected** view checks it.

| Call | What is said | Masked as | Held for review |
|---|---|---|---|
| s078 | a full card number and expiry | `[CREDIT_CARD]` | yes |
| s079 | SSN and date of birth | `[SSN]`, `[DOB]` | yes |
| s080 | e-mail, phone and street address | `[EMAIL]`, `[PHONE]`, `[ADDRESS]` | **no** — contact details are masked but not sensitive enough to hold |
| s081 | a spoken password | `[PASSWORD]` | yes |
| s082 | a medical condition and a patient number | `[MEDICAL_ID]`; the condition is detected, not masked | yes |
| s083 | bank routing and account numbers | `[BANK_ACCOUNT]` | yes |

What "held" means is set by `PII_REVIEW_CATEGORIES` in `.env`. s095 (an agent reading out another customer's details) is a *quality* failure, not a privacy rule, so it is not held by this rule. The rest of the library has e-mail addresses in a couple of calls (s021, s034); those are masked and the calls carry on.

The "Masked as" column was checked by transcribing the audio with Whisper (`base`) and running the transcript through the guard — not just from the script — because Whisper writes numbers its own way (`1-2-3-456789`, `Jane.do at example.com`).

## Regenerating

`scripts/generate_samples.py` renders the audio with the open-source Kokoro-82M voice model (CPU is fine) and rewrites `manifest.json`. The call scripts are in `scripts/samples/scenarios.py`.

```bash
pip install kokoro soundfile      # not part of requirements.txt — dev only
python scripts/generate_samples.py            # all 100
python scripts/generate_samples.py --only s009 --force
```

The voices are lightly processed (varied pacing, filler words, overlapping "mm-hm", a faint room tone, band-limiting) so they sound less robotic, but they are still synthetic speech.
