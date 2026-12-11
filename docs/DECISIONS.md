# Architecture Decision Records

Each ADR: context → decision → consequences. Newest last.

## ADR-001 Modular monolith (2026-12-11)
**Context:** 18 modules, one small team, single-node staging budget.
**Decision:** One FastAPI codebase with per-domain packages (`app/auth`, `app/cases`, …) and
three process entrypoints (api, worker, scheduler).
**Consequences:** One migration history, shared transactions; domain boundaries enforced by
package structure and code review rather than network hops.

## ADR-002 PostgreSQL-backed job queue, no Redis
**Context:** Spec forbids Redis "solely for appearance"; load is small.
**Decision:** `jobs` table claimed with `SELECT … FOR UPDATE SKIP LOCKED`, exponential backoff
with jitter, `max_attempts`, dead-letter state. Scheduler takes a Postgres advisory lock so
only one instance enqueues periodic work.
**Consequences:** No extra service; throughput adequate for staging. Revisit with measurements.

## ADR-003 Session-cookie auth with Argon2id, TOTP MFA
**Decision:** Opaque random session token (32 bytes) in an `HttpOnly; SameSite=Lax` cookie,
stored server-side only as SHA-256 hash. CSRF: double-submit token (`vb_csrf` cookie +
`X-CSRF-Token` header) required on all unsafe methods. Passwords hashed with `argon2-cffi`
(Argon2id). TOTP via `pyotp`, secret encrypted with Fernet (`cryptography`). Reviewer, attorney
and admin roles must complete MFA per session before privileged endpoints work.
**Consequences:** No JWTs to revoke; revocation = delete session row. Google OIDC adapter is
present but disabled until a client ID is configured.

## ADR-004 Same-origin web → API via Next.js rewrites
**Decision:** Browser only talks to the web origin; `/api/*` is rewritten to the API service.
**Consequences:** First-party cookies, simple CSP, no CORS surface in production.

## ADR-005 Exact arithmetic
**Decision:** Money is `Decimal` + ISO currency in `NUMERIC(14,2)`; legal dates are `date`
values; ages computed by calendar comparison, never floating-point years.

## ADR-006 Policy datasets as versioned JSON in-repo, imported into DB
**Decision:** `policies/us/*.json` carry `source_url`, `effective_from`, `effective_to`,
`checksum`, `reviewer_status`. An import command validates against JSON schema and loads them
into `rule_versions`. Evaluators look up by effective date; **no matching version ⇒ calculation
blocked** (never substitute a different year).
**Consequences:** Rule changes go through PR review + regression tests; admin publish flow (M18)
adds the approver step.

## ADR-007 Helm (not Kustomize) for Kubernetes delivery
**Decision:** One chart `deploy/helm/visabridge` with `values-kind.yaml` and
`values-staging.yaml`. Postgres as an in-chart StatefulSet for constrained staging.

## ADR-008 K3s on a single EC2 instance, not EKS
**Context:** EKS control plane ≈ $73/month; budget is credit/free-tier constrained.
**Decision:** Terraform provisions one EC2 instance + encrypted EBS; cloud-init installs pinned
K3s. Access via SSM port-forwarding; no public SSH/API. **Not applied before Gate C.**

## ADR-009 Payment provider adapter: test adapter only
**Context:** Owner's business country (Pakistan) may not be Stripe-eligible.
**Decision:** `BillingProvider` interface with a deterministic `test` adapter (HMAC-signed
webhooks, idempotency keys). Live providers are not implemented until owner selects one.

## ADR-010 Document extraction: PyMuPDF is AGPL — use pypdf
**Context:** PyMuPDF is AGPL-3.0 / commercial; spec asks to avoid copyleft without review.
**Decision:** Use `pypdf` (BSD) for text-layer PDF extraction with deterministic regex parsing
of synthetic IRS transcripts/W-2s. OCR (Tesseract) is an optional, disabled-by-default worker
capability; scanned images without a text layer return `needs_manual_entry`.

## ADR-011 Frontend tests: Vitest + Playwright
**Decision:** Vitest for pure UI helpers; Playwright drives the real Compose/kind stack.
