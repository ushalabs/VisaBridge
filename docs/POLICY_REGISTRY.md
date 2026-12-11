# Policy & Source Registry

All rule datasets live in `policies/us/` and are imported into the `rule_versions` table.
**Reviewer status of every dataset below is `engineering-transcribed, not legally reviewed`.**
Tests that use these datasets prove the engine's mechanics against the transcribed values; they
are not a legal opinion that the values are current or correctly applied.

| Dataset | File | Source | Effective | Verified on | Freshness threshold |
|---|---|---|---|---|---|
| I-864P poverty guidelines (2026) | `policies/us/i864p_2026.json` | https://www.uscis.gov/i-864p | 2026-03-01 → until superseded | 2026-12-11 (page updated 2026-02-27) | 400 days (annual HHS update ~Jan–Mar) |
| Asset multipliers (I-864 instructions) | `policies/us/asset_rules.json` | https://www.uscis.gov/i-864 (Form edition 08/24/26) | 2026-10-01 | 2026-12-11 | 365 days |
| Form catalogue | `policies/us/forms.json` | uscis.gov / travel.state.gov pages per form | per form edition | 2026-12-11 | 180 days |
| CSPA rule metadata | `policies/us/cspa.json` | https://www.uscis.gov/green-card/green-card-processes-and-procedures/child-status-protection-act-cspa | — | 2026-12-11 | 365 days |
| Visa Bulletin snapshots | DB (`visa_bulletins`) | https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html | monthly | per import | 45 days |
| IV scheduling observations | DB (`scheduling_observations`) | https://travel.state.gov/content/travel/en/us-visas/visa-information-resources/iv-wait-times.html | per observation | per import | 45 days |
| Civil documents (Pakistan) | `policies/us/civil_docs_pk.json` | Reciprocity page for Pakistan | — | 2026-12-11 | 180 days |

## Notes captured during verification (2026-12-11)

* **I-864P 2026**: effective 1 March 2026. 125% thresholds (48 states/DC/territories): HH2
  $27,050 … HH8 $69,650, +$7,100 per additional person. Alaska and Hawaii tables separate.
  100% column applies only to active-duty US armed forces sponsors petitioning for spouse/child.
* **Form I-864 edition 08/24/26** published 2026-08-31; only this edition accepted from
  2026-10-01. Adds consumer-reporting-agency information release. Filing location changed
  2026-12-01. The worksheet catalogue flags older-edition worksheets as `outdated`.

## Update process

1. Engineer transcribes new official data into a new JSON file (never edits an old version).
2. `python -m app.policies.cli validate` checks schema, checksum, date-range overlap.
3. Regression tests with hand-calculated values are added for the new version.
4. Admin (author) submits; a different admin (approver) publishes in M18 — publish is refused
   unless the stored regression run for that version passed.
5. Affected assessments are superseded; signed reviews over them are marked `stale`.
