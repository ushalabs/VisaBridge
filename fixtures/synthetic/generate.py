"""Generate synthetic (fictional) evidence files used by E2E tests and demos.

    services/api/.venv/Scripts/python fixtures/synthetic/generate.py
Every file is labelled SYNTHETIC and contains no real identity or tax data.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "services" / "api"))

from app.documents.synthetic import make_pdf, tax_transcript, w2  # noqa: E402

FILES = {
    "irs_transcript_2025_joint_85000.pdf": tax_transcript(2025, "85,000.00"),
    "irs_transcript_2024_joint_79500.pdf": tax_transcript(2024, "79,500.00"),
    "w2_2025_40000.pdf": w2(2025, "40000.00"),
    "passport_synthetic.pdf": make_pdf([["SYNTHETIC TEST DOCUMENT", "Passport (fictional)", "Name: AYESHA EXAMPLE",
                                         "Date of birth: 1979-04-12", "Expiry: 2029-01-01"]]),
    "corrupt.pdf": b"%PDF-1.4\nthis is not a valid pdf body",
}

if __name__ == "__main__":
    for name, data in FILES.items():
        (HERE / name).write_bytes(data)
        print("wrote", name, len(data), "bytes")
