"""One structured access-log line per request, without personal data or query strings."""
import json
import logging
import uuid

from app.core.logging import JsonFormatter
from tests.conftest import make_case, register_and_login


def _access_lines(caplog):
    fmt = JsonFormatter()
    return [json.loads(fmt.format(r)) for r in caplog.records if r.name == "visabridge.access"]


def test_one_json_line_per_request_with_route_template(client, caplog):
    email = register_and_login(client)
    case = make_case(client)
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="visabridge.access"):
        r = client.get(f"/api/cases/{case['id']}?search=secret-query-value&email={email}",
                       headers={"x-request-id": "synthetic-req-123"})
    assert r.status_code == 200
    lines = _access_lines(caplog)
    assert len(lines) == 1
    line = lines[0]
    assert line["logger"] == "visabridge.access" and line["msg"] == "request"
    assert line["request_id"] == "synthetic-req-123" == r.headers["x-request-id"]
    assert line["extra"]["method"] == "GET"
    assert line["extra"]["route"] == "/api/cases/{case_id}"
    assert line["extra"]["status"] == 200
    assert isinstance(line["extra"]["duration_ms"], float) and line["extra"]["duration_ms"] >= 0
    raw = json.dumps(line)
    for leaked in (case["id"], "secret-query-value", email, "search=", "?"):
        assert leaked not in raw


def test_errors_and_unmatched_paths_are_logged_without_the_path(client, caplog):
    with caplog.at_level(logging.INFO, logger="visabridge.access"):
        client.get(f"/api/cases/{uuid.uuid4()}")             # 401, not signed in
        client.get("/api/no-such-route/person@example.com")   # 404, unmatched
    lines = _access_lines(caplog)
    assert [(x["extra"]["route"], x["extra"]["status"]) for x in lines] == [
        ("/api/cases/{case_id}", 401), ("unmatched", 404)]
    assert "person@example.com" not in json.dumps(lines)


def test_health_and_metrics_are_not_logged(client, caplog):
    with caplog.at_level(logging.INFO, logger="visabridge.access"):
        for path in ("/health/live", "/health/ready", "/metrics"):
            assert client.get(path).status_code == 200
    assert _access_lines(caplog) == []
