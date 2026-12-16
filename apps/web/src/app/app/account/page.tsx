"use client";
import { QRCodeSVG } from "qrcode.react";
import { FormEvent, useState } from "react";
import { Alert, Badge, ConfirmDialog, ErrorState, Field, Loading, PageHeader, Section } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { isoDate } from "@/lib/format";
import { useLoad, useSession } from "@/lib/session";

type Sess = { id: string; created_at: string; last_seen_at: string; current: boolean; user_agent: string | null };

export default function Account() {
  const { user, refresh } = useSession();
  const sessions = useLoad<Sess[]>("/api/auth/sessions");
  const [enroll, setEnroll] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deletePw, setDeletePw] = useState("");

  async function startEnroll() {
    setEnroll(await api("/api/auth/mfa/enroll", { method: "POST" }));
  }
  async function activate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code") ?? "");
    try {
      await api("/api/auth/mfa/activate", { method: "POST", json: { code } });
      setEnroll(null);
      setMsg({ tone: "ok", text: "Two-step verification is on." });
      await refresh();
    } catch (err) {
      setMsg({ tone: "danger", text: err instanceof ApiError ? err.message : "Could not activate" });
    }
  }
  async function exportData() {
    const data = await api("/api/me/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "visabridge-account-export.json";
    a.click();
    URL.revokeObjectURL(a.href);
  }
  async function deleteAccount() {
    try {
      await api("/api/me/delete", { method: "POST", json: { password: deletePw } });
      window.location.href = "/";
    } catch (err) {
      setConfirmDelete(false);
      setMsg({ tone: "danger", text: err instanceof ApiError ? err.message : "Deletion failed" });
    }
  }

  if (!user) return <Loading />;
  return (
    <>
      <PageHeader title="Account" subtitle={user.email} />
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <Section title="Two-step verification">
        {user.mfa_enabled ? <p><Badge tone="ok">On</Badge> An authenticator code is required when you sign in.</p> : enroll ? (
          <form onSubmit={activate} className="grid max-w-md gap-3">
            <p className="text-sm">Scan this QR code with an authenticator app, then enter the 6-digit code it shows.</p>
            {/* Rendered locally as SVG from the otpauth URI; the secret is never sent to a third-party QR service. */}
            <div className="w-fit rounded border border-[var(--color-line)] bg-white p-3" data-testid="mfa-qr">
              <QRCodeSVG value={enroll.otpauth_uri} size={192} level="M" marginSize={0} title="Authenticator setup QR code" />
            </div>
            <details className="text-sm">
              <summary className="cursor-pointer">Can&apos;t scan? Enter the key manually</summary>
              <code className="mt-2 block break-all rounded bg-[var(--color-paper)] p-2 text-sm" data-testid="mfa-secret">{enroll.secret}</code>
            </details>
            <Field label="Code" name="code"><input id="code" name="code" inputMode="numeric" pattern="\d{6}" required /></Field>
            <button className="btn btn-primary w-fit">Turn on</button>
          </form>
        ) : (
          <>
            {user.roles.length > 0 && <Alert tone="warn">Your role ({user.roles.join(", ")}) requires two-step verification before you can use privileged features.</Alert>}
            <button className="btn btn-secondary" onClick={startEnroll}>Set up authenticator app</button>
          </>
        )}
      </Section>
      <Section title="Signed-in sessions">
        {sessions.loading ? <Loading /> : sessions.error ? <ErrorState error={sessions.error} onRetry={sessions.reload} /> : (
          <table className="table"><thead><tr><th>Started</th><th>Last active</th><th>Device</th><th /></tr></thead>
            <tbody>{sessions.data?.map((s) => (
              <tr key={s.id}><td>{isoDate(s.created_at)}</td><td>{isoDate(s.last_seen_at)}</td>
                <td className="max-w-xs truncate">{s.user_agent ?? "—"} {s.current && <Badge tone="info">This device</Badge>}</td>
                <td>{!s.current && <button className="btn btn-secondary" onClick={async () => { await api(`/api/auth/sessions/${s.id}`, { method: "DELETE" }); sessions.reload(); }}>Sign out</button>}</td></tr>
            ))}</tbody></table>
        )}
      </Section>
      <Section title="Your data">
        <p className="mb-3 text-sm">Download everything you own, or permanently delete your account and the cases you own. Cases you were invited to are not deleted; your access to them ends.</p>
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-secondary" onClick={exportData}>Download my data</button>
          <button className="btn btn-danger" onClick={() => setConfirmDelete(true)}>Delete account</button>
        </div>
      </Section>
      <ConfirmDialog open={confirmDelete} danger title="Delete your account?" confirmLabel="Delete permanently"
        onCancel={() => setConfirmDelete(false)} onConfirm={deleteAccount}
        body={<><p className="mb-2">This removes your account and every case you own. It cannot be undone.</p>
          <Field label="Confirm with your password" name="delete-pw"><input id="delete-pw" type="password" value={deletePw} onChange={(e) => setDeletePw(e.target.value)} /></Field></>} />
    </>
  );
}
