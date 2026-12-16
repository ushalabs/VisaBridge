# Requirements Traceability (M01–M18)

Status values: `NOT STARTED`, `IN PROGRESS`, `PASS` (implemented + tests pass), `PARTIAL`,
`BLOCKED` (external dependency/owner action), `DISABLED` (adapter present, off by design).

| Module | API | UI | Tests | Status |
|---|---|---|---|---|
| M01 Auth & onboarding | — | — | — | NOT STARTED |
| M02 Case management | — | — | — | NOT STARTED |
| M03 Family & derivatives | — | — | — | NOT STARTED |
| M04 Financial sponsorship engine | — | — | — | NOT STARTED |
| M05 IRS evidence analysis | — | — | — | NOT STARTED |
| M06 Form guidance | — | — | — | NOT STARTED |
| M07 Visa Bulletin | `/api/visa-bulletin/*`, `/api/cases/{id}/visa-availability`, `/api/admin/visa-bulletins/import` | case → Visa Bulletin; Admin import | `test_visa_bulletin.py` (parser 90% branch), e2e `03-intelligence` | PASS (automatic fetch DISABLED: travel.state.gov blocks automated clients; admin import of saved official page/JSON is the path) |
| M08 Interview forecasting | `/api/cases/{id}/forecast`, `/api/admin/scheduling-observations` | case → Interview outlook | `test_forecast_cspa_status.py` (engine 93% branch; backtest no-leakage), e2e `03` | PASS on synthetic fixtures; no verified historical observations loaded |
| M09 Status tracking | `/api/cases/{id}/status-tracking*` | case → Status | `test_status_tracking_disabled_and_mocked`, `test_uscis_adapter_errors`, e2e `03` | PARTIAL: manual/user-confirmed PASS; USCIS API BLOCKED (needs owner-approved developer access; only mock-tested) |
| M10 CSPA | `/api/cases/{id}/applicants/{aid}/cspa` | case → CSPA | `test_forecast_cspa_status.py` (engine 97% branch), e2e `03` | PASS (consular scope; complex cases escalate) |
| M11 DS-260 prep | `/api/cases/{id}/applicants/{aid}/ds260*` | case → DS-260 | `test_ds260_*`, e2e `04-preparation` | PASS (no CEAC submission/credentials by design) |
| M12 Civil documents | `/api/cases/{id}/documents*`, `/civil-documents/audit` | case → Documents (upload, grants, audit) | `test_civil_audit_api`, `test_audit_rules_pure`, `test_name_comparison`, `test_document_*`, e2e `04` | PASS; Pakistan checklist content UNVERIFIED (official page not retrievable automatically) |
| M13 Guidance | `/api/guidance*`, `/api/cases/{id}/notices` | case → Guidance, case-level notice banner | `test_guidance_and_notices`, e2e `04` | PASS (Urdu summaries are product-written, labelled non-official; AI adapter not built: DISABLED) |
| M14 Notifications | `/api/notifications*`, worker `monitoring.daily`, bulletin import hook | Notifications page | `test_passport_expiry_*`, `test_preferences_*`, `test_email_notification_*`, `test_cspa_deadline_reminder`, `test_failing_job_dead_letters_*` | PASS (email → local Mailpit only; push/WhatsApp not built) |
| M15 Interview & arrival | `/api/cases/{id}/interview-prep` | case → Interview & arrival | `test_interview_prep`, e2e `04` | PASS |
| M16 Max review | — | — | — | PLANNED (not started; no review API or reviewer UI) |
| M17 Billing | — | — | — | NOT STARTED |
| M18 Admin & policy ops | — | — | — | NOT STARTED |
