"""M18 — administration (MFA-enforced). Phase 3 adds official-source imports."""
from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, require_role
from app.core import audit
from app.core.db import get_db
from app.core.errors import AppError, bad_request
from app.forecasting.models import SchedulingObservation
from app.visa_bulletin.service import import_bulletin

router = APIRouter(prefix="/api/admin", tags=["admin"])
ADMIN = require_role("admin", "ops")
MAX_IMPORT = 2 * 1024 * 1024


@router.post("/visa-bulletins/import")
async def import_vb(file: UploadFile = File(...), kind: str = Form(..., pattern="^(html|json)$"),
                    month: str | None = Form(None, pattern=r"^\d{4}-\d{2}$"),
                    provenance: str = Form("official_manual", pattern="^(official_manual|official_import|synthetic)$"),
                    source_url: str | None = Form(None, max_length=500),
                    p: Principal = Depends(ADMIN), db: DbSession = Depends(get_db)):
    raw = await file.read(MAX_IMPORT + 1)
    if len(raw) > MAX_IMPORT:
        raise bad_request("file too large")
    if source_url and not source_url.startswith("https://travel.state.gov/"):
        raise bad_request("source_url must be an official travel.state.gov address")
    m = date.fromisoformat(month + "-01") if month else None
    row, outcome = import_bulletin(db, raw=raw, kind=kind, provenance=provenance, actor_id=p.user.id,
                                   source_url=source_url, month=m)
    audit.record(db, "admin.visa_bulletin_import", actor=p.user, resource_type="visa_bulletin", resource_id=row.id,
                 meta={"outcome": outcome})
    if outcome == "quarantined":
        db.commit()  # keep the quarantine record (and its errors) even though the request fails
        raise AppError(422, "bulletin_quarantined", "the bulletin failed validation and was quarantined", row.errors)
    return {"id": row.id, "month": row.month, "outcome": outcome}


class ObservationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    post: str = Field(min_length=2, max_length=64)
    category: str = Field(pattern="^(F1|F2A|F2B|F3|F4|IR1|CR1|IR2|CR2|IR5)$")
    observed_on: date
    status: str = Field(pattern="^(scheduling|not_scheduling|post_not_operating|unavailable)$")
    dq_month_scheduled: date | None = None
    provenance: str = Field(default="official_manual", pattern="^(official_manual|official_import|synthetic)$")
    notes: str | None = Field(default=None, max_length=500)


@router.post("/scheduling-observations", status_code=201)
def add_observation(body: ObservationIn, p: Principal = Depends(ADMIN), db: DbSession = Depends(get_db)):
    if body.observed_on > date.today():
        raise bad_request("observation date cannot be in the future")
    if body.status == "scheduling" and body.dq_month_scheduled is None:
        raise bad_request("dq_month_scheduled is required when the post is scheduling")
    obs = SchedulingObservation(**body.model_dump() | {"dq_month_scheduled": body.dq_month_scheduled.replace(day=1)
                                                        if body.dq_month_scheduled else None},
                                source_url="https://travel.state.gov/content/travel/en/us-visas/visa-information-resources/iv-wait-times.html",
                                entered_by=p.user.id)
    db.add(obs)
    try:
        db.flush()
    except Exception as e:  # noqa: BLE001 - unique violation
        raise AppError(409, "duplicate_observation", "an observation for this post, class and date already exists") from e
    audit.record(db, "admin.scheduling_observation", actor=p.user, resource_type="observation", resource_id=obs.id)
    return {"id": obs.id}
