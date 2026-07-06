# RPA Reconciliation Bot — resilient browser automation in Python

**A Playwright RPA framework and a working reconciliation bot: it logs into a web app, reads a records table, and cross-checks it against an expected ledger — with retries, exponential backoff, per-step timing, structured JSON logs, and a screenshot captured the instant a step fails. The whole thing runs headless in CI against a bundled target app, so there's no flaky external site and no login secrets.**

This is the "boring automation you can actually trust" that a business runs unattended. It's built as a reusable **framework** (the parts that make browser automation survive reality) plus a concrete **workflow** on top — the same separation you'd want before pointing it at a real internal system.

```
python-3.11+ · Playwright · pytest · stdlib http.server (bundled target app)
```

[![CI](https://github.com/minhazda/rpa-reconciliation-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/minhazda/rpa-reconciliation-bot/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/python-3.11+-blue) ![Playwright](https://img.shields.io/badge/Playwright-headless-2ea44f) ![Tests](https://img.shields.io/badge/tests-9%20passing-brightgreen)

---

## What it does (verified run)

The bot drives the bundled mini-ERP end to end and reconciles 5 system records against a 5-row ledger:

```json
{
  "system_records": 5,
  "ledger_records": 5,
  "matched": 3,
  "discrepancies": [
    { "id": "INV-1003", "type": "amount_mismatch",     "detail": "system 999.00 vs ledger 225.00" },
    { "id": "INV-1005", "type": "missing_in_expected",  "detail": "in system, not in ledger" },
    { "id": "INV-1006", "type": "missing_in_scraped",   "detail": "in ledger, not in system" }
  ],
  "clean": false
}
```

It catches all three planted discrepancies — a wrong amount, a record the system has but the ledger doesn't, and one the ledger has but the system dropped — and exits non-zero, so it doubles as a **CI gate**.

---

## Why this is built like production RPA, not a script

Most "RPA portfolios" are a linear Selenium script that works once on the author's machine. The difference here is the framework layer (`framework.py`), which every step goes through:

- **Retries with exponential backoff + jitter.** A slow post-login render or a not-yet-rendered table is retried, not treated as a failure. The backoff is a pure function with an injectable clock, so it's unit-tested deterministically (`delays == [1.0, 2.0, 4.0]`).
- **Screenshot on failure.** The moment any step throws, the framework captures `failure-<step>.png` before the exception propagates — the artifact you actually need to debug an unattended run. Proven by a test that logs in with bad credentials and asserts the PNG exists.
- **Structured JSON logs.** One event per line (`step_start`, `step_ok` with duration, `retry`, `step_error`, `screenshot`) — greppable, not print-soup.
- **Per-step timing** on every named step.
- **Deterministic + CI-runnable.** The target app is bundled (stdlib `http.server`, no framework) and started on an ephemeral port, so the real headless-browser e2e test runs in CI with zero external dependencies.

`workflow.py` (the reconciliation flow) is ~40 lines because all of that lives in the framework — which is the point. Point it at a different internal tool by writing a new workflow; the resilience comes for free.

---

## Architecture

```mermaid
flowchart LR
    CLI[cli.py] --> APP[target_app.py<br/>bundled mini-ERP<br/>stdlib http.server]
    CLI --> BOT[RpaBot framework<br/>retry · timing · JSON logs · screenshot-on-fail]
    BOT -->|Playwright| APP
    BOT --> WF[workflow.py<br/>login → read records]
    WF --> REC[reconcile.py<br/>vs data/expected.csv]
    REC --> OUT[artifacts/report.json<br/>+ run.jsonl + failure PNGs]
```

---

## Quickstart

```bash
git clone https://github.com/minhazda/rpa-reconciliation-bot.git
cd rpa-reconciliation-bot
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium                            # one-time browser download

PYTHONPATH=src python -m rpa_bot.cli                   # spin up mini-ERP + reconcile
PYTHONPATH=src python -m rpa_bot.cli --headed          # watch it drive the browser
```

Artifacts (JSON report, run log, any failure screenshots) land in `artifacts/`.

Point it at your own target instead of the bundled one:

```bash
PYTHONPATH=src python -m rpa_bot.cli --url http://localhost:8080
```

---

## Test

```bash
PYTHONPATH=src pytest          # 9 tests: framework logic + reconciliation + real headless e2e
```

The e2e tests skip automatically if Chromium isn't installed, so the logic suite stays green anywhere; CI installs the browser and runs the full set.

## Layout

```
src/rpa_bot/
  framework.py    RpaBot: retry/backoff, step timing, JSON logs, screenshot-on-failure
  workflow.py     the concrete login -> read-records flow
  target_app.py   bundled mini-ERP the bot drives (stdlib only)
  reconcile.py    compare scraped rows vs expected ledger -> discrepancies
  cli.py          run end to end; non-zero exit on discrepancies
data/expected.csv the ground-truth ledger
tests/            framework + reconcile (no browser) and real headless e2e
```

---

*Built by [MD Minhazur Rahman](https://github.com/minhazda). The target app is synthetic — no real system is scraped.*
