"""Application settings loaded from environment variables (prefix VB_)."""
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VB_", env_file=None, extra="ignore")

    env: Literal["development", "test", "staging", "production"] = "development"
    database_url: str = "postgresql+psycopg://vb:vb@localhost:5432/vb"
    # Fernet key (urlsafe base64, 32 bytes). Required outside development/test.
    field_encryption_key: str = ""
    # HMAC key for webhook signatures of the local test billing adapter.
    billing_test_webhook_secret: str = ""
    cookie_secure: bool = False
    session_idle_minutes: int = 60 * 12
    session_absolute_hours: int = 24 * 7
    login_max_failures: int = 5
    login_lockout_minutes: int = 15
    enable_dev_endpoints: bool = False
    allow_demo_seed: bool = False
    storage_dir: str = "./var/storage"
    max_upload_bytes: int = 10 * 1024 * 1024
    max_pdf_pages: int = 30
    smtp_host: str = ""
    smtp_port: int = 1025
    mail_from: str = "VisaBridge <no-reply@visabridge.local>"
    public_base_url: str = "http://localhost:3000"
    google_oidc_client_id: str = ""
    release_version: str = Field(default="dev")
    git_commit: str = Field(default="unknown")
    source_fetch_enabled: bool = False
    log_level: str = "INFO"
    # Comma-separated IPs/CIDRs of reverse proxies (the web tier) whose X-Forwarded-For may be trusted.
    trusted_proxies: str = ""
    # Multiplier for auth rate limits. 1 in staging/production; raised only for local automated testing.
    auth_rate_limit_scale: int = 1

    @property
    def dev_like(self) -> bool:
        return self.env in ("development", "test")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.dev_like:
        missing = [n for n in ("field_encryption_key",) if not getattr(s, n)]
        if missing:
            raise RuntimeError(f"Missing required settings for {s.env}: {missing}")
        if s.enable_dev_endpoints:
            raise RuntimeError("Dev endpoints must not be enabled outside development/test")
        if s.auth_rate_limit_scale != 1:
            raise RuntimeError("auth_rate_limit_scale must be 1 outside development/test")
    return s
