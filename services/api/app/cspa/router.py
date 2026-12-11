"""M10 — CSPA worksheet per derivative child."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.core import audit
from app.core.db import get_db, utcnow
from app.core.errors import AppError, bad_request, not_found
from app.cspa import engine
from app.cspa.models import CspaWorksheet
from app.family.models import Applicant
from app.policies.registry import RuleUnavailable, get_rule
from app.visa_bulletin import parser as P
from app.visa_bulletin.service import first_current_month, history

router = APIRouter(prefix="/api/cases/{case_id}/applicants/{applicant_id}/cspa", tags=["cspa"])


class CspaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visa_available_override: date | None = None  # user-entered with source note, when no bulletin history covers it
    sought_to_acquire_on: date | None = None
    multiple_petitions: bool = False


def _applicant(db, case_id, applicant_id, user):
    c, m = require_case(db, case_id, user)
    a = db.get(Applicant, applicant_id)
    if a is None or a.case_id != case_id:
        raise not_found("applicant")
    if not (m.role == "owner" or (m.role == "derivative" and m.applicant_id == a.id)):
        raise not_found("applicant")
    return c, a


@router.post("")
def run(case_id: uuid.UUID, applicant_id: uuid.UUID, body: CspaIn, p: Principal = Depends(current_principal),
        db: DbSession = Depends(get_db)):
    c, a = _applicant(db, case_id, applicant_id, p.user)
    if a.role != "derivative" or a.relationship_to_principal != "child":
        raise bad_request("the CSPA worksheet applies to derivative children", code="not_applicable")
    if c.category not in P.CATEGORIES:
        raise bad_request("this worksheet covers family-preference categories only", code="not_applicable")
    try:
        rule = get_rule(db, "us.cspa", utcnow().date())
    except RuleUnavailable as e:
        raise AppError(409, "rule_unavailable", str(e)) from e
    area = P.area_for_country(c.chargeability_country)
    source, avail = None, None
    if c.priority_date:
        first = first_current_month(db, c.category, area, c.priority_date)
        if first:
            avail = max(date.fromisoformat(first), c.approval_date) if c.approval_date else None
            source = "bulletin"
    if body.visa_available_override:
        avail, source = body.visa_available_override, "user_entered"
    retro = False
    if avail:
        retro = any(h["movement"] == "retrogressed" and h["month"] > avail.isoformat()
                    for h in history(db, c.category, area, "final_action"))
    inp = engine.CspaInput(date_of_birth=a.date_of_birth, petition_filed=c.filing_date, petition_approved=c.approval_date,
                           visa_available=avail, visa_available_source=source,
                           sought_to_acquire_on=body.sought_to_acquire_on, marital_status=a.marital_status,
                           retrogression_after_availability=retro, multiple_petitions=body.multiple_petitions,
                           evaluation_date=utcnow().date())
    res = engine.evaluate(inp, rule.payload["sought_to_acquire_window_days"]).to_dict()
    ws = CspaWorksheet(case_id=case_id, applicant_id=a.id, status=res["status"],
                       deadline=date.fromisoformat(res["sought_to_acquire_deadline"]) if res["sought_to_acquire_deadline"] else None,
                       inputs={k: (v.isoformat() if isinstance(v, date) else v) for k, v in inp.__dict__.items()},
                       result=res, rule_ref=rule.ref(), created_by=p.user.id)
    db.add(ws)
    db.flush()
    audit.record(db, "cspa.worksheet", actor=p.user, resource_type="applicant", resource_id=a.id, case_id=case_id,
                 meta={"status": res["status"]})
    return {"id": ws.id, "inputs": ws.inputs, "result": res, "rule_ref": ws.rule_ref, "created_at": ws.created_at}


@router.get("")
def latest(case_id: uuid.UUID, applicant_id: uuid.UUID, p: Principal = Depends(current_principal),
           db: DbSession = Depends(get_db)):
    _applicant(db, case_id, applicant_id, p.user)
    ws = db.execute(select(CspaWorksheet).where(CspaWorksheet.applicant_id == applicant_id)
                    .order_by(CspaWorksheet.created_at.desc()).limit(1)).scalar_one_or_none()
    if ws is None:
        return None
    return {"id": ws.id, "inputs": ws.inputs, "result": ws.result, "rule_ref": ws.rule_ref, "created_at": ws.created_at}
