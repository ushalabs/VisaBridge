"""M04 — deterministic, explainable Affidavit of Support evaluator.

Pure functions only: no database, no I/O, no floating point. Every decision appends a step to the trace.
The engine never returns "approved"; outcomes are planning estimates against the rule version used.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
CENT = Decimal("0.01")


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


# ---------- inputs ----------

@dataclass
class Person:
    """Someone who may count toward the sponsor's household size."""
    key: str  # stable identifier (member or applicant id)
    label: str
    relationship: str  # spouse | child | tax_dependent | prior_sponsored | relative_living | intending_immigrant
    dob: date | None = None
    listed_on_tax_return: bool = False
    lives_with_sponsor_6_months: bool = False
    related_by_birth_marriage_adoption: bool | None = None
    include_optional: bool = False  # for relatives the sponsor may (but need not) include
    will_sign_i864a: bool = False
    current_income: Decimal | None = None  # qualifying current annual income (for contributors)
    applicant_key: str | None = None  # link when this household member is also an intending immigrant


@dataclass
class Asset:
    key: str
    kind: str  # cash | savings | stocks | bonds | cd | real_estate_primary | real_estate_other | vehicle | business | other
    owner: str  # "sponsor" | member key | "immigrant:<applicant_key>"
    gross_value: Decimal | None
    liabilities: Decimal = ZERO
    ownership_share: Decimal = Decimal("1")
    currency: str = "USD"
    fx_rate_to_usd: Decimal | None = None
    valuation_date: date | None = None
    convertible_within_one_year: bool | None = None
    has_appraisal: bool = False  # real estate
    dedupe_key: str | None = None  # same real-world asset listed by more than one owner
    primary_transport: bool = False


@dataclass
class HouseholdInput:
    role: str  # petitioner | joint_sponsor
    geography: str  # contiguous | alaska | hawaii
    sponsor_current_income: Decimal | None
    sponsor_income_continuing: bool | None
    sponsor_domicile_us: bool | None
    sponsor_age_18_plus: bool | None
    sponsor_is_usc: bool | None
    sponsor_active_duty_military: bool = False
    members: list[Person] = field(default_factory=list)
    intending_immigrants: list[Person] = field(default_factory=list)
    assets: list[Asset] = field(default_factory=list)
    use_assets: bool = True
    use_contributions: bool = True
    planning_buffer: Decimal | None = None
    vehicles_owned: int | None = None


@dataclass
class CaseContext:
    category: str
    evaluation_date: date
    beneficiary_relationship_to_petitioner: str  # sibling | spouse | child | parent | son_daughter


# ---------- outputs ----------

@dataclass
class Step:
    code: str
    text: str
    value: str | None = None
    status: str = "info"  # info | ok | warn | blocked


@dataclass
class Result:
    # income_meets_threshold | assets_cover_shortfall | shortfall_remaining | insufficient_information | unsupported
    determination: str
    status_label: str = "automated_estimate"
    household_size: int | None = None
    threshold: Decimal | None = None
    threshold_pct: int | None = None
    sponsor_income: Decimal | None = None
    contributed_income: Decimal = ZERO
    total_income: Decimal | None = None
    shortfall: Decimal | None = None
    multiplier: Decimal | None = None
    required_assets: Decimal | None = None
    eligible_assets: Decimal = ZERO
    asset_gap: Decimal | None = None
    planning_target: Decimal | None = None
    steps: list[Step] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    review_flags: list[str] = field(default_factory=list)
    counted_people: list[dict] = field(default_factory=list)
    excluded_contributors: list[dict] = field(default_factory=list)
    asset_lines: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        def conv(v):
            if isinstance(v, Decimal):
                return str(q(v))
            if isinstance(v, list):
                return [conv(i) for i in v]
            if isinstance(v, dict):
                return {k: conv(x) for k, x in v.items()}
            return v
        return conv(asdict(self))


class EngineError(ValueError):
    pass


# ---------- threshold ----------

