"""M03 — principal and derivative records."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.cases.models import IMMEDIATE_RELATIVE
from app.cases.service import bump
from app.core import audit
from app.core.db import get_db
from app.core.errors import AppError, bad_request, not_found
from app.family.models import ACCOMPANYING, MARITAL, Applicant

router = APIRouter(prefix="/api/cases/{case_id}/applicants", tags=["family"])


class ApplicantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(pattern="^(principal|derivative)$")
    relationship_to_principal: str = Field(pattern="^(self|spouse|child)$")
    given_name: str = Field(min_length=1, max_length=80)
    family_name: str = Field(min_length=1, max_length=80)
    date_of_birth: date | None = None
    marital_status: str | None = None
    passport_expiry: date | None = None
    accompanying: str = "undecided"

    @model_validator(mode="after")
    def _check(self):
        if (self.role == "principal") != (self.relationship_to_principal == "self"):
            raise ValueError("principal must have relationship 'self'; derivatives must be spouse or child")
        if self.marital_status and self.marital_status not in MARITAL:
            raise ValueError("invalid marital_status")
        if self.accompanying not in ACCOMPANYING:
            raise ValueError("invalid accompanying value")
        if self.date_of_birth and self.date_of_birth > date.today():
            raise ValueError("date_of_birth cannot be in the future")
        if self.date_of_birth and self.date_of_birth.year < 1900:
            raise ValueError("date_of_birth is implausible")
        return self


class ApplicantPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    given_name: str | None = Field(default=None, min_length=1, max_length=80)
    family_name: str | None = Field(default=None, min_length=1, max_length=80)
    date_of_birth: date | None = None
    marital_status: str | None = None
    passport_expiry: date | None = None
    accompanying: str | None = None
    ds260_status: str | None = Field(default=None, pattern="^(not_started|in_progress|submitted_confirmed)$")
    fee_status: str | None = Field(default=None, pattern="^(unknown|unpaid|paid_confirmed)$")


def out(a: Applicant, *, full: bool) -> dict:
    d = {"id": a.id, "role": a.role, "relationship_to_principal": a.relationship_to_principal,
         "given_name": a.given_name, "family_name": a.family_name, "accompanying": a.accompanying,
         "ds260_status": a.ds260_status, "fee_status": a.fee_status, "linked_user": a.user_id is not None}
    if full:
        d |= {"date_of_birth": a.date_of_birth, "marital_status": a.marital_status,
              "passport_expiry": a.passport_expiry}
    return d


def _can_see_full(m, a: Applicant) -> bool:
    # Owners manage the family file; derivatives see only their own sensitive details; sponsors see names only.
    return m.role == "owner" or (m.role == "derivative" and m.applicant_id == a.id)


@router.get("")
def list_applicants(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    _, m = require_case(db, case_id, p.user)
    rows = db.execute(select(Applicant).where(Applicant.case_id == case_id).order_by(Applicant.created_at)).scalars()
    return [out(a, full=_can_see_full(m, a)) for a in rows]


@router.post("", status_code=201)
def add_applicant(case_id: uuid.UUID, body: ApplicantIn, p: Principal = Depends(current_principal),
                  db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user, "edit_family")
    existing = db.execute(select(Applicant).where(Applicant.case_id == case_id)).scalars().all()
    if body.role == "principal" and any(a.role == "principal" for a in existing):
        raise bad_request("case already has a principal applicant", code="principal_exists")
    if body.relationship_to_principal == "spouse" and any(a.relationship_to_principal == "spouse" for a in existing):
        raise bad_request("case already has a spouse derivative", code="spouse_exists")
    if body.role == "derivative" and c.category in IMMEDIATE_RELATIVE:
        raise AppError(422, "derivatives_not_allowed",
                       f"{c.category} is an immediate-relative category; derivatives are not permitted. "
                       "Each family member generally needs a separate petition.")
    if len(existing) >= 20:
        raise AppError(429, "limit_reached", "applicant limit reached")
    a = Applicant(case_id=case_id, **body.model_dump())
    db.add(a)
    db.flush()
    bump(c)
    audit.record(db, "family.applicant_added", actor=p.user, resource_type="applicant", resource_id=a.id,
                 case_id=case_id, meta={"role": a.role})
    from app.finance.service import invalidate_case

    invalidate_case(db, case_id, reason="family_changed")
    return out(a, full=True)


@router.patch("/{applicant_id}")
def patch_applicant(case_id: uuid.UUID, applicant_id: uuid.UUID, body: ApplicantPatch,
                    p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user, "view", allow_archived=False)
    a = db.get(Applicant, applicant_id)
    if a is None or a.case_id != case_id:
        raise not_found("applicant")
    if not (m.role == "owner" or (m.role == "derivative" and m.applicant_id == a.id)):
        raise AppError(403, "forbidden", "you can only edit your own profile")
    data = body.model_dump(exclude_unset=True)
    if "marital_status" in data and data["marital_status"] and data["marital_status"] not in MARITAL:
        raise bad_request("invalid marital_status")
    if "accompanying" in data and data["accompanying"] not in ACCOMPANYING:
        raise bad_request("invalid accompanying value")
    if data.get("date_of_birth") and data["date_of_birth"] > date.today():
        raise bad_request("date_of_birth cannot be in the future")
    for k, v in data.items():
        setattr(a, k, v)
    bump(c)
    audit.record(db, "family.applicant_updated", actor=p.user, resource_type="applicant", resource_id=a.id,
                 case_id=case_id, meta={"fields": sorted(data)})
    from app.finance.service import invalidate_case

    invalidate_case(db, case_id, reason="family_changed")
    return out(a, full=True)


@router.delete("/{applicant_id}")
def delete_applicant(case_id: uuid.UUID, applicant_id: uuid.UUID, confirm: str = "",
                     p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user, "edit_family")
    a = db.get(Applicant, applicant_id)
    if a is None or a.case_id != case_id:
        raise not_found("applicant")
    if confirm != "DELETE":
        raise bad_request("confirm=DELETE is required", code="confirmation_required")
    # Removal is always a deliberate user action; the system never removes derivatives automatically.
    audit.record(db, "family.applicant_removed", actor=p.user, resource_type="applicant", resource_id=a.id,
                 case_id=case_id)
    db.delete(a)
    bump(c)
    from app.finance.service import invalidate_case

    invalidate_case(db, case_id, reason="family_changed")
    return {"status": "deleted"}
