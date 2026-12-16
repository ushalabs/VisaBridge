# VisaBridge API reference

Generated from the FastAPI OpenAPI schema by `scripts/gen_api_docs.py`; do not edit by hand.
Full machine-readable schema: [openapi.json](openapi.json) (OpenAPI 3.1.0). In development the API also
serves interactive docs at `http://localhost:8000/api/docs`.

Conventions:

- Base path `/api`. The browser calls the web tier (`/api/*` is proxied to the API), so the API itself is never public.
- Authentication: session cookie `vb_session` set by `POST /api/auth/login` (HttpOnly, `Secure` in hosted environments).
- CSRF: every POST/PUT/PATCH/DELETE must send header `x-csrf-token` equal to the `vb_csrf` cookie
  (get one from `GET /api/auth/csrf`).
- Errors: `{"error": {"code": "...", "message": "...", "details": ...}}` with a matching HTTP status.
- Every response carries `x-request-id` (send your own to correlate with the logs).
- Ops endpoints (`/health/live`, `/health/ready`, `/version`, `/metrics`) are on the API pod port only.
- `dev` endpoints answer 404 unless `VB_ENV` is development/test and `VB_ENABLE_DEV_ENDPOINTS=true`.

106 operations in 19 groups.

## account

| Method | Path | Summary |
|---|---|---|
| POST | `/api/me/delete` | Delete Account |
| GET | `/api/me/export` | Export Account |
| PUT | `/api/me/onboarding` | Onboarding |

## admin

| Method | Path | Summary |
|---|---|---|
| POST | `/api/admin/scheduling-observations` | Add Observation |
| POST | `/api/admin/visa-bulletins/import` | Import Vb |

## auth

| Method | Path | Summary |
|---|---|---|
| GET | `/api/auth/csrf` | Csrf |
| POST | `/api/auth/login` | Login |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Me |
| POST | `/api/auth/mfa/activate` | Mfa Activate |
| POST | `/api/auth/mfa/enroll` | Mfa Enroll |
| POST | `/api/auth/mfa/verify` | Mfa Verify |
| GET | `/api/auth/oidc/google/start` | Google Start |
| POST | `/api/auth/password/forgot` | Forgot |
| POST | `/api/auth/password/reset` | Reset |
| POST | `/api/auth/register` | Register |
| POST | `/api/auth/resend-verification` | Resend |
| GET | `/api/auth/sessions` | List Sessions |
| DELETE | `/api/auth/sessions/{session_id}` | Revoke Session |
| POST | `/api/auth/verify-email` | Verify Email |

## cases

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases` | List Cases |
| POST | `/api/cases` | Create Case |
| DELETE | `/api/cases/{case_id}` | Delete Case |
| GET | `/api/cases/{case_id}` | Get Case |
| PATCH | `/api/cases/{case_id}` | Patch Case |
| GET | `/api/cases/{case_id}/action-items` | List Action Items |
| PUT | `/api/cases/{case_id}/action-items/{key}` | Set Action Item |
| POST | `/api/cases/{case_id}/archive` | Archive |
| GET | `/api/cases/{case_id}/export` | Export |
| GET | `/api/cases/{case_id}/invitations` | List Invitations |
| POST | `/api/cases/{case_id}/invitations` | Invite |
| DELETE | `/api/cases/{case_id}/invitations/{inv_id}` | Revoke Invitation |
| GET | `/api/cases/{case_id}/members` | Members |
| DELETE | `/api/cases/{case_id}/members/{membership_id}` | Revoke Member |
| POST | `/api/cases/{case_id}/restore` | Restore |
| GET | `/api/cases/{case_id}/roadmap` | Get Roadmap |
| GET | `/api/cases/{case_id}/status-events` | Status Events |
| POST | `/api/cases/{case_id}/status-events` | Add Status Event |
| GET | `/api/countries` | Countries |
| POST | `/api/invitations/accept` | Accept |

## civil-documents

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/civil-documents/audit` | Audit |

## cspa

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/applicants/{applicant_id}/cspa` | Latest |
| POST | `/api/cases/{case_id}/applicants/{applicant_id}/cspa` | Run |

## dev

| Method | Path | Summary |
|---|---|---|
| GET | `/api/dev/mailbox` | Mailbox |

## documents

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/documents` | List Docs |
| POST | `/api/cases/{case_id}/documents` | Upload |
| DELETE | `/api/cases/{case_id}/documents/{doc_id}` | Delete Doc |
| GET | `/api/cases/{case_id}/documents/{doc_id}` | Get Doc |
| POST | `/api/cases/{case_id}/documents/{doc_id}/confirm-extraction` | Confirm Extraction |
| GET | `/api/cases/{case_id}/documents/{doc_id}/content` | Download |
| GET | `/api/cases/{case_id}/documents/{doc_id}/grants` | List Grants |
| POST | `/api/cases/{case_id}/documents/{doc_id}/grants` | Grant |
| DELETE | `/api/cases/{case_id}/documents/{doc_id}/grants/{user_id}` | Revoke Grant |
| PATCH | `/api/cases/{case_id}/documents/{doc_id}/metadata` | Set Metadata |

