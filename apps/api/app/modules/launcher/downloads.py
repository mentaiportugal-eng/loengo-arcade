"""Página /download: as versões do Loengo Launcher para cada sistema.

O workflow de release publica, junto dos instaladores, um downloads.json (ver
apps/desktop/scripts/downloads-manifest.mjs). O API lê-o da pasta configurada em
launcher_feed_url (ex.: os releases do GitHub), valida-o e guarda-o em cache: a web não fala
diretamente com o GitHub (sem CORS garantido nem limites de pedidos controlados).
"""

import logging
import time
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit

import httpx2
from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, ValidationError

from app.api.deps import AppSettings
from app.core.config import Settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/launcher", tags=["launcher"])

LauncherOs = Literal["windows", "macos", "linux"]
LauncherFormat = Literal["exe", "dmg", "appimage", "deb"]
FAILURE_RETRY_S = 60


class _FeedFile(BaseModel):
    name: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,199}$")]
    os: LauncherOs
    format: LauncherFormat
    arch: Literal["x64", "arm64"]
    size: Annotated[int, Field(gt=0, le=8 * 1024**3)]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class _Feed(BaseModel):
    version: Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+([-.+][0-9A-Za-z.-]+)?$", max_length=64)]
    released_at: datetime
    files: Annotated[list[_FeedFile], Field(min_length=1, max_length=50)]


class LauncherFileOut(BaseModel):
    os: LauncherOs
    format: LauncherFormat
    arch: Literal["x64", "arm64"]
    file_name: str
    url: str
    size_bytes: int
    sha256: str


class LauncherDownloadsOut(BaseModel):
    available: bool
    version: str | None = None
    released_at: datetime | None = None
    files: list[LauncherFileOut] = []


def _feed_base(settings: Settings) -> str | None:
    """https (ou http em localhost, para desenvolvimento), a terminar em "/"."""
    raw = settings.launcher_feed_url
    if not raw:
        return None
    parts = urlsplit(raw)
    local = parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1"}
    if (parts.scheme != "https" and not local) or parts.query or parts.fragment:
        log.warning("launcher_feed_url inválido (precisa de https)")
        return None
    return raw if raw.endswith("/") else f"{raw}/"


async def fetch_feed(base: str) -> _Feed:
    async with httpx2.AsyncClient(timeout=10, follow_redirects=True) as client:
        response = await client.get(f"{base}downloads.json")
        response.raise_for_status()
        if len(response.content) > 256 * 1024:
            raise ValueError("downloads.json demasiado grande")
        return _Feed.model_validate_json(response.content)


_cache: dict[str, tuple[float, LauncherDownloadsOut]] = {}


async def load_downloads(settings: Settings) -> LauncherDownloadsOut:
    base = _feed_base(settings)
    if base is None:
        return LauncherDownloadsOut(available=False)
    now = time.monotonic()
    cached = _cache.get(base)
    if cached and cached[0] > now:
        return cached[1]
    try:
        feed = await fetch_feed(base)
    except (httpx2.HTTPError, ValidationError, ValueError) as exc:
        log.warning("downloads.json do launcher indisponível: %s", type(exc).__name__)
        # Mantém a última lista boa (se houver); tenta outra vez daqui a pouco.
        stale = cached[1] if cached else LauncherDownloadsOut(available=False)
        _cache[base] = (now + FAILURE_RETRY_S, stale)
        return stale
    out = LauncherDownloadsOut(
        available=True,
        version=feed.version,
        released_at=feed.released_at,
        files=[
            LauncherFileOut(
                os=f.os,
                format=f.format,
                arch=f.arch,
                file_name=f.name,
                url=f"{base}{quote(f.name)}",
                size_bytes=f.size,
                sha256=f.sha256,
            )
            for f in feed.files
        ],
    )
    _cache[base] = (now + settings.launcher_feed_cache_s, out)
    return out


@router.get("/downloads", operation_id="getLauncherDownloads")
async def launcher_downloads(settings: AppSettings, response: Response) -> LauncherDownloadsOut:
    """Versão atual do Loengo Launcher e os instaladores de cada sistema (público)."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await load_downloads(settings)
