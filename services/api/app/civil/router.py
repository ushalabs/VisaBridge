import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.civil.audit import audit_applicant
from app.core.db import get_db, utcnow
from app.core.errors import AppError
from app.documents.models import Document
from app.documents.service import can_view
from app.family.models import Applicant
from app.policies.registry import RuleUnavailable, get_rule

router = APIRouter(prefix="/api/cases/{case_id}/civil-documents", tags=["civil-documents"])


@router.get("/audit")
def audit(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user)
    country = (c.chargeability_country or "").upper()
    try:
        rule = get_rule(db, f"us.civil_docs.{country}", utcnow().date())
    except RuleUnavailable as e:
        raise AppError(404, "checklist_unavailable",
                       f"No verified civil-document checklist for {country or 'this country'} yet; use the official reciprocity page.") from e
    today = utcnow().date()
    apps = db.execute(select(Applicant).where(Applicant.case_id == case_id).order_by(Applicant.created_at)).scalars().all()
    docs = db.execute(select(Document).where(Document.case_id == case_id, Document.deleted_at.is_(None),
                                             Document.applicant_id.is_not(None))).scalars().all()
    out = []
    for a in apps:
        if m.role not in ("owner",) and not (m.role == "derivative" and m.applicant_id == a.id):
            continue
        mine = [{"id": str(d.id), "category": d.category, "mime_type": d.mime_type, "page_count": d.page_count,
                 "name_on_document": d.name_on_document, "date_of_birth_on_document": d.date_of_birth_on_document,
                 "expires_on": d.expires_on} for d in docs if d.applicant_id == a.id and can_view(db, d, p.user)]
        ad = {"given_name": a.given_name, "family_name": a.family_name, "date_of_birth": a.date_of_birth,
              "marital_status": a.marital_status}
        out.append({"applicant_id": a.id, "name": f"{a.given_name} {a.family_name}",
                    "items": audit_applicant(ad, mine, rule.payload["items"], today)})
    stale = (today - rule.verified_on).days > int(rule.payload.get("freshness_days", 90))
    return {"applicants": out, "source": rule.ref(), "freshness": "stale" if stale else "current",
            "notice": "Checklist status and flags are for your review. VisaBridge does not judge whether a document is "
                      "genuine or legally sufficient."}
