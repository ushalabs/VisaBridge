# Progress Log

| Date (UTC) | Phase | Commit | Summary | Verified with |
|---|---|---|---|---|
| 2026-12-11 | 0 | (this commit) | Discovery, plan, ADRs, threat model, policy registry | Docs only; tool inventory in IMPLEMENTATION_PLAN.md |

## Next tasks
- Phase 1: API scaffold, migrations, auth/MFA, cases, family, Compose, web shell.

## Phase 1 — Foundation (2026-12-11)

Implemented M01–M03, durable job queue, email outbox + Mailpit, audit hash chain, country adapter contract, Next.js
web shell, Docker images and Compose stack.

| Check | Command | Result |
|---|---|---|
| API tests (real Postgres 16, real Alembic migration) | `pytest` | PASS — 44 passed |
| API lint | `ruff check app tests` | PASS |
| Web unit tests | `npm test` (Vitest) | PASS — 5 passed |
| Web typecheck/lint | `tsc --noEmit`, `eslint .` | PASS (2 warnings: `window.location` full-page navigations, intentional) |
| Compose | `docker compose config`, `build`, `up -d` | PASS — db/api/web healthy; migrate exited 0; worker/scheduler running |
| Mail capture | Worker delivered to Mailpit via SMTP | PASS — messages visible in Mailpit |
| Synthetic seed | `python -m app.cli seed-demo` (guarded) | PASS |
| Persistence | `docker compose restart db api` then row counts | PASS — data retained |
| E2E (Playwright, Chromium, desktop + Pixel 7) | `npx playwright test` | PASS — 3 passed |

## Phase 2 — Financial core (2026-12-11)

M04 deterministic engine (Decimal-only, step trace, immutable assessments, supersession), M05 private document
store + sandboxed PDF text extraction + correction flow + three-year descriptive view, M06 form catalogue and I-864
preparation worksheet. Rules re-verified against uscis.gov/i-864p (2026 table) and the I-864 instructions (edition
08/24/26) on 2026-12-11; transcribed into `policies/us/*.json` and imported as versioned `rule_versions`.

| Check | Result |
|---|---|
| API tests (real Postgres) | PASS — 106 passed; total backend coverage 84% (line+branch) |
| Engine branch coverage (`app/finance/engine.py`) | 92% |
| Hand-calculated regression + Hypothesis property tests | PASS (46) |
| Sponsor privacy (owner/derivative cannot see sponsor evidence; shared summary only) | PASS |
| Migration 0002 up/down/up, and upgrade of a populated local DB | PASS |
| Playwright (desktop + mobile) incl. finance + tax correction journey | PASS — 4 passed |

Fixes found by testing: per-IP auth limits tripped behind the web proxy (now trusted-proxy X-Forwarded-For +
dev-only limit scale); page sections unmounted on reload (useLoad now keeps data during refresh); mobile form overflow.

## Phase 3 — Immigration intelligence (2026-12-11)

M07 bulletin parser/import (HTML + JSON, quarantine, dedupe by fingerprint, retrogression, strict "earlier than
cut-off" semantics), M08 conditional forecast with walk-forward backtest, M09 status tracks + USCIS adapter (disabled),
M10 CSPA worksheet (exact dates, leap-day escalation, sought-to-acquire deadline). CSPA rule re-verified on uscis.gov.

| Check | Result |
|---|---|
| API tests | PASS — 136 passed; backend coverage 85% |
| Branch coverage: CSPA engine / forecast engine / bulletin parser | 97% / 93% / 90% |
| Migration 0003 up/down/up | PASS |
| Playwright (5 tests incl. bulletin/forecast/status/CSPA journey) | PASS |

Blocked/limited: travel.state.gov refused automated fetches (HTTP 403) — automatic bulletin/scheduling ingestion is
disabled; administrators import saved official pages. All bulletin and scheduling data loaded locally is SYNTHETIC
and labelled as such in the UI. USCIS Case Status API is not configured (requires owner application).

## Phase 4 — Case preparation (2026-12-11)

M11 DS-260 worksheet (validation: overlaps, gaps, ordering, history back to 16; per-section user confirmation reset on
edit; export), M12 civil-document checklist + audit (transliteration-aware name comparison flags for review, DOB
mismatch, expiry, readability), M13 stage guidance with Urdu/Roman Urdu summaries and source-backed policy notices,
M14 notifications (dedupe, preferences, critical alerts cannot be muted, privacy-safe emails, daily monitoring job),
M15 interview/arrival checklist.

Material finding: news reports (Dawn, Jan 2026) say the State Department paused immigrant visa issuance for nationals
of 75 countries including Pakistan from 2026-01-21. Current status could not be verified; shown on PK cases as an
"unverified" policy notice with sources.

| Check | Result |
|---|---|
| API tests | PASS — 149 passed; backend coverage 86% |
| Migration 0004 up/down/up | PASS |
| Playwright (6 tests) | PASS |
