import hashlib
import json
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.visa_bulletin import parser as P
from app.visa_bulletin.models import VisaBulletin, VisaBulletinEntry

FRESHNESS_DAYS = 45


def import_bulletin(db: Session, *, raw: bytes, kind: str, provenance: str, actor_id=None, source_url: str | None = None,
                    month: date | None = None) -> tuple[VisaBulletin, str]:
    """Validate and import. Returns (row, outcome) where outcome ∈ imported|duplicate|quarantined.

    A malformed snapshot is stored as `quarantined` with its errors and never replaces known-good data.
    """
    src_hash = hashlib.sha256(raw).hexdigest()
    try:
        b = P.parse_html(raw.decode("utf-8", "replace"), month) if kind == "html" else P.parse_json(json.loads(raw))
    except (P.ParseError, json.JSONDecodeError, UnicodeDecodeError) as e:
        errs = e.errors if isinstance(e, P.ParseError) else [str(e)]
        row = VisaBulletin(month=month, status="quarantined", provenance=provenance, source_url=source_url,
                           source_hash=src_hash, parser_version=P.PARSER_VERSION, errors=errs, imported_by=actor_id)
        db.add(row)
        db.flush()
        return row, "quarantined"
    fp = P.fingerprint(b)
    active = db.execute(select(VisaBulletin).where(VisaBulletin.month == b.month, VisaBulletin.status == "active")
                        ).scalar_one_or_none()
    if active and active.content_fingerprint == fp:
        return active, "duplicate"
    if active:
        active.status = "superseded"
    row = VisaBulletin(month=b.month, status="active", provenance=provenance, source_url=source_url, source_hash=src_hash,
                       content_fingerprint=fp, parser_version=P.PARSER_VERSION, imported_by=actor_id)
    db.add(row)
    db.flush()
    for chart, rows in b.charts.items():
        for cat, areas in rows.items():
            for area, cell in areas.items():
                db.add(VisaBulletinEntry(bulletin_id=row.id, chart=chart, category=cat, area=area, value_kind=cell.kind,
                                         cutoff_date=cell.cutoff))
    db.flush()
    _after_import(db, row)
    return row, "imported"


def _after_import(db: Session, row: VisaBulletin) -> None:
    try:
        from app.notifications.service import on_bulletin_imported
    except ModuleNotFoundError:
        return
    on_bulletin_imported(db, row)


def _cell(e: VisaBulletinEntry) -> P.Cell:
    return P.Cell(e.value_kind, e.cutoff_date)


def active_bulletins(db: Session, category: str, area: str, chart: str) -> list[tuple[VisaBulletin, P.Cell]]:
    rows = db.execute(select(VisaBulletin, VisaBulletinEntry).join(VisaBulletinEntry,
                      VisaBulletinEntry.bulletin_id == VisaBulletin.id).where(
        VisaBulletin.status == "active", VisaBulletinEntry.category == category, VisaBulletinEntry.area == area,
        VisaBulletinEntry.chart == chart).order_by(VisaBulletin.month)).all()
    return [(b, _cell(e)) for b, e in rows]


def freshness(month: date | None, provenance: str | None) -> dict:
    if month is None:
        return {"state": "unavailable", "note": "No bulletin has been imported."}
    age = (utcnow().date() - month).days
    stale = age > FRESHNESS_DAYS
    return {"state": "stale" if stale else "current", "bulletin_age_days": age, "threshold_days": FRESHNESS_DAYS,
            "provenance": provenance,
            "note": "Synthetic demo data — not an official bulletin." if provenance == "synthetic" else
            ("Older than the freshness threshold; a newer bulletin may exist." if stale else None)}


def history(db: Session, category: str, area: str, chart: str) -> list[dict]:
    out, prev = [], None
    for b, c in active_bulletins(db, category, area, chart):
        movement, days = None, None
        if prev is not None:
            if prev.kind == "date" and c.kind == "date":
                days = (c.cutoff - prev.cutoff).days
                movement = "advanced" if days > 0 else "retrogressed" if days < 0 else "unchanged"
            elif prev.kind != c.kind:
                movement = {"current": "became_current", "unavailable": "became_unavailable"}.get(c.kind, "changed")
                if prev.kind == "current" and c.kind == "date":
                    movement = "retrogressed"
        out.append({"month": b.month.isoformat(), "kind": c.kind, "cutoff": c.cutoff.isoformat() if c.cutoff else None,
                    "movement": movement, "days_moved": days, "provenance": b.provenance, "bulletin_id": str(b.id)})
        prev = c
    return out


