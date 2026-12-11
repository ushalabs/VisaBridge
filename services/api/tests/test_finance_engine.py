"""M04 engine regression suite.

Expected values are hand-calculated from the official I-864P table effective 2026-03-01
(https://www.uscis.gov/i-864p, transcribed in policies/us/i864p_2026.json) — not produced by the engine.
"""
import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.finance.engine import Asset, CaseContext, EngineError, HouseholdInput, Person, check_assignments, evaluate, threshold_for

ROOT = Path(__file__).resolve().parents[3] / "policies" / "us"
I864P = json.loads((ROOT / "i864p_2026.json").read_text())["payload"]
RULES = json.loads((ROOT / "affidavit_rules_2026.json").read_text())["payload"]
CTX = CaseContext(category="F4", evaluation_date=date(2026, 12, 11), beneficiary_relationship_to_petitioner="sibling")


def imm(n):
    return [Person(key=f"a{i}", label=f"Immigrant {i}", relationship="intending_immigrant") for i in range(n)]


def hh(**kw):
    base = dict(role="petitioner", geography="contiguous", sponsor_current_income=D("50000"),
                sponsor_income_continuing=True, sponsor_domicile_us=True, sponsor_age_18_plus=True,
                sponsor_is_usc=True, intending_immigrants=imm(1))
    base.update(kw)
    return HouseholdInput(**base)


# ---- thresholds (verified source fixture) ----

@pytest.mark.parametrize("geo,size,pct,expected", [
    ("contiguous", 2, 125, "27050"), ("contiguous", 4, 125, "41250"), ("contiguous", 8, 125, "69650"),
    ("contiguous", 10, 125, "83850"),       # 69,650 + 2 × 7,100
    ("contiguous", 2, 100, "21640"),
    ("alaska", 3, 125, "42688"),            # official rounding retained
    ("hawaii", 9, 125, "88251"),            # 80,088 + 8,163
    ("hawaii", 12, 100, "90190"),           # 64,070 + 4 × 6,530
])
def test_threshold_table(geo, size, pct, expected):
    assert threshold_for(I864P, geo, size, pct) == D(expected)


def test_threshold_invalid():
    with pytest.raises(EngineError):
        threshold_for(I864P, "guam", 3, 125)
    with pytest.raises(EngineError):
        threshold_for(I864P, "contiguous", 0, 125)


# ---- core scenarios ----

def test_f4_family_assets_cover_shortfall():
    # Sponsor + spouse + child (10) + 4 intending immigrants = 7 → $62,550. Income $60,000 → shortfall $2,550.
    # 5 × 2,550 = $12,750 required; savings $13,000 → covered.
    h = hh(sponsor_current_income=D("60000"), intending_immigrants=imm(4),
           members=[Person("s", "Spouse", "spouse", dob=date(1980, 1, 1)),
                    Person("c", "Child", "child", dob=date(2016, 5, 5))],
           assets=[Asset("sav", "savings", "sponsor", D("13000"), valuation_date=date(2026, 12, 1),
                         convertible_within_one_year=True)])
    r = evaluate(h, CTX, I864P, RULES)
    assert r.household_size == 7 and r.threshold == D("62550.00")
    assert r.shortfall == D("2550.00") and r.multiplier == D("5") and r.required_assets == D("12750.00")
    assert r.eligible_assets == D("13000.00") and r.asset_gap == D("0.00")
    assert r.determination == "assets_cover_shortfall" and r.status_label == "automated_estimate"


def test_exact_threshold_equality_meets():
    h = hh(sponsor_current_income=D("41250"), intending_immigrants=imm(3))  # size 4
    r = evaluate(h, CTX, I864P, RULES)
    assert r.determination == "income_meets_threshold" and r.shortfall == D("0.00")


def test_one_cent_below_threshold():
    h = hh(sponsor_current_income=D("41249.99"), intending_immigrants=imm(3))
    r = evaluate(h, CTX, I864P, RULES)
    assert r.shortfall == D("0.01") and r.required_assets == D("0.05") and r.determination == "shortfall_remaining"


def test_positive_asset_gap():
    # size 2 → 27,050; income 20,000 → shortfall 7,050 → required 35,250; assets 30,000 → gap 5,250
    h = hh(sponsor_current_income=D("20000"),
           assets=[Asset("x", "stocks", "sponsor", D("30000"), valuation_date=date(2026, 11, 30),
                         convertible_within_one_year=True)])
    r = evaluate(h, CTX, I864P, RULES)
    assert (r.shortfall, r.required_assets, r.asset_gap) == (D("7050.00"), D("35250.00"), D("5250.00"))
    assert r.determination == "shortfall_remaining"


