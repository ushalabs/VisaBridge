import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin, utcnow

# Categories the US adapter knows. Only F4 has the full sponsor/derivative model validated.
FAMILY_PREFERENCE = ("F1", "F2A", "F2B", "F3", "F4")
IMMEDIATE_RELATIVE = ("IR1", "CR1", "IR2", "CR2", "IR5")
CATEGORIES = FAMILY_PREFERENCE + IMMEDIATE_RELATIVE
FULLY_SUPPORTED = ("F4",)
STAGES = (
    "petition_pending", "petition_approved", "nvc_processing", "documentarily_qualified",
    "interview_scheduled", "interview_completed", "administrative_processing", "visa_issued",
    "entered_us", "closed",
)
MEMBER_ROLES = ("owner", "derivative", "sponsor", "collaborator")


class Case(IdMixin, TimestampMixin, Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("process = 'consular'", name="consular_only"),
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False,
                                                     index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), default="US", nullable=False)
    process: Mapped[str] = mapped_column(String(20), default="consular", nullable=False)
    category: Mapped[str] = mapped_column(String(8), nullable=False)
    priority_date: Mapped[date | None] = mapped_column(Date)
    filing_date: Mapped[date | None] = mapped_column(Date)
    approval_date: Mapped[date | None] = mapped_column(Date)
    receipt_number_enc: Mapped[str | None] = mapped_column(Text)
    receipt_last4: Mapped[str | None] = mapped_column(String(4))
    nvc_case_number_enc: Mapped[str | None] = mapped_column(Text)
    nvc_last4: Mapped[str | None] = mapped_column(String(4))
    consular_post: Mapped[str | None] = mapped_column(String(64))
    chargeability_country: Mapped[str | None] = mapped_column(String(2))
    dq_date: Mapped[date | None] = mapped_column(Date)
    stage: Mapped[str] = mapped_column(String(40), default="petition_approved", nullable=False)
    stage_source: Mapped[str] = mapped_column(String(20), default="user_confirmed", nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_synthetic: Mapped[bool] = mapped_column(default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class CaseMembership(IdMixin, Base):
    __tablename__ = "case_memberships"
    __table_args__ = (UniqueConstraint("case_id", "user_id"),)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    applicant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id",
                                                                                          ondelete="SET NULL"))
    household_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CaseInvitation(IdMixin, Base):
    __tablename__ = "case_invitations"
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    applicant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id",
                                                                                          ondelete="SET NULL"))
    household_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    invited_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StatusEvent(IdMixin, Base):
    """Case history. `source` distinguishes user-confirmed from officially imported data."""
    __tablename__ = "status_events"
    __table_args__ = (
        CheckConstraint("source IN ('user_confirmed','official_import','system')", name="source_kind"),
    )
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    applicant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id",
                                                                                          ondelete="CASCADE"))
    track: Mapped[str] = mapped_column(String(30), nullable=False)  # petition|nvc|fees|documents|visa|stage|correspondence
    status: Mapped[str] = mapped_column(String(80), nullable=False)
    occurred_on: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    source_ref: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ActionItem(IdMixin, TimestampMixin, Base):
    """User-confirmed progress on roadmap/checklist items (M02, M11, M12, M15)."""
    __tablename__ = "action_items"
    __table_args__ = (UniqueConstraint("case_id", "applicant_id", "key", name="case_applicant_key"),)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    applicant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id",
                                                                                          ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(20), default="todo", nullable=False)  # todo|in_progress|done|not_applicable
    note: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
