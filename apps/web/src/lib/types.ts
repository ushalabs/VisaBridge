export type Step = { code: string; text: string; value: string | null; status: string };
export type ScenarioResult = {
  label: string; determination: string; status_label: string; household_size: number | null; threshold: string | null;
  threshold_pct: number | null; sponsor_income: string | null; contributed_income: string; total_income: string | null;
  shortfall: string | null; multiplier: string | null; required_assets: string | null; eligible_assets: string;
  asset_gap: string | null; planning_target: string | null; steps: Step[]; missing: string[]; review_flags: string[];
  counted_people: { key: string; label: string; basis: string }[];
  excluded_contributors: { key: string; label: string; income: string; reasons: string[] }[];
  asset_lines: { key: string; kind: string; net_usd: string | null; counted: boolean; reason: string | null }[];
};
export type RuleRef = { dataset: string; version: string; source_url: string; effective_from: string; verified_on: string; reviewer_status: string };
export type AssessmentOut = {
  id: string; household_id: string; created_at: string; evaluation_date: string; determination: string; status_label: string;
  status: string; superseded_reason: string | null; rule_refs: RuleRef[]; input_hash: string;
  scenarios?: Record<string, ScenarioResult>; follow_to_join_excluded?: string[];
};
export type HouseholdSummary = {
  id: string; created_at: string; determination: string; status_label: string; household_size: number; threshold: string;
  total_income: string | null; shortfall: string | null; asset_gap: string | null; covered_applicants: string[]; rule_refs: RuleRef[];
} | null;
export type Household = {
  id: string; label: string; role: string; access: "full" | "summary" | "none"; shared_summary: boolean; has_sponsor_account?: boolean;
  geography?: string; sponsor_domicile_us?: boolean | null; sponsor_age_18_plus?: boolean | null; sponsor_is_usc?: boolean | null;
  sponsor_active_duty_military?: boolean; current_income?: string | null; current_income_source?: string | null;
  income_continuing?: boolean | null; vehicles_owned?: number | null; planning_buffer?: string | null; version?: number;
  assigned_applicant_ids?: string[]; summary: HouseholdSummary;
  members?: Member[]; assets?: AssetRow[]; tax_records?: TaxRow[];
};
export type Member = { id: string; label: string; relationship: string; date_of_birth: string | null; listed_on_tax_return: boolean;
  lives_with_sponsor_6_months: boolean; related_by_birth_marriage_adoption: boolean | null; include_optional: boolean;
  will_sign_i864a: boolean; current_income: string | null; applicant_id: string | null };
export type AssetRow = { id: string; kind: string; description: string; owner_kind: string; gross_value: string | null; liabilities: string;
  ownership_share: string; currency: string; fx_rate_to_usd: string | null; valuation_date: string | null;
  convertible_within_one_year: boolean | null; has_appraisal: boolean; dedupe_key: string | null; primary_transport: boolean };
export type TaxRow = { id: string; tax_year: number; source: string; filing_status: string | null; total_income: string | null;
  wages: string | null; employer: string | null; document_id: string | null; confirmed: boolean };
export type Applicant = { id: string; role: string; given_name: string; family_name: string; relationship_to_principal: string; accompanying: string };
export type Doc = { id: string; category: string; display_name: string; mime_type: string; size_bytes: number; page_count: number | null;
  status: string; status_reason: string | null; household_id: string | null; applicant_id: string | null; version: number; created_at: string;
  can_manage: boolean; name_on_document?: string | null; date_of_birth_on_document?: string | null; expires_on?: string | null;
  issued_on?: string | null; issuing_authority?: string | null;
  fields?: { id: string; field: string; value: string | null; confidence: string | null; method: string; page: number | null;
    source_snippet: string | null; confirmed: boolean; corrected_from: string | null; parser_version: string }[] };
