"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useState } from "react";
import { Alert, Badge, ConfirmDialog, Empty, ErrorState, Field, Loading, Section, SourceLine } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { determination } from "@/lib/determination";
import { humanize, isoDate, money } from "@/lib/format";
import { useLoad } from "@/lib/session";
import { Applicant, AssessmentOut, Doc, Household } from "@/lib/types";
import { useCase } from "../../CaseContext";
import { TaxEvidence } from "./TaxEvidence";

const tri = (v: boolean | null | undefined) => (v === true ? "yes" : v === false ? "no" : "");
const fromTri = (v: FormDataEntryValue | null) => (v === "yes" ? true : v === "no" ? false : null);

export default function HouseholdPage() {
  const { c } = useCase();
  const { hid } = useParams<{ hid: string }>();
  const base = `/api/cases/${c.id}/finance/households/${hid}`;
  const hh = useLoad<Household>(base);
  const apps = useLoad<Applicant[]>(`/api/cases/${c.id}/applicants`);
  const hist = useLoad<AssessmentOut[]>(`${base}/assessments`);
  const [result, setResult] = useState<AssessmentOut | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger" | "warn"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDel, setConfirmDel] = useState(false);

  async function call(fn: () => Promise<unknown>, ok?: string) {
    setMsg(null);
    try { await fn(); if (ok) setMsg({ tone: "ok", text: ok }); hh.reload(); hist.reload(); setResult(null); return true; }
    catch (e) { setMsg({ tone: "danger", text: e instanceof ApiError ? e.message : "Request failed" }); return false; }
  }
  async function assess() {
    setBusy(true); setMsg(null);
    try { setResult(await api<AssessmentOut>(`${base}/assess`, { method: "POST" })); hist.reload(); }
    catch (e) { setMsg({ tone: "danger", text: e instanceof ApiError ? e.message : "Calculation failed" }); }
    finally { setBusy(false); }
  }

  if (hh.loading) return <Loading />;
  if (hh.error || !hh.data) return <ErrorState error={hh.error} onRetry={hh.reload} />;
  const h = hh.data;
  const current = result ?? (hist.data?.[0]?.status === "current" && hist.data[0].scenarios ? hist.data[0] : null);

  if (h.access === "summary") return (
    <Section title={h.label}>
      <p className="mb-2 text-sm">The sponsor shared a summary. Their documents and figures stay private.</p>
      {h.summary ? <SummaryBlock s={h.summary} /> : <Empty>No current assessment.</Empty>}
    </Section>
  );

  async function saveFacts(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    await call(() => api(base, { method: "PATCH", json: {
      geography: f.get("geography"), sponsor_domicile_us: fromTri(f.get("dom")), sponsor_age_18_plus: fromTri(f.get("age")),
      sponsor_is_usc: fromTri(f.get("usc")), sponsor_active_duty_military: f.get("mil") === "on",
      current_income: f.get("income") || null, current_income_source: f.get("source") || null, income_continuing: fromTri(f.get("cont")),
      vehicles_owned: f.get("vehicles") ? Number(f.get("vehicles")) : null, planning_buffer: f.get("buffer") || null,
    } }), "Saved. Previous results were superseded; run the calculation again.");
  }
  async function saveAssignments(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const ids = new FormData(e.currentTarget).getAll("applicant") as string[];
    await call(() => api(`${base}/assignments`, { method: "PUT", json: { applicant_ids: ids } }), "Covered applicants updated.");
  }
  async function addMember(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget; const f = new FormData(form);
    const ok = await call(() => api(`${base}/members`, { method: "POST", json: {
      label: f.get("label"), relationship: f.get("relationship"), date_of_birth: f.get("dob") || null,
      listed_on_tax_return: f.get("dep") === "on", lives_with_sponsor_6_months: f.get("lives") === "on",
      related_by_birth_marriage_adoption: fromTri(f.get("related")), include_optional: f.get("optional") === "on",
      will_sign_i864a: f.get("i864a") === "on", current_income: f.get("income") || null,
    } }), "Household member added.");
    if (ok) form.reset();
  }
  async function addAsset(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget; const f = new FormData(form);
    const ok = await call(() => api(`${base}/assets`, { method: "POST", json: {
      kind: f.get("kind"), description: f.get("description"), gross_value: f.get("value") || null, liabilities: f.get("liabilities") || "0",
      ownership_share: f.get("share") || "1", currency: f.get("currency") || "USD", fx_rate_to_usd: f.get("fx") || null,
      valuation_date: f.get("vdate") || null, convertible_within_one_year: fromTri(f.get("conv")), has_appraisal: f.get("appraisal") === "on",
      dedupe_key: f.get("dedupe") || null, primary_transport: f.get("primary") === "on",
    } }), "Asset added.");
    if (ok) form.reset();
  }

  return (
    <>
      <p className="mb-2 text-sm"><Link href={`/app/cases/${c.id}/finance`}>← All households</Link></p>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-semibold">{h.label} <Badge>{humanize(h.role)}</Badge></h2>
        <div className="flex gap-2">
          {h.has_sponsor_account && <button className="btn btn-secondary" onClick={() => call(() => api(`${base}/share`, { method: "POST", json: { share: !h.shared_summary } }), h.shared_summary ? "Summary no longer shared." : "Summary shared with the case owner.")}>{h.shared_summary ? "Stop sharing summary" : "Share summary with case owner"}</button>}
          <button className="btn btn-danger" onClick={() => setConfirmDel(true)}>Delete household</button>
        </div>
      </div>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <div className="grid gap-6 xl:grid-cols-2">
        <Section title="Sponsor facts">
          <form onSubmit={saveFacts} className="grid gap-3 md:grid-cols-2" key={h.version}>
            <Field label="Current annual income (USD)" name="income" hint="Current qualifying income, not a past-year average."><input id="income" name="income" inputMode="decimal" defaultValue={h.current_income ?? ""} /></Field>
            <Field label="Income source" name="source"><select id="source" name="source" defaultValue={h.current_income_source ?? ""}><option value="">Select…</option><option value="employment">Employment</option><option value="self_employment">Self-employment</option><option value="retirement">Retirement / pension</option><option value="other">Other</option></select></Field>
            <Field label="Expected to continue?" name="cont"><TriSelect id="cont" value={tri(h.income_continuing)} /></Field>
            <Field label="Location" name="geography"><select id="geography" name="geography" defaultValue={h.geography}><option value="contiguous">48 states, DC, territories</option><option value="alaska">Alaska</option><option value="hawaii">Hawaii</option></select></Field>
            <Field label="Lives (is domiciled) in the US?" name="dom"><TriSelect id="dom" value={tri(h.sponsor_domicile_us)} /></Field>
            <Field label="Sponsor is 18 or older?" name="age"><TriSelect id="age" value={tri(h.sponsor_age_18_plus)} /></Field>
            <Field label="Sponsor is a US citizen?" name="usc"><TriSelect id="usc" value={tri(h.sponsor_is_usc)} /></Field>
            <Field label="Vehicles owned" name="vehicles"><input id="vehicles" name="vehicles" type="number" min={0} defaultValue={h.vehicles_owned ?? ""} /></Field>
            <Field label="Personal planning buffer (optional)" name="buffer" hint="Your own margin. Shown separately; not an official figure."><input id="buffer" name="buffer" inputMode="decimal" defaultValue={h.planning_buffer ?? ""} /></Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" name="mil" defaultChecked={h.sponsor_active_duty_military} /> Active-duty US armed forces</label>
            <div className="md:col-span-2"><button className="btn btn-primary">Save facts</button></div>
          </form>
        </Section>
        <Section title="Applicants this household sponsors">
          <form onSubmit={saveAssignments}>
            {apps.data?.length ? apps.data.map((a) => (
              <label key={a.id} className="flex items-center gap-2 py-1 text-sm">
                <input type="checkbox" name="applicant" value={a.id} defaultChecked={h.assigned_applicant_ids?.includes(a.id)} />
                {a.given_name} {a.family_name} <span className="text-[var(--color-muted)]">({humanize(a.relationship_to_principal)}{a.accompanying === "follow_to_join" ? ", follow-to-join: not counted" : ""})</span>
              </label>)) : <Empty>Add family members first.</Empty>}
            <button className="btn btn-secondary mt-2">Save coverage</button>
          </form>
          <p className="mt-2 text-xs text-[var(--color-muted)]">A joint sponsor may cover only the applicants assigned here. Each applicant can have at most one joint sponsor and a family can use at most two.</p>
        </Section>
      </div>

      <Section title="Household members">
        {h.members?.length ? (
          <div className="overflow-x-auto"><table className="table"><thead><tr><th>Name</th><th>Relationship</th><th>Date of birth</th><th>Basis</th><th className="num">Current income</th><th>I-864A</th><th /></tr></thead>
            <tbody>{h.members.map((m) => (
              <tr key={m.id}><td>{m.label}</td><td>{humanize(m.relationship)}</td><td>{isoDate(m.date_of_birth)}</td>
                <td className="text-xs">{[m.listed_on_tax_return && "tax dependent", m.lives_with_sponsor_6_months && "lived with sponsor 6+ months", m.include_optional && "included (optional)"].filter(Boolean).join(", ") || "—"}</td>
                <td className="num">{money(m.current_income)}</td><td>{m.will_sign_i864a ? "Will sign" : "No"}</td>
                <td><button className="text-xs underline" onClick={() => call(() => api(`${base}/members/${m.id}`, { method: "DELETE" }), "Removed.")}>Remove</button></td></tr>))}</tbody></table></div>
        ) : <Empty>Add the sponsor&apos;s spouse, children under 21, tax dependents and anyone previously sponsored who is still covered.</Empty>}
        <form onSubmit={addMember} className="mt-4 grid gap-3 border-t border-[var(--color-line)] pt-4 md:grid-cols-4">
          <Field label="Name or label" name="m-label"><input id="m-label" name="label" required /></Field>
          <Field label="Relationship" name="m-rel"><select id="m-rel" name="relationship"><option value="spouse">Spouse</option><option value="child">Child</option><option value="tax_dependent">Other tax dependent</option><option value="prior_sponsored">Previously sponsored (still obligated)</option><option value="relative_living">Relative living with sponsor</option></select></Field>
          <Field label="Date of birth" name="m-dob"><input id="m-dob" name="dob" type="date" /></Field>
          <Field label="Current annual income" name="m-income"><input id="m-income" name="income" inputMode="decimal" /></Field>
          <Field label="Related by birth, marriage or adoption?" name="m-related"><TriSelect id="m-related" name="related" value="" /></Field>
          <div className="flex flex-col gap-1 text-sm md:col-span-2">
            <label><input type="checkbox" name="dep" /> Listed as dependent on the most recent tax return</label>
            <label><input type="checkbox" name="lives" /> Has lived with the sponsor for the last 6 months</label>
            <label><input type="checkbox" name="optional" /> Include this optional relative in the household size</label>
            <label><input type="checkbox" name="i864a" /> Has agreed to sign Form I-864A</label>
          </div>
          <div className="flex items-end"><button className="btn btn-secondary">Add member</button></div>
        </form>
      </Section>

      <Section title="Assets">
        {h.assets?.length ? (
          <div className="overflow-x-auto"><table className="table"><thead><tr><th>Asset</th><th>Type</th><th className="num">Value</th><th className="num">Liabilities</th><th>Share</th><th>Valued</th><th>Within 1 year</th><th /></tr></thead>
            <tbody>{h.assets.map((a) => (
              <tr key={a.id}><td>{a.description}</td><td>{humanize(a.kind)}</td><td className="num">{money(a.gross_value, a.currency)}</td><td className="num">{money(a.liabilities, a.currency)}</td>
                <td>{a.ownership_share}</td><td>{isoDate(a.valuation_date)}</td><td>{a.convertible_within_one_year === null ? "Not confirmed" : a.convertible_within_one_year ? "Yes" : "No"}</td>
                <td><button className="text-xs underline" onClick={() => call(() => api(`${base}/assets/${a.id}`, { method: "DELETE" }), "Removed.")}>Remove</button></td></tr>))}</tbody></table></div>
        ) : <Empty>Assets are only needed when income is below the threshold.</Empty>}
        <form onSubmit={addAsset} className="mt-4 grid gap-3 border-t border-[var(--color-line)] pt-4 md:grid-cols-4">
          <Field label="Description" name="a-desc"><input id="a-desc" name="description" required /></Field>
          <Field label="Type" name="a-kind"><select id="a-kind" name="kind"><option value="savings">Savings / checking</option><option value="cd">Certificate of deposit</option><option value="stocks">Stocks</option><option value="bonds">Bonds</option><option value="cash">Cash</option><option value="real_estate_primary">Home (primary residence)</option><option value="real_estate_other">Other real estate</option><option value="vehicle">Vehicle</option><option value="business">Business interest</option><option value="other">Other</option></select></Field>
          <Field label="Value" name="a-value"><input id="a-value" name="value" inputMode="decimal" /></Field>
          <Field label="Liabilities / loans" name="a-liab"><input id="a-liab" name="liabilities" inputMode="decimal" defaultValue="0" /></Field>
          <Field label="Ownership share (0–1)" name="a-share"><input id="a-share" name="share" inputMode="decimal" defaultValue="1" /></Field>
          <Field label="Currency" name="a-cur"><input id="a-cur" name="currency" defaultValue="USD" maxLength={3} /></Field>
          <Field label="Rate to USD (if not USD)" name="a-fx" hint="Your recorded rate; shown in the trace."><input id="a-fx" name="fx" inputMode="decimal" /></Field>
          <Field label="Valuation date" name="a-vdate"><input id="a-vdate" name="vdate" type="date" /></Field>
          <Field label="Convertible to cash within one year?" name="a-conv"><TriSelect id="a-conv" name="conv" value="" /></Field>
          <Field label="Shared asset reference" name="a-dedupe" hint="Use the same reference when two owners list one account."><input id="a-dedupe" name="dedupe" /></Field>
          <div className="flex flex-col gap-1 text-sm"><label><input type="checkbox" name="appraisal" /> Licensed appraisal on file (home)</label><label><input type="checkbox" name="primary" /> Vehicle used as main transport</label></div>
          <div className="flex items-end"><button className="btn btn-secondary">Add asset</button></div>
        </form>
      </Section>

      <TaxEvidence caseId={c.id} hid={hid} onChanged={() => { hh.reload(); hist.reload(); setResult(null); }} />

      <Section title="Calculation" actions={<button className="btn btn-accent" onClick={assess} disabled={busy}>{busy ? "Calculating…" : "Run calculation"}</button>}>
        {!current ? <Empty>{hist.data?.[0]?.status === "superseded" ? `The last result was superseded (${humanize(hist.data[0].superseded_reason ?? "inputs changed")}). Run the calculation again.` : "No calculation yet."}</Empty> : <Results a={current} />}
      </Section>
      <ConfirmDialog open={confirmDel} danger title="Delete this household?" confirmLabel="Delete" onCancel={() => setConfirmDel(false)}
        onConfirm={async () => { await api(`${base}?confirm=DELETE`, { method: "DELETE" }); window.location.assign(`/app/cases/${c.id}/finance`); }}
        body="All members, assets, tax records and calculations for this household are removed." />
    </>
  );
}

