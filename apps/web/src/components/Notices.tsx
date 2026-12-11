"use client";
import { Alert } from "@/components/ui";
import { useLoad } from "@/lib/session";

type N = { key: string; severity: string; title: string; body: string; current_status: string; sources: string[] };

export function CaseNotices({ caseId }: { caseId: string }) {
  const { data } = useLoad<{ notices: N[] }>(`/api/cases/${caseId}/notices`);
  if (!data?.notices.length) return null;
  return (
    <>
      {data.notices.map((n) => (
        <Alert key={n.key} tone={n.severity === "urgent" ? "danger" : "warn"} title={n.title}>
          <p>{n.body}</p>
          <p className="mt-1 text-xs">Current status: {n.current_status}. Sources: {n.sources.map((s, i) => <span key={s}>{i > 0 && ", "}<a href={s} target="_blank" rel="noopener noreferrer">{new URL(s).hostname}</a></span>)}</p>
        </Alert>
      ))}
    </>
  );
}
