import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin, utcnow

MONEY = Numeric(14, 2)


class SponsorHousehold(IdMixin, TimestampMixin, Base):
    """A distinct sponsor household. Raw evidence inside it is private to owner_user_id by default."""
    __tablename__ = "sponsor_households"
    __table_args__ = (
        CheckConstraint("role IN ('petitioner','joint_sponsor')", name="role_kind"),
        CheckConstraint("geography IN ('contiguous','alaska','hawaii')", name="geo_kind"),
        CheckConstraint("current_income IS NULL OR current_income >= 0", name="income_nonneg"),
    )
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="joint_sponsor", nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id",
                                                                                           ondelete="SET NULL"))
    shared_summary_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    geography: Mapped[str] = mapped_column(String(12), default="contiguous", nullable=False)
    sponsor_domicile_us: Mapped[bool | None] = mapped_column(Boolean)
    sponsor_age_18_plus: Mapped[bool | None] = mapped_column(Boolean)
    sponsor_is_usc: Mapped[bool | None] = mapped_column(Boolean)
    sponsor_active_duty_military: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    current_income: Mapped[Decimal | None] = mapped_column(MONEY)
    current_income_source: Mapped[str | None] = mapped_column(String(40))
    income_continuing: Mapped[bool | None] = mapped_column(Boolean)
    vehicles_owned: Mapped[int | None] = mapped_column(Integer)
    planning_buffer: Mapped[Decimal | None] = mapped_column(MONEY)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class HouseholdMember(IdMixin, TimestampMixin, Base):
    __tablename__ = "household_members"
    __table_args__ = (
        CheckConstraint("relationship IN ('spouse','child','tax_dependent','prior_sponsored','relative_living')",
                        name="rel_kind"),
        CheckConstraint("current_income IS NULL OR current_income >= 0", name="income_nonneg"),
    )
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sponsor_households.id",
                                                                                   ondelete="CASCADE"), nullable=False,
                                                    index=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    relationship: Mapped[str] = mapped_column(String(20), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    listed_on_tax_return: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    lives_with_sponsor_6_months: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    related_by_birth_marriage_adoption: Mapped[bool | None] = mapped_column(Boolean)
    include_optional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    will_sign_i864a: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    current_income: Mapped[Decimal | None] = mapped_column(MONEY)
    applicant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id",
                                                                                          ondelete="SET NULL"))


class SponsorAssignment(IdMixin, Base):
    __tablename__ = "sponsor_assignments"
    __table_args__ = (UniqueConstraint("household_id", "applicant_id"),)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sponsor_households.id",
                                                                                   ondelete="CASCADE"), nullable=False,
                                                    index=True)
    applicant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id", ondelete="CASCADE"),
                                                    nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Asset(IdMixin, TimestampMixin, Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint("gross_value IS NULL OR gross_value >= 0", name="value_nonneg"),
        CheckConstraint("liabilities >= 0", name="liab_nonneg"),
        CheckConstraint("ownership_share > 0 AND ownership_share <= 1", name="share_range"),
        CheckConstraint("owner_kind IN ('sponsor','member','immigrant')", name="owner_kind"),
    )
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sponsor_households.id",
                                                                                   ondelete="CASCADE"), nullable=False,
                                                    index=True)
    owner_kind: Mapped[str] = mapped_column(String(10), default="sponsor", nullable=False)
    owner_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("household_members.id",
                                                                                             ondelete="CASCADE"))
    owner_applicant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("applicants.id",
                                                                                                ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    gross_value: Mapped[Decimal | None] = mapped_column(MONEY)
    liabilities: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"), nullable=False)
    ownership_share: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("1"), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    fx_rate_to_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    fx_rate_date: Mapped[date | None] = mapped_column(Date)
    valuation_date: Mapped[date | None] = mapped_column(Date)
    convertible_within_one_year: Mapped[bool | None] = mapped_column(Boolean)
    has_appraisal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(80))
    primary_transport: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evidence_document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("documents.id",
                                                                                                  ondelete="SET NULL"))


class TaxRecord(IdMixin, TimestampMixin, Base):
    """Historical reported tax income. Descriptive evidence only — never the eligibility test."""
    __tablename__ = "tax_records"
    __table_args__ = (
        CheckConstraint("source IN ('transcript','return','w2','1099','user_entered')", name="source_kind"),
        CheckConstraint("tax_year BETWEEN 1990 AND 2100", name="year_range"),
    )
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sponsor_households.id",
                                                                                   ondelete="CASCADE"), nullable=False,
                                                    index=True)
    member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("household_members.id",
                                                                                       ondelete="CASCADE"))
    tax_year: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(14), nullable=False)
    filing_status: Mapped[str | None] = mapped_column(String(40))
    total_income: Mapped[Decimal | None] = mapped_column(MONEY)
    wages: Mapped[Decimal | None] = mapped_column(MONEY)
    employer: Mapped[str | None] = mapped_column(String(120))
    document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("documents.id",
                                                                                         ondelete="SET NULL"))
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Assessment(IdMixin, Base):
    """Immutable snapshot of an evaluation. Changes create a new row and supersede the old one."""
    __tablename__ = "assessments"
    __table_args__ = (CheckConstraint("status IN ('current','superseded')", name="status_kind"),)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    household_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sponsor_households.id",
                                                                                   ondelete="CASCADE"), nullable=False,
                                                    index=True)
    evaluation_date: Mapped[date] = mapped_column(Date, nullable=False)
    input_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict] = mapped_column(JSONB, nullable=False)
    determination: Mapped[str] = mapped_column(String(40), nullable=False)
    status_label: Mapped[str] = mapped_column(String(40), nullable=False)
    rule_refs: Mapped[list] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="current", nullable=False)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_reason: Mapped[str | None] = mapped_column(String(80))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
