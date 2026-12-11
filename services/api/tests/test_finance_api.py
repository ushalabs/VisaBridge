from app.documents.synthetic import tax_transcript, w2
from tests.conftest import drain_jobs, make_case, register_and_login, token_from_mail

P = {"role": "principal", "relationship_to_principal": "self", "given_name": "Ayesha", "family_name": "Synthetic",
     "date_of_birth": "1980-05-01", "accompanying": "accompanying"}


def setup_case(client):
    register_and_login(client)
    c = make_case(client)
    base = f"/api/cases/{c['id']}"
    pa = client.post(f"{base}/applicants", json=P).json()
    kid = client.post(f"{base}/applicants", json={"role": "derivative", "relationship_to_principal": "child",
                                                  "given_name": "Sara", "family_name": "Synthetic",
                                                  "date_of_birth": "2012-01-01", "accompanying": "accompanying"}).json()
    return c, base, pa, kid


def petitioner(client, base, **patch):
    hh = client.post(f"{base}/finance/households", json={"label": "Petitioner", "role": "petitioner"}).json()
    body = {"sponsor_domicile_us": True, "sponsor_age_18_plus": True, "sponsor_is_usc": True,
            "current_income": "30000", "income_continuing": True} | patch
    assert client.patch(f"{base}/finance/households/{hh['id']}", json=body).status_code == 200
    return hh


def test_petitioner_assessment_with_assets(client):
    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base)
    hb = f"{base}/finance/households/{hh['id']}"
    assert set(hh["assigned_applicant_ids"]) == {pa["id"], kid["id"]}
    # size 3 → $34,150 ; income 30,000 → shortfall 4,150 → 5× = 20,750
    client.post(f"{hb}/assets", json={"kind": "savings", "description": "Savings", "gross_value": "25000",
                                      "valuation_date": "2026-11-01", "convertible_within_one_year": True})
    r = client.post(f"{hb}/assess")
    assert r.status_code == 200, r.text
    main = r.json()["scenarios"]["with_assets"]
    assert main["household_size"] == 3 and main["threshold"] == "34150.00"
    assert main["shortfall"] == "4150.00" and main["required_assets"] == "20750.00"
    assert main["determination"] == "assets_cover_shortfall"
    assert r.json()["scenarios"]["sponsor_income_only"]["determination"] == "shortfall_remaining"
    assert r.json()["rule_refs"][0]["version"] == "2026-03-01"


def test_input_change_supersedes_assessment(client):
    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base, current_income="90000")
    hb = f"{base}/finance/households/{hh['id']}"
    first = client.post(f"{hb}/assess").json()
    client.patch(hb, json={"current_income": "10000"})
    hist = client.get(f"{hb}/assessments").json()
    assert hist[0]["id"] == first["id"] and hist[0]["status"] == "superseded"
    assert hist[0]["superseded_reason"] == "household_updated"
    # family change also supersedes
    second = client.post(f"{hb}/assess").json()
    client.patch(f"{base}/applicants/{kid['id']}", json={"accompanying": "follow_to_join"})
    assert client.get(f"{hb}/assessments").json()[0]["status"] == "superseded"
    third = client.post(f"{hb}/assess").json()
    assert third["follow_to_join_excluded"] == [kid["id"]]
    assert third["scenarios"]["with_assets"]["household_size"] == 2
    assert second["id"] != third["id"]


def test_rule_unavailable_blocks(client, db):
    from sqlalchemy import update

    from app.policies.models import RuleVersion

    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base)
    db.execute(update(RuleVersion).where(RuleVersion.dataset == "us.i864p").values(status="retired"))
    db.commit()
    r = client.post(f"{base}/finance/households/{hh['id']}/assess")
    assert r.status_code == 409 and r.json()["error"]["code"] == "rule_unavailable"


