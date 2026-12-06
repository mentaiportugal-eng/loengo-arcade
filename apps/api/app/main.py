import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import health, internal
from app.core.config import get_settings
from app.core.gcp_oidc import VercelOidcMiddleware
from app.core.logging import RequestIdMiddleware, configure_logging
from app.core.observability import init_observability
from app.core.public_cors import PublicCorsMiddleware
from app.modules.admin.router import router as admin_router
from app.modules.auth.router import router as auth_router
from app.modules.catalog.router import router as catalog_router
from app.modules.commerce.router import router as commerce_router
from app.modules.creator.router import router as creator_router
from app.modules.gamelogin import router as gamelogin_router_module
from app.modules.hub.router import router as hub_router
from app.modules.launcher.downloads import router as launcher_downloads_router
from app.modules.launcher.router import router as launcher_router
from app.modules.library.router import router as library_router
from app.modules.media.router import router as media_router
from app.modules.playtime.router import router as playtime_router
from app.modules.ratings.router import router as ratings_router
from app.modules.seo.router import router as seo_router
from app.modules.sessions.router import router as sessions_router
from app.modules.sessions.service import run_reaper
from app.modules.social.router import router as social_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    reaper: asyncio.Task[None] | None = None
    if settings.session_reaper_enabled:
        reaper = asyncio.create_task(
            run_reaper(
                timeout_s=settings.session_timeout_s,
                every_s=settings.session_heartbeat_interval_s,
            )
        )
    try:
        yield
    finally:
        if reaper is not None:
            reaper.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reaper


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_format, settings.log_level)
    app = FastAPI(
        title="Loengo API",
        version=__version__,
        lifespan=lifespan,
        # Documentação interativa só fora de produção.
        docs_url=None if settings.env == "prod" else "/docs",
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    # Entrar com Loengo: /v1/oauth/token e /me são chamados pelos jogos, de qualquer origem.
    app.add_middleware(
        PublicCorsMiddleware,
        paths=gamelogin_router_module.PUBLIC_CORS_PATHS,
        pattern=gamelogin_router_module.PUBLIC_CORS_PATTERN,
    )
    # Mais exterior: o request id existe para todo o pedido (incluindo CORS e erros).
    app.add_middleware(RequestIdMiddleware)
    if settings.gcp_workload_identity_provider:
        app.add_middleware(VercelOidcMiddleware)
    app.include_router(health.router)
    app.include_router(internal.router)
    app.include_router(auth_router)
    app.include_router(catalog_router)
    app.include_router(hub_router)
    app.include_router(library_router)
    app.include_router(commerce_router)
    app.include_router(sessions_router)
    app.include_router(playtime_router)
    app.include_router(ratings_router)
    app.include_router(social_router)
    app.include_router(media_router)
    app.include_router(gamelogin_router_module.router)
    app.include_router(launcher_router)
    app.include_router(launcher_downloads_router)
    app.include_router(creator_router)
    app.include_router(admin_router)
    app.include_router(seo_router)
    init_observability(settings, "api", app=app)
    return app


app = create_app()
