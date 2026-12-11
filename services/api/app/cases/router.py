"""M02 — case management, membership, invitations, status history, roadmap."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.auth.models import Consent, User
from app.cases import service
from app.cases.access import require_case
from app.cases.models import ActionItem, Case, CaseInvitation, CaseMembership, StatusEvent
from app.cases.schemas import AcceptIn, ActionItemIn, CaseIn, CasePatch, InvitationIn, StatusEventIn
from app.core import audit
from app.core.config import get_settings
from app.core.crypto import encrypt, hash_token, new_token
from app.core.db import get_db, utcnow
from app.core.errors import AppError, bad_request, conflict, not_found
from app.core.pagination import paginate
from app.countries.registry import ADAPTERS, get_adapter
from app.family.models import Applicant
from app.notifications.email import send_template

router = APIRouter(prefix="/api", tags=["cases"])
MAX_CASES_PER_USER = 25


@router.get("/countries")
def countries():
    return [{"code": a.code, "name": a.name, "supported": a.supported,
             "categories": a.categories() if a.supported else [],
             "status": "available" if a.supported else "future_market"} for a in ADAPTERS.values()]


@router.get("/cases")
def list_cases(cursor: str | None = None, limit: int = Query(20, ge=1, le=100), include_archived: bool = False,
               p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    stmt = (select(Case).join(CaseMembership, CaseMembership.case_id == Case.id)
            .where(CaseMembership.user_id == p.user.id, CaseMembership.revoked_at.is_(None)))
    if not include_archived:
        stmt = stmt.where(Case.archived_at.is_(None))
    rows, nxt = paginate(stmt, Case, cursor, limit, db)
    roles = dict(db.execute(select(CaseMembership.case_id, CaseMembership.role).where(
        CaseMembership.user_id == p.user.id, CaseMembership.revoked_at.is_(None))).all())
    return {"items": [service.case_out(c, roles[c.id]) for c in rows], "next_cursor": nxt}


@router.post("/cases", status_code=201)
def create_case(body: CaseIn, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    if not get_adapter(body.country_code).supported:
        raise bad_request(f"{body.country_code} is a future market and cannot hold cases yet",
                          code="country_unsupported")
    count = db.execute(select(Case.id).where(Case.owner_user_id == p.user.id)).all()
    if len(count) >= MAX_CASES_PER_USER:
        raise AppError(429, "limit_reached", "case limit reached")
    data = body.model_dump(exclude={"receipt_number", "nvc_case_number"})
    c = Case(id=uuid.uuid4(), owner_user_id=p.user.id, is_synthetic=p.user.is_synthetic, **data)
    _set_identifiers(c, body.receipt_number, body.nvc_case_number)
    db.add(c)
    db.flush()
    db.add(CaseMembership(case_id=c.id, user_id=p.user.id, role="owner"))
    db.add(StatusEvent(case_id=c.id, track="stage", status=c.stage, source="user_confirmed", created_by=p.user.id,
                       note="Case created"))
    audit.record(db, "case.created", actor=p.user, resource_type="case", resource_id=c.id, case_id=c.id)
    return service.case_out(c, "owner")


def _set_identifiers(c: Case, receipt: str | None, nvc: str | None) -> None:
    if receipt:
        c.receipt_number_enc, c.receipt_last4 = encrypt(receipt), receipt[-4:]
    if nvc:
        c.nvc_case_number_enc, c.nvc_last4 = encrypt(nvc), nvc[-4:]


@router.get("/cases/{case_id}")
def get_case(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user)
    return service.case_out(c, m.role)


@router.patch("/cases/{case_id}")
def patch_case(case_id: uuid.UUID, body: CasePatch, p: Principal = Depends(current_principal),
               db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user, "edit_case")
    if body.expected_version is not None and body.expected_version != c.version:
        raise conflict("case was changed by someone else; reload and try again", code="version_conflict")
    data = body.model_dump(exclude_unset=True, exclude={"receipt_number", "nvc_case_number", "expected_version"})
    old_stage = c.stage
    for k, v in data.items():
        setattr(c, k, v)
    _set_identifiers(c, body.receipt_number, body.nvc_case_number)
    if c.filing_date and c.approval_date and c.approval_date < c.filing_date:
        raise bad_request("approval_date cannot be before filing_date")
    if body.stage and body.stage != old_stage:
        c.stage_source = "user_confirmed"
        db.add(StatusEvent(case_id=c.id, track="stage", status=body.stage, source="user_confirmed",
                           created_by=p.user.id))
    service.bump(c)
    audit.record(db, "case.updated", actor=p.user, resource_type="case", resource_id=c.id, case_id=c.id,
                 meta={"fields": sorted(data.keys())})
    from app.finance.service import invalidate_case  # late import (phase 2 module)

    invalidate_case(db, c.id, reason="case_updated")
    return service.case_out(c, m.role)


@router.post("/cases/{case_id}/archive")
def archive(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user, "edit_case")
    c.archived_at = utcnow()
    audit.record(db, "case.archived", actor=p.user, resource_type="case", resource_id=c.id, case_id=c.id)
    return service.case_out(c, m.role)


@router.post("/cases/{case_id}/restore")
def restore(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user, "edit_case", allow_archived=True)
    c.archived_at = None
    audit.record(db, "case.restored", actor=p.user, resource_type="case", resource_id=c.id, case_id=c.id)
    return service.case_out(c, m.role)


@router.delete("/cases/{case_id}")
def delete_case(case_id: uuid.UUID, confirm: str = Query(...), p: Principal = Depends(current_principal),
                db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user, "edit_case", allow_archived=True)
    if confirm != "DELETE":
        raise bad_request("confirm=DELETE is required", code="confirmation_required")
    audit.record(db, "case.deleted", actor=p.user, resource_type="case", resource_id=c.id, case_id=c.id)
    db.delete(c)
    return {"status": "deleted"}


@router.get("/cases/{case_id}/roadmap")
def get_roadmap(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user)
    return service.roadmap(db, c)


@router.get("/cases/{case_id}/export")
def export(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user, "edit_case", allow_archived=True)
    audit.record(db, "case.exported", actor=p.user, resource_type="case", resource_id=c.id, case_id=c.id)
    return service.export_case(db, c, m.role)


# ---- status history ----

@router.get("/cases/{case_id}/status-events")
def status_events(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user)
    rows = db.execute(select(StatusEvent).where(StatusEvent.case_id == case_id)
                      .order_by(StatusEvent.created_at.desc()).limit(200)).scalars()
    return [{"id": e.id, "track": e.track, "status": e.status, "occurred_on": e.occurred_on, "source": e.source,
             "source_ref": e.source_ref, "note": e.note, "applicant_id": e.applicant_id,
             "created_at": e.created_at} for e in rows]


@router.post("/cases/{case_id}/status-events", status_code=201)
def add_status_event(case_id: uuid.UUID, body: StatusEventIn, p: Principal = Depends(current_principal),
                     db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user, "edit_case")
    if body.applicant_id:
        a = db.get(Applicant, body.applicant_id)
        if a is None or a.case_id != case_id:
            raise not_found("applicant")
    # User-entered events are always tagged user_confirmed; only adapters create official_import events.
    e = StatusEvent(case_id=case_id, source="user_confirmed", created_by=p.user.id, **body.model_dump())
    db.add(e)
    db.flush()
    audit.record(db, "case.status_event", actor=p.user, resource_type="status_event", resource_id=e.id,
                 case_id=case_id)
    return {"id": e.id, "source": e.source}


# ---- action items (user-confirmed progress) ----

@router.get("/cases/{case_id}/action-items")
def list_action_items(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user)
    rows = db.execute(select(ActionItem).where(ActionItem.case_id == case_id)).scalars()
    return [{"key": r.key, "applicant_id": r.applicant_id, "state": r.state, "note": r.note,
             "updated_at": r.updated_at} for r in rows]


@router.put("/cases/{case_id}/action-items/{key}")
def set_action_item(case_id: uuid.UUID, key: str, body: ActionItemIn, p: Principal = Depends(current_principal),
                    db: DbSession = Depends(get_db)):
    if not key.replace("_", "").replace(".", "").replace("-", "").isalnum() or len(key) > 80:
        raise bad_request("invalid key")
    _, m = require_case(db, case_id, p.user, "edit_progress")
    if body.applicant_id:
        a = db.get(Applicant, body.applicant_id)
        if a is None or a.case_id != case_id:
            raise not_found("applicant")
        if m.role == "derivative" and m.applicant_id != a.id:
            raise AppError(403, "forbidden", "derivatives can only update their own items")
    elif m.role == "derivative":
        raise AppError(403, "forbidden", "derivatives can only update their own items")
    item = db.execute(select(ActionItem).where(ActionItem.case_id == case_id, ActionItem.key == key,
                                               ActionItem.applicant_id == body.applicant_id if body.applicant_id
                                               else ActionItem.applicant_id.is_(None))).scalar_one_or_none()
    if item is None:
        item = ActionItem(case_id=case_id, applicant_id=body.applicant_id, key=key)
        db.add(item)
    item.state, item.note, item.updated_by = body.state, body.note, p.user.id
    item.updated_at = utcnow()
    db.flush()
    return {"key": key, "state": item.state, "applicant_id": item.applicant_id}


# ---- members & invitations ----

@router.get("/cases/{case_id}/members")
def members(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user)
    rows = db.execute(select(CaseMembership, User).join(User, User.id == CaseMembership.user_id).where(
        CaseMembership.case_id == case_id, CaseMembership.revoked_at.is_(None))).all()
    return [{"id": m.id, "user_id": u.id, "display_name": u.display_name, "role": m.role,
             "applicant_id": m.applicant_id, "household_id": m.household_id} for m, u in rows]


@router.delete("/cases/{case_id}/members/{membership_id}")
def revoke_member(case_id: uuid.UUID, membership_id: uuid.UUID, p: Principal = Depends(current_principal),
                  db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user, "manage_members")
    m = db.get(CaseMembership, membership_id)
    if m is None or m.case_id != case_id or m.revoked_at is not None:
        raise not_found("member")
    if m.role == "owner":
        raise bad_request("the owner cannot be removed", code="owner_protected")
    m.revoked_at = utcnow()
    audit.record(db, "case.member_revoked", actor=p.user, resource_type="membership", resource_id=m.id,
                 case_id=case_id, meta={"role": m.role})
    from app.documents.service import revoke_grants_for_user  # phase 4 module

    revoke_grants_for_user(db, case_id, m.user_id)
    return {"status": "revoked"}


@router.get("/cases/{case_id}/invitations")
def list_invitations(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user, "manage_members", allow_archived=True)
    rows = db.execute(select(CaseInvitation).where(CaseInvitation.case_id == case_id)
                      .order_by(CaseInvitation.created_at.desc())).scalars()
    return [{"id": i.id, "email": i.email, "role": i.role, "applicant_id": i.applicant_id,
             "household_id": i.household_id, "expires_at": i.expires_at,
             "state": "accepted" if i.accepted_at else "revoked" if i.revoked_at else
             "expired" if i.expires_at <= utcnow() else "pending"} for i in rows]


@router.post("/cases/{case_id}/invitations", status_code=201)
def invite(case_id: uuid.UUID, body: InvitationIn, p: Principal = Depends(current_principal),
           db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user, "manage_members")
    if not body.consent_confirmed:
        raise bad_request("confirm you have the invitee's agreement to share case information",
                          code="consent_required")
    if body.applicant_id:
        a = db.get(Applicant, body.applicant_id)
        if a is None or a.case_id != case_id:
            raise not_found("applicant")
    household_id = None
    if body.role == "sponsor":
        from app.finance.models import SponsorHousehold

        hh = SponsorHousehold(case_id=case_id, label=f"Household of invited sponsor ({body.email.split('@')[0][:3]}…)")
        db.add(hh)
        db.flush()
        household_id = hh.id
    raw = new_token()
    inv = CaseInvitation(case_id=case_id, email=body.email.lower(), role=body.role, applicant_id=body.applicant_id,
                         household_id=household_id, token_hash=hash_token(raw), invited_by=p.user.id,
                         expires_at=utcnow() + timedelta(days=7))
    db.add(inv)
    db.flush()
    send_template(db, inv.email, "case_invitation", link=f"{get_settings().public_base_url}/invitations/accept?token={raw}")
    audit.record(db, "case.invited", actor=p.user, resource_type="invitation", resource_id=inv.id, case_id=c.id,
                 meta={"role": body.role})
    return {"id": inv.id, "household_id": household_id, "expires_at": inv.expires_at}


@router.delete("/cases/{case_id}/invitations/{inv_id}")
def revoke_invitation(case_id: uuid.UUID, inv_id: uuid.UUID, p: Principal = Depends(current_principal),
                      db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user, "manage_members", allow_archived=True)
    inv = db.get(CaseInvitation, inv_id)
    if inv is None or inv.case_id != case_id:
        raise not_found("invitation")
    inv.revoked_at = utcnow()
    return {"status": "revoked"}


@router.post("/invitations/accept")
def accept(body: AcceptIn, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    inv = db.execute(select(CaseInvitation).where(CaseInvitation.token_hash == hash_token(body.token))
                     .with_for_update()).scalar_one_or_none()
    if inv is None or inv.revoked_at or inv.accepted_at or inv.expires_at <= utcnow():
        raise bad_request("invitation is invalid or expired", code="invalid_invitation")
    # Invitation ownership: only the invited address can accept.
    if inv.email != p.user.email:
        raise AppError(403, "invitation_email_mismatch", "this invitation was sent to a different email address")
    existing = db.execute(select(CaseMembership).where(CaseMembership.case_id == inv.case_id,
                                                       CaseMembership.user_id == p.user.id)).scalar_one_or_none()
    if existing and existing.revoked_at is None:
        raise conflict("you are already a member of this case", code="already_member")
    if existing:
        existing.revoked_at, existing.role = None, inv.role
        existing.applicant_id, existing.household_id = inv.applicant_id, inv.household_id
    else:
        db.add(CaseMembership(case_id=inv.case_id, user_id=p.user.id, role=inv.role, applicant_id=inv.applicant_id,
                              household_id=inv.household_id))
    if inv.applicant_id:
        a = db.get(Applicant, inv.applicant_id)
        if a:
            a.user_id = p.user.id
    if inv.household_id:
        from app.finance.models import SponsorHousehold

        hh = db.get(SponsorHousehold, inv.household_id)
        if hh:
            hh.owner_user_id = p.user.id
    inv.accepted_at, inv.accepted_by = utcnow(), p.user.id
    db.add(Consent(user_id=p.user.id, case_id=inv.case_id, kind="case_sharing", version="2026-12"))
    audit.record(db, "case.invitation_accepted", actor=p.user, resource_type="invitation", resource_id=inv.id,
                 case_id=inv.case_id, meta={"role": inv.role})
    return {"case_id": inv.case_id, "role": inv.role}
