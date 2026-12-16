import { Alert, PageHeader, Section } from "@/components/ui";
import { PlanCards } from "@/components/PlanCards";
import { BILLING_NOTE, REVIEW_NOTE } from "@/lib/plans";

export const metadata = { title: "Billing · VisaBridge" };

// Static plan overview. There is no payment integration, so there are no purchase or upgrade buttons.
export default function BillingPage() {
  return (
    <>
      <PageHeader title="Billing" subtitle="Plans and prices" />
      <Alert tone="info" title="Paid billing is not active">
        {BILLING_NOTE} Every account currently has the features listed under Free and Pro at no charge, and no payment details are collected.
      </Alert>
      <Section title="Plans">
        <PlanCards />
        <p className="mt-4 text-xs text-[var(--color-muted)]">{REVIEW_NOTE}</p>
      </Section>
    </>
  );
}