def test_joint_sponsor_rules(client):
    c, base, pa, kid = setup_case(client)
    petitioner(client, base)
    j1 = client.post(f"{base}/finance/households", json={"label": "JS1", "role": "joint_sponsor"}).json()
    j2 = client.post(f"{base}/finance/households", json={"label": "JS2", "role": "joint_sponsor"}).json()
    assert client.put(f"{base}/finance/households/{j1['id']}/assignments",
                      json={"applicant_ids": [pa["id"]]}).status_code == 200
    r = client.put(f"{base}/finance/households/{j2['id']}/assignments", json={"applicant_ids": [pa["id"]]})
    assert r.json()["error"]["code"] == "duplicate_joint_sponsor"
    assert client.put(f"{base}/finance/households/{j2['id']}/assignments",
                      json={"applicant_ids": [kid["id"]]}).status_code == 200
    j3 = client.post(f"{base}/finance/households", json={"label": "JS3", "role": "joint_sponsor"}).json()
    issues = client.get(f"{base}/finance/households").json()["assignment_issues"]
    assert any(i["code"] == "too_many_joint_sponsors" for i in issues) and j3
    # Joint sponsor household size counts only its assigned immigrants
    client.patch(f"{base}/finance/households/{j1['id']}", json={"sponsor_domicile_us": True, "sponsor_age_18_plus": True,
                                                                "current_income": "27050", "income_continuing": True})
    r = client.post(f"{base}/finance/households/{j1['id']}/assess").json()
    assert r["scenarios"]["with_assets"]["household_size"] == 2
    assert r["scenarios"]["with_assets"]["determination"] == "income_meets_threshold"


def test_duplicate_asset_ownership_rejected(client):
    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base)
    hb = f"{base}/finance/households/{hh['id']}"
    a = {"kind": "savings", "description": "Joint", "gross_value": "1000", "dedupe_key": "acct", "ownership_share": "0.6"}
    assert client.post(f"{hb}/assets", json=a).status_code == 201
    assert client.post(f"{hb}/assets", json=a).json()["error"]["code"] == "duplicate_ownership"
    assert client.post(f"{hb}/assets", json=a | {"gross_value": "-5"}).status_code == 422


def test_sponsor_privacy(client, new_client):
    """A sponsor's raw evidence is invisible to the family; only a summary they choose to share is visible."""
    c, base, pa, kid = setup_case(client)
    client.post(f"{base}/invitations", json={"email": "sponsor@example.com", "role": "sponsor",
                                             "consent_confirmed": True})
    tok = token_from_mail(client, "sponsor@example.com", "case_invitation")
    sp = new_client()
    register_and_login(sp, email="sponsor@example.com")
    sp.post("/api/invitations/accept", json={"token": tok})
    hhs = sp.get(f"{base}/finance/households").json()["households"]
    mine = next(h for h in hhs if h["access"] == "full")
    hb = f"{base}/finance/households/{mine['id']}"
    sp.patch(hb, json={"sponsor_domicile_us": True, "sponsor_age_18_plus": True, "current_income": "80000",
                       "income_continuing": True})
    sp.put(f"{hb}/assignments", json={"applicant_ids": [pa["id"]]})
    doc = sp.post(f"{base}/documents", files={"file": ("t.pdf", tax_transcript(2025, "80,000.00"), "application/pdf")},
                  data={"category": "tax_transcript", "household_id": mine["id"]}).json()
    sp.post(f"{hb}/assess")

    # Case owner: no access to the raw household or the document before sharing
    assert client.get(hb).status_code == 404
    assert client.get(f"{base}/documents/{doc['id']}/content").status_code == 404
    owner_view = next(h for h in client.get(f"{base}/finance/households").json()["households"] if h["id"] == mine["id"])
    assert owner_view["access"] == "none" and owner_view["summary"] is None
    # A derivative family member also cannot see it
    client.post(f"{base}/invitations", json={"email": "kid@example.com", "role": "derivative",
                                             "applicant_id": kid["id"], "consent_confirmed": True})
    ktok = token_from_mail(client, "kid@example.com", "case_invitation")
    k = new_client()
    register_and_login(k, email="kid@example.com")
    k.post("/api/invitations/accept", json={"token": ktok})
    assert k.get(hb).status_code == 404
    assert k.get(f"{base}/documents/{doc['id']}/content").status_code == 404
    assert all(d["id"] != doc["id"] for d in k.get(f"{base}/documents").json())

    # Sponsor shares a summary: owner sees figures but still not raw evidence
    sp.post(f"{hb}/share", json={"share": True})
    s = client.get(hb).json()
    assert s["access"] == "summary" and s["summary"]["determination"] == "income_meets_threshold"
    assert "current_income" not in s and "assets" not in s
    assert client.get(f"{base}/documents/{doc['id']}/content").status_code == 404
    assert client.patch(hb, json={"current_income": "1"}).status_code == 404
    assert client.post(f"{hb}/share", json={"share": False}).status_code == 404
    # The derivative still sees nothing
    assert k.get(hb).status_code == 404