def availability_for(db: Session, category: str, chargeability: str | None, priority_date: date | None) -> dict:
    area = P.area_for_country(chargeability)
    result = {"category": category, "area": area, "charts": {}, "priority_date": priority_date.isoformat() if priority_date else None}
    if category not in P.CATEGORIES:
        result["supported"] = False
        result["note"] = "Immediate-relative categories are not subject to the preference Visa Bulletin cut-offs."
        return result
    result["supported"] = True
    for chart in P.CHARTS:
        rows = active_bulletins(db, category, area, chart)
        if not rows:
            result["charts"][chart] = {"state": "unavailable", "freshness": freshness(None, None)}
            continue
        b, c = rows[-1]
        cur = P.is_current(c, priority_date) if priority_date else None
        entry = {"bulletin_month": b.month.isoformat(), "cell": c.as_dict(), "freshness": freshness(b.month, b.provenance),
                 "source_url": b.source_url}
        if priority_date is None:
            entry["state"] = "requires_input"
        elif c.kind == "unavailable":
            entry["state"] = "no_numbers_available"
        else:
            entry["state"] = "current" if cur else "not_current"
            if c.kind == "date" and not cur:
                entry["days_behind_cutoff"] = (priority_date - c.cutoff).days + 1
        result["charts"][chart] = entry
    if priority_date:
        result["first_current_final_action"] = first_current_month(db, category, area, priority_date)
        hist = history(db, category, area, "final_action")
        result["retrogression_seen"] = any(h["movement"] == "retrogressed" for h in hist)
    result["note"] = ("For consular processing, interview scheduling generally follows the Final Action Dates chart. "
                      "A current date does not mean a visa will be issued.")
    return result


def first_current_month(db: Session, category: str, area: str, priority_date: date) -> str | None:
    for b, c in active_bulletins(db, category, area, "final_action"):
        if P.is_current(c, priority_date):
            return b.month.isoformat()
    return None


# ---------- synthetic fixtures (explicitly labelled) ----------

def synthetic_bulletin_html(month: date, f4_all: str, f4_dff: str) -> str:
    def table(title, f4):
        rows = "".join(f"<tr><td>{c}</td><td>{v}</td><td>{v}</td><td>{v}</td><td>01APR01</td><td>01JAN13</td></tr>"
                       for c, v in [("F1", "08NOV16"), ("F2A", "01FEB24"), ("F2B", "22SEP16"), ("F3", "08JUL12")])
        rows += f"<tr><td>F4</td><td>{f4}</td><td>{f4}</td><td>15FEB07</td><td>22APR01</td><td>15MAY09</td></tr>"
        return (f"<p>{title}</p><table><tr><td>Family-Sponsored</td><td>All Chargeability Areas Except Those Listed</td>"
                f"<td>CHINA-mainland born</td><td>INDIA</td><td>MEXICO</td><td>PHILIPPINES</td></tr>{rows}</table>")
    m = month.strftime("%B %Y").upper()
    return (f"<html><body><h1>SYNTHETIC TEST FIXTURE — VISA BULLETIN FOR {m}</h1>"
            "<p>Not an official bulletin. Layout modelled on the published family-sponsored tables.</p>"
            + table("A. FINAL ACTION DATES FOR FAMILY-SPONSORED PREFERENCE CASES", f4_all)
            + table("B. DATES FOR FILING FAMILY-SPONSORED VISA APPLICATIONS", f4_dff) + "</body></html>")


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def seed_synthetic(db: Session, months: int = 12, end: date | None = None) -> int:
    end = (end or utcnow().date()).replace(day=1)
    fad = date(2007, 10, 22)
    n = 0
    for i in range(months, -1, -1):
        mo = add_months(end, -i)
        fad = fad + timedelta(days=30 * (1 if i % 3 else 2))
        dff = fad + timedelta(days=365)
        html = synthetic_bulletin_html(mo, fad.strftime("%d%b%y").upper(), dff.strftime("%d%b%y").upper())
        _, outcome = import_bulletin(db, raw=html.encode(), kind="html", provenance="synthetic",
                                     source_url="synthetic://fixture")
        n += outcome == "imported"
    return n
