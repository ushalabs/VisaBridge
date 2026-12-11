"""Worker and scheduler entrypoints.

    python -m app.worker worker      # processes durable jobs
    python -m app.worker scheduler   # single instance (advisory lock) that enqueues periodic jobs
"""
import logging
import signal
import sys
import time
from datetime import UTC, datetime

from sqlalchemy import text

import app.all_models  # noqa: F401
from app.core.config import get_settings
from app.core.db import session_factory
from app.core.logging import configure
from app.jobs import queue

log = logging.getLogger("visabridge.worker")
_stop = False

# Periodic jobs: kind -> interval seconds. Handlers are registered by their modules.
PERIODIC: dict[str, int] = {}


def periodic(kind: str, every_seconds: int):
    PERIODIC[kind] = every_seconds


def _load_handlers():
    import importlib

    for mod in ("app.notifications.email", "app.notifications.service", "app.documents.extraction",
                "app.visa_bulletin.service", "app.monitoring.jobs"):
        try:
            importlib.import_module(mod)
        except ModuleNotFoundError as e:
            if not (e.name and mod.startswith(e.name)):
                raise


def _handle_term(*_):
    global _stop
    _stop = True
    log.info("shutdown requested; finishing current batch")


def run_worker(poll_seconds: float = 2.0) -> None:
    _load_handlers()
    sm = session_factory()
    while not _stop:
        n = queue.drain(sm, max_jobs=20)
        if n == 0:
            time.sleep(poll_seconds)


def run_scheduler(tick_seconds: float = 30.0) -> None:
    _load_handlers()
    sm = session_factory()
    with sm() as lock_db:
        got = lock_db.execute(text("SELECT pg_try_advisory_lock(727002)")).scalar()
        if not got:
            log.warning("another scheduler holds the lock; exiting")
            return
        while not _stop:
            now = datetime.now(UTC)
            with sm() as db, db.begin():
                for kind, every in PERIODIC.items():
                    bucket = int(now.timestamp() // every)
                    queue.enqueue(db, kind, {"bucket": bucket}, dedupe_key=f"periodic:{kind}:{bucket}",
                                  max_attempts=3)
            for _ in range(int(tick_seconds)):
                if _stop:
                    break
                time.sleep(1)


def main(argv: list[str]) -> int:
    configure(get_settings().log_level)
    signal.signal(signal.SIGTERM, _handle_term)
    signal.signal(signal.SIGINT, _handle_term)
    mode = argv[1] if len(argv) > 1 else "worker"
    if mode == "worker":
        run_worker()
    elif mode == "scheduler":
        run_scheduler()
    else:
        print(f"unknown mode {mode}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
