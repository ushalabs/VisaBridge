from datetime import date, timedelta

import httpx

from app.cspa.engine import CspaInput, evaluate, ymd
from app.forecasting.engine import Obs, backtest, forecast
from tests.conftest import make_case, register_and_login

AS_OF = date(2026, 12, 1)


def series(n, step_days=30, advance=(1, 1, 1, 0), start=date(2024, 1, 1), first_obs=date(2026, 1, 1)):
    out, dq = [], start
    for i in range(n):
        if i:
            for _ in range(advance[i % len(advance)]):
                dq = date(dq.year + dq.month // 12, dq.month % 12 + 1, 1)
        out.append(Obs(first_obs + timedelta(days=step_days * i), "scheduling", dq))
    return out


# ---- forecasting (synthetic fixtures) ----

def test_insufficient_history():
    f = forecast(series(3), date(2025, 6, 1), visa_available=True, as_of=AS_OF)
    assert f.state == "insufficient_history" and f.earliest is None


def test_single_point_never_extrapolated():
    f = forecast(series(1), date(2025, 6, 1), visa_available=True, as_of=AS_OF)
    assert f.state == "insufficient_history"


def test_visa_unavailable_and_requires_input():
    assert forecast(series(8), date(2025, 6, 1), visa_available=False, as_of=AS_OF).state == "visa_not_available"
    assert forecast(series(8), None, visa_available=True, as_of=AS_OF).state == "requires_input"


def test_post_not_operating():
    s = series(6) + [Obs(date(2026, 11, 20), "post_not_operating", None)]
    assert forecast(s, date(2025, 6, 1), visa_available=True, as_of=AS_OF).state == "not_scheduling"


def test_stalled_and_backwards():
    stalled = series(6, advance=(0,))
    assert forecast(stalled, date(2025, 6, 1), visa_available=True, as_of=AS_OF).state == "stalled"
    back = series(6)
    back.append(Obs(back[-1].observed_on + timedelta(days=30), "scheduling", date(2023, 1, 1)))
    assert forecast(back, date(2026, 6, 1), visa_available=True, as_of=AS_OF).state == "backwards"


def test_duplicates_deduplicated():
    s = series(5)
    f1 = forecast(s, date(2025, 6, 1), visa_available=True, as_of=AS_OF)
    f2 = forecast(s + [s[-1]], date(2025, 6, 1), visa_available=True, as_of=AS_OF)
    assert f1.to_dict() == f2.to_dict()


def test_valid_range_ordered_with_assumptions():
    s = series(8)  # advances 3 of every 4 months
    f = forecast(s, date(2025, 12, 1), visa_available=True, as_of=AS_OF)
    assert f.state == "range" and f.earliest <= f.central <= f.latest_estimate
    assert f.sample_size == 8 and f.assumptions
    within = forecast(s, s[-1].dq_month, visa_available=True, as_of=AS_OF)
    assert within.state == "within_scheduled_range"


def test_no_future_leakage():
    s = series(10)
    cut = s[5].observed_on
    f_cut = forecast(s, date(2026, 6, 1), visa_available=True, as_of=cut)
    f_trim = forecast(s[:6], date(2026, 6, 1), visa_available=True, as_of=cut)
    assert f_cut.to_dict() == f_trim.to_dict()
    bt = backtest(s)
    assert bt["evaluations"] > 0 and all(d["cutoff"] < d["actual"] for d in bt["detail"])


# ---- CSPA (hand-calculated) ----

def C(**kw):
    base = dict(date_of_birth=date(2004, 6, 30), petition_filed=date(2015, 1, 1), petition_approved=date(2016, 1, 1),
                visa_available=date(2025, 9, 1), visa_available_source="bulletin", marital_status="single",
                evaluation_date=date(2026, 1, 15))
    return CspaInput(**base | kw)


def test_cspa_under_21_by_pending_time():
    # Age on 2025-09-01 = 21y 2m 2d. Pending = 365 days (2015 not leap). 2025-09-01 − 365d = 2024-09-01 → age 20y 2m 2d.
    r = evaluate(C())
    assert r.pending_days == 365 and r.age_at_availability["years"] == 21
    assert r.cspa_age == {"years": 20, "months": 2, "days": 2, "negative": False}
    assert r.direction == "under_21" and r.status == "under_21_estimate"
    assert r.sought_to_acquire_deadline == date(2026, 9, 1) and r.sought_to_acquire_state == "open"


def test_cspa_exact_boundary():
    # 21st birthday 2025-06-30. availability − pending must be < 2025-06-30 to be under 21.
    at = evaluate(C(visa_available=date(2026, 6, 30)))   # adjusted = 2025-06-30 → exactly 21 → not under
    below = evaluate(C(visa_available=date(2026, 6, 29)))  # adjusted = 2025-06-29 → under
    assert at.direction == "21_or_over" and below.direction == "under_21"


def test_cspa_leap_day_escalates():
    r = evaluate(C(date_of_birth=date(2004, 2, 29)))
    assert r.twenty_first_birthday == date(2025, 3, 1) and "leap_day_birthday" in r.flags and r.status == "requires_review"


def test_cspa_missing_availability_no_result():
    r = evaluate(C(visa_available=None))
    assert r.status == "insufficient_information" and r.cspa_age is None and "visa_available" in r.missing


def test_cspa_invalid_and_reversed_dates():
    assert evaluate(C(petition_approved=date(2014, 1, 1))).status == "requires_review"
    assert evaluate(C(date_of_birth=None)).status == "insufficient_information"
    assert evaluate(C(visa_available=date(2015, 6, 1))).status == "requires_review"


def test_cspa_sought_to_acquire():
    assert evaluate(C(sought_to_acquire_on=date(2026, 8, 31))).sought_to_acquire_state == "met"
    late = evaluate(C(sought_to_acquire_on=date(2026, 9, 2)))
    assert late.sought_to_acquire_state == "missed" and late.status == "requires_review"
    assert evaluate(C(evaluation_date=date(2026, 9, 2))).sought_to_acquire_state == "missed"


def test_cspa_retrogression_married_and_aos():
    assert evaluate(C(retrogression_after_availability=True)).status == "requires_review"
    assert "married" in evaluate(C(marital_status="married")).flags
    assert evaluate(C(process="adjustment")).status == "unsupported"


def test_ymd_month_end():
    assert ymd(date(2004, 1, 31), date(2004, 3, 1)) == {"years": 0, "months": 1, "days": 1, "negative": False}


# ---- API integration ----

def test_cspa_api_uses_bulletin_history(client, db):
    from app.visa_bulletin.service import import_bulletin, synthetic_bulletin_html

    for m, f4 in ((date(2025, 8, 1), "01JAN12"), (date(2025, 9, 1), "01JUN12")):
        import_bulletin(db, raw=synthetic_bulletin_html(m, f4, "01JAN13").encode(), kind="html", provenance="synthetic")
    db.commit()
    register_and_login(client)
    c = make_case(client, priority_date="2012-03-01", filing_date="2012-03-01", approval_date="2013-03-01")
    kid = client.post(f"/api/cases/{c['id']}/applicants", json={"role": "derivative", "relationship_to_principal": "child",
                                                                "given_name": "K", "family_name": "S",
                                                                "date_of_birth": "2004-06-30", "marital_status": "single"}).json()
    r = client.post(f"/api/cases/{c['id']}/applicants/{kid['id']}/cspa", json={}).json()
    assert r["inputs"]["visa_available"] == "2025-09-01" and r["inputs"]["visa_available_source"] == "bulletin"
    assert r["result"]["pending_days"] == 365 and r["result"]["direction"] == "under_21"
    assert client.get(f"/api/cases/{c['id']}/applicants/{kid['id']}/cspa").json()["id"] == r["id"]
    p = client.post(f"/api/cases/{c['id']}/applicants", json={"role": "principal", "relationship_to_principal": "self",
                                                              "given_name": "P", "family_name": "S"}).json()
    assert client.post(f"/api/cases/{c['id']}/applicants/{p['id']}/cspa", json={}).status_code == 400


def test_forecast_api(client, db):
    from app.forecasting.service import seed_synthetic
    from app.visa_bulletin.service import seed_synthetic as seed_vb

    seed_synthetic(db, "Islamabad", "F4")
    seed_vb(db)
    db.commit()
    register_and_login(client)
    c = make_case(client, priority_date="2001-01-01", dq_date="2025-09-15")
    f = client.get(f"/api/cases/{c['id']}/forecast").json()
    assert f["state"] in ("range", "within_scheduled_range") and "synthetic" in f["provenance"]
    c2 = make_case(client, priority_date="2020-01-01", dq_date="2025-09-15")
    assert client.get(f"/api/cases/{c2['id']}/forecast").json()["state"] == "visa_not_available"


def test_status_tracking_disabled_and_mocked(client, app):
    from app.status_tracking import router as st
    from app.status_tracking.adapters import USCISCaseStatusAdapter

    register_and_login(client)
    c = make_case(client, receipt_number="IOE0912345678")
    ov = client.get(f"/api/cases/{c['id']}/status-tracking").json()
    assert ov["adapters"][0]["state"] == "disabled" and {t["track"] for t in ov["tracks"]} >= {"petition", "nvc", "visa"}
    r = client.post(f"/api/cases/{c['id']}/status-tracking/uscis/refresh")
    assert r.status_code == 503 and r.json()["error"]["code"] == "integration_disabled"

    # MOCKED transport (not a live integration): verifies parsing, provenance tagging, throttling and error handling.
    def handler(req: httpx.Request):
        if req.url.path == "/oauth/accesstoken":
            return httpx.Response(200, json={"access_token": "t"})
        return httpx.Response(200, json={"case_status": {"current_case_status_text_en": "Case Was Approved",
                                                         "current_case_status_desc_en": "mock"}})

    def mocked():
        a = USCISCaseStatusAdapter(transport=httpx.MockTransport(handler))
        a.base, a.client_id, a.client_secret, a.env = "https://api-int.uscis.gov", "id", "secret", "sandbox"
        return a

    app.dependency_overrides[st.get_adapter] = mocked
    try:
        r = client.post(f"/api/cases/{c['id']}/status-tracking/uscis/refresh")
        assert r.status_code == 200 and r.json()["source"] == "uscis_api_sandbox"
        ev = client.get(f"/api/cases/{c['id']}/status-events").json()[0]
        assert ev["source"] == "official_import"
        assert client.post(f"/api/cases/{c['id']}/status-tracking/uscis/refresh").status_code == 429  # throttled
    finally:
        app.dependency_overrides.clear()


def test_uscis_adapter_errors():
    import pytest

    from app.status_tracking.adapters import AdapterDisabled, AdapterError, USCISCaseStatusAdapter

    with pytest.raises(AdapterDisabled):
        USCISCaseStatusAdapter().lookup("IOE0912345678")

    def make(status):
        def h(req):
            if req.url.path == "/oauth/accesstoken":
                return httpx.Response(200, json={"access_token": "t"})
            return httpx.Response(status, json={})
        a = USCISCaseStatusAdapter(transport=httpx.MockTransport(h))
        a.base, a.client_id, a.client_secret, a.env = "https://x", "i", "s", "sandbox"
        return a

    for status, code in ((429, "rate_limited"), (404, "not_found"), (401, "auth_failed")):
        with pytest.raises(AdapterError) as e:
            make(status).lookup("IOE0912345678")
        assert e.value.code == code
    with pytest.raises(AdapterError):
        make(200).lookup("bad")