def threshold_for(rule_payload: dict, geography: str, size: int, pct: int) -> Decimal:
    if size < 1:
        raise EngineError("household size must be at least 1")
    tables = rule_payload["tables"]
    if geography not in tables:
        raise EngineError(f"unknown geography {geography}")
    col = tables[geography][f"pct{pct}"]
    if size <= 8:
        # Official tables start at 2 (a sponsor always sponsors at least one immigrant).
        return Decimal(col[str(max(size, 2))])
    return Decimal(col["8"]) + Decimal(col["additional"]) * (size - 8)


# ---------- evaluation ----------

def evaluate(h: HouseholdInput, ctx: CaseContext, i864p: dict, rules: dict) -> Result:
    steps: list[Step] = []
    missing: list[str] = []
    flags: list[str] = []
    on = ctx.evaluation_date

    def step(code, text, value=None, status="info"):
        steps.append(Step(code, text, None if value is None else str(value), status))

    # 1. Sponsor preconditions (separate validated checks; never assumed).
    for attr, label in (("sponsor_domicile_us", "sponsor is domiciled in the United States"),
                        ("sponsor_age_18_plus", "sponsor is at least 18 years old")):
        v = getattr(h, attr)
        if v is None:
            missing.append(attr)
            step(f"precondition.{attr}", f"Not yet confirmed: {label}.", status="warn")
        elif v is False:
            flags.append(f"{attr}_not_met")
            step(f"precondition.{attr}", f"Reported as not met: {label}. A sponsor who does not meet this needs "
                 "professional review; the calculation below is illustrative only.", status="blocked")
        else:
            step(f"precondition.{attr}", f"Confirmed by user: {label}.", status="ok")

    # 2. Household size — each person counted once.
    counted: dict[str, dict] = {"sponsor": {"key": "sponsor", "label": "Sponsor", "basis": "sponsor"}}
    for imm in h.intending_immigrants:
        counted.setdefault(imm.key, {"key": imm.key, "label": imm.label, "basis": "intending immigrant on this affidavit"})
    for m in h.members:
        k = m.applicant_key or m.key
        if k in counted:
            step("household.duplicate", f"{m.label} is already counted (as {counted[k]['basis']}); not counted twice.")
            continue
        basis = None
        if m.relationship == "spouse":
            basis = "spouse"
        elif m.relationship == "child":
            if m.dob is None:
                missing.append(f"member_dob:{m.key}")
                step("household.child_dob_missing", f"Date of birth missing for {m.label}; cannot decide whether "
                     "they are a child under 21.", status="warn")
                if m.listed_on_tax_return:
                    basis = "dependent on most recent tax return"
            elif age_on(m.dob, on) < 21:
                basis = "child under 21"
            elif m.listed_on_tax_return:
                basis = "dependent on most recent tax return"
            elif m.include_optional and m.lives_with_sponsor_6_months:
                basis = "adult child living with sponsor (optional, included)"
        elif m.relationship == "tax_dependent":
            basis = "dependent on most recent tax return" if m.listed_on_tax_return else None
            if not m.listed_on_tax_return:
                step("household.not_dependent", f"{m.label} is not listed on the most recent return; not counted.")
        elif m.relationship == "prior_sponsored":
            basis = "previously sponsored immigrant, obligation continuing"
        elif m.relationship == "relative_living":
            if m.include_optional:
                basis = "relative living with sponsor (optional, included)"
            else:
                step("household.optional_excluded", f"{m.label} is an optional relative and was not included.")
        else:
            flags.append(f"unknown_relationship:{m.key}")
        if basis:
            counted[k] = {"key": k, "label": m.label, "basis": basis}
    size = len(counted)
    if not h.intending_immigrants:
        missing.append("intending_immigrants")
        step("household.no_immigrants", "No intending immigrants are assigned to this sponsor.", status="warn")
    step("household.size", f"Household size is {size}: " + "; ".join(f"{c['label']} ({c['basis']})"
                                                                       for c in counted.values()) + ".", size, "ok")

    # 3. Threshold.
    pct = 125
    if h.sponsor_active_duty_military:
        if h.role == "petitioner" and ctx.beneficiary_relationship_to_petitioner in ("spouse", "child"):
            pct = 100
            step("threshold.military", "Active-duty petitioner sponsoring a spouse or child: 100% guideline applies.",
                 status="ok")
        else:
            step("threshold.military_not_applicable", "Active-duty status does not lower the threshold here "
                 "(it applies only to a petitioner sponsoring a spouse or child; never to joint sponsors).")
    thr = threshold_for(i864p, h.geography, size, pct)
    step("threshold.lookup", f"{pct}% of the poverty guideline for a household of {size} "
         f"({i864p['tables'][h.geography]['label']}).", q(thr), "ok")

    res = Result(determination="insufficient_information", household_size=size, threshold=q(thr), threshold_pct=pct,
                 counted_people=list(counted.values()))

    # 4. Income — current qualifying income only. Historical tax figures are evidence, not the test.
    if h.sponsor_current_income is None:
        missing.append("sponsor_current_income")
        step("income.sponsor_missing", "Sponsor's current annual income has not been entered.", status="blocked")
    elif h.sponsor_current_income < 0:
        raise EngineError("income cannot be negative")
    else:
        res.sponsor_income = q(h.sponsor_current_income)
        step("income.sponsor", "Sponsor's current qualifying annual income (user-entered, evidence-backed where "
             "documents are linked).", res.sponsor_income, "ok")
        if h.sponsor_income_continuing is None:
            missing.append("sponsor_income_continuing")
            step("income.continuing_unknown", "Not confirmed that this income is expected to continue.", status="warn")
        elif h.sponsor_income_continuing is False:
            flags.append("income_not_continuing")
            step("income.not_continuing", "Income is reported as not expected to continue; review needed.",
                 status="warn")

    contrib = ZERO
    if h.use_contributions:
        min_age = int(rules["contribution"]["min_age"])
        for m in h.members:
            if m.current_income is None or m.current_income == 0:
                continue
            if m.current_income < 0:
                raise EngineError("income cannot be negative")
            k = m.applicant_key or m.key
            reasons = []
            if k not in counted:
                reasons.append("not counted in the sponsor's household size")
            if m.dob is None:
                reasons.append("date of birth missing")
            elif age_on(m.dob, on) < min_age:
                reasons.append(f"under {min_age}")
            if m.relationship != "spouse":
                if m.related_by_birth_marriage_adoption is not True:
                    reasons.append("relationship by birth, marriage or adoption not confirmed")
                if not (m.lives_with_sponsor_6_months or m.listed_on_tax_return):
                    reasons.append("neither lived with sponsor for 6 months nor listed as dependent on the most recent return")
            if not m.will_sign_i864a:
                reasons.append("has not agreed to sign Form I-864A")
            if m.applicant_key:
                reasons.append("intending immigrant's income needs professional review before it is used")
                flags.append("immigrant_income_review")
            if reasons:
                res.excluded_contributors.append({"key": m.key, "label": m.label, "income": str(q(m.current_income)),
                                                  "reasons": reasons})
                step("income.contribution_excluded", f"{m.label}'s income is not used: " + "; ".join(reasons) + ".",
                     q(m.current_income), "warn")
            else:
                contrib += m.current_income
                step("income.contribution", f"{m.label}'s current income counted as a household-member "
                     "contribution (Form I-864A).", q(m.current_income), "ok")
    res.contributed_income = q(contrib)

    if res.sponsor_income is not None:
        res.total_income = q(res.sponsor_income + contrib)
        step("income.total", "Total qualifying household income used.", res.total_income, "ok")
        res.shortfall = q(max(ZERO, thr - res.total_income))
        if res.total_income >= thr:
            step("income.compare", "Income is at or above the threshold.", res.total_income, "ok")
            res.determination = "income_meets_threshold"
        else:
            step("income.shortfall", "Shortfall = threshold − qualifying income.", res.shortfall, "warn")

    # 5. Assets (only meaningful when there is a shortfall).
    if h.use_assets and h.assets:
        _evaluate_assets(h, ctx, rules, res, step, missing, flags)
    if res.shortfall is not None and res.shortfall > 0:
        res.multiplier = _multiplier(h, ctx, rules, step, flags)
        if res.multiplier is not None:
            res.required_assets = q(res.multiplier * res.shortfall)
            step("assets.required", f"Required eligible net assets = {res.multiplier} × shortfall.",
                 res.required_assets, "info")
            res.asset_gap = q(max(ZERO, res.required_assets - res.eligible_assets))
            if h.use_assets and res.eligible_assets > 0:
                step("assets.compare", "Eligible net assets compared with the requirement.", res.eligible_assets,
                     "ok" if res.asset_gap == 0 else "warn")
            if res.asset_gap == 0 and h.use_assets and res.eligible_assets > 0:
                res.determination = "assets_cover_shortfall"
            else:
                res.determination = "shortfall_remaining"
                step("assets.gap", "Remaining gap after eligible assets.", res.asset_gap, "warn")
        else:
            res.determination = "unsupported"

    # 6. Missing facts override any favourable reading: the figures stay visible, the determination does not.
    if missing:
        if res.determination in ("income_meets_threshold", "assets_cover_shortfall", "shortfall_remaining"):
            step("result.incomplete", "Required facts are missing, so no determination is shown until they are "
                 "provided.", status="warn")
        if res.determination != "unsupported":
            res.determination = "insufficient_information"
    if flags:
        res.status_label = "requires_review"

    # 7. Optional planning buffer is shown separately from the official minimum.
    if h.planning_buffer is not None:
        if h.planning_buffer < 0:
            raise EngineError("planning buffer cannot be negative")
        res.planning_target = q(thr + h.planning_buffer)
        step("planning.buffer", "Your own planning target (threshold + your buffer). This is not an official "
             "requirement.", res.planning_target, "info")

    res.steps, res.missing, res.review_flags = steps, sorted(set(missing)), sorted(set(flags))
    return res