function TriSelect({ id, value, name }: { id: string; value: string; name?: string }) {
  return <select id={id} name={name ?? id} defaultValue={value}><option value="">Not confirmed</option><option value="yes">Yes</option><option value="no">No</option></select>;
}

function SummaryBlock({ s }: { s: NonNullable<Household["summary"]> }) {
  const d = determination(s.determination);
  return (
    <dl className="grid grid-cols-2 gap-1 text-sm md:grid-cols-4">
      <dt className="text-[var(--color-muted)]">Outcome</dt><dd><Badge tone={d.tone}>{d.label}</Badge></dd>
      <dt className="text-[var(--color-muted)]">Household size</dt><dd>{s.household_size}</dd>
      <dt className="text-[var(--color-muted)]">Threshold</dt><dd>{money(s.threshold)}</dd>
      <dt className="text-[var(--color-muted)]">Income</dt><dd>{money(s.total_income)}</dd>
    </dl>
  );
}

function Results({ a }: { a: AssessmentOut }) {
  const sc = a.scenarios!;
  const main = sc.with_assets;
  const d = determination(main.determination);
  const order = ["sponsor_income_only", "with_household_contributions", "with_assets"];
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Badge tone={d.tone}>{d.label}</Badge><Badge status={main.status_label} />
        <span className="text-xs text-[var(--color-muted)]">Calculated {isoDate(a.created_at)} for {isoDate(a.evaluation_date)}</span>
      </div>
      <p className="mb-4 text-sm">{d.text}</p>
      <div className="mb-4 overflow-x-auto"><table className="table" aria-label="Scenario comparison">
        <thead><tr><th>Scenario</th><th className="num">Threshold</th><th className="num">Income used</th><th className="num">Shortfall</th><th className="num">Assets needed</th><th className="num">Eligible assets</th><th>Outcome</th></tr></thead>
        <tbody>{order.map((k) => { const s = sc[k]; const sd = determination(s.determination); return (
          <tr key={k}><td>{s.label}</td><td className="num">{money(s.threshold)}</td><td className="num">{money(s.total_income)}</td><td className="num">{money(s.shortfall)}</td>
            <td className="num">{money(s.required_assets)}</td><td className="num">{money(s.eligible_assets)}</td><td><Badge tone={sd.tone}>{sd.label}</Badge></td></tr>); })}</tbody></table></div>
      {main.planning_target && <p className="mb-3 text-sm">Your planning target (threshold + your buffer): <strong>{money(main.planning_target)}</strong>. This is your own figure, not an official requirement.</p>}
      {main.missing.length > 0 && <Alert tone="warn" title="Missing information">{main.missing.map((m) => humanize(m.split(":")[0])).filter((v, i, arr) => arr.indexOf(v) === i).join(", ")}</Alert>}
      {main.review_flags.length > 0 && <Alert tone="warn" title="Needs professional review">{main.review_flags.map((m) => humanize(m.split(":")[0])).join(", ")}</Alert>}
      {(a.follow_to_join_excluded?.length ?? 0) > 0 && <p className="mb-3 text-xs">Follow-to-join applicants are not counted on this affidavit; they generally need a separate one when they apply.</p>}
      <details className="mb-3" open>
        <summary className="cursor-pointer font-semibold">Calculation steps</summary>
        <ol className="mt-2 list-decimal space-y-1 ps-6 text-sm">{main.steps.map((s, i) => (
          <li key={i} className={s.status === "blocked" ? "text-[var(--color-danger)]" : s.status === "warn" ? "text-[var(--color-warn)]" : ""}>
            {s.text}{s.value && <> — <span className="font-mono">{/^\d+(\.\d+)?$/.test(s.value) && s.value.includes(".") ? money(s.value) : s.value}</span></>}</li>))}</ol>
      </details>
      {a.rule_refs.map((r) => <SourceLine key={r.dataset} url={r.source_url} title={`${r.dataset} v${r.version}`} effective={r.effective_from} fetched={r.verified_on} status={r.reviewer_status} />)}
      <p className="mt-2 text-xs text-[var(--color-muted)]">Input fingerprint {a.input_hash.slice(0, 12)} · results are immutable; any change to inputs or rules creates a new calculation.</p>
    </div>
  );
}

export type { Doc };
