"""Finance orchestration: build engine inputs from the DB, persist immutable assessments, invalidate on change."""
import hashlib
import json
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.cases.models import IMMEDIATE_RELATIVE, Case
from app.core.db import utcnow
from app.family.models import Applicant
from app.finance import engine
from app.finance.models import Assessment, Asset, HouseholdMember, SponsorAssignment, SponsorHousehold, TaxRecord
from app.policies.registry import Rule, RuleUnavailable, get_rule

REL_TO_PETITIONER = {"F1": "son_daughter", "F2A": "spouse_or_child_of_lpr", "F2B": "son_daughter", "F3": "son_daughter",
                     "F4": "sibling", "IR1": "spouse", "CR1": "spouse", "IR2": "child", "CR2": "child", "IR5": "parent"}
SCENARIOS = {
    "sponsor_income_only": {"use_contributions": False, "use_assets": False,
                            "label": "Sponsor's own current income only"},
    "with_household_contributions": {"use_contributions": True, "use_assets": False,
                                     "label": "Plus eligible household-member income (Form I-864A)"},
    "with_assets": {"use_contributions": True, "use_assets": True,
                    "label": "Plus eligible assets"},
}


def today() -> date:
    return utcnow().date()


def assigned_applicants(db: Session, hh: SponsorHousehold) -> list[Applicant]:
    rows = db.execute(select(Applicant).join(SponsorAssignment, SponsorAssignment.applicant_id == Applicant.id)
                      .where(SponsorAssignment.household_id == hh.id).order_by(Applicant.created_at)).scalars().all()
    return list(rows)


def build_input(db: Session, hh: SponsorHousehold) -> tuple[engine.HouseholdInput, dict]:
    apps = assigned_applicants(db, hh)
    intending = [a for a in apps if a.accompanying != "follow_to_join"]
    members = db.execute(select(HouseholdMember).where(HouseholdMember.household_id == hh.id)
                         .order_by(HouseholdMember.created_at)).scalars().all()
    assets = db.execute(select(Asset).where(Asset.household_id == hh.id).order_by(Asset.created_at)).scalars().all()
    inp = engine.HouseholdInput(
        role=hh.role, geography=hh.geography, sponsor_current_income=hh.current_income,
        sponsor_income_continuing=hh.income_continuing, sponsor_domicile_us=hh.sponsor_domicile_us,
        sponsor_age_18_plus=hh.sponsor_age_18_plus, sponsor_is_usc=hh.sponsor_is_usc,
        sponsor_active_duty_military=hh.sponsor_active_duty_military, vehicles_owned=hh.vehicles_owned,
        planning_buffer=hh.planning_buffer,
        intending_immigrants=[engine.Person(key=str(a.id), label=f"{a.given_name} {a.family_name}",
                                            relationship="intending_immigrant", dob=a.date_of_birth) for a in intending],
        members=[engine.Person(key=str(m.id), label=m.label, relationship=m.relationship, dob=m.date_of_birth,
                               listed_on_tax_return=m.listed_on_tax_return,
                               lives_with_sponsor_6_months=m.lives_with_sponsor_6_months,
                               related_by_birth_marriage_adoption=m.related_by_birth_marriage_adoption,
                               include_optional=m.include_optional, will_sign_i864a=m.will_sign_i864a,
                               current_income=m.current_income,
                               applicant_key=str(m.applicant_id) if m.applicant_id else None) for m in members],
        assets=[engine.Asset(key=str(a.id), kind=a.kind,
                             owner="sponsor" if a.owner_kind == "sponsor" else
                             f"member:{a.owner_member_id}" if a.owner_kind == "member" else f"immigrant:{a.owner_applicant_id}",
                             gross_value=a.gross_value, liabilities=a.liabilities, ownership_share=a.ownership_share,
                             currency=a.currency, fx_rate_to_usd=a.fx_rate_to_usd, valuation_date=a.valuation_date,
                             convertible_within_one_year=a.convertible_within_one_year, has_appraisal=a.has_appraisal,
                             dedupe_key=a.dedupe_key, primary_transport=a.primary_transport) for a in assets],
    )
    notes = {"follow_to_join_excluded": [str(a.id) for a in apps if a.accompanying == "follow_to_join"]}
    return inp, notes


def _snapshot(inp: engine.HouseholdInput) -> dict:
    from dataclasses import asdict

    def conv(v):
        if isinstance(v, Decimal):
            return str(v)
        if isinstance(v, date):
            return v.isoformat()
        if isinstance(v, list):
            return [conv(i) for i in v]
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        return v
    return conv(asdict(inp))


