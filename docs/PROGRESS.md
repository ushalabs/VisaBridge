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
