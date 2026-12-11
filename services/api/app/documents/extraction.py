"""M05 — deterministic extraction from text-layer PDFs (IRS transcripts, returns, W-2s).

Runs inside the worker. The PDF parse happens in a child process with a hard timeout so a malicious or
pathological file cannot stall the worker. OCR is an optional capability that is disabled by default;
image uploads and scanned PDFs without a text layer become `needs_manual_entry`.
"""
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.jobs.queue import handler

PARSER_VERSION = "pdftext-1.0"
TIMEOUT_S = 20
TAX_CATEGORIES = {"tax_transcript", "tax_return", "w2", "1099"}
AMOUNT = r"\$?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?|[0-9]+(?:\.[0-9]{2})?)"


@dataclass
class Found:
    field: str
    value_text: str | None
    value_decimal: Decimal | None
    confidence: Decimal
    page: int
    snippet: str


def _amount(s: str) -> Decimal | None:
    try:
        return Decimal(s.replace(",", "").replace("$", "").strip())
    except InvalidOperation:
        return None


PATTERNS = [
    # (field, regex, confidence, is_amount)
    ("tax_year", r"Tax Period Ending:?\s*(?:Dec\.?|December)\s*31,?\s*(\d{4})", "0.95", False),
    ("tax_year", r"Form W-2 Wage and Tax Statement\s*(\d{4})", "0.90", False),
    ("tax_year", r"\b(?:Tax Year|TAX YEAR)[:\s]+(\d{4})", "0.80", False),
    ("filing_status", r"FILING STATUS:?\s*([A-Za-z ]{6,40}?)\s*(?:\n|$)", "0.90", False),
    ("total_income", r"TOTAL INCOME:?\s*" + AMOUNT, "0.95", True),
    ("adjusted_gross_income", r"ADJUSTED GROSS INCOME:?\s*" + AMOUNT, "0.90", True),
    ("wages", r"(?:WAGES, SALARIES, TIPS, ETC|Wages, tips, other compensation):?\s*" + AMOUNT, "0.85", True),
    ("employer", r"Employer(?:'s)? name:?\s*([^\n]{2,80})", "0.80", False),
]


def parse_pages(pages: list[str]) -> list[Found]:
    out: dict[str, Found] = {}
    for pno, text in enumerate(pages, start=1):
        for field, rx, conf, is_amt in PATTERNS:
            if field in out:
                continue
            m = re.search(rx, text, re.IGNORECASE | re.MULTILINE)
            if not m:
                continue
            raw = m.group(1).strip()
            val = _amount(raw) if is_amt else None
            if is_amt and val is None:
                continue
            if field == "tax_year" and not (1990 <= int(raw) <= 2100):
                continue
            out[field] = Found(field, raw if not is_amt else None, val, Decimal(conf), pno, m.group(0)[:120])
    return list(out.values())


def extract_text_isolated(path: str) -> list[str]:
    """Extract page text in a subprocess with a timeout (bounded resource use)."""
    code = ("import sys,json;from pypdf import PdfReader;r=PdfReader(sys.argv[1],strict=False);"
            "print(json.dumps([(p.extract_text() or '')[:20000] for p in r.pages[:30]]))")
    proc = subprocess.run([sys.executable, "-I", "-c", code, path], capture_output=True, timeout=TIMEOUT_S,  # noqa: S603
                          check=True, text=True)
    import json

    return json.loads(proc.stdout)


@handler("documents.extract")
def run_extraction(db: Session, payload: dict) -> None:
    from app.documents.models import Document, ExtractionField
    from app.documents.storage import get_storage

    doc = db.get(Document, uuid.UUID(payload["document_id"]))
    if doc is None or doc.deleted_at is not None:
        return
    if doc.category not in TAX_CATEGORIES:
        doc.status = "accepted"
        return
    if doc.mime_type != "application/pdf":
        doc.status, doc.status_reason = "needs_manual_entry", "image uploads need manual entry (OCR is disabled)"
        return
    try:
        pages = extract_text_isolated(str(get_storage().path_for(doc.storage_key)))
    except subprocess.TimeoutExpired:
        doc.status, doc.status_reason = "extraction_failed", "extraction timed out"
        return
    except subprocess.CalledProcessError:
        doc.status, doc.status_reason = "extraction_failed", "the PDF text could not be read"
        return
    if not any(p.strip() for p in pages):
        doc.status, doc.status_reason = "needs_manual_entry", "no text layer found (scanned image); enter values manually"
        return
    found = parse_pages(pages)
    db.execute(delete(ExtractionField).where(ExtractionField.document_id == doc.id,
                                             ExtractionField.confirmed_at.is_(None)))
    for f in found:
        db.add(ExtractionField(document_id=doc.id, field=f.field, value_text=f.value_text, value_decimal=f.value_decimal,
                               confidence=f.confidence, method="pdf_text", page=f.page, source_snippet=f.snippet,
                               parser_version=PARSER_VERSION))
    doc.status = "extracted" if found else "needs_manual_entry"
    doc.status_reason = None if found else "no recognised fields; enter values manually"