def test_three_times_multiplier_usc_spouse():
    ctx = CaseContext("IR1", date(2026, 12, 11), "spouse")
    h = hh(sponsor_current_income=D("20000"))  # shortfall 7,050 → 3× = 21,150
    r = evaluate(h, ctx, I864P, RULES)
    assert r.multiplier == D("3") and r.required_assets == D("21150.00")


def test_multiplier_not_user_selectable_for_joint_sponsor():
    ctx = CaseContext("IR1", date(2026, 12, 11), "spouse")
    r = evaluate(hh(role="joint_sponsor", sponsor_current_income=D("20000")), ctx, I864P, RULES)
    assert r.multiplier == D("5")


def test_orphan_unsupported():
    ctx = CaseContext("IR4", date(2026, 12, 11), "orphan")
    r = evaluate(hh(sponsor_current_income=D("1000")), ctx, I864P, RULES)
    assert r.determination == "unsupported"


def test_military_only_for_petitioner_spouse_child():
    ctx = CaseContext("IR1", date(2026, 12, 11), "spouse")
    assert evaluate(hh(sponsor_active_duty_military=True), ctx, I864P, RULES).threshold == D("21640.00")
    assert evaluate(hh(sponsor_active_duty_military=True, role="joint_sponsor"), ctx, I864P,
                    RULES).threshold == D("27050.00")
    assert evaluate(hh(sponsor_active_duty_military=True), CTX, I864P, RULES).threshold == D("27050.00")


def test_geography_thresholds_differ():
    a = evaluate(hh(geography="alaska", intending_immigrants=imm(2)), CTX, I864P, RULES)
    h_ = evaluate(hh(geography="hawaii", intending_immigrants=imm(2)), CTX, I864P, RULES)
    c = evaluate(hh(intending_immigrants=imm(2)), CTX, I864P, RULES)
    assert (a.threshold, h_.threshold, c.threshold) == (D("42688.00"), D("39275.00"), D("34150.00"))


# ---- household counting ----

def test_household_counts_and_no_duplicates():
    members = [
        Person("sp", "Spouse", "spouse"),
        Person("k1", "Child 20", "child", dob=date(2006, 12, 12)),        # 19 → counted
        Person("k2", "Child 25 not dependent", "child", dob=date(2001, 1, 1)),  # not counted
        Person("k3", "Child 23 dependent", "child", dob=date(2003, 1, 1), listed_on_tax_return=True),
        Person("td", "Mother (dependent)", "tax_dependent", listed_on_tax_return=True),
        Person("p1", "Previously sponsored", "prior_sponsored"),
        Person("rel", "Brother living with sponsor", "relative_living", include_optional=False),
        Person("dup", "Spouse listed again as immigrant", "spouse", applicant_key="a0"),
    ]
    r = evaluate(hh(members=members, intending_immigrants=imm(2)), CTX, I864P, RULES)
    # sponsor, a0, a1, sp, k1, k3, td, p1 = 8
    assert r.household_size == 8
    assert any(s.code == "household.duplicate" for s in r.steps)


def test_child_21st_birthday_boundary():
    # Child turns 21 on the evaluation date → no longer "under 21".
    m = [Person("k", "Kid", "child", dob=date(2005, 12, 11))]
    assert evaluate(hh(members=m), CTX, I864P, RULES).household_size == 2
    m = [Person("k", "Kid", "child", dob=date(2005, 12, 12))]  # turns 21 tomorrow
    assert evaluate(hh(members=m), CTX, I864P, RULES).household_size == 3


def test_leap_day_child_age():
    ctx = CaseContext("F4", date(2025, 2, 28), "sibling")
    m = [Person("k", "Leap", "child", dob=date(2004, 2, 29))]  # turns 21 on 2025-03-01 (non-leap year)
    assert evaluate(hh(members=m), ctx, I864P, RULES).household_size == 3


# ---- contributions ----

def test_contributions_eligible_and_not():
    members = [
        Person("sp", "Spouse", "spouse", dob=date(1980, 1, 1), will_sign_i864a=True, current_income=D("15000")),
        Person("b", "Brother", "relative_living", dob=date(1990, 1, 1), include_optional=True,
               related_by_birth_marriage_adoption=True, lives_with_sponsor_6_months=False, will_sign_i864a=True,
               current_income=D("30000")),
        Person("t", "Teen", "child", dob=date(2010, 1, 1), will_sign_i864a=True, current_income=D("5000")),
        Person("nosign", "Adult dependent", "tax_dependent", dob=date(1950, 1, 1), listed_on_tax_return=True,
               related_by_birth_marriage_adoption=True, current_income=D("9000")),
    ]
    r = evaluate(hh(sponsor_current_income=D("30000"), members=members), CTX, I864P, RULES)
    assert r.contributed_income == D("15000.00") and r.total_income == D("45000.00")
    reasons = {e["key"]: " ".join(e["reasons"]) for e in r.excluded_contributors}
    assert "6 months" in reasons["b"] and "under 18" in reasons["t"] and "I-864A" in reasons["nosign"]


