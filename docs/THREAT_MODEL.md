# Threat Model (STRIDE-oriented, living document)

Assets: sponsor financial evidence, tax documents, passport/A-numbers, family relationships,
review sign-offs, policy datasets, deployment credentials.

| # | Threat | Vector | Mitigation | Test |
|---|---|---|---|---|
| T1 | Account takeover | credential stuffing, brute force | Argon2id, per-account lockout after 5 failures (15 min), per-IP rate limit, MFA for privileged roles, session rotation on login | `test_auth::test_lockout`, `test_auth::test_rate_limit` |
| T2 | Session theft/replay | stolen cookie | HttpOnly+SameSite cookie, server-side hash, idle + absolute expiry, revoke on password reset | `test_auth::test_session_revocation` |
| T3 | CSRF | cross-site form post | double-submit token on unsafe methods, SameSite=Lax | `test_auth::test_csrf_required` |
| T4 | IDOR across cases | guessing UUIDs | every case-scoped query joins `case_memberships`; 404 (not 403) on no access | `test_cases::test_cross_case_access_denied` |
| T5 | Sponsor evidence leakage to family | derivative views sponsor docs | document grants default to uploader only; summaries shared via explicit grant | `test_finance::test_sponsor_privacy` |
| T6 | Malicious upload | polyglot/PDF bombs, path traversal | magic-byte check, size/page caps, random storage names, extraction in bounded worker with timeout, quarantine state | `test_documents::*` |
| T7 | Webhook spoofing/replay | forged billing event | HMAC-SHA256 signature, timestamp tolerance, idempotency key unique constraint | `test_billing::test_forged_webhook` |
| T8 | SSRF via source ingestion | admin-supplied URL | host allowlist (travel.state.gov, uscis.gov), no redirects off-allowlist, timeouts, size caps | `test_sources::test_ssrf_blocked` |
| T9 | Source poisoning | malformed bulletin | schema validation, quarantine, last-known-good retained | `test_visa_bulletin::test_malformed_quarantined` |
| T10 | Fake professional sign-off | admin shortcut, AI | **Planned** (professional review is not implemented): sign-off only by assigned reviewer with verified credential + MFA; admins cannot sign | planned: `test_reviews::test_admin_cannot_sign` |
| T11 | Mass assignment | extra JSON fields | Pydantic models with `extra="forbid"` | covered by API tests |
| T12 | Insider access | admin browsing cases | admin role has no case membership; break-glass not implemented | `test_admin::test_admin_no_case_access` |
| T13 | Unreviewed policy change | direct publish | two-person publish, regression gate | `test_policies::test_publish_requires_other_approver` |
| T14 | Sensitive data in logs | identifiers, bodies | structured logger with redaction, no body logging, masked identifiers | `test_logging::test_redaction` |
| T15 | Deployment compromise | CI secrets | pinned action SHAs, minimal permissions, no `pull_request_target`, CD manual-dispatch only | workflow review |
| T16 | Prompt injection | AI adapter | AI adapter disabled; no LLM in calculations | n/a (disabled) |
