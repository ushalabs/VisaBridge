"use client";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { Alert, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

export default function Reset() {
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const token = new URLSearchParams(window.location.search).get("token") ?? "";
    try {
      await api("/api/auth/password/reset", { method: "POST", json: { token, new_password: f.get("password") } });
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Reset failed");
    }
  }
  if (done) return <Alert tone="ok" title="Password updated">All other sessions were signed out. <Link href="/login">Sign in</Link></Alert>;
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-2xl font-semibold">Choose a new password</h1>
      {error && <Alert tone="danger">{error}</Alert>}
      <Field label="New password" name="password" hint="At least 12 characters."><input id="password" name="password" type="password" minLength={12} required autoComplete="new-password" /></Field>
      <button className="btn btn-primary">Update password</button>
    </form>
  );
}
