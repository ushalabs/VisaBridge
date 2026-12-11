import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, utcnow


class Ds260Worksheet(IdMixin, Base):
    """Personal preparation notes per applicant. Deliberately excludes passport/ID numbers and CEAC credentials."""
    __tablename__ = "ds260_worksheets"
    __table_args__ = (UniqueConstraint("applicant_id"),)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    applicant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id", ondelete="CASCADE"),
                                                    nullable=False)
    sections: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    confirmed: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)  # section -> ISO timestamp of user confirmation
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