## ds260

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/applicants/{applicant_id}/ds260` | Get Ws |
| PUT | `/api/cases/{case_id}/applicants/{applicant_id}/ds260` | Save |
| POST | `/api/cases/{case_id}/applicants/{applicant_id}/ds260/confirm` | Confirm |
| GET | `/api/cases/{case_id}/applicants/{applicant_id}/ds260/export` | Export |

## family

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/applicants` | List Applicants |
| POST | `/api/cases/{case_id}/applicants` | Add Applicant |
| DELETE | `/api/cases/{case_id}/applicants/{applicant_id}` | Delete Applicant |
| PATCH | `/api/cases/{case_id}/applicants/{applicant_id}` | Patch Applicant |

## finance

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/finance/households` | List Households |
| POST | `/api/cases/{case_id}/finance/households` | Create Household |
| DELETE | `/api/cases/{case_id}/finance/households/{hid}` | Delete Household |
| GET | `/api/cases/{case_id}/finance/households/{hid}` | Get Household |
| PATCH | `/api/cases/{case_id}/finance/households/{hid}` | Patch Household |
| POST | `/api/cases/{case_id}/finance/households/{hid}/assess` | Assess |
| GET | `/api/cases/{case_id}/finance/households/{hid}/assessments` | Assessments |
| POST | `/api/cases/{case_id}/finance/households/{hid}/assets` | Create Assets |
| DELETE | `/api/cases/{case_id}/finance/households/{hid}/assets/{oid}` | Delete Assets |
| PUT | `/api/cases/{case_id}/finance/households/{hid}/assets/{oid}` | Update Assets |
| PUT | `/api/cases/{case_id}/finance/households/{hid}/assignments` | Set Assignments |
| GET | `/api/cases/{case_id}/finance/households/{hid}/i864-worksheet` | Worksheet |
| POST | `/api/cases/{case_id}/finance/households/{hid}/members` | Create Members |
| DELETE | `/api/cases/{case_id}/finance/households/{hid}/members/{oid}` | Delete Members |
| PUT | `/api/cases/{case_id}/finance/households/{hid}/members/{oid}` | Update Members |
| POST | `/api/cases/{case_id}/finance/households/{hid}/share` | Share Summary |
| GET | `/api/cases/{case_id}/finance/households/{hid}/tax-analysis` | Tax Analysis |
| POST | `/api/cases/{case_id}/finance/households/{hid}/tax-records` | Create Tax-Records |
| DELETE | `/api/cases/{case_id}/finance/households/{hid}/tax-records/{oid}` | Delete Tax-Records |
| PUT | `/api/cases/{case_id}/finance/households/{hid}/tax-records/{oid}` | Update Tax-Records |
| GET | `/api/cases/{case_id}/finance/report` | Report |

## forecast

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/forecast` | Get Forecast |

## forms

| Method | Path | Summary |
|---|---|---|
| GET | `/api/forms` | List Forms |
| GET | `/api/forms/{code}` | Get Form |

## guidance

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/notices` | Notices |
| GET | `/api/guidance` | Pages |
| GET | `/api/guidance/{slug}` | Page |
| POST | `/api/guidance/{slug}/feedback` | Feedback |

## interview

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/interview-prep` | Checklist |

## notifications

| Method | Path | Summary |
|---|---|---|
| GET | `/api/notifications` | Inbox |
| GET | `/api/notifications/preferences` | Get Prefs |
| PUT | `/api/notifications/preferences` | Set Pref |
| POST | `/api/notifications/read-all` | Read All |
| POST | `/api/notifications/{nid}/read` | Mark Read |

## ops

| Method | Path | Summary |
|---|---|---|
| GET | `/health/live` | Live |
| GET | `/health/ready` | Ready |
| GET | `/metrics` | Metrics |
| GET | `/version` | Version |

## status

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/status-tracking` | Overview |
| POST | `/api/cases/{case_id}/status-tracking/uscis/refresh` | Refresh |

## visa-bulletin

| Method | Path | Summary |
|---|---|---|
| GET | `/api/cases/{case_id}/visa-availability` | Case Availability |
| GET | `/api/visa-bulletin/history` | History |
| GET | `/api/visa-bulletin/imports` | Imports |
| GET | `/api/visa-bulletin/latest` | Latest |
