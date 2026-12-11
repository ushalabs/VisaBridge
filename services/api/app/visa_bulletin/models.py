import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, utcnow


class VisaBulletin(IdMixin, Base):
    __tablename__ = "visa_bulletins"
    __table_args__ = (
        CheckConstraint("status IN ('active','superseded','quarantined')", name="status_kind"),
        CheckConstraint("provenance IN ('official_import','official_manual','synthetic')", name="prov_kind"),
    )
    month: Mapped[date | None] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    provenance: Mapped[str] = mapped_column(String(16), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500))
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_fingerprint: Mapped[str | None] = mapped_column(String(64))
    parser_version: Mapped[str] = mapped_column(String(20), nullable=False)
    errors: Mapped[list | None] = mapped_column(JSONB)
    imported_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class VisaBulletinEntry(IdMixin, Base):
    __tablename__ = "visa_bulletin_entries"
    __table_args__ = (
        UniqueConstraint("bulletin_id", "chart", "category", "area", name="cell"),
        CheckConstraint("value_kind IN ('date','current','unavailable')", name="value_kind"),
    )
    bulletin_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("visa_bulletins.id", ondelete="CASCADE"),
                                                   nullable=False, index=True)
    chart: Mapped[str] = mapped_column(String(18), nullable=False)
    category: Mapped[str] = mapped_column(String(4), nullable=False)
    area: Mapped[str] = mapped_column(String(3), nullable=False)
    value_kind: Mapped[str] = mapped_column(String(12), nullable=False)
    cutoff_date: Mapped[date | None] = mapped_column(Date)
