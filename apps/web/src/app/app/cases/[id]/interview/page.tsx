"use client";
import { Alert, Badge, ErrorState, Loading, Section, SourceLine } from "@/components/ui";
import { api } from "@/lib/api";
import { humanize } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { useCase } from "../CaseContext";

type Item = { key: string; action_key: string; phase: string; scope: string; title: string; detail?: string; state?: string;
  applicants: { applicant_id: string; name: string; state: string }[] | null };
type R = { items: Item[]; post: string | null; post_instructions: string | null; post_note: string | null; panel_physicians: string;
  notice: string; source: { source_url: string; verified_on: string; reviewer_status: string } };

export default function Interview() {
  const { c } = useCase();
  const { data, error, loading, reload } = useLoad<R>(`/api/cases/${c.id}/interview-prep`);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState error={error} onRetry={reload} />;
  const editable = !c.archived && c.my_role !== "sponsor";
  async function toggle(key: string, done: boolean, applicant_id?: string) {
    await api(`/api/cases/${c.id}/action-items/${key}`, { method: "PUT", json: { state: done ? "todo" : "done", applicant_id: applicant_id ?? null } });
    reload();
  }
  const Check = ({ done, onClick, label }: { done: boolean; onClick: () => void; label: string }) => (
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={done} disabled={!editable} onChange={onClick} aria-label={label} /> {done ? <Badge tone="neutral">Done (your record)</Badge> : "To do"}</label>);
  return (
    <>
      <Alert tone="info">{data.notice}</Alert>
      <Section title={`Embassy instructions${data.post ? ` · ${data.post}` : ""}`}>
        {data.post_instructions ? <a href={data.post_instructions} target="_blank" rel="noopener noreferrer">Official post instructions (travel.state.gov)</a> : <p className="text-sm">{data.post_note}</p>}
        <p className="mt-1 text-sm"><a href={data.panel_physicians} target="_blank" rel="noopener noreferrer">Medical examination and approved panel physicians (official)</a></p>
      </Section>
      {(["before", "after", "arrival"] as const).map((phase) => (
        <Section key={phase} title={phase === "before" ? "Before the interview" : phase === "after" ? "After the interview" : "Travel and arrival"}>
          <ul className="space-y-3">{data.items.filter((i) => i.phase === phase).map((i) => (
            <li key={i.key} className="border-b border-[var(--color-line)] pb-2 last:border-0">
              <p className="font-medium">{i.title}</p>{i.detail && <p className="text-xs text-[var(--color-muted)]">{i.detail}</p>}
              <div className="mt-1 flex flex-wrap gap-4">
                {i.applicants === null ? <Check done={i.state === "done"} label={i.title} onClick={() => toggle(i.action_key, i.state === "done")} />
                  : i.applicants.map((a) => <div key={a.applicant_id} className="flex items-center gap-2 text-sm"><span>{a.name}:</span><Check done={a.state === "done"} label={`${i.title} for ${a.name}`} onClick={() => toggle(i.action_key, a.state === "done", a.applicant_id)} /></div>)}
              </div>
            </li>))}</ul>
        </Section>
      ))}
      <SourceLine url={data.source.source_url} title="travel.state.gov interview preparation" fetched={data.source.verified_on} status={humanize(data.source.reviewer_status)} />
    </>
  );
}
