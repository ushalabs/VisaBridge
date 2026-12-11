"""M14 — durable scheduled monitoring (runs in the worker; scheduler enqueues one job per day)."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cases.models import Case
from app.core.db import utcnow
from app.cspa.models import CspaWorksheet
from app.family.models import Applicant
from app.jobs.queue import handler
from app.notifications.service import notify_case_members
from app.worker import periodic

PASSPORT_WINDOWS = (183, 90, 30)
CSPA_WINDOWS = (90, 30, 7)


@handler("monitoring.daily")
def daily(db: Session, payload: dict) -> None:
    today = utcnow().date()
    _passports(db, today)
    _cspa_deadlines(db, today)
    _stale_sources(db, today)


def _passports(db: Session, today) -> None:
    rows = db.execute(select(Applicant, Case).join(Case, Case.id == Applicant.case_id).where(
        Case.archived_at.is_(None), Applicant.passport_expiry.is_not(None))).all()
    for a, c in rows:
        days = (a.passport_expiry - today).days
        window = next((w for w in PASSPORT_WINDOWS if days <= w), None)
        if window is None:
            continue
        notify_case_members(db, c.id, roles=("owner",), kind="passport_expiry", severity="urgent" if days <= 30 else "warning",
                            title="A family member's passport expires soon" if days >= 0 else "A family member's passport has expired",
                            body="Check passport validity on the Family tab.",  # no names or dates in the message body
                            dedupe_key=f"passport:{a.id}:{a.passport_expiry}:{window}", link=f"/app/cases/{c.id}/family")


def _cspa_deadlines(db: Session, today) -> None:
    latest: dict = {}
    for w in db.execute(select(CspaWorksheet).order_by(CspaWorksheet.created_at)).scalars():
        latest[w.applicant_id] = w
    for w in latest.values():
        if w.deadline is None or w.result.get("sought_to_acquire_state") != "open":
            continue
        days = (w.deadline - today).days
        window = next((x for x in CSPA_WINDOWS if days <= x), None)
        if window is None or days < 0:
            continue
        notify_case_members(db, w.case_id, roles=("owner", "derivative"), kind="deadline", severity="urgent",
                            title=f"CSPA 'seek to acquire' deadline in {days} days",
                            body="Open the CSPA tab to review the deadline and what counts as seeking to acquire.",
                            dedupe_key=f"cspa:{w.applicant_id}:{w.deadline}:{window}", link=f"/app/cases/{w.case_id}/cspa")


def _stale_sources(db: Session, today) -> None:
    from app.visa_bulletin.models import VisaBulletin
    from app.visa_bulletin.service import FRESHNESS_DAYS

    latest = db.execute(select(VisaBulletin.month).where(VisaBulletin.status == "active")
                        .order_by(VisaBulletin.month.desc()).limit(1)).scalar()
    if latest is None or today - latest <= timedelta(days=FRESHNESS_DAYS):
        return
    for c in db.execute(select(Case).where(Case.archived_at.is_(None))).scalars():
        notify_case_members(db, c.id, roles=("owner",), kind="stale_data", severity="warning",
                            title="Visa Bulletin data may be out of date",
                            body="The latest imported bulletin is older than the freshness threshold.",
                            dedupe_key=f"stale_vb:{c.id}:{latest}", link=f"/app/cases/{c.id}/bulletin")


periodic("monitoring.daily", 24 * 3600)
