"""Operational CLI.

    python -m app.cli seed-demo     # synthetic data only; refuses unless VB_ALLOW_DEMO_SEED=true and env is dev/test
    python -m app.cli verify-audit
"""
import os
import secrets
import sys
import uuid
from datetime import date

from sqlalchemy import select

import app.all_models  # noqa: F401
from app.auth.models import User, UserRole
from app.auth.security import hash_password
from app.cases.models import Case, CaseMembership, StatusEvent
from app.core.config import get_settings
from app.core.db import session_factory, utcnow
from app.family.models import Applicant

DEMO_DOMAIN = "demo.visabridge.example"


def seed_demo() -> int:
    s = get_settings()
    if not s.allow_demo_seed or s.env not in ("development", "test", "staging"):
        print("refusing: set VB_ALLOW_DEMO_SEED=true in a development/test (or owner-approved demo) environment",
              file=sys.stderr)
        return 2
    password = os.environ.get("VB_DEMO_PASSWORD") or secrets.token_urlsafe(12)
    with session_factory()() as db, db.begin():
        if db.execute(select(User).where(User.email == f"owner@{DEMO_DOMAIN}")).scalar_one_or_none():
            print("demo data already present; nothing to do")
            return 0
        users = {}
        for key, name, roles in [("owner", "Demo Applicant (synthetic)", []),
                                 ("sponsor", "Demo Sponsor (synthetic)", []),
                                 ("reviewer", "Demo Reviewer (SYNTHETIC - not a real professional)", ["reviewer"]),
                                 ("admin", "Demo Admin (synthetic)", ["admin"])]:
            u = User(id=uuid.uuid4(), email=f"{key}@{DEMO_DOMAIN}", password_hash=hash_password(password),
                     display_name=name, email_verified_at=utcnow(), is_synthetic=True)
            db.add(u)
            db.flush()
            for r in roles:
                db.add(UserRole(user_id=u.id, role=r))
            users[key] = u
        c = Case(id=uuid.uuid4(), owner_user_id=users["owner"].id, title="Synthetic F4 family (demo)", category="F4",
                 priority_date=date(2008, 3, 15), filing_date=date(2008, 3, 15), approval_date=date(2014, 6, 1),
                 dq_date=date(2025, 8, 10), consular_post="Islamabad",
                 chargeability_country="PK", stage="nvc_processing", is_synthetic=True)
        db.add(c)
        db.flush()
        db.add(CaseMembership(case_id=c.id, user_id=users["owner"].id, role="owner"))
        db.add(StatusEvent(case_id=c.id, track="stage", status="nvc_processing", source="user_confirmed",
                           note="Seeded synthetic case"))
        for role, rel, given, dob, marital in [("principal", "self", "Ayesha", date(1979, 4, 12), "married"),
                                               ("derivative", "spouse", "Bilal", date(1976, 9, 3), "married"),
                                               ("derivative", "child", "Sara", date(2005, 2, 28), "single"),
                                               ("derivative", "child", "Omar", date(2011, 11, 9), "single")]:
            db.add(Applicant(case_id=c.id, role=role, relationship_to_principal=rel, given_name=given,
                             family_name="Example", date_of_birth=dob, marital_status=marital,
                             passport_expiry=date(2029, 1, 1), accompanying="accompanying"))
        _seed_later_phases(db, c, users)
    print("Synthetic demo data created. Accounts (password from VB_DEMO_PASSWORD or shown once below):")
    for k in ("owner", "sponsor", "reviewer", "admin"):
        print(f"  {k}@{DEMO_DOMAIN}")
    if not os.environ.get("VB_DEMO_PASSWORD"):
        print(f"  generated password: {password}")
    print("Reviewer/admin accounts must enroll MFA on first sign-in.")
    return 0


def _seed_later_phases(db, case, users) -> None:
    import importlib

    for mod in ("app.policies.seed", "app.finance.seed", "app.visa_bulletin.seed", "app.forecasting.seed"):
        try:
            m = importlib.import_module(mod)
        except ModuleNotFoundError as e:
            if e.name and mod.startswith(e.name):
                continue
            raise
        m.seed(db, case, users)


def seed_sources() -> int:
    """Synthetic Visa Bulletin history and scheduling observations (labelled synthetic). Dev/test only, idempotent."""
    s = get_settings()
    if not s.allow_demo_seed or s.env not in ("development", "test"):
        print("refusing: synthetic sources are only for development/test with VB_ALLOW_DEMO_SEED=true", file=sys.stderr)
        return 2
    from app.forecasting.models import SchedulingObservation
    from app.forecasting.service import seed_synthetic as seed_obs
    from app.visa_bulletin.service import seed_synthetic as seed_vb

    with session_factory()() as db, db.begin():
        n = seed_vb(db)
        if not db.execute(select(SchedulingObservation).where(SchedulingObservation.provenance == "synthetic")).first():
            seed_obs(db)
    print(f"synthetic sources ready (new bulletins: {n})")
    return 0


def verify_audit() -> int:
    from app.core.audit import verify_chain

    with session_factory()() as db:
        ok, n = verify_chain(db)
    print(f"audit chain {'OK' if ok else 'BROKEN at index'} {n}")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    cmds = {"seed-demo": seed_demo, "seed-sources": seed_sources, "verify-audit": verify_audit}
    extra = _extra_commands()
    cmds.update(extra)
    if len(argv) < 2 or argv[1] not in cmds:
        print(f"usage: python -m app.cli [{'|'.join(cmds)}]", file=sys.stderr)
        return 2
    return cmds[argv[1]](*argv[2:])


def _extra_commands() -> dict:
    try:
        from app.policies.cli import COMMANDS
    except ModuleNotFoundError:
        return {}
    return COMMANDS


if __name__ == "__main__":
    sys.exit(main(sys.argv))
