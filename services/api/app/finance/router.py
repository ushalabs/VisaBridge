"""M04/M05/M06 — sponsor households, evidence, scenarios, reports."""
import html
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import require_case
from app.cases.models import Case
from app.core import audit
from app.core.db import get_db, utcnow
from app.core.errors import AppError, bad_request, not_found
from app.family.models import Applicant
from app.finance import service
from app.finance.access import household_access
from app.finance.engine import EngineError
from app.finance.models import Assessment, Asset, HouseholdMember, SponsorAssignment, SponsorHousehold, TaxRecord
from app.policies.registry import RuleUnavailable

router = APIRouter(prefix="/api/cases/{case_id}/finance", tags=["finance"])
MAX_MONEY = Decimal("100000000")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _money(v):
    if v is None:
        return v
    if v < 0 or v > MAX_MONEY:
        raise ValueError("amount out of range")
    return v.quantize(Decimal("0.01"))


class HouseholdIn(Strict):
    label: str = Field(min_length=1, max_length=120)
    role: str = Field(pattern="^(petitioner|joint_sponsor)$")
    geography: str = Field(default="contiguous", pattern="^(contiguous|alaska|hawaii)$")


class HouseholdPatch(Strict):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    geography: str | None = Field(default=None, pattern="^(contiguous|alaska|hawaii)$")
    sponsor_domicile_us: bool | None = None
    sponsor_age_18_plus: bool | None = None
    sponsor_is_usc: bool | None = None
    sponsor_active_duty_military: bool | None = None
    current_income: Decimal | None = None
    current_income_source: str | None = Field(default=None, max_length=40)
    income_continuing: bool | None = None
    vehicles_owned: int | None = Field(default=None, ge=0, le=50)
    planning_buffer: Decimal | None = None
    @field_validator("current_income", "planning_buffer")
    @classmethod
    def check_money(cls, v):
        return _money(v)


class MemberIn(Strict):
    label: str = Field(min_length=1, max_length=80)
    relationship: str = Field(pattern="^(spouse|child|tax_dependent|prior_sponsored|relative_living)$")
    date_of_birth: date | None = None
    listed_on_tax_return: bool = False
    lives_with_sponsor_6_months: bool = False
    related_by_birth_marriage_adoption: bool | None = None
    include_optional: bool = False
    will_sign_i864a: bool = False
    current_income: Decimal | None = None
    applicant_id: uuid.UUID | None = None
    @field_validator("current_income")
    @classmethod
    def check_money(cls, v):
        return _money(v)

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, v):
        if v and (v > date.today() or v.year < 1900):
            raise ValueError("implausible date of birth")
        return v


class AssetIn(Strict):
    kind: str = Field(pattern="^(cash|savings|stocks|bonds|cd|real_estate_primary|real_estate_other|vehicle|business|other)$")
    description: str = Field(min_length=1, max_length=200)
    owner_kind: str = Field(default="sponsor", pattern="^(sponsor|member|immigrant)$")
    owner_member_id: uuid.UUID | None = None
    owner_applicant_id: uuid.UUID | None = None
    gross_value: Decimal | None = None
    liabilities: Decimal = Decimal("0")
    ownership_share: Decimal = Field(default=Decimal("1"), gt=0, le=1)
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    fx_rate_to_usd: Decimal | None = Field(default=None, gt=0, le=1000)
    fx_rate_date: date | None = None
    valuation_date: date | None = None
    convertible_within_one_year: bool | None = None
    has_appraisal: bool = False
    dedupe_key: str | None = Field(default=None, max_length=80)
    primary_transport: bool = False
    evidence_document_id: uuid.UUID | None = None
    @field_validator("gross_value", "liabilities")
    @classmethod
    def check_money(cls, v):
        return _money(v)


class TaxRecordIn(Strict):
    tax_year: int = Field(ge=1990, le=2100)
    source: str = Field(default="user_entered", pattern="^(user_entered)$")
    filing_status: str | None = Field(default=None, max_length=40)
    total_income: Decimal | None = None
    member_id: uuid.UUID | None = None
    @field_validator("total_income")
    @classmethod
    def check_money(cls, v):
        return _money(v)


