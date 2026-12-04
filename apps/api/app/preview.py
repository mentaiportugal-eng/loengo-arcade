"""App de pré-visualização de builds web ainda não públicas.

Corre como serviço SEPARADO, noutra origem do domínio de jogos (dev:
http://preview.play.localhost:8081), e não tem rotas da API. Uma build maliciosa em
pré-visualização não tem nada para atacar na sua origem e não partilha site com a
plataforma (cookies/storage).

Uso: uv run uvicorn app.preview:app --port 8081
"""

import asyncio
import tempfile
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.deps import AppSettings, DbSession
from app.core.config import get_settings
from app.core.object_store import ObjectStore, get_object_store
from app.core.observability import init_observability
from app.core.preview import split_storage_prefix, verify_preview_token
from app.db.enums import Platform, ReviewStatus
from app.db.models import GameBuild, PlatformRelease
from app.modules.builds.web_publish import content_type_for

app = FastAPI(title="AnharaArcade preview", docs_url=None, redoc_url=None, openapi_url=None)
init_observability(get_settings(), "preview", app=app)
Store = Annotated[ObjectStore, Depends(get_object_store)]

_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    # Abre-se como página de topo (link "testar"); não pode ser embebida noutros sites.
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Robots-Tag": "noindex",
}


def _chunks(fileobj: tempfile.SpooledTemporaryFile[bytes]) -> Iterator[bytes]:
    with fileobj:
        while chunk := fileobj.read(256 * 1024):
            yield chunk


@app.get("/{token}/{path:path}")
async def preview(
    token: str, path: str, session: DbSession, settings: AppSettings, store: Store
) -> StreamingResponse:
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    build_id = verify_preview_token(settings, token)
    if build_id is None:
        raise not_found
    build = await session.get(GameBuild, build_id)
    release = await session.get(PlatformRelease, build.release_id) if build else None
    if (
        build is None
        or release is None
        or release.platform != Platform.WEB
        or build.review_status == ReviewStatus.REJECTED
        or build.manifest is None
    ):
        raise not_found
    # Só ficheiros que constam do inventário da build (sem listagens nem travessias).
    if path not in {f["path"] for f in build.manifest.get("files", [])}:
        raise not_found

    bucket, key_prefix = split_storage_prefix(build.storage_prefix)
    # Fechado pelo gerador _chunks no fim do streaming (ou aqui, se o download falhar).
    data = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)  # noqa: SIM115
    try:
        await asyncio.to_thread(store.download, bucket, f"{key_prefix}{path}", data)
    except Exception:
        data.close()
        raise
    data.seek(0)
    return StreamingResponse(_chunks(data), media_type=content_type_for(path), headers=_HEADERS)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
