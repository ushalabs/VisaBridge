import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

RELATIONSHIPS = ("self", "spouse", "child")
MARITAL = ("single", "married", "divorced", "widowed", "separated", "annulled")
ACCOMPANYING = ("accompanying", "follow_to_join", "undecided")


class Applicant(IdMixin, TimestampMixin, Base):
    __tablename__ = "applicants"
    __table_args__ = (
        CheckConstraint("role IN ('principal','derivative')", name="role_kind"),
        CheckConstraint("relationship_to_principal IN ('self','spouse','child')", name="rel_kind"),
    )
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    relationship_to_principal: Mapped[str] = mapped_column(String(10), nullable=False)
    given_name: Mapped[str] = mapped_column(String(80), nullable=False)
    family_name: Mapped[str] = mapped_column(String(80), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    marital_status: Mapped[str | None] = mapped_column(String(12))
    passport_expiry: Mapped[date | None] = mapped_column(Date)
    accompanying: Mapped[str] = mapped_column(String(16), default="undecided", nullable=False)
    ds260_status: Mapped[str] = mapped_column(String(20), default="not_started", nullable=False)
    fee_status: Mapped[str] = mapped_column(String(20), default="unknown", nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
