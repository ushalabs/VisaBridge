"""M13 — structured, source-backed guidance pages and policy notices (no chatbot)."""
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.core.db import Base, IdMixin, get_db, utcnow
from app.core.errors import AppError, not_found
from app.policies.registry import RuleUnavailable, get_rule

router = APIRouter(prefix="/api", tags=["guidance"])


class GuidanceFeedback(IdMixin, Base):
    __tablename__ = "guidance_feedback"
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    slug: Mapped[str] = mapped_column(String(60), nullable=False)
    helpful: Mapped[bool] = mapped_column(nullable=False)
    comment: Mapped[str | None] = mapped_column(String(1000))
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


def _rule(db, ds):
    try:
        return get_rule(db, ds, utcnow().date())
    except RuleUnavailable as e:
        raise AppError(503, "rule_unavailable", str(e)) from e


@router.get("/guidance")
def pages(stage: str | None = None, db: DbSession = Depends(get_db)):
    r = _rule(db, "us.guidance")
    stale = (utcnow().date() - r.verified_on).days > int(r.payload.get("freshness_days", 180))
    items = [pg for pg in r.payload["pages"] if stage is None or pg["stage"] == stage]
    return {"pages": items, "source": r.ref(), "freshness": "stale" if stale else "current",
            "translation_note": r.payload["translation_note"],
            "scope_note": "General information, not legal advice. For advice about your situation, consult an authorized "
                          "professional: https://www.uscis.gov/scams-fraud-and-misconduct/avoid-scams/find-legal-services"}


@router.get("/guidance/{slug}")
def page(slug: str, db: DbSession = Depends(get_db)):
    r = _rule(db, "us.guidance")
    pg = next((x for x in r.payload["pages"] if x["slug"] == slug), None)
    if pg is None:
        raise not_found("page")
    return pg | {"source": r.ref()}


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    helpful: bool
    comment: str | None = Field(default=None, max_length=1000)


@router.post("/guidance/{slug}/feedback", status_code=201)
def feedback(slug: str, body: FeedbackIn, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    page(slug, db)
    db.add(GuidanceFeedback(user_id=p.user.id, slug=slug, helpful=body.helpful, comment=body.comment))
    return {"status": "thanks"}


@router.get("/cases/{case_id}/notices")
def notices(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user)
    try:
        r = get_rule(db, "us.notices", utcnow().date())
    except RuleUnavailable:
        return {"notices": []}
    found = [n for n in r.payload["notices"] if (c.chargeability_country or "") in n.get("applies_to_chargeability", [])]
    return {"notices": found, "source": r.ref()}
