"""M11 — DS-260 preparation workspace. VisaBridge never submits to CEAC or asks for CEAC credentials."""
import html
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.core import audit
from app.core.db import get_db, utcnow
from app.core.errors import AppError, bad_request, not_found
from app.ds260.models import Ds260Worksheet
from app.ds260.validation import OFFICIAL, SECTIONS, Sections, check, completion
from app.family.models import Applicant

router = APIRouter(prefix="/api/cases/{case_id}/applicants/{applicant_id}/ds260", tags=["ds260"])


def _load(db, case_id, applicant_id, user, write=False):
    c, m = require_case(db, case_id, user, "view", allow_archived=not write)
    a = db.get(Applicant, applicant_id)
    if a is None or a.case_id != case_id or not (m.role == "owner" or (m.role == "derivative" and m.applicant_id == a.id)):
        raise not_found("applicant")
    ws = db.execute(select(Ds260Worksheet).where(Ds260Worksheet.applicant_id == a.id)).scalar_one_or_none()
    return c, a, ws


def _out(a, ws):
    s = Sections.model_validate(ws.sections if ws else {})
    return {"applicant_id": a.id, "sections": s.model_dump(mode="json"), "version": ws.version if ws else 0,
            "issues": check(s, a.date_of_birth, utcnow().date()), "completion": completion(s, ws.confirmed if ws else {}),
            "section_labels": SECTIONS, "official_instructions": OFFICIAL, "ds260_status": a.ds260_status,
            "notice": "Preparation worksheet only. Enter and submit the DS-260 yourself on the official CEAC site. "
                      "Do not enter passport numbers or passwords here."}


@router.get("")
def get_ws(case_id: uuid.UUID, applicant_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    _, a, ws = _load(db, case_id, applicant_id, p.user)
    return _out(a, ws)


class SaveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sections: Sections
    expected_version: int = Field(ge=0)


@router.put("")
def save(case_id: uuid.UUID, applicant_id: uuid.UUID, body: SaveIn, p: Principal = Depends(current_principal),
         db: DbSession = Depends(get_db)):
    _, a, ws = _load(db, case_id, applicant_id, p.user, write=True)
    if (ws.version if ws else 0) != body.expected_version:
        raise AppError(409, "version_conflict", "worksheet changed elsewhere; reload and try again")
    if ws is None:
        ws = Ds260Worksheet(case_id=case_id, applicant_id=a.id, sections={}, confirmed={}, version=0)
        db.add(ws)
    new = body.sections.model_dump(mode="json", exclude_none=True)
    # Editing a section removes its confirmation: the user must re-check it.
    ws.confirmed = {k: v for k, v in (ws.confirmed or {}).items() if (ws.sections or {}).get(k) == new.get(k)}
    ws.sections, ws.version, ws.updated_at = new, ws.version + 1, utcnow()
    if a.ds260_status == "not_started":
        a.ds260_status = "in_progress"
    db.flush()
    audit.record(db, "ds260.saved", actor=p.user, resource_type="applicant", resource_id=a.id, case_id=case_id)
    return _out(a, ws)


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section: str
    confirmed: bool


@router.post("/confirm")
def confirm(case_id: uuid.UUID, applicant_id: uuid.UUID, body: ConfirmIn, p: Principal = Depends(current_principal),
            db: DbSession = Depends(get_db)):
    _, a, ws = _load(db, case_id, applicant_id, p.user, write=True)
    if body.section not in SECTIONS:
        raise bad_request("unknown section")
    if ws is None or not ws.sections.get(body.section):
        raise bad_request("add information to this section first")
    conf = dict(ws.confirmed or {})
    if body.confirmed:
        conf[body.section] = utcnow().isoformat()
    else:
        conf.pop(body.section, None)
    ws.confirmed = conf
    return _out(a, ws)


@router.get("/export", response_class=HTMLResponse)
def export(case_id: uuid.UUID, applicant_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    _, a, ws = _load(db, case_id, applicant_id, p.user)
    e = html.escape
    s = Sections.model_validate(ws.sections if ws else {}).model_dump(mode="json")
    parts = [f"<h1>DS-260 preparation worksheet — {e(a.given_name)} {e(a.family_name)}</h1>",
             "<p><strong>Personal worksheet, not a submitted application.</strong> Submit the DS-260 yourself on the official "
             f"CEAC site. Instructions: <a href='{e(OFFICIAL)}'>{e(OFFICIAL)}</a></p>"]
    for key, label in SECTIONS.items():
        parts.append(f"<h2>{e(label)}</h2>")
        val = s.get(key)
        if not val:
            parts.append("<p>—</p>")
        elif isinstance(val, list):
            parts.append("<ul>" + "".join("<li>" + e(", ".join(f"{k}: {v}" for k, v in item.items() if v is not None)) + "</li>"
                                          for item in val) + "</ul>")
        else:
            parts.append("<p>" + e(", ".join(f"{k}: {v}" for k, v in val.items() if v)) + "</p>")
    audit.record(db, "ds260.exported", actor=p.user, resource_type="applicant", resource_id=a.id, case_id=case_id)
    return HTMLResponse("<!doctype html><meta charset='utf-8'><title>DS-260 worksheet</title>" + "".join(parts),
                        headers={"content-disposition": "attachment; filename=ds260-worksheet.html",
                                 "content-security-policy": "default-src 'none'"})
