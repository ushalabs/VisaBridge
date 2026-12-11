"""Document upload/download/sharing and extraction review (M05, M12)."""
import hashlib
import uuid
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.deps import Principal, current_principal
from app.cases.access import membership, require_case
from app.core import audit
from app.core.config import get_settings
from app.core.db import get_db, utcnow
from app.core.errors import AppError, bad_request, not_found
from app.documents import service, validation
from app.documents.models import CATEGORIES, Document, DocumentGrant, ExtractionField
from app.documents.storage import get_storage
from app.family.models import Applicant
from app.jobs.queue import enqueue

router = APIRouter(prefix="/api/cases/{case_id}/documents", tags=["documents"])


def doc_out(d: Document, fields: list[ExtractionField] | None = None, manage: bool = False) -> dict:
    out = {"id": d.id, "category": d.category, "display_name": d.display_name, "mime_type": d.mime_type,
           "size_bytes": d.size_bytes, "page_count": d.page_count, "status": d.status, "status_reason": d.status_reason,
           "household_id": d.household_id, "applicant_id": d.applicant_id, "version": d.version,
           "supersedes_id": d.supersedes_id, "created_at": d.created_at, "can_manage": manage,
           "name_on_document": d.name_on_document, "date_of_birth_on_document": d.date_of_birth_on_document,
           "issued_on": d.issued_on, "expires_on": d.expires_on, "issuing_authority": d.issuing_authority}
    if fields is not None:
        out["fields"] = [{"id": f.id, "field": f.field,
                          "value": f.value_text if f.value_decimal is None else str(f.value_decimal),
                          "confidence": str(f.confidence) if f.confidence is not None else None, "method": f.method,
                          "page": f.page, "source_snippet": f.source_snippet, "confirmed": f.confirmed_at is not None,
                          "corrected_from": f.corrected_from, "parser_version": f.parser_version} for f in fields]
    return out


def _get(db, case_id, doc_id, user, manage=False) -> Document:
    require_case(db, case_id, user)
    d = db.get(Document, doc_id)
    if d is None or d.case_id != case_id or not service.can_view(db, d, user):
        raise not_found("document")
    if manage and not service.can_manage(db, d, user):
        raise AppError(403, "forbidden", "only the owner of this evidence can do that")
    return d


@router.post("", status_code=201)
async def upload(case_id: uuid.UUID, file: UploadFile = File(...), category: str = Form(...),
                 household_id: uuid.UUID | None = Form(None), applicant_id: uuid.UUID | None = Form(None),
                 supersedes_id: uuid.UUID | None = Form(None), p: Principal = Depends(current_principal),
                 db: DbSession = Depends(get_db)):
    _, m = require_case(db, case_id, p.user, "view", allow_archived=False)
    if category not in CATEGORIES:
        raise bad_request("unknown document category")
    s = get_settings()
    if household_id:
        from app.finance.access import household_access
        from app.finance.models import SponsorHousehold

        hh = db.get(SponsorHousehold, household_id)
        if hh is None or hh.case_id != case_id or household_access(db, hh, p.user) != "full":
            raise not_found("household")
    if applicant_id:
        a = db.get(Applicant, applicant_id)
        if a is None or a.case_id != case_id:
            raise not_found("applicant")
        if not (m.role == "owner" or (m.role == "derivative" and m.applicant_id == a.id)):
            raise AppError(403, "forbidden", "you can only upload documents for yourself")
    if not household_id and not applicant_id and m.role not in ("owner",):
        raise AppError(403, "forbidden", "case-level documents can only be uploaded by the case owner")
    data = await file.read(s.max_upload_bytes + 1)
    checked = validation.check(data, max_bytes=s.max_upload_bytes, max_pages=s.max_pdf_pages)
    if not checked.ok:
        audit.record(db, "document.rejected", actor=p.user, case_id=case_id, meta={"reason": checked.reason})
        raise AppError(422, "file_rejected", checked.reason or "file rejected")
    version, prior = 1, None
    if supersedes_id:
        prior = db.get(Document, supersedes_id)
        if prior is None or prior.case_id != case_id or not service.can_manage(db, prior, p.user):
            raise not_found("document")
        version = prior.version + 1
    key = get_storage().put(data)
    d = Document(case_id=case_id, household_id=household_id, applicant_id=applicant_id, uploaded_by=p.user.id,
                 category=category, display_name=validation.sanitize_filename(file.filename or "document"),
                 storage_key=key, mime_type=checked.mime, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                 page_count=checked.pages, status="accepted", version=version, supersedes_id=supersedes_id)
    db.add(d)
    db.flush()
    if prior is not None:
        prior.deleted_at = None  # older versions are retained for history; superseded marker via supersedes_id
    enqueue(db, "documents.extract", {"document_id": str(d.id)}, dedupe_key=f"extract:{d.id}", max_attempts=2)
    if category in ("tax_transcript", "tax_return", "w2", "1099") and checked.mime == "application/pdf":
        d.status = "extracting"
    audit.record(db, "document.uploaded", actor=p.user, resource_type="document", resource_id=d.id, case_id=case_id,
                 meta={"category": category, "size": len(data)})
    return doc_out(d, [], True)


