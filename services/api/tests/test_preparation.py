from datetime import date, timedelta

from app.civil.audit import audit_applicant, compare_names
from app.documents.synthetic import make_pdf
from tests.conftest import drain_jobs, make_case, register_and_login, token_from_mail

P = {"role": "principal", "relationship_to_principal": "self", "given_name": "Muhammad", "family_name": "Example",
     "date_of_birth": "1980-05-01", "marital_status": "married"}


def setup(client):
    register_and_login(client)
    c = make_case(client)
    a = client.post(f"/api/cases/{c['id']}/applicants", json=P).json()
    return c, a


# ---- M11 DS-260 ----

def test_ds260_validation_and_confirmation(client):
    c, a = setup(client)
    base = f"/api/cases/{c['id']}/applicants/{a['id']}/ds260"
    ws = client.get(base).json()
    assert ws["version"] == 0 and ws["completion"]["confirmed_count"] == 0 and "CEAC" in ws["notice"]
    body = {"expected_version": 0, "sections": {
        "addresses": [{"label": "Lahore home", "start": "1996-05-01", "end": "2010-01-01"},
                      {"label": "Islamabad flat", "start": "2009-06-01"}],
        "employment": [{"label": "Job", "start": "2005-01-01", "end": "2004-01-01"}],
        "family": [{"relationship": "father", "name": "F"}]}}
    r = client.put(base, json=body).json()
    codes = {i["code"] for i in r["issues"]}
    assert {"overlap", "end_before_start", "parents_missing"} <= codes and r["version"] == 1
    assert client.put(base, json=body).status_code == 409  # stale version
    assert client.put(base, json=body | {"expected_version": 1, "sections": {"passport_number": "X"}}).status_code == 422
    conf = client.post(f"{base}/confirm", json={"section": "addresses", "confirmed": True}).json()
    assert conf["completion"]["sections"]["addresses"]["state"] == "confirmed"
    # Editing a confirmed section drops its confirmation
    body2 = {"expected_version": 1, "sections": body["sections"] | {"addresses": [{"label": "Only", "start": "1996-05-01"}]}}
    assert client.put(base, json=body2).json()["completion"]["sections"]["addresses"]["state"] == "draft"
    ex = client.get(f"{base}/export")
    assert "not a submitted application" in ex.text and "Only" in ex.text
    assert client.post(f"{base}/confirm", json={"section": "education", "confirmed": True}).status_code == 400


def test_ds260_access_scoped(client, new_client):
    c, a = setup(client)
    client.post(f"/api/cases/{c['id']}/invitations", json={"email": "col2@example.com", "role": "collaborator", "consent_confirmed": True})
    tok = token_from_mail(client, "col2@example.com", "case_invitation")
    o = new_client()
    register_and_login(o, email="col2@example.com")
    o.post("/api/invitations/accept", json={"token": tok})
    assert o.get(f"/api/cases/{c['id']}/applicants/{a['id']}/ds260").status_code == 404


# ---- M12 civil documents ----

def test_name_comparison():
    assert compare_names("Muhammad Ali Khan", "Khan Muhammad Ali") == "exact"
    assert compare_names("Muhammad Ali", "Mohammed Ali") == "variant"
    assert compare_names("Ayesha Bibi", "Aisha Bi") == "variant"
    assert compare_names("Muhammad Ali", "Muhammad Usman") == "partial"
    assert compare_names("Sara Example", "John Smith") == "different"


