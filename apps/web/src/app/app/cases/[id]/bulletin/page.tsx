"use client";
import { Alert, Badge, Empty, ErrorState, Loading, Section, SourceLine } from "@/components/ui";
import { humanize, isoDate } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { useCase } from "../CaseContext";

type Cell = { kind: string; cutoff: string | null };
type Chart = { state?: string; bulletin_month?: string; cell?: Cell; days_behind_cutoff?: number;
  freshness: { state: string; note: string | null; provenance?: string | null; bulletin_age_days?: number } };
type Avail = { supported: boolean; category: string; area: string; priority_date: string | null; note: string;
  charts: Record<string, Chart>; first_current_final_action?: string | null; retrogression_seen?: boolean; official_source: string };
type Hist = { series: { month: string; kind: string; cutoff: string | null; movement: string | null; days_moved: number | null; provenance: string }[] };

const AREA = { ALL: "All chargeability areas except those listed", CN: "China (mainland-born)", IN: "India", MX: "Mexico", PH: "Philippines" } as Record<string, string>;
const cellText = (c?: Cell) => !c ? "—" : c.kind === "current" ? "C (current)" : c.kind === "unavailable" ? "U (no numbers available)" : isoDate(c.cutoff);
const STATE: Record<string, { label: string; tone: "info" | "warn" | "neutral" | "danger" }> = {
  current: { label: "Priority date is current", tone: "info" }, not_current: { label: "Not yet current", tone: "warn" },
  no_numbers_available: { label: "No visa numbers available", tone: "danger" }, requires_input: { label: "Add priority date", tone: "warn" },
  unavailable: { label: "No bulletin imported", tone: "neutral" },
};

export default function Bulletin() {
  const { c } = useCase();
  const a = useLoad<Avail>(`/api/cases/${c.id}/visa-availability`, [c.version]);
  const h = useLoad<Hist>(`/api/visa-bulletin/history?category=${c.category}${c.chargeability_country ? `&country=${c.chargeability_country}` : ""}`);
  if (a.loading) return <Loading />;
  if (a.error || !a.data) return <ErrorState error={a.error} onRetry={a.reload} />;
  if (!a.data.supported) return <Alert tone="info">{a.data.note}</Alert>;
  const synthetic = Object.values(a.data.charts).some((x) => x.freshness?.provenance === "synthetic");
  return (
    <>
      {synthetic && <Alert tone="warn" title="Demonstration data">This environment uses synthetic bulletin data, not official figures. Check the official Visa Bulletin before relying on any date.</Alert>}
      <Section title={`${a.data.category} · ${AREA[a.data.area]}`}>
        <p className="mb-3 text-sm">Your priority date: <strong>{isoDate(a.data.priority_date)}</strong></p>
        <div className="grid gap-4 md:grid-cols-2">
          {(["final_action", "dates_for_filing"] as const).map((k) => { const ch = a.data!.charts[k]; const st = STATE[ch.state ?? "unavailable"]; return (
            <div key={k} className="rounded-md border border-[var(--color-line)] p-4">
              <h3 className="font-semibold">{k === "final_action" ? "Final Action Dates" : "Dates for Filing"}</h3>
              <p className="text-xs text-[var(--color-muted)]">{ch.bulletin_month ? `Bulletin for ${isoDate(ch.bulletin_month).slice(3)}` : "No bulletin"}</p>
              <p className="my-2 text-lg">{cellText(ch.cell)}</p>
              <Badge tone={st.tone}>{st.label}</Badge>
              {ch.days_behind_cutoff !== undefined && <p className="mt-2 text-xs">Your date is {ch.days_behind_cutoff} days on or after the cut-off. A date is current only when it is earlier than the cut-off.</p>}
              {ch.freshness?.state === "stale" && <p className="mt-2 text-xs text-[var(--color-danger)]">{ch.freshness.note}</p>}
            </div>); })}
        </div>
        <p className="mt-3 text-sm">{a.data.note}</p>
        {a.data.first_current_final_action && <p className="mt-1 text-sm">First bulletin in history where your date was current (Final Action): {isoDate(a.data.first_current_final_action)}.</p>}
        {a.data.retrogression_seen && <Alert tone="warn">This category has retrogressed at least once in the imported history.</Alert>}
        <SourceLine url={a.data.official_source} title="travel.state.gov Visa Bulletin" />
      </Section>
      <Section title="History (Final Action Dates)">
        {!h.data?.series.length ? <Empty>No history imported.</Empty> : (
          <div className="overflow-x-auto"><table className="table"><thead><tr><th>Bulletin</th><th>Cut-off</th><th>Movement</th><th>Source</th></tr></thead>
            <tbody>{[...h.data.series].reverse().map((s) => (
              <tr key={s.month}><td>{isoDate(s.month).slice(3)}</td><td>{cellText({ kind: s.kind, cutoff: s.cutoff })}</td>
                <td>{s.movement ? <Badge tone={s.movement === "retrogressed" ? "danger" : "neutral"}>{humanize(s.movement)}{s.days_moved ? ` (${s.days_moved > 0 ? "+" : ""}${s.days_moved} days)` : ""}</Badge> : "—"}</td>
                <td>{s.provenance === "synthetic" ? "Synthetic" : "Official"}</td></tr>))}</tbody></table></div>
        )}
      </Section>
    </>
  );
}
