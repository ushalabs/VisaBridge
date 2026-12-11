"""Sponsor-household privacy. Raw financial evidence is private to the household owner by default.

full    — household owner (or case owner when the household has no separate sponsor account)
summary — case owner, once the sponsor shares a summary
none    — everyone else (derivatives, collaborators, other sponsors)
"""
from sqlalchemy.orm import Session

from app.cases.access import membership
from app.finance.models import SponsorHousehold


def household_access(db: Session, hh: SponsorHousehold, user) -> str:
    m = membership(db, hh.case_id, user.id)
    if m is None:
        return "none"
    if hh.owner_user_id == user.id:
        return "full"
    if hh.owner_user_id is None and m.role == "owner":
        return "full"
    if m.role == "owner" and hh.shared_summary_at is not None:
        return "summary"
    return "none"