@router.get("")
def list_docs(case_id: uuid.UUID, household_id: uuid.UUID | None = None, applicant_id: uuid.UUID | None = None,
              p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    require_case(db, case_id, p.user)
    stmt = select(Document).where(Document.case_id == case_id, Document.deleted_at.is_(None))
    if household_id:
        stmt = stmt.where(Document.household_id == household_id)
    if applicant_id:
        stmt = stmt.where(Document.applicant_id == applicant_id)
    rows = db.execute(stmt.order_by(Document.created_at.desc()).limit(200)).scalars().all()
    return [doc_out(d, manage=service.can_manage(db, d, p.user)) for d in rows if service.can_view(db, d, p.user)]


@router.get("/{doc_id}")
def get_doc(case_id: uuid.UUID, doc_id: uuid.UUID, p: Principal = Depends(current_principal),
            db: DbSession = Depends(get_db)):
    d = _get(db, case_id, doc_id, p.user)
    fields = db.execute(select(ExtractionField).where(ExtractionField.document_id == d.id)
                        .order_by(ExtractionField.field)).scalars().all()
    return doc_out(d, list(fields), service.can_manage(db, d, p.user))


@router.get("/{doc_id}/content")
def download(case_id: uuid.UUID, doc_id: uuid.UUID, p: Principal = Depends(current_principal),
             db: DbSession = Depends(get_db)):
    """Authenticated proxy download. There are no public or long-lived object URLs."""
    d = _get(db, case_id, doc_id, p.user)
    service.log_access(db, d, p.user, "download")
    audit.record(db, "document.downloaded", actor=p.user, resource_type="document", resource_id=d.id, case_id=case_id)
    data = get_storage().get(d.storage_key)
    return Response(content=data, media_type=d.mime_type, headers={
        "content-disposition": f'attachment; filename="{d.display_name}"', "cache-control": "no-store",
        "x-content-type-options": "nosniff", "content-security-policy": "default-src 'none'; sandbox"})


@router.delete("/{doc_id}")
def delete_doc(case_id: uuid.UUID, doc_id: uuid.UUID, confirm: str = "", p: Principal = Depends(current_principal),
               db: DbSession = Depends(get_db)):
    d = _get(db, case_id, doc_id, p.user, manage=True)
    if confirm != "DELETE":
        raise bad_request("confirm=DELETE is required", code="confirmation_required")
    d.deleted_at = utcnow()
    get_storage().delete(d.storage_key)
    audit.record(db, "document.deleted", actor=p.user, resource_type="document", resource_id=d.id, case_id=case_id)
    from app.finance.service import invalidate_household

    if d.household_id:
        invalidate_household(db, d.household_id, "evidence_deleted")
    return {"status": "deleted"}


class GrantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: uuid.UUID
    days: int = Field(default=30, ge=1, le=365)


@router.get("/{doc_id}/grants")
def list_grants(case_id: uuid.UUID, doc_id: uuid.UUID, p: Principal = Depends(current_principal),
                db: DbSession = Depends(get_db)):
    d = _get(db, case_id, doc_id, p.user, manage=True)
    rows = db.execute(select(DocumentGrant).where(DocumentGrant.document_id == d.id,
                                                  DocumentGrant.revoked_at.is_(None))).scalars()
    return [{"id": g.id, "user_id": g.grantee_user_id, "expires_at": g.expires_at, "reason": g.reason} for g in rows]


@router.post("/{doc_id}/grants", status_code=201)
def grant(case_id: uuid.UUID, doc_id: uuid.UUID, body: GrantIn, p: Principal = Depends(current_principal),
          db: DbSession = Depends(get_db)):
    d = _get(db, case_id, doc_id, p.user, manage=True)
    if membership(db, case_id, body.user_id) is None:
        raise bad_request("you can only share with people on this case", code="not_a_member")
    g = db.execute(select(DocumentGrant).where(DocumentGrant.document_id == d.id,
                                               DocumentGrant.grantee_user_id == body.user_id)).scalar_one_or_none()
    if g is None:
        g = DocumentGrant(document_id=d.id, grantee_user_id=body.user_id, granted_by=p.user.id)
        db.add(g)
    g.revoked_at, g.expires_at = None, utcnow() + timedelta(days=body.days)
    audit.record(db, "document.shared", actor=p.user, resource_type="document", resource_id=d.id, case_id=case_id)
    return {"status": "shared", "expires_at": g.expires_at}


@router.delete("/{doc_id}/grants/{user_id}")
def revoke_grant(case_id: uuid.UUID, doc_id: uuid.UUID, user_id: uuid.UUID, p: Principal = Depends(current_principal),
                 db: DbSession = Depends(get_db)):
    d = _get(db, case_id, doc_id, p.user, manage=True)
    g = db.execute(select(DocumentGrant).where(DocumentGrant.document_id == d.id,
                                               DocumentGrant.grantee_user_id == user_id)).scalar_one_or_none()
    if g:
        g.revoked_at = utcnow()
    audit.record(db, "document.unshared", actor=p.user, resource_type="document", resource_id=d.id, case_id=case_id)
    return {"status": "revoked"}


class FieldConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: dict[str, str] = Field(max_length=12)
    member_id: uuid.UUID | None = None


TAX_FIELDS = {"tax_year", "filing_status", "total_income", "adjusted_gross_income", "wages", "employer"}


@router.post("/{doc_id}/confirm-extraction")
def confirm_extraction(case_id: uuid.UUID, doc_id: uuid.UUID, body: FieldConfirmIn,
                       p: Principal = Depends(current_principal), db: DbSession = Depends(get_db)):
    """User confirms or corrects extracted fields. Creates/updates the linked tax record with provenance."""
    from app.finance.models import HouseholdMember, TaxRecord
    from app.finance.service import invalidate_household

    d = _get(db, case_id, doc_id, p.user, manage=True)
    if not d.household_id:
        raise bad_request("only household tax evidence can be confirmed into tax records")
    unknown = set(body.fields) - TAX_FIELDS
    if unknown:
        raise bad_request(f"unknown fields {sorted(unknown)}")
    existing = {f.field: f for f in db.execute(select(ExtractionField).where(ExtractionField.document_id == d.id)).scalars()}
    clean: dict[str, str] = {}
    # Confirming accepts the extracted values the user did not change, plus any corrections they made.
    merged = {k: (f.value_text if f.value_decimal is None else str(f.value_decimal))
              for k, f in existing.items() if k in TAX_FIELDS and (f.value_text or f.value_decimal is not None)}
    merged.update(body.fields)
    for k, v in merged.items():
        v = v.strip()[:200]
        if k in ("total_income", "adjusted_gross_income", "wages"):
            try:
                dv = Decimal(v.replace(",", "").replace("$", ""))
            except Exception as e:  # noqa: BLE001
                raise bad_request(f"{k} must be a number") from e
            if dv < 0:
                raise bad_request(f"{k} cannot be negative")
            v = str(dv.quantize(Decimal("0.01")))
        if k == "tax_year" and not (v.isdigit() and 1990 <= int(v) <= 2100):
            raise bad_request("tax_year must be a 4-digit year")
        clean[k] = v
        f = existing.get(k)
        prev = None if f is None else (f.value_text if f.value_decimal is None else str(f.value_decimal))
        if f is None:
            f = ExtractionField(document_id=d.id, field=k, method="manual", parser_version="manual")
            db.add(f)
        if prev is not None and prev != v:
            f.corrected_from = prev
            f.method = "manual"
        if k in ("total_income", "adjusted_gross_income", "wages"):
            f.value_decimal, f.value_text = Decimal(v), None
        else:
            f.value_text, f.value_decimal = v, None
        f.confirmed_by, f.confirmed_at = p.user.id, utcnow()
    if not clean.get("tax_year"):
        raise bad_request("tax_year is required")
    if body.member_id:
        mem = db.get(HouseholdMember, body.member_id)
        if mem is None or mem.household_id != d.household_id:
            raise not_found("member")
    source = {"tax_transcript": "transcript", "tax_return": "return", "w2": "w2", "1099": "1099"}.get(d.category,
                                                                                                         "user_entered")
    rec = db.execute(select(TaxRecord).where(TaxRecord.document_id == d.id)).scalar_one_or_none()
    if rec is None:
        rec = TaxRecord(household_id=d.household_id, document_id=d.id, tax_year=int(clean["tax_year"]), source=source)
        db.add(rec)
    rec.tax_year, rec.member_id, rec.confirmed = int(clean["tax_year"]), body.member_id, True
    if "filing_status" in clean:
        rec.filing_status = clean["filing_status"]
    if "total_income" in clean:
        rec.total_income = Decimal(clean["total_income"])
    if "wages" in clean:
        rec.wages = Decimal(clean["wages"])
    if "employer" in clean:
        rec.employer = clean["employer"]
    d.status = "extracted"
    audit.record(db, "document.extraction_confirmed", actor=p.user, resource_type="document", resource_id=d.id,
                 case_id=case_id, meta={"fields": sorted(clean)})
    invalidate_household(db, d.household_id, "tax_evidence_changed")
    return {"tax_record_id": rec.id, "status": "confirmed"}


class MetadataIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name_on_document: str | None = Field(default=None, max_length=160)
    date_of_birth_on_document: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    issued_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    expires_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    issuing_authority: str | None = Field(default=None, max_length=120)


@router.patch("/{doc_id}/metadata")
def set_metadata(case_id: uuid.UUID, doc_id: uuid.UUID, body: MetadataIn, p: Principal = Depends(current_principal),
                 db: DbSession = Depends(get_db)):
    d = _get(db, case_id, doc_id, p.user, manage=True)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    return doc_out(d, manage=True)
