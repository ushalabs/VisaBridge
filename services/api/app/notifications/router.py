import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.core.db import get_db, utcnow
from app.core.errors import bad_request, not_found
from app.core.pagination import paginate
from app.notifications.models import CRITICAL, KINDS, Notification, NotificationPreference

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def inbox(cursor: str | None = None, limit: int = Query(30, ge=1, le=100), unread_only: bool = False,
          p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == p.user.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows, nxt = paginate(stmt, Notification, cursor, limit, db)
    unread = len(db.execute(select(Notification.id).where(Notification.user_id == p.user.id,
                                                          Notification.read_at.is_(None))).all())
    return {"items": [{"id": n.id, "kind": n.kind, "severity": n.severity, "title": n.title, "body": n.body, "link": n.link,
                       "case_id": n.case_id, "read": n.read_at is not None, "created_at": n.created_at} for n in rows],
            "next_cursor": nxt, "unread": unread}


@router.post("/{nid}/read")
def mark_read(nid: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    n = db.get(Notification, nid)
    if n is None or n.user_id != p.user.id:
        raise not_found("notification")
    n.read_at = n.read_at or utcnow()
    return {"status": "read"}


@router.post("/read-all")
def read_all(p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == p.user.id, Notification.read_at.is_(None))
               .values(read_at=utcnow()))
    return {"status": "ok"}


class PrefIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    in_app: bool
    email: bool


@router.get("/preferences")
def get_prefs(p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    mine = {x.kind: x for x in db.execute(select(NotificationPreference).where(
        NotificationPreference.user_id == p.user.id)).scalars()}
    return [{"kind": k, "in_app": mine[k].in_app if k in mine else True, "email": mine[k].email if k in mine else False,
             "critical": k in CRITICAL} for k in KINDS]


@router.put("/preferences")
def set_pref(body: PrefIn, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    if body.kind not in KINDS:
        raise bad_request("unknown notification kind")
    if body.kind in CRITICAL and not body.in_app:
        raise bad_request("deadline, expiry, policy and stale-data alerts always appear in the app", code="critical_kind")
    pr = db.execute(select(NotificationPreference).where(NotificationPreference.user_id == p.user.id,
                                                         NotificationPreference.kind == body.kind)).scalar_one_or_none()
    if pr is None:
        pr = NotificationPreference(user_id=p.user.id, kind=body.kind)
        db.add(pr)
    pr.in_app, pr.email = body.in_app, body.email
    return {"kind": body.kind, "in_app": pr.in_app, "email": pr.email}