def test_document_upload_validation(client):
    c, base, pa, kid = setup_case(client)
    up = lambda name, data, cat="other": client.post(f"{base}/documents", files={"file": (name, data, "application/pdf")},  # noqa: E731
                                                     data={"category": cat})
    assert up("x.pdf", b"").status_code == 422
    assert up("x.exe", b"MZ\x90\x00 this is not a pdf").json()["error"]["code"] == "file_rejected"
    assert up("broken.pdf", b"%PDF-1.4\n garbage without structure").status_code == 422
    big = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 + 10)
    assert "larger" in up("big.pdf", big).json()["error"]["message"]
    r = up("../../etc/passwd.pdf", tax_transcript(2025, "1.00"))
    assert r.status_code == 201 and r.json()["display_name"] == "passwd.pdf"
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    assert up("p.png", png).json()["mime_type"] == "image/png"


def test_encrypted_pdf_rejected(client):
    import io

    from pypdf import PdfReader, PdfWriter

    c, base, pa, kid = setup_case(client)
    w = PdfWriter()
    w.append(PdfReader(io.BytesIO(tax_transcript(2025, "1.00"))))
    w.encrypt("pw")
    buf = io.BytesIO()
    w.write(buf)
    r = client.post(f"{base}/documents", files={"file": ("e.pdf", buf.getvalue(), "application/pdf")},
                    data={"category": "other"})
    assert "password-protected" in r.json()["error"]["message"]


def test_irs_extraction_correction_updates_results(client):
    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base)
    hb = f"{base}/finance/households/{hh['id']}"
    d = client.post(f"{base}/documents", files={"file": ("t.pdf", tax_transcript(2025, "85,000.00"), "application/pdf")},
                    data={"category": "tax_transcript", "household_id": hh["id"]}).json()
    assert d["status"] == "extracting"
    drain_jobs()
    got = client.get(f"{base}/documents/{d['id']}").json()
    assert got["status"] == "extracted"
    f = {x["field"]: x for x in got["fields"]}
    assert f["tax_year"]["value"] == "2025" and f["total_income"]["value"] == "85000.00"
    assert f["total_income"]["method"] == "pdf_text" and f["total_income"]["page"] == 1
    client.post(f"{hb}/assess")
    # user corrects the income → tax record updated with provenance, assessment superseded
    r = client.post(f"{base}/documents/{d['id']}/confirm-extraction",
                    json={"fields": {"total_income": "84,500.00", "tax_year": "2025",
                                     "filing_status": "Married Filing Joint"}})
    assert r.status_code == 200
    got = client.get(f"{base}/documents/{d['id']}").json()
    tf = {x["field"]: x for x in got["fields"]}["total_income"]
    assert tf["value"] == "84500.00" and tf["corrected_from"] == "85000.00" and tf["confirmed"]
    assert client.get(f"{hb}/assessments").json()[0]["status"] == "superseded"
    ta = client.get(f"{hb}/tax-analysis").json()
    y = next(r for r in ta["years"] if r["tax_year"] == 2025)
    assert y["total_income"] == "84500.00" and y["confirmed"]
    assert ta["missing_years"] == [2024, 2023] and "Descriptive only" in ta["average_note"]


