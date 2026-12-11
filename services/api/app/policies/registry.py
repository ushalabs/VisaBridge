"""Load, validate and look up versioned policy datasets."""
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.policies.models import RuleVersion

REQUIRED = ["dataset", "version", "title", "source_url", "verified_on", "effective_from", "effective_to",
            "reviewer_status", "payload"]


def policy_dir() -> Path:
    env = os.environ.get("VB_POLICY_DIR")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:  # repo checkout: <root>/policies/us ; container: /app/policies/us
        cand = parent / "policies" / "us"
        if cand.is_dir():
            return cand
    raise FileNotFoundError("policies/us directory not found; set VB_POLICY_DIR")


class RuleUnavailable(Exception):
    """No published rule version applies. Calculations must stop rather than substitute another version."""

    def __init__(self, dataset: str, on: date):
        super().__init__(f"no published {dataset} rules effective on {on.isoformat()}")
        self.dataset, self.on = dataset, on


@dataclass(frozen=True)
class Rule:
    id: str
    dataset: str
    version: str
    source_url: str
    effective_from: date
    effective_to: date | None
    verified_on: date
    reviewer_status: str
    checksum: str
    payload: dict

    def ref(self) -> dict:
        return {"dataset": self.dataset, "version": self.version, "source_url": self.source_url,
                "effective_from": self.effective_from.isoformat(),
                "effective_to": self.effective_to.isoformat() if self.effective_to else None,
                "verified_on": self.verified_on.isoformat(), "reviewer_status": self.reviewer_status,
                "checksum": self.checksum}


def checksum(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_doc(doc: dict) -> list[str]:
    errs = [f"missing field {k}" for k in REQUIRED if k not in doc]
    if errs:
        return errs
    try:
        ef = date.fromisoformat(doc["effective_from"])
        if doc["effective_to"] and date.fromisoformat(doc["effective_to"]) <= ef:
            errs.append("effective_to must be after effective_from")
        date.fromisoformat(doc["verified_on"])
    except ValueError as e:
        errs.append(f"bad date: {e}")
    if not str(doc["source_url"]).startswith("https://"):
        errs.append("source_url must be https")
    if doc["dataset"] == "us.i864p":
        errs += _validate_i864p(doc["payload"])
    return errs


def _validate_i864p(p: dict) -> list[str]:
    from decimal import Decimal, InvalidOperation

    errs = []
    for geo in ("contiguous", "alaska", "hawaii"):
        t = p.get("tables", {}).get(geo)
        if not t:
            errs.append(f"missing table {geo}")
            continue
        for col in ("pct100", "pct125"):
            vals = []
            for k in ["2", "3", "4", "5", "6", "7", "8", "additional"]:
                try:
                    v = Decimal(t[col][k])
                except (KeyError, InvalidOperation):
                    errs.append(f"{geo}.{col}.{k} missing or not a number")
                    continue
                if v <= 0:
                    errs.append(f"{geo}.{col}.{k} must be positive")
                vals.append(v)
            if len(vals) == 8 and vals[:7] != sorted(vals[:7]):
                errs.append(f"{geo}.{col} thresholds must increase with household size")
    return errs


def load_files() -> list[dict]:
    docs = []
    for f in sorted(policy_dir().glob("*.json")):
        if f.name == "schema.json":
            continue
        docs.append(json.loads(f.read_text(encoding="utf-8")))
    return docs


def import_files(db: Session, *, publish: bool, actor_id=None) -> list[str]:
    """Import dataset files not yet in the DB. Existing (dataset, version) rows are never modified."""
    imported = []
    for doc in load_files():
        errs = validate_doc(doc)
        if errs:
            raise ValueError(f"{doc.get('dataset')} {doc.get('version')}: {errs}")
        exists = db.execute(select(RuleVersion).where(RuleVersion.dataset == doc["dataset"],
                                                      RuleVersion.version == doc["version"])).scalar_one_or_none()
        if exists:
            if exists.checksum != checksum(doc["payload"]):
                raise ValueError(f"{doc['dataset']} {doc['version']} changed on disk; create a new version instead")
            continue
        db.add(RuleVersion(
            dataset=doc["dataset"], version=doc["version"], title=doc["title"], source_url=doc["source_url"],
            verified_on=date.fromisoformat(doc["verified_on"]), effective_from=date.fromisoformat(doc["effective_from"]),
            effective_to=date.fromisoformat(doc["effective_to"]) if doc["effective_to"] else None,
            reviewer_status=doc["reviewer_status"], payload=doc["payload"], checksum=checksum(doc["payload"]),
            status="published" if publish else "draft", notes=doc.get("notes"), created_by=actor_id,
            published_at=utcnow() if publish else None))
        imported.append(f"{doc['dataset']}@{doc['version']}")
    db.flush()
    return imported


def get_rule(db: Session, dataset: str, on: date) -> Rule:
    row = db.execute(
        select(RuleVersion).where(RuleVersion.dataset == dataset, RuleVersion.status == "published",
                                  RuleVersion.effective_from <= on,
                                  or_(RuleVersion.effective_to.is_(None), RuleVersion.effective_to > on))
        .order_by(RuleVersion.effective_from.desc()).limit(1)).scalar_one_or_none()
    if row is None:
        raise RuleUnavailable(dataset, on)
    return Rule(id=str(row.id), dataset=row.dataset, version=row.version, source_url=row.source_url,
                effective_from=row.effective_from, effective_to=row.effective_to, verified_on=row.verified_on,
                reviewer_status=row.reviewer_status, checksum=row.checksum, payload=row.payload)
