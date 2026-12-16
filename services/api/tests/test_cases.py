import uuid

from tests.conftest import PASSWORD, drain_jobs, make_case, register_and_login, token_from_mail


def test_case_crud_and_masking(client):
    register_and_login(client)
    c = make_case(client, receipt_number="IOE0912345678", nvc_case_number="ISL2019123456")
    assert c["receipt_number_masked"].endswith("5678") and "IOE" not in c["receipt_number_masked"]
    assert c["my_role"] == "owner" and c["process"] == "consular"
    r = client.patch(f"/api/cases/{c['id']}", json={"stage": "documentarily_qualified", "expected_version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2
    r = client.patch(f"/api/cases/{c['id']}", json={"title": "x", "expected_version": 1})
    assert r.status_code == 409
    events = client.get(f"/api/cases/{c['id']}/status-events").json()
    assert {e["source"] for e in events} == {"user_confirmed"}
    assert client.get("/api/cases").json()["items"][0]["id"] == c["id"]


def test_case_validation(client):
    register_and_login(client)
    assert client.post("/api/cases", json={"title": "t", "category": "EB2"}).status_code == 422
    assert client.post("/api/cases", json={"title": "t", "category": "F4", "receipt_number": "bad"}).status_code == 422
    assert client.post("/api/cases", json={"title": "t", "category": "F4", "filing_date": "2020-01-02",
                                           "approval_date": "2020-01-01"}).status_code == 422
    r = client.post("/api/cases", json={"title": "t", "category": "F4", "country_code": "CA"})
    assert r.json()["error"]["code"] == "country_unsupported"


def test_cross_case_access_denied(client, new_client):
    register_and_login(client)
    c = make_case(client)
    other = new_client()
    register_and_login(other)
    for path in ("", "/roadmap", "/status-events", "/members", "/applicants"):
        assert other.get(f"/api/cases/{c['id']}{path}").status_code == 404
    assert other.patch(f"/api/cases/{c['id']}", json={"title": "pwn"}).status_code == 404
    assert other.get("/api/cases").json()["items"] == []


def test_archive_blocks_writes(client):
    register_and_login(client)
    c = make_case(client)
    client.post(f"/api/cases/{c['id']}/archive")
    assert client.patch(f"/api/cases/{c['id']}", json={"title": "x"}).json()["error"]["code"] == "case_archived"
    assert client.get("/api/cases").json()["items"] == []
    assert len(client.get("/api/cases?include_archived=true").json()["items"]) == 1
    client.post(f"/api/cases/{c['id']}/restore")
    assert client.patch(f"/api/cases/{c['id']}", json={"title": "x"}).status_code == 200


def test_delete_requires_confirmation(client):
    register_and_login(client)
    c = make_case(client)
    assert client.delete(f"/api/cases/{c['id']}?confirm=no").status_code == 400
    assert client.delete(f"/api/cases/{c['id']}?confirm=DELETE").status_code == 200
    assert client.get(f"/api/cases/{c['id']}").status_code == 404


def test_pagination(client):
    register_and_login(client)
    for i in range(5):
        make_case(client, title=f"case {i}")
    r = client.get("/api/cases?limit=2").json()
    seen = [x["id"] for x in r["items"]]
    while r["next_cursor"]:
        r = client.get(f"/api/cases?limit=2&cursor={r['next_cursor']}").json()
        seen += [x["id"] for x in r["items"]]
    assert len(seen) == 5 == len(set(seen))
    assert client.get("/api/cases?cursor=garbage").status_code == 400


def test_invitation_flow_and_ownership(client, new_client):
    register_and_login(client)
    c = make_case(client)
    r = client.post(f"/api/cases/{c['id']}/invitations", json={"email": "sib@example.com", "role": "collaborator",
                                                               "consent_confirmed": True})
    assert r.status_code == 201
    tok = token_from_mail(client, "sib@example.com", "case_invitation")
    # a different user cannot accept someone else's invitation
    intruder = new_client()
    register_and_login(intruder, email="intruder@example.com")
    r = intruder.post("/api/invitations/accept", json={"token": tok})
    assert r.status_code == 403 and r.json()["error"]["code"] == "invitation_email_mismatch"
    invited = new_client()
    register_and_login(invited, email="sib@example.com")
    r = invited.post("/api/invitations/accept", json={"token": tok})
    assert r.status_code == 200 and r.json()["role"] == "collaborator"
    assert invited.get(f"/api/cases/{c['id']}").json()["my_role"] == "collaborator"
    # collaborator cannot edit the case or manage members
    assert invited.patch(f"/api/cases/{c['id']}", json={"title": "x"}).status_code == 403
    assert invited.post(f"/api/cases/{c['id']}/invitations", json={"email": "z@example.com", "role": "collaborator",
                                                                   "consent_confirmed": True}).status_code == 403
    # reuse of token fails
    assert invited.post("/api/invitations/accept", json={"token": tok}).status_code == 400
    # revocation removes access
    mid = next(m["id"] for m in client.get(f"/api/cases/{c['id']}/members").json() if m["role"] == "collaborator")
    assert client.delete(f"/api/cases/{c['id']}/members/{mid}").status_code == 200
    assert invited.get(f"/api/cases/{c['id']}").status_code == 404


def test_invite_requires_consent(client):
    register_and_login(client)
    c = make_case(client)
    r = client.post(f"/api/cases/{c['id']}/invitations", json={"email": "a@example.com", "role": "collaborator",
                                                               "consent_confirmed": False})
    assert r.json()["error"]["code"] == "consent_required"


def test_roadmap_and_pending_actions(client):
    register_and_login(client)
    c = make_case(client, stage="nvc_processing")
    rm = client.get(f"/api/cases/{c['id']}/roadmap").json()
    assert rm["supported"]
    statuses = {s["key"]: s["status"] for s in rm["steps"]}
    assert statuses["petition_approved"] == "done"
    # NVC fee and document steps may run in parallel
    assert statuses["aos_fee_paid"] == "current" and statuses["ds260_submitted"] == "current"
    assert statuses["visa_available"] == "upcoming"
    keys = {a["key"] for a in rm["pending_actions"]}
    assert "principal_missing" in keys


def test_action_items(client):
    register_and_login(client)
    c = make_case(client)
    assert client.put(f"/api/cases/{c['id']}/action-items/aos_fee_paid", json={"state": "done"}).status_code == 200
    rm = client.get(f"/api/cases/{c['id']}/roadmap").json()
    assert {s["key"]: s["status"] for s in rm["steps"]}["aos_fee_paid"] == "done"
    assert client.put(f"/api/cases/{c['id']}/action-items/bad key!", json={"state": "done"}).status_code == 400


def test_email_job_delivery(client):
    register_and_login(client, email="jobs@example.com")
    assert drain_jobs() >= 1
    mails = client.get("/api/dev/mailbox", params={"to": "jobs@example.com"}).json()
    assert mails[0]["status"] == "captured"


def test_status_event_user_confirmed_only(client):
    register_and_login(client)
    c = make_case(client)
    r = client.post(f"/api/cases/{c['id']}/status-events", json={"track": "nvc", "status": "Case created",
                                                                 "source": "official_import"})
    assert r.status_code == 422  # clients cannot claim official provenance
    r = client.post(f"/api/cases/{c['id']}/status-events", json={"track": "nvc", "status": "Case created"})
    assert r.json()["source"] == "user_confirmed"


def test_unknown_applicant_in_status_event(client):
    register_and_login(client)
    c = make_case(client)
    r = client.post(f"/api/cases/{c['id']}/status-events", json={"track": "visa", "status": "x",
                                                                 "applicant_id": str(uuid.uuid4())})
    assert r.status_code == 404


def test_audit_chain_intact(client, db):
    from app.core.audit import verify_chain

    register_and_login(client)
    make_case(client)
    ok, n = verify_chain(db)
    assert ok and n >= 3


def test_passwordless_access_denied(new_client):
    c = new_client()
    assert c.get("/api/cases").status_code == 401
    assert PASSWORD


def test_audit_chain_ignores_db_timezone(client, db):
    from sqlalchemy import text

    from app.core.audit import verify_chain

    register_and_login(client)
    db.execute(text("SET TIME ZONE 'Asia/Karachi'"))
    ok, n = verify_chain(db)
    assert ok and n >= 1
