import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter, RequestIdFilter, request_id_var


def test_request_id_is_generated_and_returned(client: TestClient) -> None:
    response = client.get("/health")
    assert len(response.headers["x-request-id"]) == 32


def test_valid_incoming_request_id_is_propagated(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "lb-abc.123"})
    assert response.headers["x-request-id"] == "lb-abc.123"


@pytest.mark.parametrize("bad", ["", "a" * 65, "has space", "x\r\ny"])
def test_invalid_incoming_request_id_is_replaced(client: TestClient, bad: str) -> None:
    response = client.get("/health", headers={"X-Request-ID": bad})
    assert response.headers["x-request-id"] != bad
    assert len(response.headers["x-request-id"]) == 32


def test_access_log_carries_request_id(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.handler.addFilter(RequestIdFilter())
    with caplog.at_level(logging.INFO, logger="anhara.access"):
        client.get("/health", headers={"X-Request-ID": "trace-1"})
    record = next(r for r in caplog.records if r.name == "anhara.access")
    assert record.request_id == "trace-1"  # type: ignore[attr-defined]
    assert record.status == 200  # type: ignore[attr-defined]
    assert record.path == "/health"  # type: ignore[attr-defined]


def test_json_formatter() -> None:
    token = request_id_var.set("req-42")
    try:
        record = logging.LogRecord(
            "anhara.test", logging.WARNING, __file__, 1, "olá %s", ("mundo",), None
        )
        RequestIdFilter().filter(record)
        data = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert data["msg"] == "olá mundo"
    assert data["level"] == "WARNING"
    assert data["request_id"] == "req-42"
