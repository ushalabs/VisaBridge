import uuid

from sqlalchemy.orm import Session


def invalidate_case(db: Session, case_id: uuid.UUID, reason: str) -> int:
    """Supersede assessments affected by a case change. Implemented in Phase 2."""
    return 0
