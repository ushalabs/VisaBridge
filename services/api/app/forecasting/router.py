import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.core.db import get_db, utcnow
from app.forecasting.service import case_forecast
from app.visa_bulletin.service import availability_for

router = APIRouter(prefix="/api/cases/{case_id}/forecast", tags=["forecast"])


@router.get("")
def get_forecast(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user)
    avail = availability_for(db, c.category, c.chargeability_country, c.priority_date)
    fad = avail.get("charts", {}).get("final_action", {}).get("state")
    visa_available = True if fad == "current" else False if fad in ("not_current", "no_numbers_available") else None
    if not avail.get("supported"):
        visa_available = True  # immediate relatives are not subject to preference cut-offs
    out = case_forecast(db, c.consular_post, c.category, c.dq_date, visa_available, utcnow().date())
    out["visa_availability_state"] = fad
    return out
