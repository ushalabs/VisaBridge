"use client";
import { FormEvent, useState } from "react";
import { Alert, Badge, Field, PageHeader, Section } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { humanize, isoDate, monthYear } from "@/lib/format";
import { useLoad, useSession } from "@/lib/session";

type Imp = { id: string; month: string | null; status: string; provenance: string; imported_at: string; errors: string[] | null };

export default function Admin() {
  const { user } = useSession();
  const imports = useLoad<Imp[]>("/api/visa-bulletin/imports");
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  if (!user?.roles.some((r) => r === "admin" || r === "ops")) return <Alert tone="danger">Administrator access is required.</Alert>;

  async function importVb(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      const r = await api<{ outcome: string }>("/api/admin/visa-bulletins/import", { method: "POST", body: fd });
      setMsg({ tone: "ok", text: `Bulletin ${r.outcome}.` }); imports.reload();
    } catch (x) {
      const det = x instanceof ApiError && Array.isArray(x.details) ? ` ${(x.details as string[]).slice(0, 3).join("; ")}` : "";
      setMsg({ tone: "danger", text: (x instanceof ApiError ? x.message : "Import failed") + det }); imports.reload();
    }
  }
  async function addObs(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    try {
      await api("/api/admin/scheduling-observations", { method: "POST", json: { ...f, dq_month_scheduled: f.dq_month_scheduled ? `${f.dq_month_scheduled}-01` : null, notes: f.notes || null } });
      setMsg({ tone: "ok", text: "Observation recorded." });
    } catch (x) { setMsg({ tone: "danger", text: x instanceof ApiError ? x.message : "Failed" }); }
  }
  return (
    <>
      <PageHeader title="Administration" subtitle="Official-source imports. Every action is audited." />
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <Section title="Import a Visa Bulletin">
        <form onSubmit={importVb} className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <div className="sm:col-span-2 xl:col-span-1"><Field label="File (saved HTML page or JSON transcription)" name="vb-file"><input id="vb-file" name="file" type="file" required /></Field></div>
          <Field label="Format" name="vb-kind"><select id="vb-kind" name="kind"><option value="html">HTML</option><option value="json">JSON</option></select></Field>
          <Field label="Month (if not in file)" name="vb-month"><input id="vb-month" name="month" type="month" /></Field>
          <Field label="Provenance" name="vb-prov"><select id="vb-prov" name="provenance"><option value="official_manual">Official (saved by me)</option><option value="synthetic">Synthetic test data</option></select></Field>
          <div className="sm:col-span-2"><Field label="Official URL" name="vb-url"><input id="vb-url" name="source_url" placeholder="https://travel.state.gov/…" /></Field></div>
          <div className="flex items-end"><button className="btn btn-primary">Validate and import</button></div>
        </form>
        <p className="mt-2 text-xs text-[var(--color-muted)]">Invalid files are quarantined and never replace the current bulletin.</p>
        <table className="table mt-4"><thead><tr><th>Imported</th><th>Month</th><th>Status</th><th>Provenance</th><th>Errors</th></tr></thead>
          <tbody>{imports.data?.slice(0, 15).map((i) => <tr key={i.id}><td>{isoDate(i.imported_at)}</td><td>{i.month ? monthYear(i.month) : "—"}</td>
            <td><Badge tone={i.status === "quarantined" ? "danger" : i.status === "active" ? "info" : "neutral"}>{humanize(i.status)}</Badge></td><td>{humanize(i.provenance)}</td><td className="text-xs">{i.errors?.slice(0, 2).join("; ")}</td></tr>)}</tbody></table>
      </Section>
      <Section title="Record a scheduling observation">
        <form onSubmit={addObs} className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <Field label="Post" name="o-post"><input id="o-post" name="post" defaultValue="Islamabad" required /></Field>
          <Field label="Visa class" name="o-cat"><input id="o-cat" name="category" defaultValue="F4" required /></Field>
          <Field label="Observed on" name="o-date"><input id="o-date" name="observed_on" type="date" required /></Field>
          <Field label="Status" name="o-status"><select id="o-status" name="status"><option value="scheduling">Scheduling</option><option value="not_scheduling">Not scheduling</option><option value="post_not_operating">Post not operating</option><option value="unavailable">Unavailable</option></select></Field>
          <Field label="DQ month being scheduled" name="o-dq"><input id="o-dq" name="dq_month_scheduled" type="month" /></Field>
          <Field label="Provenance" name="o-prov"><select id="o-prov" name="provenance"><option value="official_manual">Official (read by me)</option><option value="synthetic">Synthetic</option></select></Field>
          <div className="sm:col-span-2"><Field label="Notes" name="o-notes"><input id="o-notes" name="notes" /></Field></div>
          <div className="flex items-end"><button className="btn btn-secondary">Record</button></div>
        </form>
      </Section>
    </>
  );
}
