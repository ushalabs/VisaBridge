// Runtime same-origin proxy to the API service. Using a route handler (not next.config rewrites) means the
// upstream address comes from the runtime environment, so one image works in Compose, kind and K3s.
import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
const UPSTREAM = process.env.VB_API_INTERNAL_URL ?? "http://localhost:8000";
const FORWARD_REQ = ["cookie", "content-type", "x-csrf-token", "user-agent", "x-request-id", "accept", "x-vb-signature", "x-vb-timestamp"];
const FORWARD_RES = ["content-type", "content-disposition", "x-request-id", "cache-control"];

async function proxy(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const url = `${UPSTREAM}/api/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const headers = new Headers();
  for (const h of FORWARD_REQ) {
    const v = req.headers.get(h);
    if (v) headers.set(h, v);
  }
  // Next's server records the client address in x-forwarded-for; the API trusts it only from configured proxies.
  const xff = req.headers.get("x-forwarded-for");
  if (xff) headers.set("x-forwarded-for", xff);
  const hasBody = !["GET", "HEAD"].includes(req.method);
  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: req.method, headers, body: hasBody ? await req.arrayBuffer() : undefined,
      redirect: "manual", signal: AbortSignal.timeout(60_000),
    });
  } catch {
    return Response.json({ error: { code: "upstream_unavailable", message: "The service is temporarily unavailable", details: null } }, { status: 502 });
  }
  const out = new Headers();
  for (const h of FORWARD_RES) {
    const v = upstream.headers.get(h);
    if (v) out.set(h, v);
  }
  for (const c of upstream.headers.getSetCookie()) out.append("set-cookie", c);
  return new Response(upstream.body, { status: upstream.status, headers: out });
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE };
