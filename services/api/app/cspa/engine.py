"""M10 - CSPA age worksheet (pure, exact calendar-date arithmetic).

CSPA age = age on the visa-availability date minus the petition pending time.
Equivalently the derivative is "under 21" for CSPA purposes iff
    (availability_date - pending_days) < 21st birthday.
This module produces an informational worksheet; it never decides eligibility or removes anyone.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class CspaInput:
    date_of_birth: date | None
    petition_filed: date | None
    petition_approved: date | None
    visa_available: date | None  # later of approval and first FAD-current bulletin month
    visa_available_source: str | None = None  # bulletin | user_entered
    sought_to_acquire_on: date | None = None
    marital_status: str | None = None
    retrogression_after_availability: bool = False
    multiple_petitions: bool = False
    process: str = "consular"
    evaluation_date: date | None = None


@dataclass
class CspaResult:
    status: str  # under_21_estimate | 21_or_over_estimate | insufficient_information | requires_review | unsupported
    direction: str | None = None  # under_21 | 21_or_over - the arithmetic result, even when review is required
    pending_days: int | None = None
    age_at_availability: dict | None = None
    cspa_age: dict | None = None
    biological_age_today: dict | None = None
    twenty_first_birthday: date | None = None
    sought_to_acquire_deadline: date | None = None
    sought_to_acquire_state: str | None = None  # met | open | missed
    days_until_deadline: int | None = None
    steps: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    def to_dict(self):
        d = self.__dict__.copy()
        for k in ("twenty_first_birthday", "sought_to_acquire_deadline"):
            d[k] = d[k].isoformat() if d[k] else None
        return d


def add_years(d: date, years: int) -> tuple[date, bool]:
    """Anniversary; a 29 Feb birthday falls on 1 Mar in non-leap years (flagged for review)."""
    try:
        return d.replace(year=d.year + years), False
    except ValueError:
        return date(d.year + years, 3, 1), True


def _add_months_clipped(d: date, n: int) -> date:
    import calendar

    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def ymd(start: date, end: date) -> dict:
    """Exact years/months/days from start to end: whole calendar months (day clipped to month end), then days."""
    neg = end < start
    a, b = (end, start) if neg else (start, end)
    months = (b.year - a.year) * 12 + (b.month - a.month)
    while months > 0 and _add_months_clipped(a, months) > b:
        months -= 1
    days = (b - _add_months_clipped(a, months)).days
    return {"years": months // 12, "months": months % 12, "days": days, "negative": neg}


def evaluate(i: CspaInput, window_days: int = 365) -> CspaResult:
    today = i.evaluation_date or date.today()
    r = CspaResult(status="insufficient_information")
    if i.process != "consular":
        r.status = "unsupported"
        r.steps.append("Only consular processing is supported; adjustment of status uses separate rules.")
        return r
    for name in ("date_of_birth", "petition_filed", "petition_approved"):
        if getattr(i, name) is None:
            r.missing.append(name)
    if i.date_of_birth and i.date_of_birth > today:
        r.flags.append("dob_in_future")
    if i.petition_filed and i.petition_approved and i.petition_approved < i.petition_filed:
        r.flags.append("approval_before_filing")
        r.steps.append("The approval date is before the filing date; check both dates.")
    if i.date_of_birth:
        r.twenty_first_birthday, leap = add_years(i.date_of_birth, 21)
        if leap:
            r.flags.append("leap_day_birthday")
            r.steps.append("Born on 29 February: the 21st birthday is treated as 1 March here. Confirm with a professional.")
        r.biological_age_today = ymd(i.date_of_birth, today)
    if i.marital_status and i.marital_status not in ("single", "divorced", "widowed", "annulled"):
        r.flags.append("married")
        r.steps.append("A derivative child generally must be unmarried. Marital status needs review; nothing is decided here.")
    if i.multiple_petitions:
        r.flags.append("multiple_petitions_or_conversion")
    if r.missing or "approval_before_filing" in r.flags or "dob_in_future" in r.flags:
        r.status = "insufficient_information" if r.missing else "requires_review"
        return r
    r.pending_days = (i.petition_approved - i.petition_filed).days
    r.steps.append(f"Petition pending time = approval {i.petition_approved} minus filing {i.petition_filed} = {r.pending_days} days.")
    if i.visa_available is None:
        r.missing.append("visa_available")
        r.steps.append("No visa-availability date yet (the priority date has not been current under the Final Action "
                       "Dates chart since approval). No definitive CSPA age can be calculated.")
        r.status = "insufficient_information"
        return r
    if i.visa_available < i.petition_approved:
        r.flags.append("availability_before_approval")
        r.steps.append("Visa availability is the later of approval and the bulletin date; check the availability date.")
        r.status = "requires_review"
        return r
    r.age_at_availability = ymd(i.date_of_birth, i.visa_available)
    adjusted = i.visa_available - timedelta(days=r.pending_days)
    r.cspa_age = ymd(i.date_of_birth, adjusted)
    a, c = r.age_at_availability, r.cspa_age
    r.steps.append(f"Age on visa availability ({i.visa_available}, source: {i.visa_available_source or 'unspecified'}) = "
                   f"{a['years']}y {a['months']}m {a['days']}d.")
    r.steps.append(f"CSPA age = that age minus {r.pending_days} days = {c['years']}y {c['months']}m {c['days']}d "
                   f"(age on {adjusted}).")
    under = adjusted < r.twenty_first_birthday
    r.direction = "under_21" if under else "21_or_over"
    r.status = "under_21_estimate" if under else "21_or_over_estimate"
    r.sought_to_acquire_deadline = (add_years(i.visa_available, 1)[0] if window_days == 365
                                    else i.visa_available + timedelta(days=window_days))
    if i.sought_to_acquire_on:
        r.sought_to_acquire_state = "met" if i.sought_to_acquire_on <= r.sought_to_acquire_deadline else "missed"
    else:
        r.sought_to_acquire_state = "missed" if today > r.sought_to_acquire_deadline else "open"
        r.days_until_deadline = (r.sought_to_acquire_deadline - today).days
    if r.sought_to_acquire_state == "missed":
        r.flags.append("sought_to_acquire_missed")
        r.steps.append("The one-year 'sought to acquire' window appears to have passed. Only an extraordinary-"
                       "circumstances exception may apply; professional review is needed.")
    elif r.sought_to_acquire_state == "open":
        r.steps.append(f"Seek to acquire (for example submit DS-260 Part 1 or pay the IV fee) by {r.sought_to_acquire_deadline}.")
    if i.retrogression_after_availability:
        r.flags.append("retrogression_after_availability")
        r.steps.append("The category retrogressed after becoming available; age-locking questions need professional review.")
    if r.flags:
        r.status = "requires_review"
    return r
