"""M14 — notification creation with dedupe, preferences and privacy-safe email."""
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth.models import User
from app.cases.models import Case, CaseMembership
from app.core.config import get_settings
from app.core.db import utcnow
from app.notifications.email import send_template
from app.notifications.models import CRITICAL, Notification, NotificationPreference


def prefs(db: Session, user_id) -> dict[str, NotificationPreference]:
    return {p.kind: p for p in db.execute(select(NotificationPreference).where(
        NotificationPreference.user_id == user_id)).scalars()}


def notify(db: Session, user_id, *, kind: str, title: str, body: str, dedupe_key: str, case_id=None,
           severity: str = "info", link: str | None = None) -> bool:
    """Create once per (user, dedupe_key). Returns True when newly created. Bodies must not contain sensitive data."""
    p = prefs(db, user_id).get(kind)
    if p is not None and not p.in_app and kind not in CRITICAL:
        return False
    res = db.execute(insert(Notification).values(
        id=uuid.uuid4(), user_id=user_id, case_id=case_id, kind=kind, severity=severity, title=title[:160], body=body,
        link=link, dedupe_key=dedupe_key[:200], created_at=utcnow()).on_conflict_do_nothing(
        index_elements=["user_id", "dedupe_key"]).returning(Notification.id))
    created = res.first() is not None
    if created and p is not None and p.email:
        user = db.get(User, user_id)
        if user and user.deleted_at is None and user.email_verified_at:
            # Email carries no case details: just a prompt to sign in.
            send_template(db, user.email, "notification", link=f"{get_settings().public_base_url}/app/notifications")
    return created


def notify_case_members(db: Session, case_id, roles=("owner", "derivative", "collaborator", "sponsor"), **kw) -> int:
    members = db.execute(select(CaseMembership.user_id).where(CaseMembership.case_id == case_id,
                                                              CaseMembership.revoked_at.is_(None),
                                                              CaseMembership.role.in_(roles))).scalars().all()
    return sum(notify(db, uid, case_id=case_id, **kw) for uid in members)


def on_bulletin_imported(db: Session, bulletin) -> int:
    """Alert case members when a newly imported bulletin shows their priority date as current."""
    from app.visa_bulletin import parser as P
    from app.visa_bulletin.models import VisaBulletinEntry

    entries = {(e.category, e.area): e for e in db.execute(select(VisaBulletinEntry).where(
        VisaBulletinEntry.bulletin_id == bulletin.id, VisaBulletinEntry.chart == "final_action")).scalars()}
    n = 0
    for c in db.execute(select(Case).where(Case.archived_at.is_(None), Case.priority_date.is_not(None),
                                           Case.category.in_(P.CATEGORIES))).scalars():
        e = entries.get((c.category, P.area_for_country(c.chargeability_country)))
        if e is None:
            continue
        cur = P.is_current(P.Cell(e.value_kind, e.cutoff_date), c.priority_date)
        label = "current" if cur else "unavailable" if cur is None else None
        if label is None:
            continue
        synthetic = " (synthetic demonstration data)" if bulletin.provenance == "synthetic" else ""
        n += notify_case_members(db, c.id, kind="visa_bulletin", severity="info",
                                 title=f"Visa Bulletin {bulletin.month:%B %Y}: priority date {label}{synthetic}",
                                 body="A new bulletin was imported. Open the Visa Bulletin tab for details and the source.",
                                 dedupe_key=f"vb:{c.id}:{bulletin.month.isoformat()}:{label}",
                                 link=f"/app/cases/{c.id}/bulletin")
    return n
