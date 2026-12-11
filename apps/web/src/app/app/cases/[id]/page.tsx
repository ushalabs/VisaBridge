"use client";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { Alert, Badge, ConfirmDialog, Empty, ErrorState, Field, Loading, Section } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { humanize, isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { useCase } from "./CaseContext";

type Step = { key: string; title: string; status: string; group: string; source_url: string | null; note: string | null };
type Action = { key: string; title: string; severity: string; applicant_id: string | null; detail: string | null };
type Event = { id: string; track: string; status: string; occurred_on: string | null; source: string; note: string | null; created_at: string };
type Member = { id: string; display_name: string; role: string };
type Invite = { id: string; email: string; role: string; state: string; expires_at: string };

const STEP_TONE: Record<string, "ok" | "accent" | "neutral"> = { done: "ok", current: "accent", upcoming: "neutral" };
const SEV_TONE: Record<string, "danger" | "warn" | "info"> = { urgent: "danger", warning: "warn", info: "info" };

export default function CaseOverview() {
  const { c, reload } = useCase();
  const router = useRouter();
  const owner = c.my_role === "owner";
  const rm = useLoad<{ supported: boolean; steps: Step[]; pending_actions: Action[] }>(`/api/cases/${c.id}/roadmap`, [c.version]);
  const events = useLoad<Event[]>(`/api/cases/${c.id}/status-events`, [c.version]);
  const members = useLoad<Member[]>(`/api/cases/${c.id}/members`);
  const invites = useLoad<Invite[]>(owner ? `/api/cases/${c.id}/invitations` : null);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const [confirm, setConfirm] = useState<"archive" | "delete" | null>(null);

  async function act(fn: () => Promise<unknown>, ok: string) {
    try { await fn(); setMsg({ tone: "ok", text: ok }); } catch (e) { setMsg({ tone: "danger", text: e instanceof ApiError ? e.message : "Failed" }); }
  }
  async function toggleStep(s: Step) {
    await act(() => api(`/api/cases/${c.id}/action-items/${s.key}`, { method: "PUT", json: { state: s.status === "done" ? "todo" : "done" } }), "Progress saved");
    rm.reload();
  }
  async function addEvent(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    await act(() => api(`/api/cases/${c.id}/status-events`, { method: "POST", json: { track: f.track, status: f.status, occurred_on: f.occurred_on || null, note: f.note || null } }), "Status recorded as user-confirmed");
    form.reset();
    events.reload();
  }
  async function invite(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    await act(() => api(`/api/cases/${c.id}/invitations`, { method: "POST", json: { email: f.get("email"), role: f.get("role"), consent_confirmed: f.get("consent") === "on" } }), "Invitation sent");
    form.reset();
    invites.reload();
  }

  return (
    <>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Section title="Roadmap">
            {rm.loading ? <Loading /> : rm.error ? <ErrorState error={rm.error} onRetry={rm.reload} /> : (
              <ol className="space-y-2">
                {rm.data?.steps.map((s) => (
                  <li key={s.key} className="flex items-start justify-between gap-3 border-b border-[var(--color-line)] pb-2 last:border-0">
                    <div>
                      <p className="font-medium">{s.title}</p>
                      {s.note && <p className="text-xs text-[var(--color-muted)]">{s.note}</p>}
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <Badge tone={STEP_TONE[s.status] ?? "neutral"}>{humanize(s.status)}</Badge>
                      {owner && !c.archived && s.key !== "visa_available" && (
                        <button className="text-xs underline" onClick={() => toggleStep(s)} aria-label={`Mark ${s.title} as ${s.status === "done" ? "not done" : "done"}`}>
                          {s.status === "done" ? "Undo" : "Mark done"}
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            )}
            <p className="mt-3 text-xs text-[var(--color-muted)]">Steps you mark done are recorded as user-confirmed. VisaBridge does not infer official status from a checkbox.</p>
          </Section>
          <Section title="Status history">
            {owner && !c.archived && (
              <form onSubmit={addEvent} className="mb-4 grid gap-3 md:grid-cols-4">
                <Field label="Track" name="track"><select id="track" name="track"><option value="nvc">NVC</option><option value="petition">Petition</option><option value="fees">Fees</option><option value="documents">Documents</option><option value="visa">Visa</option><option value="correspondence">Correspondence</option></select></Field>
                <Field label="Status as shown" name="status"><input id="status" name="status" required maxLength={80} /></Field>
                <Field label="Date" name="occurred_on"><input id="occurred_on" name="occurred_on" type="date" /></Field>
                <div className="flex items-end"><button className="btn btn-secondary">Record</button></div>
              </form>
            )}
            {events.loading ? <Loading /> : !events.data?.length ? <Empty>No status events yet.</Empty> : (
              <table className="table"><thead><tr><th>Date</th><th>Track</th><th>Status</th><th>Source</th></tr></thead>
                <tbody>{events.data.map((e) => <tr key={e.id}><td>{isoDate(e.occurred_on ?? e.created_at)}</td><td>{humanize(e.track)}</td><td>{e.status}</td><td><Badge status={e.source} /></td></tr>)}</tbody></table>
            )}
          </Section>
        </div>
        <div>
          <Section title="Open actions">
            {rm.data?.pending_actions.length ? (
              <ul className="space-y-2">{rm.data.pending_actions.map((a, i) => (
                <li key={a.key + i} className="text-sm"><Badge tone={SEV_TONE[a.severity]}>{humanize(a.severity)}</Badge> <span className="font-medium">{a.title}</span>
                  {a.detail && <p className="text-xs text-[var(--color-muted)]">{a.detail}</p>}</li>))}</ul>
            ) : <Empty>No open actions.</Empty>}
          </Section>
          <Section title="Case details">
            <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
              <dt className="text-[var(--color-muted)]">Priority date</dt><dd>{isoDate(c.priority_date)}</dd>
              <dt className="text-[var(--color-muted)]">Approved</dt><dd>{isoDate(c.approval_date)}</dd>
              <dt className="text-[var(--color-muted)]">Receipt no.</dt><dd>{c.receipt_number_masked ?? "—"}</dd>
              <dt className="text-[var(--color-muted)]">NVC case no.</dt><dd>{c.nvc_case_number_masked ?? "—"}</dd>
              <dt className="text-[var(--color-muted)]">Post</dt><dd>{c.consular_post ?? "—"}</dd>
              <dt className="text-[var(--color-muted)]">Chargeability</dt><dd>{c.chargeability_country ?? "—"}</dd>
              <dt className="text-[var(--color-muted)]">DQ date</dt><dd>{isoDate(c.dq_date)}</dd>
            </dl>
          </Section>
          <Section title="People">
            {members.data?.map((m) => <p key={m.id} className="text-sm">{m.display_name} <Badge>{humanize(m.role)}</Badge>
              {owner && m.role !== "owner" && <button className="ms-2 text-xs underline" onClick={async () => { await act(() => api(`/api/cases/${c.id}/members/${m.id}`, { method: "DELETE" }), "Access revoked"); members.reload(); }}>Revoke</button>}</p>)}
            {owner && !c.archived && (
              <form onSubmit={invite} className="mt-4 grid gap-2 border-t border-[var(--color-line)] pt-3">
                <Field label="Invite by email" name="inv-email"><input id="inv-email" name="email" type="email" required /></Field>
                <Field label="Role" name="inv-role"><select id="inv-role" name="role"><option value="sponsor">Sponsor (own household, private evidence)</option><option value="derivative">Family member</option><option value="collaborator">Collaborator (view only)</option></select></Field>
                <label className="flex gap-2 text-xs"><input type="checkbox" name="consent" /> They agreed to be added and to see case information for their role.</label>
                <button className="btn btn-secondary w-fit">Send invitation</button>
              </form>
            )}
            {invites.data?.filter((i) => i.state === "pending").map((i) => <p key={i.id} className="mt-1 text-xs">Pending: {i.email} ({humanize(i.role)})</p>)}
          </Section>
          {owner && (
            <Section title="Manage case">
              <div className="flex flex-wrap gap-2">
                <button className="btn btn-secondary" onClick={async () => { const d = await api(`/api/cases/${c.id}/export`); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: "application/json" })); a.download = "visabridge-case-export.json"; a.click(); }}>Export</button>
                {c.archived ? <button className="btn btn-secondary" onClick={async () => { await api(`/api/cases/${c.id}/restore`, { method: "POST" }); reload(); }}>Restore</button>
                  : <button className="btn btn-secondary" onClick={() => setConfirm("archive")}>Archive</button>}
                <button className="btn btn-danger" onClick={() => setConfirm("delete")}>Delete</button>
              </div>
            </Section>
          )}
        </div>
      </div>
      <ConfirmDialog open={confirm === "archive"} title="Archive this case?" confirmLabel="Archive" onCancel={() => setConfirm(null)}
        onConfirm={async () => { await api(`/api/cases/${c.id}/archive`, { method: "POST" }); setConfirm(null); reload(); }}
        body="The case becomes read-only until you restore it. Nothing is deleted." />
      <ConfirmDialog open={confirm === "delete"} danger title="Delete this case permanently?" confirmLabel="Delete case" onCancel={() => setConfirm(null)}
        onConfirm={async () => { await api(`/api/cases/${c.id}?confirm=DELETE`, { method: "DELETE" }); router.push("/app"); }}
        body="All family records, finance data, documents and history in this case are removed for everyone. This cannot be undone." />
    </>
  );
}
