"""Durable PostgreSQL job queue: enqueue, claim with SKIP LOCKED, retry with jittered backoff, dead-letter."""
import logging
import random
import socket
import traceback
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.jobs.models import Job

log = logging.getLogger("visabridge.jobs")
HANDLERS: dict[str, Callable[[Session, dict], None]] = {}
WORKER_ID = f"{socket.gethostname()}"


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


def enqueue(db: Session, kind: str, payload: dict | None = None, *, dedupe_key: str | None = None,
            delay_seconds: int = 0, max_attempts: int = 5) -> None:
    stmt = insert(Job).values(kind=kind, payload=payload or {}, dedupe_key=dedupe_key, max_attempts=max_attempts,
                              run_after=utcnow() + timedelta(seconds=delay_seconds), status="queued",
                              attempts=0, created_at=utcnow())
    if dedupe_key:
        stmt = stmt.on_conflict_do_nothing(index_elements=["dedupe_key"])
    db.execute(stmt)


def backoff_seconds(attempt: int, rng: random.Random | None = None) -> float:
    base = min(2 ** attempt * 5, 3600)
    return base * (0.5 + (rng or random).random())  # full-ish jitter, bounded


def claim(db: Session, limit: int = 5) -> list[Job]:
    rows = db.execute(
        select(Job).where(Job.status == "queued", Job.run_after <= utcnow())
        .order_by(Job.run_after).limit(limit).with_for_update(skip_locked=True)
    ).scalars().all()
    for j in rows:
        j.status, j.locked_at, j.locked_by = "running", utcnow(), WORKER_ID
        j.attempts += 1
    db.flush()
    return list(rows)


def run_one(db: Session, job: Job) -> None:
    fn = HANDLERS.get(job.kind)
    try:
        if fn is None:
            raise RuntimeError(f"no handler for {job.kind}")
        with db.begin_nested():
            fn(db, job.payload)
        job.status, job.finished_at, job.last_error = "succeeded", utcnow(), None
    except Exception as exc:  # noqa: BLE001 - jobs must never crash the worker
        job.last_error = f"{type(exc).__name__}: {str(exc)[:500]}"
        log.warning("job failed", extra={"job_kind": job.kind, "attempt": job.attempts,
                                         "error_type": type(exc).__name__})
        log.debug(traceback.format_exc())
        if job.attempts >= job.max_attempts:
            job.status, job.finished_at = "dead", utcnow()
        else:
            job.status = "queued"
            job.run_after = utcnow() + timedelta(seconds=backoff_seconds(job.attempts))
    job.locked_at = job.locked_by = None


def drain(session_maker, max_jobs: int = 100) -> int:
    """Process due jobs (used by worker loop and tests). Returns number processed."""
    done = 0
    while done < max_jobs:
        with session_maker() as db, db.begin():
            jobs = claim(db, limit=5)
            if not jobs:
                break
            for j in jobs:
                run_one(db, j)
                done += 1
    return done
