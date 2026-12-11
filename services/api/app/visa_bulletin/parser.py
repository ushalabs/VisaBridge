"""M07 — Visa Bulletin parsing and date semantics (pure functions).

Supports two inputs:
  * the bulletin's HTML (as saved by an administrator from travel.state.gov) — family-sponsored tables
  * a structured JSON transcription (for manual entry from the official PDF)
Official semantics: a category/country cell is "C" (current — all priority dates qualify), "U" (unauthorized —
no numbers available), or a cut-off date; a priority date is current only if it is EARLIER than the cut-off date.
"""
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from html.parser import HTMLParser

PARSER_VERSION = "vb-1.0"
CATEGORIES = ("F1", "F2A", "F2B", "F3", "F4")
AREAS = ("ALL", "CN", "IN", "MX", "PH")
CHARTS = ("final_action", "dates_for_filing")
AREA_HEADERS = {"ALL": r"all\s*charge", "CN": r"china", "IN": r"india", "MX": r"mexico", "PH": r"philippines"}
COUNTRY_TO_AREA = {"CN": "CN", "IN": "IN", "MX": "MX", "PH": "PH"}  # chargeability country → bulletin column


class ParseError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass(frozen=True)
class Cell:
    kind: str  # date | current | unavailable
    cutoff: date | None = None

    def as_dict(self):
        return {"kind": self.kind, "cutoff": self.cutoff.isoformat() if self.cutoff else None}


@dataclass
class Bulletin:
    month: date  # first day of bulletin month
    charts: dict[str, dict[str, dict[str, Cell]]] = field(default_factory=dict)  # chart → category → area → cell


def parse_cell(raw: str) -> Cell:
    v = re.sub(r"\s+", "", raw or "").upper()
    if v == "C":
        return Cell("current")
    if v == "U":
        return Cell("unavailable")
    try:
        return Cell("date", datetime.strptime(v, "%d%b%y").date())
    except ValueError:
        raise ValueError(f"unrecognised cell value {raw!r}") from None


def area_for_country(chargeability: str | None) -> str:
    return COUNTRY_TO_AREA.get((chargeability or "").upper(), "ALL")


def is_current(cell: Cell, priority_date: date) -> bool | None:
    """True/False under official semantics; None when no visa numbers are authorized (U)."""
    if cell.kind == "current":
        return True
    if cell.kind == "unavailable":
        return None
    return priority_date < cell.cutoff


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self.text_before: list[str] = []
        self._buf: list[str] = []
        self._row = None
        self._cell = None
        self._depth = 0
        self._preceding: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._depth += 1
            if self._depth == 1:
                self.tables.append([])
                self.text_before.append(" ".join(self._preceding[-40:]))
        elif tag == "tr" and self._depth:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag == "table" and self._depth:
            self._depth -= 1
            self._preceding = []
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._depth:
            if any(c for c in self._row):
                self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)
        elif not self._depth:
            t = data.strip()
            if t:
                self._preceding.extend(t.split())


def _month_from_text(text: str) -> date | None:
    m = re.search(r"VISA BULLETIN FOR ([A-Z]+) (\d{4})", text.upper())
    if not m:
        return None
    try:
        return datetime.strptime(f"1 {m.group(1)} {m.group(2)}", "%d %B %Y").date()
    except ValueError:
        return None


def parse_html(html: str, month: date | None = None) -> Bulletin:
    errors: list[str] = []
    month = month or _month_from_text(re.sub(r"<[^>]+>", " ", html))
    if month is None:
        raise ParseError(["bulletin month not found; supply it explicitly"])
    p = _Tables()
    p.feed(html)
    b = Bulletin(month=month)
    for table, before in zip(p.tables, p.text_before, strict=True):
        if not table or not re.search(r"family", " ".join(table[0]), re.I):
            continue
        ctx = before.upper()
        if "FINAL ACTION" in ctx:
            chart = "final_action"
        elif "DATES FOR FILING" in ctx:
            chart = "dates_for_filing"
        else:
            continue
        if chart in b.charts:
            continue
        header = table[0]
        cols: dict[str, int] = {}
        for area, rx in AREA_HEADERS.items():
            idx = next((i for i, h in enumerate(header) if re.search(rx, h, re.I)), None)
            if idx is None:
                errors.append(f"{chart}: missing column {area}")
            else:
                cols[area] = idx
        rows: dict[str, dict[str, Cell]] = {}
        for r in table[1:]:
            cat = (r[0] if r else "").replace(" ", "").upper()
            if cat not in CATEGORIES:
                continue
            if cat in rows:
                errors.append(f"{chart}: duplicate row {cat}")
                continue
            rows[cat] = {}
            for area, i in cols.items():
                try:
                    rows[cat][area] = parse_cell(r[i] if i < len(r) else "")
                except ValueError as e:
                    errors.append(f"{chart} {cat} {area}: {e}")
        b.charts[chart] = rows
    errors += validate(b)
    if errors:
        raise ParseError(errors)
    return b


def parse_json(doc: dict) -> Bulletin:
    errors = []
    try:
        month = date.fromisoformat(doc["month"] + "-01" if len(doc["month"]) == 7 else doc["month"])
    except (KeyError, ValueError):
        raise ParseError(["month must be YYYY-MM"]) from None
    b = Bulletin(month=month.replace(day=1))
    for chart in CHARTS:
        b.charts[chart] = {}
        for cat, areas in (doc.get(chart) or {}).items():
            b.charts[chart][cat.upper()] = {}
            for area, raw in areas.items():
                try:
                    b.charts[chart][cat.upper()][area.upper()] = parse_cell(raw)
                except ValueError as e:
                    errors.append(f"{chart} {cat} {area}: {e}")
    errors += validate(b)
    if errors:
        raise ParseError(errors)
    return b


def validate(b: Bulletin) -> list[str]:
    errs = []
    for chart in CHARTS:
        if chart not in b.charts:
            errs.append(f"missing chart {chart}")
            continue
        for cat in CATEGORIES:
            row = b.charts[chart].get(cat)
            if row is None:
                errs.append(f"{chart}: missing category {cat}")
                continue
            for area in AREAS:
                if area not in row:
                    errs.append(f"{chart}: {cat} missing {area}")
                    continue
                c = row[area]
                if c.kind == "date" and not (date(1970, 1, 1) <= c.cutoff <= b.month):
                    errs.append(f"{chart}: {cat} {area} cut-off {c.cutoff} outside plausible range")
    return errs


def fingerprint(b: Bulletin) -> str:
    data = {ch: {cat: {a: c.as_dict() for a, c in row.items()} for cat, row in rows.items()}
            for ch, rows in sorted(b.charts.items())}
    return hashlib.sha256(json.dumps({"month": b.month.isoformat(), "charts": data}, sort_keys=True).encode()).hexdigest()
