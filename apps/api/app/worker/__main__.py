"""Worker de processamento de builds.

Uso: uv run python -m app.worker
Pode correr em várias instâncias; cada upload é processado por um só worker.
"""

import asyncio
import contextlib
import logging
import signal

from opentelemetry import trace

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.object_store import get_object_store
from app.core.observability import init_observability
from app.core.scanner import ClamdScanner, scanner_from_settings
from app.core.signing import SigningKeyMissingError, get_signer
from app.db.session import get_engine, get_sessionmaker
from app.worker.jobs import WorkerDeps, claim_next, expire_stale_uploads, process_upload

log = logging.getLogger("anhara.worker")
tracer = trace.get_tracer("anhara.worker")
HOUSEKEEPING_EVERY_S = 600


def build_deps() -> WorkerDeps:
    settings = get_settings()
    try:
        signer = get_signer()
    except SigningKeyMissingError as exc:
        log.warning("%s — desktop builds will fail until a key is configured", exc)
        signer = None
    scanner = scanner_from_settings(settings)
    if scanner is None:
        log.warning("antivirus disabled (ANHARA_SCANNER=none): builds stay scan_status=pending")
    elif isinstance(scanner, ClamdScanner) and not scanner.ping():
        log.warning("clamd not reachable at %s:%s yet", settings.clamd_host, settings.clamd_port)
    return WorkerDeps(settings, get_sessionmaker(), get_object_store(), scanner, signer)


async def run(stop: asyncio.Event) -> None:
    deps = build_deps()
    log.info("worker started")
    last_housekeeping = 0.0
    loop = asyncio.get_running_loop()
    while not stop.is_set():
        if loop.time() - last_housekeeping > HOUSEKEEPING_EVERY_S:
            expired = await expire_stale_uploads(deps)
            if expired:
                log.info("expired %d abandoned uploads", expired)
            last_housekeeping = loop.time()

        # Sem antivírus disponível (ex.: clamd ainda a carregar assinaturas), não se reclamam
        # jobs: falhariam e gastariam as tentativas.
        if isinstance(deps.scanner, ClamdScanner) and not await asyncio.to_thread(
            deps.scanner.ping
        ):
            log.warning("clamd unavailable; waiting before processing uploads")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=10)
            continue

        upload_id = await claim_next(deps)
        if upload_id is not None:
            log.info("processing upload %s", upload_id)
            with tracer.start_as_current_span("worker.process_upload") as span:
                span.set_attribute("anhara.upload_id", str(upload_id))
                status = await process_upload(deps, upload_id)
                span.set_attribute("anhara.upload_status", str(status))
            continue
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=deps.settings.worker_poll_interval_s)
    log.info("worker stopped")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_format, settings.log_level)
    init_observability(settings, "worker")

    async def entry() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set)  # termina o job atual e sai
        try:
            await run(stop)
        finally:
            await get_engine().dispose()

    asyncio.run(entry())


if __name__ == "__main__":
    main()