def test_contributor_not_counted_in_household_excluded():
    m = [Person("b", "Brother", "relative_living", dob=date(1990, 1, 1), include_optional=False,
                related_by_birth_marriage_adoption=True, lives_with_sponsor_6_months=True, will_sign_i864a=True,
                current_income=D("30000"))]
    r = evaluate(hh(sponsor_current_income=D("1"), members=m), CTX, I864P, RULES)
    assert r.contributed_income == D("0.00")


def test_contributions_toggle():
    m = [Person("sp", "Spouse", "spouse", dob=date(1980, 1, 1), will_sign_i864a=True, current_income=D("15000"))]
    r = evaluate(hh(members=m, use_contributions=False), CTX, I864P, RULES)
    assert r.contributed_income == D("0.00")


# ---- assets ----

def A(key, kind, value, **kw):
    kw.setdefault("valuation_date", date(2026, 12, 1))
    kw.setdefault("convertible_within_one_year", True)
    return Asset(key, kind, kw.pop("owner", "sponsor"), D(value) if value is not None else None, **kw)


def run_assets(*assets, income="0", **kw):
    return evaluate(hh(sponsor_current_income=D(income), assets=list(assets), **kw), CTX, I864P, RULES)


def test_net_equity_with_liabilities_and_share():
    r = run_assets(A("home", "real_estate_primary", "300000", liabilities=D("220000"), ownership_share=D("0.5"),
                     has_appraisal=True))
    assert r.eligible_assets == D("40000.00")


def test_home_without_appraisal_is_missing_evidence():
    r = run_assets(A("home", "real_estate_primary", "300000"))
    assert r.eligible_assets == D("0.00") and "asset_appraisal:home" in r.missing
    assert r.determination == "insufficient_information"


def test_vehicle_rules():
    assert run_assets(A("car", "vehicle", "20000")).eligible_assets == D("0.00")
    r = run_assets(A("car1", "vehicle", "20000"), A("car2", "vehicle", "8000"))
    assert r.eligible_assets == D("8000.00")  # the higher-value vehicle is left out (conservative)
    r = run_assets(A("car1", "vehicle", "20000", primary_transport=True), A("car2", "vehicle", "8000"))
    assert r.eligible_assets == D("8000.00")  # the vehicle marked as primary transport is the one left out
    r = run_assets(A("car2", "vehicle", "8000"), vehicles_owned=2)  # one listed, another owned and not listed
    assert r.eligible_assets == D("8000.00")


def test_shared_asset_not_double_counted():
    r = run_assets(A("j1", "savings", "10000", ownership_share=D("0.5"), dedupe_key="acct-1"),
                   A("j2", "savings", "10000", ownership_share=D("0.5"), dedupe_key="acct-1", owner="sp"))
    assert r.eligible_assets == D("10000.00")
    r = run_assets(A("j1", "savings", "10000", dedupe_key="acct-1"),
                   A("j2", "savings", "10000", dedupe_key="acct-1", owner="sp"))
    assert r.eligible_assets == D("10000.00") and "asset_duplicate:acct-1" in r.review_flags


def test_missing_valuation_and_convertibility():
    r = run_assets(A("a", "savings", None), A("b", "stocks", "5000", convertible_within_one_year=None),
                   A("c", "bonds", "5000", valuation_date=None))
    assert r.eligible_assets == D("0.00")
    assert {"asset_value:a", "asset_convertible:b", "asset_valuation_date:c"} <= set(r.missing)


def test_business_requires_review_not_auto_eligible():
    r = run_assets(A("biz", "business", "500000"))
    assert r.eligible_assets == D("0.00") and r.status_label == "requires_review"


def test_foreign_currency_needs_rate():
    r = run_assets(A("pk", "savings", "2800000", currency="PKR", owner="immigrant:a0"))
    assert "asset_fx:pk" in r.missing
    r = run_assets(A("pk", "savings", "2800000", currency="PKR", fx_rate_to_usd=D("0.0036"), owner="immigrant:a0"))
    assert r.eligible_assets == D("10080.00")


def test_negative_equity_not_counted():
    r = run_assets(A("h", "real_estate_other", "100000", liabilities=D("150000")))
    assert r.eligible_assets == D("0.00")


@pytest.mark.parametrize("bad", [dict(liabilities=D("-1")), dict(ownership_share=D("0")),
                                 dict(ownership_share=D("1.5"))])
