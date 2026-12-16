"use client";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { Alert, Badge, Empty, ErrorState, Field, Loading, Section, SourceLine } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { determination } from "@/lib/determination";
import { humanize, money } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { Household } from "@/lib/types";
import { useCase } from "../CaseContext";

type Resp = { households: Household[]; assignment_issues: { code: string; severity: string; text: string }[];
  rules: Record<string, { version?: string; source_url?: string; effective_from?: string; verified_on?: string; unavailable?: string }> };

export default function FinanceOverview() {
  const { c } = useCase();
  const { data, error, loading, reload } = useLoad<Resp>(`/api/cases/${c.id}/finance/households`, [c.version]);
  const [err, setErr] = useState<string | null>(null);
  const owner = c.my_role === "owner" && !c.archived;

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      await api(`/api/cases/${c.id}/finance/households`, { method: "POST", json: { label: f.get("label"), role: f.get("role"), geography: f.get("geography") } });
      reload();
    } catch (x) { setErr(x instanceof ApiError ? x.message : "Failed"); }
  }

  if (loading) return <Loading />;
  if (error || !data) return <ErrorState error={error} onRetry={reload} />;
  const i864p = data.rules["us.i864p"];
  return (
    <>
      <Alert tone="info" title="How to read these results">
        Each sponsor household is evaluated on its own against the I-864P guideline in force. Joint sponsors are never pooled together.
        Outcomes are automated planning estimates — not a decision by any government agency.
      </Alert>
      {err && <Alert tone="danger">{err}</Alert>}
      {data.assignment_issues.length > 0 && (
        <Section title="Sponsor coverage checks">
          <ul className="space-y-1 text-sm">{data.assignment_issues.map((i, k) => <li key={k}><Badge tone={i.severity === "blocked" ? "danger" : "warn"}>{i.severity === "blocked" ? "Blocked" : "Check"}</Badge> {i.text}</li>)}</ul>
        </Section>
      )}
      <Section title="Sponsor households" actions={<a className="btn btn-secondary no-underline hover:no-underline" href={`/api/cases/${c.id}/finance/report`}>Export report</a>}>
        {!data.households.length ? <Empty>No sponsor households yet. Start with the petitioner&apos;s household.</Empty> : (
          <div className="overflow-x-auto"><table className="table table-compact">
            <thead><tr><th>Household</th><th>Role</th><th>Your access</th><th>Size</th><th className="num">Threshold</th><th className="num">Income</th><th>Outcome</th></tr></thead>
            <tbody>{data.households.map((h) => {
              const d = h.summary ? determination(h.summary.determination) : null;
              return (
                <tr key={h.id}>
                  <td>{h.access === "none" ? h.label : <Link href={`/app/cases/${c.id}/finance/${h.id}`}>{h.label}</Link>}</td>
                  <td>{humanize(h.role)}</td>
                  <td>{h.access === "full" ? "Full" : h.access === "summary" ? "Shared summary" : <span className="text-[var(--color-muted)]">Private to sponsor</span>}</td>
                  <td>{h.summary?.household_size ?? "—"}</td>
                  <td className="num">{money(h.summary?.threshold)}</td>
                  <td className="num">{money(h.summary?.total_income)}</td>
                  <td>{d ? <span className="flex flex-wrap gap-1"><Badge tone={d.tone}>{d.label}</Badge><Badge status={h.summary!.status_label} /></span> : h.access === "none" ? "—" : <Badge status="requires_input">Not assessed</Badge>}</td>
                </tr>);
            })}</tbody></table></div>
        )}
        {i864p?.version ? <SourceLine url={i864p.source_url} title="USCIS Form I-864P" effective={i864p.effective_from} fetched={i864p.verified_on} status="engineering-transcribed; not legally reviewed" />
          : <Alert tone="danger">Poverty guidelines are unavailable: {i864p?.unavailable}. Calculations are blocked.</Alert>}
      </Section>
      {owner && (
        <Section title="Add a household">
          <form onSubmit={create} className="grid gap-3 md:grid-cols-4">
            <Field label="Name" name="hh-label"><input id="hh-label" name="label" required placeholder="e.g. Petitioner household" /></Field>
            <Field label="Role" name="hh-role"><select id="hh-role" name="role"><option value="petitioner">Petitioner</option><option value="joint_sponsor">Joint sponsor (you manage)</option></select></Field>
            <Field label="Location" name="hh-geo"><select id="hh-geo" name="geography"><option value="contiguous">48 states, DC, territories</option><option value="alaska">Alaska</option><option value="hawaii">Hawaii</option></select></Field>
            <div className="flex items-end"><button className="btn btn-primary">Add household</button></div>
          </form>
          <p className="mt-2 text-xs text-[var(--color-muted)]">To let a sponsor keep their own evidence private, invite them as a sponsor from the Overview tab instead.</p>
        </Section>
      )}
    </>
  );
}
