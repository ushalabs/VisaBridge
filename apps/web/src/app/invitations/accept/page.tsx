"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { PublicHeader } from "@/components/PublicHeader";
import { Alert } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function AcceptInvitation() {
  const { user, loading } = useSession();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  async function accept() {
    const token = new URLSearchParams(window.location.search).get("token") ?? "";
    try {
      const r = await api<{ case_id: string }>("/api/invitations/accept", { method: "POST", json: { token } });
      router.push(`/app/cases/${r.case_id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not accept invitation");
    }
  }
  return (
    <>
      <PublicHeader />
      <main id="main" className="mx-auto max-w-md px-4 py-12">
        <h1 className="mb-3 text-2xl font-semibold">Case invitation</h1>
        {error && <Alert tone="danger">{error}</Alert>}
        {loading ? null : user ? (
          <>
            <p className="mb-4 text-sm">You are signed in as {user.email}. Accepting gives you access limited to your role on the case. Your own financial documents stay private unless you share them.</p>
            <button className="btn btn-primary" onClick={accept}>Accept invitation</button>
          </>
        ) : (
          <p>Sign in or create an account with the invited email address, then open this link again. <Link href="/login">Sign in</Link></p>
        )}
      </main>
    </>
  );
}
