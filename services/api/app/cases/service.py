import uuid
from dataclasses import asdict

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.auth.models import Session as UserSession
from app.auth.models import User
from app.cases.models import ActionItem, Case, CaseMembership, StatusEvent
from app.cases.schemas import CaseOut
from app.core import audit
from app.core.crypto import decrypt, mask
from app.core.db import utcnow
from app.countries.base import CaseFacts
from app.countries.registry import get_adapter
from app.family.models import Applicant


def case_out(c: Case, role: str) -> CaseOut:
    return CaseOut(
        id=c.id, title=c.title, country_code=c.country_code, process=c.process, category=c.category,
        priority_date=c.priority_date, filing_date=c.filing_date, approval_date=c.approval_date,
        receipt_number_masked=mask(decrypt(c.receipt_number_enc)),
        nvc_case_number_masked=mask(decrypt(c.nvc_case_number_enc)),
        consular_post=c.consular_post, chargeability_country=c.chargeability_country, dq_date=c.dq_date,
        stage=c.stage, stage_source=c.stage_source, archived=c.archived_at is not None, my_role=role,
        is_synthetic=c.is_synthetic, version=c.version, created_at=c.created_at, updated_at=c.updated_at)


def applicant_dicts(db: Session, case_id: uuid.UUID) -> list[dict]:
    rows = db.execute(select(Applicant).where(Applicant.case_id == case_id).order_by(Applicant.created_at)).scalars()
    return [{"id": a.id, "role": a.role, "relationship_to_principal": a.relationship_to_principal,
             "date_of_birth": a.date_of_birth, "passport_expiry": a.passport_expiry,
             "marital_status": a.marital_status, "accompanying": a.accompanying} for a in rows]


def facts_for(db: Session, c: Case) -> CaseFacts:
    done = set(db.execute(select(ActionItem.key).where(ActionItem.case_id == c.id, ActionItem.applicant_id.is_(None),
                                                        ActionItem.state == "done")).scalars())
    return CaseFacts(category=c.category, stage=c.stage, priority_date=c.priority_date, approval_date=c.approval_date,
                     dq_date=c.dq_date, consular_post=c.consular_post, chargeability_country=c.chargeability_country,
                     applicants=applicant_dicts(db, c.id), done_keys=done)


def roadmap(db: Session, c: Case) -> dict:
    adapter = get_adapter(c.country_code)
    if not adapter.supported:
        return {"supported": False, "steps": [], "pending_actions": [],
                "message": f"{adapter.name} is a future market; no rules are implemented."}
    f = facts_for(db, c)
    return {"supported": True, "steps": [asdict(s) for s in adapter.roadmap(f)],
            "pending_actions": [asdict(a) for a in adapter.pending_actions(f)]}


def bump(c: Case) -> None:
    c.version += 1
    c.updated_at = utcnow()


def export_case(db: Session, c: Case, role: str) -> dict:
    return {
        "case": case_out(c, role).model_dump(mode="json"),
        "applicants": [{k: (str(v) if v is not None else None) for k, v in a.items()} for a in applicant_dicts(db, c.id)],
        "status_events": [{"track": e.track, "status": e.status, "occurred_on": str(e.occurred_on),
                           "source": e.source} for e in db.execute(
            select(StatusEvent).where(StatusEvent.case_id == c.id).order_by(StatusEvent.created_at)).scalars()],
        "notice": "Exported from VisaBridge. Informational record, not a government document.",
    }


def export_user_data(db: Session, user: User) -> dict:
    memberships = db.execute(select(CaseMembership).where(CaseMembership.user_id == user.id,
                                                          CaseMembership.revoked_at.is_(None))).scalars().all()
    cases = []
    for m in memberships:
        c = db.get(Case, m.case_id)
        if c and m.role == "owner":
            cases.append(export_case(db, c, m.role))
    return {"account": {"email": user.email, "display_name": user.display_name, "language": user.language,
                        "created_at": user.created_at.isoformat()},
            "owned_cases": cases,
            "memberships": [{"case_id": str(m.case_id), "role": m.role} for m in memberships]}


def delete_user_data(db: Session, user: User) -> None:
    owned = db.execute(select(Case.id).where(Case.owner_user_id == user.id)).scalars().all()
    for cid in owned:
        audit.record(db, "case.deleted", actor=user, resource_type="case", resource_id=cid, case_id=cid)
        db.execute(delete(Case).where(Case.id == cid))
    db.execute(update(CaseMembership).where(CaseMembership.user_id == user.id).values(revoked_at=utcnow()))
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(revoked_at=utcnow()))
    db.execute(update(Applicant).where(Applicant.user_id == user.id).values(user_id=None))
    audit.record(db, "account.deleted", actor=user, resource_type="user", resource_id=user.id)
    user.email = f"deleted+{user.id}@deleted.invalid"
    user.display_name = "Deleted user"
    user.password_hash = None
    user.mfa_secret_enc = None
    user.mfa_enabled = False
    user.is_active = False
    user.deleted_at = utcnow()
