"""M07 parser/semantics tests. Fixtures are SYNTHETIC tables modelled on the published layout."""
import json
from datetime import date

import pytest

from app.visa_bulletin import parser as P
from app.visa_bulletin.service import synthetic_bulletin_html


def html(month=date(2026, 12, 1), f4="22OCT12", dff="08JAN14"):
    return synthetic_bulletin_html(month, f4, dff)


def test_parse_both_charts_and_areas():
    b = P.parse_html(html())
    assert b.month == date(2026, 12, 1)
    fad = b.charts["final_action"]["F4"]
    assert fad["ALL"] == P.Cell("date", date(2012, 10, 22))
    assert fad["IN"] == P.Cell("date", date(2007, 2, 15)) and fad["PH"].cutoff == date(2009, 5, 15)
    assert b.charts["dates_for_filing"]["F4"]["ALL"].cutoff == date(2014, 1, 8)


def test_cell_values():
    assert P.parse_cell("C").kind == "current"
    assert P.parse_cell(" u ").kind == "unavailable"
    assert P.parse_cell("01JAN13").cutoff == date(2013, 1, 1)
    with pytest.raises(ValueError):
        P.parse_cell("13/01/2013")


def test_cutoff_semantics_strictly_earlier():
    cut = P.Cell("date", date(2012, 10, 22))
    assert P.is_current(cut, date(2012, 10, 21)) is True
    assert P.is_current(cut, date(2012, 10, 22)) is False  # equality is NOT current
    assert P.is_current(cut, date(2012, 10, 23)) is False
    assert P.is_current(P.Cell("current"), date(2030, 1, 1)) is True
    assert P.is_current(P.Cell("unavailable"), date(1990, 1, 1)) is None


def test_country_mapping():
    assert P.area_for_country("PK") == "ALL" and P.area_for_country("IN") == "IN"
    assert P.area_for_country("CN") == "CN" and P.area_for_country(None) == "ALL"


def test_missing_column_and_bad_value_rejected():
    bad = html().replace("<td>PHILIPPINES</td>", "<td>OTHER</td>", 1)
    with pytest.raises(P.ParseError) as e:
        P.parse_html(bad)
    assert any("missing column PH" in x for x in e.value.errors)
    with pytest.raises(P.ParseError):
        P.parse_html(html(f4="SOON"))
    with pytest.raises(P.ParseError):
        P.parse_html("<html>no tables</html>", date(2026, 1, 1))


def test_json_import_and_validation():
    doc = {"month": "2026-12", "final_action": {c: {a: "C" for a in P.AREAS} for c in P.CATEGORIES},
           "dates_for_filing": {c: {a: "01JAN20" for a in P.AREAS} for c in P.CATEGORIES}}
    b = P.parse_json(json.loads(json.dumps(doc)))
    assert b.charts["final_action"]["F4"]["ALL"].kind == "current"
    del doc["dates_for_filing"]["F4"]
    with pytest.raises(P.ParseError):
        P.parse_json(doc)
    doc["dates_for_filing"]["F4"] = {a: "01JAN30" for a in P.AREAS}  # after the bulletin month: implausible
    with pytest.raises(P.ParseError):
        P.parse_json(doc)


def _admin(client, db):
    import pyotp

    from app.auth.models import User, UserRole
    from tests.conftest import register_and_login

    email = register_and_login(client)
    u = db.query(User).filter_by(email=email).one()
    db.add(UserRole(user_id=u.id, role="admin"))
    db.commit()
    sec = client.post("/api/auth/mfa/enroll").json()["secret"]
    client.post("/api/auth/mfa/activate", json={"code": pyotp.TOTP(sec).now()})
    return email


def imp(client, data, kind="html", **extra):
    return client.post("/api/admin/visa-bulletins/import", files={"file": ("b", data, "text/html")},
                       data={"kind": kind, "provenance": "synthetic"} | extra)


def test_import_duplicate_quarantine_and_history(client, db):
    _admin(client, db)
    r = imp(client, html(date(2026, 11, 1), "22OCT11").encode())
    assert r.json()["outcome"] == "imported"
    assert imp(client, html(date(2026, 11, 1), "22OCT11").encode()).json()["outcome"] == "duplicate"
    assert imp(client, html(date(2026, 12, 1), "22OCT12").encode()).json()["outcome"] == "imported"
    # malformed snapshot is quarantined and does not overwrite known-good data
    r = imp(client, html(date(2026, 12, 1), "GARBAGE").encode())
    assert r.status_code == 422 and r.json()["error"]["code"] == "bulletin_quarantined"
    latest = client.get("/api/visa-bulletin/latest?category=F4&country=PK").json()
    assert latest["charts"]["final_action"]["cell"]["cutoff"] == "2012-10-22"
    # retrogression detection
    imp(client, html(date(2027, 1, 1), "01JAN10").encode())
    series = client.get("/api/visa-bulletin/history?category=F4&country=PK").json()["series"]
    assert [s["movement"] for s in series] == [None, "advanced", "retrogressed"]
    statuses = {i["status"] for i in client.get("/api/visa-bulletin/imports").json()}
    assert "quarantined" in statuses


def test_import_requires_admin_with_mfa(client, db):
    from tests.conftest import register_and_login

    register_and_login(client)
    assert imp(client, html().encode()).status_code == 403


def test_case_availability(client, db):
    from tests.conftest import make_case

    _admin(client, db)
    imp(client, html(date(2026, 11, 1), "22OCT11").encode())
    imp(client, html(date(2026, 12, 1), "22OCT12").encode())
    c = make_case(client, priority_date="2012-03-01", approval_date="2014-01-01")
    a = client.get(f"/api/cases/{c['id']}/visa-availability").json()
    assert a["charts"]["final_action"]["state"] == "current"
    assert a["first_current_final_action"] == "2026-12-01"
    c2 = make_case(client, priority_date="2013-01-01")
    a2 = client.get(f"/api/cases/{c2['id']}/visa-availability").json()
    assert a2["charts"]["final_action"]["state"] == "not_current"
    assert a2["charts"]["dates_for_filing"]["state"] == "current"
    c3 = make_case(client, category="IR1")
    assert client.get(f"/api/cases/{c3['id']}/visa-availability").json()["supported"] is False


def test_fetch_disabled_and_allowlist():
    import httpx

    from app.core.fetch import FetchBlocked, fetch

    with pytest.raises(FetchBlocked):
        fetch("https://travel.state.gov/x")  # disabled by default
    t = httpx.MockTransport(lambda r: httpx.Response(200, content=b"ok"))
    for bad in ("http://travel.state.gov/x", "https://evil.example/x", "https://169.254.169.254/latest/meta-data",
                "https://user:pw@travel.state.gov/x", "https://localhost/x"):
        with pytest.raises(FetchBlocked):
            fetch(bad, transport=t, resolve=False)
    assert fetch("https://travel.state.gov/x", transport=t, resolve=False) == b"ok"
    redirect = httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "http://10.0.0.1/"}))
    with pytest.raises(FetchBlocked):
        fetch("https://travel.state.gov/x", transport=redirect, resolve=False)
