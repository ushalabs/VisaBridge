"""Opaque keyset cursor pagination over (created_at, id)."""
import base64
import json
import uuid
from datetime import datetime

from sqlalchemy import Select, and_, or_

from app.core.errors import bad_request


def encode(created_at: datetime, id_: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(json.dumps([created_at.isoformat(), str(id_)]).encode()).decode()


def decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, i = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        return datetime.fromisoformat(ts), uuid.UUID(i)
    except Exception as exc:  # noqa: BLE001
        raise bad_request("invalid cursor", code="invalid_cursor") from exc


def paginate(stmt: Select, model, cursor: str | None, limit: int, db):
    limit = max(1, min(limit, 100))
    if cursor:
        ts, i = decode(cursor)
        stmt = stmt.where(or_(model.created_at < ts, and_(model.created_at == ts, model.id < i)))
    rows = db.execute(stmt.order_by(model.created_at.desc(), model.id.desc()).limit(limit + 1)).scalars().all()
    nxt = encode(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None
    return rows[:limit], nxt