def run_assessment(db: Session, hh: SponsorHousehold, actor=None, on: date | None = None) -> Assessment:
    case = db.get(Case, hh.case_id)
    on = on or today()
    i864p = get_rule(db, "us.i864p", on)  # raises RuleUnavailable — never substitutes another year
    rules = get_rule(db, "us.affidavit_rules", on)
    inp, notes = build_input(db, hh)
    ctx = engine.CaseContext(category=case.category, evaluation_date=on,
                             beneficiary_relationship_to_petitioner=REL_TO_PETITIONER.get(case.category, "other"))
    scenarios = {}
    for key, cfg in SCENARIOS.items():
        inp.use_contributions, inp.use_assets = cfg["use_contributions"], cfg["use_assets"]
        scenarios[key] = {"label": cfg["label"], **engine.evaluate(inp, ctx, i864p.payload, rules.payload).to_dict()}
    inp.use_contributions = inp.use_assets = True
    main = scenarios["with_assets"]
    snap = _snapshot(inp) | {"case_category": case.category, "household_role": hh.role, "notes": notes}
    h = hashlib.sha256(json.dumps(snap, sort_keys=True).encode()).hexdigest()
    db.execute(update(Assessment).where(Assessment.household_id == hh.id, Assessment.status == "current")
               .values(status="superseded", superseded_at=utcnow(), superseded_reason="reassessed"))
    a = Assessment(case_id=hh.case_id, household_id=hh.id, evaluation_date=on, input_snapshot=snap, input_hash=h,
                   result={"scenarios": scenarios, "follow_to_join_excluded": notes["follow_to_join_excluded"]},
                   determination=main["determination"], status_label=main["status_label"],
                   rule_refs=[i864p.ref(), rules.ref()], created_by=getattr(actor, "id", None))
    db.add(a)
    db.flush()
    return a


def current_assessment(db: Session, household_id) -> Assessment | None:
    return db.execute(select(Assessment).where(Assessment.household_id == household_id, Assessment.status == "current")
                      .order_by(Assessment.created_at.desc()).limit(1)).scalar_one_or_none()


def invalidate_household(db: Session, household_id, reason: str) -> int:
    hh = db.get(SponsorHousehold, household_id)
    if hh is not None:
        hh.version += 1
    r = db.execute(update(Assessment).where(Assessment.household_id == household_id, Assessment.status == "current")
                   .values(status="superseded", superseded_at=utcnow(), superseded_reason=reason))
    _on_invalidated(db, hh.case_id if hh else None, reason)
    return r.rowcount or 0


def invalidate_case(db: Session, case_id: uuid.UUID, reason: str) -> int:
    r = db.execute(update(Assessment).where(Assessment.case_id == case_id, Assessment.status == "current")
                   .values(status="superseded", superseded_at=utcnow(), superseded_reason=reason))
    _on_invalidated(db, case_id, reason)
    return r.rowcount or 0


def _on_invalidated(db: Session, case_id, reason: str) -> None:
    """Hook for M16 (stale professional sign-offs) and M14 (notify authorized users)."""
    if case_id is None:
        return
    try:
        from app.reviews.service import mark_stale_for_case
    except ModuleNotFoundError:
        return
    mark_stale_for_case(db, case_id, reason)


def assignment_issues(db: Session, case: Case) -> list[dict]:
    apps = db.execute(select(Applicant).where(Applicant.case_id == case.id)).scalars().all()
    hhs = db.execute(select(SponsorHousehold).where(SponsorHousehold.case_id == case.id)).scalars().all()
    a_in = [{"key": str(a.id), "label": f"{a.given_name} {a.family_name}",
             "intending": a.accompanying != "follow_to_join"} for a in apps]
    h_in = [{"key": str(h.id), "role": h.role,
             "applicant_keys": [str(x) for x in db.execute(select(SponsorAssignment.applicant_id).where(
                 SponsorAssignment.household_id == h.id)).scalars()]} for h in hhs]
    issues = engine.check_assignments(a_in, h_in)
    if case.category in IMMEDIATE_RELATIVE and len(apps) > 1:
        issues.append({"code": "ir_no_derivatives", "severity": "warn",
                       "text": "Immediate-relative cases have no derivative beneficiaries."})
    if not any(h.role == "petitioner" for h in hhs):
        issues.append({"code": "no_petitioner_household", "severity": "warn",
                       "text": "Add the petitioner's household. The petitioner generally files an affidavit even "
                               "when a joint sponsor is also used."})
    return issues


