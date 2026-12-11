// Same-origin API client. Handles the CSRF double-submit token and the uniform error contract.
export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const m = document.cookie.split("; ").find((c) => c.startsWith(name + "="));
  return m ? decodeURIComponent(m.split("=")[1]) : null;
}

async function ensureCsrf(): Promise<string> {
  let tok = readCookie("vb_csrf");
  if (!tok) {
    const r = await fetch("/api/auth/csrf", { credentials: "same-origin" });
    tok = (await r.json()).csrf_token as string;
  }
  return tok;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.json !== undefined) headers.set("content-type", "application/json");
  if (!["GET", "HEAD"].includes(method)) headers.set("x-csrf-token", await ensureCsrf());
  const res = await fetch(path, {
    ...init,
    method,
    headers,
    credentials: "same-origin",
    body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
  });
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") ?? "";
  const body = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const e = (body as { error?: { code: string; message: string; details?: unknown } })?.error;
    throw new ApiError(res.status, e?.code ?? "http_error", e?.message ?? res.statusText, e?.details);
  }
  return body as T;
}

/** Map a validation error from the API onto field names. */
export function fieldErrors(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError) || err.code !== "validation_error" || !Array.isArray(err.details)) return {};
  const out: Record<string, string> = {};
  for (const d of err.details as { loc: string[]; msg: string }[]) {
    const field = d.loc[d.loc.length - 1];
    out[field === "body" ? "_form" : field] = d.msg.replace(/^Value error, /, "");
  }
  return out;
}