def test_invalid_asset_inputs(bad):
    with pytest.raises(EngineError):
        run_assets(A("x", "savings", "1000", **bad))


def test_negative_income_rejected():
    with pytest.raises(EngineError):
        evaluate(hh(sponsor_current_income=D("-1")), CTX, I864P, RULES)


def test_no_rounding_error():
    # 3 × 0.10 in float is 0.30000000000000004; Decimal path must be exact.
    r = run_assets(A("a", "savings", "0.10"), A("b", "savings", "0.10"), A("c", "savings", "0.10"))
    assert r.eligible_assets == D("0.30")


# ---- missing facts ----

def test_missing_income_is_insufficient_information():
    r = evaluate(hh(sponsor_current_income=None), CTX, I864P, RULES)
    assert r.determination == "insufficient_information" and "sponsor_current_income" in r.missing


def test_missing_domicile_blocks_favourable_result():
    r = evaluate(hh(sponsor_current_income=D("999999"), sponsor_domicile_us=None), CTX, I864P, RULES)
    assert r.determination == "insufficient_information"


def test_domicile_not_met_requires_review():
    r = evaluate(hh(sponsor_current_income=D("999999"), sponsor_domicile_us=False), CTX, I864P, RULES)
    assert r.status_label == "requires_review"


def test_planning_buffer_separate():
    r = evaluate(hh(sponsor_current_income=D("28000"), planning_buffer=D("5000")), CTX, I864P, RULES)
    assert r.threshold == D("27050.00") and r.planning_target == D("32050.00")
    assert r.determination == "income_meets_threshold"


def test_result_never_says_approved():
    r = evaluate(hh(sponsor_current_income=D("999999")), CTX, I864P, RULES)
    blob = json.dumps(r.to_dict()).lower()
    assert "approved" not in blob and "eligible for a visa" not in blob


# ---- assignments ----

def test_assignment_checks():
    apps = [{"key": "p", "label": "P", "intending": True}, {"key": "k", "label": "K", "intending": True}]
    ok = check_assignments(apps, [{"key": "h1", "role": "petitioner", "applicant_keys": ["p", "k"]},
                                  {"key": "j1", "role": "joint_sponsor", "applicant_keys": ["p"]},
                                  {"key": "j2", "role": "joint_sponsor", "applicant_keys": ["k"]}])
    assert ok == []
    bad = check_assignments(apps, [{"key": "h1", "role": "petitioner", "applicant_keys": ["p"]},
                                   {"key": "j1", "role": "joint_sponsor", "applicant_keys": ["p"]},
                                   {"key": "j2", "role": "joint_sponsor", "applicant_keys": ["p"]},
                                   {"key": "j3", "role": "joint_sponsor", "applicant_keys": []}])
    codes = {i["code"] for i in bad}
    assert {"too_many_joint_sponsors", "duplicate_joint_sponsor", "petitioner_not_covering"} <= codes


def test_joint_sponsors_not_pooled():
    # Two joint sponsors, each must meet its own threshold; the engine evaluates households independently.
    j1 = evaluate(hh(role="joint_sponsor", sponsor_current_income=D("20000")), CTX, I864P, RULES)
    j2 = evaluate(hh(role="joint_sponsor", sponsor_current_income=D("20000")), CTX, I864P, RULES)
    assert j1.determination == j2.determination == "shortfall_remaining"  # 40,000 combined would pass; never pooled


# ---- property-based invariants ----

money = st.decimals(min_value=0, max_value=10_000_000, places=2, allow_nan=False, allow_infinity=False)


@settings(max_examples=200, deadline=None)
@given(income=money, values=st.lists(money, max_size=5), n=st.integers(1, 12))
def test_invariants(income, values, n):
    assets = [A(f"a{i}", "savings", str(v)) for i, v in enumerate(values)]
    r = evaluate(hh(sponsor_current_income=income, assets=assets, intending_immigrants=imm(n)), CTX, I864P, RULES)
    assert r.shortfall >= 0
    assert r.eligible_assets == sum((D(str(v)) for v in values), D(0)).quantize(D("0.01"))
    if r.shortfall == 0:
        assert r.determination == "income_meets_threshold"
    else:
        assert r.required_assets == (r.shortfall * 5).quantize(D("0.01"))
        assert r.asset_gap == max(D(0), r.required_assets - r.eligible_assets)


@settings(max_examples=100, deadline=None)
@given(shares=st.lists(st.decimals(min_value=D("0.01"), max_value=1, places=2), min_size=1, max_size=4))
def test_dedupe_invariant(shares):
    assets = [A(f"s{i}", "savings", "1000", ownership_share=s, dedupe_key="same") for i, s in enumerate(shares)]
    r = run_assets(*assets)
    assert r.eligible_assets <= D("1000.00")
