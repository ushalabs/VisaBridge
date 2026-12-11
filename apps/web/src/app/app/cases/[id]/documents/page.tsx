"use client";
import { FormEvent, useState } from "react";
import { Alert, Badge, ConfirmDialog, Empty, ErrorState, Field, Loading, Section } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { humanize, isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { Applicant, Doc } from "@/lib/types";
import { useCase } from "../CaseContext";
import { uploadDocument } from "../finance/[hid]/TaxEvidence";
import { CivilAudit } from "./CivilAudit";

const CIVIL = ["passport", "birth_certificate", "marriage_certificate", "divorce_decree", "police_certificate", "court_record", "photo", "other"];

export default function Documents() {
  const { c } = useCase();
  const docs = useLoad<Doc[]>(`/api/cases/${c.id}/documents`);
  const apps = useLoad<Applicant[]>(`/api/cases/${c.id}/applicants`);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const [del, setDel] = useState<Doc | null>(null);
  const [tick, setTick] = useState(0);

  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget; const f = new FormData(form);
    const file = f.get("file") as File;
    if (!file?.size) { setMsg({ tone: "danger", text: "Choose a file first." }); return; }
    try {
      await uploadDocument(c.id, file, { category: String(f.get("category")), applicant_id: String(f.get("applicant_id") ?? "") });
      setMsg({ tone: "ok", text: "Uploaded and stored privately." }); form.reset(); docs.reload(); setTick((x) => x + 1);
    } catch (x) { setMsg({ tone: "danger", text: x instanceof ApiError ? x.message : "Upload failed" }); }
  }
  const name = (id: string | null) => { const a = apps.data?.find((x) => x.id === id); return a ? `${a.given_name} ${a.family_name}` : id ? "—" : "Case"; };

  return (
    <>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <Section title="Documents you can access">
        {docs.loading ? <Loading /> : docs.error ? <ErrorState error={docs.error} onRetry={docs.reload} /> : !docs.data?.length ? <Empty>No documents yet.</Empty> : (
          <div className="overflow-x-auto"><table className="table"><thead><tr><th>File</th><th>Type</th><th>For</th><th>Uploaded</th><th>Status</th><th /></tr></thead>
            <tbody>{docs.data.map((d) => (
              <tr key={d.id}><td><a href={`/api/cases/${c.id}/documents/${d.id}/content`}>{d.display_name}</a> {d.version > 1 && <Badge>v{d.version}</Badge>}</td>
                <td>{humanize(d.category)}</td><td>{d.household_id ? "Sponsor household" : name(d.applicant_id)}</td><td>{isoDate(d.created_at)}</td><td>{humanize(d.status)}</td>
                <td>{d.can_manage && <button className="text-xs underline" onClick={() => setDel(d)}>Delete</button>}</td></tr>))}</tbody></table></div>
        )}
        <p className="mt-2 text-xs text-[var(--color-muted)]">Files are kept in private storage and can only be downloaded by people with access, through the app. No public links exist.</p>
      </Section>
      {!c.archived && (
        <Section title="Upload a civil document">
          <form onSubmit={upload} className="flex flex-wrap items-end gap-3">
            <Field label="Document type" name="d-cat"><select id="d-cat" name="category">{CIVIL.map((x) => <option key={x} value={x}>{humanize(x)}</option>)}</select></Field>
            <Field label="Family member" name="d-app"><select id="d-app" name="applicant_id">{c.my_role === "owner" && <option value="">Whole case</option>}{apps.data?.map((a) => <option key={a.id} value={a.id}>{a.given_name} {a.family_name}</option>)}</select></Field>
            <Field label="File (PDF, PNG, JPEG; max 10 MB)" name="d-file"><input id="d-file" name="file" type="file" accept="application/pdf,image/png,image/jpeg" /></Field>
            <button className="btn btn-secondary">Upload</button>
          </form>
        </Section>
      )}
      {c.chargeability_country && <CivilAudit caseId={c.id} refreshKey={tick} onChanged={docs.reload} />}
      <ConfirmDialog open={!!del} danger title="Delete this document?" confirmLabel="Delete" onCancel={() => setDel(null)}
        onConfirm={async () => { await api(`/api/cases/${c.id}/documents/${del!.id}?confirm=DELETE`, { method: "DELETE" }); setDel(null); docs.reload(); setTick((x) => x + 1); }}
        body="The file is removed from storage. Any calculation that relied on it is superseded." />
    </>
  );
}