def test_audit_rules_pure():
    items = [{"key": "police", "category": "police_certificate", "requirement": "conditional", "applies_to": "age_16_plus", "title": "P"},
             {"key": "passport", "category": "passport", "requirement": "required", "applies_to": "every_applicant", "title": "PP",
              "expiry_check": True},
             {"key": "marriage", "category": "marriage_certificate", "requirement": "conditional", "applies_to": "married", "title": "M"}]
    kid = {"given_name": "Omar", "family_name": "Example", "date_of_birth": date(2015, 1, 1), "marital_status": "single"}
    rows = {r["key"]: r for r in audit_applicant(kid, [], items, date(2026, 12, 11))}
    assert rows["police"]["state"] == "not_applicable" and rows["passport"]["state"] == "missing"
    assert rows["marriage"]["state"] == "not_applicable"
    adult = {"given_name": "Muhammad", "family_name": "Example", "date_of_birth": date(1980, 5, 1), "marital_status": None}
    docs = [{"id": "d1", "category": "passport", "mime_type": "image/png", "page_count": 1, "name_on_document": "Mohammed Example",
             "date_of_birth_on_document": "1980-05-02", "expires_on": "2027-01-01"}]
    rows = {r["key"]: r for r in audit_applicant(adult, docs, items, date(2026, 12, 11))}
    flags = {f["code"] for f in rows["passport"]["flags"]}
    assert flags == {"name_transliteration", "dob_mismatch", "expiring", "check_readability"}
    assert rows["marriage"]["applies"] == "unknown"


def test_civil_audit_api(client):
    c, a = setup(client)
    d = client.post(f"/api/cases/{c['id']}/documents", files={"file": ("p.pdf", make_pdf([["SYNTHETIC passport"]]), "application/pdf")},
                    data={"category": "passport", "applicant_id": a["id"]}).json()
    client.patch(f"/api/cases/{c['id']}/documents/{d['id']}/metadata",
                 json={"name_on_document": "Mohammad Example", "expires_on": "2020-01-01"})
    r = client.get(f"/api/cases/{c['id']}/civil-documents/audit").json()
    pp = next(i for i in r["applicants"][0]["items"] if i["key"] == "passport")
    assert pp["state"] == "uploaded" and {f["code"] for f in pp["flags"]} >= {"name_transliteration", "expired"}
    assert "UNVERIFIED" in r["source"]["reviewer_status"]
    police = next(i for i in r["applicants"][0]["items"] if i["key"] == "police_certificate")
    assert police["unresolved_source_conflict"] is True
    c2 = make_case(client, chargeability_country="BD")
    assert client.get(f"/api/cases/{c2['id']}/civil-documents/audit").json()["error"]["code"] == "checklist_unavailable"


def test_document_version_and_deletion(client):
    c, a = setup(client)
    up = lambda **kw: client.post(f"/api/cases/{c['id']}/documents", files={"file": ("b.pdf", make_pdf([["SYNTHETIC v"]]), "application/pdf")},  # noqa: E731
                                  data={"category": "birth_certificate", "applicant_id": a["id"]} | kw).json()
    v1 = up()
    v2 = up(supersedes_id=v1["id"])
    assert v2["version"] == 2
    assert client.delete(f"/api/cases/{c['id']}/documents/{v2['id']}?confirm=DELETE").status_code == 200
    assert client.get(f"/api/cases/{c['id']}/documents/{v2['id']}/content").status_code == 404


# ---- M13 guidance & notices ----

def test_guidance_and_notices(client):
    g = client.get("/api/guidance?stage=nvc_processing").json()
    assert g["pages"][0]["slug"] == "nvc-processing" and g["pages"][0]["summary_ur"] and "not official translations" in g["translation_note"]
    assert client.get("/api/guidance/nope").status_code == 404
    c, a = setup(client)
    assert client.post("/api/guidance/interview/feedback", json={"helpful": True}).status_code == 201
    n = client.get(f"/api/cases/{c['id']}/notices").json()["notices"]
    assert n[0]["key"] == "iv_issuance_pause_2026" and n[0]["current_status"] == "unverified"
    c2 = make_case(client, chargeability_country="MX")
    assert client.get(f"/api/cases/{c2['id']}/notices").json()["notices"] == []


# ---- M14 notifications ----

def _run_daily():
    from app.core.db import session_factory
    from app.jobs.queue import enqueue

    with session_factory()() as s, s.begin():
        enqueue(s, "monitoring.daily", {"bucket": str(date.today())}, dedupe_key=f"t:{date.today()}:{id(s)}")
    drain_jobs()


