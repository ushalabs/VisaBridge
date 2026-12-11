"use client";
import Link from "next/link";
import { Badge, Empty, ErrorState, Loading, PageHeader, Section } from "@/components/ui";
import { api } from "@/lib/api";
import { humanize, isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";

type N = { id: string; kind: string; severity: string; title: string; body: string; link: string | null; read: boolean; created_at: string };
type P = { kind: string; in_app: boolean; email: boolean; critical: boolean };

export default function Notifications() {
  const inbox = useLoad<{ items: N[]; unread: number }>("/api/notifications");
  const prefs = useLoad<P[]>("/api/notifications/preferences");
  async function setPref(p: P) { await api("/api/notifications/preferences", { method: "PUT", json: p }); prefs.reload(); }
  return (
    <>
      <PageHeader title="Notifications" subtitle={inbox.data ? `${inbox.data.unread} unread` : undefined}
        actions={<button className="btn btn-secondary" onClick={async () => { await api("/api/notifications/read-all", { method: "POST" }); inbox.reload(); }}>Mark all read</button>} />
      <Section title="Inbox">
        {inbox.loading ? <Loading /> : inbox.error ? <ErrorState error={inbox.error} onRetry={inbox.reload} /> : !inbox.data?.items.length ? <Empty>No notifications yet.</Empty> : (
          <ul className="divide-y divide-[var(--color-line)]">{inbox.data.items.map((n) => (
            <li key={n.id} className={`py-3 ${n.read ? "opacity-70" : ""}`}>
              <div className="flex flex-wrap items-center gap-2"><Badge tone={n.severity === "urgent" ? "danger" : n.severity === "warning" ? "warn" : "neutral"}>{humanize(n.kind)}</Badge>
                <span className="font-medium">{n.title}</span><span className="text-xs text-[var(--color-muted)]">{isoDate(n.created_at)}</span></div>
              <p className="text-sm">{n.body}</p>
              <div className="flex gap-3 text-xs">{n.link && <Link href={n.link}>Open</Link>}{!n.read && <button className="underline" onClick={async () => { await api(`/api/notifications/${n.id}/read`, { method: "POST" }); inbox.reload(); }}>Mark read</button>}</div>
            </li>))}</ul>
        )}
      </Section>
      <Section title="Preferences">
        <p className="mb-2 text-xs text-[var(--color-muted)]">Emails never include case details — only a prompt to sign in. Deadline, expiry, policy and stale-data alerts always appear in the app on every plan.</p>
        <table className="table"><thead><tr><th>Type</th><th>In app</th><th>Email</th></tr></thead>
          <tbody>{prefs.data?.map((p) => (
            <tr key={p.kind}><td>{humanize(p.kind)}</td>
              <td><input type="checkbox" aria-label={`${p.kind} in app`} checked={p.in_app} disabled={p.critical} onChange={() => setPref({ ...p, in_app: !p.in_app })} /></td>
              <td><input type="checkbox" aria-label={`${p.kind} email`} checked={p.email} onChange={() => setPref({ ...p, email: !p.email })} /></td></tr>))}</tbody></table>
      </Section>
    </>
  );
}
