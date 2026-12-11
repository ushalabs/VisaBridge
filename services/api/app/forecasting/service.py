from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forecasting.engine import Obs, backtest, forecast
from app.forecasting.models import SchedulingObservation

SOURCE = "https://travel.state.gov/content/travel/en/us-visas/visa-information-resources/iv-wait-times.html"


def observations(db: Session, post: str, category: str) -> list[SchedulingObservation]:
    return list(db.execute(select(SchedulingObservation).where(
        SchedulingObservation.post.ilike(post), SchedulingObservation.category == category)
        .order_by(SchedulingObservation.observed_on)).scalars())


def case_forecast(db: Session, post: str | None, category: str, dq: date | None, visa_available: bool | None,
                  as_of: date) -> dict:
    if not post:
        return {"state": "requires_input", "reasons": ["Select the consular post on the case."], "observations": []}
    rows = observations(db, post, category)
    obs = [Obs(r.observed_on, r.status, r.dq_month_scheduled) for r in rows]
    fc = forecast(obs, dq, visa_available=visa_available, as_of=as_of).to_dict()
    fc["observations"] = [{"observed_on": r.observed_on.isoformat(), "status": r.status,
                           "dq_month": r.dq_month_scheduled.isoformat() if r.dq_month_scheduled else None,
                           "provenance": r.provenance} for r in rows]
    fc["provenance"] = sorted({r.provenance for r in rows})
    fc["backtest"] = backtest(obs) if fc["state"] == "range" else None
    fc["official_source"] = SOURCE
    fc["note"] = ("Interview forecasting is separate from NVC document review timeframes. Embassy scheduling "
                  "observations come from the State Department tool; VisaBridge does not invent post-specific dates.")
    return fc


def seed_synthetic(db: Session, post: str = "Islamabad", category: str = "F4", end: date | None = None) -> int:
    from app.core.db import utcnow

    end = end or utcnow().date()
    dq = date(2024, 3, 1)
    n = 0
    for i in range(10, -1, -1):
        obs_day = end - timedelta(days=30 * i)
        dq = date(dq.year + (dq.month // 12), dq.month % 12 + 1, 1) if i % 4 else dq  # advance ~3 of every 4 months
        db.add(SchedulingObservation(post=post, category=category, observed_on=obs_day, status="scheduling",
                                     dq_month_scheduled=dq, provenance="synthetic", source_url="synthetic://fixture",
                                     notes="Synthetic demo observation — not real embassy data"))
        n += 1
    return n
