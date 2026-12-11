"""Generate small, valid, clearly-labelled SYNTHETIC PDFs (no real identities) for tests and demos."""


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(lines_per_page: list[list[str]]) -> bytes:
    objs: list[bytes] = []
    n_pages = len(lines_per_page)
    font_id = 3 + 2 * n_pages
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n_pages))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    for i, lines in enumerate(lines_per_page):
        content = "BT /F1 11 Tf 50 760 Td 14 TL " + " ".join(f"({_esc(ln)}) Tj T*" for ln in lines) + " ET"
        cb = content.encode("latin-1")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_id} 0 R >> >> "
                    f"/Contents {4 + 2 * i} 0 R >>".encode())
        objs.append(b"<< /Length " + str(len(cb)).encode() + b" >>\nstream\n" + cb + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def tax_transcript(year: int, total_income: str, filing_status: str = "Married Filing Joint",
                   agi: str | None = None) -> bytes:
    return make_pdf([[
        "SYNTHETIC TEST DOCUMENT - NOT ISSUED BY THE IRS",
        "Form 1040 Tax Return Transcript",
        f"Tax Period Ending: Dec. 31, {year}",
        "Taxpayer: SYNTHETIC SPONSOR (fictional)",
        f"FILING STATUS: {filing_status}",
        "INCOME",
        f"WAGES, SALARIES, TIPS, ETC: ${total_income}",
        f"TOTAL INCOME: ${total_income}",
        f"ADJUSTED GROSS INCOME: ${agi or total_income}",
    ]])


def w2(year: int, wages: str, employer: str = "Example Synthetic Employer LLC") -> bytes:
    return make_pdf([[
        "SYNTHETIC TEST DOCUMENT",
        f"Form W-2 Wage and Tax Statement {year}",
        f"Employer name: {employer}",
        f"1 Wages, tips, other compensation: {wages}",
    ]])
