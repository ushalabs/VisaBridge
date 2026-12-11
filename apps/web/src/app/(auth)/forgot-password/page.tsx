"use client";
import { FormEvent, useState } from "react";
import { Alert, Field } from "@/components/ui";
import { api } from "@/lib/api";

export default function Forgot() {
  const [sent, setSent] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    await api("/api/auth/password/forgot", { method: "POST", json: { email: f.get("email") } }).catch(() => {});
    setSent(true);
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-2xl font-semibold">Reset your password</h1>
      {sent ? <Alert>If an account exists for that address, a reset link has been sent. It expires in one hour.</Alert> : (
        <>
          <Field label="Email" name="email"><input id="email" name="email" type="email" required autoComplete="email" /></Field>
          <button className="btn btn-primary">Send reset link</button>
        </>
      )}
    </form>
  );
}
