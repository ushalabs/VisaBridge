"use client";
import { FormEvent, useState } from "react";
import { Alert, Badge, Empty, ErrorState, Field, Loading, Section, SourceLine } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { humanize, isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { Applicant } from "@/lib/types";
import { useCase } from "../CaseContext";

type Age = { years: number; months: number; days: number };
type W = { id: string; created_at: string; inputs: Record<string, string | null>; rule_ref: { source_url: string; version: string; verified_on: string; reviewer_status: string };
  result: { status: string; direction: string | null; pending_days: number | null; age_at_availability: Age | null; cspa_age: Age | null;
    twenty_first_birthday: string | null; sought_to_acquire_deadline: string | null; sought_to_acquire_state: string | null;
    days_until_deadline: number | null; steps: string[]; flags: string[]; missing: string[] } };
const age = (a: Age | null) => (a ? `${a.years} years, ${a.months} months, ${a.days} days` : "—");

function Worksheet({ caseId, a }: { caseId: string; a: Applicant }) {
  const ws = useLoad<W | null>(`/api/cases/${caseId}/applicants/${a.id}/cspa`);
  const [err, setErr] = useState<string | null>(null);
  async function run(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      await api(`/api/cases/${caseId}/applicants/${a.id}/cspa`, { method: "POST", json: {
        visa_available_override: f.get("override") || null, sought_to_acquire_on: f.get("sought") || null, multiple_petitions: f.get("multi") === "on" } });
      ws.reload(); setErr(null);
    } catch (x) { setErr(x instanceof ApiError ? x.message : "Failed"); }
  }
  const r = ws.data?.result;
  return (
    <Section title={`${a.given_name} ${a.family_name}`}>
      {err && <Alert tone="danger">{err}</Alert>}
      {ws.loading ? <Loading /> : !r ? <Empty>No worksheet yet.</Empty> : (
        <div className="mb-4">
          <div className="mb-2 flex flex-wrap gap-2">
            <Badge status={r.status === "requires_review" ? "review_requested" : r.status === "insufficient_information" ? "insufficient_information" : "automated_estimate"}>{humanize(r.status)}</Badge>
            {r.direction && <Badge tone={r.direction === "under_21" ? "info" : "warn"}>Arithmetic: CSPA age {r.direction === "under_21" ? "under 21" : "21 or over"}</Badge>}
          </div>
          <dl className="grid grid-cols-1 gap-1 text-sm md:grid-cols-2">
            <dt className="text-[var(--color-muted)]">Visa availability date</dt><dd>{isoDate(ws.data!.inputs.visa_available)} ({ws.data!.inputs.visa_available_source ?? "none"})</dd>
            <dt className="text-[var(--color-muted)]">Petition pending time</dt><dd>{r.pending_days ?? "—"} days</dd>
            <dt className="text-[var(--color-muted)]">Age at availability</dt><dd>{age(r.age_at_availability)}</dd>
            <dt className="text-[var(--color-muted)]">CSPA age</dt><dd>{age(r.cspa_age)}</dd>
            <dt className="text-[var(--color-muted)]">Seek-to-acquire deadline</dt><dd>{isoDate(r.sought_to_acquire_deadline)} {r.sought_to_acquire_state && <Badge tone={r.sought_to_acquire_state === "missed" ? "danger" : "neutral"}>{humanize(r.sought_to_acquire_state)}</Badge>}</dd>
          </dl>
          <ol className="mt-3 list-decimal ps-6 text-sm">{r.steps.map((s) => <li key={s}>{s}</li>)}</ol>
          {r.flags.length > 0 && <Alert tone="warn" title="Needs professional review">{r.flags.map(humanize).join(", ")}. VisaBridge never removes a family member; talk to an authorized professional.</Alert>}
          <SourceLine url={ws.data!.rule_ref.source_url} title={`USCIS CSPA guidance (dataset v${ws.data!.rule_ref.version})`} fetched={ws.data!.rule_ref.verified_on} status={ws.data!.rule_ref.reviewer_status} />
        </div>
      )}
      <form onSubmit={run} className="grid gap-3 border-t border-[var(--color-line)] pt-3 md:grid-cols-4">
        <Field label="Date sought to acquire (optional)" name={`sought-${a.id}`} hint="DS-260 Part 1 submission or IV fee payment date"><input id={`sought-${a.id}`} name="sought" type="date" /></Field>
        <Field label="Availability date override (optional)" name={`ov-${a.id}`} hint="Only if the bulletin history here does not cover it"><input id={`ov-${a.id}`} name="override" type="date" /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="multi" /> More than one petition / conversion</label>
        <div className="flex items-end"><button className="btn btn-primary">Run worksheet</button></div>
      </form>
    </Section>
  );
}

export default function Cspa() {
  const { c } = useCase();
  const apps = useLoad<Applicant[]>(`/api/cases/${c.id}/applicants`, [c.version]);
  if (apps.loading) return <Loading />;
  if (apps.error) return <ErrorState error={apps.error} onRetry={apps.reload} />;
  const kids = (apps.data ?? []).filter((a) => a.role === "derivative" && a.relationship_to_principal === "child");
  return (
    <>
      <Alert tone="info" title="Informational worksheet">CSPA age = age when a visa became available minus the time the petition was pending. Consular processing only. Results are arithmetic estimates, not a legal determination.</Alert>
      {!c.filing_date || !c.approval_date ? <Alert tone="warn">Add the petition filing and approval dates on the case to calculate pending time.</Alert> : null}
      {kids.length ? kids.map((k) => <Worksheet key={k.id} caseId={c.id} a={k} />) : <Empty>No derivative children on this case.</Empty>}
    </>
  );
}
