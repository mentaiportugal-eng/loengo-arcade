"""Observabilidade opcional: Sentry (erros) e OpenTelemetry (traces OTLP).

Cada processo (api, worker, preview) chama `init_observability` uma vez, no arranque.
Sem LOENGO_SENTRY_DSN / LOENGO_OTEL_ENDPOINT não faz nada.

Privacidade: send_default_pii=False e `scrub_event` retira corpos de pedidos, cookies,
cabeçalhos de autenticação e query strings (URLs pré-assinados e tokens de preview).
"""

import logging
from typing import Any

from fastapi import FastAPI

from app import __version__
from app.core.config import Settings

log = logging.getLogger("loengo.observability")

_SENSITIVE_HEADERS = {"authorization", "cookie", "set-cookie", "x-amz-security-token"}
_otel_ready = False


def scrub_event(event: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("data", None)
        request.pop("cookies", None)
        request.pop("query_string", None)
        if isinstance(request.get("url"), str):
            request["url"] = request["url"].split("?", 1)[0]
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {
                k: v for k, v in headers.items() if k.lower() not in _SENSITIVE_HEADERS
            }
    event.pop("user", None)
    return event


def init_observability(
    settings: Settings,
    service: str,
    *,
    app: FastAPI | None = None,
    span_exporter: Any | None = None,
) -> None:
    """`span_exporter` só para testes (ex.: InMemorySpanExporter)."""
    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.env,
            release=f"loengo@{settings.app_version}",
            send_default_pii=False,
            traces_sample_rate=settings.sentry_traces_sample_rate,
            before_send=scrub_event,  # type: ignore[arg-type]
            max_request_body_size="never",
        )
        sentry_sdk.set_tag("service", service)
        log.info("sentry ativo (%s)", service)

    if settings.otel_endpoint or span_exporter is not None:
        _init_otel(settings, service, app, span_exporter)


def _init_otel(
    settings: Settings, service: str, app: FastAPI | None, span_exporter: Any | None
) -> None:
    global _otel_ready
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
    from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

    if not _otel_ready:
        provider = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": f"loengo-{service}",
                    "service.version": settings.app_version,
                    "deployment.environment": settings.env,
                    "loengo.api_version": __version__,
                }
            ),
            sampler=ParentBased(TraceIdRatioBased(settings.otel_sample_ratio)),
        )
        if span_exporter is not None:
            provider.add_span_processor(SimpleSpanProcessor(span_exporter))
        else:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            endpoint = (settings.otel_endpoint or "").rstrip("/")
            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
            )
        trace.set_tracer_provider(provider)
        _otel_ready = True
        log.info("opentelemetry ativo (%s)", service)

    if app is not None:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        # Health checks e endpoints internos geram ruído sem valor.
        FastAPIInstrumentor.instrument_app(app, excluded_urls="health,internal")


def current_trace_id() -> str | None:
    """trace_id do span atual (para correlacionar logs com traces), ou None."""
    if not _otel_ready:
        return None
    from opentelemetry import trace

    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None
