import { StatusTone } from "./format";

// Plain-language outcomes. None of these says "approved" — they describe arithmetic against the rule version used.
export const DETERMINATIONS: Record<string, { label: string; tone: StatusTone; text: string }> = {
  income_meets_threshold: { label: "Income at or above threshold", tone: "info", text: "Qualifying income is at or above the published threshold for this household size. This is an arithmetic estimate, not an acceptance decision." },
  assets_cover_shortfall: { label: "Assets cover the shortfall", tone: "info", text: "Eligible net assets meet the required multiple of the income shortfall, based on the facts entered." },
  shortfall_remaining: { label: "Shortfall remaining", tone: "warn", text: "Income and eligible assets do not reach the requirement. Consider other permitted options such as an eligible household member or a joint sponsor." },
  insufficient_information: { label: "Insufficient information", tone: "warn", text: "Some required facts are missing, so no outcome is shown." },
  unsupported: { label: "Not supported", tone: "neutral", text: "This situation is outside the supported rule set and needs professional review." },
};

export function determination(key: string) {
  return DETERMINATIONS[key] ?? { label: key, tone: "neutral" as StatusTone, text: "" };
}
