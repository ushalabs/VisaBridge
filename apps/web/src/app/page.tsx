import Link from "next/link";
import { PlanCards } from "@/components/PlanCards";
import { PublicFooter, PublicHeader } from "@/components/PublicHeader";
import { BILLING_NOTE, REVIEW_NOTE } from "@/lib/plans";

export default function Home() {
  return (
    <>
      <PublicHeader />
      <main id="main" className="mx-auto max-w-6xl px-4">
        <section className="py-14">
          <p className="mb-2 text-sm font-semibold uppercase tracking-wide text-[var(--color-saffron-deep)]">US family-sponsored consular cases</p>
          <h1 className="max-w-3xl text-4xl font-semibold leading-tight tracking-tight">
            Organise your family&apos;s immigrant visa case and check sponsor finances against the published rules.
          </h1>
          <p className="mt-4 max-w-2xl text-[var(--color-slate)]">
            Built first for families from Pakistan in the F4 category at the National Visa Center stage. Every figure shows the
            official source, its effective date and the arithmetic behind it.
          </p>
          <div className="mt-6 flex gap-3">
            <Link href="/signup" className="btn btn-primary no-underline hover:no-underline">Start with a free account</Link>
            <Link href="/login" className="btn btn-secondary no-underline hover:no-underline">Sign in</Link>
          </div>
        </section>

        <section className="grid gap-6 border-t border-[var(--color-line)] py-10 md:grid-cols-3">
          <div>
            <h2 className="mb-2 font-semibold">Case roadmap</h2>
            <p className="text-sm text-[var(--color-slate)]">Stages from petition approval to arrival, with parallel NVC steps and the actions still open for each family member.</p>
          </div>
          <div>
            <h2 className="mb-2 font-semibold">Sponsor financial scenarios</h2>
            <p className="text-sm text-[var(--color-slate)]">Household size, current income, household-member contributions, assets and joint sponsors evaluated separately against the I-864P table in force.</p>
          </div>
          <div>
            <h2 className="mb-2 font-semibold">Dates you can verify</h2>
            <p className="text-sm text-[var(--color-slate)]">Visa Bulletin cut-offs, scheduling observations and CSPA worksheets, each labelled with its source and freshness.</p>
          </div>
        </section>

        <section id="pricing" className="border-t border-[var(--color-line)] py-10">
          <h2 className="mb-1 text-2xl font-semibold">Plans</h2>
          <p className="mb-6 text-sm text-[var(--color-muted)]">{BILLING_NOTE}</p>
          <PlanCards />
          <p className="mt-4 text-xs text-[var(--color-muted)]">{REVIEW_NOTE}</p>
        </section>
      </main>
      <PublicFooter />
    </>
  );
}
