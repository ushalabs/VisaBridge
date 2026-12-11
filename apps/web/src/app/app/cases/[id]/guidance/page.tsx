"use client";
import { useState } from "react";
import { Alert, Badge, ErrorState, Loading, Section, SourceLine } from "@/components/ui";
import { api } from "@/lib/api";
import { t } from "@/lib/i18n";
import { useLoad, useSession } from "@/lib/session";
import { useCase } from "../CaseContext";

type Page = { slug: string; stage: string; title: string; body: string; summary_ur: string; summary_ur_latn: string;
  links: { label: string; url: string }[]; next_actions: string[]; escalate_when: string[] };
type R = { pages: Page[]; freshness: string; translation_note: string; scope_note: string; source: { source_url: string; verified_on: string; reviewer_status: string } };

export default function Guidance() {
  const { c } = useCase();
  const { lang } = useSession();
  const { data, error, loading, reload } = useLoad<R>("/api/guidance");
  const [thanks, setThanks] = useState<string | null>(null);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState error={error} onRetry={reload} />;
  const ordered = [...data.pages].sort((a, b) => (a.stage === c.stage ? -1 : b.stage === c.stage ? 1 : 0));
  return (
    <>
      <Alert tone="info">{data.scope_note}</Alert>
      {data.freshness === "stale" && <Alert tone="danger">This guidance has not been re-checked recently. Confirm with the official links.</Alert>}
      {ordered.map((p) => (
        <Section key={p.slug} title={p.title} actions={p.stage === c.stage ? <Badge tone="accent">Your current stage</Badge> : undefined}>
          <p className="text-sm">{p.body}</p>
          {lang !== "en" && (
            <div className="mt-3 rounded bg-[var(--color-paper)] p-3 text-sm" dir={lang === "ur" ? "rtl" : "ltr"} lang={lang}>
              <p>{lang === "ur" ? p.summary_ur : p.summary_ur_latn}</p>
              <p className="mt-1 text-xs text-[var(--color-muted)]" dir="ltr">{data.translation_note}</p>
            </div>)}
          <h3 className="mt-3 text-sm font-semibold">Next steps</h3>
          <ul className="list-disc ps-6 text-sm">{p.next_actions.map((x) => <li key={x}>{x}</li>)}</ul>
          <h3 className="mt-3 text-sm font-semibold">Talk to an authorized professional if</h3>
          <ul className="list-disc ps-6 text-sm">{p.escalate_when.map((x) => <li key={x}>{x}</li>)}</ul>
          <p className="mt-2 text-sm">{p.links.map((l) => <a key={l.url} className="me-3" href={l.url} target="_blank" rel="noopener noreferrer">{l.label}</a>)}</p>
          <div className="mt-3 flex items-center gap-2 text-xs">
            {thanks === p.slug ? <span>Thanks for the feedback.</span> : <>Was this helpful?
              <button className="underline" onClick={async () => { await api(`/api/guidance/${p.slug}/feedback`, { method: "POST", json: { helpful: true } }); setThanks(p.slug); }}>Yes</button>
              <button className="underline" onClick={async () => { await api(`/api/guidance/${p.slug}/feedback`, { method: "POST", json: { helpful: false } }); setThanks(p.slug); }}>No</button></>}
          </div>
        </Section>
      ))}
      <SourceLine url={data.source.source_url} title="travel.state.gov" fetched={data.source.verified_on} status={data.source.reviewer_status} />
      <p className="text-xs text-[var(--color-muted)]">{t(lang, "legalNote")}</p>
    </>
  );
}
