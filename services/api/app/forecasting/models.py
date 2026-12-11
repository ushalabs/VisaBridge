import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, utcnow


class SchedulingObservation(IdMixin, Base):
    """A reading of the State Department IV scheduling status for one post and visa class on one date."""
    __tablename__ = "scheduling_observations"
    __table_args__ = (
        UniqueConstraint("post", "category", "observed_on", "provenance", name="obs"),
        CheckConstraint("status IN ('scheduling','not_scheduling','post_not_operating','unavailable')", name="status_kind"),
        CheckConstraint("provenance IN ('official_manual','official_import','synthetic')", name="prov_kind"),
    )
    post: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(8), nullable=False)
    observed_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    dq_month_scheduled: Mapped[date | None] = mapped_column(Date)
    provenance: Mapped[str] = mapped_column(String(16), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    entered_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