class AssignIn(Strict):
    applicant_ids: list[uuid.UUID] = Field(max_length=20)


class ShareIn(Strict):
    share: bool


# ---------- helpers ----------

def _hh(db, case_id, hid, user, need="full") -> SponsorHousehold:
    require_case(db, case_id, user)
    hh = db.get(SponsorHousehold, hid)
    if hh is None or hh.case_id != case_id:
        raise not_found("household")
    level = household_access(db, hh, user)
    if level == "none" or (need == "full" and level != "full"):
        raise not_found("household")
    return hh


def _writable(db, case_id):
    c = db.get(Case, case_id)
    if c.archived_at is not None:
        raise AppError(409, "case_archived", "case is archived; restore it to make changes")


def hh_out(db, hh, level) -> dict:
    out = {"id": hh.id, "label": hh.label, "role": hh.role, "access": level,
           "shared_summary": hh.shared_summary_at is not None, "has_sponsor_account": hh.owner_user_id is not None}
    if level == "full":
        out |= {"geography": hh.geography, "sponsor_domicile_us": hh.sponsor_domicile_us,
                "sponsor_age_18_plus": hh.sponsor_age_18_plus, "sponsor_is_usc": hh.sponsor_is_usc,
                "sponsor_active_duty_military": hh.sponsor_active_duty_military,
                "current_income": str(hh.current_income) if hh.current_income is not None else None,
                "current_income_source": hh.current_income_source, "income_continuing": hh.income_continuing,
                "vehicles_owned": hh.vehicles_owned,
                "planning_buffer": str(hh.planning_buffer) if hh.planning_buffer is not None else None,
                "version": hh.version,
                "assigned_applicant_ids": [str(x) for x in db.execute(select(SponsorAssignment.applicant_id).where(
                    SponsorAssignment.household_id == hh.id)).scalars()]}
    out["summary"] = service.household_summary(db, hh)["assessment"]
    return out


def _dec(v):
    return str(v) if v is not None else None


# ---------- households ----------

