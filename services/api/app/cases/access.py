"""Server-side case authorization. Every case-scoped endpoint goes through require_case()."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cases.models import Case, CaseMembership
from app.core.errors import AppError, not_found

CAPABILITIES = {
    "view": {"owner", "derivative", "sponsor", "collaborator"},
    "edit_case": {"owner"},
    "manage_members": {"owner"},
    "edit_family": {"owner"},
    "edit_progress": {"owner", "derivative", "collaborator"},
}


def membership(db: Session, case_id: uuid.UUID, user_id: uuid.UUID) -> CaseMembership | None:
    return db.execute(select(CaseMembership).where(
        CaseMembership.case_id == case_id, CaseMembership.user_id == user_id,
        CaseMembership.revoked_at.is_(None))).scalar_one_or_none()


def require_case(db: Session, case_id: uuid.UUID, user, capability: str = "view", *,
                 allow_archived: bool | None = None) -> tuple[Case, CaseMembership]:
    m = membership(db, case_id, user.id)
    case = db.get(Case, case_id) if m else None
    if m is None or case is None:
        # 404 rather than 403 so case IDs cannot be probed.
        raise not_found("case")
    if m.role not in CAPABILITIES[capability]:
        raise AppError(403, "forbidden", "your role on this case does not allow this action")
    if allow_archived is None:
        allow_archived = capability == "view"
    if case.archived_at is not None and not allow_archived:
        raise AppError(409, "case_archived", "case is archived; restore it to make changes")
    return case, m
