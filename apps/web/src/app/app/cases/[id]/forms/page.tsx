"use client";
import { Badge, ErrorState, Loading, Section } from "@/components/ui";
import { isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";

type Form = { code: string; title: string; agency: string; url: string; edition: string; purpose: string; evidence: string[];
  notes?: string[]; verified_on: string; freshness: string; scope_note: string; edition_required_from?: string };

export default function Forms() {
  const { data, error, loading, reload } = useLoad<Form[]>("/api/forms");
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState error={error} onRetry={reload} />;
  return (
    <>
      <p className="mb-4 text-sm text-[var(--color-slate)]">{data[0]?.scope_note}</p>
      {data.map((f) => (
        <Section key={f.code} title={`${f.code} — ${f.title}`} actions={<Badge tone={f.freshness === "stale" ? "danger" : "neutral"}>{f.freshness === "stale" ? "Needs re-check" : `Checked ${isoDate(f.verified_on)}`}</Badge>}>
          <p className="text-sm">{f.purpose}</p>
          <p className="mt-2 text-sm"><span className="font-semibold">Edition:</span> {f.edition}{f.edition_required_from && ` (required from ${isoDate(f.edition_required_from)})`} · {f.agency}</p>
          {f.evidence.length > 0 && <><p className="mt-2 text-sm font-semibold">Typical supporting evidence</p><ul className="list-disc ps-6 text-sm">{f.evidence.map((e) => <li key={e}>{e}</li>)}</ul></>}
          {f.notes?.map((n) => <p key={n} className="mt-2 text-xs text-[var(--color-muted)]">{n}</p>)}
          <p className="mt-2 text-sm"><a href={f.url} target="_blank" rel="noopener noreferrer">Official page</a></p>
        </Section>
      ))}
    </>
  );
}