@router.get("/households")
def list_households(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    c, _ = require_case(db, case_id, p.user)
    rows = db.execute(select(SponsorHousehold).where(SponsorHousehold.case_id == case_id)
                      .order_by(SponsorHousehold.created_at)).scalars().all()
    out = []
    for hh in rows:
        lvl = household_access(db, hh, p.user)
        if lvl != "none":
            out.append(hh_out(db, hh, lvl))
        else:
            out.append({"id": hh.id, "label": hh.label, "role": hh.role, "access": "none",
                        "shared_summary": hh.shared_summary_at is not None, "summary": None})
    return {"households": out, "assignment_issues": service.assignment_issues(db, c),
            "rules": service.rule_status(db)}


@router.post("/households", status_code=201)
def create_household(case_id: uuid.UUID, body: HouseholdIn, p: Principal = Depends(current_principal),
                     db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user, "edit_case")
    if body.role == "petitioner" and db.execute(select(SponsorHousehold).where(
            SponsorHousehold.case_id == case_id, SponsorHousehold.role == "petitioner")).first():
        raise bad_request("this case already has a petitioner household", code="petitioner_exists")
    hh = SponsorHousehold(case_id=case_id, owner_user_id=None, **body.model_dump())
    db.add(hh)
    db.flush()
    if body.role == "petitioner":  # by default the petitioner's affidavit covers every intending immigrant
        for a in db.execute(select(Applicant).where(Applicant.case_id == case_id)).scalars():
            db.add(SponsorAssignment(household_id=hh.id, applicant_id=a.id))
    audit.record(db, "finance.household_created", actor=p.user, resource_type="household", resource_id=hh.id,
                 case_id=case_id, meta={"role": body.role})
    return hh_out(db, hh, "full")


@router.get("/households/{hid}")
def get_household(case_id: uuid.UUID, hid: uuid.UUID, p: Principal = Depends(current_principal),
                  db: DbSession = Depends(get_db)):
    hh = _hh(db, case_id, hid, p.user, need="any")
    lvl = household_access(db, hh, p.user)
    out = hh_out(db, hh, lvl)
    if lvl == "full":
        out["members"] = [{"id": m.id, "label": m.label, "relationship": m.relationship, "date_of_birth": m.date_of_birth,
                           "listed_on_tax_return": m.listed_on_tax_return,
                           "lives_with_sponsor_6_months": m.lives_with_sponsor_6_months,
                           "related_by_birth_marriage_adoption": m.related_by_birth_marriage_adoption,
                           "include_optional": m.include_optional, "will_sign_i864a": m.will_sign_i864a,
                           "current_income": _dec(m.current_income), "applicant_id": m.applicant_id}
                          for m in db.execute(select(HouseholdMember).where(HouseholdMember.household_id == hh.id)
                                              .order_by(HouseholdMember.created_at)).scalars()]
        out["assets"] = [{"id": a.id, "kind": a.kind, "description": a.description, "owner_kind": a.owner_kind,
                          "owner_member_id": a.owner_member_id, "owner_applicant_id": a.owner_applicant_id,
                          "gross_value": _dec(a.gross_value), "liabilities": _dec(a.liabilities),
                          "ownership_share": _dec(a.ownership_share), "currency": a.currency,
                          "fx_rate_to_usd": _dec(a.fx_rate_to_usd), "valuation_date": a.valuation_date,
                          "convertible_within_one_year": a.convertible_within_one_year, "has_appraisal": a.has_appraisal,
                          "dedupe_key": a.dedupe_key, "primary_transport": a.primary_transport,
                          "evidence_document_id": a.evidence_document_id}
                         for a in db.execute(select(Asset).where(Asset.household_id == hh.id)
                                             .order_by(Asset.created_at)).scalars()]
        out["tax_records"] = [{"id": t.id, "tax_year": t.tax_year, "source": t.source, "filing_status": t.filing_status,
                               "total_income": _dec(t.total_income), "wages": _dec(t.wages), "employer": t.employer,
                               "document_id": t.document_id, "confirmed": t.confirmed, "member_id": t.member_id}
                              for t in db.execute(select(TaxRecord).where(TaxRecord.household_id == hh.id)
                                                  .order_by(TaxRecord.tax_year.desc())).scalars()]
    return out


@router.patch("/households/{hid}")
def patch_household(case_id: uuid.UUID, hid: uuid.UUID, body: HouseholdPatch, p: Principal = Depends(current_principal),
                    db: DbSession = Depends(get_db)):
    hh = _hh(db, case_id, hid, p.user)
    _writable(db, case_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(hh, k, v)
    audit.record(db, "finance.household_updated", actor=p.user, resource_type="household", resource_id=hh.id,
                 case_id=case_id, meta={"fields": sorted(data)})
    service.invalidate_household(db, hh.id, "household_updated")
    return hh_out(db, hh, "full")


@router.delete("/households/{hid}")
def delete_household(case_id: uuid.UUID, hid: uuid.UUID, confirm: str = "", p: Principal = Depends(current_principal),
                     db: DbSession = Depends(get_db)):
    hh = _hh(db, case_id, hid, p.user)
    if confirm != "DELETE":
        raise bad_request("confirm=DELETE is required", code="confirmation_required")
    audit.record(db, "finance.household_deleted", actor=p.user, resource_type="household", resource_id=hh.id,
                 case_id=case_id)
    service.invalidate_case(db, case_id, "household_removed")
    db.delete(hh)
    return {"status": "deleted"}


@router.post("/households/{hid}/share")
def share_summary(case_id: uuid.UUID, hid: uuid.UUID, body: ShareIn, p: Principal = Depends(current_principal),
                  db: DbSession = Depends(get_db)):
    hh = _hh(db, case_id, hid, p.user)
    if hh.owner_user_id != p.user.id:
        raise AppError(403, "forbidden", "only the sponsor can change what is shared from their household")
    hh.shared_summary_at = utcnow() if body.share else None
    audit.record(db, "finance.summary_shared" if body.share else "finance.summary_unshared", actor=p.user,
                 resource_type="household", resource_id=hh.id, case_id=case_id)
    return {"shared_summary": body.share}


@router.put("/households/{hid}/assignments")
def set_assignments(case_id: uuid.UUID, hid: uuid.UUID, body: AssignIn, p: Principal = Depends(current_principal),
                    db: DbSession = Depends(get_db)):
    hh = _hh(db, case_id, hid, p.user)
    _writable(db, case_id)
    ids = set(body.applicant_ids)
    valid = set(db.execute(select(Applicant.id).where(Applicant.case_id == case_id)).scalars())
    if not ids <= valid:
        raise not_found("applicant")
    if hh.role == "joint_sponsor":
        # An intending immigrant may have only one joint sponsor.
        others = db.execute(select(SponsorAssignment.applicant_id).join(
            SponsorHousehold, SponsorHousehold.id == SponsorAssignment.household_id).where(
            SponsorHousehold.case_id == case_id, SponsorHousehold.role == "joint_sponsor",
            SponsorHousehold.id != hh.id)).scalars().all()
        clash = ids & set(others)
        if clash:
            raise AppError(422, "duplicate_joint_sponsor", "an intending immigrant can have only one joint sponsor")
    db.execute(delete(SponsorAssignment).where(SponsorAssignment.household_id == hh.id))
    for aid in ids:
        db.add(SponsorAssignment(household_id=hh.id, applicant_id=aid))
    service.invalidate_household(db, hh.id, "assignment_changed")
    return {"assigned_applicant_ids": sorted(str(x) for x in ids)}


# ---------- members / assets / tax ----------

def _crud_create(db, model, hh, body, user, case_id, extra=None):
    obj = model(household_id=hh.id, **body.model_dump(), **(extra or {}))
    db.add(obj)
    db.flush()
    audit.record(db, f"finance.{model.__tablename__}_created", actor=user, resource_type=model.__tablename__,
                 resource_id=obj.id, case_id=case_id)
    service.invalidate_household(db, hh.id, f"{model.__tablename__}_changed")
    return obj


def _crud_get(db, model, hh, oid):
    obj = db.get(model, oid)
    if obj is None or obj.household_id != hh.id:
        raise not_found(model.__tablename__)
    return obj


def _check_member_links(db, case_id, hh, body):
    if getattr(body, "applicant_id", None):
        a = db.get(Applicant, body.applicant_id)
        if a is None or a.case_id != case_id:
            raise not_found("applicant")
    if getattr(body, "owner_kind", None) == "member":
        if not body.owner_member_id or _crud_get(db, HouseholdMember, hh, body.owner_member_id) is None:
            raise bad_request("owner_member_id is required for member-owned assets")
    if getattr(body, "owner_kind", None) == "immigrant":
        a = db.get(Applicant, body.owner_applicant_id) if body.owner_applicant_id else None
        if a is None or a.case_id != case_id:
            raise bad_request("owner_applicant_id must be an applicant on this case")
    if getattr(body, "member_id", None):
        _crud_get(db, HouseholdMember, hh, body.member_id)


for _model, _schema, _path in ((HouseholdMember, MemberIn, "members"), (Asset, AssetIn, "assets"),
                               (TaxRecord, TaxRecordIn, "tax-records")):
    def _make(model=_model, schema=_schema, path=_path):
        @router.post(f"/households/{{hid}}/{path}", status_code=201, name=f"create_{path}")
        def create(case_id: uuid.UUID, hid: uuid.UUID, body: schema, p: Principal = Depends(current_principal),
                   db: DbSession = Depends(get_db)):
            hh = _hh(db, case_id, hid, p.user)
            _writable(db, case_id)
            _check_member_links(db, case_id, hh, body)
            if model is Asset and body.dedupe_key:
                total = sum((a.ownership_share for a in db.execute(select(Asset).where(
                    Asset.household_id == hh.id, Asset.dedupe_key == body.dedupe_key)).scalars()), Decimal(0))
                if total + body.ownership_share > 1:
                    raise AppError(422, "duplicate_ownership",
                                   "ownership shares for the same asset would exceed 100%")
            obj = _crud_create(db, model, hh, body, p.user, case_id)
            return {"id": obj.id}

        @router.put(f"/households/{{hid}}/{path}/{{oid}}", name=f"update_{path}")
        def update(case_id: uuid.UUID, hid: uuid.UUID, oid: uuid.UUID, body: schema,
                   p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
            hh = _hh(db, case_id, hid, p.user)
            _writable(db, case_id)
            obj = _crud_get(db, model, hh, oid)
            _check_member_links(db, case_id, hh, body)
            for k, v in body.model_dump().items():
                setattr(obj, k, v)
            service.invalidate_household(db, hh.id, f"{model.__tablename__}_changed")
            return {"id": obj.id}

        @router.delete(f"/households/{{hid}}/{path}/{{oid}}", name=f"delete_{path}")
        def remove(case_id: uuid.UUID, hid: uuid.UUID, oid: uuid.UUID, p: Principal = Depends(current_principal),
                   db: DbSession = Depends(get_db)):
            hh = _hh(db, case_id, hid, p.user)
            obj = _crud_get(db, model, hh, oid)
            db.delete(obj)
            service.invalidate_household(db, hh.id, f"{model.__tablename__}_changed")
            return {"status": "deleted"}
    _make()


# ---------- assessments ----------

@router.post("/households/{hid}/assess")
def assess(case_id: uuid.UUID, hid: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    hh = _hh(db, case_id, hid, p.user)
    try:
        a = service.run_assessment(db, hh, actor=p.user)
    except RuleUnavailable as e:
        raise AppError(409, "rule_unavailable", f"{e}. The calculation is blocked rather than using another "
                                                "year's rules.") from e
    except EngineError as e:
        raise bad_request(str(e), code="invalid_inputs") from e
    audit.record(db, "finance.assessed", actor=p.user, resource_type="assessment", resource_id=a.id, case_id=case_id,
                 meta={"determination": a.determination})
    return _assessment_out(a, full=True)


def _assessment_out(a: Assessment, full: bool) -> dict:
    out = {"id": a.id, "household_id": a.household_id, "created_at": a.created_at,
           "evaluation_date": a.evaluation_date, "determination": a.determination, "status_label": a.status_label,
           "status": a.status, "superseded_reason": a.superseded_reason, "rule_refs": a.rule_refs,
           "input_hash": a.input_hash}
    if full:
        out["scenarios"] = a.result["scenarios"]
        out["follow_to_join_excluded"] = a.result.get("follow_to_join_excluded", [])
    return out


@router.get("/households/{hid}/assessments")
def assessments(case_id: uuid.UUID, hid: uuid.UUID, p: Principal = Depends(current_principal),
                db: DbSession = Depends(get_db)):
    hh = _hh(db, case_id, hid, p.user, need="any")
    full = household_access(db, hh, p.user) == "full"
    rows = db.execute(select(Assessment).where(Assessment.household_id == hh.id)
                      .order_by(Assessment.created_at.desc()).limit(50)).scalars()
    return [_assessment_out(a, full and i == 0) for i, a in enumerate(rows)]


@router.get("/households/{hid}/tax-analysis")
def tax_analysis(case_id: uuid.UUID, hid: uuid.UUID, p: Principal = Depends(current_principal),
                 db: DbSession = Depends(get_db)):
    return service.tax_analysis(db, _hh(db, case_id, hid, p.user))


@router.get("/households/{hid}/i864-worksheet")
def worksheet(case_id: uuid.UUID, hid: uuid.UUID, p: Principal = Depends(current_principal),
              db: DbSession = Depends(get_db)):
    return service.i864_worksheet(db, _hh(db, case_id, hid, p.user))


@router.get("/report", response_class=HTMLResponse)
def report(case_id: uuid.UUID, p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    """Source-linked financial readiness report (printable HTML). Includes only households the viewer may see."""
    c, _ = require_case(db, case_id, p.user)
    e = html.escape
    parts = [f"<h1>Financial readiness report — {e(c.title)}</h1>",
             "<p class='banner'><strong>Not a government document. Not an eligibility decision.</strong> Automated "
             "planning estimate generated by VisaBridge from information you entered. It does not mean a consular "
             "officer will accept the affidavit.</p>",
             f"<p>Generated {utcnow().strftime('%Y-%m-%d %H:%M UTC')} · Category {e(c.category)} · Consular processing</p>"]
    for hh in db.execute(select(SponsorHousehold).where(SponsorHousehold.case_id == case_id)
                         .order_by(SponsorHousehold.created_at)).scalars():
        lvl = household_access(db, hh, p.user)
        if lvl == "none":
            parts.append(f"<h2>{e(hh.label)} ({e(hh.role)})</h2><p>Details are private to this sponsor.</p>")
            continue
        a = service.current_assessment(db, hh.id)
        parts.append(f"<h2>{e(hh.label)} ({e(hh.role.replace('_', ' '))})</h2>")
        if a is None:
            parts.append("<p>No current assessment. Inputs changed or no calculation has been run.</p>")
            continue
        m = a.result["scenarios"]["with_assets"]
        rows = "".join(f"<tr><th>{e(k)}</th><td>{e(str(v))}</td></tr>" for k, v in [
            ("Status", a.status_label.replace("_", " ")), ("Determination", a.determination.replace("_", " ")),
            ("Household size", m["household_size"]), ("Threshold", f"${m['threshold']} ({m['threshold_pct']}%)"),
            ("Qualifying income", f"${m['total_income']}" if m["total_income"] else "—"),
            ("Shortfall", f"${m['shortfall']}" if m["shortfall"] else "—"),
            ("Required eligible assets", f"${m['required_assets']}" if m["required_assets"] else "—"),
            ("Eligible assets", f"${m['eligible_assets']}"), ("Remaining gap", f"${m['asset_gap']}" if m["asset_gap"] else "—")])
        parts.append(f"<table>{rows}</table>")
        parts.append("<h3>Covered applicants</h3><ul>" + "".join(
            f"<li>{e(x['label'])}</li>" for x in a.input_snapshot.get("intending_immigrants", [])) + "</ul>")
        if lvl == "full":
            parts.append("<h3>Calculation steps</h3><ol>" + "".join(
                f"<li>{e(s['text'])}{(' — ' + e(s['value'])) if s['value'] else ''}</li>" for s in m["steps"]) + "</ol>")
            if m["missing"]:
                parts.append("<h3>Missing information</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in m["missing"]) + "</ul>")
        parts.append("<h3>Rules used</h3><ul>" + "".join(
            f"<li>{e(r['dataset'])} v{e(r['version'])}, effective {e(r['effective_from'])}, verified {e(r['verified_on'])} — "
            f"<a href='{e(r['source_url'])}'>{e(r['source_url'])}</a> ({e(r['reviewer_status'])})</li>"
            for r in a.rule_refs) + "</ul>")
    issues = service.assignment_issues(db, c)
    if issues:
        parts.append("<h2>Sponsor assignment checks</h2><ul>" + "".join(f"<li>{e(i['text'])}</li>" for i in issues) + "</ul>")
    audit.record(db, "finance.report_exported", actor=p.user, resource_type="case", resource_id=c.id, case_id=c.id)
    style = ("body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;color:#1c1c1e}"
             ".banner{border:2px solid #9a6a00;background:#fdf3dc;padding:.75rem}table{border-collapse:collapse}"
             "th,td{border-bottom:1px solid #ddd;padding:.3rem .6rem;text-align:left}")
    head = f"<meta charset='utf-8'><title>VisaBridge report</title><style>{style}</style>"
    doc = f"<!doctype html><html lang='en'><head>{head}</head><body>{''.join(parts)}</body></html>"
    return HTMLResponse(doc, headers={"content-disposition": "attachment; filename=visabridge-financial-report.html",
                                      "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'"})