def _multiplier(h: HouseholdInput, ctx: CaseContext, rules: dict, step, flags) -> Decimal | None:
    m = rules["assets"]["multipliers"]
    rel = ctx.beneficiary_relationship_to_petitioner
    if rel == "orphan":
        step("assets.multiplier_unsupported", "Orphan adoption cases are outside the supported scope.", status="blocked")
        flags.append("unsupported_orphan")
        return None
    if h.sponsor_is_usc is None and rel in ("spouse", "child"):
        step("assets.multiplier_unknown", "Sponsor citizenship not confirmed; the default 5× multiplier is used "
             "until it is.", status="warn")
        return Decimal(m["default"])
    if rel in ("spouse", "child") and h.sponsor_is_usc and h.role == "petitioner":
        step("assets.multiplier", "US-citizen petitioner sponsoring a spouse or a child 18 or older: 3× applies "
             "(verify the child's age).", "3", "ok")
        return Decimal(m["usc_sponsor_spouse_or_adult_child"])
    step("assets.multiplier", f"Multiplier selected from case facts ({ctx.category}, beneficiary is the "
         f"petitioner's {rel}): 5× the shortfall. You cannot choose a different multiplier.", "5", "ok")
    return Decimal(m["default"])


def _evaluate_assets(h, ctx, rules, res: Result, step, missing, flags) -> None:
    on = ctx.evaluation_date
    seen_dedupe: dict[str, Decimal] = {}
    vehicles = [a for a in h.assets if a.kind == "vehicle"]
    excluded_vehicle = None
    if vehicles:
        owned = h.vehicles_owned if h.vehicles_owned is not None else len(vehicles)
        if owned < 2:
            excluded_vehicle = "all"
        elif owned > len(vehicles):
            excluded_vehicle = None  # a vehicle the sponsor owns is already left out of the list
            step("assets.vehicle_unlisted", "At least one owned vehicle is not listed as an asset, so listed "
                 "vehicles may be counted.", status="info")
        else:
            prim = [a for a in vehicles if a.primary_transport]
            excluded_vehicle = prim[0].key if prim else max(
                vehicles, key=lambda a: (a.gross_value or ZERO) - a.liabilities).key
            if len(vehicles) == owned:
                step("assets.vehicle_excluded", "Because a vehicle may be counted only when at least one vehicle "
                     "is left out, one vehicle is excluded.", status="info")
    total = ZERO
    for a in h.assets:
        line = {"key": a.key, "kind": a.kind, "owner": a.owner, "net_usd": None, "counted": False, "reason": None}
        res.asset_lines.append(line)

        def skip(reason, status="warn", _line=line, _a=a):
            _line["reason"] = reason
            step("assets.excluded", f"Asset {_a.key} ({_a.kind}) not counted: {reason}.", status=status)

        if a.gross_value is None:
            missing.append(f"asset_value:{a.key}")
            skip("valuation missing")
            continue
        if a.gross_value < 0 or a.liabilities < 0 or not (ZERO < a.ownership_share <= 1):
            raise EngineError(f"invalid asset figures for {a.key}")
        if a.valuation_date is None:
            missing.append(f"asset_valuation_date:{a.key}")
            skip("valuation date missing")
            continue
        if a.valuation_date > on:
            skip("valuation date is in the future")
            continue
        if a.kind in rules["assets"]["requires_review_kinds"]:
            flags.append(f"asset_review:{a.key}")
            skip("this asset type is not counted automatically; it needs professional review")
            continue
        if a.kind == "vehicle" and (excluded_vehicle == "all" or excluded_vehicle == a.key):
            skip("vehicle rule: at least one vehicle must be left out", "info")
            continue
        if a.kind == "real_estate_primary" and not a.has_appraisal:
            missing.append(f"asset_appraisal:{a.key}")
            skip("home value needs a licensed appraisal and lien statements")
            continue
        if a.convertible_within_one_year is None:
            missing.append(f"asset_convertible:{a.key}")
            skip("not confirmed that it can be converted to cash within one year")
            continue
        if a.convertible_within_one_year is False:
            skip("cannot be converted to cash within one year without considerable hardship", "info")
            continue
        net = (a.gross_value - a.liabilities) * a.ownership_share
        if a.currency != "USD":
            if a.fx_rate_to_usd is None or a.fx_rate_to_usd <= 0:
                missing.append(f"asset_fx:{a.key}")
                skip(f"no exchange rate recorded for {a.currency}")
                continue
            net = net * a.fx_rate_to_usd
            step("assets.fx", f"Asset {a.key} converted from {a.currency} at the user-recorded rate "
                 f"{a.fx_rate_to_usd}.", q(net))
        if net <= 0:
            line["net_usd"] = str(q(net))
            skip("net value is zero or negative after liabilities", "info")
            continue
        if a.dedupe_key:
            prior = seen_dedupe.get(a.dedupe_key, ZERO)
            if prior + a.ownership_share > 1:
                flags.append(f"asset_duplicate:{a.dedupe_key}")
                skip("same asset already counted at its full ownership share (no double counting)")
                continue
            seen_dedupe[a.dedupe_key] = prior + a.ownership_share
        line["net_usd"], line["counted"] = str(q(net)), True
        total += net
        step("assets.counted", f"Asset {a.key} ({a.kind}) net value counted: (value − liabilities) × ownership "
             "share.", q(net), "ok")
    res.eligible_assets = q(total)
    step("assets.total", "Total eligible net assets.", res.eligible_assets, "ok")


