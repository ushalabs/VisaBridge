"""M01 — registration, verification, sessions, MFA, password reset, account export/deletion."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

from app.auth import security
from app.auth.deps import CSRF_COOKIE, SESSION_COOKIE, Principal, current_principal, optional_principal
from app.auth.models import Consent, EmailToken, Session, User
from app.auth.schemas import (
    CodeIn,
    EmailIn,
    LoginIn,
    OnboardingIn,
    PasswordConfirmIn,
    RegisterIn,
    ResetIn,
    SessionOut,
    TokenIn,
    UserOut,
)
from app.core import audit
from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt, hash_token, new_token
from app.core.db import get_db, utcnow
from app.core.errors import AppError, bad_request
from app.notifications.email import send_template

router = APIRouter(prefix="/api/auth", tags=["auth"])
me_router = APIRouter(prefix="/api/me", tags=["account"])
TERMS_VERSION = "2026-12"


def user_out(u: User, sess: Session | None = None) -> UserOut:
    return UserOut(id=u.id, email=u.email, display_name=u.display_name, email_verified=u.email_verified_at is not None,
                   roles=sorted(u.role_names), mfa_enabled=u.mfa_enabled,
                   mfa_verified=bool(sess and sess.mfa_verified), language=u.language,
                   onboarded=u.onboarded_at is not None, destination_country=u.destination_country,
                   pathway=u.pathway, current_stage=u.current_stage, chargeability_country=u.chargeability_country,
                   consular_post=u.consular_post, is_synthetic=u.is_synthetic)


def _client_ip(request: Request) -> str:
    """Peer address, or the first X-Forwarded-For hop when the peer is a configured trusted proxy."""
    import ipaddress

    peer = request.client.host if request.client else "unknown"
    trusted = [t.strip() for t in get_settings().trusted_proxies.split(",") if t.strip()]
    xff = request.headers.get("x-forwarded-for", "")
    if trusted and xff:
        try:
            ip = ipaddress.ip_address(peer)
            if any(ip in ipaddress.ip_network(t, strict=False) for t in trusted):
                first = xff.split(",")[0].strip()
                ipaddress.ip_address(first)
                return first
        except ValueError:
            pass
    return peer


def _rate(key: str, limit: int, window: int):
    if not security.limiter.allow(key, limit * get_settings().auth_rate_limit_scale, window):
        raise AppError(429, "rate_limited", "too many attempts, try again later")


def _set_csrf(response: Response) -> str:
    tok = new_token(24)
    response.set_cookie(CSRF_COOKIE, tok, httponly=False, samesite="lax", secure=get_settings().cookie_secure,
                        path="/")
    return tok


def _issue_email_token(db: DbSession, user: User, purpose: str, ttl: timedelta) -> str:
    db.execute(update(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == purpose,
                                        EmailToken.used_at.is_(None)).values(used_at=utcnow()))
    raw = new_token()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=hash_token(raw), expires_at=utcnow() + ttl))
    return raw


def _consume_email_token(db: DbSession, raw: str, purpose: str) -> User:
    tok = db.execute(select(EmailToken).where(EmailToken.token_hash == hash_token(raw),
                                              EmailToken.purpose == purpose).with_for_update()).scalar_one_or_none()
    if tok is None or tok.used_at is not None or tok.expires_at <= utcnow():
        raise bad_request("link is invalid or expired", code="invalid_token")
    tok.used_at = utcnow()
    user = db.get(User, tok.user_id)
    if user is None or user.deleted_at is not None:
        raise bad_request("link is invalid or expired", code="invalid_token")
    return user


@router.get("/csrf")
def csrf(response: Response):
    return {"csrf_token": _set_csrf(response)}


@router.post("/register", status_code=202)
def register(body: RegisterIn, request: Request, db: DbSession = Depends(get_db)):
    _rate(f"register:{_client_ip(request)}", 10, 3600)
    if not body.accept_terms or body.terms_version != TERMS_VERSION:
        raise bad_request("you must accept the current terms and privacy notice", code="terms_required")
    email = body.email.lower()
    problems = security.password_problems(body.password, email)
    if problems:
        raise AppError(422, "weak_password", "password " + "; ".join(problems))
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is None:
        user = User(id=uuid.uuid4(), email=email, password_hash=security.hash_password(body.password),
                    display_name=body.display_name.strip(), language=body.language)
        db.add(user)
        db.flush()
        for kind in ("terms", "privacy"):
            db.add(Consent(user_id=user.id, kind=kind, version=TERMS_VERSION))
        raw = _issue_email_token(db, user, "verify", timedelta(hours=24))
        send_template(db, email, "verify_email", link=f"{get_settings().public_base_url}/verify-email?token={raw}")
        audit.record(db, "auth.register", actor=user, resource_type="user", resource_id=user.id)
    # Identical response whether or not the address exists (no account enumeration).
    return {"status": "verification_sent"}


@router.post("/verify-email")
def verify_email(body: TokenIn, db: DbSession = Depends(get_db)):
    user = _consume_email_token(db, body.token, "verify")
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    audit.record(db, "auth.email_verified", actor=user, resource_type="user", resource_id=user.id)
    return {"status": "verified"}


@router.post("/resend-verification", status_code=202)
def resend(body: EmailIn, request: Request, db: DbSession = Depends(get_db)):
    _rate(f"resend:{body.email.lower()}", 3, 3600)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user and user.email_verified_at is None and user.deleted_at is None:
        raw = _issue_email_token(db, user, "verify", timedelta(hours=24))
        send_template(db, user.email, "verify_email", link=f"{get_settings().public_base_url}/verify-email?token={raw}")
    return {"status": "verification_sent"}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: DbSession = Depends(get_db)):
    s = get_settings()
    email = body.email.lower()
    _rate(f"login-ip:{_client_ip(request)}", 30, 300)
    _rate(f"login-email:{email}", 10, 300)
    user = db.execute(select(User).where(User.email == email).with_for_update()).scalar_one_or_none()
    now = utcnow()
    if user and user.locked_until and user.locked_until > now:
        security.verify_password(None, body.password)  # equalize timing
        raise AppError(423, "account_locked", "too many failed attempts; try again later")
    ok = security.verify_password(user.password_hash if user else None, body.password)
    if not ok or user is None or not user.is_active or user.deleted_at is not None:
        if user is not None:
            user.failed_logins += 1
            if user.failed_logins >= s.login_max_failures:
                user.locked_until = now + timedelta(minutes=s.login_lockout_minutes)
                user.failed_logins = 0
                audit.record(db, "auth.locked", actor=user, resource_type="user", resource_id=user.id)
        # Commit the failure counter even though we return an error.
        db.commit()
        raise AppError(401, "invalid_credentials", "email or password is incorrect")
    if user.email_verified_at is None:
        raise AppError(403, "email_not_verified", "verify your email address before signing in")
    user.failed_logins, user.locked_until = 0, None
    # Session fixation defence: any presented session is revoked and a fresh one issued.
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        db.execute(update(Session).where(Session.token_hash == hash_token(old)).values(revoked_at=now))
    raw = new_token()
    sess = Session(id=uuid.uuid4(), user_id=user.id, token_hash=hash_token(raw), created_at=now, last_seen_at=now,
                   expires_at=now + timedelta(hours=s.session_absolute_hours), mfa_verified=False,
                   user_agent=(request.headers.get("user-agent") or "")[:200])
    db.add(sess)
    response.set_cookie(SESSION_COOKIE, raw, httponly=True, samesite="lax", secure=s.cookie_secure, path="/",
                        max_age=s.session_absolute_hours * 3600)
    _set_csrf(response)
    audit.record(db, "auth.login", actor=user, resource_type="session", resource_id=sess.id)
    return {"user": user_out(user, sess), "mfa_required": user.mfa_enabled,
            "mfa_enrollment_required": user.is_privileged and not user.mfa_enabled}


@router.post("/mfa/verify")
def mfa_verify(body: CodeIn, request: Request, p: Principal | None = Depends(optional_principal),
               db: DbSession = Depends(get_db)):
    if p is None:
        raise AppError(401, "unauthenticated", "sign in required")
    _rate(f"mfa:{p.user.id}", 10, 300)
    if not p.user.mfa_enabled:
        raise bad_request("MFA is not enabled", code="mfa_not_enabled")
    counter = security.verify_totp(decrypt(p.user.mfa_secret_enc) or "", body.code, p.user.mfa_last_counter)
    if counter is None:
        audit.record(db, "auth.mfa_failed", actor=p.user)
        raise AppError(401, "invalid_code", "the code is incorrect or already used")
    p.user.mfa_last_counter = counter
    p.session.mfa_verified = True
    audit.record(db, "auth.mfa_verified", actor=p.user, resource_type="session", resource_id=p.session.id)
    return {"user": user_out(p.user, p.session)}


@router.post("/mfa/enroll")
def mfa_enroll(p: Principal | None = Depends(optional_principal), db: DbSession = Depends(get_db)):
    if p is None:
        raise AppError(401, "unauthenticated", "sign in required")
    if p.user.mfa_enabled:
        raise bad_request("MFA already enabled", code="mfa_already_enabled")
    secret = security.new_totp_secret()
    p.user.mfa_secret_enc = encrypt(secret)
    return {"secret": secret, "otpauth_uri": security.totp_uri(secret, p.user.email)}


@router.post("/mfa/activate")
def mfa_activate(body: CodeIn, p: Principal | None = Depends(optional_principal), db: DbSession = Depends(get_db)):
    if p is None:
        raise AppError(401, "unauthenticated", "sign in required")
    secret = decrypt(p.user.mfa_secret_enc)
    if not secret or p.user.mfa_enabled:
        raise bad_request("start enrollment first", code="mfa_not_pending")
    counter = security.verify_totp(secret, body.code, None)
    if counter is None:
        raise AppError(401, "invalid_code", "the code is incorrect")
    p.user.mfa_enabled, p.user.mfa_last_counter = True, counter
    p.session.mfa_verified = True
    audit.record(db, "auth.mfa_enabled", actor=p.user)
    return {"user": user_out(p.user, p.session)}


@router.post("/logout")
def logout(response: Response, p: Principal | None = Depends(optional_principal), db: DbSession = Depends(get_db)):
    if p:
        p.session.revoked_at = utcnow()
        audit.record(db, "auth.logout", actor=p.user, resource_type="session", resource_id=p.session.id)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"status": "signed_out"}


@router.get("/me")
def me(p: Principal | None = Depends(optional_principal)):
    if p is None:
        raise AppError(401, "unauthenticated", "sign in required")
    return {"user": user_out(p.user, p.session),
            "mfa_required": p.user.mfa_enabled and not p.session.mfa_verified}


@router.post("/password/forgot", status_code=202)
def forgot(body: EmailIn, request: Request, db: DbSession = Depends(get_db)):
    _rate(f"forgot:{_client_ip(request)}", 10, 3600)
    _rate(f"forgot-email:{body.email.lower()}", 3, 3600)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user and user.deleted_at is None:
        raw = _issue_email_token(db, user, "reset", timedelta(hours=1))
        send_template(db, user.email, "password_reset", link=f"{get_settings().public_base_url}/reset-password?token={raw}")
    return {"status": "reset_sent_if_account_exists"}


@router.post("/password/reset")
def reset(body: ResetIn, db: DbSession = Depends(get_db)):
    user = _consume_email_token(db, body.token, "reset")
    problems = security.password_problems(body.new_password, user.email)
    if problems:
        raise AppError(422, "weak_password", "password " + "; ".join(problems))
    user.password_hash = security.hash_password(body.new_password)
    user.failed_logins, user.locked_until = 0, None
    db.execute(update(Session).where(Session.user_id == user.id, Session.revoked_at.is_(None))
               .values(revoked_at=utcnow()))
    audit.record(db, "auth.password_reset", actor=user, resource_type="user", resource_id=user.id)
    return {"status": "password_updated"}


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    rows = db.execute(select(Session).where(Session.user_id == p.user.id, Session.revoked_at.is_(None),
                                            Session.expires_at > utcnow()).order_by(Session.created_at.desc())
                      ).scalars().all()
    return [SessionOut(id=r.id, created_at=r.created_at, last_seen_at=r.last_seen_at, current=r.id == p.session.id,
                       user_agent=r.user_agent) for r in rows]


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    sess = db.get(Session, session_id)
    if sess is None or sess.user_id != p.user.id:
        raise AppError(404, "not_found", "session not found")
    sess.revoked_at = utcnow()
    audit.record(db, "auth.session_revoked", actor=p.user, resource_type="session", resource_id=sess.id)
    return {"status": "revoked"}


@router.get("/oidc/google/start")
def google_start():
    if not get_settings().google_oidc_client_id:
        raise AppError(503, "integration_disabled", "Google sign-in is not configured for this environment")
    raise AppError(501, "not_implemented", "Google OIDC flow requires owner-approved client configuration")


# ---- account (/api/me) ----

@me_router.put("/onboarding")
def onboarding(body: OnboardingIn, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    u = p.user
    for k, v in body.model_dump().items():
        setattr(u, k, v)
    u.onboarded_at = u.onboarded_at or utcnow()
    return {"user": user_out(u, p.session)}


@me_router.get("/export")
def export_account(p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    from app.cases.service import export_user_data

    audit.record(db, "account.exported", actor=p.user)
    return export_user_data(db, p.user)


@me_router.post("/delete")
def delete_account(body: PasswordConfirmIn, response: Response, p: Principal = Depends(current_principal),
                   db: DbSession = Depends(get_db)):
    if not security.verify_password(p.user.password_hash, body.password):
        raise AppError(401, "invalid_credentials", "password is incorrect")
    from app.cases.service import delete_user_data

    delete_user_data(db, p.user)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"status": "deleted"}
