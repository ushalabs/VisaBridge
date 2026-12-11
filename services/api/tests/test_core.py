import json
import logging
import random

from app.core.crypto import decrypt, encrypt, mask
from app.core.logging import JsonFormatter, redact
from app.jobs.queue import backoff_seconds


def test_redaction():
    out = redact({"password": "x", "nested": {"email": "a@b.co"}, "msg": "ssn 123-45-6789 receipt IOE0912345678"})
    assert out["password"] == "[REDACTED]" and out["nested"]["email"] == "[REDACTED]"
    assert "123-45-6789" not in out["msg"] and "IOE0912345678" not in out["msg"]
    rec = logging.makeLogRecord({"msg": "login for a@b.co", "levelno": 20, "levelname": "INFO"})
    assert "a@b.co" not in json.loads(JsonFormatter().format(rec))["msg"]


def test_encryption_roundtrip():
    tok = encrypt("ISL2019123456")
    assert tok != "ISL2019123456" and decrypt(tok) == "ISL2019123456"
    assert decrypt("garbage") is None and encrypt(None) is None
    assert mask("ISL2019123456") == "•••••••••3456"


def test_backoff_bounded_with_jitter():
    rng = random.Random(1)
    vals = [backoff_seconds(a, rng) for a in range(1, 20)]
    assert all(0 < v <= 3600 * 1.5 for v in vals)
    assert vals[0] < vals[3]


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").json()["status"] == "ready"
    assert "vb_http_requests_total" in client.get("/metrics").text


def test_job_retry_and_dead_letter(db):
    from app.core.db import session_factory
    from app.jobs.models import Job
    from app.jobs.queue import drain, enqueue, handler

    @handler("test.fail")
    def _fail(db, payload):
        raise ValueError("boom")

    enqueue(db, "test.fail", {}, max_attempts=2, dedupe_key="t1")
    enqueue(db, "test.fail", {}, max_attempts=2, dedupe_key="t1")  # deduplicated
    db.commit()
    assert db.query(Job).count() == 1
    drain(session_factory())
    j = db.query(Job).one()
    db.refresh(j)
    assert j.status == "queued" and j.attempts == 1 and "boom" in j.last_error
    j.run_after = j.created_at
    db.commit()
    drain(session_factory())
    db.refresh(j)
    assert j.status == "dead" and j.attempts == 2
