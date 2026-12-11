import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.cases.models import CATEGORIES, STAGES

ID_PATTERN = r"^[A-Z]{3}\d{10}$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseIn(Strict):
    title: str = Field(min_length=1, max_length=120)
    category: str
    priority_date: date | None = None
    filing_date: date | None = None
    approval_date: date | None = None
    receipt_number: str | None = Field(default=None, pattern=ID_PATTERN)
    nvc_case_number: str | None = Field(default=None, pattern=ID_PATTERN)
    consular_post: str | None = Field(default=None, max_length=64)
    chargeability_country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    dq_date: date | None = None
    stage: str = "petition_approved"
    country_code: str = Field(default="US", pattern="^(US|CA|GB|AU)$")

    @model_validator(mode="after")
    def _check(self):
        if self.category not in CATEGORIES:
            raise ValueError(f"unsupported category {self.category}")
        if self.stage not in STAGES:
            raise ValueError("unknown stage")
        if self.filing_date and self.approval_date and self.approval_date < self.filing_date:
            raise ValueError("approval_date cannot be before filing_date")
        if self.priority_date and self.priority_date > date.today():
            raise ValueError("priority_date cannot be in the future")
        return self


class CasePatch(Strict):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    priority_date: date | None = None
    filing_date: date | None = None
    approval_date: date | None = None
    receipt_number: str | None = Field(default=None, pattern=ID_PATTERN)
    nvc_case_number: str | None = Field(default=None, pattern=ID_PATTERN)
    consular_post: str | None = Field(default=None, max_length=64)
    chargeability_country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    dq_date: date | None = None
    stage: str | None = None
    expected_version: int | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.stage is not None and self.stage not in STAGES:
            raise ValueError("unknown stage")
        return self


class CaseOut(BaseModel):
    id: uuid.UUID
    title: str
    country_code: str
    process: str
    category: str
    priority_date: date | None
    filing_date: date | None
    approval_date: date | None
    receipt_number_masked: str | None
    nvc_case_number_masked: str | None
    consular_post: str | None
    chargeability_country: str | None
    dq_date: date | None
    stage: str
    stage_source: str
    archived: bool
    my_role: str
    is_synthetic: bool
    version: int
    created_at: datetime
    updated_at: datetime


class StatusEventIn(Strict):
    track: str = Field(pattern="^(petition|nvc|fees|documents|visa|stage|correspondence)$")
    status: str = Field(min_length=1, max_length=80)
    occurred_on: date | None = None
    applicant_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=2000)


class InvitationIn(Strict):
    email: EmailStr
    role: str = Field(pattern="^(derivative|sponsor|collaborator)$")
    applicant_id: uuid.UUID | None = None
    consent_confirmed: bool


class AcceptIn(Strict):
    token: str = Field(min_length=10, max_length=200)


class ActionItemIn(Strict):
    state: str = Field(pattern="^(todo|in_progress|done|not_applicable)$")
    applicant_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=2000)
