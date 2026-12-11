import time
import uuid

import pyotp

from app.auth.models import User, UserRole
from tests.conftest import PASSWORD, register_and_login, token_from_mail


def test_register_verify_login_logout(client):
    email = register_and_login(client)
    me = client.get("/api/auth/me").json()["user"]
    assert me["email"] == email and me["email_verified"]
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_login_requires_verified_email(client):
    client.post("/api/auth/register", json={"email": "unv@example.com", "password": PASSWORD,
                                            "display_name": "U", "accept_terms": True, "terms_version": "2026-12"})
    r = client.post("/api/auth/login", json={"email": "unv@example.com", "password": PASSWORD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"


def test_register_requires_terms_and_strong_password(client):
    base = {"email": "x@example.com", "display_name": "X", "terms_version": "2026-12"}
    r = client.post("/api/auth/register", json=base | {"password": PASSWORD, "accept_terms": False})
    assert r.json()["error"]["code"] == "terms_required"
    r = client.post("/api/auth/register", json=base | {"password": "short", "accept_terms": True})
    assert r.status_code == 422 and r.json()["error"]["code"] == "weak_password"


def test_register_no_enumeration(client):
    register_and_login(client, email="dup@example.com")
    r = client.post("/api/auth/register", json={"email": "dup@example.com", "password": PASSWORD,
                                                "display_name": "D", "accept_terms": True, "terms_version": "2026-12"})
    assert r.status_code == 202 and r.json() == {"status": "verification_sent"}


def test_mass_assignment_rejected(client):
    r = client.post("/api/auth/register", json={"email": "m@example.com", "password": PASSWORD, "display_name": "M",
                                                "accept_terms": True, "terms_version": "2026-12",
                                                "roles": ["admin"]})
    assert r.status_code == 422


def test_csrf_required(app):
    from fastapi.testclient import TestClient

    raw = TestClient(app)
    r = raw.post("/api/auth/login", json={"email": "a@example.com", "password": "x"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"
    raw.get("/api/auth/csrf")
    r = raw.post("/api/auth/login", json={"email": "a@example.com", "password": "x"},
                 headers={"x-csrf-token": "wrong"})
    assert r.status_code == 403


def test_lockout_after_failures(client):
    email = register_and_login(client)
    client.post("/api/auth/logout")
    for _ in range(5):
        assert client.post("/api/auth/login", json={"email": email, "password": "wrong password!!"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 423


def test_rate_limit_on_login(client):
    codes = [client.post("/api/auth/login", json={"email": f"n{i}@example.com", "password": "zzzzzzzzzzzz"})
             .status_code for i in range(31)]
    assert codes[-1] == 429


def test_password_reset_revokes_sessions(client, new_client):
    email = register_and_login(client)
    other = new_client()
    other.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert other.get("/api/auth/me").status_code == 200
    client.post("/api/auth/password/forgot", json={"email": email})
    tok = token_from_mail(client, email, "password_reset")
    assert client.post("/api/auth/password/reset", json={"token": tok, "new_password": "another long passphrase"}
                       ).status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    # token is single use
    assert client.post("/api/auth/password/reset", json={"token": tok, "new_password": "yet another passphrase"}
                       ).status_code == 400
    assert client.post("/api/auth/login", json={"email": email, "password": "another long passphrase"}
                       ).status_code == 200


def test_session_revocation_and_listing(client, new_client):
    email = register_and_login(client)
    other = new_client()
    other.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    sessions = client.get("/api/auth/sessions").json()
    assert len(sessions) == 2
    other_id = next(s["id"] for s in sessions if not s["current"])
    assert client.delete(f"/api/auth/sessions/{other_id}").status_code == 200
    assert other.get("/api/auth/me").status_code == 401


def test_session_rotates_on_login(client):
    email = register_and_login(client)
    first = client.cookies.get("vb_session")
    client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert client.cookies.get("vb_session") != first
    from fastapi.testclient import TestClient
    stale = TestClient(client.app, cookies={"vb_session": first})
    assert stale.get("/api/auth/me").status_code == 401


def test_expired_session_rejected(client, db):
    from sqlalchemy import update

    from app.auth.models import Session
    from app.core.db import utcnow

    register_and_login(client)
    db.execute(update(Session).values(expires_at=utcnow()))
    db.commit()
    assert client.get("/api/auth/me").status_code == 401


def _make_privileged(db, email, role="reviewer"):
    u = db.query(User).filter_by(email=email).one()
    db.add(UserRole(user_id=u.id, role=role))
    db.commit()


def test_mfa_enforced_for_privileged(client, db):
    email = register_and_login(client)
    _make_privileged(db, email, "admin")
    r = client.get("/api/admin/overview")
    assert r.status_code in (403, 404)  # admin router may not exist yet; when it does, enrollment is required
    enroll = client.post("/api/auth/mfa/enroll").json()
    totp = pyotp.TOTP(enroll["secret"])
    assert client.post("/api/auth/mfa/activate", json={"code": totp.now()}).status_code == 200
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()
    assert r["mfa_required"] is True
    # Privileged user without MFA verification cannot use the API
    assert client.get("/api/cases").json()["error"]["code"] == "mfa_required"
    # Replay of the code used at activation (same time step) is rejected
    assert client.post("/api/auth/mfa/verify", json={"code": totp.now()}).status_code == 401
    next_code = totp.at(time.time() + 30)
    assert client.post("/api/auth/mfa/verify", json={"code": next_code}).status_code == 200
    assert client.get("/api/cases").status_code == 200
    # replay of the same code
    assert client.post("/api/auth/mfa/verify", json={"code": next_code}).status_code == 401


def test_account_export_and_delete(client):
    from tests.conftest import make_case

    email = register_and_login(client)
    make_case(client)
    data = client.get("/api/me/export").json()
    assert data["account"]["email"] == email and len(data["owned_cases"]) == 1
    assert client.post("/api/me/delete", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/me/delete", json={"password": PASSWORD}).status_code == 200
    assert client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401


def test_onboarding(client):
    register_and_login(client)
    r = client.put("/api/me/onboarding", json={"destination_country": "US", "pathway": "family_F4",
                                               "current_stage": "nvc_processing", "chargeability_country": "PK",
                                               "consular_post": "Islamabad", "language": "ur"})
    assert r.status_code == 200 and r.json()["user"]["onboarded"] and r.json()["user"]["language"] == "ur"


def test_google_oidc_disabled(client):
    r = client.get("/api/auth/oidc/google/start")
    assert r.status_code == 503 and r.json()["error"]["code"] == "integration_disabled"


def test_dev_mailbox_hidden_outside_dev(client, monkeypatch):
    from app.core import config

    s = config.get_settings()
    monkeypatch.setattr(s, "enable_dev_endpoints", False)
    assert client.get("/api/dev/mailbox", params={"to": "a@b.test"}).status_code == 404


def test_unknown_uuid_404(client):
    register_and_login(client)
    assert client.get(f"/api/cases/{uuid.uuid4()}").status_code == 404


def test_forwarded_for_trusted_only_from_configured_proxy(monkeypatch):
    from starlette.requests import Request

    from app.auth.router import _client_ip
    from app.core import config

    def req(peer, xff):
        return Request({"type": "http", "client": (peer, 1), "headers": [(b"x-forwarded-for", xff.encode())]})

    s = config.get_settings()
    monkeypatch.setattr(s, "trusted_proxies", "")
    assert _client_ip(req("10.0.0.5", "203.0.113.9")) == "10.0.0.5"  # untrusted: header ignored
    monkeypatch.setattr(s, "trusted_proxies", "10.0.0.0/8")
    assert _client_ip(req("10.0.0.5", "203.0.113.9, 10.0.0.5")) == "203.0.113.9"
    assert _client_ip(req("192.0.2.1", "203.0.113.9")) == "192.0.2.1"
    assert _client_ip(req("10.0.0.5", "not-an-ip")) == "10.0.0.5"
