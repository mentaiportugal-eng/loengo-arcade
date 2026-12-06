"""Imagens dos jogos: capa (cartões) e banner (destaque e página do jogo).

Guardadas no Firestore (sem serviço de ficheiros extra) e servidas pela API com cache
permanente: cada envio cria um URL novo. A web reduz e recorta as imagens antes de enviar.
"""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.audit import record
from app.core.ratelimit import limit
from app.db.enums import GameStatus, UserRole
from app.db.models import Game, GameImage
from app.modules.creator import service
from app.modules.creator.schemas import DevGameOut

router = APIRouter(prefix="/v1", tags=["media"])

# Um documento do Firestore tem no máximo 1 MiB; fica margem para os outros campos.
MAX_BYTES = 900_000
_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
ImageKindPath = Literal["cover", "banner"]


def sniff(data: bytes) -> str | None:
    """Tipo real pelo conteúdo (não pelo cabeçalho do pedido)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def _editable_game(session: DbSession, user: CurrentUser, game_id: uuid.UUID) -> Game:
    game = await service.owned_game(session, user, game_id)
    # Como o resto da ficha: só em rascunho (o admin pode mudar sempre).
    if game.status != GameStatus.DRAFT and user.role != UserRole.ADMIN:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="game_not_editable")
    return game


async def _drop(session: DbSession, game_id: uuid.UUID, kind: str) -> None:
    for old in await session.query(GameImage).eq(game_id=game_id, kind=kind).all():
        session.delete(old)


@router.put(
    "/dev/games/{game_id}/images/{kind}",
    operation_id="uploadGameImage",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {t: {"schema": {"type": "string", "format": "binary"}} for t in _EXT},
        }
    },
    responses={
        409: {"description": "game_not_editable"},
        413: {"description": "image_too_large"},
        415: {"description": "unsupported_image"},
    },
    dependencies=[Depends(limit("image_upload_ip", 60, 3600))],
)
async def upload_image(
    game_id: uuid.UUID,
    kind: ImageKindPath,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> DevGameOut:
    declared = int(request.headers.get("content-length") or 0)
    if declared > MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="image_too_large")
    data = await request.body()
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="image_too_large")
    content_type = sniff(data)
    if content_type is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="unsupported_image")

    game = await _editable_game(session, user, game_id)
    await _drop(session, game.id, kind)
    image = GameImage(
        id=uuid.uuid4(), game_id=game.id, kind=kind, content_type=content_type, data=data
    )
    session.add(image)
    url = f"{settings.public_api_url.rstrip('/')}/v1/images/{image.id}.{_EXT[content_type]}"
    if kind == "cover":
        game.cover_url = url
    else:
        game.banner_url = url
    record(
        session,
        "game.image",
        target_type="game",
        target_id=game.id,
        actor_id=user.id,
        request=request,
        kind=kind,
        size=len(data),
    )
    await session.commit()
    return await service.game_detail(session, settings, game)


@router.delete(
    "/dev/games/{game_id}/images/{kind}",
    operation_id="deleteGameImage",
    responses={409: {"description": "game_not_editable"}},
)
async def delete_image(
    game_id: uuid.UUID,
    kind: ImageKindPath,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
) -> DevGameOut:
    game = await _editable_game(session, user, game_id)
    await _drop(session, game.id, kind)
    if kind == "cover":
        game.cover_url = None
    else:
        game.banner_url = None
    await session.commit()
    return await service.game_detail(session, settings, game)


@router.get(
    "/images/{name}",
    operation_id="getGameImage",
    response_class=Response,
    responses={200: {"content": {t: {} for t in _EXT}}, 404: {"description": "image_not_found"}},
)
async def get_image(name: str, session: DbSession) -> Response:
    """`name` = id da imagem com extensão (ex.: 3f2a….jpg)."""
    try:
        image_id = uuid.UUID(name.split(".", 1)[0])
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="image_not_found") from None
    image = await session.get(GameImage, image_id)
    if image is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="image_not_found")
    return Response(
        image.data,
        media_type=image.content_type,
        headers={
            # Imutável: um envio novo tem outro id. s-maxage: cache na CDN da Vercel.
            "Cache-Control": "public, max-age=31536000, s-maxage=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
