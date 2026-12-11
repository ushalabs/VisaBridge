"""Upload validation: magic bytes, size, page count, encryption, filename sanitising."""
import io
import re
import unicodedata
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAGIC = {b"%PDF-": "application/pdf", b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


@dataclass
class Checked:
    ok: bool
    mime: str | None = None
    pages: int | None = None
    reason: str | None = None


def sanitize_filename(name: str) -> str:
    name = unicodedata.normalize("NFKC", name or "document")
    name = name.replace("\\", "/").split("/")[-1]  # drop any path component
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(" .") or "document"
    return name[:120]


def check(data: bytes, *, max_bytes: int, max_pages: int) -> Checked:
    if not data:
        return Checked(False, reason="file is empty")
    if len(data) > max_bytes:
        return Checked(False, reason=f"file is larger than {max_bytes // (1024 * 1024)} MB")
    mime = next((m for sig, m in MAGIC.items() if data.startswith(sig)), None)
    if mime is None:
        return Checked(False, reason="unsupported file type (PDF, PNG or JPEG only)")
    if mime != "application/pdf":
        return Checked(True, mime=mime, pages=1)
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            return Checked(False, mime=mime, reason="password-protected PDFs are not accepted")
        pages = len(reader.pages)
    except (PdfReadError, ValueError, KeyError, TypeError, RecursionError) as e:
        return Checked(False, mime=mime, reason=f"PDF could not be read ({type(e).__name__})")
    if pages == 0:
        return Checked(False, mime=mime, reason="PDF has no pages")
    if pages > max_pages:
        return Checked(False, mime=mime, pages=pages, reason=f"PDF has more than {max_pages} pages")
    return Checked(True, mime=mime, pages=pages)