def test_joint_return_not_double_counted_with_w2(client):
    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base)
    hb = f"{base}/finance/households/{hh['id']}"
    t = client.post(f"{base}/documents", files={"file": ("t.pdf", tax_transcript(2025, "90,000.00"), "application/pdf")},
                    data={"category": "tax_transcript", "household_id": hh["id"]}).json()
    w = client.post(f"{base}/documents", files={"file": ("w.pdf", w2(2025, "40000.00"), "application/pdf")},
                    data={"category": "w2", "household_id": hh["id"]}).json()
    drain_jobs()
    client.post(f"{base}/documents/{t['id']}/confirm-extraction", json={"fields": {"tax_year": "2025"}})
    client.post(f"{base}/documents/{w['id']}/confirm-extraction", json={"fields": {"tax_year": "2025", "wages": "40000"}})
    y = next(r for r in client.get(f"{hb}/tax-analysis").json()["years"] if r["tax_year"] == 2025)
    assert y["total_income"] == "90000.00" and y["supporting_w2_1099_total"] == "40000.00"


def test_scanned_image_needs_manual_entry(client):
    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    d = client.post(f"{base}/documents", files={"file": ("scan.png", png, "image/png")},
                    data={"category": "tax_transcript", "household_id": hh["id"]}).json()
    drain_jobs()
    assert client.get(f"{base}/documents/{d['id']}").json()["status"] == "needs_manual_entry"


def test_low_confidence_and_missing_field(client):
    from app.documents.extraction import parse_pages
    found = {f.field: f for f in parse_pages(["Tax Year: 2024\nsome text without income"])}
    assert found["tax_year"].confidence < 0.9 and "total_income" not in found


def test_report_and_worksheet(client):
    c, base, pa, kid = setup_case(client)
    hh = petitioner(client, base, current_income="50000")
    client.post(f"{base}/finance/households/{hh['id']}/assess")
    r = client.get(f"{base}/finance/report")
    assert r.status_code == 200 and "Not a government document" in r.text and "uscis.gov/i-864p" in r.text
    assert "approved" not in r.text.lower()
    ws = client.get(f"{base}/finance/households/{hh['id']}/i864-worksheet").json()
    assert ws["edition"] == "08/24/26" and ws["sections"][0]["total"] == 3


def test_forms_catalogue(client):
    forms = client.get("/api/forms").json()
    codes = {f["code"] for f in forms}
    assert {"I-130", "I-864", "I-864A", "I-864EZ", "I-864P", "DS-260"} <= codes
    i864 = client.get("/api/forms/i-864").json()
    assert i864["edition"] == "08/24/26" and i864["freshness"] in ("current", "stale")
    assert client.get("/api/forms/nope").status_code == 404


def test_document_grant_and_revocation(client, new_client):
    c, base, pa, kid = setup_case(client)
    d = client.post(f"{base}/documents", files={"file": ("p.pdf", tax_transcript(2025, "1.00"), "application/pdf")},
                    data={"category": "passport", "applicant_id": pa["id"]}).json()
    client.post(f"{base}/invitations", json={"email": "col@example.com", "role": "collaborator",
                                             "consent_confirmed": True})
    tok = token_from_mail(client, "col@example.com", "case_invitation")
    col = new_client()
    register_and_login(col, email="col@example.com")
    col.post("/api/invitations/accept", json={"token": tok})
    assert col.get(f"{base}/documents/{d['id']}/content").status_code == 404
    uid = col.get("/api/auth/me").json()["user"]["id"]
    assert client.post(f"{base}/documents/{d['id']}/grants", json={"user_id": uid, "days": 7}).status_code == 201
    r = col.get(f"{base}/documents/{d['id']}/content")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    assert col.delete(f"{base}/documents/{d['id']}?confirm=DELETE").status_code == 403
    client.delete(f"{base}/documents/{d['id']}/grants/{uid}")
    assert col.get(f"{base}/documents/{d['id']}/content").status_code == 404
    # membership revocation also revokes grants
    client.post(f"{base}/documents/{d['id']}/grants", json={"user_id": uid, "days": 7})
    mid = next(m["id"] for m in client.get(f"{base}/members").json() if m["role"] == "collaborator")
    client.delete(f"{base}/members/{mid}")
    assert col.get(f"{base}/documents/{d['id']}/content").status_code == 404
