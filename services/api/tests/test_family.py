from tests.conftest import make_case, register_and_login, token_from_mail

P = {"role": "principal", "relationship_to_principal": "self", "given_name": "Ayesha", "family_name": "Synthetic",
     "date_of_birth": "1980-05-01", "marital_status": "married", "passport_expiry": "2031-01-01"}


def test_family_flow(client):
    register_and_login(client)
    c = make_case(client)
    base = f"/api/cases/{c['id']}/applicants"
    assert client.post(base, json=P).status_code == 201
    assert client.post(base, json=P).json()["error"]["code"] == "principal_exists"
    sp = client.post(base, json={"role": "derivative", "relationship_to_principal": "spouse", "given_name": "Bilal",
                                 "family_name": "Synthetic", "date_of_birth": "1978-02-02"})
    assert sp.status_code == 201
    assert client.post(base, json={"role": "derivative", "relationship_to_principal": "spouse", "given_name": "X",
                                   "family_name": "Y"}).json()["error"]["code"] == "spouse_exists"
    assert client.post(base, json={"role": "derivative", "relationship_to_principal": "self", "given_name": "X",
                                   "family_name": "Y"}).status_code == 422
    assert client.post(base, json={"role": "derivative", "relationship_to_principal": "child", "given_name": "X",
                                   "family_name": "Y", "date_of_birth": "2999-01-01"}).status_code == 422
    assert len(client.get(base).json()) == 2


def test_child_over_18_flags_cspa_not_removed(client):
    register_and_login(client)
    c = make_case(client)
    base = f"/api/cases/{c['id']}/applicants"
    client.post(base, json=P)
    kid = client.post(base, json={"role": "derivative", "relationship_to_principal": "child", "given_name": "Sara",
                                  "family_name": "Synthetic", "date_of_birth": "2004-06-30",
                                  "marital_status": "single"}).json()
    acts = client.get(f"/api/cases/{c['id']}/roadmap").json()["pending_actions"]
    assert any(a["key"] == "cspa_review" and a["applicant_id"] == kid["id"] for a in acts)
    assert any(a["id"] == kid["id"] for a in client.get(base).json())  # still present


def test_married_child_flagged(client):
    register_and_login(client)
    c = make_case(client)
    base = f"/api/cases/{c['id']}/applicants"
    client.post(base, json={"role": "derivative", "relationship_to_principal": "child", "given_name": "S",
                            "family_name": "T", "date_of_birth": "2010-01-01", "marital_status": "married"})
    acts = client.get(f"/api/cases/{c['id']}/roadmap").json()["pending_actions"]
    assert any(a["key"] == "derivative_marital" for a in acts)


def test_immediate_relative_has_no_derivatives(client):
    register_and_login(client)
    c = make_case(client, category="IR1")
    r = client.post(f"/api/cases/{c['id']}/applicants",
                    json={"role": "derivative", "relationship_to_principal": "child", "given_name": "A",
                          "family_name": "B"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "derivatives_not_allowed"


def test_derivative_privacy(client, new_client):
    register_and_login(client)
    c = make_case(client)
    base = f"/api/cases/{c['id']}/applicants"
    client.post(base, json=P)
    kid = client.post(base, json={"role": "derivative", "relationship_to_principal": "child", "given_name": "Sara",
                                  "family_name": "Synthetic", "date_of_birth": "2012-06-30"}).json()
    client.post(f"/api/cases/{c['id']}/invitations", json={"email": "kid@example.com", "role": "derivative",
                                                           "applicant_id": kid["id"], "consent_confirmed": True})
    tok = token_from_mail(client, "kid@example.com", "case_invitation")
    d = new_client()
    register_and_login(d, email="kid@example.com")
    d.post("/api/invitations/accept", json={"token": tok})
    rows = {r["id"]: r for r in d.get(base).json()}
    assert "date_of_birth" in rows[kid["id"]]  # own record: full
    principal = next(r for r in rows.values() if r["role"] == "principal")
    assert "date_of_birth" not in principal and "passport_expiry" not in principal  # others: limited
    assert d.patch(f"{base}/{kid['id']}", json={"passport_expiry": "2030-01-01"}).status_code == 200
    assert d.patch(f"{base}/{principal['id']}", json={"given_name": "X"}).status_code == 403
    assert d.post(base, json=P).status_code == 403


def test_delete_requires_confirm(client):
    register_and_login(client)
    c = make_case(client)
    a = client.post(f"/api/cases/{c['id']}/applicants", json=P).json()
    assert client.delete(f"/api/cases/{c['id']}/applicants/{a['id']}").status_code == 400
    assert client.delete(f"/api/cases/{c['id']}/applicants/{a['id']}?confirm=DELETE").status_code == 200
