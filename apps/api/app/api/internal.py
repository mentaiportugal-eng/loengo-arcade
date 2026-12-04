"""Endpoints internos, só acessíveis na rede privada (o proxy de borda bloqueia /internal).

/internal/tls/allow: o Caddy pergunta, antes de emitir um certificado on-demand para
<slug>.<domínio de jogos>, se esse subdomínio corresponde a um jogo real. Evita que alguém
force a emissão de certificados para subdomínios arbitrários.
"""

import re
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import AppSettings, DbSession
from app.db.models import Game
from app.modules.catalog.schemas import SLUG_PATTERN

router = APIRouter(prefix="/internal", include_in_schema=False)


def play_domain_suffix(template: str) -> str:
    """'https://{slug}.play.anhara.ao' → '.play.anhara.ao'."""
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
