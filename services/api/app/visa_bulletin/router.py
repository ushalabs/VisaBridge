"""M07 — Visa Bulletin lookup (read) and case availability."""
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.core.db import get_db
from app.core.errors import bad_request
from app.visa_bulletin import parser as P
from app.visa_bulletin import service
from app.visa_bulletin.models import VisaBulletin

router = APIRouter(prefix="/api", tags=["visa-bulletin"])
SOURCE = "https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html"


@router.get("/visa-bulletin/latest")
def latest(category: str = Query("F4", pattern="^(F1|F2A|F2B|F3|F4)$"), country: str | None = Query(None, pattern="^[A-Z]{2}$"),
           db: DbSession = Depends(get_db)):
    area = P.area_for_country(country)
    out = {"category": category, "area": area, "official_source": SOURCE, "charts": {}}
    for chart in P.CHARTS:
        rows = service.active_bulletins(db, category, area, chart)
        if rows:
            b, c = rows[-1]
            out["charts"][chart] = {"bulletin_month": b.month.isoformat(), "cell": c.as_dict(),
                                    "freshness": service.freshness(b.month, b.provenance)}
        else:
            out["charts"][chart] = {"freshness": service.freshness(None, None)}
    return out


@router.get("/visa-bulletin/history")
def history(category: str = Query("F4", pattern="^(F1|F2A|F2B|F3|F4)$"), country: str | None = Query(None, pattern="^[A-Z]{2}$"),
            chart: str = Query("final_action", pattern="^(final_action|dates_for_filing)$"), db: DbSession = Depends(get_db)):
    return {"category": category, "area": P.area_for_country(country), "chart": chart,
            "series": service.history(db, category, P.area_for_country(country), chart)}


@router.get("/visa-bulletin/imports")
def imports(p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    rows = db.execute(select(VisaBulletin).order_by(VisaBulletin.imported_at.desc()).limit(50)).scalars()
    return [{"id": b.id, "month": b.month, "status": b.status, "provenance": b.provenance, "parser_version": b.parser_version,
             "source_hash": b.source_hash[:16], "imported_at": b.imported_at, "errors": b.errors} for b in rows]


@router.get("/cases/{case_id}/visa-availability")
def case_availability(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user)
    if c.country_code != "US":
        raise bad_request("not supported for this country")
    out = service.availability_for(db, c.category, c.chargeability_country, c.priority_date)
    out["official_source"] = SOURCE
    return out
