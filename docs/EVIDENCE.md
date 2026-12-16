# Evidence Checklist — Capstone Report & Repo Polish

> Replace this checklist with the actual evidence you present for each item.

## Documentation
- [ ] `README.md` — setup, run, test, architecture, configuration
- [ ] `docs/ARCHITECTURE.md` — layer diagram, workflow graph, security model
- [ ] `docs/REPORT.md` — 12-page report (yours)
- [ ] `docs/VIDEO_SCRIPT.md` — video script (~15 min)
- [ ] Public repo URL + README badge

## Code quality
- [ ] `ruff check` clean (no errors)
- [ ] `ruff format` applied
- [ ] `pre-commit` config in the repo
- [ ] Tests pass (`pytest` → all green)
- [ ] No secrets committed (`.env` gitignored — `.env.example` only)
- [ ] `.gitignore` covers Python/DB/outputs

## Security
- [ ] PII redaction before any LLM call
- [ ] Adversarial input blocked before any LLM call
- [ ] Security test corpus present
- [ ] Human-in-the-loop CAPTCHA gate

## Multi-LLM chain
- [ ] Groq → Gemini → OpenAI (or your configured chain)
- [ ] Fallback on failure recorded (`chain_attempts`)
- [ ] At least one primary + one fallback provider tested

## Reports & dashboard
- [ ] Single-call PDF report
- [ ] Batch portfolio PDF
- [ ] Quality dashboard (aggregate stats)
- [ ] Escalation queue view

## Demo video (15 min)
- [ ] Show live pipeline run
- [ ] Show PDF report
- [ ] Show security block
- [ ] Show pytest output
- [ ] Show repo

## Evidence links
- Repo: <insert URL>
- Demo video: <insert link>
- Sample PDF report: <insert link>
