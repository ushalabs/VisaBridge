"""M11 — DS-260 worksheet structure and validation (pure)."""
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

OFFICIAL = "https://travel.state.gov/content/travel/en/us-visas/immigrate/the-immigrant-visa-process/step-1-submit-a-petition/step-2-begin-nvc-processing/step-3-pay-fees/step-4-submit-a-visa-application-form.html"
SECTIONS = {
    "personal": "Personal details (names used, place of birth)",
    "addresses": "Addresses since age 16",
    "employment": "Work history",
    "education": "Education",
    "family": "Family (parents, spouse, children)",
    "travel": "Travel and prior US visits",
}
SECTION_YEARS_REQUIRED = {"addresses": 16}


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=160)
    start: date
    end: date | None = None  # None = current
    detail: str | None = Field(default=None, max_length=300)


class Person(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relationship: str = Field(pattern="^(father|mother|spouse|former_spouse|child)$")
    name: str = Field(min_length=1, max_length=160)
    date_of_birth: date | None = None
    living: bool | None = None


class Personal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    other_names: list[str] = Field(default_factory=list, max_length=10)
    city_of_birth: str | None = Field(default=None, max_length=80)
    country_of_birth: str | None = Field(default=None, pattern="^[A-Z]{2}$")


class Sections(BaseModel):
    model_config = ConfigDict(extra="forbid")
    personal: Personal | None = None
    addresses: list[Period] | None = Field(default=None, max_length=40)
    employment: list[Period] | None = Field(default=None, max_length=40)
    education: list[Period] | None = Field(default=None, max_length=20)
    family: list[Person] | None = Field(default=None, max_length=30)
    travel: list[Period] | None = Field(default=None, max_length=40)


def check(s: Sections, dob: date | None, today: date) -> list[dict]:
    issues: list[dict] = []
    for name in ("addresses", "employment", "education", "travel"):
        items = getattr(s, name) or []
        for i, p in enumerate(items):
            if p.start > today:
                issues.append({"section": name, "item": i, "code": "future_start", "text": f"{p.label}: start date is in the future."})
            if p.end and p.end < p.start:
                issues.append({"section": name, "item": i, "code": "end_before_start", "text": f"{p.label}: ends before it starts."})
            if dob and p.start < dob:
                issues.append({"section": name, "item": i, "code": "before_birth", "text": f"{p.label}: starts before date of birth."})
        if name in ("addresses", "employment"):
            ordered = sorted(items, key=lambda p: p.start)
            for a, b in zip(ordered, ordered[1:], strict=False):
                a_end = a.end or today
                if name == "addresses" and b.start < a_end:
                    issues.append({"section": name, "code": "overlap",
                                   "text": f"Addresses overlap: {a.label} and {b.label}. Check the dates (overlaps can be valid)."})
                if name == "addresses" and (b.start - a_end).days > 31:
                    issues.append({"section": name, "code": "gap", "text": f"Gap of {(b.start - a_end).days} days between {a.label} and {b.label}."})
    if s.addresses is not None and dob:
        try:
            age16 = dob.replace(year=dob.year + 16)
        except ValueError:
            age16 = date(dob.year + 16, 3, 1)
        earliest = min((p.start for p in s.addresses), default=None)
        if earliest is None or earliest > age16:
            issues.append({"section": "addresses", "code": "history_incomplete",
                           "text": "Address history should go back to age 16."})
        current = [p for p in s.addresses if p.end is None]
        if len(current) != 1:
            issues.append({"section": "addresses", "code": "current_address",
                           "text": "Mark exactly one current address (no end date)."})
    if s.family is not None:
        if not any(p.relationship == "father" for p in s.family) or not any(p.relationship == "mother" for p in s.family):
            issues.append({"section": "family", "code": "parents_missing", "text": "Add both parents (enter what is known)."})
    return issues


def completion(s: Sections, confirmed: dict) -> dict:
    out = {}
    for key, label in SECTIONS.items():
        val = getattr(s, key)
        filled = val is not None and (len(val) > 0 if isinstance(val, list) else True)
        out[key] = {"label": label, "state": "confirmed" if key in confirmed and filled else "draft" if filled else "empty"}
    done = sum(1 for v in out.values() if v["state"] == "confirmed")
    return {"sections": out, "confirmed_count": done, "total": len(SECTIONS)}
