"use client";
import { useState } from "react";
import { Alert, Badge, ErrorState, Loading, Section } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { useCase } from "../CaseContext";

type Ov = { tracks: { track: string; label: string; latest: { status: string; occurred_on: string | null; source: string; recorded_at: string } | null }[];
  adapters: { adapter: string; state: string; label?: string; reason: string | null; official_link: string; enabled?: boolean }[];
  visa_availability_note: string; receipt_number_on_file: boolean };

export default function Status() {
  const { c } = useCase();
  const { data, error, loading, reload } = useLoad<Ov>(`/api/cases/${c.id}/status-tracking`, [c.version]);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger" | "warn"; text: string } | null>(null);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState error={error} onRetry={reload} />;
  const uscis = data.adapters.find((a) => a.adapter === "uscis_case_status_api")!;
  async function refresh() {
    try { const r = await api<{ status: string }>(`/api/cases/${c.id}/status-tracking/uscis/refresh`, { method: "POST" }); setMsg({ tone: "ok", text: `USCIS reports: ${r.status}` }); reload(); }
    catch (e) { setMsg({ tone: "warn", text: e instanceof ApiError ? e.message : "Lookup failed" }); }
  }
  return (
    <>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <Section title="Status by track">
        <p className="mb-3 text-sm text-[var(--color-muted)]">Each track is separate. User-confirmed entries are what you recorded from official notices; VisaBridge never shows a status it did not receive or that you did not enter. Record new events on the Overview tab.</p>
        <table className="table"><thead><tr><th>Track</th><th>Latest status</th><th>Date</th><th>Source</th></tr></thead>
          <tbody>{data.tracks.map((t) => <tr key={t.track}><td>{t.label}</td><td>{t.latest?.status ?? <span className="text-[var(--color-muted)]">Nothing recorded</span>}</td>
            <td>{isoDate(t.latest?.occurred_on ?? t.latest?.recorded_at)}</td><td>{t.latest ? <Badge status={t.latest.source} /> : "—"}</td></tr>)}</tbody></table>
        <p className="mt-2 text-xs">{data.visa_availability_note}</p>
      </Section>
      <Section title="Official sources">
        <div className="space-y-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div><p className="font-medium">USCIS Case Status API</p><p className="text-xs text-[var(--color-muted)]">{uscis.reason ?? `Connected (${uscis.state})`}</p></div>
            {uscis.enabled ? <button className="btn btn-secondary" disabled={!data.receipt_number_on_file || c.my_role !== "owner"} onClick={refresh}>Check USCIS status</button>
              : <Badge status="disabled" />}
          </div>
          {data.adapters.filter((a) => a.adapter !== "uscis_case_status_api").map((a) => (
            <div key={a.adapter}><p className="font-medium">{a.label}</p><p className="text-xs text-[var(--color-muted)]">{a.reason}</p>
              <a href={a.official_link} target="_blank" rel="noopener noreferrer" className="text-xs">Open the official page</a></div>))}
          <p className="text-xs"><a href={uscis.official_link} target="_blank" rel="noopener noreferrer">USCIS case status (official site)</a> · VisaBridge never asks for or stores government portal passwords.</p>
        </div>
      </Section>
    </>
  );
}
