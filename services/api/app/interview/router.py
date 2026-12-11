"""M15 — interview and arrival preparation checklist (user-confirmed progress, official links only)."""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.cases.models import ActionItem
from app.core.db import get_db, utcnow
from app.core.errors import AppError
from app.family.models import Applicant
from app.policies.registry import RuleUnavailable, get_rule

router = APIRouter(prefix="/api/cases/{case_id}/interview-prep", tags=["interview"])


@router.get("")
def checklist(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, m = require_case(db, case_id, p.user)
    try:
        r = get_rule(db, "us.interview_prep", utcnow().date())
    except RuleUnavailable as e:
        raise AppError(503, "rule_unavailable", str(e)) from e
    apps = db.execute(select(Applicant).where(Applicant.case_id == case_id).order_by(Applicant.created_at)).scalars().all()
    states = {(i.key, i.applicant_id): i.state for i in db.execute(
        select(ActionItem).where(ActionItem.case_id == case_id, ActionItem.key.like("interview.%"))).scalars()}
    items = []
    for it in r.payload["items"]:
        key = f"interview.{it['key']}"
        if it["scope"] == "case":
            items.append(it | {"action_key": key, "state": states.get((key, None), "todo"), "applicants": None})
        else:
            items.append(it | {"action_key": key, "applicants": [
                {"applicant_id": a.id, "name": f"{a.given_name} {a.family_name}", "state": states.get((key, a.id), "todo")}
                for a in apps if m.role == "owner" or m.applicant_id == a.id]})
    post_link = r.payload["post_links"].get(c.consular_post or "")
    return {"items": items, "post": c.consular_post, "post_instructions": post_link,
            "post_note": None if post_link else "No verified link for this post; use travel.state.gov post supplements.",
            "panel_physicians": r.payload["panel_physicians"], "source": r.ref(),
            "notice": "General preparation list. VisaBridge does not list physicians, give medical advice or predict outcomes."}
