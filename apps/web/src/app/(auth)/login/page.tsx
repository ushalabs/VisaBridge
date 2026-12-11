"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { Alert, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";

export default function LoginPage() {
  const router = useRouter();
  const { refresh } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState<"password" | "mfa">("password");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      if (step === "password") {
        const r = await api<{ mfa_required: boolean; mfa_enrollment_required: boolean }>("/api/auth/login", { method: "POST", json: { email: f.get("email"), password: f.get("password") } });
        if (r.mfa_required) { setStep("mfa"); return; }
        await refresh();
        router.push(r.mfa_enrollment_required ? "/app/account?enroll=mfa" : "/app");
      } else {
        await api("/api/auth/mfa/verify", { method: "POST", json: { code: String(f.get("code") ?? "").trim() } });
        await refresh();
        router.push("/app");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <h1 className="text-2xl font-semibold">{step === "password" ? "Sign in" : "Enter your authentication code"}</h1>
      {error && <Alert tone="danger">{error}</Alert>}
      {step === "password" ? (
        <>
          <Field label="Email" name="email"><input id="email" name="email" type="email" autoComplete="email" required /></Field>
          <Field label="Password" name="password"><input id="password" name="password" type="password" autoComplete="current-password" required /></Field>
        </>
      ) : (
        <Field label="6-digit code from your authenticator app" name="code">
          <input id="code" name="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" required autoFocus />
        </Field>
      )}
      <button className="btn btn-primary w-full justify-center" disabled={busy}>{busy ? "Checking…" : "Continue"}</button>
      <p className="flex justify-between text-sm"><Link href="/forgot-password">Forgot password?</Link><Link href="/signup">Create account</Link></p>
    </form>
  );
}
