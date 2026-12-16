import { PLANS } from "@/lib/plans";

export function PlanCards() {
  return (
    <div className="grid gap-4 md:grid-cols-3">
      {PLANS.map((p) => (
        <div key={p.name} className="panel p-5" data-testid={`plan-${p.name.toLowerCase()}`}>
          <h3 className="text-lg font-semibold">{p.name}</h3>
          <p className="mb-3 text-sm text-[var(--color-slate)]">{p.price}</p>
          <ul className="list-disc space-y-1 ps-5 text-sm">
            {p.items.map((i) => <li key={i}>{i}</li>)}
            {p.planned?.map((i) => <li key={i} className="text-[var(--color-muted)]">{i} <span className="whitespace-nowrap rounded bg-[var(--color-warn-soft)] px-1.5 text-xs font-semibold text-[var(--color-warn)]">Planned</span></li>)}
          </ul>
        </div>
      ))}
    </div>
  );
}
