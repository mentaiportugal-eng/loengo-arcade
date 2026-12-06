"""Endpoints internos, só acessíveis na rede privada (o proxy de borda bloqueia /internal).

/internal/cron/reap-sessions: o cron da Vercel fecha as sessões de jogo abandonadas (no servidor
próprio isto é feito por uma tarefa de fundo do API). Exige Authorization: Bearer <CRON_SECRET>.

/internal/tls/allow: o Caddy pergunta, antes de emitir um certificado on-demand para
<slug>.<domínio de jogos>, se esse subdomínio corresponde a um jogo real. Evita que alguém
force a emissão de certificados para subdomínios arbitrários.
"""

import re
import secrets
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Header, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import AppSettings, DbSession
from app.db.models import Game
from app.modules.catalog.schemas import SLUG_PATTERN
from app.modules.sessions.service import reap_stale_sessions

router = APIRouter(prefix="/internal", include_in_schema=False)


def play_domain_suffix(template: str) -> str:
    """'https://{slug}.play.loengo.ao' → '.play.loengo.ao'."""
    host = urlsplit(template.replace("{slug}", "x")).hostname or ""
    return host[2:] if host.startswith("x.") else ""


@router.get("/tls/allow")
async def tls_allow(
    domain: Annotated[str, Query(max_length=253)], session: DbSession, settings: AppSettings
) -> dict[str, bool]:
    suffix = "." + play_domain_suffix(settings.play_base_url_template)
    host = domain.lower().rstrip(".")
    slug = host.removesuffix(suffix) if host.endswith(suffix) else ""
    if not slug or not re.fullmatch(SLUG_PATTERN, slug):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if await session.scalar(select(Game.id).where(Game.slug == slug)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return {"allowed": True}


REAP_BATCH = 500  # reap_stale_sessions fecha no máximo isto por chamada


@router.get("/cron/reap-sessions")
async def cron_reap_sessions(
    session: DbSession,
    settings: AppSettings,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, int]:
    expected = settings.cron_secret
    # Sem segredo configurado o endpoint não existe; com segredo errado, idem (não se confirma).
    if not expected or not secrets.compare_digest(authorization or "", f"Bearer {expected}"):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    closed = 0
    for _ in range(10):
        batch = await reap_stale_sessions(session, timeout_s=settings.session_timeout_s)
        closed += batch
        if batch < REAP_BATCH:
            break
    return {"closed": closed}
