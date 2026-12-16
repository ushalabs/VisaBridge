"use client";
import { Alert, Badge, Empty, ErrorState, Loading, Section, SourceLine } from "@/components/ui";
import { humanize, isoDate, monthYear } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { useCase } from "../CaseContext";

type F = { state: string; reasons: string[]; assumptions: string[]; earliest: string | null; central: string | null; latest_estimate: string | null;
  sample_size: number; span_days: number; provenance: string[]; official_source: string; note: string;
  observations: { observed_on: string; status: string; dq_month: string | null; provenance: string }[];
  backtest: { evaluations: number; mean_abs_error_days: number | null; range_coverage: number | null } | null };

export default function Forecast() {
  const { c } = useCase();
  const { data, error, loading, reload } = useLoad<F>(`/api/cases/${c.id}/forecast`, [c.version]);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState error={error} onRetry={reload} />;
  return (
    <>
      {data.provenance.includes("synthetic") && <Alert tone="warn" title="Demonstration data">Scheduling observations here are synthetic, not real embassy data.</Alert>}
      <Section title={`Interview outlook · ${c.consular_post ?? "no post selected"} · ${c.category}`}>
        <p className="mb-2 text-sm">Your documentarily-qualified date: <strong>{isoDate(c.dq_date)}</strong></p>
        {data.state === "range" ? (
          <>
            <p className="text-sm">If the post keeps scheduling at rates seen so far, scheduling for your DQ month could fall between</p>
            <p className="my-2 text-xl font-semibold">{isoDate(data.earliest)} and {isoDate(data.latest_estimate)}</p>
            <p className="text-sm text-[var(--color-muted)]">Middle scenario: {isoDate(data.central)} · based on {data.sample_size} observations over {data.span_days} days.</p>
            {data.backtest?.evaluations ? <p className="mt-1 text-xs text-[var(--color-muted)]">Backtest on past observations: {data.backtest.evaluations} checks, average error {data.backtest.mean_abs_error_days} days, {Math.round((data.backtest.range_coverage ?? 0) * 100)}% inside the range.</p> : null}
          </>
        ) : <Alert tone="info" title={humanize(data.state)}>{data.reasons.join(" ")} No date range is shown.</Alert>}
        <ul className="mt-3 list-disc ps-6 text-xs text-[var(--color-muted)]">{data.assumptions.map((x) => <li key={x}>{x}</li>)}</ul>
        <p className="mt-2 text-xs">{data.note}</p>
        <SourceLine url={data.official_source} title="State Department immigrant visa scheduling status" />
      </Section>
      <Section title="Observations">
        {!data.observations.length ? <Empty>No observations recorded for this post and class.</Empty> : (
          <table className="table"><thead><tr><th>Observed</th><th>Status</th><th>DQ month being scheduled</th><th>Source</th></tr></thead>
            <tbody>{[...data.observations].reverse().map((o) => <tr key={o.observed_on + o.provenance}><td>{isoDate(o.observed_on)}</td><td>{humanize(o.status)}</td><td>{o.dq_month ? monthYear(o.dq_month) : "—"}</td><td><Badge>{humanize(o.provenance)}</Badge></td></tr>)}</tbody></table>
        )}
      </Section>
    </>
  );
}
