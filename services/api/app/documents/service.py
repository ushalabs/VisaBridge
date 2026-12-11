import uuid

from sqlalchemy.orm import Session


def revoke_grants_for_user(db: Session, case_id: uuid.UUID, user_id: uuid.UUID) -> int:
    """Revoke document grants when membership is revoked. Implemented in Phase 4."""
    return 0
