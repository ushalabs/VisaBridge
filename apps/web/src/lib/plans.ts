// Plan catalogue shown on the landing page and /app/billing. Prices are indicative; paid billing is not active.
export type Plan = { name: string; price: string; items: string[]; planned?: string[] };

export const PLANS: Plan[] = [
  { name: "Free", price: "$0", items: ["One case with stage roadmap", "Basic checklists", "Visa Bulletin lookup", "Poverty-guideline calculator"] },
  { name: "Pro", price: "$19.99 / month (indicative)", items: ["Full family and sponsor workspace", "Financial scenario engine with calculation trace", "Tax-evidence extraction", "Forecasts, monitoring and reports"] },
  { name: "Max", price: "$99.99 / month (indicative)", items: ["Everything in Pro"],
    planned: ["Scoped review requests by a verified professional", "Review turnaround per configured service policy", "Reviewed report with reviewer credential and sign-off time"] },
];

export const BILLING_NOTE = "Prices are indicative. Paid billing is not active in this environment.";
export const REVIEW_NOTE = "Professional review is planned and not available yet. When it ships, reviews will be informational checks by a credential-verified reviewer within the scope shown on each review. Legal representation, if offered, requires a separate engagement with an authorized professional.";
