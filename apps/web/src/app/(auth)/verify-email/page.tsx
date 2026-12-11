"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Alert, Loading } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

export default function VerifyEmail() {
  const [state, setState] = useState<"working" | "ok" | "error">("working");
  const [msg, setMsg] = useState("");
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token") ?? "";
    api("/api/auth/verify-email", { method: "POST", json: { token } })
      .then(() => setState("ok"))
      .catch((e) => { setState("error"); setMsg(e instanceof ApiError ? e.message : "Verification failed"); });
  }, []);
  if (state === "working") return <Loading label="Verifying your email…" />;
  if (state === "error") return <Alert tone="danger" title="Could not verify">{msg}. Request a new link from the sign-in page.</Alert>;
  return (
    <div>
      <h1 className="mb-3 text-2xl font-semibold">Email verified</h1>
      <p>Your account is active.</p>
      <p className="mt-4"><Link href="/login" className="btn btn-primary no-underline hover:no-underline">Sign in</Link></p>
    </div>
  );
}
