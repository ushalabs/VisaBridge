"use client";
import { FormEvent, useState } from "react";
import { Alert, Badge, ConfirmDialog, Empty, ErrorState, Field, Loading, Section } from "@/components/ui";
import { api, ApiError, fieldErrors } from "@/lib/api";
import { humanize, isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { useCase } from "../CaseContext";

type Applicant = { id: string; role: string; relationship_to_principal: string; given_name: string; family_name: string;
  date_of_birth?: string | null; marital_status?: string | null; passport_expiry?: string | null; accompanying: string;
  ds260_status: string; fee_status: string; linked_user: boolean };

export default function Family() {
  const { c, reload: reloadCase } = useCase();
  const list = useLoad<Applicant[]>(`/api/cases/${c.id}/applicants`, [c.version]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Applicant | null>(null);
  const owner = c.my_role === "owner" && !c.archived;
  const hasPrincipal = list.data?.some((a) => a.role === "principal");

  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    const rel = f.relationship_to_principal;
    const body = { ...Object.fromEntries(Object.entries(f).filter(([, v]) => v !== "")), role: rel === "self" ? "principal" : "derivative" };
    setErrors({});
    try {
      await api(`/api/cases/${c.id}/applicants`, { method: "POST", json: body });
      form.reset();
      setMsg("Family member added. Affected financial results are recalculated.");
      list.reload(); reloadCase();
    } catch (err) {
      const fe = fieldErrors(err);
      setErrors(Object.keys(fe).length ? fe : { _form: err instanceof ApiError ? err.message : "Could not add" });
    }
  }

  return (
    <>
      {msg && <Alert tone="ok">{msg}</Alert>}
      <Section title="Principal and derivatives">
        {list.loading ? <Loading /> : list.error ? <ErrorState error={list.error} onRetry={list.reload} /> : !list.data?.length ? <Empty>No family members yet. Start with the principal beneficiary.</Empty> : (
          <div className="overflow-x-auto"><table className="table table-compact">
            <thead><tr><th>Name</th><th>Relationship</th><th>Date of birth</th><th>Marital status</th><th>Passport expiry</th><th>Travel</th><th>DS-260</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>{list.data.map((a) => (
              <tr key={a.id}>
                <td>{a.given_name} {a.family_name} {a.role === "principal" && <Badge tone="info">Principal</Badge>}</td>
                <td>{humanize(a.relationship_to_principal)}</td>
                <td className="nowrap">{a.date_of_birth === undefined ? <span className="text-xs text-[var(--color-muted)]">Private</span> : isoDate(a.date_of_birth)}</td>
                <td>{a.marital_status === undefined ? "—" : humanize(a.marital_status ?? "unknown")}</td>
                <td className="nowrap">{a.passport_expiry === undefined ? "—" : isoDate(a.passport_expiry)}</td>
                <td>{humanize(a.accompanying)}</td><td>{humanize(a.ds260_status)}</td>
                <td>{owner && <button className="text-xs underline" onClick={() => setRemoving(a)}>Remove</button>}</td>
              </tr>))}</tbody></table></div>
        )}
        <p className="mt-3 text-xs text-[var(--color-muted)]">Accompanying / follow-to-join is your planning note, not a legal classification. VisaBridge never removes a derivative or treats them as eligible based on age alone; age-related issues are flagged for CSPA review.</p>
      </Section>
      {owner && (
        <Section title="Add family member">
          {errors._form && <Alert tone="danger">{errors._form}</Alert>}
          <form onSubmit={add} noValidate className="grid gap-3 md:grid-cols-3">
            <Field label="Relationship" name="relationship_to_principal">
              <select id="relationship_to_principal" name="relationship_to_principal" defaultValue={hasPrincipal ? "child" : "self"}>
                {!hasPrincipal && <option value="self">Principal beneficiary</option>}
                <option value="spouse">Spouse of principal</option><option value="child">Child of principal</option>
              </select></Field>
            <Field label="Given name" name="given_name" error={errors.given_name}><input id="given_name" name="given_name" required /></Field>
            <Field label="Family name" name="family_name" error={errors.family_name}><input id="family_name" name="family_name" required /></Field>
            <Field label="Date of birth" name="date_of_birth" error={errors.date_of_birth}><input id="date_of_birth" name="date_of_birth" type="date" /></Field>
            <Field label="Marital status" name="marital_status"><select id="marital_status" name="marital_status" defaultValue=""><option value="">Unknown</option><option value="single">Single</option><option value="married">Married</option><option value="divorced">Divorced</option><option value="widowed">Widowed</option><option value="separated">Separated</option></select></Field>
            <Field label="Passport expiry" name="passport_expiry"><input id="passport_expiry" name="passport_expiry" type="date" /></Field>
            <Field label="Travel plan" name="accompanying"><select id="accompanying" name="accompanying"><option value="undecided">Undecided</option><option value="accompanying">Accompanying</option><option value="follow_to_join">Follow to join</option></select></Field>
            <div className="flex items-end"><button className="btn btn-primary">Add</button></div>
          </form>
        </Section>
      )}
      <ConfirmDialog open={!!removing} danger title="Remove this family member?" confirmLabel="Remove"
        onCancel={() => setRemoving(null)}
        onConfirm={async () => { await api(`/api/cases/${c.id}/applicants/${removing!.id}?confirm=DELETE`, { method: "DELETE" }); setRemoving(null); list.reload(); reloadCase(); }}
        body="Their profile, checklist progress and links to sponsors in this case are removed. Financial results are recalculated." />
    </>
  );
}
