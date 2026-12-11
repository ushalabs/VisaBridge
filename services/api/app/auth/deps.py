"""Request authentication dependencies and CSRF middleware."""
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.auth.models import Session, User
from app.core.config import get_settings
from app.core.crypto import constant_time_eq, hash_token
from app.core.db import get_db, utcnow
from app.core.errors import AppError

SESSION_COOKIE = "vb_session"
CSRF_COOKIE = "vb_csrf"
CSRF_HEADER = "x-csrf-token"
CSRF_EXEMPT_PREFIXES = ("/api/billing/webhooks/",)
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in UNSAFE and request.url.path.startswith("/api/") and not any(
            request.url.path.startswith(p) for p in CSRF_EXEMPT_PREFIXES
        ):
            cookie = request.cookies.get(CSRF_COOKIE, "")
            header = request.headers.get(CSRF_HEADER, "")
            if not cookie or not header or not constant_time_eq(cookie, header):
                return JSONResponse({"error": {"code": "csrf_failed", "message": "CSRF token missing or invalid",
                                               "details": None}}, status_code=403)
        return await call_next(request)


@dataclass
class Principal:
    user: User
    session: Session

    @property
    def id(self):
        return self.user.id


def _load(request: Request, db: DbSession) -> Principal | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    sess = db.execute(select(Session).where(Session.token_hash == hash_token(token))).scalar_one_or_none()
    now = utcnow()
    if sess is None or sess.revoked_at is not None or sess.expires_at <= now:
        return None
    s = get_settings()
    if now - sess.last_seen_at > timedelta(minutes=s.session_idle_minutes):
        sess.revoked_at = now
        return None
    user = db.get(User, sess.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    if now - sess.last_seen_at > timedelta(minutes=1):
        sess.last_seen_at = now
    return Principal(user=user, session=sess)


def optional_principal(request: Request, db: DbSession = Depends(get_db)) -> Principal | None:
    return _load(request, db)


def current_principal(request: Request, db: DbSession = Depends(get_db)) -> Principal:
    p = _load(request, db)
    if p is None:
        raise AppError(401, "unauthenticated", "sign in required")
    if p.user.is_privileged and p.user.mfa_enabled and not p.session.mfa_verified:
        raise AppError(401, "mfa_required", "complete multi-factor verification")
    return p


def require_role(*roles: str):
    """Platform-role gate. Privileged roles require MFA enrolled AND verified in this session."""
    def dep(p: Principal = Depends(current_principal)) -> Principal:
        if not (p.user.role_names & set(roles)):
            raise AppError(403, "forbidden", "role not permitted")
        if not p.user.mfa_enabled:
            raise AppError(403, "mfa_enrollment_required", "privileged roles must enroll in MFA")
        if not p.session.mfa_verified:
            raise AppError(401, "mfa_required", "complete multi-factor verification")
        return p
    return dep
