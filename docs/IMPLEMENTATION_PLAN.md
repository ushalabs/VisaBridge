# VisaBridge — Implementation Plan

This plan follows the owner's master specification (phases 0–7, stop at Gate B).
Status of each phase is tracked in [PROGRESS.md](PROGRESS.md); module-level
traceability is in [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md).

## Baseline (Phase 0 discovery, 2026-12-11)

| Item | Finding |
|---|---|
| Repository | `ushalabs/VisaBridge`, empty (no commits on any branch). Scaffold initialised fresh. |
| Branch | Work happens on feature branch `claude/project-thread-vjzl83`; `main` is never pushed directly. |
| OS | Windows 11 Pro, 8 logical CPUs, ~16 GB RAM, WSL 2.7 |
| Docker | Docker Desktop 29.9.2 (Linux engine) available |
| Python / Node | Python 3.13.7, Node 24.12, npm 11.6 |
| kubectl | v1.36.1 client |
| Missing at baseline | `kind`, `helm`, `terraform`, `tflint`, `gh`, `make`, `aws`, `trivy`, `gitleaks`, `kubeconform` |

Missing tools are installed as project-local binaries under `.tools/` (git-ignored) from
official release URLs with checksum verification when Phase 6 needs them; `make` targets
have PowerShell equivalents in `scripts/vb.ps1` so Windows does not need GNU make.

## Architecture (summary — detail in ARCHITECTURE.md)

Modular monolith:

* `services/api` — FastAPI + SQLAlchemy 2 + Alembic on PostgreSQL 16. One codebase,
  three entrypoints: `api` (HTTP), `worker` (durable Postgres job queue, `SKIP LOCKED`),
  `scheduler` (single instance, advisory-lock guarded, enqueues periodic jobs).
* `apps/web` — Next.js App Router + TypeScript + Tailwind. Same-origin `/api/*` rewrite to
  the API so session cookies stay first-party and CSRF uses a double-submit token.
* `policies/us` — versioned JSON policy datasets (I-864P tables, asset multipliers, form
  catalogue, CSPA rule metadata) with JSON-schema validation and checksum manifest.
* Deploy: Docker Compose (local), Helm chart (kind locally, K3s on EC2 later), Terraform
  modules (validated only before Gate B), GitHub Actions (CI only; CD present but gated).

## Phase plan

| Phase | Scope | Exit criteria |
|---|---|---|
| 0 | Discovery, docs, decisions, threat model, policy registry | Docs committed |
| 1 | Scaffold, migrations, M01 auth/MFA/sessions/CSRF/invites, M02 cases, M03 family, Compose, web shell | Compose up, API+DB integration tests pass, seeded synthetic case visible in UI |
| 2 | M04 finance engine, M05 IRS evidence extraction, M06 form catalogue | Hand-calculated regression suite passes, sponsor privacy test passes |
| 3 | M07 Visa Bulletin, M08 forecasting, M09 status adapters, M10 CSPA | Parser/forecast/CSPA boundary suites pass |
| 4 | M11 DS-260 workspace, M12 civil documents, M13 guidance, M14 notifications, M15 interview prep | Worker/notification/document grant tests pass |
| 5 | M16 Max review workflow (**planned**, not implemented), M17 billing sandbox (**planned**; a static plans page only), M18 admin/policy ops | Review state machine + sign-off invalidation E2E pass |
| 6 | Hardened images, kind+Helm, workflows, Terraform modules | `helm lint`, kind deploy smoke, `terraform validate` pass |
| 7 | Full test matrix, security scans, backup/restore, release docs | TEST_REPORT etc. written with real evidence; **Gate B stop** |

## Supported rule scope (initial)

* US consular processing only. F4 (sibling of USC) fully modelled; F1/F2A/F2B/F3 accepted
  as categories for tracking, Visa Bulletin and CSPA-relevance flags; immediate-relative
  categories tracked but have **no derivatives** in the model.
* Adjustment of status: **not supported** (explicitly rejected by evaluators).
* Canada / UK / Australia: architecture-only adapters that return `unsupported`.
