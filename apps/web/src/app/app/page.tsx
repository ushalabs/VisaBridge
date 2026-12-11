"use client";
import Link from "next/link";
import { Badge, Empty, ErrorState, Loading, PageHeader } from "@/components/ui";
import { humanize, isoDate } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useLoad, useSession } from "@/lib/session";

type CaseRow = { id: string; title: string; category: string; stage: string; priority_date: string | null; my_role: string; consular_post: string | null; is_synthetic: boolean };

export default function Dashboard() {
  const { user, lang } = useSession();
  const { data, error, loading, reload } = useLoad<{ items: CaseRow[] }>("/api/cases");
  return (
    <>
      <PageHeader title={t(lang, "cases")} subtitle={user && !user.onboarded ? <Link href="/app/onboarding">Complete your profile to tailor guidance</Link> : undefined}
        actions={<Link href="/app/cases/new" className="btn btn-primary no-underline hover:no-underline">{t(lang, "newCase")}</Link>} />
      {loading ? <Loading /> : error ? <ErrorState error={error} onRetry={reload} /> : !data?.items.length ? (
        <Empty>You have no cases yet. Create one to build your roadmap, or accept an invitation from a family member.</Empty>
      ) : (
        <div className="panel overflow-x-auto">
          <table className="table">
            <thead><tr><th>Case</th><th>Category</th><th>Stage</th><th>Priority date</th><th>Post</th><th>Your role</th></tr></thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id}>
                  <td><Link href={`/app/cases/${c.id}`}>{c.title}</Link> {c.is_synthetic && <Badge tone="accent">Synthetic</Badge>}</td>
                  <td>{c.category}</td><td>{humanize(c.stage)}</td><td>{isoDate(c.priority_date)}</td>
                  <td>{c.consular_post ?? "—"}</td><td>{humanize(c.my_role)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
