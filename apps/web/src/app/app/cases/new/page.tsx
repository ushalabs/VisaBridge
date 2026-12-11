"use client";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { Alert, Field, PageHeader } from "@/components/ui";
import { api, fieldErrors } from "@/lib/api";

const CATS = [
  ["F4", "F4 — Brother or sister of a US citizen (fully supported)"],
  ["F1", "F1 — Unmarried son/daughter of a US citizen (tracking only)"],
  ["F2A", "F2A — Spouse/child of a permanent resident (tracking only)"],
  ["F2B", "F2B — Unmarried son/daughter of a permanent resident (tracking only)"],
  ["F3", "F3 — Married son/daughter of a US citizen (tracking only)"],
  ["IR1", "IR1 — Spouse of a US citizen (tracking only, no derivatives)"],
  ["IR5", "IR5 — Parent of a US citizen (tracking only, no derivatives)"],
];

export default function NewCase() {
  const router = useRouter();
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const raw = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const body = Object.fromEntries(Object.entries(raw).filter(([, v]) => v !== ""));
    setBusy(true);
    try {
      const c = await api<{ id: string }>("/api/cases", { method: "POST", json: body });
      router.push(`/app/cases/${c.id}`);
    } catch (err) {
      const fe = fieldErrors(err);
      setErrors(Object.keys(fe).length ? fe : { _form: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeader title="New case" subtitle="Consular processing only. Use dates exactly as they appear on official notices." />
      {errors._form && <Alert tone="danger">{errors._form}</Alert>}
      <form onSubmit={submit} noValidate className="panel grid max-w-2xl gap-4 p-5 md:grid-cols-2">
        <div className="md:col-span-2"><Field label="Case name" name="title" error={errors.title} hint="For your reference, e.g. “Ayesha's family”"><input id="title" name="title" required maxLength={120} /></Field></div>
        <div className="md:col-span-2"><Field label="Category" name="category" error={errors.category}>
          <select id="category" name="category" defaultValue="F4">{CATS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field></div>
        <Field label="Priority date" name="priority_date" error={errors.priority_date}><input id="priority_date" name="priority_date" type="date" /></Field>
        <Field label="I-130 approval date" name="approval_date" error={errors.approval_date}><input id="approval_date" name="approval_date" type="date" /></Field>
        <Field label="Filing (receipt) date" name="filing_date" error={errors.filing_date}><input id="filing_date" name="filing_date" type="date" /></Field>
        <Field label="Current stage" name="stage">
          <select id="stage" name="stage" defaultValue="nvc_processing">
            <option value="petition_pending">Petition pending</option><option value="petition_approved">Petition approved</option>
            <option value="nvc_processing">At the National Visa Center</option><option value="documentarily_qualified">Documentarily qualified</option>
            <option value="interview_scheduled">Interview scheduled</option><option value="interview_completed">Interview completed</option>
          </select></Field>
        <Field label="USCIS receipt number" name="receipt_number" error={errors.receipt_number} hint="Optional. Stored encrypted and shown masked."><input id="receipt_number" name="receipt_number" pattern="[A-Z]{3}\d{10}" autoComplete="off" /></Field>
        <Field label="NVC case number" name="nvc_case_number" error={errors.nvc_case_number} hint="Optional. Stored encrypted and shown masked."><input id="nvc_case_number" name="nvc_case_number" autoComplete="off" /></Field>
        <Field label="Consular post" name="consular_post"><input id="consular_post" name="consular_post" defaultValue="Islamabad" /></Field>
        <Field label="Country of chargeability" name="chargeability_country" error={errors.chargeability_country}><input id="chargeability_country" name="chargeability_country" defaultValue="PK" maxLength={2} /></Field>
        <div className="md:col-span-2"><button className="btn btn-primary" disabled={busy}>{busy ? "Creating…" : "Create case"}</button></div>
      </form>
    </>
  );
}
