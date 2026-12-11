"""Development/test-only endpoints (local mail sink). Disabled unless VB_ENABLE_DEV_ENDPOINTS=true in dev/test."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.jobs.models import EmailMessage

router = APIRouter(prefix="/api/dev", tags=["dev"])


def _guard():
    s = get_settings()
    if not (s.dev_like and s.enable_dev_endpoints):
        raise AppError(404, "not_found", "not found")


@router.get("/mailbox", dependencies=[Depends(_guard)])
def mailbox(to: str = Query(..., max_length=254), db: Session = Depends(get_db)):
    rows = db.execute(select(EmailMessage).where(EmailMessage.to_address == to.lower())
                      .order_by(EmailMessage.created_at.desc()).limit(20)).scalars()
    return [{"subject": m.subject, "body": m.body_text, "template": m.template, "status": m.status,
             "created_at": m.created_at} for m in rows]
