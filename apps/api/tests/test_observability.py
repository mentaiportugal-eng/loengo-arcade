"""Sentry/OpenTelemetry: desligados por omissão, sem PII, e com spans de HTTP e SQL."""

import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import text

from app.core import observability
from app.core.config import Settings, get_settings
from app.core.logging import JsonFormatter
from app.core.observability import init_observability, scrub_event


def test_scrub_event_removes_bodies_cookies_tokens_and_users() -> None:
    event: dict[str, Any] = {
        "request": {
            "url": "https://api.loengo.ao/v1/auth/login?token=abc",
            "query_string": "token=abc",
            "data": {"password": "segredo"},
            "cookies": {"loengo_rt": "x"},
            "headers": {"Authorization": "Bearer x", "Cookie": "a=b", "User-Agent": "ua"},
        },
        "user": {"email": "a@b.ao"},
    }
    scrubbed = scrub_event(event)
    assert scrubbed["request"] == {
        "url": "https://api.loengo.ao/v1/auth/login",
        "headers": {"User-Agent": "ua"},
    }
    assert "user" not in scrubbed


def test_nothing_is_initialised_without_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentry_sdk

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
    init_observability(get_settings(), "api", app=FastAPI())
    assert calls == []


def test_sentry_is_configured_without_pii(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentry_sdk

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
    monkeypatch.setattr(sentry_sdk, "set_tag", lambda *a: None)
    settings = Settings(sentry_dsn="https://key@sentry.example/1", app_version="0.2.0")
    init_observability(settings, "worker")
    (kwargs,) = calls
    assert kwargs["send_default_pii"] is False
    assert kwargs["before_send"] is scrub_event
    assert kwargs["traces_sample_rate"] == 0.0
    assert kwargs["release"] == "loengo@0.2.0"


@pytest.fixture
def exporter() -> Iterator[InMemorySpanExporter]:
    exp = InMemorySpanExporter()
    yield exp
    observability._otel_ready = False


def test_otel_traces_http_requests_and_sql(exporter: InMemorySpanExporter) -> None:
    app = FastAPI()

    @app.get("/ping")
    async def ping() -> dict[str, str | None]:
        from app.db.session import get_engine

        engine = get_engine()  # criado DEPOIS da instrumentação
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await engine.dispose()
        return {"trace_id": observability.current_trace_id()}

    @app.get("/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    init_observability(get_settings(), "api", app=app, span_exporter=exporter)
    client = TestClient(app)
    trace_id = client.get("/ping").json()["trace_id"]
    client.get("/health")

    spans = exporter.get_finished_spans()
    names = {s.name for s in spans}
    assert "GET /ping" in names
    assert any(s.attributes and s.attributes.get("db.statement") == "SELECT 1" for s in spans)
    assert not any("/health" in s.name for s in spans)  # excluído
    assert trace_id and all(format(s.context.trace_id, "032x") == trace_id for s in spans)
    assert spans[0].resource.attributes["service.name"] == "loengo-api"

    # Os logs JSON levam o trace_id do span ativo.
    from opentelemetry import trace

    with trace.get_tracer("t").start_as_current_span("x") as span:
        record = logging.LogRecord("t", logging.INFO, __file__, 1, "ola", None, None)
        line = json.loads(JsonFormatter().format(record))
        assert line["trace_id"] == format(span.get_span_context().trace_id, "032x")
