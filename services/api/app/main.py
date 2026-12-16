"""FastAPI application factory."""
import logging
import time
import uuid

from fastapi import FastAPI, Request
from sqlalchemy import select, text

import app.all_models  # noqa: F401
from app.auth.deps import CSRFMiddleware
from app.auth.router import me_router
from app.auth.router import router as auth_router
from app.cases.router import router as cases_router
from app.core import errors
from app.core.config import get_settings
from app.core.db import session_factory
from app.core.logging import configure, request_id_var
from app.core.metrics import METRICS
from app.family.router import router as family_router

access_log = logging.getLogger("visabridge.access")
# Probe and scrape endpoints are called every few seconds and would drown the useful lines.
ACCESS_LOG_SKIP = frozenset({"/health/live", "/health/ready", "/metrics"})


def create_app() -> FastAPI:
    s = get_settings()
    configure(s.log_level)
    app = FastAPI(title="VisaBridge API", version=s.release_version,
                  docs_url="/api/docs" if s.dev_like else None, redoc_url=None,
                  openapi_url="/api/openapi.json" if s.dev_like else None)
    errors.install(app)
    app.add_middleware(CSRFMiddleware)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        if len(rid) > 64 or not rid.replace("-", "").isalnum():
            rid = uuid.uuid4().hex
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            elapsed = time.perf_counter() - start
            route = request.scope.get("route")
            template = getattr(route, "path", "unmatched")
            METRICS.observe(request.method, template, status, elapsed)
            # One line per request. Only the route TEMPLATE (e.g. /api/cases/{case_id}) is logged, never the raw path,
            # query string, headers, body or client address, so no personal data reaches the logs.
            if template not in ACCESS_LOG_SKIP:
                access_log.info("request", extra={"method": request.method, "route": template, "status": status,
                                                  "duration_ms": round(elapsed * 1000, 1), "request_id": rid})
            request_id_var.reset(token)
        response.headers["x-request-id"] = rid
        response.headers["cache-control"] = "no-store"
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["referrer-policy"] = "no-referrer"
        response.headers["x-frame-options"] = "DENY"
        return response

    for r in (auth_router, me_router, cases_router, family_router):
        app.include_router(r)
    _register_optional_routers(app)

    @app.get("/health/live", tags=["ops"])
    def live():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["ops"])
    def ready():
        try:
            with session_factory()() as db:
                db.execute(text("SELECT 1"))
                rev = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
        except Exception:  # noqa: BLE001
            return errors.JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ready", "schema_revision": rev}

    @app.get("/version", tags=["ops"])
    def version():
        return {"version": s.release_version, "commit": s.git_commit, "env": s.env}

    @app.get("/metrics", tags=["ops"])
    def metrics():
        from fastapi.responses import PlainTextResponse

        from app.jobs.models import Job

        with session_factory()() as db:
            depth = dict(db.execute(select(Job.status, text("count(*)")).group_by(Job.status)).all())
        return PlainTextResponse(METRICS.render(job_depth=depth))

    return app


def _register_optional_routers(app: FastAPI) -> None:
    """Routers for later-phase modules register here as they are implemented."""
    import importlib

    for mod in ("app.dev.router", "app.finance.router", "app.documents.router", "app.forms.router",
                "app.visa_bulletin.router", "app.forecasting.router", "app.status_tracking.router",
                "app.cspa.router", "app.ds260.router", "app.guidance.router", "app.notifications.router",
                "app.interview.router", "app.civil.router", "app.reviews.router", "app.billing.router", "app.admin.router"):
        try:
            m = importlib.import_module(mod)
        except ModuleNotFoundError as e:
            if e.name and mod.startswith(e.name):
                continue
            raise
        app.include_router(m.router)


app = create_app()
