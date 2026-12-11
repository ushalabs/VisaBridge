"use client";
import { FormEvent, useState } from "react";
import { Alert, Badge, Empty, Field, Section } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { humanize, money } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { Doc } from "@/lib/types";

type Analysis = { years: { tax_year: number; has_return_or_transcript: boolean; source: string | null; filing_status: string | null;
  total_income: string | null; confirmed: boolean; supporting_w2_1099_total: string; supporting_count: number; notes: string[]; is_most_recent: boolean }[];
  missing_years: number[]; most_recent_missing: boolean; descriptive_average: string | null; average_note: string; requirement_note: string };

export async function uploadDocument(caseId: string, file: File, fields: Record<string, string>) {
  const fd = new FormData();
  fd.set("file", file);
  for (const [k, v] of Object.entries(fields)) if (v) fd.set(k, v);
  return api<Doc>(`/api/cases/${caseId}/documents`, { method: "POST", body: fd });
}

export function TaxEvidence({ caseId, hid, onChanged }: { caseId: string; hid: string; onChanged: () => void }) {
  const docs = useLoad<Doc[]>(`/api/cases/${caseId}/documents?household_id=${hid}`);
  const analysis = useLoad<Analysis>(`/api/cases/${caseId}/finance/households/${hid}/tax-analysis`);
  const [open, setOpen] = useState<Doc | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);

  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget; const f = new FormData(form);
    const file = f.get("file") as File;
    if (!file?.size) { setMsg({ tone: "danger", text: "Choose a file first." }); return; }
    try {
      await uploadDocument(caseId, file, { category: String(f.get("category")), household_id: hid });
      setMsg({ tone: "ok", text: "Uploaded. Text extraction runs in the background; refresh in a moment." });
      form.reset(); docs.reload();
    } catch (x) { setMsg({ tone: "danger", text: x instanceof ApiError ? x.message : "Upload failed" }); }
  }
  async function review(d: Doc) {
    setOpen(await api<Doc>(`/api/cases/${caseId}/documents/${d.id}`));
  }
  async function confirm(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const fields = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== ""));
    try {
      await api(`/api/cases/${caseId}/documents/${open!.id}/confirm-extraction`, { method: "POST", json: { fields } });
      setMsg({ tone: "ok", text: "Confirmed. Tax record updated and earlier calculations superseded." });
      setOpen(null); docs.reload(); analysis.reload(); onChanged();
    } catch (x) { setMsg({ tone: "danger", text: x instanceof ApiError ? x.message : "Could not confirm" }); }
  }

  const fieldVal = (k: string) => open?.fields?.find((x) => x.field === k);
  return (
    <Section title="Tax evidence (three-year view)">
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      {analysis.data && (
        <>
          {analysis.data.most_recent_missing && <Alert tone="warn">The most recent tax year ({analysis.data.years[0].tax_year}) has no return or transcript yet. {analysis.data.requirement_note}</Alert>}
          <div className="overflow-x-auto"><table className="table"><thead><tr><th>Tax year</th><th>Evidence</th><th>Filing status</th><th className="num">Total income</th><th className="num">W-2/1099 (supporting)</th><th>Notes</th></tr></thead>
            <tbody>{analysis.data.years.map((y) => (
              <tr key={y.tax_year}><td>{y.tax_year}{y.is_most_recent && <> <Badge tone="info">Most recent</Badge></>}</td>
                <td>{y.has_return_or_transcript ? <>{humanize(y.source ?? "")} {y.confirmed ? <Badge tone="neutral">Confirmed</Badge> : <Badge status="requires_input">Unconfirmed</Badge>}</> : <Badge status="requires_input">Missing</Badge>}</td>
                <td>{y.filing_status ?? "—"}</td><td className="num">{money(y.total_income)}</td><td className="num">{y.supporting_count ? money(y.supporting_w2_1099_total) : "—"}</td>
                <td className="text-xs">{y.notes.join(" ")}</td></tr>))}</tbody></table></div>
          <p className="mt-2 text-xs text-[var(--color-muted)]">Average of available years: {money(analysis.data.descriptive_average)}. {analysis.data.average_note}</p>
        </>
      )}
      <h3 className="mt-5 mb-2 font-semibold">Documents</h3>
      {docs.data?.length ? (
        <table className="table"><thead><tr><th>File</th><th>Type</th><th>Status</th><th /></tr></thead>
          <tbody>{docs.data.map((d) => (
            <tr key={d.id}><td><a href={`/api/cases/${caseId}/documents/${d.id}/content`}>{d.display_name}</a></td><td>{humanize(d.category)}</td>
              <td>{humanize(d.status)}{d.status_reason && <span className="block text-xs text-[var(--color-muted)]">{d.status_reason}</span>}</td>
              <td>{["extracted", "needs_manual_entry"].includes(d.status) && d.can_manage && <button className="btn btn-secondary" onClick={() => review(d)}>Review values</button>}</td></tr>))}</tbody></table>
      ) : <Empty>No tax documents yet. Synthetic test files only in this environment.</Empty>}
      {open && (
        <form onSubmit={confirm} className="mt-4 rounded-md border border-[var(--color-line)] p-4" aria-label="Review extracted values">
          <h4 className="mb-1 font-semibold">Review values from {open.display_name}</h4>
          <p className="mb-3 text-xs text-[var(--color-muted)]">Values were read automatically from the PDF text. Check each against the document and correct anything wrong before confirming.</p>
          <div className="grid gap-3 md:grid-cols-3">
            {["tax_year", "filing_status", "total_income", "wages", "employer"].map((k) => { const fv = fieldVal(k); return (
              <Field key={k} label={humanize(k)} name={`f-${k}`} hint={fv ? `${fv.method === "pdf_text" ? "Extracted" : "Entered"}${fv.confidence ? `, confidence ${fv.confidence}` : ""}${fv.page ? `, page ${fv.page}` : ""}` : "Not found — enter if applicable"}>
                <input id={`f-${k}`} name={k} defaultValue={fv?.value ?? ""} />
              </Field>); })}
          </div>
          <div className="mt-3 flex gap-2"><button className="btn btn-primary">Confirm values</button><button type="button" className="btn btn-secondary" onClick={() => setOpen(null)}>Cancel</button></div>
        </form>
      )}
      <form onSubmit={upload} className="mt-4 flex flex-wrap items-end gap-3 border-t border-[var(--color-line)] pt-4">
        <Field label="Document type" name="t-cat"><select id="t-cat" name="category"><option value="tax_transcript">IRS tax transcript</option><option value="tax_return">Tax return</option><option value="w2">W-2</option><option value="1099">1099</option><option value="pay_statement">Pay statement</option><option value="employer_letter">Employer letter</option><option value="asset_statement">Asset statement</option></select></Field>
        <Field label="File (PDF, PNG, JPEG; max 10 MB)" name="t-file"><input id="t-file" name="file" type="file" accept="application/pdf,image/png,image/jpeg" /></Field>
        <button className="btn btn-secondary">Upload</button>
      </form>
      <p className="mt-2 text-xs text-[var(--color-muted)]">Documents are private to this household&apos;s owner unless they share them. VisaBridge never connects to an IRS account.</p>
    </Section>
  );
}
