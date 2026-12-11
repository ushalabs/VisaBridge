"""M06 — version-aware form catalogue (general information; not legal advice, no filing)."""
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.errors import AppError, not_found
from app.policies.registry import RuleUnavailable, get_rule

router = APIRouter(prefix="/api/forms", tags=["forms"])


def _catalogue(db: Session):
    try:
        return get_rule(db, "us.forms", utcnow().date())
    except RuleUnavailable as e:
        raise AppError(503, "rule_unavailable", str(e)) from e


def _decorate(rule, form: dict) -> dict:
    stale = utcnow().date() - rule.verified_on > timedelta(days=int(rule.payload.get("freshness_days", 180)))
    return form | {"verified_on": rule.verified_on.isoformat(), "catalogue_version": rule.version,
                   "freshness": "stale" if stale else "current",
                   "reviewer_status": rule.reviewer_status,
                   "scope_note": "General description and clerical preparation help only. VisaBridge does not tell "
                                 "you which forms to file, does not sign or submit forms, and does not represent you."}


@router.get("")
def list_forms(db: Session = Depends(get_db)):
    r = _catalogue(db)
    return [_decorate(r, f) for f in r.payload["forms"]]


@router.get("/{code}")
def get_form(code: str, db: Session = Depends(get_db)):
    r = _catalogue(db)
    f = next((f for f in r.payload["forms"] if f["code"].lower() == code.lower()), None)
    if f is None:
        raise not_found("form")
    return _decorate(r, f)