# ---------- family-level checks ----------

def check_assignments(applicants: list[dict], households: list[dict]) -> list[dict]:
    """Validate sponsor coverage of intending immigrants.

    applicants: [{key, label, intending: bool}] households: [{key, role, applicant_keys: [...]}]
    """
    issues = []
    joint = [h for h in households if h["role"] == "joint_sponsor"]
    if len(joint) > 2:
        issues.append({"code": "too_many_joint_sponsors", "severity": "blocked",
                       "text": "No more than two joint sponsors may be used for one family group."})
    for a in applicants:
        if not a["intending"]:
            continue
        js = [h for h in joint if a["key"] in h["applicant_keys"]]
        if len(js) > 1:
            issues.append({"code": "duplicate_joint_sponsor", "severity": "blocked", "applicant": a["key"],
                           "text": f"{a['label']} is assigned to more than one joint sponsor; each intending "
                                   "immigrant may have only one."})
        pet = [h for h in households if h["role"] == "petitioner" and a["key"] in h["applicant_keys"]]
        if not pet:
            issues.append({"code": "petitioner_not_covering", "severity": "warn", "applicant": a["key"],
                           "text": f"{a['label']} is not on the petitioner's affidavit. The petitioner generally "
                                   "must file for every accompanying family member."})
    for h in joint:
        unknown = [k for k in h["applicant_keys"] if k not in {a["key"] for a in applicants}]
        if unknown:
            issues.append({"code": "unknown_applicant", "severity": "blocked",
                           "text": "A joint sponsor is assigned to someone who is not on this case."})
    return issues
