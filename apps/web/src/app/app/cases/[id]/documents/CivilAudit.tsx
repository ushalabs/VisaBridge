"use client";
import { FormEvent, useState } from "react";
import { Alert, Badge, ErrorState, Field, Loading, Section, SourceLine } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { humanize } from "@/lib/format";
import { useLoad } from "@/lib/session";

type Flag = { code: string; severity: string; document: string; text: string };
type Row = { key: string; title: string; requirement: string; applies: string; state: string; documents: string[]; flags: Flag[];
  note: string | null; unresolved_source_conflict: boolean };
type R = { applicants: { applicant_id: string; name: string; items: Row[] }[]; freshness: string; notice: string;
  source: { source_url: string; verified_on: string; reviewer_status: string } };
const STATE_TONE: Record<string, "info" | "warn" | "neutral" | "danger"> = { uploaded: "info", missing: "warn", unknown: "neutral", not_applicable: "neutral" };

export function CivilAudit({ caseId, refreshKey, onChanged }: { caseId: string; refreshKey: number; onChanged: () => void }) {
  const r = useLoad<R>(`/api/cases/${caseId}/civil-documents/audit`, [refreshKey]);
  const [editing, setEditing] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function saveMeta(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(Object.entries(Object.fromEntries(new FormData(e.currentTarget))).filter(([, v]) => v !== ""));
    try { await api(`/api/cases/${caseId}/documents/${editing}/metadata`, { method: "PATCH", json: f }); setEditing(null); r.reload(); onChanged(); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "Failed"); }
  }
  if (r.loading) return <Loading />;
  if (r.error) return <ErrorState error={r.error} onRetry={r.reload} />;
  if (!r.data) return null;
  return (
    <Section title="Civil document checklist and review">
      <Alert tone="warn">{r.data.source.reviewer_status}</Alert>
      <p className="mb-3 text-xs text-[var(--color-muted)]">{r.data.notice}</p>
      {err && <Alert tone="danger">{err}</Alert>}
      {r.data.applicants.map((a) => (
        <div key={a.applicant_id} className="mb-5">
          <h3 className="mb-2 font-semibold">{a.name}</h3>
          <table className="table"><thead><tr><th>Document</th><th>Requirement</th><th>Status</th><th>Review notes</th></tr></thead>
            <tbody>{a.items.map((i) => (
              <tr key={i.key}><td>{i.title}{i.note && <p className="text-xs text-[var(--color-muted)]">{i.note}</p>}{i.unresolved_source_conflict && <Badge tone="warn">Sources disagree</Badge>}</td>
                <td>{humanize(i.requirement)}{i.applies === "unknown" && <span className="block text-xs">Depends on facts not entered</span>}</td>
                <td><Badge tone={STATE_TONE[i.state]}>{humanize(i.state)}</Badge></td>
                <td className="text-xs">{i.flags.map((f, k) => <p key={k}><Badge tone={f.severity === "warning" ? "warn" : "neutral"}>{humanize(f.code)}</Badge> {f.text}</p>)}
                  {i.documents.map((d) => <button key={d} className="underline" onClick={() => setEditing(d)}>Enter details shown on document</button>)}</td></tr>))}</tbody></table>
        </div>
      ))}
      {editing && (
        <form onSubmit={saveMeta} className="mt-3 grid gap-3 rounded border border-[var(--color-line)] p-3 md:grid-cols-3" aria-label="Document details">
          <Field label="Name exactly as printed" name="m-name"><input id="m-name" name="name_on_document" /></Field>
          <Field label="Date of birth as printed" name="m-dob"><input id="m-dob" name="date_of_birth_on_document" type="date" /></Field>
          <Field label="Expiry date (if any)" name="m-exp"><input id="m-exp" name="expires_on" type="date" /></Field>
          <div className="flex gap-2"><button className="btn btn-primary">Save details</button><button type="button" className="btn btn-secondary" onClick={() => setEditing(null)}>Cancel</button></div>
        </form>
      )}
      <SourceLine url={r.data.source.source_url} title="Reciprocity and civil documents (Pakistan)" fetched={r.data.source.verified_on} />
    </Section>
  );
}