def test_passport_expiry_notifications_dedupe(client):
    c, a = setup(client)
    soon = (date.today() + timedelta(days=20)).isoformat()
    client.patch(f"/api/cases/{c['id']}/applicants/{a['id']}", json={"passport_expiry": soon})
    _run_daily()
    _run_daily()  # second run must not duplicate
    inbox = client.get("/api/notifications").json()
    items = [i for i in inbox["items"] if i["kind"] == "passport_expiry"]
    assert len(items) == 1 and items[0]["severity"] == "urgent"
    assert "Muhammad" not in items[0]["title"] + items[0]["body"]  # no personal data in notification text
    nid = items[0]["id"]
    assert client.post(f"/api/notifications/{nid}/read").status_code == 200
    assert client.get("/api/notifications").json()["unread"] == inbox["unread"] - 1


def test_preferences_and_critical_cannot_be_muted(client):
    register_and_login(client)
    prefs = client.get("/api/notifications/preferences").json()
    assert any(p["kind"] == "deadline" and p["critical"] for p in prefs)
    assert client.put("/api/notifications/preferences", json={"kind": "deadline", "in_app": False, "email": False}).status_code == 400
    assert client.put("/api/notifications/preferences", json={"kind": "visa_bulletin", "in_app": True, "email": True}).status_code == 200


def test_email_notification_has_no_sensitive_content(client):
    email = register_and_login(client)
    client.put("/api/notifications/preferences", json={"kind": "visa_bulletin", "in_app": True, "email": True})
    from app.core.db import session_factory
    from app.visa_bulletin.service import import_bulletin, synthetic_bulletin_html

    c = make_case(client, priority_date="2001-01-01")
    with session_factory()() as s, s.begin():
        import_bulletin(s, raw=synthetic_bulletin_html(date(2026, 12, 1), "01JAN05", "01JAN06").encode(), kind="html", provenance="synthetic")
    assert any(i["kind"] == "visa_bulletin" for i in client.get("/api/notifications").json()["items"])
    mails = [m for m in client.get("/api/dev/mailbox", params={"to": email}).json() if m["template"] == "notification"]
    assert mails and "2001" not in mails[0]["body"] and c["id"] not in mails[0]["body"]


def test_cspa_deadline_reminder(client, db):
    from app.cspa.models import CspaWorksheet

    c, a = setup(client)
    kid = client.post(f"/api/cases/{c['id']}/applicants", json={"role": "derivative", "relationship_to_principal": "child",
                                                                "given_name": "K", "family_name": "E", "date_of_birth": "2005-01-01"}).json()
    import uuid
    db.add(CspaWorksheet(case_id=uuid.UUID(c["id"]), applicant_id=uuid.UUID(kid["id"]), inputs={}, status="under_21_estimate",
                         result={"sought_to_acquire_state": "open"}, deadline=date.today() + timedelta(days=5), rule_ref={}))
    db.commit()
    _run_daily()
    assert any(i["kind"] == "deadline" for i in client.get("/api/notifications").json()["items"])


def test_failing_job_dead_letters_without_crashing(db):
    from app.core.db import session_factory
    from app.jobs.models import Job
    from app.jobs.queue import drain, enqueue

    enqueue(db, "no.such.handler", {}, max_attempts=1)
    db.commit()
    drain(session_factory())
    assert db.query(Job).filter_by(kind="no.such.handler").one().status == "dead"


# ---- M15 interview prep ----

def test_interview_prep(client):
    c, a = setup(client)
    r = client.get(f"/api/cases/{c['id']}/interview-prep").json()
    assert r["post_instructions"].startswith("https://travel.state.gov") and r["panel_physicians"]
    med = next(i for i in r["items"] if i["key"] == "medical_exam")
    assert med["applicants"][0]["state"] == "todo"
    client.put(f"/api/cases/{c['id']}/action-items/interview.medical_exam", json={"state": "done", "applicant_id": a["id"]})
    r = client.get(f"/api/cases/{c['id']}/interview-prep").json()
    assert next(i for i in r["items"] if i["key"] == "medical_exam")["applicants"][0]["state"] == "done"
    c2 = make_case(client, consular_post="Karachi")
    assert client.get(f"/api/cases/{c2['id']}/interview-prep").json()["post_note"]