def tax_analysis(db: Session, hh: SponsorHousehold, on: date | None = None) -> dict:
    """M05 — three-year descriptive view. Averages and trends are never used as the eligibility test."""
    on = on or today()
    # Most recent tax year generally expected: prior calendar year once the filing season has passed (after Apr 15).
    most_recent = on.year - 1 if (on.month, on.day) > (4, 15) else on.year - 2
    years = [most_recent, most_recent - 1, most_recent - 2]
    recs = db.execute(select(TaxRecord).where(TaxRecord.household_id == hh.id)).scalars().all()
    rows = []
    for y in years:
        yr = [r for r in recs if r.tax_year == y]
        returns = [r for r in yr if r.source in ("transcript", "return", "user_entered")]
        supporting = [r for r in yr if r.source in ("w2", "1099")]
        # Joint return total already includes both spouses' wages: W-2s are supporting evidence, not added again.
        primary = next((r for r in returns if r.source == "transcript" and r.confirmed), None) or \
            next((r for r in returns if r.confirmed), None) or (returns[0] if returns else None)
        w2_sum = sum((r.wages or Decimal(0) for r in supporting), Decimal(0))
        notes = []
        if primary and primary.total_income is not None and supporting and w2_sum > primary.total_income:
            notes.append("W-2 wages exceed the return's total income; check for a missing or amended return.")
        if primary and not primary.confirmed:
            notes.append("Figures were extracted automatically and are not yet confirmed.")
        if primary is None and supporting:
            notes.append("Only W-2/1099 evidence: a return or IRS transcript is generally needed for this year.")
        rows.append({"tax_year": y, "has_return_or_transcript": primary is not None,
                     "source": primary.source if primary else None,
                     "filing_status": primary.filing_status if primary else None,
                     "total_income": str(primary.total_income) if primary and primary.total_income is not None else None,
                     "confirmed": bool(primary and primary.confirmed), "supporting_w2_1099_total": str(w2_sum),
                     "supporting_count": len(supporting), "notes": notes,
                     "is_most_recent": y == most_recent})
    vals = [Decimal(r["total_income"]) for r in rows if r["total_income"] is not None]
    avg = (sum(vals) / len(vals)).quantize(Decimal("0.01")) if vals else None
    missing = [r["tax_year"] for r in rows if not r["has_return_or_transcript"]]
    return {
        "years": rows, "missing_years": missing, "most_recent_expected": most_recent,
        "most_recent_missing": most_recent in missing,
        "descriptive_average": str(avg) if avg is not None else None,
        "average_note": "Descriptive only. The affidavit test uses current qualifying income, not this average.",
        "requirement_note": "The most recent year's return or transcript is generally required; additional years "
                            "may help. Check current NVC instructions for exceptions.",
    }


def i864_worksheet(db: Session, hh: SponsorHousehold) -> dict:
    """M06 — clerical preparation worksheet mapping figures to the form's structure. Not a completed form."""
    a = current_assessment(db, hh.id)
    forms = get_rule(db, "us.forms", today()).payload
    form = next(f for f in forms["forms"] if f["code"] == "I-864")
    main = a.result["scenarios"]["with_assets"] if a else None
    return {
        "form": form["code"], "edition": form["edition"], "official_url": form["url"],
        "assessment_id": a.id if a else None, "assessment_status": a.status if a else None,
        "sections": [
            {"title": "Household size", "items": [{"label": c["label"], "basis": c["basis"]}
                                                  for c in (main or {}).get("counted_people", [])],
             "total": (main or {}).get("household_size")},
            {"title": "Current income", "items": [
                {"label": "Sponsor's current annual income", "value": (main or {}).get("sponsor_income")},
                {"label": "Household members' income (I-864A)", "value": (main or {}).get("contributed_income")},
                {"label": "Total", "value": (main or {}).get("total_income")}]},
            {"title": "Assets (only if needed)", "items": [
                {"label": "Eligible net assets", "value": (main or {}).get("eligible_assets")},
                {"label": "Required (multiplier × shortfall)", "value": (main or {}).get("required_assets")}]},
        ],
        "disclaimer": "Preparation worksheet for your own reference. It is not a completed or accepted form, and "
                      "VisaBridge does not file, sign or submit anything. Use the official form edition shown.",
    }


def household_summary(db: Session, hh: SponsorHousehold) -> dict:
    a = current_assessment(db, hh.id)
    out = {"household_id": hh.id, "label": hh.label, "role": hh.role, "assessment": None}
    if a:
        main = a.result["scenarios"]["with_assets"]
        out["assessment"] = {"id": a.id, "created_at": a.created_at, "determination": a.determination,
                             "status_label": a.status_label, "household_size": main["household_size"],
                             "threshold": main["threshold"], "total_income": main["total_income"],
                             "shortfall": main["shortfall"], "asset_gap": main["asset_gap"],
                             "covered_applicants": a.input_snapshot.get("intending_immigrants") and
                             [p["label"] for p in a.input_snapshot["intending_immigrants"]],
                             "rule_refs": a.rule_refs}
    return out


def rule_status(db: Session) -> dict:
    out = {}
    for ds in ("us.i864p", "us.affidavit_rules"):
        try:
            r: Rule = get_rule(db, ds, today())
            out[ds] = r.ref()
        except RuleUnavailable as e:
            out[ds] = {"unavailable": str(e)}
    return out
