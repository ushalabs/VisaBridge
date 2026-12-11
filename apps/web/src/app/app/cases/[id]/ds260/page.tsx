"use client";
import { useState } from "react";
import { Alert, Badge, Empty, ErrorState, Loading, Section } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { humanize } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { Applicant } from "@/lib/types";
import { useCase } from "../CaseContext";

type Period = { label: string; start: string; end?: string | null; detail?: string | null };
type WS = { version: number; sections: Record<string, unknown>; issues: { section: string; code: string; text: string }[];
  completion: { sections: Record<string, { label: string; state: string }>; confirmed_count: number; total: number };
  official_instructions: string; notice: string };
const LISTS = ["addresses", "employment", "education", "travel"] as const;

function PeriodEditor({ name, items, onChange }: { name: string; items: Period[]; onChange: (v: Period[]) => void }) {
  const set = (i: number, k: keyof Period, v: string) => onChange(items.map((p, j) => (j === i ? { ...p, [k]: v || null } : p)));
  return (
    <div className="space-y-2">
      {items.map((p, i) => (
        <div key={i} className="grid gap-2 md:grid-cols-4">
          <input aria-label={`${name} ${i + 1} description`} value={p.label} onChange={(e) => set(i, "label", e.target.value)} placeholder="Description (e.g. city, employer)" className="rounded border border-[var(--color-line)] p-2" />
          <input aria-label={`${name} ${i + 1} start`} type="date" value={p.start} onChange={(e) => set(i, "start", e.target.value)} className="rounded border border-[var(--color-line)] p-2" />
          <input aria-label={`${name} ${i + 1} end`} type="date" value={p.end ?? ""} onChange={(e) => set(i, "end", e.target.value)} className="rounded border border-[var(--color-line)] p-2" />
          <button type="button" className="btn btn-secondary" onClick={() => onChange(items.filter((_, j) => j !== i))}>Remove</button>
        </div>
      ))}
      <button type="button" className="btn btn-secondary" onClick={() => onChange([...items, { label: "", start: "" }])}>Add entry</button>
      <p className="text-xs text-[var(--color-muted)]">Leave the end date empty for a current entry.</p>
    </div>
  );
}

function Worksheet({ caseId, a, canEdit }: { caseId: string; a: Applicant; canEdit: boolean }) {
  const base = `/api/cases/${caseId}/applicants/${a.id}/ds260`;
  const ws = useLoad<WS>(base);
  const [draft, setDraft] = useState<Record<string, Period[]> | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  if (ws.loading) return <Loading />;
  if (ws.error || !ws.data) return <ErrorState error={ws.error} onRetry={ws.reload} />;
  const cur: Record<string, Period[]> = draft ?? Object.fromEntries(LISTS.map((k) => [k, (ws.data!.sections[k] as Period[]) ?? []]));
  async function save() {
    try {
      const sections = { ...ws.data!.sections, ...Object.fromEntries(LISTS.map((k) => [k, cur[k].length ? cur[k].filter((p) => p.label && p.start) : null])) };
      ws.setData(await api<WS>(base, { method: "PUT", json: { expected_version: ws.data!.version, sections } }));
      setDraft(null); setMsg({ tone: "ok", text: "Saved." });
    } catch (e) { setMsg({ tone: "danger", text: e instanceof ApiError ? e.message : "Save failed" }); }
  }
  async function confirm(section: string, confirmed: boolean) {
    try { ws.setData(await api<WS>(`${base}/confirm`, { method: "POST", json: { section, confirmed } })); }
    catch (e) { setMsg({ tone: "danger", text: e instanceof ApiError ? e.message : "Failed" }); }
  }
  const comp = ws.data.completion;
  return (
    <Section title={`${a.given_name} ${a.family_name}`} actions={<a className="btn btn-secondary no-underline hover:no-underline" href={`${base}/export`}>Export worksheet</a>}>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <p className="mb-3 text-sm">{comp.confirmed_count} of {comp.total} sections confirmed by you.</p>
      {ws.data.issues.length > 0 && <Alert tone="warn" title="Check these entries"><ul className="list-disc ps-5">{ws.data.issues.map((i, k) => <li key={k}>{i.text}</li>)}</ul></Alert>}
      {LISTS.map((k) => (
        <div key={k} className="mb-5 border-t border-[var(--color-line)] pt-3">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="font-semibold">{comp.sections[k].label} <Badge tone={comp.sections[k].state === "confirmed" ? "info" : "neutral"}>{humanize(comp.sections[k].state)}</Badge></h3>
            {canEdit && comp.sections[k].state !== "empty" && <button className="text-xs underline" onClick={() => confirm(k, comp.sections[k].state !== "confirmed")}>{comp.sections[k].state === "confirmed" ? "Unconfirm" : "I have checked this section"}</button>}
          </div>
          {canEdit ? <PeriodEditor name={k} items={cur[k]} onChange={(v) => setDraft({ ...cur, [k]: v })} />
            : cur[k].length ? <ul className="text-sm">{cur[k].map((p, i) => <li key={i}>{p.label}: {p.start} – {p.end ?? "present"}</li>)}</ul> : <Empty>Nothing entered.</Empty>}
        </div>
      ))}
      {canEdit && <button className="btn btn-primary" onClick={save} disabled={!draft}>Save worksheet</button>}
    </Section>
  );
}

export default function Ds260() {
  const { c } = useCase();
  const apps = useLoad<Applicant[]>(`/api/cases/${c.id}/applicants`, [c.version]);
  if (apps.loading) return <Loading />;
  // Owners see every applicant; a family member sees only their own record (the only one returned with full details).
  const visible = (apps.data ?? []).filter((a) => c.my_role === "owner" || "date_of_birth" in a);
  return (
    <>
      <Alert tone="info" title="Preparation only">Each applicant submits their own DS-260 on the official CEAC site. VisaBridge never submits it, never asks for CEAC passwords, and you should not enter passport or ID numbers here.</Alert>
      {!visible.length ? <Empty>No applicants you can edit.</Empty> : visible.map((a) => <Worksheet key={a.id} caseId={c.id} a={a} canEdit={!c.archived} />)}
    </>
  );
}
