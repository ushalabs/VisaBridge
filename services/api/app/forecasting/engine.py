"""M08 — conditional interview-timing scenarios from observed scheduling progression (pure, deterministic).

Method: for one post + visa class, take time-ordered observations of the documentarily-qualified (DQ) month
being scheduled. Progression rate = advance of the scheduled DQ month per elapsed calendar day, computed over
consecutive observation pairs. If the case's DQ month is not yet reached, the remaining gap is divided by the
slowest/median/fastest observed rates to give a conditional range. No range is produced when data are
insufficient, stalled, moving backwards, unavailable, or when the visa itself is not available.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from statistics import median

MIN_POINTS = 4
MIN_SPAN_DAYS = 90


@dataclass
class Obs:
    observed_on: date
    status: str
    dq_month: date | None


@dataclass
class Forecast:
    state: str  # within_scheduled_range | range | insufficient_history | stalled | backwards | not_scheduling | visa_not_available | requires_input
    latest: dict | None = None
    earliest: date | None = None
    central: date | None = None
    latest_estimate: date | None = None
    sample_size: int = 0
    span_days: int = 0
    rates_days_per_day: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = self.__dict__.copy()
        for k in ("earliest", "central", "latest_estimate"):
            d[k] = d[k].isoformat() if d[k] else None
        return d


def dedupe(observations: list[Obs]) -> list[Obs]:
    seen: dict[date, Obs] = {}
    for o in sorted(observations, key=lambda o: o.observed_on):
        seen[o.observed_on] = o  # same-day duplicates: keep the last entered
    return list(seen.values())


def forecast(observations: list[Obs], case_dq: date | None, *, visa_available: bool | None, as_of: date) -> Forecast:
    obs = [o for o in dedupe(observations) if o.observed_on <= as_of]  # never use future information
    latest = obs[-1] if obs else None
    f = Forecast(state="insufficient_history", sample_size=len(obs),
                 latest={"observed_on": latest.observed_on.isoformat(), "status": latest.status,
                         "dq_month": latest.dq_month.isoformat() if latest.dq_month else None} if latest else None)
    f.assumptions = ["Assumes the post keeps scheduling at rates within the range observed so far.",
                     "Does not account for policy changes, closures, or individual administrative processing.",
                     "This is a conditional scenario, not an appointment date."]
    if case_dq is None:
        f.state = "requires_input"
        f.reasons.append("Enter the documentarily-qualified (DQ) date to compare against scheduling progress.")
        return f
    if visa_available is False:
        f.state = "visa_not_available"
        f.reasons.append("The priority date is not current under the Final Action Dates chart, so interview "
                         "scheduling for this case cannot start yet.")
        return f
    if latest is None:
        f.reasons.append("No scheduling observations for this post and visa class.")
        return f
    if latest.status in ("not_scheduling", "post_not_operating", "unavailable"):
        f.state = "not_scheduling"
        f.reasons.append(f"Latest observation ({latest.observed_on.isoformat()}): {latest.status.replace('_', ' ')}.")
        return f
    case_month = case_dq.replace(day=1)
    if latest.dq_month and case_month <= latest.dq_month:
        f.state = "within_scheduled_range"
        f.reasons.append("Per the latest observation, the post is scheduling DQ months up to and including yours. "
                         "Scheduling still depends on visa availability and post capacity.")
        return f
    series = [o for o in obs if o.status == "scheduling" and o.dq_month]
    f.sample_size = len(series)
    if len(series) < MIN_POINTS:
        f.reasons.append(f"Only {len(series)} usable observations; at least {MIN_POINTS} are needed.")
        return f
    f.span_days = (series[-1].observed_on - series[0].observed_on).days
    if f.span_days < MIN_SPAN_DAYS:
        f.reasons.append(f"Observations span {f.span_days} days; at least {MIN_SPAN_DAYS} are needed.")
        return f
    rates = []
    for a, b in zip(series, series[1:], strict=False):
        dt = (b.observed_on - a.observed_on).days
        if dt <= 0:
            continue
        rates.append(Fraction((b.dq_month - a.dq_month).days, dt))
    f.rates_days_per_day = [f"{float(r):.3f}" for r in rates]
    if any(r < 0 for r in rates[-2:]):
        f.state = "backwards"
        f.reasons.append("The scheduled DQ month moved backwards recently; no projection is shown.")
        return f
    positive = [r for r in rates if r > 0]
    if not positive or rates[-1] == 0 and (len(rates) < 2 or rates[-2] == 0):
        f.state = "stalled"
        f.reasons.append("Scheduling has not advanced in the recent observations; no projection is shown.")
        return f
    gap = (case_month - series[-1].dq_month).days
    slow, mid, fast = min(positive), Fraction(median(positive)), max(positive)
    base = series[-1].observed_on
    f.earliest = base + timedelta(days=int(gap / fast))
    f.central = base + timedelta(days=int(gap / mid))
    f.latest_estimate = base + timedelta(days=int(gap / slow))
    f.state = "range"
    return f


def backtest(observations: list[Obs], horizon_points: int = 2) -> dict:
    """Walk-forward check: at each cut-off, forecast when a later observed DQ month is reached using only data
    available at that time, then compare with when it was actually observed."""
    obs = [o for o in dedupe(observations) if o.status == "scheduling" and o.dq_month]
    results = []
    for i in range(MIN_POINTS - 1, len(obs) - horizon_points):
        cut = obs[i].observed_on
        target = obs[i + horizon_points]
        fc = forecast(obs[: i + 1], target.dq_month, visa_available=True, as_of=cut)
        if fc.state != "range":
            continue
        err = (fc.central - target.observed_on).days
        inside = fc.earliest <= target.observed_on <= fc.latest_estimate
        results.append({"cutoff": cut.isoformat(), "target_dq_month": target.dq_month.isoformat(),
                        "actual": target.observed_on.isoformat(), "central": fc.central.isoformat(),
                        "error_days": err, "within_range": inside})
    n = len(results)
    return {"evaluations": n, "mean_abs_error_days": round(sum(abs(r["error_days"]) for r in results) / n, 1) if n else None,
            "range_coverage": round(sum(r["within_range"] for r in results) / n, 2) if n else None, "detail": results}
