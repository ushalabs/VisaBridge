"""Integration test harness: real PostgreSQL + real Alembic migrations."""
import os
import re
import uuid

os.environ.setdefault("VB_DATABASE_URL", "postgresql+psycopg://vb:vbtest@127.0.0.1:55432/vb_test")
os.environ.setdefault("VB_ENV", "test")
os.environ.setdefault("VB_ENABLE_DEV_ENDPOINTS", "true")
os.environ.setdefault("VB_STORAGE_DIR", "./var/test-storage")
os.environ.setdefault("VB_BILLING_TEST_WEBHOOK_SECRET", "test-webhook-secret")

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.security import limiter
from app.core.db import Base, get_engine, session_factory

HERE = os.path.dirname(os.path.dirname(__file__))
PASSWORD = "correct horse battery staple"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(os.path.join(HERE, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(HERE, "migrations"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    yield
    names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    with get_engine().begin() as c:
        c.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    limiter.reset()


@pytest.fixture
def db():
    with session_factory()() as s:
        yield s


@pytest.fixture(scope="session")
def app():
    from app.main import create_app

    return create_app()


class Client(TestClient):
    """TestClient that performs the CSRF double-submit automatically."""

    def request(self, method, url, *a, **kw):
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            if "vb_csrf" not in self.cookies:
                super().request("GET", "/api/auth/csrf")
            headers = dict(kw.pop("headers", None) or {})
            headers.setdefault("x-csrf-token", self.cookies.get("vb_csrf"))
            kw["headers"] = headers
        return super().request(method, url, *a, **kw)


@pytest.fixture
def client(app):
    return Client(app)


@pytest.fixture
def new_client(app):
    return lambda: Client(app)


def drain_jobs():
    from app.jobs.queue import drain
    from app.worker import _load_handlers

    _load_handlers()
    return drain(session_factory())


def mailbox(c, email):
    return c.get("/api/dev/mailbox", params={"to": email}).json()


def token_from_mail(c, email, template):
    msgs = [m for m in mailbox(c, email) if m["template"] == template]
    assert msgs, f"no {template} mail for {email}"
    return re.search(r"token=([\w-]+)", msgs[0]["body"]).group(1)


def register_and_login(c, email=None, name="Test User", password=PASSWORD):
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = c.post("/api/auth/register", json={"email": email, "password": password, "display_name": name,
                                           "accept_terms": True, "terms_version": "2026-12"})
    assert r.status_code == 202, r.text
    tok = token_from_mail(c, email, "verify_email")
    assert c.post("/api/auth/verify-email", json={"token": tok}).status_code == 200
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return email


def make_case(c, **kw):
    body = {"title": "Synthetic F4 case", "category": "F4", "priority_date": "2008-03-15",
            "consular_post": "Islamabad", "chargeability_country": "PK", "stage": "nvc_processing"} | kw
    r = c.post("/api/cases", json=body)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture(autouse=True)
def _policies(_schema):
    """Load the verified policy datasets (published) for every test; TRUNCATE in _clean removes them."""
    from app.policies.registry import import_files

    with session_factory()() as s, s.begin():
        import_files(s, publish=True)
    yield
