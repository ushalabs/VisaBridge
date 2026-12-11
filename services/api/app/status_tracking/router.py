"""M09 — case and visa status tracking (separate tracks, source-tagged, never fabricated)."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.auth.models import Consent
from app.cases.access import require_case
from app.cases.models import StatusEvent
from app.core import audit
from app.core.crypto import decrypt
from app.core.db import get_db, utcnow
from app.core.errors import AppError, bad_request
from app.status_tracking.adapters import MANUAL_SOURCES, AdapterDisabled, AdapterError, USCISCaseStatusAdapter

router = APIRouter(prefix="/api/cases/{case_id}/status-tracking", tags=["status"])
TRACKS = {"petition": "I-130 petition (USCIS)", "nvc": "NVC case", "fees": "NVC fees", "documents": "NVC document review",
          "visa": "Individual visa application (CEAC)", "stage": "Case stage", "correspondence": "Correspondence"}
REFRESH_MIN_INTERVAL = timedelta(hours=1)


def get_adapter() -> USCISCaseStatusAdapter:
    return USCISCaseStatusAdapter()


@router.get("")
def overview(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user)
    events = db.execute(select(StatusEvent).where(StatusEvent.case_id == case_id)
                        .order_by(StatusEvent.created_at.desc())).scalars().all()
    tracks = []
    for key, label in TRACKS.items():
        latest = next((e for e in events if e.track == key), None)
        tracks.append({"track": key, "label": label, "latest": None if latest is None else {
            "status": latest.status, "occurred_on": latest.occurred_on, "source": latest.source,
            "recorded_at": latest.created_at, "applicant_id": latest.applicant_id}})
    return {"tracks": tracks, "adapters": [get_adapter().describe(), *MANUAL_SOURCES],
            "visa_availability_note": "Visa availability (Visa Bulletin) is tracked separately from case status.",
            "receipt_number_on_file": c.receipt_last4 is not None}


@router.post("/uscis/refresh")
def refresh(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db),
            adapter: USCISCaseStatusAdapter = Depends(get_adapter)):
    c, _ = require_case(db, case_id, p.user, "edit_case")
    desc = adapter.describe()
    if not desc["enabled"]:
        raise AppError(503, "integration_disabled", desc["reason"])
    receipt = decrypt(c.receipt_number_enc)
    if not receipt:
        raise bad_request("add the USCIS receipt number to the case first", code="receipt_missing")
    consent = db.execute(select(Consent).where(Consent.user_id == p.user.id, Consent.case_id == case_id,
                                               Consent.kind == "status_lookup", Consent.revoked_at.is_(None))).first()
    if consent is None:
        db.add(Consent(user_id=p.user.id, case_id=case_id, kind="status_lookup", version="2026-12"))
    last = db.execute(select(StatusEvent).where(StatusEvent.case_id == case_id, StatusEvent.track == "petition",
                                                StatusEvent.source == "official_import")
                      .order_by(StatusEvent.created_at.desc()).limit(1)).scalar_one_or_none()
    if last and utcnow() - last.created_at < REFRESH_MIN_INTERVAL:
        raise AppError(429, "refresh_throttled", "status was refreshed recently; try again later")
    try:
        st = adapter.lookup(receipt)
    except AdapterDisabled as e:
        raise AppError(503, "integration_disabled", str(e)) from e
    except AdapterError as e:
        audit.record(db, "status.uscis_lookup_failed", actor=p.user, case_id=case_id, meta={"code": e.code})
        raise AppError(502 if e.code != "rate_limited" else 429, e.code, str(e)) from e
    ev = StatusEvent(case_id=case_id, track="petition", status=st.status or "Unknown", source="official_import",
                     source_ref=st.source, note=st.description, created_by=p.user.id)
    db.add(ev)
    audit.record(db, "status.uscis_lookup", actor=p.user, case_id=case_id, meta={"source": st.source})
    return {"status": st.status, "source": st.source, "receipt_last4": st.receipt_last4}
