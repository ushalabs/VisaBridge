"""Append-only, hash-chained audit log (tamper-evident)."""
import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String, select, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.db import Base, IdMixin, utcnow
from app.core.logging import redact


class AuditEvent(IdMixin, Base):
    __tablename__ = "audit_events"
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(40))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    case_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    prev_hash: Mapped[str | None] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), nullable=False)


def record(db: Session, action: str, *, actor=None, resource_type: str | None = None,
           resource_id=None, case_id=None, meta: dict | None = None) -> AuditEvent:
    # Serialize chain appends so prev_hash is consistent under concurrency.
    db.execute(text("SELECT pg_advisory_xact_lock(727001)"))
    prev = db.execute(select(AuditEvent.hash).order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(1)).scalar()
    ev = AuditEvent(
        id=uuid.uuid4(), at=utcnow(), actor_user_id=getattr(actor, "id", actor), action=action,
        resource_type=resource_type, resource_id=str(resource_id) if resource_id else None,
        case_id=case_id, meta=redact(meta or {}), prev_hash=prev,
    )
    ev.hash = _digest(ev)
    db.add(ev)
    db.flush()
    return ev


def _digest(ev: AuditEvent) -> str:
    payload = json.dumps({
        "id": str(ev.id), "at": ev.at.astimezone(UTC).isoformat(), "actor": str(ev.actor_user_id), "action": ev.action,
        "rt": ev.resource_type, "rid": ev.resource_id, "case": str(ev.case_id), "meta": ev.meta,
        "prev": ev.prev_hash,
    }, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def verify_chain(db: Session) -> tuple[bool, int]:
    rows = db.execute(select(AuditEvent).order_by(AuditEvent.at, AuditEvent.id)).scalars().all()
    prev = None
    for i, ev in enumerate(rows):
        if ev.prev_hash != prev or _digest(ev) != ev.hash:
            return False, i
        prev = ev.hash
    return True, len(rows)
