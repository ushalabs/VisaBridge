"use client";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { Alert, Field } from "@/components/ui";
import { api, ApiError, fieldErrors } from "@/lib/api";

export default function SignupPage() {
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setErrors({});
    try {
      await api("/api/auth/register", { method: "POST", json: {
        email: f.get("email"), password: f.get("password"), display_name: f.get("display_name"),
        accept_terms: f.get("accept_terms") === "on", terms_version: "2026-12", language: f.get("language") ?? "en",
      } });
      setDone(true);
    } catch (err) {
      const fe = fieldErrors(err);
      if (err instanceof ApiError && err.code === "weak_password") fe.password = err.message;
      else if (err instanceof ApiError && err.code === "terms_required") fe.accept_terms = err.message;
      else if (!Object.keys(fe).length) fe._form = err instanceof Error ? err.message : "Sign up failed";
      setErrors(fe);
    } finally {
      setBusy(false);
    }
  }

  if (done) return (
    <div>
      <h1 className="mb-3 text-2xl font-semibold">Check your email</h1>
      <p>We sent a verification link. Open it to activate your account, then sign in.</p>
      <p className="mt-4"><Link href="/login">Go to sign in</Link></p>
    </div>
  );

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <h1 className="text-2xl font-semibold">Create your account</h1>
      {errors._form && <Alert tone="danger">{errors._form}</Alert>}
      <Field label="Your name" name="display_name" error={errors.display_name}>
        <input id="display_name" name="display_name" required autoComplete="name" aria-invalid={!!errors.display_name} />
      </Field>
      <Field label="Email" name="email" error={errors.email}>
        <input id="email" name="email" type="email" required autoComplete="email" aria-invalid={!!errors.email} />
      </Field>
      <Field label="Password" name="password" error={errors.password} hint="At least 12 characters. A passphrase works well.">
        <input id="password" name="password" type="password" required minLength={12} autoComplete="new-password" aria-invalid={!!errors.password} aria-describedby="password-hint" />
      </Field>
      <Field label="Preferred language" name="language">
        <select id="language" name="language" defaultValue="en">
          <option value="en">English</option><option value="ur">اردو (Urdu)</option><option value="ur-Latn">Roman Urdu</option>
        </select>
      </Field>
      <div className="field">
        <label className="flex items-start gap-2 font-normal">
          <input type="checkbox" name="accept_terms" id="accept_terms" className="mt-1" aria-invalid={!!errors.accept_terms} />
          <span>I accept the terms of service and privacy notice (version 2026-12). I understand VisaBridge is not a law firm or government service.</span>
        </label>
        {errors.accept_terms && <span className="error" role="alert">{errors.accept_terms}</span>}
      </div>
      <button className="btn btn-primary w-full justify-center" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
      <p className="text-sm">Already registered? <Link href="/login">Sign in</Link></p>
    </form>
  );
}
