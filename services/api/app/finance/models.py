import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class SponsorHousehold(IdMixin, TimestampMixin, Base):
    """A distinct sponsor household. Raw evidence inside it is private to owner_user_id by default."""
    __tablename__ = "sponsor_households"
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id",
                                                                                           ondelete="SET NULL"))
    shared_summary_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
