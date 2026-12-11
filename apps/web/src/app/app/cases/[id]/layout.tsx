"use client";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { CaseNotices } from "@/components/Notices";
import { Badge, ErrorState, Loading } from "@/components/ui";
import { CASE_TABS } from "@/lib/caseTabs";
import { humanize } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useLoad, useSession } from "@/lib/session";
import { CaseCtx, CaseData } from "./CaseContext";

export default function CaseLayout({ children }: { children: React.ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const path = usePathname();
  const { lang } = useSession();
  const { data, error, loading, reload } = useLoad<CaseData>(`/api/cases/${id}`);
  if (loading && !data) return <Loading />;
  if (error || !data) return <ErrorState error={error ?? new Error("Case not found")} />;
  const base = `/app/cases/${id}`;
  return (
    <CaseCtx.Provider value={{ c: data, reload }}>
      <div className="mb-4">
        <p className="text-xs text-[var(--color-muted)]"><Link href="/app">{t(lang, "cases")}</Link> /</p>
        <h1 className="text-2xl font-semibold tracking-tight">{data.title}</h1>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-[var(--color-slate)]">
          <span>{data.category}</span><span aria-hidden>·</span><span>{humanize(data.stage)}</span>
          <Badge status={data.stage_source} />
          {data.archived && <Badge tone="neutral">Archived</Badge>}
          {data.is_synthetic && <Badge tone="accent">Synthetic data</Badge>}
          <span className="text-xs">Your role: {humanize(data.my_role)}</span>
        </p>
      </div>
      <nav aria-label="Case sections" className="mb-6 flex gap-1 overflow-x-auto border-b border-[var(--color-line)]">
        {CASE_TABS.map((tab) => {
          const href = tab.slug ? `${base}/${tab.slug}` : base;
          const active = tab.slug ? path.startsWith(href) : path === base;
          return (
            <Link key={tab.key} href={href} aria-current={active ? "page" : undefined}
              className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm no-underline hover:no-underline ${active ? "border-[var(--color-saffron)] font-semibold text-[var(--color-ink)]" : "border-transparent text-[var(--color-slate)]"}`}>
              {t(lang, tab.key)}
            </Link>
          );
        })}
      </nav>
      <CaseNotices caseId={data.id} />
      {children}
    </CaseCtx.Provider>
  );
}
