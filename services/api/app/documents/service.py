"""Document access control. Default: only the uploader (and, for household evidence, the household owner)."""
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.cases.access import membership
from app.core.db import utcnow
from app.documents.models import Document, DocumentAccessLog, DocumentGrant


def household_owner(db: Session, household_id) -> uuid.UUID | None:
    from app.finance.models import SponsorHousehold

    hh = db.get(SponsorHousehold, household_id)
    return hh.owner_user_id if hh else None


def can_view(db: Session, doc: Document, user) -> bool:
    if doc.deleted_at is not None:
        return False
    m = membership(db, doc.case_id, user.id)
    if doc.uploaded_by == user.id and m is not None:
        return True
    if doc.household_id:
        owner = household_owner(db, doc.household_id)
        if owner == user.id and m is not None:
            return True
        if owner is None and m is not None and m.role == "owner":
            return True  # case owner manages a household that has no separate sponsor account
    elif m is not None and m.role == "owner":
        return True  # case-level / applicant documents are managed by the case owner
    elif doc.applicant_id and m is not None and m.role == "derivative" and m.applicant_id == doc.applicant_id:
        return True
    g = db.execute(select(DocumentGrant).where(DocumentGrant.document_id == doc.id,
                                               DocumentGrant.grantee_user_id == user.id,
                                               DocumentGrant.revoked_at.is_(None))).scalar_one_or_none()
    if g and (g.expires_at is None or g.expires_at > utcnow()):
        return True
    return False


def can_manage(db: Session, doc: Document, user) -> bool:
    """Delete, share, confirm extraction: uploader or the evidence owner."""
    if doc.deleted_at is not None or membership(db, doc.case_id, user.id) is None:
        return False
    if doc.uploaded_by == user.id:
        return True
    if doc.household_id:
        owner = household_owner(db, doc.household_id)
        return owner == user.id or (owner is None and membership(db, doc.case_id, user.id).role == "owner")
    return membership(db, doc.case_id, user.id).role == "owner"


def log_access(db: Session, doc: Document, user, action: str) -> None:
    db.add(DocumentAccessLog(document_id=doc.id, user_id=user.id, action=action))


def revoke_grants_for_user(db: Session, case_id: uuid.UUID, user_id: uuid.UUID) -> int:
    ids = select(Document.id).where(Document.case_id == case_id)
    r = db.execute(update(DocumentGrant).where(DocumentGrant.document_id.in_(ids),
                                               DocumentGrant.grantee_user_id == user_id,
                                               DocumentGrant.revoked_at.is_(None)).values(revoked_at=utcnow()))
    return r.rowcount or 0
