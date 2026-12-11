import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterIn(Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    display_name: str = Field(min_length=1, max_length=120)
    accept_terms: bool
    terms_version: str = Field(max_length=20)
    language: str = Field(default="en", pattern="^(en|ur|ur-Latn)$")


class LoginIn(Strict):
    email: EmailStr
    password: str = Field(max_length=256)


class TokenIn(Strict):
    token: str = Field(min_length=10, max_length=200)


class EmailIn(Strict):
    email: EmailStr


class ResetIn(Strict):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(max_length=256)


class CodeIn(Strict):
    code: str = Field(min_length=6, max_length=8, pattern=r"^\d+$")


class PasswordConfirmIn(Strict):
    password: str = Field(max_length=256)


class OnboardingIn(Strict):
    destination_country: str = Field(pattern="^(US|CA|GB|AU)$")
    pathway: str = Field(max_length=32)
    current_stage: str = Field(max_length=40)
    chargeability_country: str = Field(pattern="^[A-Z]{2}$")
    consular_post: str | None = Field(default=None, max_length=64)
    language: str = Field(pattern="^(en|ur|ur-Latn)$")


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    email_verified: bool
    roles: list[str]
    mfa_enabled: bool
    mfa_verified: bool
    language: str
    onboarded: bool
    destination_country: str | None
    pathway: str | None
    current_stage: str | None
    chargeability_country: str | None
    consular_post: str | None
    is_synthetic: bool


class SessionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime
    current: bool
    user_agent: str | None
