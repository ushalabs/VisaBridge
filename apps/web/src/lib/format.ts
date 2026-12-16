// Display helpers. Monetary values arrive from the API as decimal strings; never parsed to float for math.
export function money(value: string | null | undefined, currency = "USD"): string {
  if (value === null || value === undefined || value === "") return "—";
  const neg = value.startsWith("-");
  const [intPart, frac = ""] = (neg ? value.slice(1) : value).split(".");
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const cents = (frac + "00").slice(0, 2);
  const sym = currency === "USD" ? "$" : currency === "PKR" ? "Rs " : `${currency} `;
  return `${neg ? "-" : ""}${sym}${grouped}.${cents}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function isoDate(value: string | null | undefined): string {
  if (!value) return "—";
  const [y, m, d] = value.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return value;
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

// "2026-12-01" or "2026-12" -> "Dec 2026". Parsed from the ISO string, never via Date (no timezone shift).
export function monthYear(value: string | null | undefined): string {
  if (!value) return "—";
  const [y, m] = value.slice(0, 7).split("-").map(Number);
  if (!y || !m || m < 1 || m > 12) return value;
  return `${MONTHS[m - 1]} ${y}`;
}

// Acronyms that must stay upper-case in labels built from snake_case keys.
const ACRONYMS: Record<string, string> = { nvc: "NVC" };

export function humanize(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b[a-z0-9]+\b/gi, (w) => ACRONYMS[w.toLowerCase()] ?? w)
    .replace(/^\w/, (c) => c.toUpperCase());
}

export type StatusTone = "neutral" | "info" | "warn" | "danger" | "ok" | "accent";

// Accurate status vocabulary from the spec. There is deliberately no generic green "approved".
export const STATUS_LABELS: Record<string, { label: string; tone: StatusTone }> = {
  automated_estimate: { label: "Automated estimate", tone: "info" },
  requires_input: { label: "Requires input", tone: "warn" },
  insufficient_information: { label: "Insufficient information", tone: "warn" },
  review_requested: { label: "Review requested", tone: "accent" },
  professionally_reviewed: { label: "Professionally reviewed", tone: "ok" },
  stale: { label: "Stale", tone: "danger" },
  superseded: { label: "Superseded", tone: "neutral" },
  unavailable: { label: "Unavailable", tone: "neutral" },
  unsupported: { label: "Not supported", tone: "neutral" },
  user_confirmed: { label: "User-confirmed", tone: "neutral" },
  official_import: { label: "Official import", tone: "info" },
  disabled: { label: "Integration disabled", tone: "neutral" },
};

export function statusLabel(key: string): { label: string; tone: StatusTone } {
  return STATUS_LABELS[key] ?? { label: humanize(key), tone: "neutral" };
}
